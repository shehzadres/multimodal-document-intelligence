import re
from pathlib import Path
from uuid import UUID

import pymupdf as fitz
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models import Document, PageExtraction, DocumentChunk, ProcessingJob
from app.schemas.document import DocumentList, DocumentRead
from app.services.storage import delete_stored_file, store_pdf

router = APIRouter(prefix="/documents", tags=["documents"])


def reject_active_pdf_features(pdf: fitz.Document) -> None:
    dangerous = re.compile(r"/(?:JavaScript|JS|Launch|EmbeddedFile|OpenAction|AA)\b")
    for xref in range(1, pdf.xref_length()):
        try:
            obj = pdf.xref_object(xref, compressed=False)
        except Exception:
            continue
        if dangerous.search(obj):
            raise HTTPException(status_code=422, detail="PDF contains active content or embedded actions")


def clean_filename(value: str | None) -> str:
    raw = (value or "document.pdf").replace("\\", "/").split("/")[-1]
    cleaned = re.sub(r"[\x00-\x1f\x7f]", "", raw).strip(" .")
    return (cleaned or "document.pdf")[:255]


@router.post("", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_document(file: UploadFile = File(...), db: Session = Depends(get_db)):
    filename = clean_filename(file.filename)
    if Path(filename).suffix.lower() != ".pdf":
        raise HTTPException(status_code=415, detail="Only PDF files are supported")

    stored_name, path, size, digest = await store_pdf(file)
    try:
        try:
            with fitz.open(stream=path.read_bytes(), filetype="pdf") as pdf:
                if pdf.is_encrypted:
                    raise HTTPException(status_code=422, detail="Password-protected PDFs are not supported")
                reject_active_pdf_features(pdf)
                page_count = pdf.page_count
                if page_count < 1:
                    raise HTTPException(status_code=422, detail="PDF contains no pages")
                if page_count > get_settings().max_pdf_pages:
                    raise HTTPException(status_code=413, detail="PDF exceeds the page limit")
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=422, detail="PDF could not be parsed") from exc

        record = Document(
            original_filename=filename, stored_filename=stored_name,
            storage_path=str(path), content_type="application/pdf",
            size_bytes=size, sha256=digest, page_count=page_count, status="uploaded",
            extraction_status="pending",
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record
    except Exception:
        db.rollback()
        delete_stored_file(str(path))
        raise


@router.get("", response_model=DocumentList)
def list_documents(limit: int = 50, offset: int = 0, db: Session = Depends(get_db)):
    if not 1 <= limit <= 100 or offset < 0:
        raise HTTPException(status_code=422, detail="Invalid pagination parameters")
    total = db.scalar(select(func.count()).select_from(Document)) or 0
    items = db.scalars(select(Document).order_by(Document.created_at.desc()).offset(offset).limit(limit)).all()
    return {"items": items, "total": total}


@router.get("/{document_id}", response_model=DocumentRead)
def get_document(document_id: UUID, db: Session = Depends(get_db)):
    record = db.get(Document, document_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return record


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_document(document_id: UUID, db: Session = Depends(get_db)):
    record = db.get(Document, document_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Document not found")
    path = record.storage_path
    db.execute(delete(ProcessingJob).where(ProcessingJob.document_id == document_id))
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
    db.execute(delete(PageExtraction).where(PageExtraction.document_id == document_id))
    db.delete(record)
    db.commit()
    delete_stored_file(path)
    return None
