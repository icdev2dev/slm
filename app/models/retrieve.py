from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field


class Chunk(BaseModel):
    id: str
    paper_id: str
    section_path: Optional[str] = None
    text: str
    page_start: Optional[int] = None
    page_end: Optional[int] = None
    score: Optional[float] = None
    topics: Optional[List[str]] = None


class RetrieveRequest(BaseModel):
    question: str
    filters: Optional[dict] = None
    k: int = 8


class RetrieveResponse(BaseModel):
    chunks: List[Chunk] = Field(default_factory=list)
    entities: Optional[list] = None
    claims: Optional[list] = None
