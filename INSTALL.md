# Installation Guide

## Prerequisites

- Python 3.12+
- [Anthropic API key](https://console.anthropic.com/)
- [Ollama](https://ollama.ai/) (for local embeddings)

---

## Step 1 — Clone and install

```bash
git clone <your-repo-url> tikg
cd tikg
pip install -e ".[test]"
```

For production (no test dependencies):
```bash
pip install -e .
```

---

## Step 2 — Configure environment

```bash
cp .env.example .env.development
```

Edit `.env.development`:

```env
ANTHROPIC_API_KEY=sk-ant-...
PRIMARY_LLM_MODEL=claude-sonnet-4-20250514
LIGHTWEIGHT_LLM_MODEL=claude-haiku-4-5-20251001
EMBEDDING_PROVIDER=ollama
OLLAMA_HOST=http://localhost:11434
DB_PATH=data/tikg.db
KUZU_PATH=data/kuzu_graph
TIKG_ENV=development
LOG_LEVEL=INFO
```

---

## Step 3 — Set up Ollama

```bash
# Install Ollama (macOS)
brew install ollama

# Start Ollama service
ollama serve

# Pull the embedding model
ollama pull nomic-embed-text
```

Verify Ollama is working:
```bash
curl http://localhost:11434/api/embeddings \
  -d '{"model": "nomic-embed-text", "prompt": "test"}'
```

---

## Step 4 — Initialise databases

```bash
tikg init
```

This creates:
- `data/tikg.db` — SQLite database with all tables
- `data/kuzu_graph/` — Kuzu graph store

---

## Step 5 — Verify installation

```bash
tikg stats
```

Expected output: `Fragments: 0`, `Database: initialised`.

```bash
# Run unit tests (no Ollama needed)
pytest tests/unit/ -v

# Run integration tests (mocked APIs)
pytest tests/integration/ -v
```

---

## Optional: Voyage AI fallback

For PUBLIC/PERSONAL fragments when Ollama is unavailable:

```env
VOYAGE_API_KEY=pa-...
EMBEDDING_PROVIDER=ollama  # Ollama primary, Voyage fallback
```

Note: Voyage embeddings are 1024-dim vs Ollama's 768-dim. Do not mix models within the same corpus.

---

## Optional: spaCy model (PII detection)

```bash
python -m spacy download en_core_web_sm
```

Required only if Presidio PII detection is enabled in settings.

---

## Troubleshooting

**`tikg: command not found`** — Run `pip install -e .` from the project root.

**`sqlite-vec extension not found`** — Install with `pip install sqlite-vec`. The system falls back to numpy cosine similarity if unavailable.

**`Ollama connection refused`** — Run `ollama serve` in a separate terminal. CLINICAL fragments will queue with `needs_reindex=1` until Ollama is available.

**`ModuleNotFoundError: kuzu`** — Install with `pip install kuzu`. The system falls back to SQLite edge tables if unavailable.
