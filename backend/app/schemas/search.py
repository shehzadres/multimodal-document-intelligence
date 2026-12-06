from uuid import UUID

from pydantic import BaseModel, Field


class IndexResult(BaseModel):
    document_id: UUID
    filename: str
    indexed_chunks: int
    total_words: int
    status: str


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    limit: int = Field(default=5, ge=1, le=20)


class SearchHit(BaseModel):
    chunk_id: UUID
    page_number: int
    chunk_index: int
    text: str
    score: float
    lexical_score: float
    vector_score: float
    source_type: str
    bbox: list[float] | None
    metadata: dict


class SearchResponse(BaseModel):
    document_id: UUID
    query: str
    results: list[SearchHit]
    indexed_chunks: int


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    limit: int = Field(default=5, ge=1, le=10)


class Citation(BaseModel):
    page_number: int
    chunk_id: UUID
    excerpt: str
    score: float
    source_type: str


class AskResponse(BaseModel):
    document_id: UUID
    question: str
    answer: str
    insufficient_evidence: bool
    citations: list[Citation]
    confidence: str
