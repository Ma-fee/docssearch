"""Pydantic schemas — matching OpenAPI spec."""

from __future__ import annotations
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class CreateDocumentRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=50000)
    tags: list[str] = Field(default_factory=list, max_length=20)


class UpdateDocumentRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    content: Optional[str] = Field(default=None, min_length=1, max_length=50000)
    tags: Optional[list[str]] = Field(default=None, max_length=20)

    # Pydantic won't let us enforce min_properties, we do it in the route


class Document(BaseModel):
    id: str
    title: str
    content: str
    tags: list[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DocumentList(BaseModel):
    items: list[Document]
    total: int
    page: int
    size: int


class SearchHit(BaseModel):
    document: Document
    score: float
    highlights: list[str] = Field(default_factory=list)


class SearchResult(BaseModel):
    items: list[SearchHit]
    total: int
    page: int
    size: int
    query: str


class Error(BaseModel):
    code: str
    message: str
    detail: Optional[str] = None
