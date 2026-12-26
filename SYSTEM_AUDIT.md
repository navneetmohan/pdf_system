# System Audit Report — PDF Search & Management System

## 1. Architecture Analysis

The application is a modular Flask web application backed by SQLite (WAL mode + FTS5) and local filesystem storage, with optional Redis/RQ background job execution and an in-process daemon-thread fallback.

### Execution Flow Map

1. **Application Initialization (`wsgi.py`, `app/__init__.py`, `app/config.py`)**:
   - `wsgi.py` loads `.env` via `load_dotenv()`, resolves `Config` via `get_config()`, calls `create_app(config)`, and seeds the initial admin user via `UserRepository.seed_admin()`.
   - `create_app()` configures structured JSON/text logging, initializes `Database` and `_InMemoryRateLimiter`, ensures storage directories exist, initializes the SQLite schema (`users`, `categories`, `files`, `file_index`, `audit_log`, `schema_version`), registers 4 API blueprints (`/api/auth`, `/api/files`, `/api/search`, `/api/categories`) + `views_bp`, and attaches security hooks and error handlers.
2. **Authentication & Session Management (`app/api/auth.py`, `app/utils/auth.py`, `app/models/user_model.py`)**:
   - Passwords are hashed with `pbkdf2:sha256:600000`.
   - Login is rate-limited (10/min per IP) and stores `user_id`, `username`, `is_admin`, and `csrf_token` in Flask's signed cookie session.
3. **PDF Upload & Validation (`app/api/files.py`, `app/services/file_service.py`, `app/services/pdf_service.py`)**:
   - Permanent uploads (`POST /api/files/upload`, admin-only) and temporary uploads (`POST /api/files/temp-upload`, public, 5/min per IP, 14h expiry).
   - Validates extension (`.pdf`), magic bytes (`%PDF-`), minimum size (`>= 128` bytes), and `MAX_CONTENT_LENGTH` (default 32 MB).
   - Computes SHA-256 hash for permanent-upload deduplication (`is_temp = 0`) and stores files with UUID-prefixed `secure_filename()` names.
4. **Extraction, Persistence, & Background Indexing (`app/services/job_service.py`, `app/services/pdf_service.py`)**:
   - `enqueue_index_job()` dispatches `_index_job_task` to RQ (`pdf_indexing` queue) when Redis is reachable, or falls back to a daemon `threading.Thread` with `app.app_context()`.
   - `index_file()` uses PyMuPDF (`fitz`) with `pypdf` fallback, skips blank pages, replaces `file_index` rows idempotently inside a transaction, and updates `files.index_status` (`pending` -> `processing` -> `indexed` or `failed`).
5. **Search & Serving (`app/api/search.py`, `app/services/search_service.py`, `app/api/files.py`)**:
   - FTS5 `unicode61 remove_diacritics 2` virtual table with `bm25(file_index, 0, 0, 10)` ranking and `snippet()` excerpt generation.
   - `GET /api/files/<id>/serve` streams PDF bytes with `Content-Type: application/pdf`.
6. **Category Management & Temp Expiration (`app/api/categories.py`, `app/models/category_model.py`)**:
   - Categories map to `slugify(name)` subdirectories under `UPLOAD_FOLDER`. Deletion purges FTS5 entries, cascades `files` rows, and removes the category directory.
   - Expired temp files (`is_temp = 1` and `expires_at < now`) are cleaned up lazily on `/api/files/*` requests via `cleanup_expired_temp_files()`.

## 2. Identified Defects & Reliability Issues

| ID | Area | Finding | Status |
|----|------|---------|--------|
| A-01 | Testing / Config | `TestingConfig` hardcoded `/tmp/test_*` paths, causing `PermissionError` on Windows. | Fixed |
| A-02 | Logging | `configure_logging()` appended duplicate handlers on repeated `create_app()` calls. | Fixed |
| A-03 | Database | `Database._teardown()` skipped closing `_db_conn` when `_shared_conn` was non-None; missing `timeout=30.0` / `PRAGMA busy_timeout=30000`. | Fixed |
| A-04 | Config | `Config` evaluated `os.getenv()` only at class import time rather than instantiation. | Fixed |
| A-05 | Indexing | `index_file()` only caught `PDFExtractionError`, leaving `index_status='processing'` if DB transaction failed; encrypted PDFs were not explicitly rejected. | Fixed |
| A-06 | Storage / DB | `save_uploaded_file()` could leave orphaned files on disk if `FileRepository.create()` failed; `get_by_hash()` blocked permanent uploads when an identical temp file existed. | Fixed |
| A-07 | Frontend / UX | Searching a temporary upload via `/search?file_id=<id>` failed because `fileSelect` only loaded permanent files (`all=1`). | Fixed |
| A-08 | Frontend / Search | `searchAcrossAllCategories()` swallowed HTTP 400 syntax errors instead of surfacing them. | Fixed |
| A-09 | Docker / Nginx | `docker/nginx.conf` placed `limit_req_zone` after `server {}` (invalid order) and omitted `Host`/`X-Forwarded-Proto` headers on `/api/auth/login`. | Fixed |
| A-10 | Docker Compose | `worker` service lacked `condition: service_healthy` on `redis` and `pdf_logs` volume mount. | Fixed |
| A-11 | Error Responses | `app/__init__.py` error handlers returned inconsistent JSON shape (`{"error": ...}` without `"success": false`) and leaked `str(e)` on 400. | Fixed |
| A-12 | Rate Limiter | `_InMemoryRateLimiter` is process-local (effective limit scales by Gunicorn worker count) and did not prune expired buckets. | Pruning added; Redis-backed limiter noted for multi-worker scale |
