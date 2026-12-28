# LinkedIn Showcase Captions — PDF System

## 1. Recommended LinkedIn Caption

I just finished building and refining **PDF System** — a self-hosted PDF management and full-text search platform built with Python, Flask, and SQLite FTS5.

When working with large collections of technical manuals, policies, or reports, finding a specific paragraph or acronym usually means opening half a dozen files and hitting Ctrl+F in each one. I wanted a lightweight, zero-cloud alternative that indexes every page automatically and takes you straight to the exact page and highlighted term.

A few things I built into it:
- **Page-level Full-Text Search (SQLite FTS5 + BM25)**: Supports simple keywords, exact phrases, prefix wildcards, and boolean queries (`AND`, `OR`, `NOT`) with `unicode61` diacritic folding and ranked excerpts.
- **Server-Side PDF Highlighting**: Clicking a search result opens the PDF directly at the matching page with the searched terms highlighted in the document via PyMuPDF (`fitz`).
- **Async Indexing with Graceful Fallback**: Uses Redis + RQ workers for background text extraction and indexing in production, and automatically falls back to in-process daemon threads in local development.
- **Permanent & Auto-Expiring Workflows**: Admins can organize permanent documents by category (with SHA-256 deduplication and magic-byte validation), while public users can upload temporary PDFs that expire automatically after 14 hours.
- **Editorial UI & Security Hardening**: Designed a warm, minimalist editorial interface in vanilla HTML/CSS/JS with a custom Canvas `TechText` wordmark, session-bound CSRF protection, and HTML-escaped search snippets.

One of the most interesting challenges was keeping SQLite WAL concurrency reliable between web requests and background indexing threads, as well as resolving relative upload paths cleanly when streaming highlighted PDF bytes through Flask.

Tech stack: Python, Flask, SQLite FTS5, PyMuPDF, Redis / RQ, Gunicorn, Docker, Nginx, and Vanilla JS.

#Python #Flask #SQLite #FullTextSearch #WebDevelopment #SoftwareEngineering

---

## 2. Shorter Alternative Caption

Built **PDF System** — a self-hosted PDF search and document management app powered by Python, Flask, SQLite FTS5, and PyMuPDF.

Instead of opening PDFs one by one to find a single clause or acronym, the app extracts and indexes every page in the background, ranks matches with BM25, and opens the PDF directly at the matching page with the searched terms highlighted.

Key pieces under the hood:
- SQLite FTS5 (`unicode61`) with BM25 ranking, phrase/prefix/boolean queries, and escaped HTML snippets
- Background indexing via Redis + RQ (with an automatic daemon-thread fallback)
- Magic-byte PDF validation, SHA-256 deduplication, CSRF protection, and 14-hour auto-expiring temporary uploads
- A custom warm-editorial frontend with a responsive Canvas `TechText` wordmark

#Python #Flask #SQLite #BackendEngineering #FullTextSearch

---

## 3. Recommended Hashtags (4–6 Max)

- `#Python`
- `#Flask`
- `#SQLite`
- `#FullTextSearch`
- `#SoftwareEngineering`
