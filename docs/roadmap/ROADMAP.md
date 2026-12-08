# Implementation Roadmap

## Phase 0: Architecture and scaffold
**Status: Complete**
- Modular-monolith boundaries, repository structure, architecture docs, ADR, and roadmap.

## Phase 1: Foundation and secure PDF upload
**Status: Complete; PostgreSQL 16 Compose runtime verified**
- FastAPI, settings, health endpoints, OpenAPI, SQLAlchemy models, Alembic.
- PDF signature/type/size/page validation, generated storage names, SHA-256, atomic local storage.
- Document create/list/retrieve/delete API and React document library.
- Backend tests and frontend production build.
- SQLite development path and PostgreSQL 16 Compose runtime verified; migration chain reaches 0005_processing_jobs.

## Phase 2: PDF extraction and OCR
**Status: Complete**
- Native text extraction and digital/scanned/mixed/blank page classification.
- Tesseract and optional PaddleOCR adapters.
- Normalized paragraphs, tables, figures, OCR blocks, page provenance and bounding boxes.
- Persisted extraction API and frontend preview.
- Synthetic OCR benchmark and tests.

## Phase 3: Search and evidence-backed Q&A
**Status: Complete; PostgreSQL pgvector hybrid-search runtime verified**
- Page-aware chunking and provenance.
- Deterministic 256-dimensional hashed lexical feature vectors.
- Hybrid BM25-style lexical and cosine vector retrieval.
- PostgreSQL pgvector migration/query path and SQLite JSON fallback.
- Search API and extractive Q&A with page citations and insufficient-evidence behavior.
- Frontend Ask this document panel.
- Phase 3 verification: 23 backend tests passed; SQLite migration at 0004_pgvector_index; frontend build passed.

Quality boundary: local vectors are hashed lexical features, not pretrained contextual embeddings. Q&A is extractive. The PostgreSQL path was smoke-tested against the Compose PostgreSQL 16/pgvector 0.8.7 runtime; a separate hosted PostgreSQL deployment remains environment-specific.

## Phase 4: Tables, charts, and multimodal understanding
**Status: Complete for the deterministic local extraction baseline**

- [x] Preserve native table cells as structured rows and columns.
- [x] Include Markdown table representation, cell matrix, row/column counts, and source bounding boxes.
- [x] Capture Tesseract word-level bounding boxes and confidence metadata.
- [x] Reconstruct scanned table rows and columns heuristically from OCR word geometry.
- [x] Selectively OCR embedded image regions on mixed pages without re-OCRing the full page.
- [x] Persist image-region provenance and merge recognized text into page text for search/indexing.
- [x] Detect vector-chart candidates using drawing density, numeric labels, and chart-related text signals.
- [x] Classify embedded image figures and retain heuristic chart-candidate signals.
- [x] Link visual regions to nearby extracted page text context and page-coordinate provenance.
- [x] Add on-demand bounded PNG crop endpoint for figure/chart blocks.
- [x] Render structured tables and visual previews in the frontend.
- [x] Add regression tests for native tables, OCR table reconstruction, vector charts, selective mixed-page OCR, and visual crop API.
- [x] Update documentation and produce a verified GitHub-ready archive.

Verification recorded 2026-12-06:
- 28 backend tests passed (2 upstream deprecation warnings).
- SQLite Alembic remains at 0004_pgvector_index (head); no Phase 4 migration was required.
- OpenAPI visual crop route registration verified.
- Frontend TypeScript and Vite production build passed.
- Phase 4 archive verified with required source, tests, and documentation.

Quality boundary:
- Scanned table structure is a geometry-based heuristic. Merged cells, multi-line cells, borderless layouts, and irregular spacing need source-page review.
- Chart classification detects candidates; it does not interpret axes, legends, plotted series, or numerical values.
- Visuals are cropped from the original PDF for review. No vision-language captioning model is configured.
- Mixed-page selective OCR uses the Tesseract region-capable adapter. The optional PaddleOCR adapter remains full-page only for scanned-page extraction.
- PostgreSQL/pgvector runtime verification was subsequently completed during Phase 6 against the Compose PostgreSQL 16 stack.

## Phase 5: Document comparison and exports
**Status: Complete for the deterministic local comparison baseline**
- [x] Compare two distinct, fully extracted document versions with source metadata and SHA-256 fingerprints.
- [x] Detect page-aligned text additions, removals, and modifications using normalized line diffs.
- [x] Identify heading-like sections and report section content/visual-block changes with page references.
- [x] Compare structured tables by extraction order and report cell-level row/column changes with source page and bounding boxes.
- [x] Generate stable change identifiers and aggregate added/removed/modified summaries.
- [x] Export full or selected changes as JSON, CSV, and Markdown with document fingerprints and evidence references.
- [x] Add frontend document-pair selection, diff review, change selection, and export controls.
- [x] Add API and regression tests; no schema migration required.

Verification recorded 2026-12-06:
- Backend suite: 33 tests passed (2 upstream deprecation warnings).
- Frontend TypeScript and Vite production build passed.
- Comparison and export routes registered in OpenAPI.
- Phase 5 archive verified with required files and runtime/secret exclusions.

Quality boundary:
- Text alignment is by physical page number; page insertion/reflow can create noisy diffs.
- Tables are paired by extraction order, not semantic identity. A changed table order can cause cascading comparisons.
- Section identification uses heading-like text heuristics, not semantic section matching.
- OCR and heuristic table extraction errors can appear as document changes. Review exported evidence against source PDFs.
- Comparisons are generated on demand and are not persisted as immutable audit records. Authentication and document-level authorization remain Phase 6 work.

## Phase 6: Hardening and deployment
**Status: Complete for a single-tenant protected deployment baseline; multi-user authorization and live production deployment remain follow-on work.**
- [x] Shared bearer-token authentication for all versioned API endpoints; production requires a strong configured token.
- [x] Frontend session-only token gate with explicit lock.
- [x] ClamAV INSTREAM malware scanning; production fails closed when scanner is unavailable.
- [x] Reject active PDF JavaScript/actions, retain file signature, streaming byte, page-count, encrypted/malformed checks.
- [x] Request size enforcement, per-process rate limits, CORS allowlist, security headers, request IDs, structured request logs.
- [x] Durable PostgreSQL extraction job queue, row-locked worker, status API, frontend polling, and migration 0005_processing_jobs.
- [x] Separate constrained non-root API and worker containers; non-root Nginx frontend.
- [x] Docker Compose for PostgreSQL/pgvector, ClamAV, API, worker, and frontend with resource caps and persistent volumes.
- [x] Playwright Microsoft Edge security E2E and backend security/job regression coverage.
- [x] Deployment, environment, and operational documentation.

Verification recorded 2026-12-06:
- 46 backend tests passed, including PostgreSQL pgvector SQL compilation coverage.
- Frontend TypeScript and Vite production build passed.
- 2 Playwright E2E tests passed in Microsoft Edge.
- Clean temporary SQLite migration upgrade reached 0005_processing_jobs; Alembic head is 0005_processing_jobs.
- Docker API, worker, and frontend images built successfully; all five Compose services reached healthy/running state.
- PostgreSQL 16 migration head 0005 and pgvector 0.8.7 verified.
- ClamAV health, INSTREAM PING/PONG, and EICAR signature detection passed.
- Live upload, scanner, PostgreSQL persistence, worker extraction, pgvector hybrid search, and cited Q&A smoke tests passed.
- Frontend health check and homepage returned HTTP 200; API bearer-token enforcement returned HTTP 401 without a token.

Security boundary:
- Authentication is a single shared workspace token. There are no user accounts, per-document ACLs, roles, or tenant isolation.
- Rate limiting is per process and must be replaced/shared before horizontal scaling.
- PDF metadata validation still parses in the API container; extraction runs in a separate constrained worker container, not a per-document sandbox.
- Document deletion cascades to extracted pages, chunks, and jobs, but there is no scheduled retention or automated backup/restore.
- Search/index and comparison remain synchronous.
- Compose serves HTTP on port 8080 and must sit behind a trusted TLS reverse proxy before public exposure. The local Compose stack has been built and smoke-tested; production load testing remains.
- Production deployment requires an explicit CORS origin, a strong API_ACCESS_TOKEN, and a reachable ClamAV service.

## Delivery rule
At the end of each phase: run relevant checks, update README and roadmap, write a completion note and continuation context, and prepare a GitHub-ready archive. Do not move to the next phase while a critical exit gate is failing.
