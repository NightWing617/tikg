# 04 — Data & Schema Specification

**Project:** Time-Indexed Knowledge Graph (TIKG)
**Version:** 1.1
**Date:** April 2026
**Status:** COMPLETE
**Changelog:** v1.1 — Added `DataClass` enum, `data_class` / `schema_version` / `needs_reindex` fields to `EnrichedFragment`; added Data Normalisation Pipeline spec; added Schema Versioning & Migration Strategy section. Resolves audit issues R1, R2, R6, R7, R10.

---

## Data Sources

| Source | Format | Ingestion Method | Frequency |
|--------|--------|-----------------|-----------|
| Claude.ai export | ZIP containing `conversations.json` | `tikg ingest <path>` | Manual, periodic |
| ChatGPT export | ZIP containing `conversations.json` (different schema) | `tikg ingest <path>` | Manual, periodic |
| Anthropic API | JSON responses | LLM calls via `llm_caller` tool | Per-agent-call |
| Ollama API | JSON response with float array | Embedding calls via `ollama_embedder` | Per-batch |
| Voyage AI API | JSON response with float array | Fallback embedding via `voyage_embedder` | On Ollama failure |
| Internal config | `core/constants.py` + `.env` | Module import | At startup |
| Agent prompts | Markdown files in `docs/agent_prompts/` | File read at agent init | At startup |

---

## Fragment Schema

See Core Schema Definitions below for the full canonical fragment schema, including RawFragment, EnrichedFragment, FragmentType taxonomy, and all lifecycle fields.

## Core Schema Definitions

### Conversation

The normalized representation of a single AI chat session.

```python
class MessageRole(str, Enum):
    HUMAN = "human"
    ASSISTANT = "assistant"
    SYSTEM = "system"

class IngestionStatus(str, Enum):
    PENDING = "PENDING"
    SEGMENTED = "SEGMENTED"
    FRAGMENTED = "FRAGMENTED"
    ENRICHED = "ENRICHED"
    EMBEDDED = "EMBEDDED"
    COMPLETE = "COMPLETE"
    FAILED = "FAILED"

class Message(BaseModel):
    message_id: str                  # MSG_{uuid4}
    conversation_id: str             # FK to Conversation
    role: MessageRole
    content: str
    created_at: datetime
    message_index: int               # 0-based position in conversation
    token_estimate: int = 0
    has_code: bool = False
    has_attachments: bool = False

class Conversation(BaseModel):
    conversation_id: str             # CONV_{sha256[:12] of content_hash}
    source_platform: str             # "claude" | "chatgpt"
    source_native_id: str            # Platform's original ID
    title: str | None = None
    created_at: datetime
    last_message_at: datetime
    message_count: int
    human_message_count: int
    assistant_message_count: int
    raw_token_estimate: int
    messages: list[Message]
    ingestion_status: IngestionStatus = IngestionStatus.PENDING
    content_hash: str                # SHA-256 of normalized message content
    estimated_domain: str | None = None
```

### DiscussionBlock

A semantically coherent segment of a conversation for LLM processing.

```python
class DiscussionBlock(BaseModel):
    block_id: str                    # {conversation_id}_block_{n:03d}
    conversation_id: str
    block_index: int
    messages: list[Message]
    msg_start_idx: int
    msg_end_idx: int
    token_estimate: int
    topic_summary: str | None = None
    estimated_domain: str | None = None
    segmentation_method: str = "rule_based"
    contains_code: bool = False
    contains_structured_data: bool = False
    topic_shift_score: float | None = None
    created_at: datetime
```

---

## Fragment Schema (TIKG-Specific)

The Knowledge Fragment is the canonical data primitive of the entire system. All downstream processing operates on fragments. This schema is authoritative — do not create alternative representations.

### Data Classification Taxonomy

Every fragment is assigned a `data_class` that governs how it may be processed and transmitted. This is a first-class field on `EnrichedFragment` — not optional metadata.

```python
class DataClass(str, Enum):
    PUBLIC   = "PUBLIC"    # General knowledge; safe to transmit to any API
    PERSONAL = "PERSONAL"  # User's own goals, reflections, strategies; transmit only via Anthropic API
    CLINICAL = "CLINICAL"  # Clinical reasoning, medical protocols, drug references;
                           # MUST NOT be transmitted to any external API for embedding.
                           # Local embedding (Ollama nomic-embed-text) ONLY.
```

**Enforcement rule:** The `EmbeddingAgent` checks `data_class` before routing to an embedding provider:
- `PUBLIC` or `PERSONAL` → `ollama_embedder` (primary) → `voyage_embedder` (fallback)
- `CLINICAL` → `ollama_embedder` ONLY. If Ollama is unavailable, fragment is queued as `needs_reindex=True` and stored without embedding rather than falling back to an external API.

**Classification guidance:**
- Any fragment containing drug names, dosages, clinical protocols, or patient-case reasoning → `CLINICAL`
- Trading strategies, financial positions, personal goals → `PERSONAL`
- System architecture knowledge, AI engineering concepts, general research → `PUBLIC`
- When uncertain → assign `PERSONAL` (conservative default)

---

### Fragment Type Taxonomy

```python
class FragmentType(str, Enum):
    # Cognitive types
    IDEA = "IDEA"
    INSIGHT = "INSIGHT"
    HYPOTHESIS = "HYPOTHESIS"
    QUESTION = "QUESTION"
    OBSERVATION = "OBSERVATION"
    STRATEGY = "STRATEGY"
    REFLECTION = "REFLECTION"
    DECISION = "DECISION"
    # Knowledge types
    CONCEPT = "CONCEPT"
    ALGORITHM = "ALGORITHM"
    CODE_CONCEPT = "CODE_CONCEPT"
    ARCHITECTURE = "ARCHITECTURE"
    DESIGN_PATTERN = "DESIGN_PATTERN"
    WORKFLOW = "WORKFLOW"
    RESEARCH_FINDING = "RESEARCH_FINDING"
    # Personal types
    GOAL = "GOAL"
    PROJECT_IDEA = "PROJECT_IDEA"
    STRATEGIC_PRIORITY = "STRATEGIC_PRIORITY"
    LONG_TERM_VISION = "LONG_TERM_VISION"
```

### RawFragment (FragmentationAgent output)

```python
class RawFragment(BaseModel):
    temp_id: str                          # RAW_{uuid4}, replaced at metadata stage
    block_id: str
    conversation_id: str
    content: str = Field(min_length=20)  # The atomic knowledge unit
    summary: str = Field(max_length=200) # One sentence
    fragment_type: FragmentType
    preliminary_tags: list[str] = Field(min_items=2, max_items=10)
    preliminary_domain: list[str] = Field(min_items=1)
    preliminary_project: list[str] = Field(default_factory=list)
    source_messages: list[int]           # Message indices that informed this
    confidence: float = Field(ge=0.0, le=1.0)
    extraction_model: str
    extraction_prompt_version: str
```

### EnrichedFragment (canonical storage schema)

```python
class TemporalHierarchy(BaseModel):
    year: int
    month: int           # 1–12
    week_of_year: int    # 1–53
    day_of_year: int     # 1–366

class EnrichedFragment(BaseModel):
    # Identity
    fragment_id: str                    # KF_{uuid4}
    temp_id: str                        # Original RawFragment temp_id
    block_id: str
    conversation_id: str
    source_platform: str

    # Schema versioning (v1.1+)
    schema_version: str = "1.1"         # Increment on any schema change. See Schema Versioning section.

    # Content
    content: str
    summary: str
    fragment_type: FragmentType

    # Classification (authoritative after MetadataAgent)
    domain: list[str]
    project: list[str]
    tags: list[str]
    data_class: DataClass = DataClass.PERSONAL  # Controls embedding routing — see DataClass enum

    # Temporal
    occurred_at: datetime               # From source conversation timestamp
    ingested_at: datetime
    temporal_hierarchy: TemporalHierarchy
    source_messages: list[int]

    # Quality
    confidence: float

    # Provenance
    extraction_model: str
    extraction_prompt_version: str
    metadata_model: str | None = None
    metadata_prompt_version: str | None = None

    # Embedding state
    embedding_model: str | None = None
    embedding_model_version: str | None = None
    is_embedded: bool = False
    needs_reindex: bool = False         # Set True when content is edited post-embedding.
                                        # Nightly reindex cron re-embeds all flagged fragments.

    # Lifecycle
    is_duplicate: bool = False
    superseded_by: str | None = None    # fragment_id of canonical version
    is_deleted: bool = False
    deleted_at: datetime | None = None
```

### FragmentEmbedding

```python
class FragmentEmbedding(BaseModel):
    fragment_id: str
    embedding: list[float]          # 768-dim for nomic-embed-text v1.5
    embedding_input: str            # The string that was embedded
    model: str
    model_version: str
    dimensions: int
    embedded_at: datetime
```

### Relationship

```python
class RelationshipType(str, Enum):
    RELATES_TO = "RELATES_TO"
    BUILDS_ON = "BUILDS_ON"
    CONTRADICTS = "CONTRADICTS"
    EXPANDS = "EXPANDS"
    USED_IN = "USED_IN"
    INSPIRED_BY = "INSPIRED_BY"
    PREREQUISITE = "PREREQUISITE"
    EXEMPLIFIES = "EXEMPLIFIES"

class RelationshipDirection(str, Enum):
    A_TO_B = "A_TO_B"
    B_TO_A = "B_TO_A"
    BIDIRECTIONAL = "BIDIRECTIONAL"

class Relationship(BaseModel):
    relationship_id: str            # REL_{uuid4}
    source_fragment_id: str
    target_fragment_id: str
    relationship_type: RelationshipType
    direction: RelationshipDirection
    weight: float = Field(ge=0.0, le=1.0)
    rationale: str                  # One sentence from LLM
    similarity_score: float         # Cosine similarity that triggered candidacy
    detected_at: datetime
    detection_model: str
    detection_prompt_version: str
```

### Insight

```python
class AnalysisType(str, Enum):
    CLUSTER = "CLUSTER"
    GAP = "GAP"
    TEMPORAL = "TEMPORAL"
    PROJECT = "PROJECT"
    DIGEST = "DIGEST"

class Insight(BaseModel):
    insight_id: str                 # INS_{uuid4}
    analysis_type: AnalysisType
    scope: str
    scope_filter: dict = {}
    title: str
    description: str
    evidence_fragments: list[str]   # Supporting fragment IDs
    actionable_next_steps: list[str]
    related_projects: list[str]
    confidence: float
    generation_model: str
    generated_at: datetime
    content_hash: str               # For deduplication against historical insights
```

---

## Pipeline Stages

### Ingestion Pipeline Stage Outputs

| Stage | Agent | Input Type | Output Type | Storage Action |
|-------|-------|-----------|-------------|---------------|
| 1. Parse | ParserAgent | Raw ZIP/JSON | list[Conversation] | Write to `conversations` + `messages` tables |
| 2. Segment | SegmentationAgent | Conversation | list[DiscussionBlock] | Write to `discussion_blocks` table |
| 3. Fragment | FragmentationAgent | DiscussionBlock | list[RawFragment] | In-memory only |
| 4a. Enrich | MetadataAgent | list[RawFragment] | list[EnrichedFragment] | In-memory only (pending storage) |
| 4b. Embed | EmbeddingAgent | list[RawFragment] | list[FragmentEmbedding] | In-memory only (pending storage) |
| 5. Store | StorageTools | EnrichedFragment + FragmentEmbedding | Persisted records | Write to `fragments`, `fragment_embeddings`, `fragments_fts`, Kuzu nodes |
| 6. Relate | RelationshipAgent | list[str] (new fragment IDs) | list[Relationship] | Write to Kuzu edges |

### Query Pipeline Stage Outputs

| Stage | Agent/Tool | Input Type | Output Type |
|-------|-----------|-----------|-------------|
| 1. Embed query | query_embedder | str | list[float] (768-dim) |
| 2a. Vector search | vector_searcher | query_embedding | list[VectorSearchResult] |
| 2b. FTS search | fts_searcher | key_terms + filters | list[FTSSearchResult] |
| 3. Graph expand | graph_expander | top-10 fragment IDs | list[str] + distance scores |
| 4. Rank fuse | hybrid_ranker | 3 ranked lists | dict[fragment_id, fusion_score] |
| 5. Hydrate | fragment_hydrator | list[str] fragment IDs | list[EnrichedFragment] |
| 6. Synthesize | SynthesisAgent | ranked fragments + query | SynthesisResponse |

---

## Validation Rules

### Fragment Validation (enforced by Pydantic + pre-storage checks)

| Field | Rule | Enforcement |
|-------|------|------------|
| content | min_length=20 | Pydantic Field constraint |
| summary | max_length=200 | Pydantic Field constraint |
| fragment_type | Must be in FragmentType enum | Pydantic validator |
| confidence | 0.0 ≤ value ≤ 1.0 | Pydantic Field(ge=0.0, le=1.0) |
| tags | 2 ≤ count ≤ 10 | Pydantic Field(min_items=2, max_items=10) |
| domain | min 1 item | Pydantic Field(min_items=1) |
| fragment_id | Must match pattern KF_[uuid4] | Regex validator |
| occurred_at | Must be in the past | Custom validator |
| is_duplicate=True | superseded_by must be non-null | Cross-field validator |
| data_class | Must be in DataClass enum | Pydantic validator |
| schema_version | Must match pattern `\d+\.\d+` | Regex validator |
| data_class=CLINICAL + is_embedded=True | embedding_model must be "nomic-embed-text" | Cross-field validator — rejects external embeddings on CLINICAL fragments |

### Embedding Validation

| Check | Rule | Action on Failure |
|-------|------|------------------|
| Dimensions | Must equal 768 | Reject, add to failed_ids |
| Zero vector | np.all(vector == 0) | Reject, add to failed_ids |
| NaN values | np.any(np.isnan(vector)) | Reject, add to failed_ids |
| Model version | Must match current config | Warn + block if mismatch |

### Deduplication Rules

| Level | Method | Threshold | Action |
|-------|--------|-----------|--------|
| Conversation | SHA-256 content hash | Exact match | Skip conversation entirely |
| Fragment (intra-block) | String similarity (Levenshtein) | > 0.90 | Merge, keep higher confidence |
| Fragment (cross-store) | Cosine similarity + LLM confirmation | > 0.92 | Mark is_duplicate=True, set superseded_by |

---

## Sample Payloads

### Sample RawFragment (JSON)

```json
{
  "temp_id": "RAW_b7e2f9a1",
  "block_id": "CONV_a1b2c3d4e5f6_block_002",
  "conversation_id": "CONV_a1b2c3d4e5f6",
  "content": "Qdrant and Weaviate represent two different architectural philosophies in vector database design. Qdrant prioritizes performance through a Rust-based implementation with payload filtering at the index level. Weaviate prioritizes schema-driven semantics with built-in vectorizer modules that abstract the embedding step.",
  "summary": "Qdrant and Weaviate differ architecturally: Qdrant optimizes via Rust and index-level filtering; Weaviate prioritizes schema semantics with integrated vectorizers.",
  "fragment_type": "INSIGHT",
  "preliminary_tags": ["vector_database", "qdrant", "weaviate", "architecture_comparison", "embedding"],
  "preliminary_domain": ["AI Engineering"],
  "preliminary_project": ["Time-Indexed Knowledge Graph"],
  "source_messages": [9, 10, 11],
  "confidence": 0.91,
  "extraction_model": "claude-sonnet-4-20250514",
  "extraction_prompt_version": "v1.0"
}
```

### Sample EnrichedFragment (JSON)

```json
{
  "fragment_id": "KF_7f3a9c2b1d4e5f6a",
  "temp_id": "RAW_b7e2f9a1",
  "block_id": "CONV_a1b2c3d4e5f6_block_002",
  "conversation_id": "CONV_a1b2c3d4e5f6",
  "source_platform": "claude",
  "content": "Qdrant and Weaviate represent two different architectural philosophies...",
  "summary": "Qdrant and Weaviate differ architecturally...",
  "fragment_type": "INSIGHT",
  "domain": ["AI Engineering", "Software Architecture"],
  "project": ["Time-Indexed Knowledge Graph"],
  "tags": ["vector_database", "qdrant", "weaviate", "architecture_comparison", "embedding", "database_selection", "performance_optimization"],
  "occurred_at": "2026-03-01T15:10:00Z",
  "ingested_at": "2026-03-10T09:15:44Z",
  "temporal_hierarchy": {"year": 2026, "month": 3, "week_of_year": 9, "day_of_year": 60},
  "source_messages": [9, 10, 11],
  "confidence": 0.91,
  "extraction_model": "claude-sonnet-4-20250514",
  "extraction_prompt_version": "v1.0",
  "metadata_model": "claude-haiku-4-5-20251001",
  "metadata_prompt_version": "v1.0",
  "embedding_model": "nomic-embed-text",
  "embedding_model_version": "v1.5",
  "is_embedded": true,
  "is_duplicate": false,
  "superseded_by": null,
  "is_deleted": false,
  "deleted_at": null
}
```

### Sample AgentTask (JSON)

```json
{
  "task_id": "TASK_d9e2f3a1b4c5",
  "request_id": "REQ_a1b2c3d4",
  "agent_type": "FRAGMENTATION",
  "priority": 7,
  "payload": {
    "block_id": "CONV_a1b2c3d4e5f6_block_002",
    "extraction_prompt_version": "v1.0",
    "model": "claude-sonnet-4-20250514"
  },
  "context": {
    "run_id": "RUN_f5e4d3c2b1",
    "conversation_id": "CONV_a1b2c3d4e5f6",
    "execution_strategy": "FAIL_SLOW"
  },
  "depends_on": ["TASK_c8b7a6f5e4"],
  "created_at": "2026-03-10T09:14:55Z",
  "timeout_seconds": 120,
  "max_retries": 3
}
```

---

## Storage Layer Mapping

| Data Object | Primary Store | Secondary Index | Notes |
|-------------|--------------|----------------|-------|
| Conversation | SQLite `conversations` table | — | Content hash for dedup |
| Message | SQLite `messages` table | — | FK to conversation |
| DiscussionBlock | SQLite `discussion_blocks` table | — | Preserved for re-extraction |
| EnrichedFragment | SQLite `fragments` table | FTS5 `fragments_fts` | JSON arrays for domain/project/tags |
| FragmentEmbedding | sqlite-vec `fragment_embeddings` (vec0) | HNSW index (automatic) | 768-dim float32 |
| Relationship | Kuzu graph edges | — | 8 typed edge tables |
| Fragment node | Kuzu `Fragment` node table | — | Minimal fields: id, type, summary |
| Concept node | Kuzu `Concept` node table | — | From tag vocabulary |
| Project node | Kuzu `Project` node table | — | From project registry |
| Domain node | Kuzu `Domain` node table | — | From domain taxonomy |
| IngestionRun | SQLite `ingestion_runs` table | — | Stats updated on completion |
| IngestionProgress | SQLite `ingestion_progress` table | — | Per-conversation checkpointing |
| AgentLog | SQLite `agent_logs` table | — | Full execution trace |
| Session | SQLite `sessions` table | — | Multi-turn query state |
| Insight | SQLite `insights` table | — | Content hash for dedup |
| Processed conversation | `data/processed/{conversation_id}.json` | — | Normalized JSON backup |
| Raw export | `data/raw/{filename}` | — | Original, never modified |
| Obsidian export | `data/exports/fragments/{fragment_id}.md` | — | Optional sync target |

---

---

## Data Normalisation Pipeline

Raw ChatGPT/Claude exports contain nested JSON structures, markdown artefacts, code blocks, and inconsistent whitespace. Before fragment extraction, all content passes through a four-stage normalisation pipeline implemented in `ingestion/normaliser.py`.

**This pipeline is a pre-processing step that runs before `SegmentationAgent`.** It operates on the `content` field of each `Message` in a `Conversation`.

| Stage | What It Does | Key Rules |
|-------|-------------|-----------|
| **1. Extract** | Parse `conversations.json`. Walk `mapping` graph (ChatGPT) or `chat_messages` array (Claude). Emit canonical `Message` objects with `role`, `content`, `created_at`, `message_index`. | Preserve source timestamps with millisecond precision. Never modify `conversation_id` or `message_id` after assignment. |
| **2. Clean** | Strip HTML entities, collapse whitespace, remove zero-width characters, normalise line endings. Remove markdown fences from code blocks (store code separately). Apply PII scrubber (`presidio-analyzer`) in `PERSONAL`/`CLINICAL` mode. | PII scrubbing is advisory (does not block ingestion) but flags messages with `has_pii_candidates=True`. Never modify original raw export — normalisation operates on a copy. |
| **3. De-duplicate** | SHA-256 hash of normalised message content (not raw) to detect exact-match duplicates across exports. Levenshtein similarity > 0.95 flags near-duplicates for manual review. | Deduplication is at conversation level (see `conversation_hasher`). Message-level dedup within a conversation is handled by `intra_block_deduplicator`. |
| **4. Segment** | Chunking for LLM extraction: 500–4,000 tokens per `DiscussionBlock`. Respects message boundaries — never splits mid-message. Topic-shift heuristic places boundaries at natural transition points. | Overlapping context window: 2 messages from previous block included as context-only (not extracted). This prevents ideas that span a block boundary from being split. |

### Code Block Handling

Code blocks are extracted from message content before embedding and stored separately:

```python
class ExtractedCodeBlock(BaseModel):
    block_id: str                   # Parent DiscussionBlock
    conversation_id: str
    language: str | None            # From fenced code block hint (```python, etc.)
    content: str                    # Raw code
    char_count: int
    extracted_at: datetime
```

The corresponding `FragmentType.CODE_CONCEPT` fragment captures the architectural concept the code demonstrates — not the code text itself.

---

## Schema Versioning & Migration Strategy

### Why Versioning Is Required

As the corpus grows and understanding of the domain deepens, schema changes will be necessary (new fields, changed enums, updated validation rules). Without a versioning contract, schema changes silently corrupt existing queries and retrieval.

**Rule:** Every `EnrichedFragment` carries a `schema_version` field. Every schema change increments this version. Downstream code that reads fragments must handle version differences gracefully.

### Version Semantics

| Change Type | Version Impact | Backward Compatible? | Action Required |
|-------------|---------------|---------------------|----------------|
| Add optional field with default | Minor (1.0 → 1.1) | Yes — old fragments read fine | Backfill default via migration script |
| Add required field | Major (1.x → 2.0) | No | Migration script + re-extraction for affected fragments |
| Rename or remove field | Major (1.x → 2.0) | No | Migration script mandatory before any read operation |
| Change enum values | Major (1.x → 2.0) | No | Migration script + re-classify affected fragments |
| Change validation rules (tighter) | Minor (1.0 → 1.1) | Yes | Existing fragments flagged as `needs_review=True` if they fail new rules |

### Current Version: 1.1

| Field | Added In | Notes |
|-------|---------|-------|
| `schema_version` | 1.1 | Self-referential versioning field |
| `data_class` | 1.1 | PERSONAL default; CLINICAL blocks external embedding |
| `needs_reindex` | 1.1 | Dirty flag for nightly re-embedding cron |

### Migration File Convention

```
storage/migrations/
  001_initial.sql              # Schema v1.0 — initial tables
  002_add_data_class.sql       # Schema v1.1 — adds data_class, schema_version, needs_reindex
  003_future_change.sql        # Template for next change
```

Each migration file:
1. Runs the `ALTER TABLE` / `CREATE TABLE` SQL
2. Backfills default values for existing rows
3. Updates `schema_migrations` tracking table

### Migration 002: v1.0 → v1.1 (Apply to existing deployments)

```sql
-- storage/migrations/002_add_data_class.sql

ALTER TABLE fragments ADD COLUMN data_class TEXT NOT NULL DEFAULT 'PERSONAL';
ALTER TABLE fragments ADD COLUMN schema_version TEXT NOT NULL DEFAULT '1.1';
ALTER TABLE fragments ADD COLUMN needs_reindex INTEGER NOT NULL DEFAULT 0;

-- Track schema migration
CREATE TABLE IF NOT EXISTS schema_migrations (
    version     TEXT PRIMARY KEY,
    applied_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    description TEXT
);

INSERT OR IGNORE INTO schema_migrations (version, description)
VALUES ('1.1', 'Added data_class, schema_version, needs_reindex to fragments');
```

### Re-indexing Strategy (Nightly Cron)

When fragment content is edited post-embedding (e.g., after prompt refinement), `needs_reindex` is set to `True`. A scheduled job re-embeds these fragments:

```bash
# Add to crontab or n8n scheduled job at 02:00 daily
TIKG_ENV=production tikg maintenance reindex-dirty

# This command:
# 1. Queries fragments WHERE needs_reindex=1 LIMIT 500
# 2. Re-generates embeddings using current embedding_model config
# 3. Updates fragment_embeddings table
# 4. Sets needs_reindex=0, records new embedding_model_version
# 5. Logs reindex count to agent_logs
```

**CLINICAL exemption:** `CLINICAL` fragments where Ollama was unavailable at storage time are also queued with `needs_reindex=True`. The nightly job retries these with Ollama only — never falls back to external API.

---

## Validation Checklist

- [x] All data sources listed with format, method, and frequency
- [x] All core schema classes defined with field names, types, and constraints
- [x] Fragment schema is complete and includes all lifecycle fields
- [x] Fragment type taxonomy is exhaustive (19 types across 3 categories)
- [x] All pipeline stages mapped with input/output types and storage actions
- [x] Validation rules table covers all critical field constraints
- [x] Deduplication rules defined at conversation, intra-block, and cross-store levels
- [x] Sample payloads provided for RawFragment, EnrichedFragment, and AgentTask
- [x] Storage layer mapping covers every data object and its destination
- [x] Embedding validation rules explicitly include zero-vector and NaN checks
- [x] DataClass enum defined with CLINICAL embedding routing rules (v1.1)
- [x] schema_version, data_class, needs_reindex added to EnrichedFragment (v1.1)
- [x] Data Normalisation Pipeline spec covers 4 stages with code block handling
- [x] Schema Versioning section defines major vs minor semantics, migration file convention, and v1.0→v1.1 migration SQL
- [x] Re-indexing strategy (nightly cron + CLINICAL exemption) documented
- [x] Cross-field validator for CLINICAL + is_embedded blocks external embedding in fragment schema
