"""
API, Authentication, Authorization, CSRF, XSS, and Security Tests.
"""
import io
import time
import uuid

from tests.conftest import make_pdf, make_unique_pdf


def _seed_and_login(client, csrf=True):
    from app.models.user_model import UserRepository
    if not UserRepository.get_by_username("admin"):
        UserRepository.create("admin", "StrongAdminPass123!", is_admin=True)
    resp = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "StrongAdminPass123!"},
    )
    assert resp.status_code == 200
    token = resp.get_json().get("csrf_token")
    headers = {"X-CSRF-Token": token} if csrf and token else {}
    return headers


# ── Authentication & Authorization ────────────────────────────────────────────

def test_login_validation_edge_cases(isolated_client):
    # Empty body
    assert isolated_client.post("/api/auth/login", data="").status_code == 400
    # Malformed JSON
    resp = isolated_client.post(
        "/api/auth/login",
        data="{bad json",
        content_type="application/json",
    )
    assert resp.status_code == 400
    # Missing password
    assert isolated_client.post("/api/auth/login", json={"username": "admin"}).status_code == 400
    # Missing username
    assert isolated_client.post("/api/auth/login", json={"password": "secret"}).status_code == 400


def test_login_rate_limiting(isolated_client):
    for _ in range(10):
        resp = isolated_client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "wrong"},
        )
        assert resp.status_code == 401
    # 11th attempt within 60s must be rate-limited
    resp = isolated_client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "wrong"},
    )
    assert resp.status_code == 429


def test_non_admin_user_rejected_from_admin_endpoints(isolated_client):
    from app.models.user_model import UserRepository
    UserRepository.create("viewer", "ViewerPass123!", is_admin=False)
    resp = isolated_client.post(
        "/api/auth/login",
        json={"username": "viewer", "password": "ViewerPass123!"},
    )
    assert resp.status_code == 200
    token = resp.get_json()["csrf_token"]
    headers = {"X-CSRF-Token": token}

    assert isolated_client.post("/api/categories", json={"name": "Hack"}, headers=headers).status_code == 401
    assert isolated_client.delete("/api/categories/1", headers=headers).status_code == 401
    assert isolated_client.delete("/api/files/1", headers=headers).status_code == 401


# ── CSRF Protection ───────────────────────────────────────────────────────────

def test_csrf_enforced_on_authenticated_mutations(isolated_client):
    headers = _seed_and_login(isolated_client, csrf=True)

    # Missing CSRF token -> 403
    resp = isolated_client.post("/api/categories", json={"name": "NoCSRF"})
    assert resp.status_code == 403
    assert resp.get_json()["success"] is False

    # Wrong CSRF token -> 403
    resp = isolated_client.post(
        "/api/categories",
        json={"name": "BadCSRF"},
        headers={"X-CSRF-Token": "wrong-token"},
    )
    assert resp.status_code == 403

    # Valid CSRF token -> 201
    resp = isolated_client.post(
        "/api/categories",
        json={"name": "ValidCSRF"},
        headers=headers,
    )
    assert resp.status_code == 201
    cat_id = resp.get_json()["category"]["id"]

    # DELETE without CSRF -> 403, with CSRF -> 200
    assert isolated_client.delete(f"/api/categories/{cat_id}").status_code == 403
    assert isolated_client.delete(f"/api/categories/{cat_id}", headers=headers).status_code == 200

    # Logout without CSRF -> 403, with CSRF -> 200
    assert isolated_client.post("/api/auth/logout").status_code == 403
    assert isolated_client.post("/api/auth/logout", headers=headers).status_code == 200


# ── Security Headers ──────────────────────────────────────────────────────────

def test_security_headers_present(isolated_client):
    resp = isolated_client.get("/api/auth/me")
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


# ── File Upload Security & Validation ─────────────────────────────────────────

def test_upload_empty_and_oversized_and_traversal_filename(isolated_client, isolated_app):
    headers = _seed_and_login(isolated_client)
    cat_resp = isolated_client.post("/api/categories", json={"name": "SecCat"}, headers=headers)
    cat_id = cat_resp.get_json()["category"]["id"]

    # Empty file
    resp = isolated_client.post(
        "/api/files/upload",
        data={"pdf": (io.BytesIO(b""), "empty.pdf"), "category_id": cat_id},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert resp.status_code == 400

    # Traversal filename -> sanitized by secure_filename
    pdf = make_unique_pdf("traversal_check")
    resp = isolated_client.post(
        "/api/files/upload",
        data={"pdf": (io.BytesIO(pdf), "../../etc/passwd.pdf"), "category_id": cat_id},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert resp.status_code == 201
    saved = resp.get_json()["file"]
    assert ".." not in saved["filename"]
    assert "/" not in saved["filename"]
    assert "\\" not in saved["filename"]

    # Oversized upload -> 413
    isolated_app.config["MAX_CONTENT_LENGTH"] = 512
    big_pdf = make_pdf(["A" * 2000])
    resp = isolated_client.post(
        "/api/files/upload",
        data={"pdf": (io.BytesIO(big_pdf), "big.pdf"), "category_id": cat_id},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert resp.status_code == 413
    assert resp.get_json()["success"] is False


# ── XSS Prevention in Search Snippets ─────────────────────────────────────────

def test_xss_payload_in_pdf_is_escaped_in_snippet(isolated_client):
    headers = _seed_and_login(isolated_client)
    cat_resp = isolated_client.post("/api/categories", json={"name": "XSSCat"}, headers=headers)
    cat_id = cat_resp.get_json()["category"]["id"]

    xss_pdf = make_pdf(["Alert payload <script>alert('xss')</script> and <img src=x onerror=alert(1)>."])
    resp = isolated_client.post(
        "/api/files/upload",
        data={"pdf": (io.BytesIO(xss_pdf), "xss.pdf"), "category_id": cat_id},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert resp.status_code == 201
    file_id = resp.get_json()["file"]["id"]

    for _ in range(20):
        st = isolated_client.get(f"/api/files/{file_id}/status").get_json()
        if st["index_status"] == "indexed":
            break
        time.sleep(0.2)

    s_resp = isolated_client.post(
        "/api/search/file",
        json={"file_id": file_id, "query": "payload"},
    )
    assert s_resp.status_code == 200
    snippet = s_resp.get_json()["results"][0]["snippet"]
    assert "<script>" not in snippet
    assert "<img" not in snippet
    assert "&lt;script&gt;" in snippet
    assert "<mark>payload</mark>" in snippet


def test_serve_file_with_relative_temp_folder(isolated_client, isolated_app, tmp_path, monkeypatch):
    """Regression: relative TEMP_UPLOAD_FOLDER must resolve against CWD, not app.root_path."""
    monkeypatch.chdir(tmp_path)
    isolated_app.config["TEMP_UPLOAD_FOLDER"] = "rel_temp"

    pdf = make_unique_pdf("relative_serve_test")
    resp = isolated_client.post(
        "/api/files/temp-upload",
        data={"pdf": (io.BytesIO(pdf), "rel_test.pdf")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    file_id = resp.get_json()["file"]["id"]

    serve_resp = isolated_client.get(f"/api/files/{file_id}/serve")
    assert serve_resp.status_code == 200
    assert serve_resp.content_type == "application/pdf"
    assert serve_resp.data.startswith(b"%PDF-")
