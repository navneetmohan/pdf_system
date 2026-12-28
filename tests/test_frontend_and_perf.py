"""
Frontend Route, Static Asset, and Performance/Stress Benchmark Tests.
"""
import io
import time

from tests.conftest import make_pdf


def test_frontend_routes_and_auth_redirects(isolated_client):
    from app.models.user_model import UserRepository

    expected_headings = {
        "/": "PDF System",
        "/search": "What are you looking for?",
        "/select": "Your Workspace",
        "/temp-upload": "Bring your documents in.",
        "/login": "Welcome back.",
    }

    # Public pages return 200 and include CSRF meta, confirmModal, and app.js + effects.js
    for route, heading in expected_headings.items():
        resp = isolated_client.get(route)
        assert resp.status_code == 200, f"Route {route} failed"
        html = resp.get_data(as_text=True)
        assert 'name="csrf-token"' in html
        assert 'id="confirmModal"' in html
        assert "/static/style.css" in html
        assert "/static/js/app.js" in html
        assert "/static/js/effects.js" in html
        assert heading in html

    # Editorial homepage includes TechText wordmark and expected sections
    home_html = isolated_client.get("/").get_data(as_text=True)
    assert 'id="techTextWordmark"' in home_html
    assert "/static/css/TechText.css" in home_html
    assert "/static/js/tech-text.js" in home_html
    assert "Make room for clarity." in home_html

    # Temp upload page reflects configured retention hours and max upload size
    temp_html = isolated_client.get("/temp-upload").get_data(as_text=True)
    assert "14 hours" in temp_html
    assert "32 MB" in temp_html

    # Admin pages redirect to /login when unauthenticated
    for admin_route in ["/admin", "/upload", "/delete"]:
        resp = isolated_client.get(admin_route, follow_redirects=False)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]

    # Static assets
    for asset in [
        "/static/style.css",
        "/static/css/TechText.css",
        "/static/js/app.js",
        "/static/js/effects.js",
        "/static/js/tech-text.js",
        "/static/js/logout.js",
    ]:
        resp = isolated_client.get(asset)
        assert resp.status_code == 200

    # Admin pages return 200 when logged in
    UserRepository.create("admin", "StrongAdminPass123!", is_admin=True)
    isolated_client.post("/api/auth/login", json={"username": "admin", "password": "StrongAdminPass123!"})
    admin_headings = {
        "/admin": "Administration",
        "/upload": "Bring your documents in.",
        "/delete": "Manage Files",
    }
    for admin_route, heading in admin_headings.items():
        resp = isolated_client.get(admin_route)
        assert resp.status_code == 200
        assert heading in resp.get_data(as_text=True)


def test_performance_large_pdf_indexing_and_search_latency(isolated_client):
    from app.models.user_model import UserRepository

    UserRepository.create("admin", "StrongAdminPass123!", is_admin=True)
    login_resp = isolated_client.post("/api/auth/login", json={"username": "admin", "password": "StrongAdminPass123!"})
    headers = {"X-CSRF-Token": login_resp.get_json()["csrf_token"]}
    cat_id = isolated_client.post("/api/categories", json={"name": "PerfCat"}, headers=headers).get_json()["category"]["id"]

    # 50-page PDF
    pages = [f"Page {i} benchmark performance document content keyword_{i % 5}." for i in range(1, 51)]
    pdf_bytes = make_pdf(pages)

    t0 = time.perf_counter()
    up_resp = isolated_client.post(
        "/api/files/upload",
        data={"pdf": (io.BytesIO(pdf_bytes), "large_50p.pdf"), "category_id": cat_id},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert up_resp.status_code == 201
    file_id = up_resp.get_json()["file"]["id"]

    for _ in range(50):
        st = isolated_client.get(f"/api/files/{file_id}/status").get_json()
        if st["index_status"] == "indexed":
            break
        time.sleep(0.1)
    index_elapsed = time.perf_counter() - t0
    assert st["index_status"] == "indexed"
    assert st["page_count"] == 50

    # Measure 20 repeated search queries
    t_search_start = time.perf_counter()
    for _ in range(20):
        sr = isolated_client.post("/api/search/file", json={"file_id": file_id, "query": "keyword_3"})
        assert sr.status_code == 200
        assert sr.get_json()["total"] == 10
    search_avg_ms = ((time.perf_counter() - t_search_start) / 20) * 1000

    assert index_elapsed < 10.0, f"50-page indexing too slow: {index_elapsed:.2f}s"
    assert search_avg_ms < 200.0, f"Average search latency too high: {search_avg_ms:.2f}ms"
