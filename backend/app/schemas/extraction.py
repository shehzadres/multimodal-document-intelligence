from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ExtractionBlock(BaseModel):
    type: Literal["paragraph", "table", "figure", "chart", "ocr_text"]
    text: str = ""
    bbox: list[float]
    source: Literal["native", "ocr", "layout"] = "native"
    confidence: float | None = None
    metadata: dict = {}


class PageExtractionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    page_number: int
    page_type: str
    extracted_text: str
    blocks: list[dict]
    word_count: int
    character_count: int
    image_coverage: float
    ocr_status: str
    ocr_engine: str | None
    warnings: list[str]
    created_at: datetime


class DocumentExtractionRead(BaseModel):
    document_id: UUID
    filename: str
    status: str
    page_count: int
    extracted_pages: int
    total_words: int
    pages: list[PageExtractionRead]
    warnings: list[str]
