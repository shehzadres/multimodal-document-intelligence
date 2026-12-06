from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.extraction import DocumentExtractionRead
from app.services.extraction import extract_document, get_document_extraction

router = APIRouter(prefix="/documents", tags=["extraction"])


@router.post("/{document_id}/extract", response_model=DocumentExtractionRead)
def run_extraction(
    document_id: UUID,
    use_ocr: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    try:
        return extract_document(db, document_id, use_ocr=use_ocr)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=410, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{document_id}/extraction", response_model=DocumentExtractionRead)
def read_extraction(document_id: UUID, db: Session = Depends(get_db)):
    try:
        result = get_document_extraction(db, document_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not result["extracted_pages"]:
        raise HTTPException(status_code=404, detail="This document has not been extracted yet")
    return result
