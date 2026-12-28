# Screenshot Report — PDF System LinkedIn Showcase

## Capture Summary

- **Viewport**: `1920 × 1080` (Google Chrome via Chrome DevTools MCP)
- **Captured**: **6 of 7** screenshots verified on disk in `linkedin_showcase/screenshots/`
- **Skipped / Blocked**: **1** (`04_document_processing.png` — browser `upload_file` was blocked by MCP workspace-root restrictions on paths outside `Z:\Internship CFA\pdf_system_v2\pdf_system`)

---

## Captured Screenshots

| Filename | Route / State | What It Demonstrates | Why Selected | Status |
|---|---|---|---|---|
| `01_homepage.png` | `/` (post-2.6s intro) | Warm Editorial Minimalism landing page with the interactive `TechText` **PDF System** canvas wordmark, capabilities list, 4-stage workflow, and search showcase. | Primary promotional shot establishing visual identity and purpose. | **CAPTURED** |
| `02_dashboard.png` | `/select` | `Your Workspace` document library interface with filter/sort toolbar and editorial empty state. | Shows clean, uncluttered workspace organization. | **CAPTURED** |
| `03_document_upload.png` | `/temp-upload` | Minimalist drag-and-drop PDF upload interface with 32 MB limit and 14-hour retention notice. | Highlights the frictionless public quick-upload workflow. | **CAPTURED** |
| `04_document_processing.png` | `/temp-upload` (processing stepper) | Live 4-stage processing stepper (`Uploaded` → `Extracting` → `Indexing` → `Ready`). | Demonstrates transparent background job tracking. | **BLOCKED** (`upload_file` path restriction) |
| `05_pdf_search.png` | `/search` | `What are you looking for?` search interface with scope, category, and page-size controls. | Shows the core full-text search entry point. | **CAPTURED** |
| `06_search_results.png` | `/search` (query `"training"` on `Employee_Training_Handbook.pdf`) | Ranked BM25 result with `Sources:` bar, `SOURCE:` / `PAGE:` metadata, highlighted excerpt, and `Open PDF` action. | Proves practical retrieval value for recruiters and developers. | **CAPTURED** |
| `07_additional_feature.png` | `/api/files/5/serve?q=training#page=1` | Chrome PDF viewer opened at page 1 with server-side PyMuPDF yellow highlights on `"Training"` and `"training"`. | Highlights the end-to-end jump from search snippet to highlighted PDF page. | **CAPTURED** |
