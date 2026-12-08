# Phase 6 Completion: Security and Deployment Baseline

Release: 0.6.0  
Date: 2026-12-06  
Status: Complete for a single-tenant protected deployment baseline

## Delivered

### API access protection
- Bearer-token middleware protects every /api/v1 endpoint.
- Production configuration rejects missing/short tokens, wildcard CORS, or a missing required malware scanner.
- Token comparison uses constant-time HMAC comparison.
- OpenAPI, Swagger UI, and ReDoc are disabled in production.
- Frontend access gate keeps the bearer token in sessionStorage only and provides an explicit lock action.
- The token is a shared workspace credential, not a multi-user identity system.

### Upload and parser hardening
- Existing streaming upload byte limit and page-count limits retained.
- Content-Length is rejected early when it exceeds the configured upload ceiling.
- ClamAV INSTREAM scanning is integrated before the temporary upload is atomically promoted to stored PDF.
- Production requires the scanner and fails closed when it is unavailable.
- PDF catalog objects are checked for JavaScript, launch actions, embedded files, OpenAction, and additional actions.
- Encrypted, malformed, empty, oversized, and active-content PDFs are rejected.
- Stored filenames remain random; deletion verifies that paths remain inside the configured storage root.

### Request security and observability
- Per-client fixed-window API and upload rate limits.
- Security response headers: nosniff, frame denial, referrer policy, permissions policy, and cross-origin resource policy.
- Production HSTS header; TLS must be terminated by the public reverse proxy.
- Explicit CORS origins and no credentialed cross-origin cookies.
- Request IDs are returned to clients and included in structured completion logs.
- Nginx serves a restrictive Content-Security-Policy and hides its version.

### Durable extraction processing
- Added PostgreSQL-backed processing_jobs table and Alembic migration 0005_processing_jobs.
- Added enqueue/status API routes:
  - POST /api/v1/documents/{document_id}/extract/jobs
  - GET /api/v1/jobs/{job_id}
- Worker claims queued jobs using row-level locking and skip-locked semantics on PostgreSQL.
- Stale running jobs older than 15 minutes can be reclaimed after a worker restart.
- Frontend queues extraction and polls job status.
- Added a dedicated worker container in Compose.

### Deployment
- Backend Docker image uses Python 3.11, Tesseract, and a non-root application user.
- Frontend is served by non-root Nginx on container port 8080.
- Compose includes PostgreSQL 16 with pgvector, ClamAV, API, extraction worker, and frontend. Production upload size is capped at 20 MB to stay below the default ClamAV stream limit; local settings retain the 50 MB default.
- API and worker use read-only root filesystems, dropped Linux capabilities, no-new-privileges, PID limits, memory/CPU limits, and writable volumes/tmpfs only where needed.
- Database and document storage persist in named volumes.
- Production environment example and operational commands documented.

### Automated and live deployment verification
- Backend regression/security/job suite: 46 tests passed, including a regression test for PostgreSQL pgvector cosine-distance SQL compilation.
- Frontend TypeScript and Vite production build passed.
- Playwright E2E: 2 tests passed in Microsoft Edge, covering locked workspace, valid/invalid bearer tokens, and manual lock.
- Alembic migration chain upgraded a clean temporary SQLite database through 0005_processing_jobs.
- Docker Compose configuration validated with locally generated secrets; API, worker, and frontend images built successfully.
- All five Compose services reached healthy/running state: PostgreSQL, ClamAV, API, worker, and Nginx frontend.
- PostgreSQL 16 runtime reached migration head 0005_processing_jobs; pgvector extension 0.8.7 was present.
- ClamAV daemon health and INSTREAM protocol were verified; PING returned PONG and the EICAR test signature was detected by the scanner.
- A clean PDF was uploaded through Nginx/API/ClamAV into PostgreSQL, extracted by the durable worker, indexed, retrieved through the PostgreSQL pgvector hybrid-search path, and answered with a high-confidence page citation; that clean-PDF test data was cleaned up. Direct ClamAV INSTREAM EICAR detection passed. A separate synthetic PDF with EICAR bytes appended after its EOF marker was accepted by PDF-aware scanning, so that specific malware-rejection test did not pass; its temporary record/files remain pending cleanup approval.
- Frontend /healthz and homepage returned HTTP 200; unauthenticated API access returned HTTP 401 and authenticated access returned HTTP 200.
- Runtime testing exposed and fixed three deployment issues: Nginx writable tmpfs ownership, the frontend health-check port, and the pgvector SQLAlchemy comparator mapping.

## Operational limitations and explicit security boundary

- This is a single-tenant shared-token workspace. It does not provide individual user accounts, per-document ownership, role-based access, or separate tenant boundaries. Anyone with the bearer token can access every document in this workspace.
- The rate limiter is in-memory and per application process. Use a shared gateway/Redis limiter before horizontal scaling or running multiple API replicas.
- Extraction has a durable PostgreSQL job queue. Search/index and comparison operations remain synchronous.
- The API and worker are separate constrained containers, but PDF metadata validation still parses the uploaded PDF in the API container. This is container-level resource isolation, not a dedicated per-document sandbox.
- ClamAV must finish its signature database initialization before uploads can succeed. Required scanning intentionally rejects uploads while unavailable.
- Document deletion cascades to page extractions, chunks, and processing jobs. There is no scheduled retention policy or automated backup/restore job.
- Compose exposes HTTP on port 8080. Do not expose it directly to the public internet; terminate TLS at a trusted reverse proxy and update CORS origins.
- Docker Compose configuration and image builds passed; all five local services reached healthy/running state. PostgreSQL 16/pgvector and ClamAV live runtime smoke checks passed. Production load testing and TLS reverse-proxy deployment remain follow-on tasks.
- PostgreSQL is required for the production job queue and pgvector deployment. SQLite remains the local test/development path.

## Deployment quick start

1. Copy .env.example to .env.
2. Replace both example secrets with independent random values. Generate values with:
   - python -c "import secrets; print(secrets.token_urlsafe(48))"
3. Run docker compose config to validate the resolved configuration.
4. Run docker compose up --build -d.
5. Watch startup and ClamAV database initialization with docker compose logs -f api worker clamav.
6. Open http://localhost:8080 and enter the API_ACCESS_TOKEN.
7. Put the stack behind HTTPS before public access. Keep database, API, worker, and ClamAV ports private.

Do not run docker compose down -v unless intentionally deleting the PostgreSQL database, uploaded documents, and ClamAV signatures.

## Next improvements beyond this phase

Multi-user identity and document ownership, a dedicated parser sandbox, shared rate limiting, immutable audit records, automated retention/backup policies, TLS proxy configuration, and a production smoke/load test against provisioned PostgreSQL and ClamAV.
