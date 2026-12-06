from typing import Literal
from pydantic import BaseModel, Field


class ComparisonExportRequest(BaseModel):
    format: Literal["json", "csv", "markdown"] = "json"
    change_ids: list[str] = Field(default_factory=list, max_length=500)
