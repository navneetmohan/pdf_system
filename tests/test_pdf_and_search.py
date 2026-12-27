"""
PDF Extraction & SQLite FTS5 Search Engine Tests.
Covers single/multi-page, large, blank, image-only, rotated, unicode, tables,
encrypted, and corrupted PDFs, plus FTS5 BM25 ranking, boolean ops, and edge cases.
"""
import io
import time

import pytest

from tests.conftest import make_pdf


def _login_and_cat(client, cat_name="PDFSearchCat"):
    from app.models.user_model import UserRepository
    if not UserRepository.get_by_username("admin"):
        UserRepository.create("admin", "StrongAdminPass123!", is_admin=True)
    resp = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "StrongAdminPass123!"},
    )
    token = resp.get_json()["csrf_token"]
    headers = {"X-CSRF-Token": token}
    cat_resp = client.post("/api/categories", json={"name": cat_name}, headers=headers)
    return headers, cat_resp.get_json()["category"]["id"]


def _upload_wait(client, headers, cat_id, pdf_bytes, name):
    resp = client.post(
        "/api/files/upload",
        data={"pdf": (io.BytesIO(pdf_bytes), name), "category_id": cat_id},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert resp.status_code == 201, resp.get_json()
    file_id = resp.get_json()["file"]["id"]
    for _ in range(30):
        st = client.get(f"/api/files/{file_id}/status").get_json()
        if st["index_status"] in ("indexed", "failed"):
            return file_id, st
        time.sleep(0.2)
    pytest.fail(f"Timeout waiting for file {file_id}")


def test_multipage_page_number_preservation(isolated_client):
    headers, cat_id = _login_and_cat(isolated_client, "MultiPageCat")
    pages = [
        "Page one discusses architecture overview.",
        "Page two covers database schema details.",
        "Page three explains quantum calibration protocol.",
    ]
    file_id, st = _upload_wait(isolated_client, headers, cat_id, make_pdf(pages), "multi.pdf")
    assert st["index_status"] == "indexed"
    assert st["page_count"] == 3

    res = isolated_client.post(
        "/api/search/file",
        json={"file_id": file_id, "query": "quantum calibration"},
    ).get_json()
    assert res["total"] == 1
    assert res["results"][0]["page"] == 3


def test_empty_blank_and_image_only_pdfs(isolated_client):
    headers, cat_id = _login_and_cat(isolated_client, "BlankImgCat")

    # Blank page PDF
    blank_id, blank_st = _upload_wait(isolated_client, headers, cat_id, make_pdf([""]), "blank.pdf")
    assert blank_st["index_status"] == "indexed"
    assert blank_st["page_count"] == 1
    s = isolated_client.post("/api/search/file", json={"file_id": blank_id, "query": "anything"}).get_json()
    assert s["total"] == 0

    # Image-only (scanned) PDF
    img_id, img_st = _upload_wait(
        isolated_client, headers, cat_id, make_pdf(["ignored"], image_only=True), "scan.pdf"
    )
    assert img_st["index_status"] == "indexed"
    assert img_st["page_count"] == 1


def test_rotated_unicode_and_table_pdfs(isolated_client):
    headers, cat_id = _login_and_cat(isolated_client, "RotatedUniCat")

    # Rotated 90 degrees
    rot_id, rot_st = _upload_wait(
        isolated_client,
        headers,
        cat_id,
        make_pdf(["Rotated turbine maintenance checklist."], rotate=90),
        "rotated.pdf",
    )
    assert rot_st["index_status"] == "indexed"
    r1 = isolated_client.post("/api/search/file", json={"file_id": rot_id, "query": "turbine"}).get_json()
    assert r1["total"] == 1

    # Unicode + diacritic folding (résumé -> resume) + table-like columns
    uni_pdf = make_pdf([
        "Candidate résumé for Zürich engineering role.\nCol1\tCol2\tCol3\nVal1\tVal2\tVal3"
    ])
    uni_id, uni_st = _upload_wait(isolated_client, headers, cat_id, uni_pdf, "unicode.pdf")
    assert uni_st["index_status"] == "indexed"
    r2 = isolated_client.post("/api/search/file", json={"file_id": uni_id, "query": "resume"}).get_json()
    assert r2["total"] == 1


def test_corrupted_and_encrypted_pdfs_fail_cleanly(isolated_client):
    from app.extensions import db
    headers, cat_id = _login_and_cat(isolated_client, "FailPdfCat")

    # Corrupted PDF (valid magic header, invalid body)
    corrupt_bytes = b"%PDF-1.4\n" + b"corrupted_garbage_bytes" * 20
    corrupt_id, corrupt_st = _upload_wait(isolated_client, headers, cat_id, corrupt_bytes, "corrupt.pdf")
    assert corrupt_st["index_status"] == "failed"
    assert corrupt_st["index_error"]
    # Search returns 422
    s1 = isolated_client.post("/api/search/file", json={"file_id": corrupt_id, "query": "test"})
    assert s1.status_code == 422
    # No partial FTS entries
    cnt = db.execute("SELECT COUNT(*) FROM file_index WHERE file_id = ?", (corrupt_id,)).fetchone()[0]
    assert cnt == 0

    # Password-protected PDF
    enc_bytes = make_pdf(["Secret encrypted content"], encrypt_password="secret")
    enc_id, enc_st = _upload_wait(isolated_client, headers, cat_id, enc_bytes, "encrypted.pdf")
    assert enc_st["index_status"] == "failed"
    assert "password" in (enc_st["index_error"] or "").lower()


def test_search_boolean_prefix_bm25_and_malformed_queries(isolated_client):
    headers, cat_id = _login_and_cat(isolated_client, "CorpusCat")

    # Corpus with known relevance differences
    doc_high = make_pdf(["flask flask flask database migration guide", "second page"])
    doc_low = make_pdf(["general python notes mentioning flask once"])
    id_high, _ = _upload_wait(isolated_client, headers, cat_id, doc_high, "high.pdf")
    _upload_wait(isolated_client, headers, cat_id, doc_low, "low.pdf")

    # BM25 ranking: doc_high should rank first (lower negative bm25 score)
    r_bm25 = isolated_client.post("/api/search/category", json={"category_id": cat_id, "query": "flask"}).get_json()
    assert r_bm25["total"] == 2
    assert r_bm25["results"][0]["file_id"] == id_high
    assert r_bm25["results"][0]["rank"] <= r_bm25["results"][1]["rank"]

    # Prefix search
    r_pref = isolated_client.post("/api/search/category", json={"category_id": cat_id, "query": "migrat*"}).get_json()
    assert r_pref["total"] == 1

    # Boolean AND / OR / NOT
    r_and = isolated_client.post("/api/search/category", json={"category_id": cat_id, "query": "flask AND migration"}).get_json()
    assert r_and["total"] == 1
    r_or = isolated_client.post("/api/search/category", json={"category_id": cat_id, "query": "migration OR python"}).get_json()
    assert r_or["total"] == 2
    r_not = isolated_client.post("/api/search/category", json={"category_id": cat_id, "query": "flask NOT python"}).get_json()
    assert r_not["total"] == 1

    # Malformed FTS5 queries -> 400 without 500
    for bad_q in ['"unclosed phrase', "AND", "C++", "   "]:
        resp = isolated_client.post("/api/search/category", json={"category_id": cat_id, "query": bad_q})
        assert resp.status_code == 400

    # Extremely long query (>500 chars) -> 400
    resp_long = isolated_client.post("/api/search/category", json={"category_id": cat_id, "query": "a" * 501})
    assert resp_long.status_code == 400

    # Invalid pagination -> 400
    assert isolated_client.post("/api/search/category", json={"category_id": cat_id, "query": "flask", "page": 0}).status_code == 400
    assert isolated_client.post("/api/search/category", json={"category_id": cat_id, "query": "flask", "page_size": 101}).status_code == 400


def test_serve_file_with_query_highlights_pdf(isolated_client):
    """GET /api/files/<id>/serve?q=... embeds PDF highlight annotations for searched terms."""
    import fitz
    headers, cat_id = _login_and_cat(isolated_client, "HighlightCat")
    pdf_bytes = make_pdf(["The CFA acronym appears here and CFA again."])
    file_id, st = _upload_wait(isolated_client, headers, cat_id, pdf_bytes, "acronym.pdf")
    assert st["index_status"] == "indexed"

    # With ?q=CFA -> PDF contains highlight annotations
    resp_hl = isolated_client.get(f"/api/files/{file_id}/serve?q=CFA")
    assert resp_hl.status_code == 200
    assert resp_hl.content_type == "application/pdf"
    doc_hl = fitz.open(stream=resp_hl.data, filetype="pdf")
    page_hl = doc_hl[0]
    annot_types = [a.type[1] for a in page_hl.annots()]
    doc_hl.close()
    assert len(annot_types) >= 2
    assert all(t == "Highlight" for t in annot_types)

    # Without ?q -> original PDF has 0 annotations
    resp_orig = isolated_client.get(f"/api/files/{file_id}/serve")
    assert resp_orig.status_code == 200
    doc_orig = fitz.open(stream=resp_orig.data, filetype="pdf")
    page_orig = doc_orig[0]
    assert len(list(page_orig.annots())) == 0
    doc_orig.close()
