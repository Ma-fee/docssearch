"""Business logic for document indexing and search."""

from __future__ import annotations
import json
import uuid
from datetime import datetime, timezone
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas import (
    CreateDocumentRequest,
    UpdateDocumentRequest,
    Document,
    DocumentList,
    SearchHit,
    SearchResult,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_doc(row) -> Document:
    return Document(
        id=row.id,
        title=row.title,
        content=row.content,
        tags=json.loads(row.tags) if isinstance(row.tags, str) else (row.tags or []),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


# ── Create ──────────────────────────────────────────────

def create_document(
    db: Session, req: CreateDocumentRequest, doc_id: str | None = None
) -> Document:
    doc_id = doc_id or str(uuid.uuid4())
    now = _now()
    tags_json = json.dumps(req.tags, ensure_ascii=False)

    db.execute(
        text(
            """
            INSERT INTO documents (id, title, content, tags, created_at, updated_at)
            VALUES (:id, :title, :content, :tags, :created_at, :updated_at)
            """
        ),
        {
            "id": doc_id,
            "title": req.title,
            "content": req.content,
            "tags": tags_json,
            "created_at": now,
            "updated_at": now,
        },
    )
    db.commit()

    return Document(
        id=doc_id,
        title=req.title,
        content=req.content,
        tags=req.tags,
        created_at=now,
        updated_at=now,
    )


# ── Get ─────────────────────────────────────────────────

def get_document(db: Session, doc_id: str) -> Document | None:
    row = db.execute(
        text(
            "SELECT * FROM documents WHERE id = :id AND deleted_at IS NULL"
        ),
        {"id": doc_id},
    ).first()

    if row is None:
        return None
    return _row_to_doc(row)


# ── List ────────────────────────────────────────────────

def list_documents(
    db: Session, tag: str | None = None, page: int = 1, size: int = 20
) -> DocumentList:
    where = "WHERE deleted_at IS NULL"
    params: dict = {}

    if tag:
        where += " AND tags LIKE :tag_pattern"
        params["tag_pattern"] = f'%"{tag}"%'

    # Count
    total_row = db.execute(
        text(f"SELECT COUNT(*) AS cnt FROM documents {where}"), params
    ).first()
    total = total_row.cnt

    # Fetch
    offset = (page - 1) * size
    rows = db.execute(
        text(
            f"SELECT * FROM documents {where} "
            "ORDER BY created_at DESC LIMIT :limit OFFSET :offset"
        ),
        {**params, "limit": size, "offset": offset},
    ).all()

    items = [_row_to_doc(r) for r in rows]
    return DocumentList(items=items, total=total, page=page, size=size)


# ── Search ──────────────────────────────────────────────

def search_documents(
    db: Session,
    query: str,
    tag: str | None = None,
    page: int = 1,
    size: int = 20,
) -> SearchResult:
    # Build FTS5 query — prefix matching for each term
    terms = [f'"{t}"*' for t in query.split()]
    fts_query = " OR ".join(terms)

    # Build SQL with rank + highlight for match detection
    sql = """
        SELECT d.id, d.title, d.content, d.tags, d.created_at, d.updated_at,
               rank,
               highlight(documents_fts, 0, '<mark>', '</mark>') AS hl_title,
               highlight(documents_fts, 1, '<mark>', '</mark>') AS hl_content
        FROM documents_fts fts
        JOIN documents d ON d.rowid = fts.rowid
        WHERE documents_fts MATCH :fts_query
          AND d.deleted_at IS NULL
    """
    params: dict = {"fts_query": fts_query}

    if tag:
        sql += " AND d.tags LIKE :tag_pattern"
        params["tag_pattern"] = f'%"{tag}"%'

    sql += " ORDER BY rank LIMIT :limit OFFSET :offset"
    params["limit"] = size
    params["offset"] = (page - 1) * size

    rows = db.execute(text(sql), params).all()

    # Count total matches
    count_sql = """
        SELECT COUNT(*) AS cnt
        FROM documents_fts fts
        JOIN documents d ON d.rowid = fts.rowid
        WHERE documents_fts MATCH :fts_query
          AND d.deleted_at IS NULL
    """
    count_params: dict = {"fts_query": fts_query}
    if tag:
        count_sql += " AND d.tags LIKE :tag_pattern"
        count_params["tag_pattern"] = f'%"{tag}"%'

    total = db.execute(text(count_sql), count_params).first().cnt

    items = []
    for row in rows:
        doc = Document(
            id=row.id,
            title=row.title,
            content=row.content,
            tags=json.loads(row.tags) if isinstance(row.tags, str) else (row.tags or []),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

        # Compute weighted score: title match count * 2 + content match count * 1
        title_matches = row.hl_title.count("<mark>") if row.hl_title else 0
        content_matches = row.hl_content.count("<mark>") if row.hl_content else 0
        raw_score = title_matches * 2.0 + content_matches * 1.0
        # Normalize to 0–1 range (arbitrary cap)
        score = min(raw_score / 10.0, 1.0)
        # Blend with FTS rank (already a decent relevance signal)
        fts_rank = max(0.0, min(row.rank, 1.0)) if row.rank else 0.0
        if raw_score > 0:
            score = 0.5 + 0.5 * (raw_score / max(raw_score + 5.0, 1.0))
        else:
            score = fts_rank

        # Extract highlights (fragments around match markers)
        highlights: list[str] = []
        for raw_hl in (row.hl_title, row.hl_content):
            if raw_hl:
                # Strip markers for clean highlight snippets
                parts = raw_hl.replace("<mark>", "\n").replace("</mark>", "\n").split("\n")
                for i, p in enumerate(parts):
                    if p.strip() and "<mark>" not in p and "</mark>" not in p:
                        snippet = p.strip()[:120]
                        if snippet:
                            highlights.append(snippet)

        items.append(SearchHit(document=doc, score=round(score, 4), highlights=highlights[:5]))

    # Re-sort by our custom score (since we may have adjusted)
    items.sort(key=lambda h: h.score, reverse=True)

    return SearchResult(items=items, total=total, page=page, size=size, query=query)


# ── Update ──────────────────────────────────────────────

def update_document(
    db: Session, doc_id: str, req: UpdateDocumentRequest
) -> Document | None:
    existing = get_document(db, doc_id)
    if existing is None:
        return None

    title = req.title if req.title is not None else existing.title
    content = req.content if req.content is not None else existing.content
    tags = req.tags if req.tags is not None else existing.tags
    now = _now()
    tags_json = json.dumps(tags, ensure_ascii=False)

    db.execute(
        text(
            """
            UPDATE documents
            SET title = :title, content = :content, tags = :tags, updated_at = :updated_at
            WHERE id = :id
            """
        ),
        {
            "id": doc_id,
            "title": title,
            "content": content,
            "tags": tags_json,
            "updated_at": now,
        },
    )
    db.commit()

    return Document(
        id=doc_id,
        title=title,
        content=content,
        tags=tags,
        created_at=existing.created_at,
        updated_at=now,
    )


# ── Delete (soft) ───────────────────────────────────────

def delete_document(db: Session, doc_id: str) -> bool:
    existing = get_document(db, doc_id)
    if existing is None:
        return False

    db.execute(
        text(
            "UPDATE documents SET deleted_at = :deleted_at WHERE id = :id"
        ),
        {"id": doc_id, "deleted_at": _now()},
    )
    db.commit()
    return True
