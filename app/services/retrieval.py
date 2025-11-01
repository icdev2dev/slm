from __future__ import annotations

from typing import List, Optional, Dict, Any

import os
import numpy as np

from app.models.retrieve import Chunk
from app.services.embedder import LocalEmbedder


class Retriever:
    def __init__(self, embedder: LocalEmbedder, lancedb_dir: str | None = None):
        self.embedder = embedder
        self.lancedb_dir = lancedb_dir or os.getenv("LANCEDB_DIR", "./data/lancedb")
        self._init_ok = False
        self._index_dim = embedder.dim

        # Lazy init actual LanceDB connection when used

    def _ensure_index(self):
        if self._init_ok:
            return
        try:
            import lancedb

            self._db = lancedb.connect(self.lancedb_dir)
            # Expect a table named "chunks" with vector column "vector"
            self._tbl = self._db.open_table("chunks")
            self._init_ok = True
        except Exception:
            self._db = None
            self._tbl = None
            self._init_ok = False

    def retrieve(self, question: str, k: int = 8, filters: Optional[Dict[str, Any]] = None) -> List[Chunk]:
        self._ensure_index()
        if self._tbl is None:
            # Fallback: return empty or dummy chunk
            dummy = Chunk(
                id="c_dummy",
                paper_id="arxiv:0000.00000v0",
                section_path="Intro",
                text="No index available; add papers and build index.",
                page_start=1,
                page_end=1,
                score=0.0,
            )
            return [dummy]

        qv = self.embedder.embed_one(question)
        # LanceDB query
        try:
            res = (
                self._tbl.search(qv.tolist())
                .limit(max(k, 8) * 5)  # fetch extra to allow post-filtering
                .to_list()
            )
            out: List[Chunk] = []
            for row in res:
                score = 1.0 - float(row.get("_distance", 0.0))
                out.append(
                    Chunk(
                        id=str(row.get("id")),
                        paper_id=str(row.get("paper_id")),
                        section_path=row.get("section_path"),
                        text=str(row.get("text")),
                        page_start=int(row.get("page_start")) if row.get("page_start") is not None else None,
                        page_end=int(row.get("page_end")) if row.get("page_end") is not None else None,
                        score=score,
                        topics=[str(t) for t in (row.get("topics") or [])] or None,
                    )
                )
            # Post-filter by topics if requested
            if filters and out:
                topics_any = None
                if isinstance(filters.get("topics_any"), list):
                    topics_any = [str(x) for x in filters.get("topics_any") if isinstance(x, str)]
                elif isinstance(filters.get("topic_paths_any"), list):
                    topics_any = [str(x) for x in filters.get("topic_paths_any") if isinstance(x, str)]

                if topics_any:
                    topics_any_norm = [t.strip().strip("/") for t in topics_any if t and t.strip()]
                    def match_topics(ch: Chunk) -> bool:
                        if not ch.topics:
                            return False
                        for t in ch.topics:
                            for want in topics_any_norm:
                                # prefix semantics: a paper tagged AI/Language Models/SLMs matches filter AI/Language Models
                                if t == want or t.startswith(want + "/"):
                                    return True
                        return False

                    out = [c for c in out if match_topics(c)]
            if not out:
                return [
                    Chunk(
                        id="c_empty",
                        paper_id="",
                        text="No results for this query.",
                        score=0.0,
                    )
                ]
            # Optional: profile-aware boost if a single topic filter is present
            try:
                if filters and isinstance(filters.get("topics_any"), list) and len(filters.get("topics_any")) == 1:
                    selected = str(filters["topics_any"][0]).strip().strip("/")
                    # Load topic profile vector
                    from app.services.topic_profiles import load_topic_profiles
                    import numpy as np
                    prof = load_topic_profiles().get(selected)
                    if prof and isinstance(prof.get("vector"), list):
                        v = np.array(prof["vector"], dtype=np.float32)
                        # Compute sim between topic profile and chunk text embedding
                        boosted = []
                        for c in out:
                            try:
                                cv = self.embedder.embed_one(c.text)
                                s = float((cv * v).sum())
                                b = max(0.0, s) * 0.1  # small positive boost
                                c.score = (c.score or 0.0) + b
                            except Exception:
                                pass
                            boosted.append(c)
                        boosted.sort(key=lambda c: c.score or 0.0, reverse=True)
                        out = boosted
            except Exception:
                pass
            # Keep top-k after filtering and boosting
            return out[:k]
        except Exception:
            return [
                Chunk(
                    id="c_error",
                    paper_id="",
                    text="Error querying index. Ensure 'chunks' table exists.",
                    score=0.0,
                )
            ]
