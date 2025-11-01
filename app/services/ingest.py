from __future__ import annotations

import os
import re
from typing import List, Dict, Optional

from pypdf import PdfReader

from app.services.embedder import LocalEmbedder
from app.services.storage import list_papers, get_paper_topics, set_paper_topics
from app.services.topics import suggest_topics_for_text, sanitize_topics
from app.services.topic_profiles import suggest_with_profiles
from app.services import status as reindex_status


_BOILER_LINE_PATTERNS = [
    re.compile(r"^thank you\b", re.IGNORECASE),
    re.compile(r"^(for\s+queries|for\s+questions|contact[:\s]|get in touch)", re.IGNORECASE),
    re.compile(r"^email[:\s]", re.IGNORECASE),
    re.compile(r"^copyright", re.IGNORECASE),
]


def _clean_chunk_text(text: str) -> str:
    lines = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        lower = line.lower()
        if any(pat.search(line) for pat in _BOILER_LINE_PATTERNS):
            continue
        if "@" in line and "email" in lower:
            continue
        if re.fullmatch(r"\d{1,4}", line):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def _split_into_chunks(text: str, max_chars: int = 800, overlap: int = 100) -> List[str]:
    text = (text or "").strip()
    if not text:
        return []
    # simple greedy splitter by sentences/paragraph markers
    parts: List[str] = []
    buf = ""
    for para in text.split("\n\n"):
        if len(buf) + len(para) + 2 <= max_chars:
            buf = (buf + "\n\n" + para).strip()
        else:
            if buf:
                cleaned = _clean_chunk_text(buf)
                if cleaned:
                    parts.append(cleaned)
            # if single paragraph very long, hard split
            for i in range(0, len(para), max_chars - overlap):
                segment = para[i : i + (max_chars - overlap)]
                cleaned = _clean_chunk_text(segment)
                if cleaned:
                    parts.append(cleaned)
            buf = ""
    if buf:
        cleaned = _clean_chunk_text(buf)
        if cleaned:
            parts.append(cleaned)
    return [p.strip() for p in parts if p.strip()]


def _ensure_table(db, sample_row: Dict):
    try:
        return db.open_table("chunks")
    except Exception:
        # Create with a representative row so schema matches future inserts
        return db.create_table("chunks", [sample_row])


def _replace_rows_for_paper(tbl, paper_id: str, rows: List[Dict]):
    # delete existing rows for this paper_id then add
    try:
        tbl.delete(where=f"paper_id = '{paper_id}'")
    except Exception:
        pass
    if rows:
        tbl.add(rows)


def ingest_pdf(paper_id: str, pdf_path: str, embedder: LocalEmbedder, lancedb_dir: str) -> Dict:
    # read PDF text by page
    reader = PdfReader(pdf_path)
    pages = []
    for i, page in enumerate(reader.pages):
        try:
            txt = page.extract_text() or ""
        except Exception:
            txt = ""
        pages.append((i + 1, txt))

    # auto-tag if missing
    paper_topics = get_paper_topics(paper_id)
    if not paper_topics:
        sample_text = "\n\n".join([t for _, t in pages[:3]])
        # Prefer profiles
        try:
            guessed = suggest_with_profiles(sample_text, embedder)
        except Exception:
            guessed = []
        if not guessed:
            guessed = suggest_topics_for_text(sample_text)
        guessed = sanitize_topics(guessed)
        if guessed:
            set_paper_topics(paper_id, guessed)
            paper_topics = guessed

    # create chunk rows
    rows: List[Dict] = []
    for page_num, txt in pages:
        chunks = _split_into_chunks(txt)
        for j, ch in enumerate(chunks):
            cid = f"{paper_id}_p{page_num}_{j}"
            rows.append(
                {
                    "id": cid,
                    "paper_id": paper_id,
                    "section_path": None,
                    "text": ch,
                    "page_start": page_num,
                    "page_end": page_num,
                    "topics": paper_topics,
                }
            )

    # embed
    vectors = embedder.embed_many([r["text"] for r in rows]) if rows else []
    for r, v in zip(rows, vectors):
        r["vector"] = v.tolist()

    # write to LanceDB (replace per paper)
    import lancedb

    os.makedirs(lancedb_dir, exist_ok=True)
    db = lancedb.connect(lancedb_dir)
    sample = rows[0] if rows else {"id": "init", "paper_id": paper_id, "text": "init", "section_path": None, "page_start": None, "page_end": None, "topics": paper_topics, "vector": embedder.embed_one("init").tolist()}
    tbl = _ensure_table(db, sample)
    _replace_rows_for_paper(tbl, paper_id, rows)

    # mark ingested/indexed
    pdir = os.path.join("./data/papers", paper_id)
    os.makedirs(pdir, exist_ok=True)
    with open(os.path.join(pdir, "ingested.ok"), "w") as f:
        f.write("ok")
    with open(os.path.join(pdir, "indexed.ok"), "w") as f:
        f.write("ok")

    return {"paper_id": paper_id, "pages": len(pages), "chunks": len(rows)}


def ingest_md(paper_id: str, md_path: str, embedder: LocalEmbedder, lancedb_dir: str) -> Dict:
    # read Markdown text
    try:
        with open(md_path, "r", encoding="utf-8") as f:
            raw = f.read()
    except Exception:
        raw = ""

    # auto-tag if missing
    paper_topics = get_paper_topics(paper_id)
    if not paper_topics:
        try:
            guessed = suggest_with_profiles(raw, embedder)
        except Exception:
            guessed = []
        if not guessed:
            guessed = suggest_topics_for_text(raw)
        guessed = sanitize_topics(guessed)
        if guessed:
            set_paper_topics(paper_id, guessed)
            paper_topics = guessed

    # track current section header for section_path
    section: Optional[str] = None
    lines = raw.splitlines()
    paragraphs: List[tuple[str, Optional[str]]] = []  # (text, section)
    buf: List[str] = []
    for ln in lines:
        if ln.startswith("#"):
            # flush previous paragraph buffer
            if buf:
                paragraphs.append(("\n".join(buf).strip(), section))
                buf = []
            section = ln.lstrip("#").strip()
            continue
        buf.append(ln)
    if buf:
        paragraphs.append(("\n".join(buf).strip(), section))

    # chunk per paragraph to retain section labels
    rows: List[Dict] = []
    j = 0
    for para, sec in paragraphs:
        if not para.strip():
            continue
        chunks = _split_into_chunks(para)
        for ch in chunks:
            cid = f"{paper_id}_md_{j}"
            j += 1
            rows.append(
                {
                    "id": cid,
                    "paper_id": paper_id,
                    "section_path": sec,
                    "text": ch,
                    "page_start": None,
                    "page_end": None,
                    "topics": paper_topics,
                }
            )

    # embed
    vectors = embedder.embed_many([r["text"] for r in rows]) if rows else []
    for r, v in zip(rows, vectors):
        r["vector"] = v.tolist()

    # write to LanceDB (replace per paper)
    import lancedb

    os.makedirs(lancedb_dir, exist_ok=True)
    db = lancedb.connect(lancedb_dir)
    sample = rows[0] if rows else {"id": "init", "paper_id": paper_id, "text": "init", "section_path": None, "page_start": None, "page_end": None, "topics": paper_topics, "vector": embedder.embed_one("init").tolist()}
    tbl = _ensure_table(db, sample)
    _replace_rows_for_paper(tbl, paper_id, rows)

    # mark ingested/indexed
    pdir = os.path.join("./data/papers", paper_id)
    os.makedirs(pdir, exist_ok=True)
    with open(os.path.join(pdir, "ingested.ok"), "w") as f:
        f.write("ok")
    with open(os.path.join(pdir, "indexed.ok"), "w") as f:
        f.write("ok")

    return {"paper_id": paper_id, "pages": 0, "chunks": len(rows)}


def ingest_txt(paper_id: str, txt_path: str, embedder: LocalEmbedder, lancedb_dir: str) -> Dict:
    try:
        with open(txt_path, "r", encoding="utf-8") as f:
            raw = f.read()
    except Exception:
        raw = ""
    # auto-tag if missing
    paper_topics = get_paper_topics(paper_id)
    if not paper_topics:
        try:
            guessed = suggest_with_profiles(raw, embedder)
        except Exception:
            guessed = []
        if not guessed:
            guessed = suggest_topics_for_text(raw)
        guessed = sanitize_topics(guessed)
        if guessed:
            set_paper_topics(paper_id, guessed)
            paper_topics = guessed

    chunks = _split_into_chunks(raw)
    rows: List[Dict] = []
    for j, ch in enumerate(chunks):
        cid = f"{paper_id}_txt_{j}"
        rows.append(
            {
                "id": cid,
                "paper_id": paper_id,
                "section_path": None,
                "text": ch,
                "page_start": None,
                "page_end": None,
                "topics": paper_topics,
            }
        )
    vectors = embedder.embed_many([r["text"] for r in rows]) if rows else []
    for r, v in zip(rows, vectors):
        r["vector"] = v.tolist()

    import lancedb
    os.makedirs(lancedb_dir, exist_ok=True)
    db = lancedb.connect(lancedb_dir)
    sample = rows[0] if rows else {"id": "init", "paper_id": paper_id, "text": "init", "section_path": None, "page_start": None, "page_end": None, "topics": paper_topics, "vector": embedder.embed_one("init").tolist()}
    tbl = _ensure_table(db, sample)
    _replace_rows_for_paper(tbl, paper_id, rows)

    pdir = os.path.join("./data/papers", paper_id)
    os.makedirs(pdir, exist_ok=True)
    with open(os.path.join(pdir, "ingested.ok"), "w") as f:
        f.write("ok")
    with open(os.path.join(pdir, "indexed.ok"), "w") as f:
        f.write("ok")

    return {"paper_id": paper_id, "pages": 0, "chunks": len(rows)}


def ingest_docx(paper_id: str, docx_path: str, embedder: LocalEmbedder, lancedb_dir: str) -> Dict:
    try:
        import docx  # python-docx
        doc = docx.Document(docx_path)
        paras = [p.text for p in doc.paragraphs]
        raw = "\n\n".join([p for p in paras if p and p.strip()])
    except Exception:
        raw = ""

    # auto-tag if missing
    paper_topics = get_paper_topics(paper_id)
    if not paper_topics:
        try:
            guessed = suggest_with_profiles(raw, embedder)
        except Exception:
            guessed = []
        if not guessed:
            guessed = suggest_topics_for_text(raw)
        guessed = sanitize_topics(guessed)
        if guessed:
            set_paper_topics(paper_id, guessed)
            paper_topics = guessed

    chunks = _split_into_chunks(raw)
    rows: List[Dict] = []
    for j, ch in enumerate(chunks):
        cid = f"{paper_id}_docx_{j}"
        rows.append(
            {
                "id": cid,
                "paper_id": paper_id,
                "section_path": None,
                "text": ch,
                "page_start": None,
                "page_end": None,
                "topics": paper_topics,
            }
        )
    vectors = embedder.embed_many([r["text"] for r in rows]) if rows else []
    for r, v in zip(rows, vectors):
        r["vector"] = v.tolist()

    import lancedb
    os.makedirs(lancedb_dir, exist_ok=True)
    db = lancedb.connect(lancedb_dir)
    sample = rows[0] if rows else {"id": "init", "paper_id": paper_id, "text": "init", "section_path": None, "page_start": None, "page_end": None, "topics": paper_topics, "vector": embedder.embed_one("init").tolist()}
    tbl = _ensure_table(db, sample)
    _replace_rows_for_paper(tbl, paper_id, rows)

    pdir = os.path.join("./data/papers", paper_id)
    os.makedirs(pdir, exist_ok=True)
    with open(os.path.join(pdir, "ingested.ok"), "w") as f:
        f.write("ok")
    with open(os.path.join(pdir, "indexed.ok"), "w") as f:
        f.write("ok")

    return {"paper_id": paper_id, "pages": 0, "chunks": len(rows)}


def ingest_url(paper_id: str, url: str, embedder: LocalEmbedder, lancedb_dir: str) -> Dict:
    # fetch and extract text content, with offline fallbacks
    import requests
    from bs4 import BeautifulSoup

    html = ""
    # Attempt network fetch first
    try:
        if url:
            resp = requests.get(url, timeout=15)
            resp.raise_for_status()
            html = resp.text or ""
    except Exception:
        html = ""

    # Fallback: use cached files if available
    pdir = os.path.join("./data/papers", paper_id)
    if not html:
        try:
            with open(os.path.join(pdir, "source.html"), "r", encoding="utf-8") as f:
                html = f.read()
        except Exception:
            html = ""

    text = ""
    if html:
        try:
            soup = BeautifulSoup(html, "html.parser")
            for tag in soup(["script", "style", "noscript", "svg", "canvas"]):
                tag.decompose()

            # Prefer <article> or role=main regions
            main_nodes = []
            main_nodes.extend(soup.find_all("article"))
            main_nodes.extend(soup.find_all(attrs={"role": "main"}))
            main_nodes = [n for n in main_nodes if n]
            # Remove obvious chrome containers
            for sel in ["header", "footer", "nav", "aside", ".navbar", ".sidebar", ".footer", ".header"]:
                for n in soup.select(sel):
                    n.decompose()

            def extract_paragraphs(root):
                paras = []
                for p in root.find_all("p"):
                    t = (p.get_text(" ", strip=True) or "").strip()
                    if not t:
                        continue
                    if len(t) < 40:
                        continue
                    paras.append(t)
                return paras

            boiler = (
                "privacy policy", "terms of service", "cookies", "join our discord",
                "back to blog", "back to all posts", "about us", "resources", "changelog",
                "twitter", "linkedin", "youtube", "github", "docs", "subscribe"
            )

            def is_boiler(t: str) -> bool:
                tl = t.lower()
                return any(b in tl for b in boiler)

            paras: list[str] = []
            if main_nodes:
                for node in main_nodes:
                    paras.extend(extract_paragraphs(node))
            else:
                # fallback: paragraphs under body
                body = soup.body or soup
                paras.extend(extract_paragraphs(body))

            # De-duplicate and filter boilerplate
            seen = set()
            clean_paras = []
            for ptxt in paras:
                if is_boiler(ptxt):
                    continue
                if ptxt in seen:
                    continue
                seen.add(ptxt)
                clean_paras.append(ptxt)

            title = soup.title.string.strip() if soup.title and soup.title.string else ""
            text = (title + "\n\n" + "\n\n".join(clean_paras)).strip() if title else "\n\n".join(clean_paras)
        except Exception:
            text = ""
    # Last fallback: use pre-extracted text if present
    if not text:
        try:
            with open(os.path.join(pdir, "extracted.txt"), "r", encoding="utf-8") as f:
                text = f.read()
        except Exception:
            text = ""

    # auto-tag if missing
    paper_topics = get_paper_topics(paper_id)
    if not paper_topics:
        try:
            guessed = suggest_with_profiles(text, embedder)
        except Exception:
            guessed = []
        if not guessed:
            guessed = suggest_topics_for_text(text)
        guessed = sanitize_topics(guessed)
        if guessed:
            set_paper_topics(paper_id, guessed)
            paper_topics = guessed

    chunks = _split_into_chunks(text)
    rows: List[Dict] = []
    for j, ch in enumerate(chunks):
        cid = f"{paper_id}_url_{j}"
        rows.append(
            {
                "id": cid,
                "paper_id": paper_id,
                "section_path": None,
                "text": ch,
                "page_start": None,
                "page_end": None,
                "topics": paper_topics,
            }
        )
    vectors = embedder.embed_many([r["text"] for r in rows]) if rows else []
    for r, v in zip(rows, vectors):
        r["vector"] = v.tolist()

    import lancedb
    os.makedirs(lancedb_dir, exist_ok=True)
    db = lancedb.connect(lancedb_dir)
    sample = rows[0] if rows else {"id": "init", "paper_id": paper_id, "text": "init", "section_path": None, "page_start": None, "page_end": None, "topics": paper_topics, "vector": embedder.embed_one("init").tolist()}
    tbl = _ensure_table(db, sample)
    _replace_rows_for_paper(tbl, paper_id, rows)

    # persist sources
    os.makedirs(pdir, exist_ok=True)
    try:
        with open(os.path.join(pdir, "source.url"), "w", encoding="utf-8") as f:
            f.write(url or "")
        if html:
            with open(os.path.join(pdir, "source.html"), "w", encoding="utf-8") as f:
                f.write(html)
        if text:
            with open(os.path.join(pdir, "extracted.txt"), "w", encoding="utf-8") as f:
                f.write(text)
    except Exception:
        pass

    with open(os.path.join(pdir, "ingested.ok"), "w") as f:
        f.write("ok")
    with open(os.path.join(pdir, "indexed.ok"), "w") as f:
        f.write("ok")


def delete_index_for_paper(paper_id: str, lancedb_dir: str) -> bool:
    """Delete index rows for a given paper_id and clear indexed marker."""
    try:
        import lancedb

        db = lancedb.connect(lancedb_dir)
        tbl = db.open_table("chunks")
        tbl.delete(where=f"paper_id = '{paper_id}'")
    except Exception:
        # ignore if table missing
        pass
    # remove indexed marker file
    pdir = os.path.join("./data/papers", paper_id)
    try:
        ip = os.path.join(pdir, "indexed.ok")
        if os.path.exists(ip):
            os.remove(ip)
    except Exception:
        pass
    return True


def delete_content_for_paper(paper_id: str, lancedb_dir: str) -> bool:
    """Delete content directory and index rows for a paper."""
    delete_index_for_paper(paper_id, lancedb_dir)
    try:
        import shutil
        pdir = os.path.join("./data/papers", paper_id)
        if os.path.isdir(pdir):
            shutil.rmtree(pdir)
        return True
    except Exception:
        return False


def delete_all_indices(lancedb_dir: str) -> dict:
    """Delete all index rows and clear all indexed markers."""
    import glob
    removed = 0
    try:
        import lancedb
        db = lancedb.connect(lancedb_dir)
        try:
            db.drop_table("chunks")
        except Exception:
            # If cannot drop, try open+delete
            try:
                tbl = db.open_table("chunks")
                tbl.delete(where=None)
            except Exception:
                pass
    except Exception:
        pass
    # remove all indexed.ok markers
    for ip in glob.glob(os.path.join("./data/papers", "*", "indexed.ok")):
        try:
            os.remove(ip)
            removed += 1
        except Exception:
            pass
    return {"indexed_markers_removed": removed}


def delete_all_content(lancedb_dir: str) -> dict:
    """Delete all content directories and drop indices table."""
    import shutil
    counts = delete_all_indices(lancedb_dir)
    removed_dirs = 0
    base = os.path.join("./data/papers")
    if os.path.isdir(base):
        for name in os.listdir(base):
            p = os.path.join(base, name)
            if os.path.isdir(p):
                try:
                    shutil.rmtree(p)
                    removed_dirs += 1
                except Exception:
                    pass
    counts["content_dirs_removed"] = removed_dirs
    return counts

    return {"paper_id": paper_id, "pages": 0, "chunks": len(rows)}


def drop_chunks_table(lancedb_dir: str) -> bool:
    try:
        import lancedb

        db = lancedb.connect(lancedb_dir)
        db.drop_table("chunks")
        return True
    except Exception:
        return False


def reindex_all(embedder: LocalEmbedder, lancedb_dir: str) -> Dict:
    try:
        reindex_status.start_reindex()
        # Drop existing table to rebuild from scratch
        drop_chunks_table(lancedb_dir)

        papers = list_papers()
        total_pages = 0
        total_chunks = 0
        processed = 0
        for p in papers:
            # be defensive about malformed entries
            pid = (p or {}).get("paper_id") if isinstance(p, dict) else None
            if not pid:
                continue
            # detect available sources
            pdir = os.path.join("./data/papers", pid)
            pdf_path = os.path.join(pdir, "source.pdf")
            md_path = os.path.join(pdir, "source.md")
            txt_path = os.path.join(pdir, "source.txt")
            docx_path = os.path.join(pdir, "source.docx")
            url_path = os.path.join(pdir, "source.url")
            if not any(os.path.exists(p) for p in [pdf_path, md_path, txt_path, docx_path, url_path]):
                continue
            reindex_status.update_progress(processed, total_pages, total_chunks, current_paper_id=pid, message="ingesting")
            if os.path.exists(pdf_path):
                stats = ingest_pdf(pid, pdf_path, embedder, lancedb_dir)
            elif os.path.exists(md_path):
                stats = ingest_md(pid, md_path, embedder, lancedb_dir)
            elif os.path.exists(txt_path):
                stats = ingest_txt(pid, txt_path, embedder, lancedb_dir)
            elif os.path.exists(docx_path):
                stats = ingest_docx(pid, docx_path, embedder, lancedb_dir)
            else:
                # url
                try:
                    with open(url_path, "r", encoding="utf-8") as f:
                        url = f.read().strip()
                except Exception:
                    url = ""
                stats = ingest_url(pid, url, embedder, lancedb_dir)
            # guard against None stats
            if not isinstance(stats, dict):
                stats = {}
            total_pages += int(stats.get("pages", 0) or 0)
            total_chunks += int(stats.get("chunks", 0) or 0)
            processed += 1
            reindex_status.update_progress(processed, total_pages, total_chunks, current_paper_id=pid, message="done paper")

        out = {
            "papers": processed,
            "pages": total_pages,
            "chunks": total_chunks,
            "status": "reindexed",
        }
        reindex_status.finish_reindex(out)
        return out
    except Exception as e:
        reindex_status.fail_reindex(str(e))
        raise


def reindex_one(paper_id: str, embedder: LocalEmbedder, lancedb_dir: str) -> Dict:
    """Reindex a single paper by detecting its source and reusing the ingest path.

    Does not affect other papers; replaces rows for this paper in the index.
    """
    import os
    # detect available sources
    pdir = os.path.join("./data/papers", paper_id)
    pdf_path = os.path.join(pdir, "source.pdf")
    md_path = os.path.join(pdir, "source.md")
    txt_path = os.path.join(pdir, "source.txt")
    docx_path = os.path.join(pdir, "source.docx")
    url_path = os.path.join(pdir, "source.url")

    # mark status start
    status_path = os.path.join(pdir, "reindex.status")
    try:
        with open(status_path, "w", encoding="utf-8") as f:
            import json, time
            json.dump({"running": True, "started_at": time.time()}, f)
    except Exception:
        pass

    if os.path.exists(pdf_path):
        stats = ingest_pdf(paper_id, pdf_path, embedder, lancedb_dir)
    elif os.path.exists(md_path):
        stats = ingest_md(paper_id, md_path, embedder, lancedb_dir)
    elif os.path.exists(txt_path):
        stats = ingest_txt(paper_id, txt_path, embedder, lancedb_dir)
    elif os.path.exists(docx_path):
        stats = ingest_docx(paper_id, docx_path, embedder, lancedb_dir)
    elif os.path.exists(url_path):
        try:
            with open(url_path, "r", encoding="utf-8") as f:
                url = f.read().strip()
        except Exception:
            url = ""
        stats = ingest_url(paper_id, url, embedder, lancedb_dir)
    else:
        stats = {"paper_id": paper_id, "pages": 0, "chunks": 0, "error": "no_source"}

    # Update indexed marker
    try:
        with open(os.path.join(pdir, "indexed.ok"), "w") as f:
            f.write("ok")
    except Exception:
        pass
    # mark status done
    try:
        with open(status_path, "w", encoding="utf-8") as f:
            import json, time
            json.dump({"running": False, "finished_at": time.time()}, f)
    except Exception:
        pass
    return stats
