from __future__ import annotations

from fastapi import APIRouter

from app.core.config import get_settings
from app.models.retrieve import RetrieveRequest, RetrieveResponse
from app.services.embedder import LocalEmbedder
from app.services.retrieval import Retriever


router = APIRouter(prefix="/api")


@router.post("/retrieve", response_model=RetrieveResponse)
def retrieve(req: RetrieveRequest) -> RetrieveResponse:
    settings = get_settings()
    embedder = LocalEmbedder(settings.embedder_model_name, settings.embedder_device)
    retriever = Retriever(embedder, settings.lancedb_dir)
    hits = retriever.retrieve(req.question, k=req.k, filters=req.filters or {})
    return RetrieveResponse(chunks=hits)
