from __future__ import annotations

import json
import os
from typing import List, Dict, Optional

from app.models.topics import TopicNode


TOPICS_FILE = os.getenv("TOPICS_FILE", os.path.join("./data", "topics.json"))


def _default_topics_tree() -> TopicNode:
    # Minimal, editable default hierarchy
    return TopicNode(
        id="ai",
        name="AI",
        path="AI",
        children=[
            TopicNode(
                id="language-models",
                name="Language Models",
                path="AI/Language Models",
                children=[
                    TopicNode(
                        id="slms",
                        name="Small Language Models",
                        path="AI/Language Models/SLMs",
                    ),
                    TopicNode(
                        id="llms",
                        name="Large Language Models",
                        path="AI/Language Models/LLMs",
                    ),
                ],
            ),
            TopicNode(
                id="agents",
                name="Agents",
                path="AI/Agents",
            ),
            TopicNode(
                id="retrieval",
                name="Retrieval & RAG",
                path="AI/Retrieval & RAG",
            ),
            TopicNode(
                id="evaluation",
                name="Evaluation",
                path="AI/Evaluation",
            ),
        ],
    )


def _load_topics_json(path: str) -> Optional[TopicNode]:
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return TopicNode.model_validate(data)
    except Exception:
        return None
    return None


def load_topic_tree() -> TopicNode:
    node = _load_topics_json(TOPICS_FILE)
    if node is not None:
        return node
    # Fallback to built-in default
    return _default_topics_tree()


def save_topic_tree(root: TopicNode) -> bool:
    try:
        os.makedirs(os.path.dirname(TOPICS_FILE), exist_ok=True)
        with open(TOPICS_FILE, "w", encoding="utf-8") as f:
            import json
            json.dump(root.model_dump(), f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def flatten_paths(node: TopicNode) -> List[str]:
    out: List[str] = [node.path]
    for ch in node.children:
        out.extend(flatten_paths(ch))
    return out


def _accumulate_paths(node: TopicNode, acc: Dict[str, TopicNode]):
    acc[node.path] = node
    for ch in node.children:
        _accumulate_paths(ch, acc)


def all_paths_map(root: Optional[TopicNode] = None) -> Dict[str, TopicNode]:
    root = root or load_topic_tree()
    acc: Dict[str, TopicNode] = {}
    _accumulate_paths(root, acc)
    return acc


def sanitize_topics(topics: Optional[List[str]]) -> List[str]:
    if not topics:
        return []
    amap = all_paths_map()
    cleaned: List[str] = []
    for t in topics:
        if not t or not isinstance(t, str):
            continue
        t2 = t.strip().strip("/")
        if not t2:
            continue
        # accept either canonical path or case-insensitive match
        if t2 in amap:
            cleaned.append(t2)
            continue
        # Try case-insensitive resolution
        for k in amap.keys():
            if k.lower() == t2.lower():
                cleaned.append(k)
                break
    # de-dup, preserve order
    seen = set()
    result: List[str] = []
    for t in cleaned:
        if t not in seen:
            seen.add(t)
            result.append(t)
    return result


KEYWORD_RULES: List[tuple[List[str], str]] = [
    # (keywords, topic_path)
    (["slm", "small language model", "tinyllm", "mobilebert", "small models"], "AI/Language Models/SLMs"),
    (["llm", "gpt-4", "large language model", "llama", "mistral"], "AI/Language Models/LLMs"),
    (["agent", "agentic", "tool use", "planning", "react", "function calling"], "AI/Agents"),
    (["retrieval", "rag", "vector db", "embedding", "rerank", "bm25"], "AI/Retrieval & RAG"),
    (["benchmark", "evaluation", "metric", "leaderboard", "accuracy", "f1"], "AI/Evaluation"),
]


def suggest_topics_for_text(text: str, max_paths: int = 3) -> List[str]:
    """Heuristic keyword-based auto-tagging to topic paths. Local-first.

    Returns up to max_paths topic paths from the known hierarchy. Dedupes and preserves priority order.
    """
    if not text:
        return []
    t = text.lower()
    hits: List[str] = []
    for keywords, path in KEYWORD_RULES:
        for kw in keywords:
            if kw in t:
                hits.append(path)
                break
        if len(hits) >= max_paths:
            break
    return sanitize_topics(hits)
