from __future__ import annotations

from pydantic import BaseModel
import os


class Settings(BaseModel):
    api_host: str = os.getenv("API_HOST", "127.0.0.1")
    api_port: int = int(os.getenv("API_PORT", "8000"))
    frontend_origin: str | None = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")

    lancedb_dir: str = os.getenv("LANCEDB_DIR", "./data/lancedb")
    embedder_model_name: str = os.getenv(
        "EMBEDDER_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2"
    )
    embedder_device: str = os.getenv("EMBEDDER_DEVICE", "cpu")

    sse_heartbeat_ms: int = int(os.getenv("SSE_HEARTBEAT_MS", "15000"))

    # LLM settings
    llm_provider: str = os.getenv("LLM_PROVIDER", "auto")  # auto|openai|local
    openai_api_key: str | None = os.getenv("OPENAI_API_KEY")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    openai_temperature: float = float(os.getenv("OPENAI_TEMPERATURE", "0.2"))
    # Optional BAML integration (on by default; set BAML_USE=0 to disable)
    use_baml: bool = os.getenv("BAML_USE", "1").lower() in {"1", "true", "yes"}
    # Generation mode preference: auto | baml | openai | local
    generation_mode: str = os.getenv("ASK_GENERATION_MODE", "auto")

    # Answer generation defaults and knobs
    answer_default_length: str = os.getenv("ANSWER_DEFAULT_LENGTH", "detailed")
    retrieve_k_concise: int = int(os.getenv("ANSWER_K_CONCISE", "8"))
    retrieve_k_detailed: int = int(os.getenv("ANSWER_K_DETAILED", "12"))
    retrieve_k_exhaustive: int = int(os.getenv("ANSWER_K_EXHAUSTIVE", "20"))
    max_ctx_concise: int = int(os.getenv("ANSWER_CTX_CONCISE", "6"))
    max_ctx_detailed: int = int(os.getenv("ANSWER_CTX_DETAILED", "10"))
    max_ctx_exhaustive: int = int(os.getenv("ANSWER_CTX_EXHAUSTIVE", "16"))
    char_budget_concise: int = int(os.getenv("ANSWER_BUDGET_CONCISE", "800"))
    char_budget_detailed: int = int(os.getenv("ANSWER_BUDGET_DETAILED", "2000"))
    char_budget_exhaustive: int = int(os.getenv("ANSWER_BUDGET_EXHAUSTIVE", "4000"))
    candidate_cap_concise: int = int(os.getenv("ANSWER_CAND_CONCISE", "20"))
    candidate_cap_detailed: int = int(os.getenv("ANSWER_CAND_DETAILED", "80"))
    candidate_cap_exhaustive: int = int(os.getenv("ANSWER_CAND_EXHAUSTIVE", "160"))


def get_settings() -> Settings:
    return Settings()
