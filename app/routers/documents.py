"""Documents API routes."""

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import (
    CreateDocumentRequest,
    UpdateDocumentRequest,
    Document,
    DocumentList,
    SearchResult,
    Error,
)
from app import service

router = APIRouter(prefix="/api/documents", tags=["Documents"])


@router.post("", status_code=201, response_model=Document)
def create_document(req: CreateDocumentRequest, db: Session = Depends(get_db)):
    return service.create_document(db, req)


@router.get("", response_model=DocumentList)
def list_documents(
    tag: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return service.list_documents(db, tag=tag, page=page, size=size)


@router.get("/search", response_model=SearchResult)
def search_documents(
    q: str = Query(min_length=1, max_length=200),
    tag: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return service.search_documents(db, query=q, tag=tag, page=page, size=size)


@router.get("/{document_id}", response_model=Document)
def get_document(document_id: str, db: Session = Depends(get_db)):
    doc = service.get_document(db, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.patch("/{document_id}", response_model=Document)
def update_document(
    document_id: str, req: UpdateDocumentRequest, db: Session = Depends(get_db)
):
    # Enforce min_properties (at least one field)
    if req.title is None and req.content is None and req.tags is None:
        raise HTTPException(
            status_code=400,
            detail="At least one field (title, content, tags) must be provided",
        )
    doc = service.update_document(db, document_id, req)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: str, db: Session = Depends(get_db)):
    ok = service.delete_document(db, document_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Document not found")
