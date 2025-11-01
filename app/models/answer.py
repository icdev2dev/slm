from __future__ import annotations

from typing import List, Optional, Tuple
from pydantic import BaseModel, Field


class Citation(BaseModel):
    paper_id: str
    chunk_id: str
    pages: List[int] = Field(default_factory=list)
    spans: List[Tuple[int, int]] = Field(default_factory=list)


class AnswerChecks(BaseModel):
    format: str = "pending"
    has_citations: str = "pending"
    semantic_match: str = "pending"
    numeric_consistency: str = "pending"


class Answer(BaseModel):
    text: str
    citations: List[Citation] = Field(default_factory=list)
    confidence: float = 0.0
    checks: AnswerChecks = Field(default_factory=AnswerChecks)
    caveats: List[str] = Field(default_factory=list)
    generation_flow: List["GenerationAttempt"] = Field(default_factory=list)


class GenerationAttempt(BaseModel):
    stage: str
    status: str
    detail: Optional[str] = None


class AskRequest(BaseModel):
    question: str
    filters: Optional[dict] = None
    # Answer length preference: 'concise' | 'detailed' | 'exhaustive'
    answer_length: Optional[str] = None
    # Generator preference: 'auto' | 'baml' | 'openai' | 'local'
    generator: Optional[str] = None
    # Optional per-request overrides
    retrieve_k: Optional[int] = None
    max_ctx: Optional[int] = None
    char_budget: Optional[int] = None
    candidate_cap: Optional[int] = None
    openai_temperature: Optional[float] = None
    # Hints
    definition_mode: Optional[bool] = None
    show_context: Optional[bool] = None
