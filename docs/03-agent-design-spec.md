# 03 — Agent Design Specification

**Project:** Time-Indexed Knowledge Graph (TIKG)
**Version:** 1.0
**Date:** March 2026
**Status:** COMPLETE

---

## Agent Roster

| Agent | Role | Trigger | Model |
|-------|------|---------|-------|
| SupervisorAgent | Orchestrate all pipelines; decompose tasks into DAGs; dispatch, monitor, assemble | Every incoming request | claude-sonnet-4 |
| ParserAgent | Normalize raw exports to internal Conversation schema; deduplicate | INGEST task, Stage 1 | Deterministic (LLM fallback for unknown formats) |
| SegmentationAgent | Split conversations into semantically coherent DiscussionBlocks | INGEST task, Stage 2 | Heuristic (claude-haiku-4 fallback) |
| FragmentationAgent | Extract atomic knowledge fragments from DiscussionBlocks | INGEST task, Stage 3 | claude-sonnet-4 |
| MetadataAgent | Classify domain, project, tags; deduplicate against existing fragments | INGEST task, Stage 4a | claude-haiku-4 |
| EmbeddingAgent | Generate and store 768-dim fragment embeddings | INGEST task, Stage 4b | nomic-embed-text (Ollama) |
| RelationshipAgent | Detect and write typed semantic edges between fragments | Post-storage, async | claude-sonnet-4 |
| RetrievalAgent | Execute hybrid search (vector + FTS + graph) and rank results | QUERY task | Deterministic (no LLM) |
| SynthesisAgent | Synthesize grounded responses from retrieved fragments | QUERY task, post-retrieval | claude-sonnet-4 (streaming) |
| InsightAgent | Cluster analysis, gap detection, pattern synthesis | ANALYZE task / scheduler | claude-sonnet-4 |

---

## Per-Agent Specifications

Each executor agent below is documented with: Purpose, Inputs, Outputs, Tools Available, Failure Modes, and Escalation Path. All agents are stateless between calls and communicate exclusively through the SupervisorAgent using typed `AgentTask` / `AgentResult` Pydantic models.

---

## SupervisorAgent

### Purpose
Central orchestrator. Receives all incoming tasks, decomposes them into dependency-ordered DAGs, dispatches sub-tasks to executor agents, monitors execution, handles failures, and assembles final results. The only agent with cross-pipeline visibility.

### Inputs
```
request_id:           str
task_type:            INGEST | QUERY | SYNTHESIZE | ANALYZE
payload:              dict  (task-specific content)
priority:             int   (1–10)
execution_strategy:   FAIL_FAST | FAIL_SLOW | RETRY_ALL
requester:            "cli" | "web_api" | "scheduled_job"
session_id:           str | None
```

### Outputs
```
request_id:           str
status:               COMPLETE | PARTIAL | FAILED
pipeline_type:        TaskType
sub_task_results:     list[AgentResult]
final_output:         dict  (pipeline-specific assembled result)
total_duration_ms:    int
total_token_cost:     TokenCost
fragments_processed:  int
errors:               list[PipelineError]
```

### Tools Available
- `task_dag_builder` — construct dependency graph from task list
- `agent_dispatcher` — dispatch typed tasks to executor agents with concurrency control
- `ingestion_progress_reader` — query resume checkpoint for interrupted runs
- `agent_log_writer` — write execution records to agent_logs table
- `pipeline_status_streamer` — emit SSE progress events to interface
- `token_cost_tracker` — accumulate token usage and convert to USD estimate

### Failure Modes
- **DAG construction failure:** Circular dependency in task list → caught at plan time, surfaced as configuration error
- **Cascading agent failures:** Critical early-stage agent fails → Supervisor detects null inputs to downstream agents, aborts early rather than cascading
- **Concurrency deadlock:** Semaphore misconfiguration blocks dispatch indefinitely → mitigated by per-dispatch timeout
- **Partial assembly corruption:** Mix of success/failure results assembled into incoherent output → explicit status tracking on every sub-task prevents silent corruption

### Escalation Path
SupervisorAgent is the root. Escalation goes to the interface layer (CLI error output / API error response). No upstream agent to escalate to.

---

## ParserAgent

### Purpose
Normalize raw AI platform conversation exports to the canonical TIKG Conversation schema. Act as deduplication gatekeeper — reject already-ingested conversations before any LLM cost is incurred.

### Inputs
```
source_path:      str   (path to ZIP or JSON file)
source_format:    AUTO_DETECT | CLAUDE | CHATGPT
run_id:           str
dedup_strategy:   SKIP_EXISTING | OVERWRITE | MERGE
```

### Outputs
```
conversations:           list[Conversation]   (normalized, deduplicated)
skipped_duplicates:      list[str]            (conversation IDs)
rejected_conversations:  list[RejectedConversation]
parsing_report:          ParsingReport        (counts, format detected, errors)
```

### Tools Available
- `file_extractor` — read ZIP archives and JSON files
- `format_detector` — identify source platform from file structure
- `conversation_hasher` — generate stable content-based dedup hash
- `conversation_db_checker` — query conversations table for existing IDs
- `conversation_writer` — write validated records to SQLite + processed file store

### Failure Modes
- **Malformed archive:** ZIP corrupt or truncated → extraction error, file skipped, alert surfaced
- **Unknown format:** Unrecognized export format + LLM fallback fails → UNKNOWN_FORMAT rejection, user prompted to specify format
- **All duplicates:** Entire export already ingested → empty conversation list with ALREADY_INGESTED status (not an error)
- **Timestamp parse failure:** Non-standard datetime format → multiple pattern attempts, fallback to epoch zero with warning

### Escalation Path
Returns parsing errors to SupervisorAgent with full detail. SupervisorAgent applies execution_strategy (FAIL_FAST skips entire run; FAIL_SLOW continues with successfully parsed conversations).

---

## SegmentationAgent

### Purpose
Split a normalized Conversation into semantically coherent DiscussionBlocks. Each block is a topically unified segment of 500–4,000 tokens suitable for LLM-based fragment extraction. Prevents fragmentation of ideas at arbitrary token boundaries.

### Inputs
```
conversation:          Conversation
target_block_tokens:   int  (default: 3000)
max_block_tokens:      int  (default: 4000)
min_block_tokens:      int  (default: 500)
```

### Outputs
```
conversation_id:       str
blocks:                list[DiscussionBlock]
segmentation_method:   "rule_based" | "llm_assisted" | "hybrid"
```

### Tools Available
- `token_counter` — estimate token counts per message (tiktoken)
- `topic_shift_detector` — score message boundaries for topic shift probability
- `block_size_validator` — enforce min/max block token constraints
- `block_topic_summarizer` — extract brief topic label from block content

### Failure Modes
- **Single-message overflow:** One message > 4,000 tokens (e.g., large code paste) → treated as its own block, flagged OVERSIZED
- **Pathological conversation:** Rapid single-sentence exchanges with no topic coherence → produces many small blocks, merged to minimum size
- **LLM fallback produces invalid boundaries:** LLM suggests non-existent message indices → caught by boundary validation

### Escalation Path
Returns SegmentationOutput with all blocks and method used. If all blocks fail validation, returns empty blocks list with error reason. SupervisorAgent skips fragmentation for this conversation and logs.

---

## FragmentationAgent

### Purpose
The most intellectually significant agent in the system. Extracts atomic, self-contained knowledge fragments from DiscussionBlocks using LLM-based semantic analysis. Fragment quality at this stage determines the quality of every downstream operation.

### Inputs
```
block:                          DiscussionBlock
extraction_prompt_version:      str   (e.g., "v1.0")
model:                          str
existing_fragment_summaries:    list[str]  (dedup hints)
```

### Outputs
```
block_id:              str
fragments:             list[RawFragment]
extraction_metadata:   ExtractionMetadata  (model, tokens, duration, confidence stats)
```

### Tools Available
- `llm_caller` — primary extraction call to claude-sonnet-4 with structured output prompt
- `schema_validator` — validate LLM JSON output against FragmentationOutput Pydantic model
- `correction_prompter` — build corrective re-prompt when schema validation fails
- `rule_based_fallback_extractor` — heuristic extraction when LLM fails after max retries
- `intra_block_deduplicator` — remove near-identical fragments within a single block

### Failure Modes
- **Persistent schema validation failure:** LLM returns malformed JSON after 3 attempts → fallback extractor invoked, fragments marked LOW_QUALITY
- **Fragment inflation:** LLM extracts > 15 fragments per 1,000 input tokens → density check triggers re-extraction with "prefer fewer, higher-quality" instruction
- **Empty extraction:** LLM returns zero fragments for a non-trivial block → logged as TRANSACTIONAL_BLOCK, skipped (not an error)
- **Fragment conflation:** Two ideas merged into one fragment → mitigated by prompt engineering; flagged in quarterly human audit

### Escalation Path
After max retries, returns partial output with fallback fragments and error metadata. SupervisorAgent logs LOW_QUALITY_FRAGMENT_WARNING and continues pipeline.

---

## MetadataAgent

### Purpose
Transform RawFragments into fully-classified, storage-ready EnrichedFragments. Assigns authoritative domain labels, project associations, and semantic tags from controlled vocabularies. Performs the critical cross-store semantic deduplication check.

### Inputs
```
fragments:                  list[RawFragment]
conversation:               Conversation
domain_taxonomy:            list[str]
project_registry:           list[Project]
dedup_similarity_threshold: float  (default: 0.92)
```

### Outputs
```
enriched_fragments:   list[EnrichedFragment]  # includes data_class, schema_version,
                                              # needs_reindex on every fragment (v1.1)
dedup_report:         DedupReport  (merged/rejected counts)
data_class_summary:   dict[DataClass, int]    # count per class for tikg stats display
```

### Tools Available
- `domain_classifier` — keyword matching + LLM fallback for domain assignment
- `project_classifier` — keyword matching against project registry
- `tag_normalizer` — standardize tags to controlled vocabulary, remove synonyms
- `data_class_classifier` — assigns `DataClass` (PUBLIC / PERSONAL / CLINICAL) using pattern matching against `CLINICAL_PATTERNS` in `core/constants.py`; defaults to PERSONAL when uncertain. CLINICAL is over-assigned rather than under-assigned (conservative). See `04-data-specification.md` for classification guidance.
- `semantic_deduplicator` — vec0 similarity check + LLM confirmation for near-duplicates
- `temporal_hierarchy_builder` — build year/month/week/day from timestamp
- `fragment_id_generator` — assign permanent KF_{uuid4} IDs

### Failure Modes
- **Taxonomy drift:** Fragment domain not in current taxonomy → assigned UNKNOWN_DOMAIN, logged for taxonomy review
- **DataClass misclassification (under):** Clinical fragment incorrectly assigned PERSONAL → embedding_router allows external API transmission. Mitigation: CLINICAL pattern matching is tuned to over-classify; user can manually override via `tikg tag --data-class CLINICAL`
- **DataClass misclassification (over):** General medical knowledge assigned CLINICAL → fragment stored with Ollama-only embedding; no functional impact (retrieval still works, just costs no external API call). Acceptable false positive.
- **False positive dedup:** Two distinct fragments incorrectly merged → mitigated by LLM confirmation step above 0.92 threshold
- **False negative dedup:** Paraphrased duplicates fall below threshold → acceptable; insight analysis detects suspicious clusters later

### Escalation Path
Returns enriched fragments with any classification failures noted in metadata. Fragments with UNKNOWN_DOMAIN still proceed to storage — classification failure does not block ingestion.

---

## EmbeddingAgent

### Purpose
Generate dense vector embeddings for fragments and write them to the vec0 store. Enforces embedding model consistency — every fragment in the store must use the same model version.

### Inputs
```
fragments:       list[EnrichedFragment | RawFragment]
embedding_model: EmbeddingModel
batch_size:      int  (default: 32)
```

### Outputs
```
fragment_embeddings:   list[FragmentEmbedding]
failed_fragment_ids:   list[str]
model_used:            str
model_version:         str
total_tokens:          int
duration_ms:           int
```

### Tools Available
- `embedding_batcher` — construct optimal embedding input strings ("{type}: {summary}. {content}")
- `ollama_embedder` — call local Ollama API for nomic-embed-text embeddings (primary)
- `voyage_embedder` — call Voyage AI API (fallback when Ollama unavailable)
- `embedding_validator` — verify dimensionality (768), detect zero-vectors and NaN
- `vec0_writer` — write validated embeddings to SQLite vec0 virtual table

### Failure Modes
- **Ollama unavailable:** Connection refused → automatic failover to Voyage AI
- **Both providers unavailable:** Fragments stored without embeddings (keyword-searchable only), queued for re-embedding
- **Model version drift:** New embeddings use different model than existing corpus → version mismatch detected, operator warned, ingestion blocked until resolved
- **Zero vector returned:** Model returns all-zeros → detected by validator, fragment added to failed_ids

### Escalation Path
Returns partial output with failed_fragment_ids. SupervisorAgent re-queues failed fragments for retry. After max retries, stores fragments without embeddings and flags for manual re-embedding.

---

## RelationshipAgent

### Purpose
Detect and create typed semantic edges between fragments in the Kuzu knowledge graph. Runs asynchronously after core ingestion — does not block pipeline completion. Transforms the flat fragment collection into a traversable knowledge network.

### Inputs
```
new_fragment_ids:              list[str]
similarity_threshold:          float  (default: 0.75)
max_candidates_per_fragment:   int    (default: 10)
relationship_types:            list[str]
```

### Outputs
```
relationships_created:   list[Relationship]
candidates_evaluated:    int
relationships_rejected:  int
duration_ms:             int
```

Relationship types: `RELATES_TO`, `BUILDS_ON`, `CONTRADICTS`, `EXPANDS`, `USED_IN`, `INSPIRED_BY`, `PREREQUISITE`, `EXEMPLIFIES`

### Tools Available
- `similarity_candidate_finder` — vec0 ANN search for nearest neighbors above threshold
- `existing_edge_checker` — Kuzu query to prevent duplicate edges
- `relationship_classifier_llm` — LLM classification of relationship type for candidate pairs
- `kuzu_edge_writer` — write typed edges with weight and rationale to Kuzu

### Failure Modes
- **Relationship explosion:** Batch of highly similar fragments generates thousands of candidates → capped by max_candidates_per_fragment and batch rate limiting
- **LLM relationship hallucination:** LLM creates relationship between unrelated fragments → mitigated by weight threshold (< 0.6 not written) and required rationale sentence
- **Graph write failure:** Kuzu transaction error → rolled back, entire batch re-queued

### Escalation Path
Relationship failures are non-blocking — logged and reported to SupervisorAgent but do not fail the ingestion run. Missing relationships are a quality issue, not a correctness issue.

---

## RetrievalAgent

### Purpose
Execute hybrid search across the full fragment corpus and return a ranked, unified fragment set for synthesis. Combines vector similarity, BM25 full-text search, and graph-expanded discovery. No LLM reasoning — entirely deterministic.

### Inputs
```
query:               str
filters:             RetrievalFilters | None  (date, domain, project, type)
top_k:               int  (default: 15)
vector_candidates:   int  (default: 20)
fts_candidates:      int  (default: 20)
graph_expansion_hops: int (default: 2)
session_context:     list[str] | None  (already-seen fragment IDs)
```

### Outputs
```
query:               str
fragments:           list[RankedFragment]  (with vector_score, fts_score, graph_score, fusion_score)
retrieval_metadata:  RetrievalMetadata    (counts, latency, coverage estimate)
```

### Tools Available
- `query_embedder` — embed query using same model as corpus (critical: must match)
- `vector_searcher` — ANN search against vec0 table
- `fts_searcher` — BM25 search against fragments_fts FTS5 table
- `graph_expander` — Kuzu 2-hop neighbor traversal from top vector results
- `hybrid_ranker` — Reciprocal Rank Fusion across all three ranked lists
- `fragment_hydrator` — fetch full EnrichedFragment records for final result set
- `session_deduplicator` — remove already-surfaced fragments (multi-turn sessions)

### Failure Modes
- **Zero results:** Query maps to unexplored knowledge region → returns empty set with coverage="low" (not an error; SynthesisAgent handles gracefully)
- **Score collapse:** All results have nearly identical fusion scores → fragments returned with SCORE_COLLAPSE flag; temporal order used as tiebreaker
- **Graph expansion explosion:** Highly connected seed fragment generates thousands of 2-hop neighbors → capped at 50 additional fragments regardless

### Escalation Path
RetrievalAgent always returns a result (even if empty). Empty results are communicated to SynthesisAgent which generates a "no knowledge found" response with exploration suggestions.

---

## SynthesisAgent

### Purpose
Transform retrieved fragments into a coherent, source-grounded response. Mandate: every factual claim must be attributed to a specific retrieved fragment ID. The agent must not introduce information beyond what is present in the retrieved context.

### Inputs
```
query:                str
ranked_fragments:     list[RankedFragment]
query_type:           FACTUAL | EXPLORATORY | PROJECT_SUMMARY | TIMELINE
response_format:      PROSE | STRUCTURED | BULLET | TIMELINE
session_history:      list[QueryTurn] | None
max_response_tokens:  int  (default: 1000)
```

### Outputs
```
query:               str
response:            str   (synthesized answer with inline [KF_xxxxx] citations)
citations:           list[Citation]
source_fragments:    list[str]
audit_result:        CitationAuditResult
response_confidence: float
follow_up_suggestions: list[str]
```

### Tools Available
- `context_window_assembler` — select and format fragments within token budget
- `synthesis_llm_caller` — claude-sonnet-4 call with streaming
- `citation_extractor` — parse [KF_xxxxx] references from response
- `citation_auditor` — verify each citation exists and is semantically relevant
- `follow_up_generator` — generate follow-up queries from uncited relevant fragments
- `response_streamer` — stream tokens to SSE channel as generated

### Failure Modes
- **Groundedness violation:** LLM introduces training knowledge not in fragments → post-generation audit flags uncited claims; response marked CITATION_INCOMPLETE
- **Citation hallucination:** LLM invents fragment IDs → caught by citation_auditor (ID not in retrieved set), flagged
- **Context overflow:** Too many fragments exceed token budget → assembler enforces budget; < 5 fragments triggers quality warning
- **Empty retrieval:** Zero fragments retrieved → generates "no knowledge found" response, does not hallucinate

### Escalation Path
All synthesis failures are surfaced to the user in the response metadata (audit_result fields). The response is still delivered but flagged for quality issues. No silent failures.

---

## InsightAgent

### Purpose
Proactively analyze the full knowledge graph to surface higher-order observations. Detects patterns the user didn't know to ask about: knowledge gaps, emerging project clusters, recurring themes, and intellectual evolution over time.

### Inputs
```
analysis_type:        CLUSTER | GAP | TEMPORAL | PROJECT | DIGEST
scope:                ALL | DOMAIN | PROJECT | DATE_RANGE
scope_filter:         dict   (domain name, project name, or date range)
top_k_insights:       int    (default: 10)
since_last_analysis:  datetime | None
```

### Outputs
```
analysis_type:       AnalysisType
insights:            list[Insight]  (title, description, evidence_fragments, next_steps)
supporting_fragments: list[str]
generated_at:        datetime
```

### Tools Available
- `fragment_cluster_analyzer` — HDBSCAN/k-means on fragment embeddings
- `graph_connectivity_analyzer` — Kuzu betweenness centrality, isolated nodes, SCC detection
- `temporal_pattern_analyzer` — fragment density by time period, emerging topics
- `project_aggregator` — fragment inventory by type for a specific project
- `gap_detector` — identify domains with low edge density + unanswered questions
- `insight_synthesizer_llm` — LLM synthesis of structural analysis into human-readable insights

### Failure Modes
- **Insufficient data:** < 50 fragments in scope → INSUFFICIENT_DATA result, not low-quality clusters
- **Generic insight generation:** LLM produces obvious observations → mitigated by prompt engineering + minimum insight quality score (< 0.6 suppressed)
- **Stale insight repetition:** Same insights generated repeatedly → delta analysis mode filters fragments since last run

### Escalation Path
Insights below quality threshold are suppressed, not surfaced. Analysis failures are logged but do not affect core ingestion/query functionality.

---

## Inter-Agent Communication Model

### Design Rules

1. **All communication routes through SupervisorAgent.** No executor agent calls another executor agent. FragmentationAgent never calls MetadataAgent. RetrievalAgent never calls SynthesisAgent.

2. **Communication via typed message objects only.** All inter-agent communication uses `AgentTask` (input) and `AgentResult` (output) Pydantic models. No raw dicts cross agent boundaries.

3. **Agents are stateless between calls.** The only way an agent's work persists is through the storage layer. There is no in-memory agent-to-agent state passing except via the SupervisorAgent's active DAG context.

4. **Data flows downward only within a pipeline.** No agent in stage N reads outputs from an agent in stage N+1. Circular data flows are prevented by DAG validation at plan time.

### Communication Pattern

```
TaskRouter ──► SupervisorAgent ──► ParserAgent
                              ├──► SegmentationAgent  (parallel × N conversations)
                              ├──► FragmentationAgent (parallel × 10 concurrent)
                              ├──► MetadataAgent      (parallel with EmbeddingAgent)
                              ├──► EmbeddingAgent     (parallel with MetadataAgent)
                              ├──► RelationshipAgent  (async, post-storage)
                              ├──► RetrievalAgent     (query mode)
                              ├──► SynthesisAgent     (query mode, post-retrieval)
                              └──► InsightAgent       (analysis mode / scheduler)
```

### Concurrency Controls

| Agent | Max Concurrent | Reason |
|-------|---------------|--------|
| FragmentationAgent | 10 | Anthropic API rate limit |
| MetadataAgent | 20 | LLM-bound (cheaper model) |
| EmbeddingAgent | 50 | Local Ollama, I/O bound |
| RelationshipAgent | 5 | LLM-bound + graph write contention |
| SegmentationAgent | 20 | CPU-bound, no LLM in standard path |

---

## Validation Checklist

- [x] Agent roster table lists all 10 agents with role and trigger
- [x] Every agent has: Purpose, Inputs, Outputs, Tools Available, Failure Modes, Escalation Path
- [x] All failure modes are specific (not generic "may fail")
- [x] Escalation paths describe what happens after agent failure, not just what the error is
- [x] Inter-agent communication model defines the three structural rules
- [x] Communication pattern diagram shows all agent connections
- [x] Concurrency controls table specifies limits and rationale for each agent
- [x] No agent is documented as having direct agent-to-agent communication
