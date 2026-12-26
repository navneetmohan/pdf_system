# Test Report — PDF Search & Management System

## 1. Test Execution Summary

| Suite / Check | Result | Details |
|---------------|--------|---------|
| Baseline `pytest tests/test_core.py -v` | **20 passed, 16 failed** | Failed due to Windows `PermissionError` on `/tmp/test_uploads` in `TestingConfig`. |
| Final `pytest tests/ -v` | **56 passed, 0 failed, 0 skipped** | Executed after all fixes across 5 test modules (`18.15s`). |
| Static Syntax (`python -m compileall -q app tests wsgi.py gunicorn.conf.py`) | **PASSED** | Exit code 0 across all Python modules. |
| Line Coverage (`trace` over `app/`) | **82.3% (835 / 1015 statements)** | Measured with Python's built-in `trace` module (`pytest-cov` not installed). |
| Docker Build & Compose Stack (`docker --version`) | **BLOCKED** | `docker` CLI is not installed/available in this environment (`CommandNotFoundException`). |
| Dependency Vulnerability Scan (`pip-audit`) | **BLOCKED** | `pip-audit` is not installed and sandbox has no network access. |

## 2. Test Modules Executed (56 Passed)

1. **`tests/test_core.py` (36 passed)**:
   - Schema creation, login/logout/me, category CRUD & cascade deletion, permanent & temporary file uploads, extension & magic-byte validation, file listing (`category_id`, `all=1`, `temp=1`), file serving, deletion, duplicate rejection, and FTS5 search/phrase/pagination/category-scoped search.
2. **`tests/test_api_security.py` (7 passed)**:
   - Malformed JSON/empty body/missing fields, login rate limiting (429 after 10/min), non-admin rejection (401), CSRF enforcement on authenticated mutations (403 without/wrong token, 201/200 with valid token), security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`), empty/oversized (413)/traversal filename sanitization, and XSS payload escaping in search snippets (`<script>` escaped while `<mark>` preserved).
3. **`tests/test_pdf_and_search.py` (5 passed)**:
   - Multi-page page number preservation, blank/empty & image-only scanned PDFs, rotated (90°) & Unicode/diacritic folding (`résumé` -> `resume`) & table text, corrupted & AES-256 encrypted PDFs failing cleanly (`failed` status, 422 on search, 0 partial FTS5 rows), and BM25 ranking order, prefix (`migrat*`), boolean (`AND`/`OR`/`NOT`), malformed FTS5 queries (400), >500-char queries (400), and invalid pagination (400).
4. **`tests/test_db_jobs_concurrency.py` (6 passed)**:
   - File-backed SQLite WAL mode (`journal_mode=wal`, `foreign_keys=1`), transaction rollback on error, idempotent re-indexing & failure status recovery, multi-threaded concurrent indexing + concurrent searches (0 errors), temporary upload expiration & cleanup (`cleanup_expired_temp_files()`), permanent upload not blocked by identical temp upload, and `job_service` RQ enqueue mocking + thread fallback.
5. **`tests/test_frontend_and_perf.py` (2 passed)**:
   - All public routes (`/`, `/search`, `/select`, `/temp-upload`, `/login`), admin route auth redirects (`/admin`, `/upload`, `/delete`), CSRF meta tags, static assets (`/static/style.css`, `/static/js/app.js`, `/static/js/logout.js`), and 50-page PDF indexing + 20-query search latency benchmark.

## 3. Coverage Breakdown (`app/`)

Measured via Python `trace.Trace` across `app/` (`835 / 1015` executable statements, **82.3%**):

| Module | Covered / Total | Coverage |
|--------|-----------------|----------|
| `app/__init__.py` | 40 / 48 | 83.3% |
| `app/api/auth.py` | 31 / 33 | 93.9% |
| `app/api/categories.py` | 35 / 40 | 87.5% |
| `app/api/files.py` | 60 / 71 | 84.5% |
| `app/api/search.py` | 38 / 45 | 84.4% |
| `app/config.py` | 48 / 86 | 55.8% |
| `app/extensions.py` | 66 / 81 | 81.5% |
| `app/models/category_model.py` | 33 / 35 | 94.3% |
| `app/models/file_model.py` | 53 / 55 | 96.4% |
| `app/models/user_model.py` | 27 / 33 | 81.8% |
| `app/services/file_service.py` | 76 / 87 | 87.4% |
| `app/services/job_service.py` | 27 / 45 | 60.0% |
| `app/services/pdf_service.py` | 52 / 87 | 59.8% |
| `app/services/search_service.py` | 49 / 52 | 94.2% |
| `app/utils/auth.py` | 49 / 54 | 90.7% |
| `app/utils/logging_config.py` | 45 / 49 | 91.8% |
| `app/utils/responses.py` | 13 / 13 | 100.0% |
| `app/utils/validation.py` | 57 / 65 | 87.7% |
| `app/views.py` | 18 / 18 | 100.0% |

*Note: `pdf_service.py` (`pypdf` fallback) and `job_service.py` (`redis`/`rq` live connection) branches were not executed because `pypdf`, `redis`, and `rq` are not installed in `.venv` (PyMuPDF and thread fallback are active).*
