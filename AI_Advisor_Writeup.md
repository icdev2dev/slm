# AI Advisor — Vision-First RAG with Typed Contracts (BAML-Inspired)

## Purpose
- Build a local-first advisor on AI papers across a topic hierarchy (beyond just SLMs).
- Input is a curated set of files/links you provide; local-first processing and storage.
- Parse content, preserve page/citation anchors, index in LanceDB, and optionally capture entities/claims in Neo4j for comparative queries.
- Answer questions with grounded, citation-bearing responses using small models first; escalate only when acceptance checks fail.

## System Overview
- Parsing: Vision-first page rasterization + GPT‑4o/4o‑mini segmentation into structured JSON + Markdown; detail extraction for tables/figures/equations.
- Structuring: Normalize sections and chunk text with page/block anchors for citations.
- Indexing: Hybrid search with LanceDB (vector) and BM25; local reranker for precision.
- Topic Awareness: Multi-label topics with hierarchy, profiles (centroids/keywords/cousins) to guide tagging and retrieval.
- Knowledge Graph (optional): Neo4j nodes for Papers/Entities/Claims with evidence edges.
- Adviser: Retrieval‑augmented small model writes answers with citations, confidence, and caveats; acceptance checks enforce grounding.

## Architecture
- Frontend: Svelte (no SvelteKit), built with Vite. Consumes a Python backend over HTTP and SSE/WebSocket for streaming.
- Backend: Python (FastAPI recommended) exposing REST + SSE endpoints. Handles PDF ingestion, retrieval, answer generation, and acceptance checks.
- Storage: Local filesystem under `./data`, LanceDB at `./data/lancedb`, optional Neo4j via Docker.
- Streaming: Server-Sent Events (SSE) for progress tokens and stage updates; falls back to long-polling if SSE not available.

## Stack Choices
- Vision LLM: OpenAI GPT‑4o‑mini (fast) → GPT‑4o for hard pages (dense math/figures).
- Embeddings: Local CPU via sentence-transformers. Default: `sentence-transformers/all-MiniLM-L6-v2` (384d). Alternatives: `BAAI/bge-small-en-v1.5` (384d), `intfloat/e5-small-v2` (384d).
- Reranker: `bge-reranker-base` (local CPU ok for small k).
- Vector DB: LanceDB (embedded at `./data/lancedb`).
- Graph DB: Neo4j (local Docker, ports 7474/7687).
- Runtime: Python (async recommended). BAML-style typed contracts for clarity; codegen optional later.
- Frontend: Svelte + Vite (no SvelteKit). UI: minimal components or Tailwind (optional). Streaming via EventSource.

## Concrete BAML Patterns Observed (from dyna_py)

This section captures concrete, actionable BAML usage from the existing `dyna_py` branch so this project can adopt the patterns without direct dependency on that repo.

### Generated Client Layout
- Path in repo: `dyna_py/baml_client/` (generated; do not edit by hand).
- Key files:
  - `__init__.py` — exposes version pin and surface imports (`b`, `types`, `stream_types`, `config`, `reset_baml_env_vars`).
  - `async_client.py` — async client exposing typed functions on a handle `b`.
  - `sync_client.py` — sync client with equivalent functions; supports streaming via `on_tick`.
  - `types.py` — Pydantic models and enums for domain types.
  - `stream_types.py` — streaming-compatible types.
  - `parser.py`, `runtime.py`, `config.py`, `globals.py` — response parsing, runtime options, env config, globals.

### Version Pin & Compatibility
- `__version__ = "0.206.1"` is defined in `baml_client/__init__.py`.
- Import guard: `EnsureBamlPyImport(__version__)` enforces that the runtime package matches the generated client version. Upgrade guidance is embedded:
  - `pip install baml-py=={__version__}`
  - `uv add baml-py=={__version__}`

### Config via Environment
- `BAML_LOG`, `BAML_LOG_JSON_MODE`, `BAML_LOG_MAX_CHUNK_LENGTH` (see `config.py`).
- `reset_baml_env_vars()` exposed for resetting env-driven behavior during runs/tests.

### Usage Pattern (Async)
- Import the async handle:
  - `from baml_client.async_client import b`
- Import domain types as needed:
  - `from baml_client.types import StepFrameIn, StepFrameOut`
- Call typed functions on `b` (example from repo `joke_agent.py`):
  - `joke = await b.TellAJokeV2(in_arg=StepFrameIn(context=..., guidance=...))`
- The async client supports per-call options via `with_options(...)` and/or `baml_options`.

### Streaming Behavior
- If `on_tick` is present in `baml_options` or provided via `with_options(on_tick=...)`, generated clients stream intermediate events and then return a fully parsed, typed final result.
- Stream wrappers:
  - `BamlStream` (async) and `BamlSyncStream` (sync) expose `get_final_response()` and cast partial/final results to typed objects.

### Strong Typing
- Pydantic models (see `baml_client/types.py`) provide enums like `QuestionType`, `ImpactOption`, `ControlSignal`, `RegisteredWindow`, etc., and classes like `StepFrameIn`, `StepFrameOut` used in agent loops.

### Practical Takeaways
- Treat each model interaction as a typed function with a stable signature.
- Prefer async in cooperative runtimes; use `on_tick` to surface progress.
- Persist generator/runtime versions per step for auditability.

## Data Models (Typed, BAML-Friendly)
- Paper: `id`, `arxiv_id`, `version`, `title`, `authors[]`, `year`, `categories[]`, `license`, `checksum`.
- Section: `id`, `paper_id`, `title`, `level`, `page_start`, `page_end`, `path` (e.g., `1 Introduction > 1.1 Motivation`).
- Chunk: `id`, `paper_id`, `section_id`, `section_path`, `text`, `token_count`, `page_start`, `page_end`, `block_ids[]`, `citations[]` (anchors), `tags[]`.
- Entity: `id`, `type` {`Model`, `Technique`, `Task`, `Dataset`, `Metric`}, `name`, `aliases[]`.
- Claim: `id`, `paper_id`, `text`, `polarity` {`pro`, `anti`, `neutral`}, `metric?` (name, value, units), `evidence` {`chunk_id`, `spans[[start,end]]`}.
- Edge: `subj_entity_id` —[`uses`|`proposes`|`evaluates_on`|`improves_over`]→ `obj_entity_id`, `evidence` {`chunk_ids[]`, `pages[]`}.

LanceDB table `chunks` schema:
- `id` (str), `paper_id` (str), `section_path` (str), `page_start` (int), `page_end` (int), `text` (str), `citations` (list), `embedding` (vector), `year` (int), `tags` (list).

Neo4j graph:
- Nodes: `(:Paper {arxiv_id, title, year})`, `(:Entity {type, name, aliases})`, `(:Claim {text, confidence})`.
- Rels: `(:Paper)-[:CLAIMS {chunks, pages}]->(:Claim)`, `(:Claim)-[:USES|:PROPOSES|:EVALUATES_ON|:IMPROVES_OVER]->(:Entity)`.

## LLM Vision Parsing Workflow
1. Rasterize each PDF page to PNG at 250–300 DPI (e.g., PyMuPDF).
2. Pass 1 (Segmentation):
   - Input: page image
   - Output: JSON `blocks` + page-scoped Markdown
   - Block model fields:
     - `id`: `p{page}-b{n}`
     - `type`: `heading|paragraph|list|figure|table|equation`
     - `level`: 1..6 (headings only), else `null`
     - `text`: plain text (no inferred content)
     - `bbox`: optional `[x1, y1, x2, y2]`
     - `page`: int
3. Pass 2 (Detail Extraction for non-text blocks):
   - `table` → CSV/Markdown table
   - `figure` → caption + key findings strictly from visible text
   - `equation` → LaTeX if visible
4. Merge pages → normalize headings into sections; record section path per block.

Segmentation prompt (system):
> You are parsing a scientific PDF page. Return only JSON with an array `blocks` describing the textual layout and content. Include headings with levels, paragraphs, lists, figures, tables, and equations. Do not infer content not visible on the page.

User message (per page):
> Segment this page into `blocks`. Include `id`, `type`, `level?`, `text`, optional `bbox`, and `page`. Also return `markdown` that linearizes the page content faithfully with headings.

Use `response_format={"type":"json_object"}` and attach the page PNG as an image input.

ParsePage output schema:
```json
{
  "page": 3,
  "blocks": [
    { "id": "p3-b12", "type": "heading", "level": 2, "text": "Method", "bbox": [12,24,600,72], "page": 3 },
    { "id": "p3-b13", "type": "paragraph", "text": "We propose …", "page": 3 }
  ],
  "markdown": "## Method\nWe propose …"
}
```

## Chunking & Indexing
- Section-aware chunking to 700–1000 tokens with 10–15% overlap; retain `section_path`, `page_start/end`, `block_ids`, and `citations`.
- Embeddings: OpenAI `text-embedding-3-small` → LanceDB `chunks` table.
- Hybrid retrieval pipeline:
  - BM25/keyword prefilter → LanceDB vector search (k≈40) → rerank to top 6–10 with `bge-reranker-base`.
  - Faceted filters: year, entity presence, topic tags.

## Advisor / Q&A Contracts
- `ParseQuestion(question)` → `{ type: definitional|comparative|prescriptive|citation, filters?, targets? }`
- `RetrieveContext(question, filters?)` → `{ chunks[], entities?, claims? }`
- `AnswerWithCitations(question, context[])` → `Answer`
- `ValidateAnswer(answer, context)` → `{ ok: bool, reasons[] }`

Answer schema:
```json
{
  "text": "…",
  "citations": [
    { "paper_id": "arxiv:YYMM.NNNNNvX", "chunk_id": "c_…", "pages": [3,4], "spans": [[12,64]] }
  ],
  "confidence": 0.82,
  "checks": {
    "format": "succeeded",
    "has_citations": "succeeded",
    "semantic_match": "succeeded",
    "numeric_consistency": "succeeded"
  },
  "caveats": ["…"]
}
```

Adviser prompt (system):
> Answer concisely and only using the provided context. Include citations by listing paper_id and page numbers tied to specific quoted or paraphrased spans. If evidence is insufficient, say so and suggest follow-ups.

## Acceptance Checks & Fallback Policy
- Format: Answer JSON shape is valid.
- Citations: every citation maps to known `chunk_id` and page in store.
- Semantic: cosine similarity between answer and concatenated top contexts ≥ threshold.
- Numeric: unit/value consistency for metric-containing answers.
- Escalation: if checks fail, retry with larger context; then escalate GPT‑4o‑mini → GPT‑4o.

## Governance & Observability
- Per-stage record: function name, model/provider, model version, inputs (paths + hashes), outputs (hash/content), duration, cost.
- Version artifacts (page PNGs, prompts, JSON blocks) to allow deterministic re‑runs on model upgrades.
- Kill switches per stage (e.g., skip figure OCR if already transcribed; skip rerank when corpus is very small).
- Secrets via `.env`: `OPENAI_API_KEY`, `LANCEDB_DIR=./data/lancedb`, `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `EMBEDDER_MODEL_NAME=sentence-transformers/all-MiniLM-L6-v2`, `EMBEDDER_DEVICE=cpu`.
- Server config via `.env`: `API_HOST=127.0.0.1`, `API_PORT=8000`, `FRONTEND_ORIGIN=http://localhost:5173` (CORS), `SSE_HEARTBEAT_MS=15000`.

## Local Setup
- LanceDB: embedded, no server. Directory `./data/lancedb`.
- Neo4j (Docker):
  ```bash
  docker run -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/password neo4j:5-community
  ```
- Data layout:
  - `data/papers/<arxiv_id>/paper.json`
  - `data/papers/<arxiv_id>/blocks_page_XXX.json`
  - `data/papers/<arxiv_id>/sections.json`
  - `data/papers/<arxiv_id>/chunks.parquet`
  - `data/lancedb/`

- Python env (uv):
  ```bash
  # initialize (creates pyproject.toml)
  uv init .
  # add core backend deps
  uv add fastapi uvicorn[standard] pydantic lancedb numpy scipy sentence-transformers sse-starlette
  # optional extras
  uv add --optional neo4j rank-bm25 rapidfuzz datasets pandas pillow
  ```

- Backend (run):
  ```bash
  # once app exists at app/main.py with FastAPI instance "app"
  uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
  ```

- Frontend (Svelte + Vite) quickstart:
  ```bash
  npm create vite@latest frontend -- --template svelte
  cd frontend && npm install && npm run dev
  ```

## API Surface (Backend)
- POST `/api/papers/upload` — multipart PDF upload → returns `paper_id`; kicks off parse.
- GET `/api/papers` — list papers and parse/index status.
- GET `/api/papers/{paper_id}` — metadata, sections, pages available.
- POST `/api/reindex` — rebuild LanceDB from `data/papers/*`.
- POST `/api/retrieve` — `{ question, filters? }` → `{ chunks[], entities?, claims? }`.
- POST `/api/ask` — `{ question, filters? }` → streamed SSE events and final `Answer` JSON.
- GET `/api/ask/stream/{session_id}` — (optional) reconnect stream.
- GET `/api/health` — readiness/liveness and versions (embedder dim, LanceDB path, model pins).

### SSE Event Types (`/api/ask`)
- `stage` — `{ name: "retrieve"|"rerank"|"answer"|"validate" }`
- `retrieval_hits` — `{ k, hits: [{chunk_id, score}] }`
- `rerank_scores` — `{ reranked: [{chunk_id, score}] }`
- `token` — partial model output token(s) for UI streaming
- `candidate` — an intermediate structured answer candidate
- `validation` — `{ ok, checks, reasons? }`
- `final` — the final `Answer` object (matches schema in this doc)

## Frontend Features
- Upload PDFs; show per-paper parse status and errors.
- Corpus browser: search chunks by keyword; view citations and page previews.
- Ask view: question input, filters (year, category, paper set), streaming answer with live tokens, citations list with page jumps.
- Inspect mode: click a citation to open the page and highlight spans.
- Settings: choose embedder model (local), thresholds (semantic, numeric), and toggle Neo4j extraction.

## CORS and Streaming
- Enable CORS on the backend for `FRONTEND_ORIGIN`.
- Use SSE via `EventSource` in Svelte; keep heartbeats to prevent proxies from closing idle connections.
- Fallback to polling if SSE unsupported.

## MVP Milestones
1. Parse provided PDFs → generate `blocks`, `sections`, `chunks` with citations → embed into LanceDB.
2. Implement hybrid retrieval + rerank; build `RetrieveContext`.
3. Implement `AnswerWithCitations` + `ValidateAnswer` with acceptance checks and retry/escalate policy.
4. (Optional early) Add Neo4j entity/claim extraction for comparative queries.

## Example BAML Usage References (from dyna_py)
- Imports:
  - `from baml_client.async_client import b`
  - `from baml_client.types import StepFrameIn, StepFrameOut`
- Async call:
  - `result = await b.SomeFunction(arg1=..., arg2=...)`
- Streaming:
  - `b.with_options(on_tick=lambda name, log: ...)` and/or pass `baml_options={"on_tick": handler}` to stream progress.
- Sync variant:
  - `from baml_client.sync_client import BamlSyncClient`
  - `BamlSyncClient(options).SomeFunction(...)`
- Version compatibility enforcement:
  - `EnsureBamlPyImport(__version__)` in `baml_client/__init__.py`; pin `baml-py==0.206.1` (or the generated version).
- Types and enums:
  - Pydantic models in `baml_client/types.py` including enums like `QuestionType`, `ImpactOption`, `ControlSignal`, `RegisteredWindow`.
- Parsers and stream wrappers:
  - `LlmResponseParser`, `LlmStreamParser`, `BamlStream`, `BamlSyncStream` for converting raw outputs into typed results.

## Next Steps
- Move this writeup into your new project repo.
- Implement typed schemas (Pydantic) and folder structure.
- Implement Page→Blocks (OpenAI Vision) and chunk builder.
- Set up LanceDB and a simple hybrid retrieval pipeline.
- Draft `AnswerWithCitations` and `ValidateAnswer` with acceptance checks and escalate policy.
<!-- File renamed to AI_Advisor_Writeup.md -->
