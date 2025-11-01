from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.api.ask import router as ask_router
from app.api.retrieve import router as retrieve_router
from app.api.papers import router as papers_router
from app.api.topics import router as topics_router
from app.services.embedder import LocalEmbedder


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="SLM Advisor Backend", version="0.1.0")

    # CORS
    if settings.frontend_origin:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[settings.frontend_origin],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    # Routers
    app.include_router(ask_router)
    app.include_router(retrieve_router)
    app.include_router(papers_router)
    app.include_router(topics_router)

    # Static serving for data folder (read-only exposure of uploaded sources)
    # Exposes files under /files, e.g., /files/papers/<paper_id>/source.pdf
    app.mount("/files", StaticFiles(directory="./data", html=False), name="files")

    @app.get("/api/health")
    def health():
        embedder = LocalEmbedder(settings.embedder_model_name, settings.embedder_device)
        return {
            "status": "ok",
            "embedder_model": embedder.model_name,
            "embedder_device": embedder.device,
            "embedder_dim": embedder.dim,
            "lancedb_dir": settings.lancedb_dir,
            "frontend_origin": settings.frontend_origin,
            "sse_heartbeat_ms": settings.sse_heartbeat_ms,
            "openai_model": settings.openai_model,
            "openai_temperature": settings.openai_temperature,
            "answer_default_length": settings.answer_default_length,
            "answer_profiles": {
                "concise": {
                    "retrieve_k": settings.retrieve_k_concise,
                    "max_ctx": settings.max_ctx_concise,
                    "char_budget": settings.char_budget_concise,
                    "candidate_cap": settings.candidate_cap_concise,
                },
                "detailed": {
                    "retrieve_k": settings.retrieve_k_detailed,
                    "max_ctx": settings.max_ctx_detailed,
                    "char_budget": settings.char_budget_detailed,
                    "candidate_cap": settings.candidate_cap_detailed,
                },
                "exhaustive": {
                    "retrieve_k": settings.retrieve_k_exhaustive,
                    "max_ctx": settings.max_ctx_exhaustive,
                    "char_budget": settings.char_budget_exhaustive,
                    "candidate_cap": settings.candidate_cap_exhaustive,
                },
            },
        }

    return app


app = create_app()
