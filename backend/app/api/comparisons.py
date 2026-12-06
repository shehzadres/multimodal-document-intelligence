from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.comparison import ComparisonExportRequest
from app.services.comparison import compare_documents, export_comparison

router = APIRouter(prefix="/documents", tags=["comparison"])


def _comparison(db: Session, before_id: UUID, after_id: UUID):
    try:
        return compare_documents(db, before_id, after_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{before_id}/compare/{after_id}")
def compare_documents_api(before_id: UUID, after_id: UUID, db: Session = Depends(get_db)):
    return _comparison(db, before_id, after_id)


@router.post("/{before_id}/compare/{after_id}/export")
def export_documents_comparison(
    before_id: UUID,
    after_id: UUID,
    payload: ComparisonExportRequest,
    db: Session = Depends(get_db),
):
    report = _comparison(db, before_id, after_id)
    try:
        content, media_type, filename = export_comparison(report, payload.format, payload.change_ids)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(content=content, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
