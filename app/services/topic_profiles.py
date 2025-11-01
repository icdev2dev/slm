from __future__ import annotations

import json
import os
from typing import Dict, List, Optional, Tuple

import numpy as np

from app.services.embedder import LocalEmbedder
from app.services.topics import load_topic_tree, all_paths_map


PROFILES_FILE = os.getenv("TOPICS_PROFILE_FILE", os.path.join("./data", "topics_profile.json"))


def _parent_path(path: str) -> Optional[str]:
    parts = [p for p in path.split("/") if p]
    if len(parts) <= 1:
        return None
    return "/".join(parts[:-1])


def _normalize(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n <= 0:
        return v
    return (v / n).astype(np.float32)


def _iter_chunks(lancedb_dir: str):
    try:
        import lancedb

        db = lancedb.connect(lancedb_dir)
        tbl = db.open_table("chunks")
        # Pull all rows; rely on small corpora for now
        rows = tbl.search().limit(10_000_000).to_list()
        for r in rows:
            yield r
    except Exception:
        return


def _collect_topic_stats(lancedb_dir: str) -> Dict[str, Dict]:
    stats: Dict[str, Dict] = {}
    for r in _iter_chunks(lancedb_dir):
        topics = r.get("topics") or []
        text = (r.get("text") or "").strip()
        pid = (r.get("paper_id") or "").strip()
        vec = r.get("vector")
        if isinstance(vec, list):
            vec = np.array(vec, dtype=np.float32)
        for t in topics:
            s = stats.setdefault(t, {"count": 0, "sum_vec": None, "texts": [], "paper_ids": set()})
            s["count"] += 1
            if pid:
                try:
                    s["paper_ids"].add(pid)
                except Exception:
                    pass
            if isinstance(vec, np.ndarray):
                if s["sum_vec"] is None:
                    s["sum_vec"] = np.array(vec, dtype=np.float32)
                else:
                    s["sum_vec"] += vec
            if text:
                # Keep a limited number of texts for keywords
                if len(s["texts"]) < 2000:
                    s["texts"].append(text)
    return stats


def _extract_keywords_by_freq(texts: List[str], k: int = 12) -> List[str]:
    from collections import Counter

    stop = {
        "the","and","of","to","a","in","for","on","with","is","are","as","by","an","be","this","that","it","from","or","at","we","can","our","their","also","which","using","use","used","into","these","those","such","than","more","most","less","within","across","between","both","have","has","had","was","were","but","not","no","yes","may","might","should","could","would","will","than","based","paper","figure","table","method","approach","result","results","show","shows","dataset","task","tasks","model","models","language","large","small"
    }
    cnt = Counter()
    for t in texts:
        for tok in t.lower().split():
            tok = tok.strip(".,;:()[]{}<>\"'`~!@#$%^&*-_+=/\\|?")
            if not tok or len(tok) < 3:
                continue
            if any(ch.isdigit() for ch in tok):
                continue
            if tok in stop:
                continue
            cnt[tok] += 1
    return [w for w, _ in cnt.most_common(k)]


def _extract_keywords_tfidf(all_texts_by_topic: Dict[str, List[str]], k: int = 12) -> Dict[str, List[str]]:
    from collections import Counter, defaultdict

    # Build per-topic term frequencies and document frequencies across topics
    tf: Dict[str, Counter] = {}
    df: Counter = Counter()
    topics = list(all_texts_by_topic.keys())
    for t in topics:
        c = Counter()
        seen_terms = set()
        for text in all_texts_by_topic.get(t, []):
            for tok in text.lower().split():
                tok = tok.strip(".,;:()[]{}<>\"'`~!@#$%^&*-_+=/\\|?")
                if not tok or len(tok) < 3:
                    continue
                if any(ch.isdigit() for ch in tok):
                    continue
                c[tok] += 1
                seen_terms.add(tok)
        tf[t] = c
        for term in seen_terms:
            df[term] += 1

    N = max(1, len(topics))
    out: Dict[str, List[str]] = {}
    for t in topics:
        scores = []
        for term, f in tf[t].most_common(2000):
            idf = np.log((N + 1) / (df[term] + 1)) + 1.0
            scores.append((term, f * float(idf)))
        scores.sort(key=lambda x: x[1], reverse=True)
        out[t] = [w for w, _ in scores[:k]]
    return out


def rebuild_topic_profiles(embedder: LocalEmbedder, lancedb_dir: str) -> Dict:
    # Base hierarchy
    paths_map = all_paths_map(load_topic_tree())
    # Stats from corpus
    stats = _collect_topic_stats(lancedb_dir)

    profiles: Dict[str, Dict] = {}
    # First pass: compute name embeddings and chunk centroids
    name_vecs: Dict[str, np.ndarray] = {}
    for path in paths_map.keys():
        name_vecs[path] = embedder.embed_one(path)
    for path, s in stats.items():
        if s.get("sum_vec") is not None and s.get("count", 0) > 0:
            centroid = _normalize(s["sum_vec"])  # since chunk vectors are already normalized, mean then norm
        else:
            centroid = None
        profiles[path] = {
            "path": path,
            "count": int(s.get("count", 0) or 0),
            "papers": int(len(s.get("paper_ids", set()))),
            "keywords": [],  # fill after tf-idf pass
            "vector": None,  # fill later after parent blend
            "name_vec": name_vecs.get(path),
            "chunk_vec": centroid,
            "parent": _parent_path(path),
        }

    # Ensure all topics from taxonomy exist (even without stats)
    for path in paths_map.keys():
        if path not in profiles:
            profiles[path] = {
                "path": path,
                "count": 0,
                "papers": 0,
                "keywords": [],
                "vector": None,
                "name_vec": name_vecs.get(path),
                "chunk_vec": None,
                "parent": _parent_path(path),
            }

    # Compute keywords via TF-IDF across topics (fallback to freq for singletons)
    try:
        texts_by_topic = {p: profiles[p].get("texts", []) if False else stats.get(p, {}).get("texts", []) for p in profiles.keys()}
        kw_map = _extract_keywords_tfidf(texts_by_topic, k=12)
        for path in profiles.keys():
            kws = kw_map.get(path) or _extract_keywords_by_freq(stats.get(path, {}).get("texts", []), k=12)
            profiles[path]["keywords"] = kws
    except Exception:
        for path in profiles.keys():
            profiles[path]["keywords"] = _extract_keywords_by_freq(stats.get(path, {}).get("texts", []), k=12)

    # Second pass: blend name, chunks, parent
    for path, p in profiles.items():
        w_name = 0.3
        w_chunks = 0.6 if p["count"] > 0 else 0.0
        w_parent = 0.1
        vecs = []
        weights = []
        if isinstance(p.get("name_vec"), np.ndarray):
            vecs.append(p["name_vec"])
            weights.append(w_name)
        if isinstance(p.get("chunk_vec"), np.ndarray):
            vecs.append(p["chunk_vec"])
            weights.append(w_chunks)
        par = p.get("parent")
        if par and par in profiles and isinstance(profiles[par].get("chunk_vec"), np.ndarray):
            vecs.append(profiles[par]["chunk_vec"])  # use parent's chunks as pedigree
            weights.append(w_parent)
        if not vecs:
            v = name_vecs.get(path)
        else:
            W = np.array(weights, dtype=np.float32)
            W = W / (W.sum() + 1e-6)
            V = np.stack(vecs, axis=0)
            v = _normalize((V * W[:, None]).sum(axis=0))
        profiles[path]["vector"] = v.tolist() if isinstance(v, np.ndarray) else None
        # Keep exemplars out for now (require extra passes)

    # Compute cousins by cosine similarity across profile vectors
    keys = list(profiles.keys())
    mats = []
    for k in keys:
        v = profiles[k].get("vector")
        if isinstance(v, list):
            mats.append(np.array(v, dtype=np.float32))
        else:
            mats.append(embedder.embed_one(k))
    if mats:
        M = np.stack(mats, axis=0)
        # rows already normalized from embedder
        S = M @ M.T
        for i, k in enumerate(keys):
            sims: List[Tuple[str, float]] = []
            for j, k2 in enumerate(keys):
                if i == j:
                    continue
                sims.append((k2, float(S[i, j])))
            sims.sort(key=lambda x: x[1], reverse=True)
            profiles[k]["cousins"] = [{"path": kk, "sim": round(sc, 4)} for kk, sc in sims[:8]]

    # Persist (without name_vec/chunk_vec to keep small)
    serializable = {
        k: {
            "path": v.get("path"),
            "count": v.get("count", 0),
            "papers": v.get("papers", 0),
            "keywords": v.get("keywords", []),
            "vector": v.get("vector"),
            "parent": v.get("parent"),
            "cousins": v.get("cousins", []),
        }
        for k, v in profiles.items()
    }
    os.makedirs(os.path.dirname(PROFILES_FILE), exist_ok=True)
    with open(PROFILES_FILE, "w", encoding="utf-8") as f:
        json.dump(serializable, f)

    return {"topics": len(serializable), "file": PROFILES_FILE}


def load_topic_profiles() -> Dict[str, Dict]:
    try:
        with open(PROFILES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def suggest_with_profiles(text: str, embedder: LocalEmbedder, top_k: int = 3, threshold: float = 0.3) -> List[str]:
    profiles = load_topic_profiles()
    if not text or not profiles:
        return []
    q = embedder.embed_one(text)
    cands: List[Tuple[str, float]] = []
    for path, p in profiles.items():
        v = p.get("vector")
        if not isinstance(v, list):
            continue
        v = np.array(v, dtype=np.float32)
        sim = float((q * v).sum())
        cands.append((path, sim))
    cands.sort(key=lambda x: x[1], reverse=True)
    out = [path for path, s in cands[: top_k * 2] if s >= threshold]
    # Dedup while preserving order; cap to top_k
    seen = set()
    result = []
    for p in out:
        if p not in seen:
            seen.add(p)
            result.append(p)
        if len(result) >= top_k:
            break
    return result
