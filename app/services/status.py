from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from typing import Any, Dict, Optional


STATUS_PATH = os.path.join("./data", "reindex_status.json")
_lock = threading.Lock()
_status: Dict[str, Any] = {
    "running": False,
    "started_at": None,
    "finished_at": None,
    "papers": 0,
    "pages": 0,
    "chunks": 0,
    "current_paper_id": None,
    "message": "idle",
    "error": None,
}


def _save():
    os.makedirs("./data", exist_ok=True)
    with open(STATUS_PATH, "w", encoding="utf-8") as f:
        json.dump(_status, f)


def _load():
    global _status
    if os.path.exists(STATUS_PATH):
        try:
            with open(STATUS_PATH, "r", encoding="utf-8") as f:
                _status = json.load(f)
        except Exception:
            pass


_load()


def get_status() -> Dict[str, Any]:
    with _lock:
        return dict(_status)


def start_reindex():
    with _lock:
        _status.update(
            {
                "running": True,
                "started_at": datetime.utcnow().isoformat() + "Z",
                "finished_at": None,
                "papers": 0,
                "pages": 0,
                "chunks": 0,
                "current_paper_id": None,
                "message": "started",
                "error": None,
            }
        )
        _save()


def update_progress(papers: Optional[int] = None, pages: Optional[int] = None, chunks: Optional[int] = None, current_paper_id: Optional[str] = None, message: Optional[str] = None):
    with _lock:
        if papers is not None:
            _status["papers"] = papers
        if pages is not None:
            _status["pages"] = pages
        if chunks is not None:
            _status["chunks"] = chunks
        if current_paper_id is not None:
            _status["current_paper_id"] = current_paper_id
        if message is not None:
            _status["message"] = message
        _save()


def finish_reindex(stats: Dict[str, Any]):
    with _lock:
        _status.update(
            {
                "running": False,
                "finished_at": datetime.utcnow().isoformat() + "Z",
                "papers": stats.get("papers", _status.get("papers", 0)),
                "pages": stats.get("pages", _status.get("pages", 0)),
                "chunks": stats.get("chunks", _status.get("chunks", 0)),
                "current_paper_id": None,
                "message": "done",
                "error": None,
            }
        )
        _save()


def fail_reindex(error: str):
    with _lock:
        _status.update(
            {
                "running": False,
                "finished_at": datetime.utcnow().isoformat() + "Z",
                "message": "failed",
                "error": error,
            }
        )
        _save()

