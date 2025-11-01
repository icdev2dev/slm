from __future__ import annotations

import asyncio
import json
from datetime import datetime
from typing import AsyncGenerator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.core.config import get_settings
from app.models.answer import (
    Answer,
    AnswerChecks,
    AskRequest,
    Citation,
    GenerationAttempt,
)
from app.services.embedder import LocalEmbedder
from app.services.retrieval import Retriever
from app.utils.sse import sse_event, sse_heartbeat


router = APIRouter(prefix="/api")


@router.post("/ask")
async def ask(req: AskRequest):
    settings = get_settings()
    embedder = LocalEmbedder(settings.embedder_model_name, settings.embedder_device)
    retriever = Retriever(embedder, settings.lancedb_dir)
    # Answer length config: concise | detailed | exhaustive
    length = (req.answer_length or settings.answer_default_length or "detailed").strip().lower()
    if length not in ("concise", "detailed", "exhaustive"):
        length = "detailed"
    if length == "concise":
        k_retrieve = settings.retrieve_k_concise
        max_ctx = settings.max_ctx_concise
        char_budget = settings.char_budget_concise
        candidate_cap = settings.candidate_cap_concise
        instructions = (
            "Answer succinctly (3–6 sentences). Use [cite:i] tags for evidence."
        )
        sys_tail = "Be concise."
    elif length == "exhaustive":
        k_retrieve = settings.retrieve_k_exhaustive
        max_ctx = settings.max_ctx_exhaustive
        char_budget = settings.char_budget_exhaustive
        candidate_cap = settings.candidate_cap_exhaustive
        instructions = (
            "Write a comprehensive, well-structured answer (3–6 paragraphs). "
            "Synthesize across sources and include key details. Use [cite:i] tags for evidence."
        )
        sys_tail = "Favor completeness and clarity over brevity."
    else:
        # detailed (default)
        k_retrieve = settings.retrieve_k_detailed
        max_ctx = settings.max_ctx_detailed
        char_budget = settings.char_budget_detailed
        candidate_cap = settings.candidate_cap_detailed
        instructions = (
            "Write a thorough, well-structured answer (2–4 short paragraphs). "
            "Be specific and cover key points from the context. Use [cite:i] tags for evidence."
        )
        sys_tail = "Favor completeness and clarity over brevity."

    async def event_stream() -> AsyncGenerator[bytes, None]:
        # Heartbeats: we'll emit based on a timer instead of blocking awaits
        import time
        hb_interval = max(1.0, settings.sse_heartbeat_ms / 1000.0)
        last_hb = time.monotonic()

        # Stage: retrieve
        yield sse_event("stage", {"name": "retrieve"}).encode("utf-8")
        # Copy config to local variables and apply per-request overrides if provided
        local_k = int(k_retrieve)
        local_max_ctx = int(max_ctx)
        local_char_budget = int(char_budget)
        local_candidate_cap = int(candidate_cap)
        if isinstance(req.retrieve_k, int) and req.retrieve_k > 0:
            local_k = int(req.retrieve_k)
        if isinstance(req.max_ctx, int) and req.max_ctx > 0:
            local_max_ctx = int(req.max_ctx)
        if isinstance(req.char_budget, int) and req.char_budget > 0:
            local_char_budget = int(req.char_budget)
        if isinstance(req.candidate_cap, int) and req.candidate_cap > 0:
            local_candidate_cap = int(req.candidate_cap)

        hits = retriever.retrieve(req.question, k=local_k, filters=(req.filters or {}))
        yield sse_event(
            "retrieval_hits",
            {
                "k": len(hits),
                "hits": [
                    {"chunk_id": h.id, "score": h.score} for h in hits
                ],
            },
        ).encode("utf-8")

        # Stage: answer — prefer OpenAI streaming if configured; otherwise local summarizer
        yield sse_event("stage", {"name": "answer"}).encode("utf-8")

        import re
        import textwrap
        import html

        # Helper: robust citation tag extraction from model output
        def extract_citations_from_text(text: str) -> list[Citation]:
            # Accept formats like [cite:2], [cite: 2], [cite:CHUNK_ID 2], [cite:id=abc123]
            cited: list[Citation] = []
            seen_ids: set[str] = set()
            by_id = {h.id: h for h in hits}
            for m in re.finditer(r"\[cite:([^\]]+)\]", text):
                raw = m.group(1).strip()
                # 1) Prefer numeric index if present
                num_m = re.search(r"(\d+)", raw)
                h = None
                if num_m:
                    try:
                        idx = int(num_m.group(1))
                        if 0 <= idx < len(hits):
                            h = hits[idx]
                    except Exception:
                        h = None
                # 2) Else, try explicit id=VALUE or any token matching a known chunk id
                if h is None:
                    id_m = re.search(r"id\s*[=:]\s*([^\s,;]+)", raw, flags=re.IGNORECASE)
                    cand = id_m.group(1) if id_m else None
                    if not cand:
                        # try tokens directly
                        for tok in re.split(r"[\s,;]+", raw):
                            if tok in by_id:
                                cand = tok
                                break
                    if cand and cand in by_id:
                        h = by_id[cand]
                if h and h.id not in seen_ids:
                    seen_ids.add(h.id)
                    cited.append(
                        Citation(
                            paper_id=h.paper_id,
                            chunk_id=h.id,
                            pages=[(h.page_start or 1)],
                            spans=[],
                        )
                    )
            return cited

        used_openai = False
        used_local = False
        answer_text = ""
        citations: list[Citation] = []
        generation_flow: list[dict[str, str]] = []

        def short_exc(exc: Exception) -> str:
            text = str(exc)
            return text if len(text) <= 200 else text[:197] + "..."

        generator_mode = (req.generator or settings.generation_mode or "auto").strip().lower()
        if generator_mode not in {"auto", "baml", "openai", "local"}:
            generator_mode = "auto"

        allow_baml = settings.use_baml and generator_mode in {"auto", "baml"}
        allow_openai = generator_mode in {"auto", "baml", "openai"}
        allow_local = generator_mode in {"auto", "baml", "openai", "local"}

        if generator_mode == "local":
            allow_openai = False

        # Prepare question embedding for checks and local summarizer
        q = req.question.strip()
        q_vec = embedder.embed_one(q)

        # Helper: select relevant sentences from hits
        def split_sentences(text: str) -> list[str]:
            parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
            return [p.strip() for p in parts if p.strip()]

        boiler_pat = re.compile(r"(privacy policy|terms of service|back to blog|back to all posts|subscribe|resources|discord|twitter|linkedin|youtube|github|docs)", re.I)

        def select_relevant_sentences(hits_local: list) -> list[tuple[str,int,float]]:
            sent_items: list[tuple[str, int]] = []
            for i, h in enumerate(hits_local):
                for s in split_sentences(h.text)[:16]:
                    if not s or boiler_pat.search(s):
                        continue
                    sent_items.append((s, i))
            if not sent_items:
                return []
            sent_vecs = embedder.embed_many([s for s, _ in sent_items])
            scored: list[tuple[str,int,float]] = []
            for (s, idx), s_vec in zip(sent_items, sent_vecs):
                score = float((q_vec * s_vec).sum())
                scored.append((s, idx, score))
            # keep top by score with mild threshold
            scored.sort(key=lambda x: x[2], reverse=True)
            return scored

        rel_scored = select_relevant_sentences(hits)
        # Compose a focused context from top sentences across hits
        top_ctx: list[str] = []
        max_sentences = min(40, local_max_ctx * 4)
        by_hit_count: dict[int, int] = {}
        bullet_prefix = re.compile(r"^[\s\-•\*\u2022]+")
        for s, idx, score in rel_scored:
            if len(top_ctx) >= max_sentences:
                break
            # limit per-hit sentences to avoid domination
            if by_hit_count.get(idx, 0) >= 3:
                continue
            clean_s = bullet_prefix.sub("", s).strip()
            if clean_s:
                clean_s = re.sub(r"\s+", " ", clean_s)
            else:
                clean_s = re.sub(r"\s+", " ", s).strip()
            top_ctx.append(f"[{idx}] {clean_s}")
            by_hit_count[idx] = by_hit_count.get(idx, 0) + 1

        # Optionally send focused context to client
        if req.show_context:
            try:
                yield sse_event("context", {"lines": top_ctx}).encode("utf-8")
            except Exception:
                pass

        # Try OpenAI if available/configured
        used_baml = False
        if allow_baml:
            baml_record: dict[str, str] = {"stage": "baml", "status": "attempt"}
            generation_flow.append(baml_record)
            try:
                # Optional BAML client usage if available
                from baml_client.async_client import b  # type: ignore

                def_mode = bool(req.definition_mode) or bool(re.search(r"^\s*what\s+is\b", q, flags=re.I)) or bool(re.search(r"\bdefine\b", q, flags=re.I))
                prompt = {
                    "question": q,
                    "context_lines": top_ctx or [],
                    "tone": "neutral",
                    "avoid": [
                        "exaggeration", "marketing language", "superlatives", "all-caps",
                        "calls to action", "subscription prompts", "social links"
                    ],
                    "mode": "definition" if def_mode else "general",
                }
                # Prefer a function if present; fall back to a generic one
                if hasattr(b, "ContextAnswerV1"):
                    resp = await b.ContextAnswerV1(prompt=prompt)
                    answer_text = str(getattr(resp, "text", "") or "")
                elif hasattr(b, "DefinitionAnswerV1") and def_mode:
                    resp = await b.DefinitionAnswerV1(prompt=prompt)
                    answer_text = str(getattr(resp, "text", "") or "")
                else:
                    # Generic chat-like method
                    ctx = "\n".join(top_ctx or [])
                    resp = await b.Chat(prompt=f"Q: {q}\n\nContext:\n{ctx}")
                    answer_text = str(resp or "")
                used_baml = True
                baml_record["status"] = "success"
            except Exception as exc:
                used_baml = False
                baml_record["status"] = "error"
                baml_record["detail"] = short_exc(exc)
        else:
            detail = "disabled"
            if not settings.use_baml:
                detail = "disabled_setting"
            elif generator_mode not in {"auto", "baml"}:
                detail = f"disabled_by_mode:{generator_mode}"
            generation_flow.append({"stage": "baml", "status": "skipped", "detail": detail})

        if not allow_openai:
            generation_flow.append({
                "stage": "openai",
                "status": "skipped",
                "detail": f"disabled_by_mode:{generator_mode}",
            })
        elif used_baml:
            generation_flow.append({
                "stage": "openai",
                "status": "skipped",
                "detail": "BAML succeeded; skipping OpenAI generation",
            })
        elif settings.llm_provider not in ("auto", "openai"):
            generation_flow.append({
                "stage": "openai",
                "status": "skipped",
                "detail": f"llm_provider={settings.llm_provider}",
            })
        elif not settings.openai_api_key:
            generation_flow.append({
                "stage": "openai",
                "status": "skipped",
                "detail": "missing_api_key",
            })
        else:
            openai_record: dict[str, str] = {"stage": "openai", "status": "attempt"}
            generation_flow.append(openai_record)
            try:
                from openai import AsyncOpenAI

                client = AsyncOpenAI(api_key=settings.openai_api_key)

                # Build focused context: prefer relevant sentences; fallback to chunk snippets if empty
                if top_ctx:
                    context = "\n".join(top_ctx)
                else:
                    def fmt_chunk(i, h):
                        snippet = (h.text or "").strip().replace("\n", " ")
                        snippet = textwrap.shorten(snippet, width=400, placeholder="…")
                        page = h.page_start or 1
                        return f"[{i}] id={h.id} paper={h.paper_id} page={page}: {snippet}"
                    ctx_lines = [fmt_chunk(i, h) for i, h in enumerate(hits[:local_max_ctx])]
                    context = "\n".join(ctx_lines)

                # Optionally tighten instructions for definition mode
                def_mode = bool(req.definition_mode)
                # Lightweight auto-detect: if question starts with "what is" or contains "define"
                if not def_mode and re.search(r"^\s*what\s+is\b", q, flags=re.I) or re.search(r"\bdefine\b", q, flags=re.I):
                    def_mode = True

                sys_msg = (
                    "You are a careful scientific assistant. Answer ONLY using the provided context lines. "
                    "The context lines are question-relevant sentences extracted from source documents and each begins with [i]. "
                    "Ignore any site navigation or boilerplate (e.g., 'Back to Blog', social links). "
                    "When you use a specific context line, append a citation tag [cite:i] at the end of that sentence. "
                    + ("Keep it concise and definitional (2–4 sentences). " if def_mode else "Do not copy unrelated text or list UI elements. ")
                    + "Use a neutral, matter-of-fact tone; avoid marketing or hype; no all-caps or exclamation. "
                    + "If insufficient evidence, say so. "
                    f"{sys_tail}"
                )
                user_msg = (
                    f"Question: {q}\n\nContext (each line starts with [i] showing its index):\n{context}\n\n"
                    f"Instructions: {instructions}"
                )

                temperature = (
                    float(req.openai_temperature)
                    if req.openai_temperature is not None
                    else settings.openai_temperature
                )
                stream = await client.chat.completions.create(
                    model=settings.openai_model,
                    messages=[
                        {"role": "system", "content": sys_msg},
                        {"role": "user", "content": user_msg},
                    ],
                    temperature=temperature,
                    stream=True,
                )

                buf: list[str] = []
                async for ev in stream:
                    if not ev.choices:
                        continue
                    delta = ev.choices[0].delta
                    if not delta:
                        continue
                    t = delta.content or ""
                    if t:
                        buf.append(t)
                        yield sse_event("token", t).encode("utf-8")
                        now = time.monotonic()
                        if now - last_hb >= hb_interval:
                            last_hb = now
                            yield sse_heartbeat().encode("utf-8")

                answer_text = "".join(buf).strip()

                # Extract citations from the model text
                citations = extract_citations_from_text(answer_text)

                used_openai = True
                openai_record["status"] = "success"
            except Exception as exc:
                used_openai = False
                openai_record["status"] = "error"
                openai_record["detail"] = short_exc(exc)

        # If not using OpenAI or BAML, run local summarizer
        if not allow_local:
            generation_flow.append({
                "stage": "local",
                "status": "skipped",
                "detail": f"disabled_by_mode:{generator_mode}",
            })
        elif used_openai or used_baml:
            generation_flow.append({
                "stage": "local",
                "status": "skipped",
                "detail": "Upstream generator succeeded",
            })
        else:
            local_record: dict[str, str] = {"stage": "local", "status": "attempt"}
            generation_flow.append(local_record)
            try:
                # Use relevant sentences already scored above
                candidate_sentences: list[tuple[float, str, int]] = [
                    (sc, s, idx) for (s, idx, sc) in rel_scored
                ]

                # Select top sentences within configured budget
                candidate_sentences.sort(key=lambda x: x[0], reverse=True)
                summary_sentences: list[tuple[str, int]] = []
                total = 0
                for score, s, idx in candidate_sentences[:local_candidate_cap]:
                    if boiler_pat.search(s):
                        continue
                    if s in [ss for ss, _ in summary_sentences]:
                        continue
                    if total + len(s) > local_char_budget and summary_sentences:
                        break
                    summary_sentences.append((s, idx))
                    total += len(s) + 1

                if not summary_sentences:
                    top_text = (hits[0].text if hits else "No context available.").strip()
                    summary_sentences = [(top_text[:600], 0)]

                answer_text = " ".join(s for s, _ in summary_sentences)

                # Stream tokens to UI
                for token in re.findall(r"\S+\s*", answer_text):
                    yield sse_event("token", token).encode("utf-8")
                    now = time.monotonic()
                    if now - last_hb >= hb_interval:
                        last_hb = now
                        yield sse_heartbeat().encode("utf-8")

                # Build citations from included sentences' chunks
                cit_by_chunk: dict[str, Citation] = {}
                for _, idx in summary_sentences:
                    if idx < 0 or idx >= len(hits):
                        continue
                    h = hits[idx]
                    key = h.id
                    if key not in cit_by_chunk:
                        cit_by_chunk[key] = Citation(
                            paper_id=h.paper_id,
                            chunk_id=h.id,
                            pages=[(h.page_start or 1)],
                            spans=[],
                        )
                citations = list(cit_by_chunk.values())
                used_local = True
                local_record["status"] = "success"
            except Exception as exc:
                local_record["status"] = "error"
                local_record["detail"] = short_exc(exc)
                answer_text = ""

        # Confidence: blend of retrieval score and Q/A similarity
        # Retrieval scores may be None in fallbacks
        best_hit_score = max([h.score or 0.0 for h in hits]) if hits else 0.0
        a_vec = embedder.embed_one(answer_text) if answer_text else q_vec
        qa_sim = float((q_vec * a_vec).sum()) if answer_text else 0.0
        # Normalize to [0,1] from cosine [-1,1]
        qa_sim01 = (qa_sim + 1.0) / 2.0
        confidence = max(0.0, min(1.0, 0.6 * qa_sim01 + 0.4 * max(0.0, min(1.0, best_hit_score or 0.0))))

        # Optional LLM-based tone normalization (preferred over regex phrase dropping)
        if (settings.llm_provider in ("auto", "openai")) and settings.openai_api_key and answer_text:
            try:
                from openai import AsyncOpenAI
                client = AsyncOpenAI(api_key=settings.openai_api_key)
                tone_sys = (
                    "You are a tone normalizer. Rewrite the assistant's answer to be neutral, factual, and concise. "
                    "Preserve ALL technical content and the exact placement of [cite:i] tags. "
                    "Do NOT add new facts or citations, do NOT remove citations, do NOT include calls to action or marketing language. "
                    "Avoid hype, exclamations, and ALL-CAPS (except common acronyms like AI/LLM/SLM). "
                    "Output only the rewritten answer text."
                )
                tone_user = answer_text
                resp = await client.chat.completions.create(
                    model=settings.openai_model,
                    messages=[
                        {"role": "system", "content": tone_sys},
                        {"role": "user", "content": tone_user},
                    ],
                    temperature=0.0,
                )
                if resp and resp.choices and resp.choices[0].message and resp.choices[0].message.content:
                    answer_text = resp.choices[0].message.content.strip()
            except Exception:
                pass

        # Optional second-pass grounding rewrite using only mapped context lines
        if (settings.llm_provider in ("auto", "openai")) and settings.openai_api_key and answer_text and top_ctx:
            try:
                from openai import AsyncOpenAI
                client = AsyncOpenAI(api_key=settings.openai_api_key)
                ground_sys = (
                    "You are a grounding verifier. Rewrite the answer using ONLY the provided context lines (each prefixed with [i]). "
                    "Remove any claims not directly supported by those lines. Keep a neutral, factual tone. "
                    "Preserve [cite:i] tags where appropriate and add them if a sentence uses a specific line. "
                    "Do NOT invent new details; if coverage is insufficient, say so. Output only the rewritten answer."
                )
                ground_user = (
                    "Context lines:\n" + "\n".join(top_ctx) + "\n\n" +
                    "Draft answer:\n" + answer_text
                )
                resp = await client.chat.completions.create(
                    model=settings.openai_model,
                    messages=[
                        {"role": "system", "content": ground_sys},
                        {"role": "user", "content": ground_user},
                    ],
                    temperature=0.0,
                )
                if resp and resp.choices and resp.choices[0].message and resp.choices[0].message.content:
                    answer_text = resp.choices[0].message.content.strip()
            except Exception:
                pass

        # Ensure inline citations exist; re-extract after normalization/grounding
        def normalize_inline_citations(text: str) -> str:
            if not text:
                return text
            def repl_legacy(match: re.Match[str]) -> str:
                try:
                    idx = int(match.group(2))
                except Exception:
                    return match.group(0)
                if 0 <= idx < len(hits):
                    return f"[cite:{idx}]"
                return match.group(0)
            text = re.sub(r"\[(\d+):cite:(\d+)\]", repl_legacy, text)
            def repl(match: re.Match[str]) -> str:
                try:
                    idx = int(match.group(1))
                except Exception:
                    return match.group(0)
                if 0 <= idx < len(hits):
                    return f"[cite:{idx}]"
                return match.group(0)
            return re.sub(r"\[(\d+)\]", repl, text)

        answer_text = normalize_inline_citations(answer_text)
        citations = extract_citations_from_text(answer_text)
        if not citations and hits:
            # Auto-attach citations by aligning answer sentences to focused context lines
            try:
                # Build context map: list of (idx, line, emb)
                ctx_items: list[tuple[int, str]] = []
                for ln in top_ctx:
                    m = re.match(r"^\[(\d+)\]\s*(.*)$", ln)
                    if not m:
                        continue
                    idx = int(m.group(1))
                    txt = m.group(2).strip()
                    if not txt:
                        continue
                    ctx_items.append((idx, txt))
                if ctx_items:
                    ctx_vecs = embedder.embed_many([t for _, t in ctx_items])
                    # Split answer into sentences and align
                    ans_sents = [s for s in re.split(r"(?<=[.!?])\s+", answer_text.strip()) if s.strip()]
                    new_sents: list[str] = []
                    auto_cites: list[Citation] = []
                    for s in ans_sents:
                        vec = embedder.embed_one(s)
                        # best match
                        best_i = -1
                        best_sim = -1.0
                        for j, (ctx, (idx, _)) in enumerate(zip(ctx_vecs, ctx_items)):
                            sim = float((vec * ctx).sum())
                            if sim > best_sim:
                                best_sim = sim
                                best_i = idx
                        # threshold to attach
                        if best_i >= 0 and best_sim >= 0.25:
                            new_sents.append(s + f" [cite:{best_i}]")
                            # add citation record if exists
                            try:
                                h = hits[best_i]
                                auto_cites.append(Citation(paper_id=h.paper_id, chunk_id=h.id, pages=[(h.page_start or 1)], spans=[]))
                            except Exception:
                                pass
                        else:
                            new_sents.append(s)
                    answer_text = " ".join(new_sents).strip()
                    # de-dup citations
                    seen_ids = set()
                    citations = []
                    for c in auto_cites:
                        if c.chunk_id in seen_ids:
                            continue
                        seen_ids.add(c.chunk_id)
                        citations.append(c)
            except Exception:
                pass

        # Acceptance checks
        raw_citation_tags_present = "[cite:" in (answer_text or "")
        # - format: trivial success if non-empty
        fmt_status = "succeeded" if answer_text.strip() else "failed"
        # - has_citations: at least one citation
        cite_status = "succeeded" if citations else "failed"
        # - semantic_match: QA similarity above threshold
        semantic_threshold = 0.25  # conservative default for MiniLM-scale embeddings
        sem_status = "succeeded" if qa_sim > semantic_threshold else "failed"
        # - numeric_consistency: numbers in answer should appear in some context sentence
        nums = re.findall(r"(?<!\w)(?:\d+[.,]?\d*|\d*\.\d+)(?!\w)", answer_text)
        context_text = "\n".join(h.text for h in hits)
        if nums:
            num_ok = all(n in context_text for n in nums)
            num_status = "succeeded" if num_ok else "failed"
        else:
            num_status = "pending"

        if not citations:
            if not answer_text.strip():
                citation_reason = "Answer text is empty; no citations produced."
            elif not raw_citation_tags_present:
                citation_reason = "Answer text does not contain [cite:i] tags; unable to cite evidence."
            else:
                citation_reason = "Citations could not be aligned with retrieved context."
            generation_flow.append({
                "stage": "citations",
                "status": "error",
                "detail": citation_reason,
            })

        if used_baml:
            caveats_list = ["Model-generated via BAML; grounded in provided context when cited."]
        elif used_openai:
            caveats_list = ["Model-generated via OpenAI; grounded in provided context when cited."]
        elif used_local:
            caveats_list = ["Locally summarized from retrieved chunks; no generative LLM used."]
        else:
            caveats_list = ["Answer generation failed; please retry."]

        answer = Answer(
            text=answer_text,
            citations=citations,
            confidence=float(confidence),
            checks=AnswerChecks(
                format=fmt_status,
                has_citations=cite_status,
                semantic_match=sem_status,
                numeric_consistency=num_status,
            ),
            caveats=caveats_list,
            generation_flow=[GenerationAttempt(**step) for step in generation_flow],
        )

        # Stage: validate — emit check summary
        yield sse_event("stage", {"name": "validate"}).encode("utf-8")
        validation_ok = (
            answer.checks.format == "succeeded"
            and answer.checks.has_citations == "succeeded"
            and answer.checks.semantic_match in ("succeeded",)
        )
        yield sse_event(
            "validation",
            {
                "ok": bool(validation_ok),
                "checks": answer.checks.model_dump(),
                "reasons": [] if validation_ok else [
                    r for r, ok in [
                        ("format", answer.checks.format == "succeeded"),
                        ("has_citations", answer.checks.has_citations == "succeeded"),
                        ("semantic_match", answer.checks.semantic_match == "succeeded"),
                        ("numeric_consistency", answer.checks.numeric_consistency == "succeeded"),
                    ] if not ok
                ],
            },
        ).encode("utf-8")

        # Final
        yield sse_event("final", answer.model_dump()).encode("utf-8")

    return StreamingResponse(event_stream(), media_type="text/event-stream")
