# Phase 5 Completion: Document Comparison and Exports

Release: 0.5.0  
Date: 2026-12-06  
Status: Complete for the deterministic local comparison baseline

## Delivered

### Comparison engine
- Compares two distinct documents only after both have completed extraction.
- Includes document IDs, original filenames, SHA-256 fingerprints, page counts, and creation timestamps.
- Detects added, removed, and modified page text lines using whitespace-normalized SequenceMatcher diffs.
- Groups heading-like text into heuristic sections and reports changed content, page references, and linked figure/chart/table block provenance.
- Compares structured table cell matrices by extraction order and emits per-cell row/column changes, page numbers, and source bounding boxes.
- Generates deterministic change IDs from change category and content.
- Summarizes text, table, and section changes, including added/removed/modified counts.

### API
- POST /api/v1/documents/{before_id}/compare/{after_id}
- POST /api/v1/documents/{before_id}/compare/{after_id}/export
- JSON, CSV, and Markdown exports.
- Optional change_ids list limits the export to selected evidence. An empty list exports all changes.
- Reports are generated on demand; no schema migration or comparison table was added.

### Frontend
- Select earlier and later document versions.
- Review text, table, and section differences.
- Select individual changes.
- Download JSON, CSV, or Markdown evidence reports.
- Displays page references and the comparison engine's quality limitations.

## Verification

- Backend test suite: 33 passed.
- Frontend: TypeScript project check and Vite production build passed.
- Regression coverage: changed text, structured table cell values, document readiness and identity validation, CSV export, and selected-change JSON export.
- No database migration required.
- Two upstream deprecation warnings remain in FastAPI telemetry/OpenTelemetry and Starlette/httpx integration.

## Known limitations

- Text comparison aligns physical page numbers. Inserted/deleted pages and layout reflow can produce noisy diffs.
- Tables pair by extraction order, not semantic table identity. Reordered tables can cause cascading differences.
- Section identification relies on heading-like text heuristics. It is not semantic section matching.
- OCR and scanned-table reconstruction errors may appear as changes. Always verify against source PDFs.
- Comparison reports are computed on demand, not persisted as immutable audit records.
- Authentication, per-user document authorization, and secure audit history remain Phase 6 work.
- PostgreSQL/pgvector runtime verification is still pending database provisioning from Phase 3.

## Release archive

- Path: `D:\Multimodal-Document-Intelligence-Phase-5.zip`
- Entries: 82
- Size: approximately 0.10 MB
- Packaging script: `scripts/package-phase5.ps1`
- Verified required files and excluded virtual environments, node_modules, build output, database files, secrets, and stored uploads.

## Next phase

Phase 6: authentication and authorization, malware scanning, parser isolation, quotas, retention/deletion controls, background processing, observability, Docker/deployment, Playwright E2E, security testing, and load checks.
