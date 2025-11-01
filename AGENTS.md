AI Advisor — Agents Guide and Conversation Log

Overview
- This repository hosts a local-first, citation-grounded “AI Advisor” consisting of a FastAPI backend and a Svelte (Vite) frontend.
- It began as an SLM-focused advisor and was generalized to support hierarchical topics across AI. Topics are multi‑label and now “self‑aware” via topic profiles (centroids, keywords, cousins).
- The UI features Ask, Library, Upload, Topics, and Settings tabs. The app title and HTML title use “AI Advisor”.

Key Architecture
- Backend: FastAPI, LanceDB for vector storage, local CPU embeddings via sentence-transformers, optional OpenAI for generation, SSE for streaming.
- Topics: Hierarchical taxonomy stored at ./data/topics.json with APIs to read/write, assign to papers, auto‑tag, and filter retrieval.
- Topic Profiles: Built from corpus chunks and hierarchy; store per-topic vector, counts (articles/chunks), keywords (TF‑IDF), and cousins.
- Frontend: Svelte + Vite. UI for uploading documents/links, managing papers and topics, asking questions with streaming, inspecting topics and system settings.

Current Tabs
- Ask: Ask questions with optional topic filter. Streams tokens via SSE. Retrieval includes topic‑aware boosts.
- Library: Manage corpus items (view, edit topics, bulk set primary, suggest topics, reindex selected or all).
- Upload: Upload files or ingest links, with primary + additional topics provided at upload time.
- Topics: Inspect per-topic Articles, Chunks, Keywords, Cousins; rebuild profiles.
- Settings: Now split into subtabs — System (health, reindex, appearance, preferences, status) and Topics (hierarchy editor as newline-separated paths; save and rebuild profiles).

APIs and Data Contracts
- Health: GET /api/health
- Papers:
  - GET /api/papers — list papers and status (+ optional topics)
  - POST /api/papers/upload — form fields: file, optional primary_topic, secondary_topics (comma-separated)
  - POST /api/papers/ingest_url — { url, primary_topic?, secondary_topics?[] }
  - GET /api/papers/{paper_id}/sources — list available sources and external link
  - GET /api/papers/{paper_id}/topics — returns topics array
  - POST /api/papers/{paper_id}/topics — accepts either { topics: [] } or { primary: string, secondary: [] }
  - POST /api/papers/{paper_id}/autotag — auto-tag from content (profiles first, fallback heuristics)
  - POST /api/papers/{paper_id}/reindex — reindex a single paper
  - DELETE endpoints for indices and content are provided
- Indexing:
  - POST /api/reindex — rebuild all
  - GET /api/reindex/status — progress and summary
- Retrieval and Q&A:
  - POST /api/retrieve — { question, k?, filters? } with topics: { topics_any: [path] }
  - POST /api/ask — { question, answer_length?, overrides?, filters? } streams SSE events (stage, token, final, etc.)
- Topics:
  - GET /api/topics — returns { root: TopicNode }
  - POST /api/topics/save — save { root: TopicNode } to ./data/topics.json
  - GET /api/topics/profiles — returns per-topic profiles (vector, papers, count, keywords, cousins)
  - POST /api/topics/rebuild_profiles — recompute profiles from index
- Migration:
  - POST /api/migrate/slms_to_topics — tag likely SLM items as AI/Language Models/SLMs

Topic Model
- topics.json supports legacy list form (first = primary) and structured form { primary, secondary[] }.
- In LanceDB, each chunk stores topics: [] for filtering and boosting.
- Retrieval boosts when a single topic filter is active by similarity to the topic profile vector.

Auto‑tagging
- Uses topic profiles if available: suggest_with_profiles(text, embedder) → top‑k paths above threshold.
- Falls back to keyword heuristics per topic if profiles are absent.
- Ingest auto‑tags when a paper has no topics yet.

Frontend Conventions and UX Decisions
- Main header title is “AI Advisor”; HTML <title> is also “AI Advisor”.
- Tabs are left-aligned full-width. Library panel is full width with scrollable table to prevent overflow.
- Removed the old “Corpus” tab; retrieval is accessible via Ask.
- Library shows primary topic as a stronger badge; additional topics as lighter badges.
- Library bulk actions: set primary, suggest topics, reindex selected, reindex all; topic filter and sorting are available.
- Settings subtabs are visually distinct with larger sub-tab buttons.

Developer Notes for Future Agents
- Respect the topic taxonomy stored at ./data/topics.json. Use provided APIs to read/write instead of hardcoding.
- When modifying ingest/retrieval, keep schema compatibility for topics in chunks and ensure reindex endpoints remain functional.
- Profiles are stored at ./data/topics_profile.json; rebuild after significant corpus changes.
- Avoid editing files in frontend/node_modules.
- Keep endpoints stable; update README and Topics UI if adding/removing APIs.

Selected Commands and Tips
- Run backend: uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
- Run frontend: cd frontend && npm install && npm run dev
- Bulk tag all papers with SLM primary via curl + jq (then reindex):
  API=http://localhost:8000; curl -s "$API/api/papers" | jq -r '.papers[].paper_id' | while read -r id; do curl -s -X POST -H 'Content-Type: application/json' -d '{"topics":["AI/Language Models/SLMs"]}' "$API/api/papers/$id/topics" >/dev/null; done; curl -s -X POST "$API/api/reindex"

Conversation Log (summary)
- Bootstrapped by reading Markdown files and understanding goals (local-first, citations, SLM‑focused initially).
- Extended to multi-topic hierarchy; added topic metadata to chunk schema and retrieval filters.
- Added backend endpoints for topics (get/save), paper topics (get/set/autotag), and profiles (rebuild/list). Added per-paper reindex.
- Implemented heuristic auto‑tagging; later enhanced with topic profiles from corpus and hierarchy.
- Frontend: Added topics UI in Upload, Library edit/suggest, Ask/Corpus filters; later split Upload vs Library; introduced Topics tab; styled and bulk actions; removed Corpus tab; left-aligned layout; improved Settings with subtabs and topic editor; increased sub-tab font.
- Renamed app title from SLM Advisor to AI Advisor in UI and HTML.

If you need the verbatim transcript, consult the project history or ask the operator; this file captures decisions and outcomes for future development.

