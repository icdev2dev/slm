## When You’re On a Faster Network

These steps install CPU‑only embeddings and rebuild your index.

### Install CPU‑only embeddings

Option A — uv pip (recommended)

```
# Install CPU‑only PyTorch (avoids CUDA downloads)
uv pip install --index-url https://download.pytorch.org/whl/cpu torch==2.4.1+cpu
# Install sentence-transformers
uv pip install sentence-transformers
```

Option B — pip

```
pip install --index-url https://download.pytorch.org/whl/cpu torch==2.4.1+cpu
pip install sentence-transformers
```

Notes
- No NVIDIA/CUDA packages are required.
- Backend already defaults to `EMBEDDER_DEVICE=cpu` and model `sentence-transformers/all-MiniLM-L6-v2`.
- After install, the backend automatically switches to real embeddings.

### Rebuild the LanceDB index

After installing embeddings, reindex to regenerate vectors for all PDFs:

```
curl -X POST http://localhost:8000/api/reindex
```

Or restart the backend and trigger via any HTTP client.

### Verify
- Health endpoint: `curl http://localhost:8000/api/health`
  - Check `embedder_model` and `embedder_device` are correct.
- Try retrieval: use the Corpus tab or

```
curl -s http://localhost:8000/api/retrieve \
  -H 'Content-Type: application/json' \
  -d '{"question": "What are the benefits of SLMs?", "k": 5}' | jq
```

If results look off, run reindex again after the install to refresh vectors.
