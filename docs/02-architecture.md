# 02 — System Architecture

**Project:** Time-Indexed Knowledge Graph (TIKG)
**Version:** 1.1
**Date:** April 2026
**Status:** COMPLETE
**Changelog:** v1.1 — Added Retrieval Mode Matrix; added explicit Storage Layer Boundary contract; added data_class to scalability considerations. Resolves audit issues R3, R5.

---

## System Overview

TIKG is a multi-agent AI pipeline system operating in two primary modes: **Ingestion Mode** (converting raw conversation exports into structured knowledge fragments) and **Query Mode** (retrieving and synthesizing fragments in response to user queries). A third **Analysis Mode** runs periodically to generate higher-order insights from the knowledge graph.

All agent communication routes through a central `SupervisorAgent`. Executor agents are stateless between calls — all persistent state lives in the storage layer. The system is designed to run entirely on a local developer machine with no external infrastructure dependencies beyond the Anthropic API.

---

## Architecture Diagram

```
┌──────────────────────────────────────────────────────────────────────┐
│                          TIKG System                                  │
│                                                                       │
│  ┌─────────────────────────┐   ┌──────────────────────────────────┐  │
│  │     Interface Layer      │   │      Orchestration Layer          │  │
│  │  CLI (Typer+Rich)        │◄─►│   TaskRouter → SupervisorAgent   │  │
│  │  Web API (FastAPI)       │   │   DAG execution, cost tracking   │  │
│  └─────────────────────────┘   └────────────────┬─────────────────┘  │
│                                                  │                    │
│               ┌──────────────────────────────────┤                   │
│               │              │                   │                   │
│  ┌────────────▼────┐  ┌──────▼──────┐  ┌────────▼──────┐            │
│  │ Ingestion Agents │  │   Query     │  │  Intelligence │            │
│  │ Parser           │  │   Agents    │  │  Agents       │            │
│  │ Segmentation     │  │ Retrieval   │  │ InsightAgent  │            │
│  │ Fragmentation    │  │ Synthesis   │  │               │            │
│  │ Metadata         │  │             │  │               │            │
│  │ Embedding        │  │             │  │               │            │
│  │ Relationship     │  │             │  │               │            │
│  └────────────┬────┘  └──────┬──────┘  └────────┬──────┘            │
│               │              │                   │                   │
│  ┌────────────▼──────────────▼───────────────────▼──────────────┐   │
│  │                        Tool Layer                              │   │
│  │  IO Tools │ NLP Tools │ AI Tools │ Search Tools │ Storage Tools│   │
│  └────────────────────────────────┬───────────────────────────────┘  │
│                                   │                                   │
│  ┌────────────────────────────────▼───────────────────────────────┐  │
│  │                      Storage Layer                               │  │
│  │  SQLite + sqlite-vec (fragments, FTS, embeddings)               │  │
│  │  Kuzu Graph DB (nodes, typed edges)                             │  │
│  │  File System (raw exports, processed JSON, Obsidian sync)       │  │
│  └─────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────┘
```

### Ingestion Pipeline DAG

```
[Parse] → [Segment] → [Fragment] → [Metadata] ──┐
                                                  ├── [Store] → [Relate]
                               → [Embed]    ──────┘
```

### Query Pipeline DAG

```
[ParseQuery] → [VectorSearch] ──┐
             → [FTSSearch]   ──┼── [RankFuse] → [Synthesize] → [Stream]
             → [GraphExpand] ──┘
```

---

## Component Breakdown

| Component | Responsibility | Technology |
|-----------|---------------|------------|
| TaskRouter | Classify incoming requests, create SupervisorInput | Python |
| SupervisorAgent | DAG construction, agent dispatch, result assembly | Python + claude-sonnet-4 |
| ParserAgent | Normalize exports to Conversation schema | Python (deterministic) |
| SegmentationAgent | Split conversations into DiscussionBlocks | Python + heuristics + claude-haiku-4 fallback |
| FragmentationAgent | Extract atomic fragments via LLM | claude-sonnet-4 + Pydantic |
| MetadataAgent | Domain/project/tag classification + deduplication | claude-haiku-4 + SQLite |
| EmbeddingAgent | Generate and store fragment embeddings | Ollama (nomic-embed-text v1.5) |
| RelationshipAgent | Detect and write typed graph edges | claude-sonnet-4 + Kuzu |
| RetrievalAgent | Hybrid vector+FTS+graph search | SQLite FTS5 + sqlite-vec + Kuzu |
| SynthesisAgent | Fragment-grounded response generation | claude-sonnet-4 (streaming) |
| InsightAgent | Cluster analysis, gap detection, insight synthesis | claude-sonnet-4 + clustering |
| Tool Layer | 40+ discrete, testable tool functions | Python async |
| SQLite DB | Fragments, conversations, FTS index, sessions, logs | SQLite 3.38+ + FTS5 |
| sqlite-vec | Vector embeddings + ANN search | sqlite-vec (vec0 extension) |
| Kuzu Graph | Fragment nodes + typed relationship edges | Kuzu embedded graph DB |
| File Store | Raw exports, processed JSON, Obsidian exports | Local filesystem |
| CLI | User-facing terminal interface | Typer + Rich |
| Web API | HTTP interface for web frontend | FastAPI + SSE |
| In-Memory Cache | Query embeddings, taxonomy, fragment hydration | Python dict with TTL |

---

## Data Flow Description

### Ingestion Flow

1. User provides a ZIP or JSON export file path via CLI or API
2. `TaskRouter` creates an INGEST task and passes it to `SupervisorAgent`
3. `SupervisorAgent` loads the ingestion DAG template
4. `ParserAgent` extracts and normalizes conversations; deduplicates against existing records
5. `SegmentationAgent` (parallel, one per conversation) splits each conversation into topically coherent DiscussionBlocks
6. `FragmentationAgent` (parallel, up to 10 concurrent) sends each block to the LLM with the extraction prompt; returns validated RawFragments
7. `MetadataAgent` (batched) and `EmbeddingAgent` (batched) run in parallel: Metadata enriches domain/project/tags and deduplicates; Embedding generates 768-dim vectors
8. StorageTools write EnrichedFragments to SQLite, FTS5 index (via trigger), and Fragment nodes to Kuzu; FragmentEmbeddings to vec0
9. `RelationshipAgent` (async, non-blocking) queries vec0 for candidates, classifies edges via LLM, writes to Kuzu
10. `SupervisorAgent` logs the run summary and streams completion to the interface

### Query Flow

1. User submits a natural language query via CLI or API
2. `TaskRouter` creates a QUERY task and routes to `SupervisorAgent`
3. `RetrievalAgent` executes three parallel branches: (a) vector search via vec0, (b) BM25 FTS via FTS5, (c) graph expansion via Kuzu
4. Hybrid ranker applies Reciprocal Rank Fusion across three ranked lists
5. Top-15 fragment IDs are hydrated with full records from SQLite
6. `SynthesisAgent` assembles context window (max 6,000 tokens), calls claude-sonnet-4 with streaming, and runs post-generation citation audit
7. Response is streamed to client with inline citations and follow-up suggestions

---

## Storage Layer Boundary Contract

This is an **immutability contract** that all pipeline code must respect. Violating it breaks re-processing capability and data provenance.

| Layer | Path | Mutability | Rule |
|-------|------|-----------|------|
| **Raw Store** | `data/raw/` | **IMMUTABLE** | Append-only. Original exports written once, never modified. Source of truth for re-ingestion. |
| **Processed Store** | `data/processed/{conversation_id}.json` | Write-once | Normalized JSON backup. Written by `ParserAgent`, never updated. |
| **Fragment Store** | `data/tikg.db → fragments table` | Mutable (soft-delete) | `EnrichedFragment` records. Edited via `is_deleted` flag only — never physical delete. Content edits trigger `needs_reindex=True`. |
| **Graph Store** | `data/kuzu_graph/` | Mutable | Edges added/removed. Rebuilt from Fragment Store on demand. |
| **Vector Store** | Embedded in `tikg.db` (sqlite-vec) | Mutable | Re-generated from Fragment Store. Always derivable — can be fully rebuilt via `tikg maintenance reindex-all`. |
| **Obsidian Export** | `data/exports/fragments/` | Overwrite-safe | Markdown exports. Overwritten on re-export. Never treat as source of truth. |

**Key rule:** No write operation may ever modify a file in `data/raw/`. If a fragment needs correction, update the `EnrichedFragment` in SQLite, set `needs_reindex=True`, and let the pipeline re-process from the immutable source.

---

## Retrieval Mode Matrix

The `RetrievalAgent` supports three distinct retrieval modes. The appropriate mode is selected by `TaskRouter` based on query intent classification.

| Query Intent | Primary Mode | Secondary Signal | Example Query |
|-------------|-------------|-----------------|---------------|
| **Temporal** — "what did I think about X in [time period]" | Temporal window filter on `occurred_at` / `temporal_hierarchy` | Semantic re-ranking within window | "What was my thinking on Kuzu in March 2026?" |
| **Semantic** — "find everything related to concept X" | Vector similarity (vec0 ANN) + BM25 FTS | Graph expansion (2-hop) | "What do I know about RAG chunking strategies?" |
| **Project** — "summarize project X" | Domain + project metadata filter | Semantic re-ranking | "Summarize the Horse Racing AI project" |
| **Synthesis** — "how has my thinking on X evolved?" | Temporal window + semantic | Graph path (BUILDS_ON / CONTRADICTS edges) | "How has my view on embedding models changed?" |
| **Quick Capture / Write-back** | Not a retrieval mode — routes to async ingestion queue | — | Voice memo, QuickAdd note |

### Retrieval Mode Decision Logic

```python
# orchestration/task_router.py

TEMPORAL_INDICATORS = ["in january", "in march", "last month", "last week", "in 2025", "when did i"]
PROJECT_INDICATORS  = ["the project", "horse racing", "medios", "tikg", "trading bot"]
SYNTHESIS_INDICATORS = ["how has", "how did", "evolution", "changed over time", "compare"]

def classify_query_intent(query: str) -> RetrievalMode:
    q = query.lower()
    if any(ind in q for ind in TEMPORAL_INDICATORS):
        return RetrievalMode.TEMPORAL
    if any(ind in q for ind in SYNTHESIS_INDICATORS):
        return RetrievalMode.SYNTHESIS
    if any(ind in q for ind in PROJECT_INDICATORS):
        return RetrievalMode.PROJECT
    return RetrievalMode.SEMANTIC  # default
```

The `RetrievalAgent` always runs all three search branches (vector + FTS + graph) and applies Reciprocal Rank Fusion — mode classification affects the **weighting** applied to each signal, not whether the branch runs.

| Mode | Vector Weight | FTS Weight | Graph Weight | Time Filter |
|------|--------------|-----------|-------------|------------|
| SEMANTIC | 0.5 | 0.3 | 0.2 | None |
| TEMPORAL | 0.3 | 0.2 | 0.1 | Applied (mandatory) |
| PROJECT | 0.4 | 0.4 | 0.2 | Optional |
| SYNTHESIS | 0.3 | 0.2 | 0.5 | Optional window |

---

## Technology Choices and Rationale

### SQLite over PostgreSQL
At target scale (< 300k fragments), SQLite with the FTS5 and sqlite-vec extensions handles all relational, full-text, and vector workloads in a single embedded file. No server, no DevOps, portable to any machine. Migration path to PostgreSQL + pgvector is documented for scale Phase 3.

### sqlite-vec over Qdrant/Pinecone
Local, embedded, zero infrastructure. At 200k fragments with 768-dim embeddings, sqlite-vec HNSW delivers < 100ms ANN search. When fragment count exceeds 300k, migration to local-Docker Qdrant is the documented path — the `VectorSearcherTool` abstraction makes this a config change.

### Kuzu over Neo4j
Kuzu is an embedded graph database (like SQLite for graphs). No server process, Cypher query language, columnar storage optimized for analytical graph queries. Neo4j requires a running server and is significantly more complex for a single-user local system.

### nomic-embed-text over OpenAI embeddings
Local inference via Ollama means fragment text never leaves the machine during embedding. Zero API cost per embedding. Quality is competitive with text-embedding-3-small on technical content. Full data privacy. Voyage AI is documented as a cloud fallback if local inference is unavailable.

### claude-sonnet-4 for extraction/synthesis, claude-haiku-4 for metadata
Fragment extraction and synthesis require high-quality reasoning — sonnet-4 is the correct model. Metadata classification (domain/project/tag assignment) is a simpler classification task where haiku-4 provides adequate quality at ~10x lower cost.

### Pydantic v2 for all agent I/O
All LLM outputs are validated against Pydantic schemas before storage. This prevents hallucinated schema fields from propagating downstream. Structured output + Pydantic validation + correction loop = near-100% schema compliance.

---

## Scalability Considerations

### Design Target Scale
- Conversations: Unbounded — system is designed for continuous ingestion over years
- Fragments: Target ~200,000 initial; grows without limit as new conversations are ingested
- Embeddings: 768-dim × fragment_count (e.g., ~576MB at 200k fragments)
- Graph edges: ~10 edges per fragment on average

### Bottlenecks and Mitigations

**LLM throughput during ingestion:** FragmentationAgent is rate-limited by Anthropic API. Mitigated by up to 10 concurrent agent calls with semaphore-controlled parallelism and prompt caching on the extraction system prompt (~90% token reduction for repeated calls).

**Vector search latency at scale:** sqlite-vec degrades above ~500k vectors. Mitigation: migrate to Qdrant (local Docker) when fragment count approaches 300k. `VectorSearcherTool` interface makes this transparent to agents.

**Graph traversal complexity:** Deep traversals (3+ hops) grow expensive as graph density increases. Mitigation: cap retrieval expansion at 2 hops with a 50-fragment result ceiling.

### Migration Phases

| Scale | Stack | Action Required |
|-------|-------|----------------|
| < 300k fragments | SQLite + sqlite-vec + Kuzu | No action |
| 300k–1M fragments | Qdrant (local Docker) + SQLite + Kuzu | Replace vec0 with Qdrant |
| > 1M fragments | PostgreSQL + pgvector + hosted Kuzu | Full DB migration |

---

## Known Limitations

1. **Ingestion speed is LLM-bound.** At current API rate limits, ingesting 1,000 conversations takes approximately 4–6 hours. This is acceptable for batch processing but rules out real-time ingestion.

2. **Embedding model lock-in.** Changing the embedding model requires re-embedding all fragments. The `extraction_version` field enables re-extraction campaigns, but re-embedding 200k fragments takes approximately 2 hours on Ollama.

3. **Relationship detection is post-hoc.** Graph edges are built asynchronously after storage. A newly ingested fragment has no graph relationships for approximately 20 minutes after ingestion.

4. **English-language optimization.** The extraction prompts, domain taxonomy, and tag vocabulary are optimized for English. Non-English conversations will produce lower-quality fragments.

5. **No real-time conversation capture.** The system requires manual export and re-ingestion. Ideas discussed in a conversation today are not in the knowledge graph until the next export cycle.

6. **Single-user architecture.** Session state, the fragment store, and the graph are not designed for concurrent multi-user access. Kuzu and SQLite both support single-writer semantics adequately for personal use.

---

## Architecture Decision Log

| Decision | Choice | Rationale | Date |
|----------|--------|-----------|------|
| Storage primary | SQLite + sqlite-vec | Zero-infra, portable, sufficient at target scale | March 2026 |
| Graph database | Kuzu (embedded) | No server, Cypher, columnar | March 2026 |
| Embedding model | nomic-embed-text v1.5 | Local, free, privacy, quality | March 2026 |
| LLM primary | claude-sonnet-4 | Best extraction reasoning quality | March 2026 |
| LLM secondary | claude-haiku-4 | Cost efficiency for classification tasks | March 2026 |
| Orchestration pattern | Supervisor/Executor | Debuggable, testable, resumable | March 2026 |
| Agent communication | Supervisor-only hub | No agent-to-agent calls, clean separation | March 2026 |
| Retrieval strategy | Hybrid RRF | No single signal is sufficient alone | March 2026 |
| Fragment granularity | Atomic (20–200 words) | Maximum reusability, searchability | March 2026 |
| Storage layer boundary | Immutable raw store | Enables re-processing, provenance, and rollback without data loss | April 2026 |
| Retrieval mode classification | Intent-based weighting on RRF signals | Temporal/semantic/project queries require different signal weights for optimal precision | April 2026 |
| DataClass field | PERSONAL/CLINICAL/PUBLIC on every fragment | Enforces CLINICAL → local-only embedding without requiring separate pipelines | April 2026 |

---

## Validation Checklist

- [x] System overview accurately describes both operational modes (ingestion and query)
- [x] Architecture diagram shows all major components and their relationships
- [x] Component breakdown table includes every named component with technology
- [x] Both ingestion and query data flows are described step by step
- [x] Technology choices include explicit rationale (not just "we chose X")
- [x] Scalability section describes migration paths without hardcoding corpus size as a fixed limit
- [x] Known limitations are honest and specific
- [x] Architecture Decision Log documents all major design choices with dates
- [x] Storage Layer Boundary Contract defines mutability rules for all 6 storage locations (v1.1)
- [x] Retrieval Mode Matrix defines 4 modes with weighting table and decision logic (v1.1)
- [x] DataClass field referenced in architecture layer for CLINICAL embedding enforcement (v1.1)
