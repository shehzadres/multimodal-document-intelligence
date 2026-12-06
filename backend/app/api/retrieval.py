from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.search import AskRequest, AskResponse, IndexResult, SearchRequest, SearchResponse
from app.services.retrieval import answer_question, index_document, search_document

router = APIRouter(prefix="/documents", tags=["retrieval"])


@router.post("/{document_id}/index", response_model=IndexResult)
def build_document_index(document_id: UUID, db: Session = Depends(get_db)):
    try:
        return index_document(db, document_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{document_id}/search", response_model=SearchResponse)
def search_document_api(document_id: UUID, payload: SearchRequest, db: Session = Depends(get_db)):
    try:
        return search_document(db, document_id, payload.query, payload.limit)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{document_id}/ask", response_model=AskResponse)
def ask_document_api(document_id: UUID, payload: AskRequest, db: Session = Depends(get_db)):
    try:
        return answer_question(db, document_id, payload.question, payload.limit)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
