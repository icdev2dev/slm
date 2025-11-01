from __future__ import annotations

import os
import shutil
from datetime import datetime
from typing import List, Dict, Optional


DATA_ROOT = os.getenv("DATA_DIR", "./data")
PAPERS_DIR = os.path.join(DATA_ROOT, "papers")


def ensure_dirs():
    os.makedirs(PAPERS_DIR, exist_ok=True)


def make_paper_id_from_filename(filename: str) -> str:
    base = os.path.splitext(os.path.basename(filename))[0]
    ts = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    return f"{base}-{ts}"


def paper_dir(paper_id: str) -> str:
    return os.path.join(PAPERS_DIR, paper_id)


def save_upload(paper_id: str, fileobj, filename: str) -> str:
    ensure_dirs()
    pdir = paper_dir(paper_id)
    os.makedirs(pdir, exist_ok=True)
    # Choose destination by extension
    ext = os.path.splitext(filename)[1].lower()
    if ext in {".md", ".markdown", ".mdown", ".mkd"}:
        dst = os.path.join(pdir, "source.md")
    elif ext in {".txt"}:
        dst = os.path.join(pdir, "source.txt")
    elif ext in {".docx"}:
        dst = os.path.join(pdir, "source.docx")
    else:
        dst = os.path.join(pdir, "source.pdf")
    with open(dst, "wb") as f:
        shutil.copyfileobj(fileobj, f)
    # write minimal metadata
    meta_path = os.path.join(pdir, "paper.json")
    try:
        import json
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump({"paper_id": paper_id, "filename": filename}, f)
    except Exception:
        pass
    return dst


def list_papers() -> List[Dict]:
    ensure_dirs()
    out: List[Dict] = []
    for name in sorted(os.listdir(PAPERS_DIR)):
        pdir = os.path.join(PAPERS_DIR, name)
        if not os.path.isdir(pdir):
            continue
        meta = {"paper_id": name}
        meta_path = os.path.join(pdir, "paper.json")
        if os.path.exists(meta_path):
            try:
                import json
                with open(meta_path, "r", encoding="utf-8") as f:
                    meta.update(json.load(f))
            except Exception:
                pass
        # status hints
        meta["has_pdf"] = os.path.exists(os.path.join(pdir, "source.pdf"))
        meta["has_md"] = os.path.exists(os.path.join(pdir, "source.md"))
        meta["has_txt"] = os.path.exists(os.path.join(pdir, "source.txt"))
        meta["has_docx"] = os.path.exists(os.path.join(pdir, "source.docx"))
        meta["has_url"] = os.path.exists(os.path.join(pdir, "source.url"))
        meta["ingested"] = os.path.exists(os.path.join(pdir, "ingested.ok"))
        meta["indexed"] = os.path.exists(os.path.join(pdir, "indexed.ok"))
        # topics (optional)
        # Normalize topics to a flat list using helper (supports object or list on disk)
        try:
            meta["topics"] = get_paper_topics(name)
        except Exception:
            meta["topics"] = []
        out.append(meta)
    return out


def make_paper_id_from_url(url: str) -> str:
    import hashlib, re
    try:
        from urllib.parse import urlparse
        u = urlparse(url)
        host = (u.netloc or "url").lower()
        path = (u.path or "/").strip("/")
        slug_base = host + ("-" + path.replace("/", "-") if path else "")
        slug_base = re.sub(r"[^a-zA-Z0-9_-]", "-", slug_base)
    except Exception:
        slug_base = "url"
    h = hashlib.sha1(url.encode("utf-8")).hexdigest()[:8]
    return f"{slug_base}-{h}"


def get_paper_topics(paper_id: str) -> List[str]:
    pdir = paper_dir(paper_id)
    topics_path = os.path.join(pdir, "topics.json")
    if os.path.exists(topics_path):
        try:
            import json
            with open(topics_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            # Support list form and object form
            if isinstance(data, list):
                return [str(x) for x in data]
            if isinstance(data, dict):
                primary = data.get("primary")
                secondary = data.get("secondary") or []
                out: List[str] = []
                if isinstance(primary, str) and primary.strip():
                    out.append(primary.strip())
                if isinstance(secondary, list):
                    out.extend([str(x) for x in secondary if isinstance(x, str)])
                # de-dup preserve order
                seen = set()
                flat: List[str] = []
                for t in out:
                    if t not in seen:
                        seen.add(t)
                        flat.append(t)
                return flat
        except Exception:
            return []
    return []


def set_paper_topics(paper_id: str, topics: List[str]) -> bool:
    try:
        ensure_dirs()
        pdir = paper_dir(paper_id)
        os.makedirs(pdir, exist_ok=True)
        import json
        with open(os.path.join(pdir, "topics.json"), "w", encoding="utf-8") as f:
            json.dump(topics, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def set_paper_topics_structured(paper_id: str, primary: str | None, secondary: List[str] | None) -> bool:
    try:
        ensure_dirs()
        pdir = paper_dir(paper_id)
        os.makedirs(pdir, exist_ok=True)
        import json
        data = {"primary": primary, "secondary": secondary or []}
        with open(os.path.join(pdir, "topics.json"), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False
