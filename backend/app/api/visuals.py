from pathlib import Path
from uuid import UUID

import pymupdf
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Document, PageExtraction

router = APIRouter(prefix="/documents", tags=["multimodal"])


@router.get("/{document_id}/pages/{page_number}/visuals/{block_index}")
def get_visual_crop(
    document_id: UUID,
    page_number: int,
    block_index: int,
    scale: float = 2.0,
    db: Session = Depends(get_db),
):
    if page_number < 1 or block_index < 0 or not 1.0 <= scale <= 3.0:
        raise HTTPException(status_code=422, detail="Invalid page, block index, or image scale")
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    extraction = db.scalar(
        select(PageExtraction).where(
            PageExtraction.document_id == document_id,
            PageExtraction.page_number == page_number,
        )
    )
    if extraction is None:
        raise HTTPException(status_code=404, detail="Page extraction not found")
    if block_index >= len(extraction.blocks):
        raise HTTPException(status_code=404, detail="Visual block not found")
    block = extraction.blocks[block_index]
    if block.get("type") not in {"figure", "chart"}:
        raise HTTPException(status_code=422, detail="Requested block is not a visual region")
    bbox = block.get("bbox")
    if not isinstance(bbox, list) or len(bbox) != 4:
        raise HTTPException(status_code=422, detail="Visual block has no valid bounding box")

    path = Path(document.storage_path).resolve()
    if not path.is_file():
        raise HTTPException(status_code=410, detail="Stored PDF is missing")
    try:
        with pymupdf.open(path) as pdf:
            if page_number > pdf.page_count:
                raise HTTPException(status_code=404, detail="Page does not exist")
            page = pdf[page_number - 1]
            rect = pymupdf.Rect(bbox) & page.rect
            if rect.is_empty or rect.is_infinite or rect.get_area() <= 0:
                raise HTTPException(status_code=422, detail="Visual bounding box is invalid")
            output_width = rect.width * scale
            output_height = rect.height * scale
            if output_width > 4096 or output_height > 4096 or output_width * output_height > 12_000_000:
                raise HTTPException(status_code=413, detail="Requested visual crop exceeds the rendering limit")
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=rect, alpha=False)
            payload = pixmap.tobytes("png")
    except (pymupdf.FileDataError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Could not render the requested PDF region") from exc

    return Response(
        content=payload,
        media_type="image/png",
        headers={
            "Cache-Control": "private, max-age=300",
            "X-Visual-Kind": str(block.get("metadata", {}).get("visual_kind", block.get("type"))),
        },
    )
