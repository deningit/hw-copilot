# Project: HW Copilot (Browser Extension + FastAPI ML Backend)

## Overview
A monorepo containing a Manifest V3 browser extension (Edge/Chrome) for extracting homework from `gosuslugi.ru/school/homework` and a FastAPI backend that routes tasks, fetches/caches textbook solutions, processes teacher attachments, normalizes solutions via VLM into clean Markdown/LaTeX, and compiles everything into a single PDF.

## Repository Structure
```text
hw-copilot/
├── AGENTS.md
├── README.md
├── .gitignore
├── .env.example
├── docker-compose.yml
├── extension/               # Chrome/Edge Manifest V3 (Vanilla JS only)
│   ├── manifest.json
│   ├── intercept.js         # MAIN world XHR interceptor for `datamart`
│   ├── content.js           # Parses `student_homeworks_materials`, downloads attachments as Blobs
│   ├── popup.html
│   └── popup.js
└── backend/                 # Python 3.12+ (FastAPI + Taskiq + Playwright)
    ├── Dockerfile
    ├── pyproject.toml
    ├── app/
    │   ├── main.py          # FastAPI endpoints (/jobs, /health)
    │   ├── config.py        # pydantic-settings loaded from .env
    │   ├── schemas.py       # Shared Pydantic v2 contracts
    │   ├── worker.py        # Redis + Taskiq async workers
    │   └── services/
    │       ├── router.py    # LLM Structured Outputs task router
    │       ├── gdz_fetcher.py # Cached textbook solution fetcher (DB cache -> scraper)
    │       ├── extractor.py # Teacher attachment parser (.docx, .pdf, images)
    │       ├── vlm.py       # VLM OCR -> clean Markdown + LaTeX
    │       └── renderer.py  # Jinja2 + KaTeX -> PDF via Playwright
    ├── templates/
    │   └── report.html
    └── tests/
        ├── fixtures/        # Anonymized `datamart` JSON samples
        └── test_router.py
```

## Architecture & Data Flow
1. **Extension (`extension/`)**:
   - Vanilla JavaScript only. No React, TypeScript, Webpack, or Vite.
   - Intercepts `XMLHttpRequest` to `datamart` where `obj_type === "student_homeworks_materials"`.
   - Groups homework by `plan_ready_date`, preserving `issue_date`, `subject_name`, `description`, and `materials`.
   - **Security Rule**: Gosuslugi cookies, tokens, and credentials NEVER leave the browser. Teacher attachments are fetched locally inside the browser as `Blob`s and uploaded to `backend/` via `multipart/form-data`.
2. **Backend (`backend/`)**:
   - **Router (`services/router.py`)**: Uses LLM with strict Pydantic Structured Outputs to classify each homework item into:
     - `gdz_lookup` (extracts structured references like exercise numbers, pages, or paragraphs).
     - `attachment_task` (uses uploaded file content).
     - `generate_text` (essays, tables, summaries).
     - `ignore` (PE exercises, oral reading if disabled, "bring tools").
   - **Textbook Solutions (`services/gdz_fetcher.py` + `services/vlm.py`)**:
     - Always check Postgres cache by `(textbook_slug, normalized_query)` before scraping.
     - If cache miss: fetch solution image(s) via scraper adapter (`curl_cffi` first, Playwright fallback), run VLM to transcribe into clean Markdown + LaTeX (removing watermarks/ads), save to cache.
   - **Attachments (`services/extractor.py`)**:
     - `.docx` -> `python-docx`.
     - `.pdf` -> `PyMuPDF` (`fitz`); if text per page < 50 chars, render pages to PNG and send to VLM.
     - `.jpg`/`.png` -> send directly to VLM.
     - Enforce hard limits: max file size 15 MB, max 5 pages per attachment.
   - **PDF Compiler (`services/renderer.py`)**:
     - Renders all completed tasks for the target date into a single HTML via `Jinja2` + `KaTeX`, then exports to PDF using headless Chromium (`Playwright`).

## Coding Standards
- **Minimal & Readable**: Prefer flat, explicit functions over deep class hierarchies, factories, or over-engineered abstractions. Every module should be easy to read and explain orally.
- **Strict Typing**: Use Pydantic v2 models for all API payloads, LLM Structured Outputs, and internal task contracts.
- **Configuration**: All secrets, model names, API URLs, and limits must live in `backend/app/config.py` using `pydantic-settings`. Never hardcode API keys or personal student IDs.
- **No Unsolicited Scope Creep**: Do not add Qdrant, RAG indexing, OAuth, or billing systems unless explicitly requested.

## Agent Workflow
- Work in small vertical slices. Only implement the currently requested step.
- Before modifying files, briefly list which files will be created or edited.
- After any Python change, run `ruff check` and `pytest` inside `backend/`.
- Keep `backend/tests/fixtures/` strictly anonymized (no real student IDs, names, or school IDs).