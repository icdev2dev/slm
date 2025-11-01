from __future__ import annotations

import json
from typing import Any, Iterable, Optional


def sse_event(event: str, data: Any) -> str:
    payload = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return f"event: {event}\n" f"data: {payload}\n\n"


def sse_heartbeat(comment: Optional[str] = None) -> str:
    msg = comment or "keep-alive"
    return f": {msg}\n\n"

