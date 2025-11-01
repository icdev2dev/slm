from __future__ import annotations

from fastapi import APIRouter

from app.models.topics import TopicsResponse
from app.services.topics import load_topic_tree, save_topic_tree
from app.services.topic_profiles import rebuild_topic_profiles, load_topic_profiles
from app.core.config import get_settings
from app.services.embedder import LocalEmbedder


router = APIRouter(prefix="/api")


@router.get("/topics", response_model=TopicsResponse)
def get_topics():
    return TopicsResponse(root=load_topic_tree())


@router.get("/topics/profiles")
def get_topic_profiles():
    return load_topic_profiles()


@router.post("/topics/rebuild_profiles")
def rebuild_profiles():
    settings = get_settings()
    embedder = LocalEmbedder(settings.embedder_model_name, settings.embedder_device)
    out = rebuild_topic_profiles(embedder, settings.lancedb_dir)
    return {"ok": True, **out}


@router.post("/topics/save")
def save_topics(req: TopicsResponse):
    ok = save_topic_tree(req.root)
    return {"ok": bool(ok)}
