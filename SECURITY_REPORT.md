# Security Audit Report — PDF Search & Management System

## 1. Vulnerabilities Discovered & Remediated

| ID | Severity | Vulnerability | Remediation |
|----|----------|---------------|-------------|
| SEC-01 | **CRITICAL** | `.env` file was tracked in Git (`git ls-files .env`) and `.gitignore` only ignored `.env/` (directory) rather than `.env` / `.env.*`. | Updated `.gitignore` to ignore `.env`, `.env.*`, `storage/temp/*`, and SQLite WAL files (`*.db-wal`, `*.db-shm`). Rotated `SECRET_KEY` and `ADMIN_PASSWORD` locally in `.env`. *Note: `git rm --cached .env` failed inside the read-only sandbox (`.git/index.lock` permission denied) and must be executed outside the sandbox along with Git history scrubbing.* |
| SEC-02 | **HIGH** | **Stored XSS in Search Snippets**: `search_service.py` passed raw `<mark>`/`</mark>` into SQLite FTS5 `snippet()` and `templates/search.html` rendered `item.snippet` via `innerHTML`, allowing malicious PDF text (`<script>...</script>`) to execute in users' browsers. | Replaced FTS5 markers with control-character sentinels (`\x01MS\x01` / `\x01ME\x01`), HTML-escaped the entire snippet with `html.escape(..., quote=True)`, and restored only `<mark>`/`</mark>`. |
| SEC-03 | **HIGH** | **Missing CSRF Protection**: Session-authenticated state-changing endpoints (`POST /api/categories`, `DELETE /api/categories/<id>`, `POST /api/files/upload`, `DELETE /api/files/<id>`, `POST /api/auth/logout`) had no CSRF token validation. | Implemented session-bound `csrf_token` generation (`app/utils/auth.py`), enforced `X-CSRF-Token` / `csrf_token` verification via `hmac.compare_digest` in `app/__init__.py` (exempting read-only `/api/search/`), exposed `<meta name="csrf-token">` in all templates, and wrapped `window.fetch` in `static/js/app.js` to attach `X-CSRF-Token` automatically. |
| SEC-04 | **MEDIUM** | **DOM XSS via Inline `onclick` & `showToast()`**: `select.html`, `delete.html`, and `admin.html` interpolated filenames/category names into inline `onclick="..."` handlers (vulnerable to quote breakout), and `showToast()` used `innerHTML`. | Replaced inline `onclick` handlers with `data-id`/`data-name` attributes + `addEventListener`, and updated `showToast()` to use `textContent`. |
| SEC-05 | **MEDIUM** | **Session Fixation**: `login_user()` did not clear pre-existing session state on authentication. | Added `session.clear()` at the start of `login_user()`. |
| SEC-06 | **MEDIUM** | **Missing Security Headers in Flask**: Responses served directly by Flask/Gunicorn lacked `X-Content-Type-Options`, `X-Frame-Options`, and `Referrer-Policy`. | Added `@app.after_request` security headers in `app/__init__.py`. |
| SEC-07 | **LOW** | **Error Information Leakage**: `categories.py` returned raw `OSError` details in 500 responses; `search_service.py` returned raw SQLite FTS5 error strings; `app/__init__.py` 400 handler returned `str(e)`. | Replaced with generic user-facing error messages while logging full details server-side. |

## 2. Credential Rotation & Git History Cleanup Instructions

Because `.env` was committed to Git, deleting it from the working tree or latest commit does **not** remove it from Git history. Perform the following steps outside the sandbox:

1. **Untrack `.env` from the current index:**
   ```bash
   git rm --cached .env
   git commit -m "chore: untrack .env and harden .gitignore"
   ```
2. **Scrub `.env` from all historical commits** (using `git filter-repo`, recommended):
   ```bash
   pip install git-filter-repo
   git filter-repo --path .env --invert-paths --force
   git push --force --all
   git push --force --tags
   ```
3. **Rotate all exposed credentials:**
   - Local `.env` `SECRET_KEY` and `ADMIN_PASSWORD` have already been rotated locally.
   - If the database (`data/pdf_system.db`) was already seeded with the old admin password, update the admin password hash in the database or recreate the database after rotation.
   - Invalidate any active user sessions (automatic once `SECRET_KEY` is rotated).

## 3. Remaining Security Risks

- **In-Process Rate Limiter**: `_InMemoryRateLimiter` is per-process. In multi-worker Gunicorn deployments without Redis-backed rate limiting (e.g., `Flask-Limiter` + Redis), each worker tracks its own counters.
- **Public Temporary Uploads**: `POST /api/files/temp-upload` and `GET /api/files?temp=1` are unauthenticated by design (rate-limited to 5/min per IP).
- **Content-Security-Policy (CSP)**: Inline `<script>` blocks exist in templates; a strict `Content-Security-Policy` header without `'unsafe-inline'` would require moving inline scripts to external JS files or adding nonces.
