from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    original_filename: str
    content_type: str
    size_bytes: int
    sha256: str
    page_count: int
    status: str
    extraction_status: str
    created_at: datetime


class DocumentList(BaseModel):
    items: list[DocumentRead]
    total: int
