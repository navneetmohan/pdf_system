# Screenshot Report — PDF System LinkedIn Showcase

## Capture Status: BLOCKED

Automated 1920 × 1080 browser screenshot capture could not be completed in this session because the Chrome DevTools MCP could not connect to a running Chrome instance with remote debugging enabled:

- **Error**: `Could not find DevToolsActivePort for chrome at C:\Users\navne\AppData\Local\Google\Chrome\User Data\DevToolsActivePort` (`Unexpected server response: 403`).
- **Flask Server**: Verified starting cleanly at `http://127.0.0.1:5000` (`wsgi.py`, PyMuPDF backend).

No mockups or fabricated screenshots were created.

---

## Planned Screenshots (1920 × 1080)

| Filename | Route | What It Demonstrates | Why Selected | Status |
|---|---|---|---|---|
| `01_homepage.png` | `/` | Editorial homepage with the interactive `TechText` **PDF System** canvas wordmark, capabilities list, 4-stage workflow, and search showcase. | Primary promotional shot showcasing the product's visual identity and purpose. | **BLOCKED** |
| `02_dashboard.png` | `/select` | `Your Workspace` document list with inline summary (`DOCUMENTS`, `RECENTLY ADDED`, `PROCESSING`), category chips, status marks, and actions. | Shows clean document organization without analytics clutter. | **BLOCKED** |
| `03_document_upload.png` | `/temp-upload` | Minimalist drag-and-drop PDF upload interface with 32 MB limit and 14-hour retention notice. | Highlights the frictionless public quick-upload workflow. | **BLOCKED** |
| `04_document_processing.png` | `/temp-upload` (post-upload) | Live 4-stage editorial processing stepper (`Uploaded` → `Extracting` → `Indexing` → `Ready`) polling `/api/files/<id>/status`. | Demonstrates transparent background job tracking. | **BLOCKED** |
| `05_pdf_search.png` | `/search` | `What are you looking for?` search interface with scope/category/document filters. | Shows the core full-text search entry point. | **BLOCKED** |
| `06_search_results.png` | `/search?q=...` | Ranked BM25 results with inline `Sources:` stack, `SOURCE: ... · PAGE: ...` metadata, and highlighted excerpts. | Proves practical retrieval value for recruiters and developers. | **BLOCKED** |
| `07_additional_feature.png` | `/api/files/<id>/serve?q=...#page=1` | Browser PDF viewer opened at the matching page with server-side PyMuPDF term highlights. | Highlights the end-to-end jump from search snippet to highlighted PDF page. | **BLOCKED** |

---

## How to Capture Manually or Unblock

1. Open Google Chrome and enable remote debugging at `chrome://inspect/#remote-debugging` (or launch Chrome with `--remote-debugging-port=9222`).
2. Start the Flask server locally:
   ```powershell
   $env:FLASK_ENV='development'; $env:SESSION_COOKIE_SECURE='0'; .\.venv\Scripts\python.exe wsgi.py
   ```
3. Re-run the browser capture or save 1920 × 1080 screenshots into `linkedin_showcase/screenshots/` using the filenames above.
