# AI Advisor BAML Programs

This directory contains the BAML source that powers the `/api/ask` endpoint. The
templates encapsulate the system guidance we currently hand-roll in Python and
let us evolve that logic in one place while keeping the generated Python client
up to date.

## Layout

- `clients.baml` – runtime client definitions and retry/fallback policies.
- `answers.baml` – the actual AI Advisor programs (`ContextAnswerV1` and
  `DefinitionAnswerV1`).

## Regenerating the Python Client

1. Install the BAML CLI if you have not already:

   ```bash
   uv tool install baml  # or: pip install baml
   ```

2. Generate the Python bindings:

   ```bash
   baml-cli generate --src baml_src --client-dir baml_client
   ```

   This recreates the `baml_client/` package at the repository root, which is
   what the FastAPI code imports (`from baml_client.async_client import b`).

3. Commit the updated `baml_src/` files **and** the regenerated
   `baml_client/` artifacts together so the DSL and the runtime stay in sync.

You will need valid API keys (`OPENAI_API_KEY`, and optionally
`ANTHROPIC_API_KEY`) in your environment for the generated client to function.
