from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Document, ProcessingJob

router = APIRouter(tags=["processing"])


@router.post("/documents/{document_id}/extract/jobs", status_code=status.HTTP_202_ACCEPTED)
def enqueue_extraction(
    document_id: UUID,
    use_ocr: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    active = db.scalar(
        select(ProcessingJob).where(
            ProcessingJob.document_id == document_id,
            ProcessingJob.task_type == "extract",
            ProcessingJob.status.in_(["queued", "running"]),
        )
    )
    if active is not None:
        return active
    job = ProcessingJob(document_id=document_id, task_type="extract", status="queued", use_ocr=use_ocr)
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


@router.get("/jobs/{job_id}")
def get_job(job_id: UUID, db: Session = Depends(get_db)):
    job = db.get(ProcessingJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Processing job not found")
    return job
