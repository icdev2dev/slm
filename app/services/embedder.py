from __future__ import annotations

import os
from typing import List

import numpy as np


class LocalEmbedder:
    def __init__(self, model_name: str | None = None, device: str | None = None):
        self.model_name = model_name or os.getenv(
            "EMBEDDER_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2"
        )
        self.device = device or os.getenv("EMBEDDER_DEVICE", "cpu")
        # Optional offline mode: skip downloading models and use stub
        offline_env = os.getenv("EMBEDDER_OFFLINE", os.getenv("HF_HUB_OFFLINE", ""))
        self.offline = str(offline_env).lower() in {"1", "true", "yes"}
        self._model = None
        self._dim = None

    @property
    def dim(self) -> int:
        if self._dim is not None:
            return self._dim
        # If model already loaded, infer from first embedding
        self._ensure_model()
        # Most sentence-transformers expose get_sentence_embedding_dimension
        if hasattr(self._model, "get_sentence_embedding_dimension"):
            self._dim = int(self._model.get_sentence_embedding_dimension())
            return self._dim
        # Fallback: run a tiny embedding
        vec = self.embed_one("test")
        self._dim = int(vec.shape[-1])
        return self._dim

    def _ensure_model(self):
        if self._model is not None:
            return
        if self.offline:
            # Stay in stub mode
            self._model = None
            self._dim = self._dim or 384
            return
        try:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name, device=self.device)
        except Exception as e:
            # Provide a minimal stub that still lets the app run
            self._model = None
            self._dim = 384
            self._error = e

    def embed_one(self, text: str) -> np.ndarray:
        self._ensure_model()
        if self._model is None:
            # Deterministic pseudo-embedding fallback (hash-based) for dev
            rng = np.random.default_rng(abs(hash(text)) % (2**32))
            v = rng.standard_normal(self._dim)
            v = v / (np.linalg.norm(v) + 1e-12)
            return v.astype(np.float32)
        try:
            v = self._model.encode(text, normalize_embeddings=True)
            return np.array(v, dtype=np.float32)
        except Exception as e:
            # Fallback if model.encode triggers network access (e.g., 429/offline)
            self._error = e
            rng = np.random.default_rng(abs(hash(text)) % (2**32))
            v = rng.standard_normal(self._dim or 384)
            v = v / (np.linalg.norm(v) + 1e-12)
            return v.astype(np.float32)

    def embed_many(self, texts: List[str]) -> np.ndarray:
        self._ensure_model()
        if self._model is None:
            return np.stack([self.embed_one(t) for t in texts], axis=0)
        try:
            vs = self._model.encode(texts, normalize_embeddings=True)
            return np.array(vs, dtype=np.float32)
        except Exception as e:
            # Fallback on batch encode errors as well
            self._error = e
            return np.stack([self.embed_one(t) for t in texts], axis=0)
