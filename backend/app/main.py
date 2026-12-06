from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import comparisons, documents, extraction, health, jobs, retrieval, visuals
from app.core.config import get_settings
from app.core.security import SecurityMiddleware

settings = get_settings()
production = settings.app_env.lower() == "production"


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.storage_root.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.6.0",
    description="Hardened PDF ingestion, multimodal extraction, retrieval, Q&A, comparison, and exports.",
    lifespan=lifespan,
    docs_url=None if production else "/docs",
    redoc_url=None if production else "/redoc",
    openapi_url=None if production else "/openapi.json",
)
app.add_middleware(SecurityMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)
app.include_router(health.router, prefix="/health")
app.include_router(documents.router, prefix=settings.api_v1_prefix)
app.include_router(extraction.router, prefix=settings.api_v1_prefix)
app.include_router(retrieval.router, prefix=settings.api_v1_prefix)
app.include_router(visuals.router, prefix=settings.api_v1_prefix)
app.include_router(comparisons.router, prefix=settings.api_v1_prefix)
app.include_router(jobs.router, prefix=settings.api_v1_prefix)


@app.get("/")
def root():
    return {"name": settings.app_name, "version": "0.6.0", "docs": "/docs" if not production else None}
