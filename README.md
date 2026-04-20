# TIKG — Time-Indexed Knowledge Graph

A local-first, multi-agent AI pipeline that converts exported AI conversations (Claude.ai, ChatGPT) into a personal semantic knowledge graph, enabling temporal retrieval, synthesis, and insight generation.

**Privacy-first.** All processing is local. Clinical/medical content never leaves your machine.

---

## What it does

1. **Ingests** conversation exports (Claude ZIP, ChatGPT JSON) into atomic knowledge fragments
2. **Stores** fragments in SQLite + sqlite-vec (vector search) + Kuzu (graph relationships)
3. **Retrieves** relevant fragments via hybrid search (vector + BM25 + graph expansion)
4. **Synthesises** grounded answers with inline citations to your own knowledge
5. **Generates** insights: knowledge gaps, emerging topics, cross-domain connections

---

## Quick start

```bash
# 1. Install
pip install -e ".[test]"

# 2. Configure (copy and fill in your API key)
cp .env.example .env.development

# 3. Initialise databases
tikg init

# 4. Ingest a conversation export
tikg ingest ~/Downloads/claude_export.zip

# 5. Query your knowledge
tikg query "What do I know about RAG pipeline architecture?"

# 6. Generate insights
tikg insight --type DIGEST
```

---

## CLI commands

| Command | Description |
|---------|-------------|
| `tikg init` | Initialise SQLite + Kuzu databases |
| `tikg ingest <path>` | Ingest conversation export (ZIP, JSON, directory) |
| `tikg query "<text>"` | Semantic search + synthesis |
| `tikg insight [--type]` | Generate knowledge insights |
| `tikg stats` | Database statistics |
| `tikg backup --dest <path>` | Non-blocking database backup |
| `tikg tag --fragment <id> --data-class <class>` | Manual data class override |
| `tikg maintenance reindex-dirty` | Re-embed queued fragments |
| `tikg maintenance prune-logs` | Delete old agent logs |

---

## Architecture

```
Ingestion: [Parse] → [Segment] → [Fragment] → [Metadata ‖ Embed] → [Store] → [Relate]
Query:     [Retrieve: Vector ‖ FTS ‖ Graph] → [RRF] → [Synthesise]
Analysis:  [Structural data] → [InsightAgent]
```

All agent communication routes through `SupervisorAgent`. No executor agent calls another directly.

---

## Privacy model

| Data class | Embedding | LLM | Storage |
|------------|-----------|-----|---------|
| PUBLIC | Ollama (local) or Voyage AI | Anthropic API | SQLite |
| PERSONAL | Ollama (local) or Voyage AI | Anthropic API | SQLite |
| CLINICAL | **Ollama ONLY** — never external | Anthropic API | SQLite |

CLINICAL fragments are detected automatically via pattern matching (drug names, clinical scores, patient information) and over-classified conservatively.

---

## Requirements

- Python 3.12+
- [Anthropic API key](https://console.anthropic.com/)
- [Ollama](https://ollama.ai/) with `nomic-embed-text` model (for embeddings)

See [INSTALL.md](INSTALL.md) for detailed setup instructions.
