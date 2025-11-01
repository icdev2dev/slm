## AI Advisor — Local-First RAG (Backend + Svelte Frontend)

This repo contains a Python backend (FastAPI) and a Svelte (Vite) frontend for a local-first, citation-grounded advisor for AI papers and topics.

See `AI_Advisor_Writeup.md` for the design. See `docs/when-on-faster-network.md` for installing CPU-only embeddings on a fast network.

## Prerequisites
- Python 3.10+
- uv (Python package manager)
- Node.js 18+ and npm

## First-Time Setup
```
# Install backend deps (CPU-only, light)
uv sync

# Install frontend deps
cd frontend && npm install && cd -

# Create data dirs
mkdir -p data/lancedb data/papers
```

## Run the Backend
```
# From repo root
export API_HOST=127.0.0.1
export API_PORT=8000
export FRONTEND_ORIGIN=http://localhost:5173
# BAML is enabled by default; set BAML_USE=0 to fall back to the legacy OpenAI prompts.
uv run uvicorn app.main:app --reload --host "$API_HOST" --port "$API_PORT"
```

- Health: `http://localhost:8000/api/health`
- Papers list: `http://localhost:8000/api/papers`
- Reindex all: `curl -X POST http://localhost:8000/api/reindex`

## Run the Frontend
```
cd frontend
# If backend runs on a non-default location, set VITE_API_BASE
# export VITE_API_BASE=http://localhost:8000
npm run dev
```

Open `http://localhost:5173`.

- Ask: ask questions, with optional topic filter, streaming responses.
- Library: manage your corpus (view items, edit topics, bulk actions, per-item reindex).
- Upload: upload files or ingest links, with primary/secondary topics.
- Topics: inspect topic profiles (articles, chunks, keywords, cousins), rebuild profiles.
- Settings: system info, reindex, appearance, answer preferences, and a Topics editor (hierarchy).

## Optional: CPU Embeddings (later)
When you have a faster network, install CPU-only embeddings and reindex:
- Follow `docs/when-on-faster-network.md`.
- Then hit `POST /api/reindex` or the “Reindex all” button.

## Notes
- Without embeddings installed, the backend uses a deterministic fallback vector; it’s fine for wiring and demos, not for quality.
- LanceDB data lives under `./data/lancedb`.
- PDFs live under `./data/papers/<paper_id>/source.pdf`.
- BAML templates live under `baml_src/`; regenerate the runtime client with `baml-cli generate --src baml_src --client-dir baml_client` whenever you edit them.
- Control the answer generator with `ASK_GENERATION_MODE` (`auto`, `baml`, `openai`, `local`) or per-request from the Ask tab’s Generator dropdown.

## Topics & Profiles
- Topic hierarchy API: `GET /api/topics`, `POST /api/topics/save`.
- Paper topics: `GET/POST /api/papers/{paper_id}/topics` (supports `{ primary, secondary[] }` or legacy `{ topics: [] }`).
- Auto-tag: `POST /api/papers/{paper_id}/autotag`.
- Reindex: `POST /api/reindex` (all) or `POST /api/papers/{paper_id}/reindex` (one).
- Profiles: `POST /api/topics/rebuild_profiles`, `GET /api/topics/profiles`.
- Retrieval filter: pass `{ filters: { topics_any: ["AI/Language Models"] } }` to `POST /api/retrieve` or `POST /api/ask`.

## What's New
- Renamed to AI Advisor; generalized beyond SLMs to hierarchical AI topics.
- Topics are multi-label with optional primary; assign at upload or via Library.
- Topic profiles: per-topic vectors, articles/chunks counts, TF‑IDF keywords, cousins.
- Topic-aware retrieval: optional boost toward selected topic’s profile.
- New UI tabs: Library (manage corpus) and Topics (inspect profiles); removed Corpus tab.
- Upload now accepts primary + additional topics; Library adds bulk actions (set primary, suggest, reindex).
- Settings split into System and Topics subtabs; includes a simple topic hierarchy editor.
- New endpoints: per-paper reindex, topics save/rebuild_profiles, paper autotag, migration for SLMs.

## Topics (Hierarchy)
- A topic tree is exposed via `GET /api/topics` and defaults to a simple hierarchy (AI/Language Models/SLMs, etc.).
- Assign topics to a paper: `POST /api/papers/{paper_id}/topics` with body `{ "topics": ["AI/Language Models/SLMs", "AI/Agents"] }`.
- After assigning topics, reindex to propagate into LanceDB: `POST /api/reindex`.
- Retrieval and Ask support topic filtering via `filters`, e.g. `{"topics_any": ["AI/Language Models"]}` to match any descendant.
- Auto-tag a single paper based on its content: `POST /api/papers/{paper_id}/autotag` then reindex.
- One-shot migration helper (SLMs): `POST /api/migrate/slms_to_topics` tags likely SLM items as `AI/Language Models/SLMs`; reindex afterwards.

## Topic Profiles (self-aware topics)
- Build/update topic profiles from the corpus: `POST /api/topics/rebuild_profiles`.
- Inspect profiles: `GET /api/topics/profiles` (counts, keywords, cousins; vectors included as lists).
- Auto-tagging and retrieval use profiles when available; otherwise fall back to heuristics.
