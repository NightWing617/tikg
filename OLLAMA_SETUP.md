# Ollama Setup for TIKG

This guide covers installing Ollama on a Mac mini M4, selecting the right Gemma 4 model for your RAM configuration, and wiring everything into the TIKG pipeline.

---

## 1. Hardware Reference — Mac mini M4

| Configuration | Unified Memory | Recommended LLM | Embeddings |
|---------------|---------------|-----------------|------------|
| M4 base (16 GB) | 16 GB | `gemma4:e4b` | `nomic-embed-text:v1.5` |
| M4 base (24 GB) | 24 GB | `gemma4:26b` | `nomic-embed-text:v1.5` |
| M4 base (32 GB) | 32 GB | `gemma4:26b` | `nomic-embed-text:v1.5` |
| M4 Pro (24 GB) | 24 GB | `gemma4:26b` | `nomic-embed-text:v1.5` |
| M4 Pro (48 GB) | 48 GB | `gemma4:26b` or `gemma4:31b` | `nomic-embed-text:v1.5` |
| M4 Pro (64 GB) | 64 GB | `gemma4:31b` | `nomic-embed-text:v1.5` |

**Why these choices:**
- `gemma4:e4b` — Effective 4B (actually a larger MoE model with 4B active params). Fits comfortably inside 16 GB alongside macOS overhead (~4–5 GB) and the nomic embedding model (~500 MB).
- `gemma4:26b` — Google's flagship efficient model: 26B total parameters, ~4B active via Mixture of Experts. On Apple Silicon, the entire model lives in unified memory — the GPU accesses it directly. Excellent quality for extraction and synthesis. Requires ~12–14 GB model weight + OS + nomic ≈ 18–20 GB total; fits cleanly in 24 GB.
- `gemma4:31b` — Dense 31B model. Needs ~20–24 GB for weights alone. Only viable at 48 GB+.

**Ollama uses Apple Metal automatically** — no configuration needed. The GPU and CPU share the same unified memory pool, which is Ollama's primary advantage over discrete GPU machines for large models.

---

## 2. Install Ollama

```bash
# Option A — Homebrew (recommended)
brew install ollama

# Option B — Direct download
# Go to https://ollama.com/download/mac and install the .dmg
```

Verify the install:

```bash
ollama --version
# ollama version 0.x.x
```

---

## 3. Pull the Models

### Embeddings (required — always pull this)

```bash
ollama pull nomic-embed-text:v1.5
```

This is the embedding model wired into all TIKG agents. It produces 768-dimensional vectors and runs in ~500 MB of memory. It stays loaded between calls.

### LLM — choose one based on your RAM

**16 GB Mac mini M4:**

```bash
ollama pull gemma4:e2b    # ~7 GB — fast, lower quality
ollama pull gemma4:e4b    # ~10 GB — recommended for 16 GB
```

**24 GB or 32 GB Mac mini M4:**

```bash
ollama pull gemma4:26b    # ~15 GB — best quality-to-VRAM ratio
```

**48 GB+ Mac mini M4 Pro:**

```bash
ollama pull gemma4:26b    # Excellent
ollama pull gemma4:31b    # Maximum quality (~22 GB)
```

Check downloaded models:

```bash
ollama list
```

---

## 4. Start Ollama

```bash
# Run as a background server (listens on http://localhost:11434)
ollama serve
```

To start automatically at login:

```bash
# If installed via Homebrew
brew services start ollama
```

Test that it's working:

```bash
# Should return a JSON response
curl http://localhost:11434/api/tags

# Quick LLM sanity check
ollama run gemma4:e4b "Explain Reciprocal Rank Fusion in one sentence."

# Quick embedding sanity check
curl -s http://127.0.0.1:11434/api/embed \
  -d '{"model":"nomic-embed-text:v1.5","input":"search_document: test"}' \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print(f'Dimensions: {len(d[\"embeddings\"][0])}')"
# Expected: Dimensions: 768
```

---

## 5. Configure TIKG

Copy `.env.example` to `.env.development` and edit it:

```bash
cp .env.example .env.development
```

### Local-only setup (no Anthropic API needed)

**16 GB Mac mini M4 — edit `.env.development`:**

```env
PRIMARY_LLM_MODEL=gemma4:e4b
LIGHTWEIGHT_LLM_MODEL=gemma4:e2b
OLLAMA_HOST=http://127.0.0.1:11434
OLLAMA_EMBEDDING_MODEL=nomic-embed-text:v1.5
EMBEDDING_PROVIDER=ollama
MAX_FRAGMENTATION_CONCURRENCY=3
ENABLE_PROMPT_CACHING=false
```

**24 GB or 32 GB Mac mini M4 — edit `.env.development`:**

```env
PRIMARY_LLM_MODEL=gemma4:26b
LIGHTWEIGHT_LLM_MODEL=gemma4:e4b
OLLAMA_HOST=http://127.0.0.1:11434
OLLAMA_EMBEDDING_MODEL=nomic-embed-text:v1.5
EMBEDDING_PROVIDER=ollama
MAX_FRAGMENTATION_CONCURRENCY=5
ENABLE_PROMPT_CACHING=false
```

### Hybrid setup (Anthropic for LLM, Ollama for embeddings)

Keep the default `PRIMARY_LLM_MODEL=claude-sonnet-4-20250514` and just ensure Ollama runs for embeddings:

```env
ANTHROPIC_API_KEY=sk-ant-...
PRIMARY_LLM_MODEL=claude-sonnet-4-20250514
LIGHTWEIGHT_LLM_MODEL=claude-haiku-4-5-20251001
OLLAMA_HOST=http://127.0.0.1:11434
OLLAMA_EMBEDDING_MODEL=nomic-embed-text:v1.5
EMBEDDING_PROVIDER=ollama
ENABLE_PROMPT_CACHING=true
```

---

## 6. How TIKG Routes to Ollama

### Embeddings

`tools/ai/embedding_router.py` always routes embeddings through Ollama (`ollama_embedder.py`). It calls:

```
POST http://127.0.0.1:11434/api/embed
{"model": "nomic-embed-text:v1.5", "input": "search_document: <your text>"}
```

**CLINICAL fragments** are hardcoded to Ollama only — they can never be sent to any external API. This check is enforced in code, not config.

### LLM Calls

`tools/ai/llm_caller.py` uses the model name to route automatically:

| Model name starts with | Routed to |
|------------------------|-----------|
| `claude-` | Anthropic API |
| anything else (`gemma4:`, `llama3:`, etc.) | Ollama `/api/chat` |

Setting `PRIMARY_LLM_MODEL=gemma4:26b` in your `.env` is all that's needed — no code changes required.

---

## 7. Initialise and Ingest

```bash
# Initialise the database (run once)
tikg init

# Verify Ollama is reachable and embeddings work
python3 -c "
import asyncio
from tools.ai.ollama_embedder import generate_embeddings_ollama
vec = asyncio.run(generate_embeddings_ollama(['hello world']))
print(f'Embedding dims: {len(vec[0])}')  # Should print 768
"

# Ingest your first export
tikg ingest ~/Downloads/claude_conversations_export.json

# Query
tikg query "What have I learned about RAG pipelines?"
```

---

## 8. Performance Tuning

### Concurrency

Ollama processes one request at a time on a single GPU context. Unlike Anthropic's API, parallel fragmentation calls queue behind each other rather than running truly concurrently. Set concurrency to match your expectations:

```env
# Conservative — avoids memory pressure, good for 16 GB
MAX_FRAGMENTATION_CONCURRENCY=2

# Balanced — for 24–32 GB
MAX_FRAGMENTATION_CONCURRENCY=5
```

### Keep-alive

By default Ollama unloads a model after 5 minutes of inactivity. During a large ingest this can cause reload delays. You can extend it:

```bash
# Keep model loaded for 1 hour
OLLAMA_KEEP_ALIVE=1h ollama serve
```

Or set it per-request via the API (already handled inside `_call_ollama` when needed).

### nomic-embed-text memory

The embedding model occupies ~500 MB. During ingestion, TIKG calls it for every fragment. It stays loaded in Ollama as long as requests keep coming within the keep-alive window.

---

## 9. Troubleshooting

| Symptom | Likely cause | Fix |
|---------|-------------|-----|
| `ConnectionError: Ollama not reachable` | Ollama not running | `ollama serve` |
| `Embedding dims: 0` or `404` | Wrong model tag | `ollama pull nomic-embed-text:v1.5` |
| `ValueError: Expected 768-dim embedding, got 1024` | Switched to mxbai model | Set `OLLAMA_EMBEDDING_MODEL=nomic-embed-text:v1.5` |
| LLM response is empty string | Model OOM or crashed | Check `ollama ps`; try smaller model |
| Very slow fragmentation | LLM requests queueing | Reduce `MAX_FRAGMENTATION_CONCURRENCY` |
| `RuntimeError: Ollama API error 404` | Model not pulled | `ollama pull gemma4:e4b` |
| Ollama crashes mid-ingest | Unified memory pressure | Free RAM, close other apps, use smaller model |

Check which models are loaded:

```bash
ollama ps
```

Check Ollama logs:

```bash
# macOS — Ollama logs via Console.app or:
cat ~/.ollama/logs/server.log | tail -50
```

---

## 10. Model Quality Notes

Gemma 4 models support a 128K context window and native function calling. For TIKG's use cases:

- **Fragmentation** (`gemma4:26b`): Excellent. The structured JSON extraction task is where Gemma 4 shines — it follows the schema reliably without correction loops.
- **Metadata/classification** (`gemma4:e4b` as lightweight): Fast and accurate for domain/tag classification. Haiku-equivalent speed locally.
- **Synthesis** (`gemma4:26b`): Good. Citation-grounded responses are coherent. Slightly more verbose than Claude Sonnet but fully usable.
- **Relationship detection** (`gemma4:26b`): Works well for the pairwise similarity classification task.

If you notice quality degradation vs Claude Sonnet on extraction tasks, the correction loop in `FragmentationAgent` (up to 3 retries) will catch and fix most schema errors before the fallback kicks in.

---

Sources:
- [gemma4 — Ollama Library](https://ollama.com/library/gemma4)
- [gemma3n — Ollama Library](https://ollama.com/library/gemma3n)
- [Gemma 4 — Google DeepMind](https://deepmind.google/models/gemma/gemma-4/)
- [Run Gemma with Ollama — Google AI for Developers](https://ai.google.dev/gemma/docs/integrations/ollama)
- [Gemma 4 Hardware Requirements — Gemma4All](https://gemma4all.com/blog/gemma-4-hardware-requirements)
- [How to Get Gemma 4 26B Running on a Mac Mini with Ollama — DEV Community](https://dev.to/alanwest/how-to-get-gemma-4-26b-running-on-a-mac-mini-with-ollama-12hc)
- [Ollama on Mac: Apple Silicon M1-M4 Setup Guide (2026)](https://localaimaster.com/blog/mac-local-ai-setup)
- [nomic-embed-text — Ollama Library](https://ollama.com/library/nomic-embed-text)
- [Embedding models — Ollama Blog](https://ollama.com/blog/embedding-models)
- [Mac mini Technical Specifications — Apple](https://www.apple.com/mac-mini/specs/)
- [April 2026 Ollama + Gemma 4 Mac mini setup guide](https://gist.github.com/greenstevester/fc49b4e60a4fef9effc79066c1033ae5)
