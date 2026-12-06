# System Architecture

## Goals
Ingest digital and scanned PDFs, recover document structure, index content, answer questions with page-level evidence, and compare documents. Extraction failures must be visible; the system must not invent missing content.

## Selected style
Modular monolith with ports-and-adapters boundaries. One backend deployment keeps the first release simple. Modules have explicit responsibilities; vendor SDKs and infrastructure are isolated behind adapters. Processing can later move to workers without changing domain contracts. Microservices are deferred until measured scale or isolation needs justify their operational cost.

## Processing flow
1. Client uploads a PDF through the API.
2. API validates signature, type, size, and page count.
3. Original file is stored under a generated key; metadata is persisted.
4. A processing job is created.
5. Pages are classified as digital, scanned, or mixed.
6. Extraction combines native PDF text, clipped OCR for embedded image regions on mixed pages, structured table extraction, and figure/chart candidate analysis.
7. Normalized elements retain document ID, page number, bounding box, method, confidence, table cell matrices, and visual-to-text context links.
8. Content is structurally chunked, embedded, and indexed.
9. Query service retrieves and reranks evidence.
10. Answer generation is constrained to retrieved evidence and returns page citations.

## Backend modules
- api: versioned routes, request validation, response serialization.
- core: configuration, logging, security, errors, dependency wiring.
- models: domain entities and persistence models.
- schemas: API and internal contracts.
- services: document, query, comparison, export, and job use cases.
- pipelines: classification, extraction, normalization, chunking, indexing.
- adapters: PDF parser, OCR, layout/table models, embeddings, LLM, storage, queue, vector search.

Domain services must not import vendor SDKs directly.

## Data stores
- PostgreSQL: users, documents, jobs, extracted element metadata, citations, audit events.
- Object storage: original PDFs, page renders, extracted images, exports.
- pgvector: initial embedding index alongside PostgreSQL.
- Redis: add as broker/cache only when asynchronous workload requires it. Avoid making it mandatory for the first local vertical slice.

## Pipeline
validate -> classify pages -> extract native text -> render if needed -> OCR/layout -> tables and figures -> normalize -> chunk -> embed -> index -> complete.

Stages should be idempotent where practical, record status, and emit structured errors. Retries must not duplicate elements or embeddings. Preserve source files and page coordinates.

## Retrieval and answer generation
Use lexical and semantic retrieval, metadata filters, and reranking. Build context only from retrieved elements. Require citations for factual claims. If evidence is insufficient, return an explicit insufficient-evidence response. Never fabricate quotations, page numbers, or references. Evaluate retrieval separately from answer generation.

## Frontend
React workspace with document library, upload and processing states, document viewer, page navigation, extraction preview, cited Q&A, comparison workspace, and export history. Citation clicks navigate to the source page and highlight a region when coordinates exist.

## Security
Treat uploads as untrusted input. Validate file signatures, enforce size/page limits, use generated storage keys, isolate parsers/workers where feasible, prevent path traversal and parser abuse, defend against prompt injection in document content, enforce document-level authorization, keep secrets outside source control, avoid logging sensitive document text, and define retention/deletion before public deployment.

## Observability
Measure per-stage duration, page counts, OCR confidence, extraction errors, queue delay, retrieval hit rate, citation coverage, token usage, and user-visible latency. Logs use correlation and job IDs, not raw document content.

## Deferred
Billing, collaboration, microservices, custom model fine-tuning, and a dedicated vector database are outside the initial scope.
