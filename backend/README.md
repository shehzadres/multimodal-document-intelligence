# Backend

## Setup
Python 3.10 or newer is supported.

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt
    Copy-Item .env.example .env

Set DATABASE_URL in .env. PostgreSQL is the target; SQLite is supported for local development and automated tests. PostgreSQL retrieval requires pgvector. Configure TESSERACT_CMD, OCR_LANGUAGE, and OCR_DPI for OCR. Tesseract 5.x and English language data must be installed separately on Windows.

## Database

    alembic upgrade head
    alembic current

The migration chain currently ends at 0004_pgvector_index. Phase 4 adds metadata to the existing JSON page-block field, so no schema migration was required.

## Run API

    uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

Interactive API docs: http://127.0.0.1:8000/docs

## Tests

    python -m pytest -q

Tests use isolated in-memory SQLite and temporary upload storage. They do not touch the configured development database or real user documents.

## API routes

- GET /health/live: process liveness.
- GET /health/ready: database connectivity.
- POST /api/v1/documents: validate and upload a PDF.
- GET /api/v1/documents: paginated document list.
- GET /api/v1/documents/{id}: retrieve metadata.
- DELETE /api/v1/documents/{id}: delete metadata, stored file, page extractions, and indexed chunks.
- POST /api/v1/documents/{id}/extract: extract digital text, OCR scanned pages, selectively OCR image regions on mixed pages, and detect tables/visuals.
- GET /api/v1/documents/{id}/extraction: retrieve persisted page-level extraction data.
- POST /api/v1/documents/{id}/index: build or rebuild page-aware chunks and vectors.
- POST /api/v1/documents/{id}/search: hybrid BM25/vector search with page and block provenance.
- POST /api/v1/documents/{id}/ask: extractive answer with page citations or insufficient-evidence response.
- GET /api/v1/documents/{id}/pages/{page_number}/visuals/{block_index}: render a bounded PNG crop for a figure or chart block.

## Phase 4 extraction behavior

Native tables include a structured cell matrix, row/column counts, source bounds, and Markdown representation. Scanned tables are reconstructed heuristically from Tesseract word-level bounding boxes. Review inferred cells against the original page, particularly for merged cells, multi-line cells, and borderless tables.

Mixed pages preserve native text and selectively OCR each embedded image rectangle. OCR blocks retain image-region index and source bounds. Extracted text is merged into the page text and can be indexed by Phase 3 retrieval.

Image figures and vector-heavy chart candidates retain page bounds and nearby text context. Chart detection is heuristic: it does not interpret axes, legends, plotted series, or numeric values. The visual endpoint renders the original PDF region on demand. It does not create duplicate image files or automatically caption figures.

## OCR providers

Tesseract is the default CPU-friendly provider. The PaddleOCR adapter is optional and has a separate dependency file:

    python -m pip install -r requirements-ocr-paddle.txt

PaddleOCR is available for full-page scanned PDFs. Selective OCR of embedded regions on mixed pages currently uses the Tesseract adapter.

## Important boundaries

Current Q&A is extractive and local vectors are deterministic hashed lexical features, not pretrained contextual embeddings. PostgreSQL pgvector runtime verification awaits a provisioned PostgreSQL server and application credentials. Authentication, per-user authorization, malware scanning, parser isolation, quotas, retention policy, and hardened deployment remain future work.
