# Technology Choices

| Area | Initial choice | Rationale |
|---|---|---|
| Backend | Python 3.10+ / FastAPI | Compatible with the current development machine and ML ecosystem |
| Validation | Pydantic v2 | Explicit data contracts |
| Target database | PostgreSQL | Relational metadata and transactions |
| Local development database | SQLite fallback; PostgreSQL remains target | Keeps local setup runnable while application DB credentials are pending |
| Vector search | pgvector | Simple initial deployment |
| ORM/migrations | SQLAlchemy 2 / Alembic | Persistence and schema evolution |
| PDF parsing | PyMuPDF | Native text and page rendering |
| OCR | PaddleOCR adapter; benchmark Tesseract too | Replaceable OCR provider |
| Tables | Camelot/pdfplumber for suitable PDFs; evaluate layout models for scans | Different document types need different methods |
| ML | PyTorch | Model evaluation and inference |
| Embeddings | Sentence Transformers adapter | Local baseline and replaceable provider |
| LLM | Provider-neutral interface | Avoid vendor lock-in |
| Jobs | Database-backed job records first; add Celery/RQ + Redis when needed | Avoid premature infrastructure |
| Storage | Local filesystem in development; S3-compatible adapter for deployment | Portability |
| Frontend | React 19 + TypeScript + Vite 6 | Mature client stack |
| Styling | Custom CSS foundation; utility framework can be introduced when component system grows | Avoid unnecessary dependency in the first slice |
| Testing | Pytest and HTTPX now; Playwright in E2E hardening | Unit/API coverage first, browser coverage later |
| Packaging | Docker Compose after local vertical slice | Reproducible deployment |

## Model selection policy
Do not select models by marketing claims. Benchmark OCR, layout, embedding, reranking, and vision-language candidates on a fixed representative dataset. Record quality, latency, memory, license, hardware requirements, and cost.

## Hardware constraint
The development laptop has 16 GB RAM and integrated graphics. Begin with CPU-friendly models and small samples. Do not assume CUDA. Larger vision-language models should initially use a configurable remote provider or suitable hosted runtime.

## Dependency policy
Install libraries only when the corresponding milestone is implemented and benchmarked.
