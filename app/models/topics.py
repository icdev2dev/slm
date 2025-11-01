from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field


class TopicNode(BaseModel):
    id: str
    name: str
    path: str
    children: List["TopicNode"] = Field(default_factory=list)


TopicNode.model_rebuild()


class TopicsResponse(BaseModel):
    root: TopicNode

