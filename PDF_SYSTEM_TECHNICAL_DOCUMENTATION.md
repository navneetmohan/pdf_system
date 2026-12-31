# Doc Docs (PDF Search & Management System) — Technical Documentation

**Repository:** `pdf_system` (`https://github.com/navneetmohan/pdf_system`)  
**Architecture Style:** Modular Flask Monolith with Server-Rendered Jinja2 Templates, Vanilla JS Frontend, SQLite FTS5 Full-Text Search, and Optional Redis/RQ Asynchronous Worker Queue  

---

## 1. Project Overview

### Application Name and Purpose
**Doc Docs** (internally `pdf_system`) is a web-based PDF document management and full-text search system. It enables users to organize permanent PDFs into categories, upload temporary PDFs for short-term analysis, extract page-level text in the background, and perform ranked full-text searches with highlighted snippets and in-PDF term highlighting.

### Problem Statement
Finding specific information across large collections of PDF documents is slow and error-prone when relying on manual file browsing or basic filename matching. Traditional document stores also struggle to distinguish between permanent institutional knowledge and short-lived working documents.

### Motivation Behind Development
The system was built to provide a lightweight, self-hostable, zero-external-database document intelligence platform that:
- Operates out of the box with a single SQLite database (with FTS5) and optional Redis/RQ scaling.
- Preserves exact page provenance (`page_number`) so users can jump directly to the matching page in the source PDF.
- Enforces production-grade security (magic-byte PDF validation, CSRF protection, PBKDF2-SHA256 password hashing, rate limiting, XSS-safe snippet escaping).

### Objectives
1. Provide a clean, responsive web interface for uploading, categorizing, managing, and searching PDFs.
2. Automatically extract text page-by-page and index it into SQLite FTS5 (`unicode61 remove_diacritics 2`).
3. Support both **permanent category-scoped documents** (admin-managed) and **temporary public uploads** (auto-expiring after `TEMP_FILE_LIFETIME_HOURS`, default 14 hours).
4. Rank search results using `bm25()` and return safe `<mark>`-highlighted snippets plus dynamic PDF annotation highlighting via PyMuPDF.
5. Maintain reliability through WAL-mode SQLite, crash recovery for interrupted indexing jobs, and 59 automated pytest tests.

### Target Audience
- **General Users / Readers:** Search across indexed categories or individual files, browse the workspace, and upload temporary PDFs for quick retrieval.
- **Administrators:** Manage categories, upload permanent documents, monitor indexing status, and delete files or categories.
- **Developers / DevOps Engineers:** Deploy via Gunicorn + Nginx + Redis/RQ in Docker or run locally in development mode.

### Core Capabilities
- **Full-Text Search Engine:** Supports simple keywords, exact `"phrase"` queries, `prefix*` wildcards, and boolean operators (`AND`, `OR`, `NOT`, `NEAR`) via SQLite FTS5.
- **Dual Upload Workflows:** Admin-only permanent uploads with SHA-256 deduplication and public rate-limited temporary uploads with automatic expiration cleanup.
- **In-PDF Term Highlighting:** Dynamically annotates matching search terms in yellow directly on PDF pages when opened via `/api/files/<id>/serve?q=...`.
- **Background Processing:** Asynchronous indexing via Redis Queue (RQ) with automatic fallback to daemon `threading.Thread` when Redis is unavailable.
- **Editorial UI & Motion System:** Warm Editorial Minimalism design system with centralized CSS/JS motion primitives (`motion.css`, `motion.js`) and a custom Canvas wordmark (`tech-text.js`).

### Key Differentiating Features
- **Zero-Config Fallback Architecture:** Automatically degrades from Redis/RQ to in-process threading and from PyMuPDF (`fitz`) to `pypdf` without code changes.
- **Page-Level FTS5 Granularity:** Stores each non-blank page as its own `file_index` row, enabling exact page links (`#page=N`) and page-accurate `bm25()` ranking.
- **Lazy Temp Expiration + Crash Recovery:** Purges expired temporary files on `/api/files/*` requests and recovers stale `processing` records on application startup.

### Overall Application Workflow
1. An administrator creates categories (`POST /api/categories`) and uploads permanent PDFs (`POST /api/files/upload`), or any user uploads a temporary PDF (`POST /api/files/temp-upload`).
2. `file_service.save_uploaded_file()` validates extension and `%PDF-` magic bytes, computes SHA-256 hash, writes the file to disk with a UUID-prefixed name, inserts a `files` record with `index_status='pending'`, and enqueues an indexing job.
3. The background worker (`job_service._index_job_task` → `pdf_service.index_file`) extracts text per page, inserts non-empty pages into `file_index`, and updates `index_status='indexed'`.
4. Users query `/api/search/file` or `/api/search/category`, receive `bm25()`-ranked results with HTML-escaped `<mark>` snippets, and open `/api/files/<id>/serve?q=...#page=N` to view the highlighted PDF.

---

## 2. Technology Stack

| Category | Technology | What It Is | Why Used | Where Implemented | Responsibility |
|---|---|---|---|---|---|
| **Language** | Python 3.12 | General-purpose backend language | Rich PDF/web ecosystem, clean typing | `app/`, `wsgi.py`, `tests/` | Core backend logic, APIs, services, tests |
| **Language** | JavaScript (ES6+) | Browser scripting language | Native DOM manipulation without build step | `static/js/` & inline `<script>` in `templates/` | Fetch API calls, UI state, motion, Canvas wordmark |
| **Language** | HTML5 / CSS3 | Markup and styling standards | Semantic structure, native `<dialog>`, CSS Grid/Vars | `templates/`, `static/style.css`, `static/css/` | Layout, Warm Editorial Minimalism theme, animations |
| **Backend Framework** | Flask `>=3.1.1` | Lightweight WSGI web framework | Blueprint modularity, Jinja2, session cookies | `app/__init__.py`, `app/views.py`, `app/api/` | Routing, request/response lifecycle, templating |
| **WSGI Utilities** | Werkzeug `>=3.1.0` | WSGI toolkit bundled with Flask | Secure filenames, PBKDF2 hashing, `ProxyFix` | `app/models/user_model.py`, `app/services/file_service.py`, `app/__init__.py` | Password hashing, filename sanitization, proxy headers |
| **Database** | SQLite 3 (WAL + FTS5) | Embedded relational DB with full-text search | Zero-setup persistence, `bm25()` ranking, WAL concurrency | `app/extensions.py` (`Database`) | Relational storage (`users`, `categories`, `files`, `audit_log`) & FTS5 (`file_index`) |
| **PDF Processing** | PyMuPDF (`fitz >=1.24.0`) | High-performance C/Python PDF library (`libmupdf`) | Fast text extraction, page search, highlight annotations | `app/services/pdf_service.py`, `tests/conftest.py` | Page text extraction, page count, `?q=` PDF highlighting |
| **PDF Fallback** | `pypdf >=4.0.0` (optional) | Pure-Python PDF reader | Fallback when PyMuPDF is not installed | `app/services/pdf_service.py` | Basic text extraction & page counting |
| **Background Jobs** | RQ `>=1.16.0` + Redis `>=5.0.0` | Redis-backed Python job queue | Reliable out-of-process async PDF indexing | `app/services/job_service.py`, `docker-compose.yml` | Queuing and executing `_index_job_task` |
| **Thread Fallback** | Python `threading` | Standard library threading | Zero-dependency async indexing without Redis | `app/services/job_service.py` (`_run_in_thread`) | Daemon thread execution of `_index_job_task` |
| **AI / ML** | *None* | — | — | — | No AI/ML, embeddings, or LLM libraries are used; search is lexical BM25 via FTS5 |
| **Config** | `python-dotenv >=1.1.0` | `.env` file loader | 12-factor environment configuration | `wsgi.py`, `.env.example` | Loads environment variables at startup |
| **Production Server** | Gunicorn `>=22.0.0` | Python WSGI HTTP server | Multi-worker production serving | `gunicorn.conf.py`, `Dockerfile` | Runs `wsgi:app` with sync workers |
| **Reverse Proxy** | Nginx (`nginx:alpine`) | High-performance HTTP proxy | Static asset caching, login rate limiting, upload limits | `docker/nginx.conf`, `docker-compose.yml` | Serves `/static/`, proxies `/` to Gunicorn |
| **Testing** | `pytest >=8.0.0`, `pytest-flask >=1.3.0` | Python testing framework | Isolated app/client fixtures and assertions | `tests/` | 59 unit, security, concurrency, and integration tests |

---

## 3. System Architecture

### Architectural Overview
The application follows a **layered monolithic architecture** inside `app/`:
1. **Presentation Layer (`templates/`, `static/`)**: Server-rendered Jinja2 HTML templates communicating with RESTful JSON APIs via `fetch` and `XMLHttpRequest` (for upload progress).
2. **Routing / Controller Layer (`app/views.py`, `app/api/*.py`)**: Thin Flask Blueprints handling HTTP parsing, validation (`app/utils/validation.py`), auth decorators (`app/utils/auth.py`), and JSON response formatting (`app/utils/responses.py`).
3. **Service Layer (`app/services/*.py`)**: Encapsulates business logic—upload orchestration (`file_service.py`), PDF parsing/indexing/highlighting (`pdf_service.py`), FTS5 search (`search_service.py`), and background job dispatch (`job_service.py`).
4. **Data Access Layer (`app/models/*.py`)**: Repository classes (`UserRepository`, `CategoryRepository`, `FileRepository`) isolating all SQL queries on top of the `Database` singleton (`app/extensions.py`).
5. **Infrastructure Layer**: SQLite WAL database, local filesystem (`storage/uploads`, `storage/temp`), and optional Redis + RQ worker process.

### Request-Response & Communication Lifecycle
- **Page Requests:** Browser requests a route (`/`, `/search`, `/select`, `/upload`, `/temp-upload`, `/admin`, `/delete`, `/login`) → `views_bp` injects auth state, CSRF token, and upload limits via `@views_bp.app_context_processor` → renders Jinja2 template extending `base.html`.
- **API Requests:** Frontend JS calls `/api/*`. `app.js` intercepts `window.fetch` for same-origin `POST`/`PUT`/`PATCH`/`DELETE` requests and injects `X-CSRF-Token` from `<meta name="csrf-token">`.
- **Before/After Hooks:**
  - `app/__init__.py`: `_csrf_protect()` verifies CSRF on authenticated `/api/*` mutations (exempting `/api/search/*`), and `_security_headers()` sets `X-Content-Type-Options`, `X-Frame-Options`, and `Referrer-Policy`.
  - `app/utils/logging_config.py`: Measures `duration_ms` per request and emits structured JSON logs (production) or text logs (development).
  - `app/api/files.py`: `@files_bp.before_request` runs `cleanup_expired_temp_files()` lazily.

### Architecture Diagram

```mermaid
flowchart TB
    Client["Browser Client<br/>Jinja2 HTML + Vanilla JS + motion.js"]
    Nginx["Nginx Reverse Proxy<br/>/static/ + Login Rate Limit"]
    Flask["Flask App (Gunicorn / wsgi.py)<br/>views_bp + api/* Blueprints"]
    Security["Middleware & Utils<br/>CSRF, Security Headers, Limiter, Validation"]
    Services["Service Layer<br/>file_service · pdf_service · search_service · job_service"]
    Models["Repository Layer<br/>UserRepo · CategoryRepo · FileRepo"]
    SQLite[("SQLite 3 (WAL Mode)<br/>users, categories, files, audit_log<br/>file_index (FTS5)")]
    Storage[("Local Filesystem<br/>storage/uploads/<slug>/<br/>storage/temp/")]
    Redis[("Redis 7<br/>(Optional)")]
    Worker["RQ Worker<br/>pdf_indexing queue"]
    Thread["Daemon Thread Fallback<br/>threading.Thread"]

    Client -->|HTTP / HTTPS| Nginx
    Nginx -->|Static files| Client
    Nginx -->|Proxy pass| Flask
    Flask --> Security --> Services
    Services --> Models --> SQLite
    Services --> Storage
    Services -->|enqueue_index_job| Redis
    Redis -->|Dequeue| Worker
    Worker -->|index_file| SQLite
    Worker -->|Read PDF| Storage
    Services -.->|If Redis unavailable| Thread
    Thread -.->|index_file| SQLite
```

---

## 4. Frontend Implementation

### Page Structure & Routing
All HTML pages extend [base.html](file:///z:/Internship%20CFA/pdf_system_v2/pdf_system/templates/base.html) and are served by [views.py](file:///z:/Internship%20CFA/pdf_system_v2/pdf_system/app/views.py):

| Route | Template | Auth Required | Primary Purpose |
|---|---|---|---|
| `/` | `home.html` | Public | Editorial landing page, `TechText` Canvas wordmark, feature overview, quick search bar |
| `/search` | `search.html` | Public | Full-text search across categories or single files, scope filters, pagination, expandable result details |
| `/select` | `select.html` | Public | Document workspace with category filter chips, sorting, inline summary stats, and row actions |
| `/temp-upload` | `temp_upload.html` | Public | Drag-and-drop temporary PDF upload with XHR progress and 4-stage processing stepper |
| `/login` | `login.html` | Public | Admin/user sign-in form with password visibility toggle |
| `/upload` | `upload.html` | Admin (`302` → `/login`) | Permanent PDF upload with category selector, inline `+ New Category` modal, XHR progress, and stepper |
| `/admin` | `admin.html` | Admin (`302` → `/login`) | Admin dashboard with live counts (categories, permanent files, temp files) and category CRUD |
| `/delete` | `delete.html` | Admin (`302` → `/login`) | Permanent file management table with name/category filtering and confirmed deletion |

### Component Hierarchy & Reusable Elements
- **Global Shell (`base.html`):**
  - Sticky `#topbar` with gradual blur on scroll (`effects.js`).
  - Desktop `.nav-center` with sliding `.nav-indicator` (`motion.js`) and `#accountDropdown` menu.
  - Responsive `#mobileDrawer` with `.mobile-drawer-inner` grid-row expansion.
  - Shared native `<dialog id="confirmModal">` driven by `confirmAction()` in `app.js`.
  - `#toast-container` (`aria-live="polite"`) driven by `showToast()`.
- **Shared JS Utilities ([app.js](file:///z:/Internship%20CFA/pdf_system_v2/pdf_system/static/js/app.js)):**
  - `escapeHtml()`, `getCsrfToken()`, automatic `fetch()` CSRF header wrapper, `showToast()`, `formatBytes()`, `formatDate()`, `renderStatusBadge()`, `confirmAction()`, `logout()`, and `/` keyboard shortcut to focus search.
- **Motion & Effects ([motion.js](file:///z:/Internship%20CFA/pdf_system_v2/pdf_system/static/js/motion.js), [effects.js](file:///z:/Internship%20CFA/pdf_system_v2/pdf_system/static/js/effects.js), [tech-text.js](file:///z:/Internship%20CFA/pdf_system_v2/pdf_system/static/js/tech-text.js)):**
  - `DocMotion` handles `prefers-reduced-motion`, `closeDialog()` with top-layer fallback, `animateNumber()`, `staggerElements()`, `setButtonLoading()`, and `shakeElement()`.
  - `tech-text.js` renders the `"Doc Docs"` Canvas wordmark with dashed outlines, pointer tracking, `ResizeObserver`, and `IntersectionObserver`.

### State Management & API Integration
- **No frontend framework or global store:** Each template manages local page state in module-scoped variables (e.g., `allFiles` in `select.html`/`delete.html`, `categories`/`currentPage`/`lastQuery` in `search.html`).
- **API Calls:** Standard `fetch()` for JSON endpoints (`/api/categories`, `/api/files`, `/api/search/*`, `/api/auth/*`) and `XMLHttpRequest` in `upload.html` and `temp_upload.html` to access `xhr.upload.onprogress` events for real upload percentage tracking.
- **Polling:** After upload (`201 Created`), `startPolling()` polls `GET /api/files/<id>/status` every `1200ms` until `index_status` transitions to `indexed` or `failed`.

### Forms, Validation, Loading, Error & Responsive States
- **Client-side validation:** Extension (`.pdf`), non-empty size (`> 0`), and max byte limit (`MAX_UPLOAD_BYTES` injected from Flask) are checked before upload; login and category forms validate non-empty inputs.
- **Loading & Error States:** Skeleton loaders (`.skeleton-list`) during data fetches, `DocMotion.setButtonLoading()` spinners on submit buttons, `.alert-error` banners, and `.state-box` empty/indexing-warning states.
- **Responsive Design:** Media queries at `900px` and `768px` in [style.css](file:///z:/Internship%20CFA/pdf_system_v2/pdf_system/static/style.css) collapse `.asymmetric-grid`, `.stepper-editorial`, and `.nav-center` (switching to `#mobileMenuBtn` + `#mobileDrawer`).

---

## 5. Backend Implementation

### Application Initialization (`app/__init__.py` & `wsgi.py`)
1. `wsgi.py` calls `load_dotenv()`, resolves `get_config(FLASK_ENV)` (`Config`, `DevelopmentConfig`, or `TestingConfig`), and invokes `cfg.validate()` (fails fast in production if `SECRET_KEY` is missing or `< 32` chars).
2. `create_app(cfg)` initializes `configure_logging(app)`, `db.init_app(app)`, and `limiter.init_app(app)`.
3. Creates `UPLOAD_FOLDER`, `TEMP_UPLOAD_FOLDER`, `PDF_CACHE_FOLDER`, and `logs/` directories.
4. Inside `app.app_context()`, runs `db.init_schema()` and (when not `TESTING`) `recover_stale_processing_files()`.
5. Wraps `app.wsgi_app` with `ProxyFix` in production, registers 5 blueprints (`auth_bp`, `files_bp`, `search_bp`, `categories_bp`, `views_bp`), and attaches CSRF, security header, and JSON error handlers (`400`, `401`, `403`, `404`, `413`, `429`, `500`).
6. `wsgi.py` runs `UserRepository.seed_admin(ADMIN_USERNAME, ADMIN_PASSWORD)` idempotently.

### Controllers, Service Layer & Request Validation
- **Validation (`app/utils/validation.py`):** `validate_search_request()` (query `1–500` chars, `page >= 1`, `page_size 1–100`), `validate_category_name()` (`1–100` chars matching `^[\w\s\-]+$`), `validate_login()`, and `validate_pagination()`.
- **Authentication & Authorization (`app/utils/auth.py`):**
  - Cookie-based signed Flask sessions (`HTTPONLY`, `SameSite=Lax`, `PERMANENT_SESSION_LIFETIME=1800s`).
  - `login_user()` calls `session.clear()` (prevents session fixation), sets `user_id`, `username`, `is_admin`, and a 32-byte hex `csrf_token`.
  - `@require_admin` checks `is_admin()` and returns `401` if false.
  - `log_action()` writes to `audit_log` on category/file mutations.

### Caching Mechanisms
- Note: Although `PDF_CACHE_FOLDER` (`storage/cache`) is configured in `Config` and created on startup, **no file or query caching layer is currently implemented** in the services; PDFs are read from `UPLOAD_FOLDER` / `TEMP_UPLOAD_FOLDER` and highlighted in-memory (`io.BytesIO`) on demand.
- `job_service.py` caches the RQ `Queue` connection (`_queue`) and worker Flask app (`_worker_app`).
- `Database` caches the SQLite connection per request in `flask.g._db_conn` (or `_shared_conn` for `:memory:` tests).

---

## 6. PDF Processing Pipeline

Every uploaded PDF follows a deterministic 11-stage lifecycle across `files.py`, `file_service.py`, `job_service.py`, and `pdf_service.py`:

```mermaid
flowchart LR
    A["1. Upload<br/>POST /upload or /temp-upload"] --> B["2. Validation<br/>Extension + %PDF- magic + >=128B"]
    B --> C["3. Hash & Dedup<br/>SHA-256 (perm only)"]
    C --> D["4. Disk Storage<br/>UUID8_stem.pdf"]
    D --> E["5. DB Record<br/>files.index_status = pending"]
    E --> F["6. Job Dispatch<br/>RQ pdf_indexing or Thread"]
    F --> G["7. PDF Parsing<br/>fitz.open() / PdfReader()"]
    G --> H["8. Page Extraction<br/>page.get_text('text') per page"]
    H --> I["9. Blank Page Filter<br/>if text.strip()"]
    I --> J["10. FTS5 Indexing<br/>INSERT INTO file_index"]
    J --> K["11. Status Update<br/>indexed + page_count"]
```

1. **PDF Upload:** Multipart `pdf` field received by `upload_file()` (admin) or `temp_upload()` (public, 5 req/min/IP).
2. **File Validation:** `_validate_extension()` enforces `.pdf`; `validate_pdf(raw)` checks `raw[:5] == b"%PDF-"` and `len(raw) >= 128`.
3. **Deduplication & Metadata:** `compute_file_hash(raw)` computes SHA-256. Permanent uploads check `FileRepository.get_by_hash(file_hash)` and raise `409 Conflict` if duplicate.
4. **File Storage:** `secure_filename()` sanitizes the original name; `_unique_filename()` generates `{uuid4().hex[:8]}_{stem[:50]}.pdf` inside `storage/uploads/<category_slug>/` or `storage/temp/`.
5. **DB Record Creation:** `FileRepository.create()` inserts metadata (`file_size`, `file_hash`, `expires_at`, `index_status='pending'`). If DB insert fails, the disk file is unlinked.
6. **Job Dispatch:** `enqueue_index_job(file_id, file_path)` attempts to enqueue `_index_job_task` on RQ queue `pdf_indexing` (deduplicated by `job_id=f"index-file-{file_id}"`), falling back to a daemon `threading.Thread` if Redis is unreachable.
7. **PDF Parsing:** `extract_text_by_page()` uses **PyMuPDF (`fitz`)** (`_BACKEND = "pymupdf"`) or falls back to **`pypdf`** (`_BACKEND = "pypdf"`). Encrypted/password-protected PDFs raise `PDFExtractionError`.
8. **Text Extraction & Preprocessing:** Extracts plain text per page (`page.get_text("text")`). No OCR, stemming, or NLP preprocessing is performed; blank/whitespace-only pages (`not text.strip()`) are skipped during FTS insertion while `page_count` still reflects total PDF pages.
9. **Document Segmentation:** Segmented strictly **by PDF page** (`1`-indexed `page_number`), not fixed-token chunks.
10. **Indexing & Storage:** Inside `db.transaction()`, deletes any prior `file_index` rows for `file_id` (making re-indexing idempotent) and bulk-inserts `(file_id, page_number, text)` via `executemany()`. Updates `files.index_status = 'indexed'` and `page_count`. On exception, sets `index_status = 'failed'` and `index_error = str(e)`.
11. **Retrieval & Serving:** Search queries match against `file_index`; opening `/api/files/<id>/serve?q=...` triggers `highlight_pdf_bytes()`, which uses `extract_highlight_terms()` and `fitz` `page.search_for(term)` + `page.add_highlight_annot(rect)` to return a highlighted PDF stream.

---

## 7. Search and Retrieval Engine

### Implemented Search Architecture (`app/services/search_service.py`)
- **Engine:** SQLite **FTS5** virtual table `file_index` configured with `tokenize = 'unicode61 remove_diacritics 2'` (case-insensitive, diacritic-folding Unicode tokenization).
- **Query Reception:** `POST /api/search/file` and `POST /api/search/category` validate `query` (max 500 chars), `page`, and `page_size` (1–100).
- **Sanitization:** `_sanitize_fts_query()` strips `--`, `;`, and `\x00` while preserving FTS5 syntax (`"exact phrase"`, `prefix*`, `AND`, `OR`, `NOT`, `NEAR`).
- **Execution & Ranking:**
  1. Executes `SELECT COUNT(*) FROM file_index WHERE file_id IN (...) AND content MATCH ?` to get `total` (catching FTS5 syntax errors and raising `ValueError` → `400`).
  2. Executes ranked query using `bm25(file_index, 0, 0, 10) AS rank` (weighting column `content` at 10, unindexed `file_id` and `page_number` at 0), ordered by `rank` (ascending, as SQLite FTS5 `bm25()` returns negative scores where more negative = more relevant) with SQL `LIMIT ? OFFSET ?`.
- **Snippet Generation & XSS Safety:** FTS5 `snippet(file_index, 2, '\x01MS\x01', '\x01ME\x01', '...', 20)` extracts a 20-token window around matches. `_render_safe_snippet()` runs `html.escape(raw, quote=True)` first, then replaces the control-char markers with `<mark>` and `</mark>`.
- **All-Category Search:** On the frontend (`search.html`), searching "All Categories" fans out `POST /api/search/category` across all categories via `Promise.all()`, merges results, and sorts client-side by `a.rank - b.rank`.

### Implemented vs. Not Implemented
- **Implemented:** Lexical full-text search (BM25), phrase/prefix/boolean FTS5 queries, page-level snippets, and in-PDF visual term highlighting.
- **Not Implemented:** Semantic/vector search, embeddings, OCR for scanned image-only PDFs, fuzzy/typo-tolerant matching, or a dedicated backend `/api/search/all` endpoint.

---

## 8. Database Architecture

- **Technology:** SQLite 3 with `PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=30000`, `PRAGMA foreign_keys=ON`, `PRAGMA synchronous=NORMAL`, `PRAGMA cache_size=-32000` (32 MB).
- **Schema (`app/extensions.py`):**

| Table | Purpose | Key Columns & Constraints |
|---|---|---|
| `users` | Auth accounts | `id` (PK), `username` (UNIQUE `NOCASE`), `password_hash`, `is_admin`, `created_at`, `last_login` |
| `categories` | Document folders | `id` (PK), `name` (UNIQUE), `slug` (UNIQUE), `created_at`, `created_by` (FK → `users.id`) |
| `files` | PDF metadata & status | `id` (PK), `filename`, `original_name`, `category_id` (FK → `categories.id` `ON DELETE CASCADE`), `is_temp`, `file_hash`, `file_size`, `page_count`, `mime_type`, `index_status` (`CHECK` in `pending/processing/indexed/failed`), `index_error`, `expires_at`, `uploaded_by` (FK → `users.id`), `created_at`, `UNIQUE(filename, category_id)` |
| `file_index` | FTS5 virtual table | `file_id` (`UNINDEXED`), `page_number` (`UNINDEXED`), `content` (`unicode61 remove_diacritics 2`) |
| `audit_log` | Admin action trail | `id` (PK), `user_id` (FK → `users.id`), `action`, `resource`, `ip_address`, `created_at` |
| `schema_version` | Schema tracking | `version` (`INTEGER`, currently `_schema_version = 3` in code) |

- **Indexes:** `idx_files_category`, `idx_files_is_temp`, `idx_files_hash`, `idx_files_expires` on `files`.
- **Cascade & Cleanup:** Deleting a category cascades to `files` in SQL, while `CategoryRepository.delete()` and `FileRepository.delete()` explicitly delete matching `file_index` rows inside `db.transaction()` (since FTS5 virtual tables do not support foreign-key cascades).

### Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o{ categories : "creates (created_by)"
    users ||--o{ files : "uploads (uploaded_by)"
    users ||--o{ audit_log : "triggers (user_id)"
    categories ||--o{ files : "contains (ON DELETE CASCADE)"
    files ||--o{ file_index : "indexed pages (file_id)"

    users {
        int id PK
        text username UK
        text password_hash
        int is_admin
        text created_at
        text last_login
    }
    categories {
        int id PK
        text name UK
        text slug UK
        text created_at
        int created_by FK
    }
    files {
        int id PK
        text filename
        text original_name
        int category_id FK
        int is_temp
        text file_hash
        int file_size
        int page_count
        text index_status
        text expires_at
        int uploaded_by FK
        text created_at
    }
    file_index {
        int file_id
        int page_number
        text content
    }
    audit_log {
        int id PK
        int user_id FK
        text action
        text resource
        text ip_address
        text created_at
    }
```

---

## 9. API Documentation

All JSON responses include `"success": true | false`. Authenticated `POST`/`DELETE` endpoints (except `/api/search/*`) require `X-CSRF-Token` when a session is active.

| Method | Endpoint | Auth | Purpose | Status Codes |
|---|---|---|---|---|
| `POST` | `/api/auth/login` | Public (10/min/IP) | Authenticate user & start session | `200`, `400`, `401`, `429` |
| `POST` | `/api/auth/logout` | Session | Clear session | `200` |
| `GET` | `/api/auth/me` | Public | Return current auth state & CSRF token | `200` |
| `GET` | `/api/categories` | Public | List all categories with permanent file counts | `200` |
| `POST` | `/api/categories` | Admin | Create category & storage folder | `201`, `400`, `401`, `409` |
| `DELETE` | `/api/categories/<id>` | Admin | Delete category, files, FTS rows, & folder | `200`, `401`, `404`, `500` |
| `GET` | `/api/files` | Public | Paginated files (`category_id`, `all=1`, `temp=1`) or categories | `200`, `404` |
| `POST` | `/api/files/upload` | Admin | Upload permanent PDF (`pdf`, `category_id`) | `201`, `400`, `401`, `404`, `409` |
| `POST` | `/api/files/temp-upload` | Public (5/min/IP) | Upload temporary PDF (`pdf`) | `201`, `400`, `429` |
| `DELETE` | `/api/files/<id>` | Admin | Delete file from disk, DB, and FTS5 | `200`, `401`, `404` |
| `GET` | `/api/files/<id>/status` | Public | Poll indexing status & page count | `200`, `404` |
| `GET` | `/api/files/<id>/serve` | Public | Stream PDF (supports `?q=` highlighting) | `200`, `404` |
| `POST` | `/api/search/file` | Public | Full-text search in one file | `200`, `202`, `400`, `404`, `422`, `500` |
| `POST` | `/api/search/category` | Public | Full-text search across a category | `200`, `400`, `404`, `500` |

### Example Request & Response (`POST /api/search/file`)
**Request:**
```json
{
  "file_id": 12,
  "query": "\"training guidelines\"",
  "page": 1,
  "page_size": 20
}
```
**Response (`200 OK`):**
```json
{
  "success": true,
  "query": "\"training guidelines\"",
  "total": 1,
  "page": 1,
  "page_size": 20,
  "has_more": false,
  "results": [
    {
      "file_id": 12,
      "filename": "a1b2c3d4_Employee_Handbook.pdf",
      "original_name": "Employee_Handbook.pdf",
      "category": "policies",
      "page": 12,
      "snippet": "...complete the <mark>training guidelines</mark> review within fourteen days...",
      "rank": -2.4153
    }
  ]
}
```

---

## 10. Security and Reliability

### Implemented Security Controls
- **Upload Validation:** Extension check (`.pdf`), magic-byte verification (`%PDF-`), minimum size (`128` bytes), `MAX_CONTENT_LENGTH` (`32 MB` Flask + `35m` Nginx), `secure_filename()`, and UUID-prefixed filenames preventing path traversal and collisions.
- **XSS Prevention:** `_render_safe_snippet()` escapes all extracted PDF text with `html.escape(..., quote=True)` before restoring `<mark>` tags; frontend uses `escapeHtml()` for all dynamic DOM strings.
- **Authentication & Session Security:** `pbkdf2:sha256:600000` hashing (`werkzeug.security`), constant-time failure path on login, `session.clear()` on login to prevent fixation, `HttpOnly` + `SameSite=Lax` + `Secure` (production) cookies.
- **CSRF Protection:** Synchronizer token pattern (`hmac.compare_digest`) enforced on authenticated `/api/*` state-changing requests (exempting read-only `/api/search/*`).
- **Rate Limiting:** In-memory `_InMemoryRateLimiter` limits `/api/auth/login` (10/min/IP) and `/api/files/temp-upload` (5/min/IP), plus Nginx `limit_req_zone` on `/api/auth/login`.
- **HTTP Headers & Errors:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: strict-origin-when-cross-origin`; generic JSON error responses without stack-trace leakage.
- **Reliability:** SQLite WAL mode + 30s `busy_timeout`, transactional DB writes with orphan-file cleanup on insert failure, and `recover_stale_processing_files()` on startup.

### Identified Weaknesses (Not Yet Resolved)
1. **In-Memory Rate Limiter Per-Worker:** `_InMemoryRateLimiter` stores buckets in Python process memory; under multi-worker Gunicorn (`workers = 2*CPU + 1`), each worker tracks limits independently unless backed by Redis.
2. **Search Endpoint Rate Limiting:** `/api/search/*` has no explicit rate limit; repeated `highlight_pdf_bytes()` or broad queries could consume CPU.
3. **Unauthenticated `GET /api/files` & `GET /api/files/<id>/serve`:** All permanent and temporary files are readable/listable publicly without authentication (by design for public search, but unsuitable if confidential PDFs are stored).
4. **Full-Buffer Upload Read:** `raw = file_storage.read()` loads the entire uploaded PDF (up to 32 MB) into RAM before writing to disk.

---

## 11. Complete Functionalities

| Feature | User Interaction | Frontend | Backend Services & DB |
|---|---|---|---|
| **Admin Login / Logout** | Submit credentials on `/login` or click Sign out | `login.html`, `app.js` | `auth.py`, `UserRepository`, `audit_log` |
| **Category Management** | Create/delete categories on `/admin` or `/upload` modal | `admin.html`, `upload.html` | `categories.py`, `CategoryRepository`, `storage/uploads/<slug>` |
| **Permanent PDF Upload** | Select category, drag/drop PDF on `/upload` | `upload.html` | `files.py`, `file_service`, `job_service`, `pdf_service`, `files` + `file_index` |
| **Quick Temp Upload** | Drag/drop PDF on `/temp-upload` (no login) | `temp_upload.html` | `files.py`, `file_service`, `job_service`, `storage/temp/` |
| **Workspace Browsing** | Filter by category/name, sort by date/title/pages/size | `select.html` | `files.py`, `categories.py`, `FileRepository`, `CategoryRepository` |
| **File Deletion** | Confirm modal on `/select` or `/delete` | `select.html`, `delete.html`, `app.js` | `files.py`, `file_service.delete_file_record`, `FileRepository.delete` |
| **Full-Text Search** | Query across all categories, one category, or one file | `search.html`, `home.html` | `search.py`, `search_service`, `file_index` (FTS5) |
| **Highlighted PDF Viewing** | Click `Open PDF` or source pill in search results | `search.html`, `select.html` | `files.py` (`serve_file`), `pdf_service.highlight_pdf_bytes` |
| **Lazy Temp Cleanup** | Automatic on any `/api/files/*` request | — | `files.py` (`_cleanup`), `file_service.cleanup_expired_temp_files` |

---

## 12. Performance and Optimisation

- **SQLite Tuning:** WAL mode allows concurrent readers alongside writers; `cache_size=-32000` (32 MB) and `synchronous=NORMAL` accelerate FTS5 queries; indexes exist on `category_id`, `is_temp`, `file_hash`, and `expires_at`.
- **SQL-Layer Pagination:** Both `FileRepository` and `search_service` paginate with `LIMIT ? OFFSET ?` in SQL rather than slicing in Python.
- **Gunicorn Worker Recycling:** `max_requests = 1000` with `max_requests_jitter = 50` prevents long-term memory bloat from PyMuPDF C-extensions.
- **Frontend Efficiency:** Zero heavy JS bundles; GPU-composited animations (`transform`/`opacity`) in `motion.css`; `IntersectionObserver` single-shot reveals; DPR capped at `<= 2` in `tech-text.js`.
- **Identified Bottlenecks:**
  1. `searchAcrossAllCategories()` in `search.html` issues `N` parallel `POST /api/search/category` requests (one per category) and merges up to 50 results per category in JS.
  2. `highlight_pdf_bytes()` re-parses the entire PDF and searches every page synchronously on `GET /api/files/<id>/serve?q=...` without caching the highlighted output in `PDF_CACHE_FOLDER`.
  3. `cleanup_expired_temp_files()` runs on every `/api/files/*` request via `@files_bp.before_request`.

---

## 13. Installation and Deployment

### Prerequisites
- Python `3.10+` (Docker uses `python:3.12-slim` with `libmupdf-dev`).
- Optional: Redis `7+` for RQ background workers.
- Optional: Docker & Docker Compose for containerized production.

### Local Development Setup
```powershell
git clone https://github.com/navneetmohan/pdf_system.git
cd pdf_system
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```
Edit `.env` (for production set a 64-char `SECRET_KEY` via `python -c "import secrets; print(secrets.token_hex(32))"` and set `ADMIN_USERNAME` / `ADMIN_PASSWORD`). For local dev:
```powershell
$env:FLASK_ENV="development"
python wsgi.py
```
Runs on `http://127.0.0.1:5000` (uses thread fallback if Redis is not running).

### Production Deployment (Docker Compose)
`docker-compose.yml` orchestrates 4 services (`app`, `worker`, `redis`, `nginx`) sharing `pdf_storage`, `pdf_data`, and `pdf_logs` volumes:
```bash
docker compose up --build -d
```
- `app`: `gunicorn wsgi:app --config gunicorn.conf.py` on port `8000`.
- `worker`: `rq worker pdf_indexing --url redis://redis:6379/0`.
- `nginx`: Serves `/static/` with 7-day cache and proxies `/` to `app:8000` (`client_max_body_size 35m`, 120s read timeout).

### Common Issues
- **`ConfigurationError: SECRET_KEY is not set`:** Ensure `.env` exists with a `>=32` character `SECRET_KEY` when `FLASK_ENV=production`.
- **PyMuPDF import error on Linux:** Install `libmupdf-dev` system package before `pip install PyMuPDF`.
- **413 Request Entity Too Large:** Ensure Nginx `client_max_body_size` (`35m`) ≥ `MAX_UPLOAD_BYTES` (`33554432`).

---

## 14. Testing and Quality Assurance

- **Framework:** `pytest` + `pytest-flask`, using `tests/conftest.py` (`isolated_app`, `isolated_client`, and programmatic PyMuPDF `make_pdf()` generator).
- **Current Suite:** **59 passing tests** across 5 modules:
  - `tests/test_core.py` (35 tests): Schema creation, auth login/logout/me, validation, category CRUD & cascade delete, permanent/temp upload, deduplication, file listing/serving/deletion, FTS5 file/category search, pagination, and 202 indexing-in-progress handling.
  - `tests/test_api_security.py` (8 tests): Login validation & rate limiting, non-admin `401` enforcement, CSRF token enforcement, security headers, traversal/empty/oversized uploads, XSS payload escaping in snippets, and relative `TEMP_UPLOAD_FOLDER` serving.
  - `tests/test_pdf_and_search.py` (6 tests): Multi-page number preservation, blank/image-only PDFs, rotated/Unicode/table PDFs, corrupted/encrypted PDF failure handling, FTS5 boolean/prefix/BM25/malformed queries, and `?q=` PDF highlighting.
  - `tests/test_db_jobs_concurrency.py` (7 tests): WAL & foreign keys, transaction rollback, idempotent re-indexing, concurrent reads/writes, temp expiration cleanup, RQ vs. thread fallback, and `recover_stale_processing_files()` + `seed_admin()`.
  - `tests/test_frontend_and_perf.py` (2 tests): All public/admin HTML routes, static assets, auth redirects, and 50-page PDF indexing (`<10s`) + 20-query search latency (`<200ms` avg).
- **Missing Coverage:** No automated browser/DOM UI tests (Playwright/Selenium) for JavaScript interactions, drag-and-drop, modals, or `motion.js` animations; no live Redis integration test in CI (RQ is tested via mocks/fallback).

---

## 15. Limitations and Future Improvements

### Existing Limitations
- **No OCR:** Image-only / scanned PDFs index 0 pages of text (`test_empty_blank_and_image_only_pdfs` confirms blank/image-only PDFs yield no searchable text).
- **No Semantic Search:** Only exact/stemmed lexical matching via FTS5 `unicode61`; synonyms or conceptual queries without matching keywords return no results.
- **Per-Category Fan-Out for "All Categories":** Frontend issues multiple HTTP requests instead of a single `/api/search/all` endpoint.
- **Single-Node Storage:** Local filesystem (`storage/`) and SQLite limit horizontal multi-server scaling.

### Optional Future Enhancements
- Add Tesseract/OCR fallback in `pdf_service.py` for image-only pages.
- Add a backend `POST /api/search/all` endpoint to unify cross-category pagination and `bm25()` ranking in SQL.
- Cache highlighted PDFs in `PDF_CACHE_FOLDER` keyed by `(file_hash, query_hash)`.
- Move rate limiting to Redis-backed `Flask-Limiter` for multi-worker consistency.
- Add Playwright E2E tests for frontend upload, search, and modal flows.

---

## 16. Complete Application Workflow

1. **Landing & Navigation:** User opens `/` (`home.html`), sees the Canvas `Doc Docs` wordmark and editorial sections, and navigates to `/temp-upload` or `/upload` (if logged in as admin).
2. **Upload & Validation:** User drops a PDF onto `#dropzone`. Frontend validates `.pdf` extension and size, then sends `POST /api/files/upload` (or `/temp-upload`) via `XMLHttpRequest` with `X-CSRF-Token` and real-time upload progress.
3. **Background Indexing:** Backend saves the file, creates a `pending` DB record, returns `201 Created`, and dispatches `_index_job_task` to RQ or a daemon thread. Frontend polls `GET /api/files/<id>/status` every `1.2s` and updates the 4-stage stepper (`Uploaded` → `Extracting` → `Indexing` → `Ready`).
4. **Search & Retrieval:** User navigates to `/search`, enters a query (e.g., `"employee training"`), and submits. Backend runs FTS5 `MATCH` + `bm25()` + `snippet()` and returns ranked, HTML-escaped results.
5. **Document Inspection:** User expands **Details** on a result row or clicks **Open PDF** (`/api/files/<id>/serve?q=...#page=N`). PyMuPDF highlights matching terms on the PDF pages and streams the annotated PDF directly to the browser.

```mermaid
sequenceDiagram
    actor User
    participant UI as Browser (Jinja2 + JS)
    participant API as Flask API (files.py / search.py)
    participant Job as RQ Worker / Thread
    participant PDF as pdf_service (PyMuPDF)
    participant DB as SQLite + FTS5

    User->>UI: Drop PDF & submit upload
    UI->>API: POST /api/files/upload (XHR + CSRF)
    API->>DB: INSERT files (index_status='pending')
    API->>Job: enqueue_index_job(file_id, path)
    API-->>UI: 201 Created (file metadata)
    loop Every 1200ms
        UI->>API: GET /api/files/<id>/status
        API->>DB: SELECT index_status, page_count
        API-->>UI: {index_status: 'processing' | 'indexed'}
    end
    Job->>PDF: extract_text_by_page(path)
    PDF-->>Job: [page_1_text, page_2_text, ...]
    Job->>DB: INSERT INTO file_index & UPDATE status='indexed'
    User->>UI: Enter search query on /search
    UI->>API: POST /api/search/file
    API->>DB: SELECT snippet(), bm25() FROM file_index MATCH ?
    API-->>UI: Ranked JSON results with <mark> snippets
    User->>UI: Click "Open PDF"
    UI->>API: GET /api/files/<id>/serve?q=...#page=N
    API->>PDF: highlight_pdf_bytes(path, q)
    PDF-->>API: Annotated PDF bytes
    API-->>UI: application/pdf stream
```

---

## 17. Technical Summary

- **Architecture:** Cleanly separated Flask Blueprint monolith (`views`, `api/*`, `services/*`, `models/*`) backed by SQLite WAL + FTS5 and local disk storage, with optional Redis/RQ scaling.
- **Tech Stack:** Python 3.12, Flask 3.1, PyMuPDF (`fitz`) with `pypdf` fallback, SQLite FTS5, Redis/RQ, Gunicorn, Nginx, and vanilla HTML/CSS/JS with a centralized motion layer (`motion.css`, `motion.js`).
- **Core Achievements:** Page-accurate FTS5 search with `bm25()` ranking, dynamic in-PDF term highlighting, zero-dependency fallbacks for both PDF parsing and background jobs, strict security hardening (magic bytes, PBKDF2, CSRF, XSS-safe snippets), and 59 passing automated tests.
- **Key Engineering Decisions:** Using SQLite FTS5 instead of an external search cluster keeps deployment simple while delivering `<200ms` search latency; lazy temp-file cleanup and startup crash recovery prevent orphaned states without requiring a separate cron daemon.
- **Primary Improvement Areas:** OCR support for scanned PDFs, a unified backend `/api/search/all` endpoint, Redis-backed rate limiting, and caching of highlighted PDF responses.
