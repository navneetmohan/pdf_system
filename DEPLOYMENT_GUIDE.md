# Deployment Guide — Doc Docs (PDF Search & Management System)

## 1. Prerequisites

- **Docker Engine** 24+ and **Docker Compose** v2+ (for containerized deployment), **OR**
- **Python** 3.10–3.12, **Redis** 7.x (optional — thread fallback is used if `REDIS_URL` is unset), and **Nginx** (recommended reverse proxy)
- `PyMuPDF` (`fitz`) native libraries (`libmupdf-dev` on Debian/Ubuntu; pre-configured in `Dockerfile`)

---

## 2. Environment Configuration

Copy `.env.example` to `.env` and populate all required values. **Never commit `.env` to version control.**

```bash
cp .env.example .env
```

Generate a cryptographically strong `SECRET_KEY` (minimum 32 characters; 64 hex chars recommended):

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Key environment variables:

| Variable | Required | Default | Notes |
|---|---|---|---|
| `FLASK_ENV` | Yes | `production` | Must be `production` in deployed environments (`DEBUG=0`) |
| `FLASK_DEBUG` | No | `0` | Never set to `1` in production |
| `SECRET_KEY` | Yes | — | Startup fails if missing or `< 32` characters |
| `ADMIN_USERNAME` | First run | `admin` | Used by `wsgi.py` to seed initial admin if `users` table is empty |
| `ADMIN_PASSWORD` | First run | — | Hashed with `pbkdf2:sha256:600000` on first boot |
| `SESSION_COOKIE_SECURE` | Yes | `1` | Set to `1` behind HTTPS; set to `0` **only** for local HTTP-only Docker testing |
| `CSRF_ENABLED` | Yes | `1` | Must remain `1` in production |
| `DATABASE_PATH` | No | `data/pdf_system.db` | Docker Compose sets `/app/data/pdf_system.db` |
| `UPLOAD_FOLDER` | No | `storage/uploads` | Docker Compose sets `/app/storage/uploads` |
| `TEMP_UPLOAD_FOLDER` | No | `storage/temp` | Docker Compose sets `/app/storage/temp` |
| `MAX_UPLOAD_BYTES` | No | `33554432` | 32 MB; keep aligned with Nginx `client_max_body_size 35m` |
| `REDIS_URL` | Prod rec. | `redis://localhost:6379/0` | Docker Compose sets `redis://redis:6379/0` |
| `LOG_LEVEL` | No | `INFO` | `INFO` or `WARNING` in production |
| `LOG_JSON` | No | `1` | Emits single-line JSON logs to stdout and `LOG_FILE` |

> **Important (HTTP vs HTTPS):** `Config.SESSION_COOKIE_SECURE` defaults to `1`. If you test Docker Compose locally over plain `http://localhost` without TLS, browsers will reject the `Secure` session cookie and admin login will fail. Either terminate TLS on Nginx port 443 or temporarily set `SESSION_COOKIE_SECURE=0` in `.env` for local HTTP-only testing.

---

## 3. Secret Management & Git Cleanup

If `.env` was previously tracked or committed in Git history:

1. **Untrack `.env` without deleting the local file:**
   ```bash
   git rm --cached .env
   git commit -m "chore: untrack .env from version control"
   ```
2. **Scrub `.env` from all historical commits** (coordinate with all collaborators before rewriting history):
   ```bash
   pip install git-filter-repo
   git filter-repo --path .env --invert-paths
   ```
3. **Rotate all previously exposed secrets** (`SECRET_KEY`, `ADMIN_PASSWORD`) in `.env` and update the admin password in the database if already seeded.

---

## 4. Docker Image Building & Compose Startup

The production stack consists of 4 services defined in `docker-compose.yml`:
- `nginx` (reverse proxy, static file serving, `/api/auth/login` rate limiting)
- `app` (Gunicorn + Flask WSGI application)
- `worker` (RQ background worker on queue `pdf_indexing`)
- `redis` (Redis 7 Alpine broker with AOF/RDB persistence)

Build and start the stack:

```bash
docker compose build --no-cache
docker compose up -d
docker compose ps
```

---

## 5. Database Initialization

- On container startup, `wsgi.py` calls `create_app(config)`, which runs `db.init_schema()` (`PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=30000`) and creates all tables (`users`, `categories`, `files`, `file_index` FTS5).
- `wsgi.py` then runs `UserRepository.seed_admin(ADMIN_USERNAME, ADMIN_PASSWORD)` idempotently (safe under concurrent Gunicorn worker startup).
- Any documents left in `processing` from an abrupt crash are automatically recovered to `failed` on startup so they never remain permanently stuck.

---

## 6. Redis & Background Worker Configuration

- **Redis** (`redis:7-alpine`) runs with `redis-server --save 60 1 --loglevel warning` and a `redis-cli ping` healthcheck.
- **Worker** runs `rq worker pdf_indexing --url redis://redis:6379/0` sharing the `pdf_storage`, `pdf_data`, and `pdf_logs` volumes with `app`.
- `_index_job_task` automatically pushes a Flask `app_context()` when running inside a standalone RQ worker process.
- If Redis is temporarily unreachable, `enqueue_index_job()` resets the cached Redis client and falls back to an in-process daemon thread so uploads still index.

---

## 7. Nginx & Gunicorn Configuration

- **Gunicorn** (`gunicorn.conf.py`): `workers = (2 * cpu_count) + 1`, `timeout = 120`, `max_requests = 1000` (with jitter `50`).
- **Nginx** (`docker/nginx.conf`):
  - Serves `/static/` directly with `expires 7d`.
  - Sets `client_max_body_size 35m` and `proxy_read_timeout 120s`.
  - Rate-limits `/api/auth/login` (`10r/m`, `burst=5 nodelay`).
  - Sets `X-Content-Type-Options`, `X-Frame-Options`, `X-XSS-Protection`, and `Referrer-Policy`.
  - Flask enables `ProxyFix(x_for=1, x_proto=1, x_host=1, x_prefix=1)` in `production` mode so `X-Forwarded-For` and `X-Forwarded-Proto` are honored.
  - **Production TLS:** Terminate HTTPS at Nginx (port 443) or an upstream load balancer (ALB/Cloudflare) and redirect HTTP (port 80) to HTTPS.

---

## 8. Health Checks

- **Container healthcheck (`Dockerfile`)**:
  ```bash
  curl -fsS http://localhost/api/auth/me
  ```
  Expected HTTP `200` JSON: `{"authenticated": false, "is_admin": false, "success": true}`.
- **Redis healthcheck**:
  ```bash
  docker compose exec redis redis-cli ping
  ```
  Expected output: `PONG`.
- **RQ worker inspection**:
  ```bash
  docker compose exec worker rq info --url redis://redis:6379/0
  ```

---

## 9. Logs, Troubleshooting & Restart Procedures

View logs across services:

```bash
docker compose logs -f app worker nginx redis
```

Application JSON logs are also written to `logs/app.log` (rotating, 10 MB × 5 backups).

Restart individual services cleanly:

```bash
docker compose restart app worker
```

---

## 10. Backup and Recovery

**Never copy a live SQLite WAL database with plain `cp` while writes are occurring.** Use SQLite's online backup API or `sqlite3 .backup`:

```bash
# 1. Online consistent SQLite backup
docker compose exec app python -c "
import sqlite3
src = sqlite3.connect('/app/data/pdf_system.db')
dst = sqlite3.connect('/app/data/pdf_system_backup.db')
src.backup(dst)
dst.close()
src.close()
"

# 2. Copy backup and PDF storage out of volumes
docker compose cp app:/app/data/pdf_system_backup.db ./backups/pdf_system_$(date +%F).db
docker run --rm -v pdf_system_pdf_storage:/src:ro -v $(pwd)/backups:/dst alpine tar czf /dst/storage_$(date +%F).tar.gz -C /src .
```

To restore, stop `app` and `worker`, restore `pdf_system.db` (remove stale `-wal`/`-shm` files) and `storage/`, then run `docker compose up -d`.
