# FIX_REPORT.md — PDF Search & Management System

This report documents all bugs discovered during the comprehensive audit and the fixes implemented and verified.

---

## Previously Documented Fixes (Baseline)
- `wsgi.py`: `load_dotenv()` added before `get_config()`.
- `app/api/search.py`: Replaced invalid `body.get("file_id", type=int)` with `int(body.get("file_id"))` + exception handling.
- `app/extensions.py`: Added `threading.RLock` to `Database` and `reset()` to `_InMemoryRateLimiter`.
- `docker-compose.yml`: Fixed RQ worker command.

---

## New Fixes Implemented

### Fix 1: `TestingConfig` used `/tmp/test_*` paths (Windows `PermissionError`)
- **Root Cause**: `app/config.py` hardcoded `/tmp/test_uploads`, `/tmp/test_temp`, and `/tmp/test_cache`, which failed with `PermissionError` on Windows.
- **Files Modified**: `app/config.py`
- **Fix**: Switched `TestingConfig` storage paths to `os.path.join(tempfile.gettempdir(), ...)`.
- **Regression Test**: `tests/test_core.py` (all 36 tests) and `tests/conftest.py` (`isolated_app`).

### Fix 2: Duplicate log handlers on repeated `create_app()` calls
- **Root Cause**: `configure_logging()` in `app/utils/logging_config.py` appended new `StreamHandler` and `RotatingFileHandler` instances to the root logger every time `create_app()` was called.
- **Files Modified**: `app/utils/logging_config.py`
- **Fix**: Tagged app-owned handlers with `_pdf_system_handler = True` and removed prior app handlers before attaching new ones.

### Fix 3: `Config` evaluated `os.getenv()` only at import time
- **Root Cause**: `Config` class attributes read `os.getenv()` once when `app.config` was imported, ignoring subsequent `load_dotenv()` or environment updates.
- **Files Modified**: `app/config.py`
- **Fix**: Added `Config.__init__` to refresh environment-backed attributes at instantiation time.

### Fix 4: Stored XSS in FTS5 search snippets and DOM XSS in templates
- **Root Cause**: `search_service.py` passed `<mark>`/`</mark>` directly to SQLite `snippet()` and `templates/search.html` rendered `item.snippet` via `innerHTML`, allowing HTML/JS inside PDF text to execute. Additionally, `select.html`, `delete.html`, and `admin.html` interpolated filenames/categories into inline `onclick` attributes, and `app.js` `showToast()` used `innerHTML`.
- **Files Modified**: `app/services/search_service.py`, `static/js/app.js`, `templates/select.html`, `templates/delete.html`, `templates/admin.html`
- **Fix**: Used control-character sentinels (`\x01MS\x01` / `\x01ME\x01`) in `snippet()`, escaped HTML via `html.escape(..., quote=True)`, then restored `<mark>`/`</mark>`. Replaced inline `onclick` string interpolation with `data-*` attributes and `addEventListener`. Updated `showToast()` to use `textContent`.
- **Regression Test**: `tests/test_api_security.py::test_xss_payload_in_pdf_is_escaped_in_snippet`.

### Fix 5: Missing CSRF protection and security headers
- **Root Cause**: Session-authenticated state-changing endpoints lacked CSRF validation, `login_user()` did not clear prior session state (session fixation), and Flask responses lacked `X-Content-Type-Options`, `X-Frame-Options`, and `Referrer-Policy` headers.
- **Files Modified**: `app/utils/auth.py`, `app/__init__.py`, `app/views.py`, `app/api/auth.py`, `app/config.py`, `static/js/app.js`, all HTML templates in `templates/`
- **Fix**: Added session-bound `csrf_token` generation and constant-time validation (`hmac.compare_digest`) in `@app.before_request` for authenticated `/api/*` mutations (exempting read-only `/api/search/`). Added `session.clear()` in `login_user()`, `@app.after_request` security headers, `<meta name="csrf-token">` in templates, and automatic `X-CSRF-Token` injection in `static/js/app.js`.
- **Regression Test**: `tests/test_api_security.py::test_csrf_enforced_on_authenticated_mutations`, `test_security_headers_present`.

### Fix 6: Database connection cleanup, SQLite busy timeout, and rate-limiter pruning
- **Root Cause**: `Database._teardown()` checked `if self._shared_conn is not None:` instead of `DATABASE_PATH == ":memory:"`, which could skip closing file-backed connections. `sqlite3.connect` also used the default 5s timeout. `_InMemoryRateLimiter` never pruned expired buckets.
- **Files Modified**: `app/extensions.py`
- **Fix**: Fixed `_teardown()` condition, set `timeout=30.0` and `PRAGMA busy_timeout=30000`, added `reset_memory_db()`, and added bucket pruning in `_InMemoryRateLimiter.check()`.
- **Regression Test**: `tests/test_db_jobs_concurrency.py::test_sqlite_wal_and_foreign_keys_enabled`, `test_concurrent_reads_and_writes`.

### Fix 7: Indexing stuck in `processing`, encrypted PDFs, and orphaned upload files
- **Root Cause**: `index_file()` only caught `PDFExtractionError`, leaving `index_status='processing'` on DB/unexpected errors. Encrypted PDFs were not explicitly rejected. `save_uploaded_file()` could leave an orphaned file on disk if `FileRepository.create()` failed. `FileRepository.get_by_hash()` blocked permanent uploads if an identical temporary file existed.
- **Files Modified**: `app/services/pdf_service.py`, `app/services/file_service.py`, `app/models/file_model.py`
- **Fix**: Wrapped all of `index_file()` in `try/except` to record `index_status='failed'`. Added explicit `doc.needs_pass` / `reader.is_encrypted` checks. Unlinked disk file on DB insert failure. Scoped `get_by_hash()` to `is_temp = 0`.
- **Regression Test**: `tests/test_pdf_and_search.py::test_corrupted_and_encrypted_pdfs_fail_cleanly`, `tests/test_db_jobs_concurrency.py::test_idempotent_reindexing_and_failure_status`, `test_temp_file_expiration_cleanup_and_perm_upload_not_blocked`.

### Fix 8: Searching temporary uploads from `/temp-upload` & category-wide error handling
- **Root Cause**: `templates/search.html` only loaded permanent files (`all=1`) into `#fileSelect`, so clicking "Search This Document" on a temporary upload failed to select the file. `searchAcrossAllCategories()` also swallowed HTTP 400 syntax errors.
- **Files Modified**: `app/api/files.py`, `templates/search.html`
- **Fix**: Added `original_name`, `category_slug`, and `is_temp` to `GET /api/files/<id>/status`; updated `search.html` to fetch `/api/files/<id>/status` when `file_id` is not in `#fileSelect`, and surfaced 400 errors in `searchAcrossAllCategories()`.

### Fix 9: Error response consistency and information leakage
- **Root Cause**: `app/__init__.py` error handlers omitted `"success": False` and leaked `str(e)` on 400; `categories.py` leaked `OSError` in 500; `search_service.py` leaked raw SQLite FTS5 error messages.
- **Files Modified**: `app/__init__.py`, `app/api/categories.py`, `app/services/search_service.py`, `app/api/search.py`
- **Fix**: Standardized JSON error responses and replaced raw internal error strings with safe messages.

### Fix 10: Nginx `limit_req_zone` ordering, Docker Compose worker dependencies, and `.gitignore`
- **Root Cause**: `docker/nginx.conf` defined `limit_req_zone` after `server {}` and omitted `Host`/`X-Forwarded-Proto` in `/api/auth/login`. `docker-compose.yml` worker lacked `service_healthy` condition and `pdf_logs` volume. `.gitignore` did not ignore `.env` or SQLite WAL files.
- **Files Modified**: `docker/nginx.conf`, `docker-compose.yml`, `.gitignore`
