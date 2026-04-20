# Architecture Reference

## System overview

TIKG is a local-first, multi-agent AI pipeline for personal knowledge management. It converts AI conversation exports into atomic knowledge fragments stored in a hybrid database, enabling semantic retrieval and synthesis.

```
┌─────────────────────────────────────────────────────┐
│                     CLI / API                       │
│         interfaces/cli/main.py (Typer)              │
└───────────────────────┬─────────────────────────────┘
                        │
┌───────────────────────▼─────────────────────────────┐
│                 SupervisorAgent                     │
│         orchestration/supervisor.py                 │
│  Builds DAGs, dispatches, accumulates costs         │
└───┬────────┬────────┬────────┬────────┬─────────────┘
    │        │        │        │        │
    ▼        ▼        ▼        ▼        ▼
Parser  Segment  Fragment  Metadata  Embed  Retrieve  Synthesise  Relate  Insight
                              (Executor agents — agents/*.py)
```

---

## Storage layer

| Store | Technology | Path | Purpose |
|-------|-----------|------|---------|
| Primary DB | SQLite 3.38+ | `data/tikg.db` | Fragments, metadata, FTS index, logs |
| Vector store | sqlite-vec (vec0) | In `tikg.db` | 768-dim ANN search |
| Graph store | Kuzu | `data/kuzu_graph/` | Typed semantic edges |
| Raw exports | Filesystem | `data/raw/` | IMMUTABLE source files |
| Processed | Filesystem | `data/processed/` | Write-once JSON backups |

**Immutability contract**: `data/raw/` is never modified. Fragment corrections use `is_deleted=True` or `needs_reindex=True` flags only.

### SQLite schema

Key tables (see `storage/migrations/001_initial.sql`):
- `fragments` — primary fragment store with FTS5 triggers
- `fragments_fts` — FTS5 virtual table (auto-synced via triggers)
- `fragment_embeddings` — vec0 virtual table (768-dim float32)
- `conversations`, `messages`, `discussion_blocks` — input pipeline
- `insights` — generated insights with content_hash dedup
- `agent_logs` — per-call token tracking, latency, costs
- `ingestion_progress` — pipeline checkpoints for resume

### Graph schema (Kuzu)

Node tables: `Fragment`, `Concept`, `Project`, `Domain`

Edge tables: `RELATES_TO`, `BUILDS_ON`, `CONTRADICTS`, `EXPANDS`, `USED_IN`, `INSPIRED_BY`, `PREREQUISITE`, `EXEMPLIFIES`

**Fallback**: If Kuzu is unavailable, `storage/graph_store.py` falls back to SQLite `edges` + `fragment_nodes` tables.

---

## Agent design

### Communication contract

```
SupervisorAgent
    └── calls agent.run(AgentTask) → AgentResult
         │
         AgentTask {task_id, request_id, agent_type, payload, ...}
         AgentResult {task_id, agent_type, status, output, errors, duration_ms}
```

All agents are stateless across calls. No executor agent imports another. All payload/result data is JSON-serialisable.

### Agent concurrency limits

| Agent | Max concurrent | Reason |
|-------|---------------|--------|
| Fragmentation | 10 | Anthropic API rate limits |
| Metadata | 20 | Cheaper haiku model |
| Embedding | 50 | Local Ollama, no API limit |
| Relationship | 5 | Graph write serialisation |
| Segmentation | 20 | CPU-bound heuristics |

### Execution strategies

- **FAIL_FAST**: Stop pipeline on first agent failure. Used for query (retrieval failure → no synthesis).
- **FAIL_SLOW**: Run all agents, collect all errors. Used for ingestion (store what succeeded).

---

## Hybrid retrieval

```
Query text
    │
    ├── embed_query() → 768-dim vector
    │
    ├── vector_search(top_k+5)  ─── sqlite-vec ANN cosine similarity
    ├── fts_search(top_k+5)     ─── SQLite FTS5 BM25
    └── graph_expand(top 10)    ─── Kuzu 2-hop Cypher traversal
    │
    ▼
reciprocal_rank_fusion(weights by mode, k=60)
    │   score(d) = Σ weight_i / (k + rank_i)
    ▼
fragment_hydrator(top_k)
    │   Batch SELECT with JSON deserialisation
    ▼
list[RankedFragment] → SynthesisAgent
```

No retrieval branch is ever disabled — only weights change per mode.

---

## Data models

All inter-agent data uses Pydantic v2 models from `core/models.py`.

Key models:
- `EnrichedFragment` — primary fragment with CLINICAL validator
- `RawFragment` — pre-metadata fragment from FragmentationAgent
- `DiscussionBlock` — segmented conversation block
- `AgentTask` / `AgentResult` — inter-agent protocol
- `RankedFragment` — fragment + all component scores
- `SynthesisResponse` — final query response with citations
- `SupervisorOutput` — full pipeline result with token costs

### CLINICAL enforcement (3 layers)

1. `embedding_router.py` — hardcodes CLINICAL → Ollama; returns `None` on Ollama failure (never Voyage)
2. `EnrichedFragment` Pydantic validator — rejects `embedding_model != "nomic-embed-text"` when `data_class=CLINICAL`
3. `MetadataAgent` — over-classifies: any clinical indicator → CLINICAL

---

## LLM usage

| Agent | Model | Temperature | Purpose |
|-------|-------|-------------|---------|
| FragmentationAgent | claude-sonnet-4 | 0.1 | Precise extraction |
| MetadataAgent | claude-haiku-4 | 0.0 | Deterministic classification |
| RelationshipAgent | claude-sonnet-4 | 0.1 | Precise relationship typing |
| SynthesisAgent | claude-sonnet-4 | 0.3 | Grounded synthesis |
| InsightAgent | claude-sonnet-4 | 0.4 | Creative pattern recognition |

Prompt caching: `cache_control: {"type": "ephemeral"}` on system prompts (controlled by `ENABLE_PROMPT_CACHING` setting).

Retry policy: 429/529/500 → exponential backoff (2s → 4s → 8s → 16s → 30s cap, 5 attempts).

---

## ID formats

| Object | Format | Example |
|--------|--------|---------|
| Fragment | `KF_{uuid4.hex}` | `KF_a1b2c3d4...` |
| Conversation | `CONV_{sha256[:12]}` | `CONV_abc123def456` |
| Message | `MSG_{uuid4.hex[:8]}` | `MSG_a1b2c3d4` |
| DiscussionBlock | `{conv_id}_block_{n:03d}` | `CONV_abc_block_002` |
| Relationship | `REL_{uuid4.hex[:8]}` | `REL_a1b2c3d4` |
| Insight | `INS_{uuid4.hex[:8]}` | `INS_a1b2c3d4` |
| AgentTask | `TASK_{uuid4.hex[:10]}` | `TASK_a1b2c3d4e5` |
| IngestionRun | `RUN_{uuid4.hex[:10]}` | `RUN_a1b2c3d4e5` |

---

## Scalability

Current limits and migration paths:

| Metric | Limit | Migration |
|--------|-------|-----------|
| Fragments | ~300k | Migrate to Qdrant (local Docker) |
| Graph edges | ~1M | Kuzu handles well at this scale |
| Conversations | Unlimited | Only fragments stored long-term |
| Concurrent users | 1 (local) | FastAPI + connection pooling for multi-user |

The SQLite WAL mode (`PRAGMA journal_mode=WAL`) allows concurrent readers during writes.
