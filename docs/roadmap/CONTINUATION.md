# Next Session Context

Project: D:\Multimodal-Document-Intelligence  
Current release: 0.6.0

## Phase status
- Phase 0: architecture/scaffold complete.
- Phase 1: upload/document library complete; PostgreSQL application runtime previously unprovisioned.
- Phase 2: native PDF extraction and OCR complete.
- Phase 3: hybrid retrieval and extractive cited Q&A complete; pgvector path implemented.
- Phase 4: structured tables, selective mixed-page OCR, figure/chart candidates, visual crops, and frontend rendering complete.
- Phase 5: on-demand document comparison, text/section/table diffs, and selected-evidence JSON/CSV/Markdown exports complete.
- Phase 6: single-tenant security, ClamAV integration, durable extraction queue/worker, Docker Compose deployment baseline, Playwright security E2E, and regression checks complete.

## Phase 6 implementation
- API authentication and request hardening: backend/app/core/security.py
- Production settings validation: backend/app/core/config.py
- ClamAV stream scanning and upload storage: backend/app/services/storage.py
- Active PDF action rejection: backend/app/api/documents.py
- Persistent job model: backend/app/models/processing_job.py
- Migration: backend/migrations/versions/0005_processing_jobs.py
- Queue/status API: backend/app/api/jobs.py
- Worker: backend/app/worker.py
- Frontend bearer-token gate and background job polling: frontend/src/App.tsx
- Playwright config/spec: frontend/playwright.config.ts, frontend/e2e/security.spec.ts
- Deployment: docker-compose.yml, backend/Dockerfile, frontend/Dockerfile, frontend/nginx.conf
- Environment templates: .env.example and backend/.env.example
- Phase 6 note: docs/roadmap/PHASE-6-COMPLETION.md

## API
- All /api/v1 routes require Authorization: Bearer <API_ACCESS_TOKEN> when configured.
- Production requires API_ACCESS_TOKEN >=32 characters, explicit CORS origins, CLAMAV_REQUIRED=true, and CLAMAV_HOST.
- POST /api/v1/documents/{document_id}/extract/jobs?use_ocr=true queues extraction.
- GET /api/v1/jobs/{job_id} returns queued/running/completed/failed status.
- Existing synchronous extraction route remains available for compatibility.
- Production docs/OpenAPI endpoints are disabled.
- API token is shared across the workspace; no multi-user ownership model.

## Verification
- Backend suite: 46 passed, including PostgreSQL pgvector SQL compilation coverage.
- Frontend TypeScript + Vite production build passed.
- Playwright: 2 Microsoft Edge tests passed.
- Alembic head: 0005_processing_jobs; clean temporary SQLite migration upgrade passed.
- Docker API, worker, and frontend images built; all five Compose services reached healthy/running state.
- PostgreSQL 16 migration head 0005 and pgvector 0.8.7 verified.
- ClamAV health and INSTREAM PING/PONG verified; direct EICAR signature detection passed.
- Clean-PDF upload, malware scan, durable worker extraction, PostgreSQL pgvector hybrid search, and cited Q&A passed; clean test data was cleaned.
- A separate synthetic PDF with EICAR bytes appended after its EOF marker was accepted by PDF-aware scanning; this specific malware-rejection test failed and its temporary record/files remain pending cleanup approval.
- Frontend health check and homepage returned HTTP 200; unauthenticated API requests returned HTTP 401.
## Known limitations
- Shared token grants access to every workspace document.
- Rate limiting is per process, not distributed.
- PDF metadata validation runs in API container; worker extraction runs in its own constrained container.
- No scheduled retention, automated backup/restore, immutable audit trail, or TLS reverse proxy is included.
- Indexing/comparison remain synchronous.
- A production deployment must terminate TLS and keep internal services private.

## Commands
Backend:
    cd D:\Multimodal-Document-Intelligence\backend
    .\.venv\Scripts\python.exe -m pytest -q

Frontend:
    cd D:\Multimodal-Document-Intelligence\frontend
    npm run build
    npm run test:e2e

Compose validation:
    cd D:\Multimodal-Document-Intelligence
    docker compose --env-file .env.example config --quiet

Package:
    cd D:\Multimodal-Document-Intelligence\scripts
    powershell -ExecutionPolicy Bypass -File .\package-phase6.ps1

## Next milestone
Before multi-user or public deployment, implement account identity/document ownership and a dedicated PDF parser sandbox, then perform a live Postgres/pgvector/ClamAV deployment smoke test.
