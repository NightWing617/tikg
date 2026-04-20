# Pipeline Reference

## Ingestion Pipeline

Converts a raw conversation export into stored, embedded, indexed knowledge fragments.

```
Source file (ZIP / JSON)
    │
    ▼
[ParserAgent] ─── format_detector → claude_parser | chatgpt_parser
    │               Deduplication via SHA-256 content hash
    │               Output: Conversation + list[Message]
    ▼
[SegmentationAgent]
    │               token_counter + topic_shift_detector
    │               Block sizes: 500–4000 tokens
    │               Output: list[DiscussionBlock]
    ▼
[FragmentationAgent] ← max 10 concurrent
    │               Loads docs/agent_prompts/fragmentation_v1.0.md
    │               LLM: claude-sonnet-4, temp=0.1
    │               3-attempt correction loop on invalid JSON
    │               rule_based_fallback on persistent failure
    │               Output: list[RawFragment]
    ▼
[MetadataAgent]
    │               Loads docs/agent_prompts/metadata_v1.0.md
    │               LLM: claude-haiku-4, temp=0.0
    │               CLINICAL_PATTERNS regex → data_class assignment
    │               tag_normalizer, domain_classifier, project_classifier
    │               Output: list[EnrichedFragment]
    ▼
[Storage] ─────── fragment_writer → SQLite fragments table
    │               FTS5 triggers auto-sync fragments_fts
    ▼
[EmbeddingAgent]
    │               embedding_router enforces CLINICAL → Ollama only
    │               Ollama primary (768-dim) → Voyage fallback (1024-dim)
    │               vec0_writer → fragment_embeddings table
    │               CLINICAL + Ollama down → needs_reindex=1, never Voyage
    ▼
[RelationshipAgent] ─── async, fire-and-forget
                    Candidate selection via vector similarity
                    LLM: claude-sonnet-4 classifies each pair
                    kuzu_edge_writer → Kuzu graph store
```

### Checkpoints

Stage transitions write to `ingestion_progress` table:
`PARSING → SEGMENTING → FRAGMENTING → ENRICHING → STORING → EMBEDDING → RELATING → COMPLETE`

Ingestion is resumable: re-run `tikg ingest` on the same file to continue from the last checkpoint.

---

## Query Pipeline

Converts a natural language query into a grounded synthesis response.

```
User query (text)
    │
    ▼
classify_query_intent() → RetrievalMode
    │   TEMPORAL / PROJECT / SYNTHESIS / SEMANTIC
    │   Sets RRF weight profile for the mode
    ▼
[RetrievalAgent] ─── deterministic, no LLM
    │
    ├── vector_search (sqlite-vec ANN)   ─┐
    ├── fts_search (FTS5 BM25)           ─┼── parallel
    └── graph_expand (Kuzu 2-hop)        ─┘
    │
    ▼
reciprocal_rank_fusion(weights by mode)
    │   score(d) = Σ weight_i / (k + rank_i), k=60
    │   Session context filtering (multi-turn dedup)
    ▼
fragment_hydrator (batch SELECT, JSON deserialise)
    │
    ▼
[SynthesisAgent]
    │   Loads docs/agent_prompts/synthesis_v1.0.md
    │   Context window: 6000 tokens (token-budget assembly)
    │   LLM: claude-sonnet-4, temp=0.3
    │   citation_extractor + citation_auditor
    │   follow-up suggestions from uncited fragments
    ▼
SynthesisResponse (response + citations + audit_passed + coverage)
```

### Retrieval weights by mode

| Mode | Vector | FTS | Graph |
|------|--------|-----|-------|
| SEMANTIC | 0.5 | 0.3 | 0.2 |
| TEMPORAL | 0.3 | 0.2 | 0.1 |
| PROJECT | 0.4 | 0.4 | 0.2 |
| SYNTHESIS | 0.3 | 0.2 | 0.5 |

---

## Analysis Pipeline

```
[InsightAgent]
    │
    ├── _gather_analysis_data()
    │       ├── fragment type distribution
    │       ├── domain distribution (top 10)
    │       ├── find_unanswered_questions() [GAP, DIGEST]
    │       ├── find_thin_domains() [GAP, DIGEST]
    │       ├── get_fragment_density_by_month() [TEMPORAL, DIGEST]
    │       └── aggregate_project() [PROJECT, DIGEST]
    │
    ▼
LLM synthesis (claude-sonnet-4, temp=0.4)
    │   Loads docs/agent_prompts/insight_v1.0.md
    │   Filters: confidence ≥ 0.6
    │   Deduplicates vs stored insights (content_hash)
    ▼
Insights stored to `insights` table
```

---

## CLINICAL data isolation

Enforced at three independent layers:

1. **`tools/ai/embedding_router.py`** — hardcoded: CLINICAL → Ollama only, returns `None` on failure
2. **`core/models.py` EnrichedFragment validator** — raises `ValueError` if CLINICAL + non-Ollama embedding model
3. **`agents/metadata_agent.py`** — over-classifies: any clinical indicator → CLINICAL
