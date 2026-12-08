# Multimodal Document Intelligence

A modular document-intelligence workspace for understanding PDFs, scanned pages, tables, and embedded figures. The first release focuses on traceable evidence, reliable ingestion, and replaceable AI providers.

## Current status

- Phase 0: Architecture and repository scaffold complete.
- Phase 1: Secure PDF upload, metadata persistence, document library UI, and API tests complete. SQLite is used for local development; the PostgreSQL 16 Compose runtime and migration chain are verified.
- Phase 2: PDF text extraction, page classification, Tesseract and PaddleOCR providers, normalized page blocks, persistence, extraction API, preview UI, and local verification complete.
- Phase 3: page-aware chunking, hybrid lexical/vector retrieval, PostgreSQL pgvector query path, evidence-grounded extractive Q&A, citations, and evaluation tests complete. PostgreSQL 16/pgvector runtime retrieval has been smoke-tested.
- Phase 4: structured native/scanned table extraction, selective OCR for embedded images on mixed pages, figure and chart-candidate classification, visual crop API, cross-modal text context, and UI rendering complete.
- Phase 5: version comparison, page-level text diffs, heading-based section diffs, structured table cell diffs, selected-evidence JSON/CSV/Markdown exports, and comparison UI complete.
- Phase 6: single-tenant bearer-token protection, ClamAV upload scanning, active-PDF action rejection, request hardening, durable extraction jobs/worker, Docker Compose deployment baseline, and Playwright security E2E complete. See docs/roadmap/PHASE-6-COMPLETION.md for the deployment boundary.

## Phase 1 capabilities

- PDF-only upload with extension and file-signature checks.
- Streaming upload size enforcement (50 MB default), generated storage names, SHA-256 fingerprints, and safe local storage.
- PDF parser validation, encrypted/empty document rejection, and a 500-page default limit.
- Document library with pagination, metadata, retrieval, and deletion.
- FastAPI health endpoints and OpenAPI docs.
- SQLAlchemy 2 models and Alembic migrations.
- React + TypeScript frontend with search and upload feedback.

## Phase 2 capabilities

- PyMuPDF native text extraction with page-level provenance.
- Page classification as digital, scanned, mixed, or blank.
- Tesseract OCR adapter using configurable language and DPI, returning line-level text, confidence, and page-coordinate bounding boxes.
- PaddleOCR adapter behind the same provider interface, verified in an isolated optional environment.
- Normalized paragraph, table, figure, and OCR text blocks with bounding boxes and source metadata.
- Page extraction persistence, word/character counts, image coverage, OCR status, engine, and warnings.
- POST /api/v1/documents/{document_id}/extract to process a PDF.
- GET /api/v1/documents/{document_id}/extraction to retrieve persisted page results.
- In-library extraction preview with page classification, OCR status, extracted text, block metadata, and warnings.
- Re-running extraction replaces that document's page results, making the operation idempotent. Deleting a document also deletes its page extraction records.

### Extraction behavior and boundaries

Digital pages use the embedded text layer. Scanned pages use OCR when enabled. Mixed pages preserve native text and selectively OCR embedded image regions using clipped page renders. Blank pages remain persisted so page numbering stays stable.

Native tables preserve a structured cell matrix, row/column counts, bounding boxes, and Markdown representation using PyMuPDF find_tables(). Scanned tables are reconstructed heuristically from Tesseract word boxes by row alignment and horizontal gaps. These reconstructed cell boundaries must be reviewed against the source image, especially for merged cells, multi-line cells, and borderless layouts.

Image and vector chart candidates retain page coordinates, dimensions/signals, and nearby extracted text context. The visual crop API renders the source PDF region on demand. Chart detection is a heuristic candidate classifier, not chart OCR or numeric series interpretation; figures are exposed as crops for human review. Blank pages are retained as page records so page numbering remains stable.

### OCR benchmark

Run from the backend directory:

    .\.venv\Scripts\python.exe ..\scripts\benchmark_ocr.py

The script creates a local synthetic scanned PDF, measures available providers, compares recognized tokens with known text, and writes ml/evaluation/ocr-benchmark-phase2.json. Verified on 2026-12-05:

| Engine | Latency | Matched tokens | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| Tesseract | 0.806 s | 14/14 | 1.000 | 1.000 | 1.000 |
| PaddleOCR | 3.811 s | 14/14 | 1.000 | 1.000 | 1.000 |

This is one synthetic page, not a representative accuracy, throughput, or production ranking. PaddleOCR's first-use model initialization is included in the measured call, so its latency is not a steady-state throughput figure. Use a larger representative corpus before selecting a default engine for a real workload.

Optional PaddleOCR dependencies are isolated from the core backend. Use a dedicated virtual environment and the pinned requirements in backend/requirements-ocr-paddle.txt. PaddleOCR downloads model weights on first use and can consume substantial disk, memory, and CPU.

## Phase 3 capabilities

- Page-aware, block-aware chunking with a 220-word target and 35-word overlap. Each chunk retains its document, extraction page, page number, source type, bounding box, block metadata, and offsets.
- Idempotent indexing: rebuilding a document index replaces its prior chunks.
- Hybrid retrieval combining BM25-style lexical ranking (70%) with cosine vector similarity (30%).
- Dependency-light, deterministic 256-dimensional hashed lexical feature vectors for the local baseline. These are not pretrained semantic embeddings; they provide reproducible vector retrieval without downloading a large model.
- PostgreSQL uses the pgvector extension and cosine-distance operator when the database is PostgreSQL. SQLite stores the same vectors as JSON and performs cosine scoring locally for development and tests.
- Extractive question answering returns supporting passages and page citations. It explicitly returns an insufficient-evidence result when retrieval scores do not meet the threshold; it does not invent a generative answer.
- Frontend question panel automatically indexes an extracted document and displays the answer, confidence label, and page-level evidence excerpts.

### Phase 3 API

- POST /api/v1/documents/{document_id}/index builds or rebuilds page-aware chunks.
- POST /api/v1/documents/{document_id}/search accepts a query and limit, returning ranked passages with lexical/vector scores and provenance.
- POST /api/v1/documents/{document_id}/ask accepts a question and limit, returning an extractive response, citations, confidence, and insufficient_evidence.

Index a document only after extraction. Re-index after re-running extraction so the chunk store reflects the latest page results. Deleting a document removes its chunks and page extractions.

### PostgreSQL and pgvector

The migration chain now includes 0004_pgvector_index. It creates the vector extension and a 256-dimensional vector column on PostgreSQL; SQLite uses a JSON variant for local portability. The PostgreSQL path was exercised against the Compose PostgreSQL 16 runtime with pgvector 0.8.7. The migration role successfully created the vector extension and a live hybrid-search request returned vector similarity results. A separate provisioned PostgreSQL service must likewise support pgvector and allow the migration role to create it (or have it pre-installed).

The local hashed feature vectors are lexical representations, not contextual language-model embeddings. A pretrained semantic embedding provider and reranking remain quality upgrades for a representative evaluation corpus, not claims made by this baseline.

## Phase 4 capabilities

- Native table extraction with structured cell arrays, row/column counts, source bounding boxes, and Markdown output.
- Scanned-table reconstruction from Tesseract word-level bounding boxes using line clustering and horizontal-gap column grouping.
- Mixed-page selective OCR: embedded image rectangles are rendered and OCRed independently, preserving native text and recording region provenance.
- Figure and vector-chart candidate detection with visual kind, heuristic signals, and nearby text context.
- On-demand PNG crop endpoint for extracted figure/chart blocks; original PDFs remain the source of truth and no duplicate image files are stored.
- Frontend structured table rendering and visual crop previews alongside extraction provenance.
- Cross-modal links are represented through shared page/block coordinates and nearby text context, allowing visual evidence to be connected to extracted page text.

### Phase 4 API

- GET /api/v1/documents/{document_id}/pages/{page_number}/visuals/{block_index} renders a bounded PNG crop for a persisted figure or chart block. The scale parameter accepts values from 1.0 to 3.0.
- Existing POST /api/v1/documents/{document_id}/extract now returns structured table cells, image-region OCR blocks, and chart/figure metadata in the page blocks array.

No database migration was required: the existing page-block JSON column stores the expanded metadata contract. Re-run extraction on previously processed PDFs to populate the new fields.

### Phase 4 quality boundary

Scanned table reconstruction is geometric and heuristic, not a trained table-structure-recognition model. Chart candidates are identified using vector-drawing density and text signals; the pipeline does not claim to read plotted values, axes, legends, or series. Figure crops are rendered for review rather than automatically captioned by a vision model. Validate complex layouts against their source pages.

## Phase 5 capabilities

- Compare two distinct, fully extracted PDFs. The report records both document IDs, filenames, SHA-256 fingerprints, page counts, and creation timestamps.
- Detect added, removed, and modified text lines with page-level before/after evidence.
- Group heading-like content into heuristic sections and compare section text plus linked visual-block provenance.
- Compare structured table matrices and report individual changed cells with row/column coordinates, page numbers, and table bounding boxes.
- Stable change IDs allow users to select exactly which changes to export.
- Export full or selected reports as JSON, CSV, or Markdown. Exports retain source filenames, fingerprints, page references, and the comparison method limitations.
- Frontend comparison workspace supports selecting earlier/later versions, reviewing text/table/section changes, selecting evidence, and downloading exports.

### Phase 5 API

- POST /api/v1/documents/{before_id}/compare/{after_id} creates an on-demand comparison report. Both documents must be fully extracted.
- POST /api/v1/documents/{before_id}/compare/{after_id}/export accepts a format (`json`, `csv`, or `markdown`) and an optional `change_ids` array and returns a downloadable report. An empty change_ids list exports all changes; a populated list exports only the selected stable IDs.
- No migration is required. Comparison reports are computed from persisted page extraction blocks and are not stored as immutable audit records.

### Phase 5 quality boundary

Text is aligned by physical page number, so inserted pages or layout reflow may produce noisy changes. Tables are paired by extraction order rather than semantic identity. Section boundaries use heading-like text heuristics. OCR and heuristic table-extraction mistakes can appear as real changes. Always review changed values against the original PDFs. Document-level authorization and immutable audit history are not implemented until the hardening phase.

## Phase 6 security and deployment

- All versioned API endpoints require Authorization: Bearer API_ACCESS_TOKEN when configured. Production requires a token of at least 32 characters, explicit CORS origins, and a required reachable ClamAV scanner. Swagger/OpenAPI documentation is disabled in production.
- The browser access gate stores the shared workspace token in sessionStorage only and supports locking the workspace.
- PDF uploads retain streaming byte and page-count limits, are scanned with ClamAV INSTREAM before storage, and reject active JavaScript, launch actions, embedded files, and other active PDF actions.
- API request limits, upload rate limits, security headers, request IDs, and structured request logs are enabled. Rate limits are per-process, not distributed.
- Extraction can be queued through POST /api/v1/documents/{document_id}/extract/jobs and polled through GET /api/v1/jobs/{job_id}. A separate worker claims durable PostgreSQL jobs. Existing synchronous extraction remains for compatibility.
- Migration 0005_processing_jobs adds the persistent job queue.
- Docker Compose provides PostgreSQL 16 with pgvector, ClamAV, API, extraction worker, and non-root Nginx frontend. The Compose upload cap is 20 MB to remain within the default ClamAV stream size; local development retains the 50 MB default. API and worker containers use read-only root filesystems, dropped capabilities, no-new-privileges, and CPU/memory/PID limits.

### Production deployment

1. Copy .env.example to .env and replace the database password and API token with independent random secrets. Generate secrets with python -c "import secrets; print(secrets.token_urlsafe(48))".
2. Validate with docker compose config.
3. Start with docker compose up --build -d.
4. Follow docker compose logs -f api worker clamav while the database migrations and ClamAV signature database initialize.
5. Open http://localhost:8080 and enter API_ACCESS_TOKEN.
6. Terminate TLS at a trusted reverse proxy before public exposure; update CORS_ORIGINS to the exact HTTPS origin.

Do not use docker compose down -v unless intentionally deleting the database, uploaded documents, and ClamAV signatures.

### Phase 6 security boundary

This is a single-tenant shared-token workspace, not a multi-user account system. Anyone with the token can access every document. There are no per-document ownership rules or roles. Rate limiting is process-local. PDF metadata validation runs in the API container; extraction runs in a separate constrained worker container, not a dedicated per-document parser sandbox. Document deletion cascades through extraction, chunks, and jobs, but scheduled retention and backup/restore automation are not included. Search/index and comparison remain synchronous. The local Compose stack has been built and smoke-tested against PostgreSQL 16/pgvector and ClamAV. It exposes HTTP only on port 8080 and must sit behind a trusted HTTPS reverse proxy before public exposure.

## Technology

- Backend: Python 3.10+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PyMuPDF.
- OCR: Tesseract 5.x via pytesseract; PaddleOCR 2.x with PaddlePaddle 2.x as an optional provider.
- Database: PostgreSQL is the target. SQLite is configured for local development until PostgreSQL credentials/database are provisioned.
- Frontend: React 19, TypeScript, Vite 6.
- Tests: Pytest, FastAPI TestClient, HTTPX, Playwright E2E (Microsoft Edge).

## Run locally on Windows

Backend terminal:

    cd D:\Multimodal-Document-Intelligence\backend
    .\.venv\Scripts\Activate.ps1
    alembic upgrade head
    uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

API docs: http://127.0.0.1:8000/docs

Frontend in a second terminal:

    cd D:\Multimodal-Document-Intelligence\frontend
    npm run dev

Open http://127.0.0.1:5173.

### Tesseract setup

Install Tesseract OCR 5.x and ensure English language data (eng) is available. Configure TESSERACT_CMD, OCR_LANGUAGE, and OCR_DPI in backend/.env. The default OCR DPI is 180 to balance recognition and CPU cost.

## Database

The connection template is in backend/.env.example. Copy it to backend/.env, create a least-privilege application role and database, then set DATABASE_URL before running alembic upgrade head.

The local development profile uses SQLite. PostgreSQL is the intended deployment database; PostgreSQL migration still needs to be applied after the application role/database are provisioned.

Never commit .env or put real credentials in source control.

## Tests and checks

Backend:

    cd D:\Multimodal-Document-Intelligence\backend
    .\.venv\Scripts\python.exe -m pytest -q
    .\.venv\Scripts\alembic.exe upgrade head
    .\.venv\Scripts\alembic.exe current

Frontend:

    cd D:\Multimodal-Document-Intelligence\frontend
    npm run build
    npm run test:e2e

Extraction worker (when using the durable queue locally):

    cd D:\Multimodal-Document-Intelligence\backend
    .\.venv\Scripts\python.exe -m app.worker

Phase 2 verification on 2026-12-05: 19 backend tests passed, SQLite migration reached 0002_page_extractions, TypeScript/Vite production build passed, and both OCR providers completed the synthetic benchmark. Phase 3 verification on 2026-12-05: 23 backend tests passed, SQLite migration reached 0004_pgvector_index (head), and the TypeScript/Vite production build passed. Phase 4 verification on 2026-12-06: 28 backend tests passed, the SQLite migration remained at 0004_pgvector_index (head), the visual crop route was present in OpenAPI, and the TypeScript/Vite production build passed. Phase 5 verification on 2026-12-06: 33 backend tests passed, the comparison/export routes were present in OpenAPI, and the TypeScript/Vite production build passed. Phase 6 verification on 2026-12-06: 46 backend tests passed, 2 Playwright Microsoft Edge E2E tests passed, frontend production build passed, Alembic reached 0005_processing_jobs, Docker API/worker/frontend images built, and all five Compose services reached healthy/running state. Live upload, ClamAV scan, PostgreSQL persistence, worker extraction, pgvector hybrid search, and cited Q&A smoke tests passed.

## Security boundaries

Phase 6 provides a single-tenant shared bearer-token gate, ClamAV upload scanning, active-PDF action rejection, process-local request quotas, security headers, a durable extraction worker, and a constrained Docker Compose deployment baseline. It is not a production security certification: there are no individual accounts or per-document ACLs, rate limits are not distributed, parser metadata validation remains in the API container, and scheduled retention/backup are not configured. The Compose endpoint is HTTP-only and must sit behind HTTPS before public exposure. Docker image builds and the local PostgreSQL/pgvector/ClamAV runtime smoke tests have passed.

## Repository map

- backend/app: API, configuration, database, models, schemas, OCR/PDF adapters, extraction, multimodal analysis, visual rendering, and retrieval services.
- backend/migrations: versioned database schema through 0005_processing_jobs.
- backend/tests: upload, extraction, OCR, multimodal tables/charts, visual rendering, retrieval, comparison, authentication, scanner protocol, and job queue tests.
- frontend/e2e: Playwright workspace access and lock/unlock tests.
- frontend/src: document-library and extraction-preview interface.
- scripts: local OCR benchmark utility and packaging scripts.
- docs: architecture, decisions, roadmap, and phase handoffs.
- ml/evaluation: reproducible benchmark output.
- data: non-sensitive sample documents only.
- storage: local uploads; ignored by Git.
