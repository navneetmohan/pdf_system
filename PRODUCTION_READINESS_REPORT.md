# Production Readiness Report — Doc Docs (PDF Search & Management System)

## 1. Overall Production Readiness Assessment

**Classification: PRODUCTION READY WITH MINOR LIMITATIONS**

The core Flask + SQLite FTS5 + PyMuPDF application is hardened, reliable, and performs well under 1,000-document and concurrent workloads (`59 passed` in `pytest`, `47/47` Playwright Chrome checks across 6 viewports and all 8 routes, and all Phase 7–9 database/failure-recovery/performance checks passing).

**Why "With Minor Limitations" rather than unconditional "Production Ready":**
1. **Manual Git History Scrub Required (P0):** `.env` is still tracked in Git and present in commits `49f6f2d` and `44daf36` (the sandboxed `.git` directory is read-only, preventing `git rm --cached .env`). Local `.env` secrets were rotated, and exact untrack + `git filter-repo` commands are documented in `DEPLOYMENT_GUIDE.md`.
2. **Infrastructure Not Available Locally:** `docker`, `redis-server`, `pip-audit`, and Edge/Firefox browser launches were unavailable or blocked in this Windows sandbox, so live multi-container Docker Compose, live Redis daemon failover, online CVE scanning, and Edge/Firefox rendering are marked **NOT VERIFIED**.

---

## 2. Deployment Architecture

```text
Browser ──► Nginx (:80, static /static/, login rate-limit)
              └──► Gunicorn (wsgi:app, ProxyFix, sync workers)
                     └──► Flask App (create_app, CSRF, Security Headers)
                            ├──► SQLite (WAL, foreign_keys=ON, busy_timeout=30000, FTS5)
                            └──► Job Service ──► Redis (:6379) ──► RQ Worker (pdf_indexing)
                                               (or daemon-thread fallback if Redis unavailable)
```

---

## 3. Git Security Findings (Phase 1)

- **Tracked `.env`:** `git ls-files .env` confirmed `.env` is tracked in Git.
- **Commit History:** Commits `49f6f2d` and `44daf36` contain `.env` with `SECRET_KEY` and `ADMIN_PASSWORD`. Commit `77d4cea` contains `.env.example` (empty placeholders only).
- **Local Secret Rotation:** Before this audit, local `.env` still shared the `SECRET_KEY` and `ADMIN_PASSWORD` from commit `44daf36`. Both were rotated in local `.env` using Python `secrets`.
- **`.gitignore` & `.env.example`:** `.gitignore` properly excludes `.env`, `.env.*` (except `!.env.example`), `key.py`, `*.key`, `*.pem`, `*.p12`, `data/*.db*`, `logs/`, and `storage/*/*`. `.env.example` contains only placeholders.
- **Log Scan:** `logs/app.log` was scanned for `ADMIN_PASSWORD`, `SECRET_KEY`, `password_hash`, and `csrf_token`; `0` matches were found.
- **Sandbox Limitation:** `git rm --cached .env` failed with `fatal: Unable to create '.../.git/index.lock': Permission denied`. Must be executed outside the sandbox (do not force-push without explicit authorization).

---

## 4. Docker Verification (Phase 2)

- **Live Execution:** **NOT VERIFIED** (`docker` CLI and Docker Desktop are not installed on this host).
- **Static Architecture Audit & Fixes:**
  - Verified `Dockerfile`, `docker-compose.yml`, `gunicorn.conf.py`, `wsgi.py`, and `docker/nginx.conf`.
  - **Discovered & Fixed:** `wsgi.py` calls `UserRepository.seed_admin()` at worker import time, which could race across multiple Gunicorn workers; `seed_admin()` now catches `sqlite3.IntegrityError` safely.
  - **Discovered & Fixed:** `app/__init__.py` now applies `ProxyFix(x_for=1, x_proto=1, x_host=1, x_prefix=1)` in `production` mode so Nginx `X-Forwarded-For` and `X-Forwarded-Proto` headers are respected.
  - **Deployment Note:** `docker/nginx.conf` listens on HTTP port `80` while `Config.SESSION_COOKIE_SECURE` defaults to `1`; TLS termination or `SESSION_COOKIE_SECURE=0` (for HTTP-only local testing) is documented in `DEPLOYMENT_GUIDE.md`.

---

## 5. Redis / RQ Reliability (Phase 3)

- **Live Redis Daemon:** **NOT VERIFIED** (`redis-server` is not installed; port `6379` is closed).
- **RQ Worker & Fallback Bugs Discovered & Fixed (`app/services/job_service.py`):**
  1. **Critical Bug — `Working outside of application context`:** `_index_job_task()` previously called `index_file()` directly without a Flask `app_context()`. Reproduced `RuntimeError` when invoking `_index_job_task()` standalone (as an RQ worker does). Fixed by checking `has_app_context()` and lazily pushing `_get_worker_app().app_context()`. Verified standalone execution against an isolated production DB (`status='indexed'`, `page_count=1`).
  2. **Stale Redis Connection Cache:** `_get_queue()` previously cached `_queue` permanently without re-pinging or resetting on failure. Added `ping()` health check and `_reset_queue()` on connection/enqueue failure.
  3. **Duplicate RQ Job Prevention:** `enqueue_index_job()` now uses deterministic `job_id=f"index-file-{file_id}"` and checks active job status (`queued`, `started`, `deferred`, `scheduled`) before enqueuing.
  4. **Stale `processing` Recovery:** Added `recover_stale_processing_files()` (called on `create_app()` startup in non-testing mode) so interrupted jobs never stay permanently stuck in `processing`.

---

## 6. Cross-Browser Compatibility (Phase 4)

Tested via Playwright (`1.44.0`) against an isolated production-mode server:
- **Google Chrome (`47 passed, 0 failed`):**
  - All 6 viewports (`1920x1080`, `1440x900`, `1366x768`, `1024x768`, `768x1024`, `390x844`) across `/`, `/search`, `/select`, `/temp-upload`, `/login`: `0` horizontal overflows, `0` broken images, `0` JS `pageerror` exceptions, `0` unexpected `>=400` local network responses. (External Google Fonts CDN DNS errors in the offline sandbox were excluded.)
  - Unauthenticated redirects from `/admin`, `/upload`, `/delete` → `/login` verified at desktop (`1920x1080`) and mobile (`390x844`).
  - Full authenticated E2E UI workflow verified: login, `/admin` category creation, `/upload` PDF upload & indexing, `/search` category query & result rendering, `/temp-upload`, `/delete` confirmation modal (`#confirmModalOk`), and logout.
- **Microsoft Edge:** **NOT VERIFIED** (`msedge.exe` failed to launch inside the Windows sandbox due to Crashpad named-pipe `0x6D` restriction).
- **Mozilla Firefox:** **NOT VERIFIED** (`firefox.launch()` timed out/hung inside the Windows sandbox).

---

## 7. Dependency & Supply Chain Audit (Phase 5)

- **`.venv` Integrity (`pip check`):** `No broken requirements found.`
- **Installed Versions in `.venv`:** `Flask 3.1.3`, `Werkzeug 3.1.8`, `Jinja2 3.1.6`, `MarkupSafe 3.0.3`, `itsdangerous 2.2.0`, `click 8.4.2`, `PyMuPDF 1.28.0`, `python-dotenv 1.2.2`, `pytest 9.1.1`. (`gunicorn`, `rq`, and `redis` are listed in `requirements.txt` for production/Docker and installed in the global Python environment as `gunicorn 26.0.0`, `rq 2.9.0`, `redis 5.3.1`.)
- **CVE / Outdated Scan (`pip-audit` / `safety`):** **NOT VERIFIED** (neither tool is installed and the sandbox has no network access).

---

## 8. Production Configuration Audit (Phase 6)

Verified in `app/config.py`, `app/__init__.py`, `app/utils/auth.py`, `app/utils/logging_config.py`, and `app/api/*.py`:
- `FLASK_DEBUG=0` and `TestingConfig`/`DevelopmentConfig` are cleanly separated from `Config` (production).
- `Config.validate()` fails fast if `SECRET_KEY` is missing or `< 32` characters.
- `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"`, `SESSION_COOKIE_SECURE = True` (by default in production), `PERMANENT_SESSION_LIFETIME = 1800s`.
- CSRF protection (`X-CSRF-Token`) enforced on authenticated `/api/*` mutations (excluding read-only `/api/search/*`).
- Security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: strict-origin-when-cross-origin`) set on all responses.
- `MAX_CONTENT_LENGTH` defaults to `33554432` (32 MB), `secure_filename()` + UUID prefix prevents path traversal, and `cleanup_expired_temp_files()` purges expired temp uploads.
- `ProxyFix` enabled in production mode for Nginx reverse-proxy headers.
- **Note:** `_InMemoryRateLimiter` in `app/extensions.py` is per-process; under multi-worker Gunicorn, Nginx `limit_req_zone` (`docker/nginx.conf`) provides shared proxy-level rate limiting on `/api/auth/login`.

---

## 9. Database Reliability (Phase 7)

Executed against an isolated SQLite database:
- Verified `PRAGMA journal_mode = wal`, `PRAGMA foreign_keys = 1`, `PRAGMA busy_timeout = 30000`.
- Concurrent stress test (15 indexing threads + 4 search threads + simultaneous file deletion): `0` errors.
- Worker/app restart recovery: simulated `processing` record recovered to `failed` on `create_app()`.
- Integrity checks: `PRAGMA integrity_check` returned `ok`, `PRAGMA foreign_key_check` returned `0` violations, and orphaned `file_index` FTS5 row count was `0`.

---

## 10. Failure Recovery & Resilience (Phase 8)

All 5 simulated failure scenarios passed against an isolated environment:
1. **Redis unavailable (`127.0.0.1:59999`):** `enqueue_index_job()` fell back to daemon thread and indexed cleanly (`status='indexed'`).
2. **Corrupted PDF input:** `index_file()` marked `index_status='failed'` with error message and `0` partial FTS5 rows.
3. **Missing file on disk (`/api/files/<id>/serve`):** Returned `404` JSON cleanly without `500`.
4. **Disk write failure (`OSError: No space left on device`):** Returned `400` JSON cleanly with `0` orphaned DB records.
5. **DB insert failure after disk write (`sqlite3.OperationalError`):** Returned `400` JSON and unlinked the orphaned file on disk.

---

## 11. Performance Measurements (Phase 9)

Measured on isolated SQLite WAL + PyMuPDF (`tracemalloc` active):

| Corpus Size | Batch Index Time | Search Avg | Search p95 | Search Max | DB File Size | Peak Python Mem |
|---|---:|---:|---:|---:|---:|---:|
| 100 docs | 0.66 s | 0.69 ms | 1.60 ms | 1.60 ms | 120.0 KB | 0.1 MB |
| 500 docs | 2.81 s | 2.40 ms | 3.70 ms | 3.70 ms | 324.0 KB | 0.2 MB |
| 1,000 docs | 3.65 s | 4.77 ms | 8.04 ms | 8.04 ms | 608.0 KB | 0.2 MB |

- **1,000 docs, 100 concurrent searches (10 threads × 10 queries):** `1.35 s` total (`131.76 ms` avg, `169.13 ms` max), `0` errors.
- **20-page highlighted PDF serve (`highlight_pdf_bytes`):** `30.03 ms` (`9.4 KB` output).

---

## 12. Bugs Discovered & Fixes Implemented

1. **RQ Worker `Working outside of application context` (`app/services/job_service.py`):** Added `_get_worker_app()` and `has_app_context()` check in `_index_job_task()`.
2. **Stale Redis Connection & Duplicate RQ Jobs (`app/services/job_service.py`):** Added `ping()` check, `_reset_queue()` on failure, and deterministic `job_id` deduplication.
3. **Permanent `processing` State on Crash (`app/services/job_service.py`, `app/__init__.py`):** Added `recover_stale_processing_files()` invoked on startup.
4. **Gunicorn Multi-Worker `seed_admin` Race (`app/models/user_model.py`):** Added `sqlite3.IntegrityError` handling in `seed_admin()`.
5. **Missing Reverse-Proxy Header Handling (`app/__init__.py`):** Added `ProxyFix` in production mode.
6. **Exposed Local `.env` Credentials:** Rotated `SECRET_KEY` and `ADMIN_PASSWORD` in local `.env`.
