import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select

from app.core.database import SessionLocal
from app.models import Document, ProcessingJob
from app.services.extraction import extract_document

logger = logging.getLogger("mdi.worker")


def process_next_job(session_factory=SessionLocal) -> bool:
    with session_factory() as db:
        stale_before = datetime.now(timezone.utc) - timedelta(minutes=15)
        job = db.scalar(
            select(ProcessingJob)
            .where(or_(ProcessingJob.status == "queued",
                       (ProcessingJob.status == "running") & (ProcessingJob.started_at < stale_before)))
            .order_by(ProcessingJob.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if job is None:
            return False
        job.status = "running"
        job.attempts += 1
        job.started_at = datetime.now(timezone.utc)
        job.error = None
        db.commit()
        job_id = job.id
        document_id = job.document_id
        use_ocr = job.use_ocr

        try:
            if db.get(Document, document_id) is None:
                raise LookupError("Document no longer exists")
            extract_document(db, document_id, use_ocr=use_ocr)
            job = db.get(ProcessingJob, job_id)
            job.status = "completed"
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
            logger.info("job_completed", extra={"job_id": str(job_id), "document_id": str(document_id)})
        except Exception as exc:
            db.rollback()
            job = db.get(ProcessingJob, job_id)
            if job is not None:
                job.status = "failed"
                job.error = str(exc)[:1000]
                job.finished_at = datetime.now(timezone.utc)
                db.commit()
            logger.exception("job_failed", extra={"job_id": str(job_id), "document_id": str(document_id)})
        return True


def main():
    logger.info("document_worker_started")
    while True:
        if not process_next_job():
            time.sleep(2)


if __name__ == "__main__":
    main()
