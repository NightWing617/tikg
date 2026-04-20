# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

## Project Status

TIKG implementation is **complete** (Phases 0–6). All 69 tests pass (unit + integration + smoke). The system is ready for real conversation ingestion once Ollama is running locally.

**Next steps:** Pull `nomic-embed-text` via Ollama, then run `tikg init` and `tikg ingest` against real exports. See INSTALL.md for setup instructions.

**Build prompt:** `CLAUDE_CODE_BUILD_PROMPT.md` contains the original autonomous build sequence (reference only — already executed).

---

## Commands

```bash
# Install (editable, after pyproject.toml exists)
pip install -e ".[test]"

# CLI commands
tikg ingest <path>                        # Ingest conversation export (ZIP or JSON)
tikg query "<text>"                       # Semantic search + synthesis
tikg insight [--type CLUSTER|GAP|TEMPORAL|PROJECT|DIGEST]
tikg stats
tikg maintenance reindex-dirty            # Re-embed fragments with needs_reindex=True (nightly cron target)

# Testing
pytest tests/unit/ -v                     # Unit tests only (no API calls)
pytest tests/unit/ tests/integration/ -v  # Unit + integration (mocked APIs)
pytest tests/unit/ tests/integration/ --cov=tikg --cov-report=html
pytest tests/ -m e2e -v                   # E2E tests (requires Ollama running locally)

# Spec validation
python tools/validate_specs.py
```

---

## Repository Structure

```
tikg/                        # Python package root (not the Desktop/tikg workspace root)
├── core/                    # Pydantic models, config, constants/taxonomy
├── ingestion/               # Parsers (Claude + ChatGPT) and segmenter
├── agents/                  # 10 executor agents
├── tools/                   # 40+ discrete tool functions (ai/, io/, nlp/, search/, storage/, analysis/)
├── orchestration/           # SupervisorAgent, TaskRouter, pipeline DAGs
├── storage/                 # SQLite DB wrapper, Kuzu graph wrapper, SQL migrations
├── interfaces/cli/          # Typer+Rich CLI commands
├── interfaces/obsidian_sync/ # Markdown export
├── tests/                   # Unit, integration, and e2e tests + fixtures
├── docs/                    # Specification documents (authoritative source)
│   └── agent_prompts/       # LLM prompts loaded at agent init (markdown files)
├── data/raw/                # IMMUTABLE — original exports, never modified
├── data/processed/          # Write-once normalized JSON backups
└── tools_scripts/           # validate_specs.py and maintenance scripts
```

---

## Architecture

### Two Operational Modes

**Ingestion Mode DAG:**
```
[Parse] → [Segment] → [Fragment] → [Metadata] ──┐
                                                  ├── [Store] → [Relate (async)]
                               → [Embed]    ──────┘
```

**Query Mode DAG:**
```
[ParseQuery] → [VectorSearch] ──┐
             → [FTSSearch]   ──┼── [RankFuse (RRF)] → [Synthesize] → [Stream]
             → [GraphExpand] ──┘
```

### Agent Roster

All agent communication routes exclusively through `SupervisorAgent`. No executor agent calls another executor agent. All inputs/outputs are typed `AgentTask`/`AgentResult` Pydantic models.

| Agent | Model | Role |
|-------|-------|------|
| SupervisorAgent | claude-sonnet-4 | Orchestrator — builds DAGs, dispatches, assembles |
| ParserAgent | deterministic | Normalize exports, deduplicate by SHA-256 content hash |
| SegmentationAgent | heuristic (haiku-4 fallback) | Split conversations into 500–4,000 token DiscussionBlocks |
| FragmentationAgent | claude-sonnet-4 | Extract atomic knowledge fragments (most critical agent) |
| MetadataAgent | claude-haiku-4 | Domain/project/tag classification + DataClass assignment |
| EmbeddingAgent | Ollama nomic-embed-text v1.5 | Generate 768-dim embeddings + enforce CLINICAL routing |
| RelationshipAgent | claude-sonnet-4 | Detect typed graph edges (async, post-storage) |
| RetrievalAgent | deterministic | Hybrid vector+FTS+graph search with RRF |
| SynthesisAgent | claude-sonnet-4 (streaming) | Fragment-grounded response with citation audit |
| InsightAgent | claude-sonnet-4 | Cluster analysis, gap detection, digest generation |

### Storage Layer

| Store | Technology | Location | Mutability |
|-------|-----------|----------|-----------|
| Primary DB | SQLite 3.38+ + FTS5 | `data/tikg.db` | Mutable (soft-delete only) |
| Vector store | sqlite-vec (vec0) | Embedded in `tikg.db` | Mutable (rebuildable) |
| Graph store | Kuzu (embedded) | `data/kuzu_graph/` | Mutable |
| Raw exports | Filesystem | `data/raw/` | **IMMUTABLE — append only** |
| Processed JSON | Filesystem | `data/processed/` | Write-once |

**Storage boundary rule:** Never modify anything in `data/raw/`. Fragment corrections use `is_deleted=True` or `needs_reindex=True` flags — never physical deletes.

### Hybrid Retrieval

`RetrievalAgent` always runs all three branches in parallel:
- Vector search (sqlite-vec ANN)
- BM25 full-text search (FTS5)
- Graph expansion (Kuzu 2-hop)

Results combined via Reciprocal Rank Fusion. The `RetrievalMode` (SEMANTIC/TEMPORAL/PROJECT/SYNTHESIS) adjusts signal weights but never disables a branch.

---

## Critical Constraints

### CLINICAL Data Isolation (non-negotiable)

Fragments with `data_class=DataClass.CLINICAL` must **never** be transmitted to any external embedding API. This is enforced at three layers:

1. **`tools/ai/embedding_router.py`** — hardcodes CLINICAL → Ollama only; if Ollama is unavailable, stores fragment with `needs_reindex=True` rather than falling back to any external provider.
2. **`EnrichedFragment` Pydantic model** — cross-field validator raises `ValueError` if `data_class=CLINICAL` and `embedding_model` is not `nomic-embed-text`.
3. **`MetadataAgent`** — over-classifies rather than under-classifies (when uncertain → `PERSONAL`; anything with drug names, dosages, clinical protocols → `CLINICAL`).

### Schema Versioning

Every `EnrichedFragment` carries `schema_version = "1.1"`. All schema changes must:
1. Increment the version (minor for additive, major for breaking)
2. Add a migration file to `storage/migrations/` following the `00N_description.sql` convention
3. Current migrations: `001_initial.sql` (v1.0), `002_add_data_class.sql` (v1.1)

---

## Key Design Decisions

- **SQLite over PostgreSQL:** Single-file, zero-infra, portable. Migrate to Qdrant (local Docker) at >300k fragments.
- **Kuzu over Neo4j:** Embedded graph DB, no server process, Cypher query language.
- **nomic-embed-text over OpenAI embeddings:** Local via Ollama, zero API cost, full data privacy.
- **claude-sonnet-4 for extraction/synthesis, claude-haiku-4 for metadata:** Quality vs. cost trade-off (~10x cost difference for classification tasks).
- **Pydantic v2 for all agent I/O:** LLM outputs validated before storage; correction loop on schema validation failure (up to 3 retries, then `rule_based_fallback_extractor`).
- **FragmentationAgent concurrency capped at 10:** Anthropic API rate limit constraint.

---

## Data IDs

| Object | Format |
|--------|--------|
| Fragment | `KF_{uuid4}` |
| Conversation | `CONV_{sha256[:12]}` |
| Message | `MSG_{uuid4[:8]}` |
| DiscussionBlock | `{conversation_id}_block_{n:03d}` |
| Relationship | `REL_{uuid4[:8]}` |
| Insight | `INS_{uuid4[:8]}` |
| IngestionRun | `RUN_{...}` |
| AgentTask | `TASK_{uuid4[:10]}` |

---

## Implementation Phases

When building, follow this order (from `CLAUDE_CODE_BUILD_PROMPT.md`):

1. **Phase 0** — Repo scaffold, `core/models.py`, `core/config.py`, `core/constants.py`, SQL migrations, DB init, test fixtures, CI
2. **Phase 1** — Full tool layer + all 10 agents + ingestion pipeline + `tikg ingest` CLI
3. **Phase 2** — Retrieval pipeline + `tikg query` CLI
4. **Phase 3** — Knowledge graph (RelationshipAgent + Kuzu integration)
5. **Phase 4** — InsightAgent + `tikg insight` CLI
6. **Phase 5** — Quality hardening, benchmark suite, `tools/validate_specs.py`
7. **Phase 6** — FastAPI web backend, Obsidian sync
8. **Phase 7** — Async mobile capture endpoint (deferred/optional)

**Do not ingest real conversation data until:** fragment quality benchmark passes (atomicity >80%), retrieval benchmark passes (Precision@10 >0.70), and `validate_specs.py` reports no FAIL items.
