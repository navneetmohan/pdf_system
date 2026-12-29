"""
Database, Concurrency, Temp Expiration, and Background Job Tests.
"""
import io
import threading
import time
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from tests.conftest import make_pdf, make_unique_pdf


def test_sqlite_wal_and_foreign_keys_enabled(isolated_app):
    from app.extensions import db
    mode = db.execute("PRAGMA journal_mode").fetchone()[0]
    fk = db.execute("PRAGMA foreign_keys").fetchone()[0]
    assert mode.lower() == "wal"
    assert fk == 1


def test_transaction_rollback_on_error(isolated_app):
    from app.extensions import db
    from app.models.category_model import CategoryRepository

    CategoryRepository.create("RollbackKeep")
    try:
        with db.transaction():
            db.execute("INSERT INTO categories (name, slug) VALUES (?, ?)", ("TempCat", "temp_cat"))
            raise RuntimeError("Simulated failure")
    except RuntimeError:
        pass

    assert CategoryRepository.get_by_name("TempCat") is None
    assert CategoryRepository.get_by_name("RollbackKeep") is not None


def test_idempotent_reindexing_and_failure_status(isolated_app, tmp_path):
    from app.extensions import db
    from app.models.category_model import CategoryRepository
    from app.models.file_model import FileRepository
    from app.services.pdf_service import PDFExtractionError, index_file

    cat = CategoryRepository.create("IdempCat")
    pdf_path = tmp_path / "idemp.pdf"
    pdf_path.write_bytes(make_pdf(["Idempotent indexing content."]))

    f = FileRepository.create("idemp.pdf", "idemp.pdf", cat.id, False, "hash123", 100, None, None)

    # Index twice -> still only 1 row in file_index
    index_file(f.id, str(pdf_path))
    index_file(f.id, str(pdf_path))
    cnt = db.execute("SELECT COUNT(*) FROM file_index WHERE file_id = ?", (f.id,)).fetchone()[0]
    assert cnt == 1

    # Missing file -> status becomes 'failed', never stuck in 'processing'
    try:
        index_file(f.id, str(tmp_path / "nonexistent.pdf"))
    except PDFExtractionError:
        pass
    updated = FileRepository.get_by_id(f.id)
    assert updated.index_status == "failed"


def test_concurrent_reads_and_writes(isolated_app, tmp_path):
    from app.models.category_model import CategoryRepository
    from app.models.file_model import FileRepository
    from app.services.pdf_service import index_file
    from app.services.search_service import search_across_category

    cat = CategoryRepository.create("ConcCat")
    file_records = []
    for i in range(5):
        p = tmp_path / f"conc_{i}.pdf"
        p.write_bytes(make_pdf([f"Concurrent document {i} with searchable keyword alpha."]))
        rec = FileRepository.create(f"conc_{i}.pdf", f"conc_{i}.pdf", cat.id, False, f"h{i}", 100, None, None)
        file_records.append((rec.id, str(p)))

    errors = []

    def writer(fid, path):
        with isolated_app.app_context():
            try:
                index_file(fid, path)
            except Exception as e:
                errors.append(e)

    def reader():
        with isolated_app.app_context():
            try:
                for _ in range(5):
                    search_across_category(cat.id, "alpha")
                    time.sleep(0.02)
            except Exception as e:
                errors.append(e)

    threads = [threading.Thread(target=writer, args=(fid, p)) for fid, p in file_records]
    threads += [threading.Thread(target=reader) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)

    assert not errors, f"Concurrency errors occurred: {errors}"


def test_temp_file_expiration_cleanup_and_perm_upload_not_blocked(isolated_client, isolated_app):
    from app.extensions import db
    from app.models.file_model import FileRepository
    from app.models.user_model import UserRepository
    from app.services.file_service import cleanup_expired_temp_files, get_file_path

    pdf_bytes = make_unique_pdf("temp_expiry_token")
    resp = isolated_client.post(
        "/api/files/temp-upload",
        data={"pdf": (io.BytesIO(pdf_bytes), "temp_exp.pdf")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    temp_id = resp.get_json()["file"]["id"]

    # Wait briefly for background index
    for _ in range(20):
        if FileRepository.get_by_id(temp_id).index_status == "indexed":
            break
        time.sleep(0.1)

    # Permanent upload of the SAME content should NOT be blocked by a temp upload
    UserRepository.create("admin", "StrongAdminPass123!", is_admin=True)
    login_resp = isolated_client.post("/api/auth/login", json={"username": "admin", "password": "StrongAdminPass123!"})
    headers = {"X-CSRF-Token": login_resp.get_json()["csrf_token"]}
    cat_id = isolated_client.post("/api/categories", json={"name": "PermCat"}, headers=headers).get_json()["category"]["id"]
    perm_resp = isolated_client.post(
        "/api/files/upload",
        data={"pdf": (io.BytesIO(pdf_bytes), "perm.pdf"), "category_id": cat_id},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert perm_resp.status_code == 201

    # Force temp file expiration in the past
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    with db.transaction():
        db.execute("UPDATE files SET expires_at = ? WHERE id = ?", (past, temp_id))

    temp_path = get_file_path(FileRepository.get_by_id(temp_id))
    assert temp_path is not None and temp_path.exists()

    removed = cleanup_expired_temp_files()
    assert removed >= 1
    assert FileRepository.get_by_id(temp_id) is None
    assert not temp_path.exists()
    fts_cnt = db.execute("SELECT COUNT(*) FROM file_index WHERE file_id = ?", (temp_id,)).fetchone()[0]
    assert fts_cnt == 0


def test_job_service_rq_and_fallback(isolated_app):
    from app.services import job_service

    mock_job = MagicMock()
    mock_job.id = "rq-job-123"
    mock_queue = MagicMock()
    mock_queue.enqueue.return_value = mock_job

    with patch.object(job_service, "_get_queue", return_value=mock_queue):
        jid = job_service.enqueue_index_job(1, "/tmp/fake.pdf", redis_url="redis://localhost:6379/0")
        assert jid == "rq-job-123"
        mock_queue.enqueue.assert_called_once()

    # If RQ enqueue raises, falls back to thread without crashing
    mock_queue.enqueue.side_effect = RuntimeError("Redis down")
    with patch.object(job_service, "_get_queue", return_value=mock_queue), \
         patch.object(job_service, "_run_in_thread") as mock_thread:
        jid = job_service.enqueue_index_job(1, "/tmp/fake.pdf", redis_url="redis://localhost:6379/0")
        assert jid is None
        mock_thread.assert_called_once_with(1, "/tmp/fake.pdf")


def test_recover_stale_processing_files_and_seed_admin_idempotent(isolated_app):
    from app.models.category_model import CategoryRepository
    from app.models.file_model import FileRepository
    from app.models.user_model import UserRepository
    from app.services.job_service import recover_stale_processing_files

    cat = CategoryRepository.create("RecoverCat")
    f = FileRepository.create("stuck.pdf", "stuck.pdf", cat.id, False, "h_stuck", 100, None, None)
    FileRepository.update_index_status(f.id, "processing")
    assert FileRepository.get_by_id(f.id).index_status == "processing"

    recovered = recover_stale_processing_files()
    assert recovered == 1
    updated = FileRepository.get_by_id(f.id)
    assert updated.index_status == "failed"
    assert "interrupted" in (updated.index_error or "").lower()

    # seed_admin is idempotent even if called multiple times
    UserRepository.seed_admin("admin1", "Pass123456!")
    UserRepository.seed_admin("admin1", "Pass123456!")
    assert UserRepository.get_by_username("admin1") is not None
