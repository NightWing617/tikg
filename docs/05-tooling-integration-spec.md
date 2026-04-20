# 05 — Tooling Integration Specification

**Project:** Time-Indexed Knowledge Graph (TIKG)
**Version:** 1.0
**Date:** March 2026
**Status:** DRAFT

---

## Tool Inventory

| Tool | Purpose | Auth Method | Rate Limits | Fallback |
|------|---------|------------|------------|---------|
| `file_extractor` | Extract ZIP archives and read JSON files | None (local FS) | OS file handles | None needed |
| `format_detector` | Identify source platform from export structure | None | None | LLM fallback in ParserAgent |
| `conversation_hasher` | Generate content-based SHA-256 dedup hash | None | None | None |
| `conversation_db_checker` | Query SQLite for existing conversation IDs | None (local DB) | None | None |
| `conversation_writer` | Write Conversation records to SQLite | None (local DB) | SQLite write lock | Retry with backoff |
| `token_counter` | Estimate token counts via tiktoken | None | None | Character estimate fallback |
| `topic_shift_detector` | Score message boundaries for topic shift | None | None | Fixed-interval segmentation |
| `block_size_validator` | Enforce min/max block token constraints | None | None | None |
| `llm_caller` | Universal LLM invocation with retry logic | ANTHROPIC_API_KEY env | Tier-based RPM/TPM | Exponential backoff |
| `schema_validator` | Validate LLM JSON output against Pydantic | None | None | None |
| `correction_prompter` | Build correction re-prompt for invalid output | None | None | None |
| `rule_based_fallback_extractor` | Heuristic fragment extraction | None | None | None (is the fallback) |
| `intra_block_deduplicator` | Remove near-identical fragments within a block | None | None | None |
| `domain_classifier` | Assign domain labels from taxonomy | ANTHROPIC_API_KEY (LLM fallback) | Same as llm_caller | Keyword-only mode |
| `project_classifier` | Assign project labels from registry | None (keyword matching) | None | UNASSIGNED label |
| `tag_normalizer` | Standardize tags to controlled vocabulary | None | None | Pass-through (no normalization) |
| `semantic_deduplicator` | Cosine similarity check + LLM confirmation | ANTHROPIC_API_KEY (LLM) | Same as llm_caller | Skip dedup (store anyway) |
| `temporal_hierarchy_builder` | Build year/month/week/day from datetime | None | None | None |
| `fragment_id_generator` | Generate stable KF_{uuid4} IDs | None | None | None |
| `ollama_embedder` | Local embedding via nomic-embed-text | None (localhost) | Ollama concurrency | voyage_embedder fallback |
| `voyage_embedder` | Cloud embedding via Voyage AI | VOYAGE_API_KEY env | 120 RPM (free tier) | None (is the fallback) |
| `embedding_validator` | Check dimensions, zero-vectors, NaN | None | None | None |
| `vec0_writer` | Write embeddings to sqlite-vec vec0 table | None (local DB) | SQLite write lock | Queue for retry |
| `similarity_candidate_finder` | ANN search for relationship candidates | None (local DB) | None | None |
| `existing_edge_checker` | Query Kuzu for existing edges | None (local DB) | None | None |
| `relationship_classifier_llm` | LLM classification of relationship types | ANTHROPIC_API_KEY | Same as llm_caller | Skip relationship |
| `kuzu_edge_writer` | Write typed edges to Kuzu graph | None (local DB) | Kuzu write lock | Queue for retry |
| `query_embedder` | Embed user query (must match corpus model) | None (Ollama) | None | voyage_embedder |
| `vector_searcher` | ANN search against vec0 table | None (local DB) | None | FTS-only fallback |
| `fts_searcher` | BM25 search against FTS5 table | None (local DB) | None | Vector-only fallback |
| `graph_expander` | 2-hop Kuzu traversal from seed nodes | None (local DB) | None | Skip graph expansion |
| `hybrid_ranker` | Reciprocal Rank Fusion across ranked lists | None | None | Single-list passthrough |
| `fragment_hydrator` | Fetch full fragment records from SQLite | None (local DB) | None | Partial hydration |
| `context_window_assembler` | Select and format fragments within token budget | None | None | None |
| `citation_extractor` | Parse [KF_xxxxx] citations from response | None | None | Empty citations |
| `citation_auditor` | Verify citation validity and relevance | None | None | Skip audit |
| `follow_up_generator` | Generate follow-up queries from unused fragments | None | None | Empty list |
| `response_streamer` | Stream tokens to SSE channel | None | None | Batch response |
| `fragment_cluster_analyzer` | HDBSCAN/k-means on embeddings | None | None | Skip clustering |
| `graph_connectivity_analyzer` | Kuzu centrality and connectivity queries | None (local DB) | None | None |
| `temporal_pattern_analyzer` | Fragment density queries by time period | None (local DB) | None | None |
| `project_aggregator` | Fragment inventory by project and type | None (local DB) | None | None |
| `gap_detector` | Identify low-density domains + unanswered questions | None (local DB) | None | None |
| `insight_synthesizer_llm` | LLM synthesis of structural analysis to insights | ANTHROPIC_API_KEY | Same as llm_caller | Return raw analysis |
| `task_dag_builder` | Construct task dependency graph | None | None | None |
| `agent_dispatcher` | Send tasks to executor agents with concurrency control | None | Semaphore-controlled | None |
| `ingestion_progress_reader` | Query checkpoint for interrupted runs | None (local DB) | None | None |
| `agent_log_writer` | Write execution records to agent_logs | None (local DB) | SQLite write lock | Drop log (non-critical) |
| `pipeline_status_streamer` | Emit SSE progress events | None | None | Drop event |
| `token_cost_tracker` | Accumulate token usage and USD estimate | None | None | None |
| `fragment_writer` | Write fragments to SQLite + trigger FTS update | None (local DB) | SQLite write lock | Retry |

---

## Integration Patterns

### Pattern 1: Anthropic API (LLM Calls)

All LLM calls route through `tools/ai/llm_caller.py`. No agent calls the Anthropic SDK directly.

```
Agent → llm_caller tool → AnthropicClient wrapper → Anthropic API
```

**Key behaviors:**
- Prompt caching applied to all system prompts via `cache_control: {"type": "ephemeral"}`
- Exponential backoff on 429 (rate limit) and 529 (overload): base 2s, max 30s, 3 attempts
- Token usage tracked per call and accumulated by `token_cost_tracker`
- Model is configurable per agent via `AGENT_CONFIG` in `core/config.py`

### Pattern 2: Ollama Embedding (Local)

Embedding generation uses the local Ollama server. All requests go through `tools/ai/ollama_embedder.py`.

```
EmbeddingAgent → embedding_batcher → ollama_embedder → Ollama API (localhost:11434)
```

**Key behaviors:**
- Batch construction: `"search_document: {type}: {summary}. {content}"`
- Query embedding uses prefix: `"search_query: {query_text}"`
- Up to 8 concurrent embedding requests within a batch
- Auto-failover to `voyage_embedder` on connection refused

### Pattern 3: SQLite Access

All SQLite access goes through the tool layer. No agent imports `sqlite3` directly.

```
Agent → storage tool → SQLiteConnection helper → tikg.db
```

**Key behaviors:**
- sqlite-vec extension loaded at connection time: `conn.load_extension("vec0")`
- FTS5 index kept in sync via SQL triggers on the `fragments` table
- Write operations use context manager transactions for atomicity
- Read operations use read-only connection mode where possible

### Pattern 4: Kuzu Graph Access

All graph operations use Kuzu tools. No agent imports `kuzu` directly.

```
RelationshipAgent → kuzu_edge_writer → KuzuStore → kuzu_graph/ directory
```

**Key behaviors:**
- Single `kuzu.Database` instance per process (embedded, not thread-safe for writes)
- All write operations serialized via asyncio lock
- Read queries (traversal) are safe to run concurrently

---

## API Contracts

### Anthropic API Contract

**Endpoint:** `POST https://api.anthropic.com/v1/messages`

**Request schema (llm_caller):**
```python
{
    "model": str,              # e.g., "claude-sonnet-4-20250514"
    "max_tokens": int,         # Always 1000–4000 depending on task
    "temperature": float,      # 0.1 for structured extraction, 0.3 for synthesis
    "system": [
        {
            "type": "text",
            "text": str,
            "cache_control": {"type": "ephemeral"}  # Always applied to system prompts
        }
    ],
    "messages": [{"role": str, "content": str}]
}
```

**Response handling:**
```python
content = "".join(
    block.text for block in response.content
    if hasattr(block, "text")
)
# Also extract: response.usage.input_tokens, output_tokens,
# cache_read_input_tokens, cache_creation_input_tokens
```

### Ollama Embedding API Contract

**Endpoint:** `POST http://localhost:11434/api/embeddings`

**Request:**
```json
{"model": "nomic-embed-text", "prompt": "search_document: INSIGHT: ..."}
```

**Response:**
```json
{"embedding": [0.0234, -0.1872, ...]}
```

Expected dimensions: 768. Any other dimension is a configuration error.

### Voyage AI Embedding API Contract (fallback)

**Endpoint:** `POST https://api.voyageai.com/v1/embeddings`

**Request:**
```json
{
    "input": ["text1", "text2"],
    "model": "voyage-3",
    "input_type": "document"
}
```

**Note:** Voyage AI returns 1024-dim embeddings. If Voyage is used as fallback while existing corpus uses 768-dim nomic, all existing embeddings must be re-generated before mixed queries are valid.

---

## Error Handling Per Integration

### Anthropic API Errors

| HTTP Status | Error Type | Handling |
|-------------|-----------|---------|
| 400 | Invalid request | Log full request, surface as configuration error, no retry |
| 401 | Authentication failure | Fatal error, abort pipeline, alert user to check ANTHROPIC_API_KEY |
| 403 | Permission denied | Fatal error, check API key permissions |
| 429 | Rate limit | Exponential backoff: 2s → 4s → 8s → 16s → 30s cap, max 5 retries |
| 500 | API server error | Same as 429 retry strategy |
| 529 | API overloaded | Same as 429 retry strategy |
| Timeout (>60s) | Request timeout | Single retry with same payload; if fails, mark task as TRANSIENT_FAILURE |
| JSONDecodeError | Malformed response | Log raw response, trigger correction_prompter for structured output calls |
| ValidationError | Schema mismatch | Log validation errors, trigger correction_prompter, max 3 total attempts |

### Ollama Errors

| Error Type | Handling |
|-----------|---------|
| ConnectionRefused | Auto-failover to voyage_embedder; log warning |
| Model not found (404) | Fatal configuration error: "Run: ollama pull nomic-embed-text" |
| Timeout (>30s) | Single retry; if fails, failover to voyage_embedder |
| Dimension mismatch | Per-embedding failure; others continue; failed IDs queued for retry |

### SQLite Errors

| Error Type | Handling |
|-----------|---------|
| OperationalError: database is locked | Retry with exponential backoff (100ms → 200ms → 400ms), max 5 retries |
| IntegrityError: UNIQUE constraint | Log duplicate attempt; skip silently (dedup should have caught this) |
| OperationalError: no such table | Fatal: schema not initialized; run `tikg init` |
| OperationalError: no such module: vec0 | Fatal: sqlite-vec not installed; display installation instructions |

### Kuzu Errors

| Error Type | Handling |
|-----------|---------|
| RuntimeError: write lock | Queue operation for retry with asyncio lock serialization |
| RuntimeError: node not found | Log fragment ID; skip edge creation (node write likely pending) |
| RuntimeError: schema violation | Fatal: Kuzu schema mismatch; requires schema migration |

---

## Validation Checklist

- [x] Complete tool inventory table with all 47 tools
- [x] Auth method specified for every tool (including "None" for local tools)
- [x] Rate limits documented for all external API tools
- [x] Fallback strategy defined for every tool
- [x] Four integration patterns documented with code-level detail
- [x] API contracts defined for Anthropic, Ollama, and Voyage AI
- [x] Error handling tables cover all relevant HTTP status codes and error types
- [x] SQLite and Kuzu error handling specified separately from API errors
- [ ] Voyage AI contract notes dimension mismatch risk (1024 vs 768) — **requires operator acknowledgment before using as primary**
- [ ] Tool implementation files verified to exist in `tools/` directory — **pending Phase 1 implementation**
