from __future__ import annotations

from fastapi import APIRouter, UploadFile, File, BackgroundTasks, Form, Body

from app.core.config import get_settings
from app.services.storage import (
    ensure_dirs,
    make_paper_id_from_filename,
    make_paper_id_from_url,
    save_upload,
    list_papers,
    get_paper_topics,
    set_paper_topics,
)
from app.services.embedder import LocalEmbedder
from app.services.ingest import (
    ingest_pdf,
    ingest_md,
    ingest_txt,
    ingest_docx,
    ingest_url,
    delete_index_for_paper,
    delete_content_for_paper,
    delete_all_indices,
    delete_all_content,
    reindex_all,
)
from app.services.status import get_status as get_reindex_status


router = APIRouter(prefix="/api")


@router.get("/papers")
def get_papers():
    return {"papers": list_papers()}


@router.post("/papers/upload")
async def upload_paper(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    paper_id: str | None = Form(default=None),
    primary_topic: str | None = Form(default=None),
    secondary_topics: str | None = Form(default=None),  # comma-separated paths
):
    settings = get_settings()
    ensure_dirs()
    pid = paper_id or make_paper_id_from_filename(file.filename)
    path = save_upload(pid, file.file, file.filename)

    # Optional: set topics (primary + secondary)
    try:
        from app.services.topics import sanitize_topics
        from app.services.storage import set_paper_topics, set_paper_topics_structured
        prim = (primary_topic or "").strip()
        secs = []
        if secondary_topics and isinstance(secondary_topics, str):
            secs = [s.strip() for s in secondary_topics.split(",") if s.strip()]
        if prim:
            # write structured and ensure flattened order primary-first for legacy reads
            ok = set_paper_topics_structured(pid, prim, sanitize_topics(secs))
            if not ok:
                set_paper_topics(pid, [prim] + sanitize_topics(secs))
        elif secs:
            set_paper_topics(pid, sanitize_topics(secs))
    except Exception:
        pass

    # kick off background ingestion depending on file type
    embedder = LocalEmbedder(settings.embedder_model_name, settings.embedder_device)
    if path.endswith(".md"):
        background.add_task(ingest_md, pid, path, embedder, settings.lancedb_dir)
    elif path.endswith(".txt"):
        background.add_task(ingest_txt, pid, path, embedder, settings.lancedb_dir)
    elif path.endswith(".docx"):
        background.add_task(ingest_docx, pid, path, embedder, settings.lancedb_dir)
    else:
        background.add_task(ingest_pdf, pid, path, embedder, settings.lancedb_dir)
    return {"paper_id": pid, "status": "uploaded", "path": path}


@router.post("/papers/ingest_url")
async def ingest_link(
    background: BackgroundTasks,
    payload: dict = Body(...),
):
    settings = get_settings()
    ensure_dirs()
    url = (payload.get("url") or "").strip()
    if not url:
        return {"error": "url is required"}
    pid = (payload.get("paper_id") or make_paper_id_from_url(url)).strip()

    # persist URL marker so reindex picks it up
    import os
    pdir = os.path.join("./data/papers", pid)
    os.makedirs(pdir, exist_ok=True)
    with open(os.path.join(pdir, "source.url"), "w", encoding="utf-8") as f:
        f.write(url)
    # minimal metadata
    try:
        import json
        with open(os.path.join(pdir, "paper.json"), "w", encoding="utf-8") as f:
            json.dump({"paper_id": pid, "url": url}, f)
    except Exception:
        pass

    # optional topics from payload
    try:
        from app.services.topics import sanitize_topics
        from app.services.storage import set_paper_topics, set_paper_topics_structured
        prim = (payload.get("primary_topic") or "").strip()
        secs = payload.get("secondary_topics") or []
        if isinstance(secs, str):
            secs = [s.strip() for s in secs.split(",") if s.strip()]
        if prim:
            ok = set_paper_topics_structured(pid, prim, sanitize_topics(secs))
            if not ok:
                set_paper_topics(pid, [prim] + sanitize_topics(secs))
        elif secs:
            set_paper_topics(pid, sanitize_topics(secs))
    except Exception:
        pass

    # kick off background URL ingestion (replaces previous content for same paper_id)
    embedder = LocalEmbedder(settings.embedder_model_name, settings.embedder_device)
    background.add_task(ingest_url, pid, url, embedder, settings.lancedb_dir)
    return {"paper_id": pid, "status": "queued", "url": url}


@router.post("/reindex")
def reindex(background: BackgroundTasks):
    settings = get_settings()
    embedder = LocalEmbedder(settings.embedder_model_name, settings.embedder_device)
    background.add_task(reindex_all, embedder, settings.lancedb_dir)
    return {"status": "started"}


@router.post("/papers/{paper_id}/reindex")
def reindex_one_route(paper_id: str, background: BackgroundTasks):
    settings = get_settings()
    embedder = LocalEmbedder(settings.embedder_model_name, settings.embedder_device)
    from app.services.ingest import reindex_one as _reindex_one
    background.add_task(_reindex_one, paper_id, embedder, settings.lancedb_dir)
    return {"paper_id": paper_id, "status": "started"}


@router.get("/papers/{paper_id}/reindex/status")
def reindex_one_status(paper_id: str):
    import os, json, time
    pdir = os.path.join("./data/papers", paper_id)
    status_path = os.path.join(pdir, "reindex.status")
    running = False
    started_at = None
    finished_at = None
    if os.path.exists(status_path):
        try:
            with open(status_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            running = bool(data.get("running", False))
            started_at = data.get("started_at")
            finished_at = data.get("finished_at")
        except Exception:
            pass
    # count current index rows for this paper
    count = 0
    try:
        import lancedb
        db = lancedb.connect(get_settings().lancedb_dir)
        tbl = db.open_table("chunks")
        count = len(tbl.search().where(f"paper_id = '{paper_id}'").limit(1_000_000).to_list())
    except Exception:
        count = 0
    return {"paper_id": paper_id, "running": running, "started_at": started_at, "finished_at": finished_at, "chunks": count}


@router.get("/reindex/status")
def reindex_status():
    return get_reindex_status()


@router.get("/papers/{paper_id}/sources")
def paper_sources(paper_id: str):
    import os, json
    base = os.path.join("./data/papers", paper_id)
    def exists(name: str) -> bool:
        return os.path.exists(os.path.join(base, name))
    files = {}
    for name in ["source.pdf", "source.md", "source.txt", "source.docx", "source.html", "extracted.txt"]:
        if exists(name):
            files[name] = f"/files/papers/{paper_id}/{name}"
    url = None
    if exists("source.url"):
        try:
            with open(os.path.join(base, "source.url"), "r", encoding="utf-8") as f:
                url = f.read().strip()
        except Exception:
            url = None
    return {
        "paper_id": paper_id,
        "has_pdf": exists("source.pdf"),
        "has_md": exists("source.md"),
        "has_txt": exists("source.txt"),
        "has_docx": exists("source.docx"),
        "has_url": bool(url),
        "files": files,
        "external_url": url,
    }


@router.delete("/papers/{paper_id}/index")
def delete_index(paper_id: str):
    settings = get_settings()
    ok = delete_index_for_paper(paper_id, settings.lancedb_dir)
    return {"paper_id": paper_id, "deleted_index": bool(ok)}


@router.delete("/papers/{paper_id}")
def delete_paper(paper_id: str):
    settings = get_settings()
    ok = delete_content_for_paper(paper_id, settings.lancedb_dir)
    return {"paper_id": paper_id, "deleted": bool(ok)}


@router.delete("/papers/index")
def delete_all_index_route():
    settings = get_settings()
    out = delete_all_indices(settings.lancedb_dir)
    return {"status": "ok", **out}


@router.delete("/papers")
def delete_all_papers_route():
    settings = get_settings()
    out = delete_all_content(settings.lancedb_dir)
    return {"status": "ok", **out}


# Topics per paper
@router.get("/papers/{paper_id}/topics")
def get_paper_topics_route(paper_id: str):
    return {"paper_id": paper_id, "topics": get_paper_topics(paper_id)}


from pydantic import BaseModel


class PaperTopicsRequest(BaseModel):
    topics: list[str] | None = None
    primary: str | None = None
    secondary: list[str] | None = None


@router.post("/papers/{paper_id}/topics")
def set_paper_topics_route(paper_id: str, req: PaperTopicsRequest):
    from app.services.topics import sanitize_topics
    from app.services.storage import set_paper_topics_structured
    if req.primary or req.secondary is not None:
        prim = (req.primary or "").strip() or None
        sec = sanitize_topics(req.secondary or [])
        ok = set_paper_topics_structured(paper_id, prim, sec)
        if not ok:
            return {"ok": False, "error": "failed_to_write"}
    else:
        ok = set_paper_topics(paper_id, sanitize_topics(req.topics or []))
        if not ok:
            return {"ok": False, "error": "failed_to_write"}
    # Note: topics are applied during ingest/reindex. Trigger a reindex to propagate to LanceDB.
    return {"ok": True, "paper_id": paper_id, "note": "Run POST /api/reindex to apply to index."}


@router.post("/papers/{paper_id}/autotag")
def autotag_paper(paper_id: str):
    """Auto-tag using profiles if available, else heuristic keywords.

    Reads available source (md/txt/docx/pdf first pages) and suggests topics.
    """
    import os
    from app.services.topics import suggest_topics_for_text, sanitize_topics
    from app.services.topic_profiles import suggest_with_profiles
    from app.core.config import get_settings
    from app.services.embedder import LocalEmbedder
    base = os.path.join("./data/papers", paper_id)
    text = ""
    try:
        for name in ["source.md", "source.txt"]:
            path = os.path.join(base, name)
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    text = f.read(200_000)
                break
        if not text:
            docx_path = os.path.join(base, "source.docx")
            if os.path.exists(docx_path):
                try:
                    import docx
                    doc = docx.Document(docx_path)
                    paras = [p.text for p in doc.paragraphs]
                    text = "\n\n".join([p for p in paras if p and p.strip()])[:200_000]
                except Exception:
                    pass
        if not text:
            pdf_path = os.path.join(base, "source.pdf")
            if os.path.exists(pdf_path):
                try:
                    from pypdf import PdfReader
                    reader = PdfReader(pdf_path)
                    chunks = []
                    for i, page in enumerate(reader.pages[:5]):
                        try:
                            chunks.append(page.extract_text() or "")
                        except Exception:
                            pass
                    text = "\n\n".join(chunks)[:200_000]
                except Exception:
                    pass
    except Exception:
        text = ""

    # Prefer profile-based suggestions
    topics = []
    try:
        settings = get_settings()
        embedder = LocalEmbedder(settings.embedder_model_name, settings.embedder_device)
        topics = suggest_with_profiles(text, embedder)
    except Exception:
        topics = []
    if not topics:
        topics = suggest_topics_for_text(text)
    topics = sanitize_topics(topics)
    ok = set_paper_topics(paper_id, topics)
    return {"ok": bool(ok), "paper_id": paper_id, "topics": topics, "note": "Run POST /api/reindex to apply to index."}


@router.post("/migrate/slms_to_topics")
def migrate_slms_to_topics():
    """Data migration helper: tag SLM-like items as AI/Language Models/SLMs.

    Uses simple filename/paper_id heuristics and optional text sniffing.
    """
    import os
    from app.services.storage import list_papers
    from app.services.topics import sanitize_topics, suggest_topics_for_text

    updated = []
    checked = 0
    for meta in list_papers():
        pid = meta.get("paper_id")
        if not pid:
            continue
        checked += 1
        # If already has topics, skip
        if meta.get("topics"):
            continue
        # Heuristic on id/filename
        s = (pid + " " + str(meta.get("filename") or "")).lower()
        tag = False
        for kw in ["slm", "small language model", "tinyllm"]:
            if kw in s:
                tag = True
                break
        text = ""
        if not tag:
            # Try sniffing brief content
            base = os.path.join("./data/papers", pid)
            try:
                md = os.path.join(base, "source.md")
                txt = os.path.join(base, "source.txt")
                if os.path.exists(md):
                    with open(md, "r", encoding="utf-8") as f:
                        text = f.read(50_000)
                elif os.path.exists(txt):
                    with open(txt, "r", encoding="utf-8") as f:
                        text = f.read(50_000)
            except Exception:
                pass
            if text:
                if "small language model" in text.lower() or " slm" in text.lower():
                    tag = True
        if tag:
            topics = sanitize_topics(["AI/Language Models/SLMs"])
            if set_paper_topics(pid, topics):
                updated.append(pid)

    return {"ok": True, "checked": checked, "updated": updated, "note": "Run POST /api/reindex to apply to index."}
