# TIKG — Claude Code Full Build Prompt
# Deliver this verbatim to Claude Code (Opus 4.6) with --dangerously-skip-permissions

---

You are Claude Code operating in autonomous build mode. Execute every instruction in this prompt without pausing for clarification. Make reasonable assumptions where gaps exist, document them inline as `# ASSUMPTION:` comments, and prefer working code over theoretical completeness. Build the entire system in a single execution pass.

---

## MISSION

Build a production-ready **Time-Indexed Knowledge Graph (TIKG)** system — a multi-agent AI pipeline that converts exported AI conversations (Claude.ai, ChatGPT) into atomic knowledge fragments, stores them in a hybrid vector + graph database, and enables semantic retrieval and AI-driven synthesis. The system must be fully functional with mock data before any real exports are added.

**Primary user:** A medical doctor and AI systems builder (single-user, local-first, privacy-critical).

**Non-negotiable constraint:** Fragments classified as `CLINICAL` must NEVER be transmitted to any external embedding API. This is enforced in code, not configuration.

---

## EXECUTION SEQUENCE

Build in this exact order. Do not skip phases. Complete each phase fully before starting the next.

```
Phase 0: Repo scaffold + schemas + SQL + config
Phase 1: Tool layer (all discrete tool functions)
Phase 2: Agent implementations (all 10 agents)
Phase 3: Orchestration (SupervisorAgent + pipeline DAGs)
Phase 4: CLI interface (Typer + Rich)
Phase 5: Test scaffold + mock fixtures + smoke test
Phase 6: Documentation (README, INSTALL, PIPELINE, USAGE, ARCHITECTURE)
Phase 7: Final validation run
```

---

## PHASE 0 — REPOSITORY SCAFFOLD

### 0.1 Create directory structure

```
tikg/
├── core/
│   ├── __init__.py
│   ├── models.py
│   ├── config.py
│   └── constants.py
├── ingestion/
│   ├── __init__.py
│   ├── parsers/
│   │   ├── __init__.py
│   │   ├── claude_parser.py
│   │   └── chatgpt_parser.py
│   ├── normaliser.py
│   └── segmenter.py
├── agents/
│   ├── __init__.py
│   ├── parser_agent.py
│   ├── segmentation_agent.py
│   ├── fragmentation_agent.py
│   ├── metadata_agent.py
│   ├── embedding_agent.py
│   ├── relationship_agent.py
│   ├── retrieval_agent.py
│   ├── synthesis_agent.py
│   └── insight_agent.py
├── tools/
│   ├── __init__.py
│   ├── ai/
│   │   ├── __init__.py
│   │   ├── llm_caller.py
│   │   ├── ollama_embedder.py
│   │   ├── voyage_embedder.py
│   │   ├── embedding_router.py
│   │   └── query_embedder.py
│   ├── io/
│   │   ├── __init__.py
│   │   ├── file_extractor.py
│   │   └── format_detector.py
│   ├── nlp/
│   │   ├── __init__.py
│   │   ├── token_counter.py
│   │   ├── topic_shift_detector.py
│   │   ├── schema_validator.py
│   │   ├── tag_normalizer.py
│   │   ├── citation_extractor.py
│   │   └── citation_auditor.py
│   ├── search/
│   │   ├── __init__.py
│   │   ├── vector_searcher.py
│   │   ├── fts_searcher.py
│   │   ├── graph_expander.py
│   │   └── hybrid_ranker.py
│   ├── storage/
│   │   ├── __init__.py
│   │   ├── fragment_writer.py
│   │   ├── vec0_writer.py
│   │   ├── kuzu_edge_writer.py
│   │   └── fragment_hydrator.py
│   └── analysis/
│       ├── __init__.py
│       ├── clusterer.py
│       ├── connectivity.py
│       ├── temporal.py
│       ├── project_aggregator.py
│       └── gap_detector.py
├── orchestration/
│   ├── __init__.py
│   ├── supervisor.py
│   ├── task_router.py
│   ├── pipeline.py
│   ├── query_pipeline.py
│   └── analysis_pipeline.py
├── storage/
│   ├── __init__.py
│   ├── db.py
│   ├── graph_store.py
│   └── migrations/
│       ├── 001_initial.sql
│       └── 002_add_data_class.sql
├── interfaces/
│   ├── __init__.py
│   ├── cli/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── ingest_cmd.py
│   │   ├── query_cmd.py
│   │   ├── insight_cmd.py
│   │   ├── stats_cmd.py
│   │   └── maintenance_cmd.py
│   └── obsidian_sync/
│       ├── __init__.py
│       └── exporter.py
├── docs/
│   └── agent_prompts/
│       ├── fragmentation_v1.0.md
│       ├── metadata_v1.0.md
│       ├── relationship_v1.0.md
│       ├── synthesis_v1.0.md
│       └── insight_v1.0.md
├── tests/
│   ├── conftest.py
│   ├── fixtures/
│   │   ├── conversations/
│   │   │   ├── fixture_01_technical.json
│   │   │   ├── fixture_02_clinical.json
│   │   │   └── fixture_03_trading.json
│   │   └── llm_responses/
│   │       ├── fragmentation_valid.json
│   │       ├── fragmentation_empty.json
│   │       └── metadata_valid.json
│   ├── unit/
│   │   ├── test_models.py
│   │   ├── test_parsers.py
│   │   ├── test_segmenter.py
│   │   └── test_tools.py
│   └── integration/
│       ├── test_ingestion_pipeline.py
│       └── test_retrieval_pipeline.py
├── tools_scripts/
│   └── validate_specs.py
├── pyproject.toml
├── .env.example
├── .env.development
├── .gitignore
├── README.md
├── INSTALL.md
├── PIPELINE.md
├── USAGE.md
└── ARCHITECTURE.md
```

### 0.2 pyproject.toml

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "tikg"
version = "1.1.0"
description = "Time-Indexed Knowledge Graph — personal cognitive infrastructure"
requires-python = ">=3.12"
dependencies = [
    "anthropic>=0.40.0",
    "pydantic>=2.6.0",
    "pydantic-settings>=2.2.0",
    "typer>=0.12.0",
    "rich>=13.7.0",
    "tiktoken>=0.6.0",
    "httpx>=0.27.0",
    "sqlite-vec>=0.1.0",
    "kuzu>=0.4.0",
    "numpy>=1.26.0",
    "scikit-learn>=1.4.0",
    "tenacity>=8.2.0",
    "python-dotenv>=1.0.0",
    "python-dateutil>=2.9.0",
    "presidio-analyzer>=2.2.0",
    "presidio-anonymizer>=2.2.0",
    "spacy>=3.7.0",
]

[project.optional-dependencies]
web = ["fastapi>=0.110.0", "uvicorn>=0.27.0", "sse-starlette>=1.8.0"]
test = [
    "pytest>=8.0.0",
    "pytest-asyncio>=0.23.0",
    "pytest-cov>=4.1.0",
    "pytest-timeout>=2.3.0",
    "respx>=0.21.0",
]

[project.scripts]
tikg = "interfaces.cli.main:app"

[tool.hatch.build.targets.wheel]
packages = ["core", "ingestion", "agents", "tools", "orchestration", "storage", "interfaces"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
markers = ["e2e: end-to-end tests requiring Ollama"]

[tool.ruff]
line-length = 100
target-version = "py312"
```

### 0.3 core/models.py — complete Pydantic schema (authoritative, copy exactly)

```python
"""
core/models.py — TIKG canonical data models v1.1
All inter-agent communication uses these types exclusively.
"""
from __future__ import annotations
import json
from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator, model_validator


# ─── Enums ────────────────────────────────────────────────────────────────────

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

class DataClass(str, Enum):
    PUBLIC   = "PUBLIC"    # Safe for any API
    PERSONAL = "PERSONAL"  # Anthropic API only
    CLINICAL = "CLINICAL"  # Ollama local ONLY — never external embedding

class FragmentType(str, Enum):
    # Cognitive
    IDEA = "IDEA"; INSIGHT = "INSIGHT"; HYPOTHESIS = "HYPOTHESIS"
    QUESTION = "QUESTION"; OBSERVATION = "OBSERVATION"; STRATEGY = "STRATEGY"
    REFLECTION = "REFLECTION"; DECISION = "DECISION"
    # Knowledge
    CONCEPT = "CONCEPT"; ALGORITHM = "ALGORITHM"; CODE_CONCEPT = "CODE_CONCEPT"
    ARCHITECTURE = "ARCHITECTURE"; DESIGN_PATTERN = "DESIGN_PATTERN"
    WORKFLOW = "WORKFLOW"; RESEARCH_FINDING = "RESEARCH_FINDING"
    # Personal
    GOAL = "GOAL"; PROJECT_IDEA = "PROJECT_IDEA"
    STRATEGIC_PRIORITY = "STRATEGIC_PRIORITY"; LONG_TERM_VISION = "LONG_TERM_VISION"

class RelationshipType(str, Enum):
    RELATES_TO = "RELATES_TO"; BUILDS_ON = "BUILDS_ON"
    CONTRADICTS = "CONTRADICTS"; EXPANDS = "EXPANDS"
    USED_IN = "USED_IN"; INSPIRED_BY = "INSPIRED_BY"
    PREREQUISITE = "PREREQUISITE"; EXEMPLIFIES = "EXEMPLIFIES"

class RelationshipDirection(str, Enum):
    A_TO_B = "A_TO_B"; B_TO_A = "B_TO_A"; BIDIRECTIONAL = "BIDIRECTIONAL"

class RetrievalMode(str, Enum):
    SEMANTIC = "SEMANTIC"; TEMPORAL = "TEMPORAL"
    PROJECT = "PROJECT"; SYNTHESIS = "SYNTHESIS"

class AnalysisType(str, Enum):
    CLUSTER = "CLUSTER"; GAP = "GAP"; TEMPORAL = "TEMPORAL"
    PROJECT = "PROJECT"; DIGEST = "DIGEST"

class TaskType(str, Enum):
    INGEST = "INGEST"; QUERY = "QUERY"; SYNTHESIZE = "SYNTHESIZE"; ANALYZE = "ANALYZE"

class ExecutionStrategy(str, Enum):
    FAIL_FAST = "FAIL_FAST"; FAIL_SLOW = "FAIL_SLOW"; RETRY_ALL = "RETRY_ALL"


# ─── Conversation models ───────────────────────────────────────────────────────

class Message(BaseModel):
    message_id: str = Field(default_factory=lambda: f"MSG_{uuid4().hex[:8]}")
    conversation_id: str
    role: MessageRole
    content: str
    created_at: datetime
    message_index: int
    token_estimate: int = 0
    has_code: bool = False
    has_attachments: bool = False
    has_pii_candidates: bool = False

class Conversation(BaseModel):
    conversation_id: str
    source_platform: str  # "claude" | "chatgpt"
    source_native_id: str
    title: Optional[str] = None
    created_at: datetime
    last_message_at: datetime
    message_count: int
    human_message_count: int
    assistant_message_count: int
    raw_token_estimate: int
    messages: list[Message]
    ingestion_status: IngestionStatus = IngestionStatus.PENDING
    content_hash: str
    estimated_domain: Optional[str] = None

class DiscussionBlock(BaseModel):
    block_id: str
    conversation_id: str
    block_index: int
    messages: list[Message]
    msg_start_idx: int
    msg_end_idx: int
    token_estimate: int
    topic_summary: Optional[str] = None
    estimated_domain: Optional[str] = None
    segmentation_method: str = "rule_based"
    contains_code: bool = False
    contains_structured_data: bool = False
    topic_shift_score: Optional[float] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ─── Fragment models ───────────────────────────────────────────────────────────

class TemporalHierarchy(BaseModel):
    year: int; month: int; week_of_year: int; day_of_year: int

class RawFragment(BaseModel):
    temp_id: str = Field(default_factory=lambda: f"RAW_{uuid4().hex[:8]}")
    block_id: str
    conversation_id: str
    content: str = Field(min_length=20)
    summary: str = Field(max_length=200)
    fragment_type: FragmentType
    preliminary_tags: list[str] = Field(min_length=2, max_length=10)
    preliminary_domain: list[str] = Field(min_length=1)
    preliminary_project: list[str] = Field(default_factory=list)
    source_messages: list[int]
    confidence: float = Field(ge=0.0, le=1.0)
    extraction_model: str
    extraction_prompt_version: str

class EnrichedFragment(BaseModel):
    # Identity
    fragment_id: str = Field(default_factory=lambda: f"KF_{uuid4().hex}")
    temp_id: str
    block_id: str
    conversation_id: str
    source_platform: str
    schema_version: str = "1.1"

    # Content
    content: str
    summary: str
    fragment_type: FragmentType

    # Classification
    domain: list[str]
    project: list[str]
    tags: list[str]
    data_class: DataClass = DataClass.PERSONAL

    # Temporal
    occurred_at: datetime
    ingested_at: datetime = Field(default_factory=datetime.utcnow)
    temporal_hierarchy: TemporalHierarchy
    source_messages: list[int]

    # Quality
    confidence: float

    # Provenance
    extraction_model: str
    extraction_prompt_version: str
    metadata_model: Optional[str] = None
    metadata_prompt_version: Optional[str] = None

    # Embedding state
    embedding_model: Optional[str] = None
    embedding_model_version: Optional[str] = None
    is_embedded: bool = False
    needs_reindex: bool = False

    # Lifecycle
    is_duplicate: bool = False
    superseded_by: Optional[str] = None
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @model_validator(mode="after")
    def validate_clinical_embedding(self) -> "EnrichedFragment":
        if (self.data_class == DataClass.CLINICAL
                and self.is_embedded
                and self.embedding_model
                and self.embedding_model not in ("nomic-embed-text", "nomic-embed-text:v1.5")):
            raise ValueError(
                f"CLINICAL fragment may only use local Ollama embedding. "
                f"Got: {self.embedding_model}"
            )
        return self

    @model_validator(mode="after")
    def validate_duplicate_superseded(self) -> "EnrichedFragment":
        if self.is_duplicate and not self.superseded_by:
            raise ValueError("is_duplicate=True requires superseded_by to be set")
        return self

class FragmentEmbedding(BaseModel):
    fragment_id: str
    embedding: list[float]
    embedding_input: str
    model: str
    model_version: str
    dimensions: int
    embedded_at: datetime = Field(default_factory=datetime.utcnow)

class Relationship(BaseModel):
    relationship_id: str = Field(default_factory=lambda: f"REL_{uuid4().hex[:8]}")
    source_fragment_id: str
    target_fragment_id: str
    relationship_type: RelationshipType
    direction: RelationshipDirection
    weight: float = Field(ge=0.0, le=1.0)
    rationale: str
    similarity_score: float
    detected_at: datetime = Field(default_factory=datetime.utcnow)
    detection_model: str
    detection_prompt_version: str

class Insight(BaseModel):
    insight_id: str = Field(default_factory=lambda: f"INS_{uuid4().hex[:8]}")
    analysis_type: AnalysisType
    scope: str
    scope_filter: dict = {}
    title: str
    description: str
    evidence_fragments: list[str]
    actionable_next_steps: list[str]
    related_projects: list[str]
    confidence: float
    generation_model: str
    generated_at: datetime = Field(default_factory=datetime.utcnow)
    content_hash: str = ""


# ─── Agent communication models ───────────────────────────────────────────────

class AgentTask(BaseModel):
    task_id: str = Field(default_factory=lambda: f"TASK_{uuid4().hex[:10]}")
    request_id: str
    agent_type: str
    priority: int = 5
    payload: dict
    context: dict = {}
    depends_on: list[str] = []
    created_at: datetime = Field(default_factory=datetime.utcnow)
    timeout_seconds: int = 120
    max_retries: int = 3

class AgentResult(BaseModel):
    task_id: str
    agent_type: str
    status: str  # "success" | "partial" | "failed"
    output: dict = {}
    errors: list[str] = []
    duration_ms: int = 0
    completed_at: datetime = Field(default_factory=datetime.utcnow)

class TokenCost(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    estimated_usd: float = 0.0

class RetrievalFilters(BaseModel):
    domain: Optional[str] = None
    project: Optional[str] = None
    date_from: Optional[str] = None   # ISO date string YYYY-MM-DD
    date_to: Optional[str] = None
    fragment_type: Optional[FragmentType] = None
    data_class: Optional[DataClass] = None

class RankedFragment(BaseModel):
    fragment: EnrichedFragment
    vector_score: float = 0.0
    fts_score: float = 0.0
    graph_score: float = 0.0
    fusion_score: float = 0.0

class SynthesisResponse(BaseModel):
    query: str
    response: str
    citations: list[dict]
    source_fragments: list[str]
    audit_passed: bool
    citation_coverage: float
    response_confidence: float
    follow_up_suggestions: list[str] = []
    model_used: str
    duration_ms: int
```

### 0.4 core/config.py

```python
"""core/config.py — Settings via pydantic-settings. Load with Settings.load()."""
import os
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    environment: str = "development"

    # API
    anthropic_api_key: str = ""
    voyage_api_key: str = ""

    # Models
    primary_llm_model: str = "claude-sonnet-4-20250514"
    lightweight_llm_model: str = "claude-haiku-4-5-20251001"
    embedding_provider: str = "ollama"  # "ollama" | "voyage"
    ollama_host: str = "http://localhost:11434"
    ollama_embedding_model: str = "nomic-embed-text"
    embedding_dimensions: int = 768

    # Storage
    db_path: str = "./data/tikg.db"
    kuzu_path: str = "./data/kuzu_graph"
    raw_data_path: str = "./data/raw"
    processed_data_path: str = "./data/processed"
    obsidian_export_path: str = "./data/exports/obsidian"

    # Pipeline
    max_fragmentation_concurrency: int = 10
    max_metadata_concurrency: int = 20
    max_embedding_concurrency: int = 50
    max_relationship_concurrency: int = 5
    dedup_similarity_threshold: float = 0.92
    relationship_similarity_threshold: float = 0.75
    target_block_tokens: int = 3000
    max_block_tokens: int = 4000
    min_block_tokens: int = 500

    # Prompt versions
    fragmentation_prompt_version: str = "v1.0"
    metadata_prompt_version: str = "v1.0"
    relationship_prompt_version: str = "v1.0"
    synthesis_prompt_version: str = "v1.0"
    insight_prompt_version: str = "v1.0"

    # Feature flags
    enable_prompt_caching: bool = True
    enable_streaming: bool = True
    enable_relationship_detection: bool = True
    enable_obsidian_sync: bool = False

    # Retention
    log_retention_days: int = 365
    query_log_retention_days: int = 180

    @classmethod
    def load(cls) -> "Settings":
        env = os.getenv("TIKG_ENV", "development")
        env_file = f".env.{env}"
        if os.path.exists(env_file):
            return cls(_env_file=env_file)
        return cls()


# Singleton — import this everywhere
settings = Settings.load()
```

### 0.5 core/constants.py

```python
"""core/constants.py — Controlled vocabularies, taxonomies, clinical patterns."""

DOMAIN_TAXONOMY = [
    "AI Engineering", "Software Architecture", "Machine Learning",
    "Clinical Medicine", "Medical Education", "Pharmacology",
    "Trading & Finance", "Algorithmic Trading", "Risk Management",
    "Cognitive Science", "Neuroscience", "Personal Development",
    "Business Strategy", "Product Management", "Marketing",
    "Automation", "DevOps", "Data Engineering",
    "Knowledge Management", "Research Methodology",
    "General Technology", "Other",
]

PROJECT_REGISTRY = [
    "Time-Indexed Knowledge Graph", "TIKG",
    "Horse Racing AI", "MediOS", "Khedun Digital",
    "Trading Bot", "Crypto Trading", "Neuroregeneration Protocol",
    "ICD Email System", "Discord Medical Platform",
    "Voice Pipeline", "n8n Automation",
]

# Patterns that trigger data_class=CLINICAL classification
# Conservative: over-classify rather than under-classify
CLINICAL_PATTERNS = [
    r"\b(mg|mcg|ug|mL|mmol|IU)\b",  # dosage units
    r"\b(diagnosis|differential|prognosis|aetiology|pathophysiology)\b",
    r"\b(GCS|SOFA|APACHE|qSOFA|NEWS|AVPU)\b",  # clinical scores
    r"\b(antibiotic|antifungal|antiviral|analgesic|antipyretic)\b",
    r"\b(IV|IM|SC|PO|SL|PR)\b",  # routes of administration
    r"\b(ECG|ABG|FBC|UEC|LFT|CXR|CT scan|MRI)\b",  # investigations
    r"\b(sepsis|shock|trauma|resuscitation|intubation)\b",
    r"\b(HPCSA|GMC|AMC|clinical rotation|ward round|patient|case)\b",
    r"\b(intern|registrar|consultant|attending|ward|ICU|casualty|ED)\b",
    r"\btablet|capsule|ampoule|vial|infusion\b",
]

TAG_SYNONYMS = {
    "llm": "large_language_model", "ml": "machine_learning",
    "ai": "artificial_intelligence", "db": "database",
    "rag": "retrieval_augmented_generation", "vec": "vector",
    "kg": "knowledge_graph", "kb": "knowledge_base",
}

PROMPT_VERSIONS = {
    "fragmentation": "v1.0",
    "metadata": "v1.0",
    "relationship": "v1.0",
    "synthesis": "v1.0",
    "insight": "v1.0",
}

# RRF weighting by retrieval mode
RETRIEVAL_WEIGHTS = {
    "SEMANTIC":   {"vector": 0.5, "fts": 0.3, "graph": 0.2},
    "TEMPORAL":   {"vector": 0.3, "fts": 0.2, "graph": 0.1},
    "PROJECT":    {"vector": 0.4, "fts": 0.4, "graph": 0.2},
    "SYNTHESIS":  {"vector": 0.3, "fts": 0.2, "graph": 0.5},
}

TEMPORAL_INDICATORS = [
    "in january", "in february", "in march", "in april", "in may", "in june",
    "in july", "in august", "in september", "in october", "in november", "in december",
    "last month", "last week", "last year", "in 2024", "in 2025", "in 2026",
    "when did i", "what did i think", "back in", "at the time",
]
PROJECT_INDICATORS = [
    "the project", "horse racing", "medios", "tikg", "trading bot",
    "khedun digital", "medios saas", "rag pipeline", "knowledge graph",
]
SYNTHESIS_INDICATORS = [
    "how has", "how did", "evolution", "changed over time",
    "compare", "difference between", "contrast", "versus",
]

LLM_COSTS_PER_1K = {
    "claude-sonnet-4-20250514":   {"input": 0.003,   "output": 0.015},
    "claude-haiku-4-5-20251001":  {"input": 0.00025,  "output": 0.00125},
}
```

### 0.6 SQL Migrations

**storage/migrations/001_initial.sql**

```sql
-- Schema v1.0 — TIKG initial tables
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS conversations (
    conversation_id     TEXT PRIMARY KEY,
    source_platform     TEXT NOT NULL,
    source_native_id    TEXT NOT NULL,
    title               TEXT,
    created_at          TIMESTAMP NOT NULL,
    last_message_at     TIMESTAMP NOT NULL,
    message_count       INTEGER DEFAULT 0,
    human_message_count INTEGER DEFAULT 0,
    assistant_message_count INTEGER DEFAULT 0,
    raw_token_estimate  INTEGER DEFAULT 0,
    ingestion_status    TEXT DEFAULT 'PENDING',
    content_hash        TEXT NOT NULL UNIQUE,
    estimated_domain    TEXT,
    ingested_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS messages (
    message_id          TEXT PRIMARY KEY,
    conversation_id     TEXT NOT NULL REFERENCES conversations(conversation_id),
    role                TEXT NOT NULL,
    content             TEXT NOT NULL,
    created_at          TIMESTAMP NOT NULL,
    message_index       INTEGER NOT NULL,
    token_estimate      INTEGER DEFAULT 0,
    has_code            INTEGER DEFAULT 0,
    has_pii_candidates  INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS discussion_blocks (
    block_id            TEXT PRIMARY KEY,
    conversation_id     TEXT NOT NULL REFERENCES conversations(conversation_id),
    block_index         INTEGER NOT NULL,
    msg_start_idx       INTEGER NOT NULL,
    msg_end_idx         INTEGER NOT NULL,
    token_estimate      INTEGER DEFAULT 0,
    topic_summary       TEXT,
    segmentation_method TEXT DEFAULT 'rule_based',
    contains_code       INTEGER DEFAULT 0,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS fragments (
    fragment_id             TEXT PRIMARY KEY,
    temp_id                 TEXT,
    block_id                TEXT REFERENCES discussion_blocks(block_id),
    conversation_id         TEXT REFERENCES conversations(conversation_id),
    source_platform         TEXT NOT NULL,
    schema_version          TEXT DEFAULT '1.0',
    content                 TEXT NOT NULL,
    summary                 TEXT NOT NULL,
    fragment_type           TEXT NOT NULL,
    domain                  TEXT NOT NULL,  -- JSON array
    project                 TEXT NOT NULL,  -- JSON array
    tags                    TEXT NOT NULL,  -- JSON array
    data_class              TEXT DEFAULT 'PERSONAL',
    occurred_at             TIMESTAMP NOT NULL,
    ingested_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    temporal_year           INTEGER,
    temporal_month          INTEGER,
    temporal_week           INTEGER,
    temporal_day_of_year    INTEGER,
    source_messages         TEXT,           -- JSON array of ints
    confidence              REAL DEFAULT 0.0,
    extraction_model        TEXT,
    extraction_prompt_version TEXT,
    metadata_model          TEXT,
    metadata_prompt_version TEXT,
    embedding_model         TEXT,
    embedding_model_version TEXT,
    is_embedded             INTEGER DEFAULT 0,
    needs_reindex           INTEGER DEFAULT 0,
    is_duplicate            INTEGER DEFAULT 0,
    superseded_by           TEXT,
    is_deleted              INTEGER DEFAULT 0,
    deleted_at              TIMESTAMP
);

CREATE VIRTUAL TABLE IF NOT EXISTS fragments_fts USING fts5(
    fragment_id UNINDEXED,
    content,
    summary,
    tags,
    domain,
    content=fragments,
    content_rowid=rowid
);

CREATE TRIGGER IF NOT EXISTS fragments_ai AFTER INSERT ON fragments BEGIN
    INSERT INTO fragments_fts(rowid, fragment_id, content, summary, tags, domain)
    VALUES (new.rowid, new.fragment_id, new.content, new.summary, new.tags, new.domain);
END;

CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id              TEXT PRIMARY KEY,
    source_file         TEXT NOT NULL,
    source_format       TEXT,
    started_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at        TIMESTAMP,
    status              TEXT DEFAULT 'RUNNING',
    conversations_total INTEGER DEFAULT 0,
    conversations_ok    INTEGER DEFAULT 0,
    conversations_skipped INTEGER DEFAULT 0,
    fragments_stored    INTEGER DEFAULT 0,
    estimated_cost_usd  REAL DEFAULT 0.0,
    error_log           TEXT
);

CREATE TABLE IF NOT EXISTS ingestion_progress (
    run_id              TEXT NOT NULL,
    conversation_id     TEXT NOT NULL,
    stage               TEXT NOT NULL,
    completed_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (run_id, conversation_id)
);

CREATE TABLE IF NOT EXISTS agent_logs (
    log_id              TEXT PRIMARY KEY,
    task_id             TEXT,
    run_id              TEXT,
    agent_type          TEXT NOT NULL,
    status              TEXT NOT NULL,
    model_used          TEXT,
    input_tokens        INTEGER DEFAULT 0,
    output_tokens       INTEGER DEFAULT 0,
    cache_read_tokens   INTEGER DEFAULT 0,
    cache_write_tokens  INTEGER DEFAULT 0,
    estimated_cost_usd  REAL DEFAULT 0.0,
    duration_ms         INTEGER DEFAULT 0,
    error_message       TEXT,
    started_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS query_logs (
    query_hash          TEXT PRIMARY KEY,
    query_text          TEXT NOT NULL,
    retrieval_mode      TEXT,
    vector_results      INTEGER DEFAULT 0,
    fts_results         INTEGER DEFAULT 0,
    graph_expanded      INTEGER DEFAULT 0,
    final_fragments     INTEGER DEFAULT 0,
    retrieval_ms        INTEGER,
    total_ms            INTEGER,
    session_id          TEXT,
    executed_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS synthesis_logs (
    log_id              TEXT PRIMARY KEY,
    query_hash          TEXT REFERENCES query_logs(query_hash),
    model_used          TEXT NOT NULL,
    input_tokens        INTEGER DEFAULT 0,
    output_tokens       INTEGER DEFAULT 0,
    citation_count      INTEGER DEFAULT 0,
    citation_coverage   REAL DEFAULT 0.0,
    audit_passed        INTEGER DEFAULT 0,
    duration_ms         INTEGER,
    executed_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS validation_failures (
    failure_id          TEXT PRIMARY KEY,
    agent_type          TEXT NOT NULL,
    block_id            TEXT,
    attempt_number      INTEGER NOT NULL,
    prompt_version      TEXT,
    error_summary       TEXT,
    corrected           INTEGER DEFAULT 0,
    fallback_used       INTEGER DEFAULT 0,
    failed_at           TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS api_errors (
    error_id            TEXT PRIMARY KEY,
    agent_type          TEXT NOT NULL,
    provider            TEXT NOT NULL,
    error_code          TEXT,
    retry_attempt       INTEGER DEFAULT 1,
    resolved            INTEGER DEFAULT 0,
    duration_ms         INTEGER,
    occurred_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS insights (
    insight_id          TEXT PRIMARY KEY,
    analysis_type       TEXT NOT NULL,
    scope               TEXT,
    title               TEXT NOT NULL,
    description         TEXT NOT NULL,
    evidence_fragments  TEXT,  -- JSON array
    next_steps          TEXT,  -- JSON array
    confidence          REAL DEFAULT 0.0,
    generation_model    TEXT,
    content_hash        TEXT NOT NULL,
    generated_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version             TEXT PRIMARY KEY,
    applied_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    description         TEXT
);

INSERT OR IGNORE INTO schema_migrations (version, description)
VALUES ('1.0', 'Initial schema');
```

**storage/migrations/002_add_data_class.sql**

```sql
-- Schema v1.1 — add data_class, schema_version, needs_reindex
ALTER TABLE fragments ADD COLUMN data_class TEXT NOT NULL DEFAULT 'PERSONAL';
UPDATE fragments SET schema_version = '1.1' WHERE schema_version = '1.0';

INSERT OR IGNORE INTO schema_migrations (version, description)
VALUES ('1.1', 'Added data_class, schema_version, needs_reindex to fragments');
```

### 0.7 storage/db.py

Implement a `SQLiteConnection` context manager that:
- Loads the sqlite-vec extension at connect time: `conn.load_extension("vec0")`
- Creates a `vec0` virtual table `fragment_embeddings` with 768-dim float32
- Provides `get_conn()` for reads (read-only mode) and `get_write_conn()` for writes
- Runs all pending migrations from `storage/migrations/` on first init
- Implements `init_db(db_path)` that creates all tables and returns connection

### 0.8 storage/graph_store.py

Implement a `KuzuStore` class that:
- Opens/creates a Kuzu database at `kuzu_path`
- Initialises node tables: `Fragment(id STRING, type STRING, summary STRING, domain STRING, data_class STRING)`; `Concept(name STRING)`; `Project(name STRING)`; `Domain(name STRING)`
- Initialises edge tables for all 8 `RelationshipType` values
- Provides `write_fragment_node(fragment_id, type, summary, domain, data_class)`
- Provides `write_edge(source_id, target_id, rel_type, weight, rationale)`
- Provides `get_neighbors(fragment_ids: list[str], hops: int = 2) -> list[str]`
- Serializes all writes through an `asyncio.Lock()`

### 0.9 Environment files

**.env.example**
```
ANTHROPIC_API_KEY=sk-ant-...
VOYAGE_API_KEY=pa-...         # Optional fallback embedding
TIKG_ENV=development
```

**.env.development**
```
ANTHROPIC_API_KEY=sk-ant-placeholder
PRIMARY_LLM_MODEL=claude-haiku-4-5-20251001
LIGHTWEIGHT_LLM_MODEL=claude-haiku-4-5-20251001
EMBEDDING_PROVIDER=ollama
OLLAMA_HOST=http://localhost:11434
DB_PATH=./data/dev_tikg.db
KUZU_PATH=./data/dev_kuzu_graph
MAX_FRAGMENTATION_CONCURRENCY=2
LOG_LEVEL=DEBUG
ENABLE_PROMPT_CACHING=false
```

**.gitignore** — include: `.env*`, `!.env.example`, `data/raw/`, `data/processed/`, `data/tikg.db`, `data/kuzu_graph/`, `data/backups/`, `__pycache__/`, `*.pyc`, `.venv/`, `dist/`

---

## PHASE 1 — TOOL LAYER

Implement all tools as pure functions or thin classes. No tool imports from `agents/`. All tools are independently testable.

### tools/ai/llm_caller.py

Implement `async def call_llm(model, system_prompt, user_prompt, temperature=0.1, max_tokens=2000, use_cache=True) -> tuple[str, TokenCost]`:
- Uses `anthropic.AsyncAnthropic` client
- Applies `cache_control: {"type": "ephemeral"}` to system prompt when `use_cache=True`
- Implements exponential backoff via `tenacity`: retry on 429/529/500, base 2s, max 30s, 5 attempts
- Records and returns `TokenCost` including cache tokens
- Logs every call to `agent_logs` via `storage/db.py`

### tools/ai/embedding_router.py

**This is the CLINICAL enforcement point. Implement exactly as specified.**

```python
"""
tools/ai/embedding_router.py
CLINICAL data_class → Ollama ONLY. This is hardcoded, not configurable.
"""
import logging
from core.models import DataClass, FragmentEmbedding, EnrichedFragment
from tools.ai.ollama_embedder import generate_embeddings_ollama
from tools.ai.voyage_embedder import generate_embeddings_voyage

logger = logging.getLogger(__name__)

CLINICAL_ALLOWED_MODELS = {"nomic-embed-text", "nomic-embed-text:v1.5"}

async def route_embedding(
    texts: list[str],
    fragment: EnrichedFragment,
) -> list[float] | None:
    """
    Route embedding generation based on data_class.
    CLINICAL fragments: Ollama ONLY. If Ollama unavailable, return None
    (fragment queued with needs_reindex=True — never falls back to external API).
    """
    if fragment.data_class == DataClass.CLINICAL:
        try:
            result = await generate_embeddings_ollama([texts[0]])
            return result[0] if result else None
        except Exception as e:
            logger.error(
                "CLINICAL embedding failed, Ollama unavailable. "
                "Fragment %s queued for reindex. Error: %s",
                fragment.fragment_id, e
            )
            return None  # Caller must set needs_reindex=True

    # PUBLIC or PERSONAL: try Ollama, fall back to Voyage
    try:
        result = await generate_embeddings_ollama(texts)
        return result[0] if result else None
    except Exception as e:
        logger.warning("Ollama unavailable for %s, falling back to Voyage: %s",
                       fragment.data_class, e)
        try:
            result = await generate_embeddings_voyage(texts)
            return result[0] if result else None
        except Exception as e2:
            logger.error("Both embedding providers failed: %s", e2)
            return None
```

### tools/ai/ollama_embedder.py

Implement `async def generate_embeddings_ollama(texts: list[str]) -> list[list[float]]`:
- POST to `{ollama_host}/api/embeddings` for each text
- Prefix: `"search_document: {text}"` for storage, `"search_query: {text}"` for queries (accept a `mode` param)
- Up to 8 concurrent requests (asyncio.Semaphore)
- Validates: dimensions == 768, no zero-vectors, no NaN
- Raises `ConnectionError` on `localhost:11434` refused (triggers fallback in router)

### tools/ai/voyage_embedder.py

Implement `async def generate_embeddings_voyage(texts: list[str]) -> list[list[float]]`:
- POST to `https://api.voyageai.com/v1/embeddings` with `model="voyage-3"`, `input_type="document"`
- Returns 1024-dim — **IMPORTANT**: if corpus uses 768-dim, this is a mismatch. Log a WARNING and raise `EmbeddingDimensionMismatch` if corpus already has 768-dim embeddings.
- Requires `VOYAGE_API_KEY` in settings

### tools/ai/query_embedder.py

Implement `async def embed_query(query_text: str) -> list[float]`:
- Uses `search_query:` prefix
- Must use the same model currently active for corpus (reads from settings)
- Raises if Ollama unavailable and no fallback (query cannot proceed without embedding)

### tools/io/file_extractor.py

Implement `def extract_export(path: str) -> dict`:
- Handles ZIP files (extract `conversations.json` from archive)
- Handles raw `.json` files
- Returns parsed dict
- Raises `ValueError` for unsupported formats

### tools/io/format_detector.py

Implement `def detect_format(data: dict) -> tuple[str, float]` returning `(platform, confidence)`:
- `"claude"` if `data` has `"chat_messages"` key at conversation level (confidence 0.95)
- `"chatgpt"` if `data` has `"mapping"` key (confidence 0.95)
- `"unknown"` with confidence 0.0 otherwise

### tools/nlp/token_counter.py

Implement `def count_tokens(text: str) -> int` using `tiktoken` with `cl100k_base` encoding.

### tools/nlp/topic_shift_detector.py

Implement `def score_topic_shift(prev_messages: list[str], next_messages: list[str]) -> float`:
- Returns 0.0–1.0 score (higher = more likely a topic shift)
- Heuristic: check for topic-shift phrases ("now let's", "switching to", "different question", "one more thing") → 0.8; check for extended silence pattern (single-message exchange then new thread) → 0.5; default → 0.2
- No LLM call — pure heuristic

### tools/nlp/schema_validator.py

Implement `def validate_fragment_json(raw_json: str) -> tuple[bool, list[RawFragment], list[str]]`:
- Parses JSON string
- Validates against `RawFragment` Pydantic model
- Returns `(is_valid, fragments, error_messages)`

### tools/nlp/tag_normalizer.py

Implement `def normalize_tags(tags: list[str]) -> list[str]`:
- Lowercase, strip whitespace
- Apply `TAG_SYNONYMS` from `core/constants.py`
- Remove duplicates
- Return sorted, deduplicated list

### tools/nlp/citation_extractor.py

Implement `def extract_citations(response_text: str) -> list[str]`:
- Regex: `\[KF_[a-f0-9]{32}\]` or `\[KF_[a-f0-9]{8}\]` (accommodate both full and short IDs)
- Return unique list of fragment IDs found

### tools/nlp/citation_auditor.py

Implement `def audit_citations(response_text: str, retrieved_fragment_ids: list[str]) -> tuple[bool, float]`:
- Extract all cited IDs from response
- Check each cited ID is in `retrieved_fragment_ids`
- Coverage = cited_valid_ids / max(total_factual_sentences, 1)
- Returns `(audit_passed: bool, coverage: float)` where passed means coverage >= 0.9

### tools/search/vector_searcher.py

Implement `def vector_search(query_embedding: list[float], top_k: int, filters: RetrievalFilters | None, db_conn) -> list[tuple[str, float]]`:
- Uses sqlite-vec `vec0` ANN search: `SELECT fragment_id, distance FROM fragment_embeddings WHERE vec_embedding MATCH ? ORDER BY distance LIMIT ?`
- Applies metadata filters as WHERE clauses on the `fragments` table via JOIN
- Returns list of `(fragment_id, similarity_score)` where score = 1 - distance

### tools/search/fts_searcher.py

Implement `def fts_search(query_text: str, top_k: int, filters: RetrievalFilters | None, db_conn) -> list[tuple[str, float]]`:
- SQLite FTS5 BM25 search: `SELECT fragment_id, rank FROM fragments_fts WHERE fragments_fts MATCH ? ORDER BY rank LIMIT ?`
- Normalizes rank to 0–1 score
- Applies filters

### tools/search/graph_expander.py

Implement `def expand_via_graph(seed_fragment_ids: list[str], hops: int, graph_store: KuzuStore) -> list[str]`:
- Gets 2-hop Kuzu neighbors of seed fragments
- Returns up to 50 additional fragment IDs (cap enforced)
- Excludes seed fragments from result

### tools/search/hybrid_ranker.py

Implement `def reciprocal_rank_fusion(ranked_lists: list[list[tuple[str, float]]], weights: list[float], k: int = 60) -> list[tuple[str, float]]`:
- Standard RRF: `score(d) = sum(weight_i / (k + rank_i(d)))`
- Returns sorted list of `(fragment_id, fusion_score)` descending
- Handles empty lists gracefully

### tools/storage/fragment_writer.py

Implement `def write_fragment(fragment: EnrichedFragment, db_conn) -> str`:
- Serializes list fields (domain, project, tags, source_messages) as JSON strings
- Writes to `fragments` table
- FTS5 trigger handles index update automatically
- Returns `fragment_id`

### tools/storage/vec0_writer.py

Implement `def write_embedding(fragment_id: str, embedding: list[float], model: str, model_version: str, db_conn)`:
- Validates: len(embedding) == 768, no zeros, no NaN
- Inserts into `fragment_embeddings` vec0 table: `INSERT INTO fragment_embeddings(fragment_id, vec_embedding) VALUES (?, ?)`
- Updates `fragments` table: `is_embedded=1, embedding_model=?, embedding_model_version=?`

### tools/storage/fragment_hydrator.py

Implement `def hydrate_fragments(fragment_ids: list[str], db_conn) -> list[EnrichedFragment]`:
- Batch SELECT from `fragments` table
- Deserializes JSON string fields back to lists
- Reconstructs `TemporalHierarchy` from flat columns
- Returns `EnrichedFragment` objects

### tools/storage/kuzu_edge_writer.py

Implement as thin wrapper around `KuzuStore.write_edge()` that handles Relationship model serialization.

### tools/analysis/clusterer.py

Implement `def cluster_fragments(fragment_ids: list[str], embeddings: list[list[float]], n_clusters: int = 10) -> dict[int, list[str]]`:
- Uses sklearn `KMeans` (fallback) or `HDBSCAN` if available
- Returns cluster_id → list of fragment_ids

All other analysis tools (`connectivity.py`, `temporal.py`, `project_aggregator.py`, `gap_detector.py`): implement as SQLite query wrappers returning structured dicts. Provide full implementation with real SQL queries.

---

## PHASE 2 — AGENT IMPLEMENTATIONS

All agents:
- Are async classes with a single `async def run(task: AgentTask) -> AgentResult` method
- Log execution to `agent_logs` via `db.py`
- Never call other agents directly (all inter-agent communication through SupervisorAgent)
- Accept and return Pydantic models
- Handle their own error recovery and return `AgentResult` even on failure

### agents/parser_agent.py — ParserAgent

Responsibilities:
- Call `file_extractor` to read the export
- Call `format_detector` to identify platform
- Dispatch to `claude_parser.py` or `chatgpt_parser.py`
- Call `conversation_hasher` (SHA-256 of normalized content)
- Check SQLite for existing `content_hash` — if found, add to `skipped_duplicates`
- Write new conversations to SQLite via `conversation_writer`
- Return `ParseResult(conversations, skipped_duplicates, parsing_report)`

**ingestion/parsers/claude_parser.py**: Parse Claude.ai export. Claude format has top-level array of conversations, each with `uuid`, `name`, `created_at`, `updated_at`, `chat_messages: [{uuid, text, sender, created_at}]`. Map `sender="human"→MessageRole.HUMAN`, `sender="assistant"→MessageRole.ASSISTANT`.

**ingestion/parsers/chatgpt_parser.py**: Parse ChatGPT export. Format has `mapping: {node_id: {message, parent, children}}`. Traverse from root to leaves via parent→child to reconstruct ordered messages. Map `author.role` to `MessageRole`.

### agents/segmentation_agent.py — SegmentationAgent

- Run `token_counter` on each message
- Use sliding window: accumulate messages until `target_block_tokens` is reached
- At each message boundary, call `topic_shift_detector` — if score > 0.6, start new block
- Enforce `min_block_tokens` by merging undersized blocks with adjacent block
- Enforce `max_block_tokens` by splitting at message boundary (never mid-message)
- Set `segmentation_method="rule_based"` (or `"llm_assisted"` if claude-haiku fallback used)
- Return list of `DiscussionBlock`

### agents/fragmentation_agent.py — FragmentationAgent

This is the most important agent. Implement carefully.

- Load prompt from `docs/agent_prompts/fragmentation_v1.0.md`
- Format `block_text` as: `[MSG {index} | {role}]\n{content}\n` for each message in block
- Call `call_llm` with `temperature=0.1`, `use_cache=True` (system prompt cached)
- Validate response via `schema_validator` → `validate_fragment_json`
- If validation fails: build correction prompt including original response + errors, retry (max 3 attempts total)
- If 3 attempts fail: invoke `rule_based_fallback_extractor` (simple heuristic: split by paragraph, wrap as OBSERVATION fragments with confidence=0.4)
- Check fragment density: if > 15 fragments per 1000 input tokens, re-extract with "prefer fewer, higher-quality" instruction
- Filter empty arrays (valid for transactional blocks); if block > 1000 tokens and array empty, do one re-extraction with explicit prompt
- Return `list[RawFragment]`

### agents/metadata_agent.py — MetadataAgent

- Load metadata prompt from `docs/agent_prompts/metadata_v1.0.md`
- For each `RawFragment`, call `call_llm` with `claude-haiku-4` model
- Apply `tag_normalizer` to `normalized_tags` from LLM response
- Run `data_class_classifier`: check `content + tags` against each `CLINICAL_PATTERNS` regex; if any match → `DataClass.CLINICAL`; else → `DataClass.PERSONAL`
- Cross-store dedup: embed fragment (via routing), query vec0 for top-3 above `dedup_similarity_threshold`, if found → call claude-haiku to confirm → set `is_duplicate=True`, `superseded_by=existing_id`
- Build `TemporalHierarchy` from `conversation.created_at`
- Assign permanent `KF_{uuid4}` fragment_id
- Return `list[EnrichedFragment]` + `data_class_summary` dict

### agents/embedding_agent.py — EmbeddingAgent

- Batch fragments in groups of 32
- For each fragment, call `embedding_router.route_embedding()`
- If router returns `None` (Ollama unavailable for CLINICAL): set `needs_reindex=True`, `is_embedded=False` — do NOT retry with external provider
- If embedding returned: validate (768-dim, no zeros, no NaN), call `vec0_writer.write_embedding()`
- Check model version consistency: if existing corpus has different model version, log WARNING and block ingestion
- Write `FragmentEmbedding` record
- Return `failed_fragment_ids` list and `model_used`

### agents/relationship_agent.py — RelationshipAgent

- For each new fragment, query vec0 for top-10 candidates above `relationship_similarity_threshold` (0.75)
- Check Kuzu for existing edges (avoid duplicates)
- For each candidate pair, call `call_llm` with relationship classifier prompt at `temperature=0.1`
- If response is not "NONE" and `weight >= 0.6`: call `kuzu_edge_writer.write_edge()`
- Cap: max 10 candidates per fragment, max 5 concurrent LLM calls (asyncio.Semaphore)
- This agent runs async/non-blocking after core storage completes

### agents/retrieval_agent.py — RetrievalAgent (deterministic — no LLM)

- Classify query intent via `task_router.classify_query_intent()` → `RetrievalMode`
- Embed query via `query_embedder.embed_query()`
- Run 3 branches concurrently (asyncio.gather):
  - `vector_searcher.vector_search(embedding, top_k=20, filters)`
  - `fts_searcher.fts_search(query_text, top_k=20, filters)`
  - (after vector results) `graph_expander.expand_via_graph(top_10_ids, hops=2)`
- Get weights from `RETRIEVAL_WEIGHTS[mode]`
- Fuse via `hybrid_ranker.reciprocal_rank_fusion([vector_results, fts_results, graph_results], weights)`
- Hydrate top-15 fragment IDs via `fragment_hydrator`
- Deduplicate against `session_context` (already-seen fragment IDs)
- Return `list[RankedFragment]` with all scores populated

### agents/synthesis_agent.py — SynthesisAgent

- Assemble context window: format each fragment as `[{fragment_id} | {type} | {date} | {domain}]\n{content}\n[/FRAGMENT]`
- Token-budget assembler: keep adding fragments until budget (6000 tokens) reached
- Call `call_llm` with synthesis prompt at `temperature=0.3`, streaming enabled
- Post-generation: run `citation_extractor` → `citation_auditor`
- Run `follow_up_generator`: for retrieved fragments NOT cited, generate 2–3 follow-up query suggestions
- Return `SynthesisResponse`

### agents/insight_agent.py — InsightAgent

- `CLUSTER` mode: call `clusterer.cluster_fragments()`, synthesize cluster labels via LLM
- `GAP` mode: query fragments WHERE confidence < 0.6 AND is domain X → identify thin areas; query for QUESTION type fragments without BUILDS_ON edges → unanswered questions
- `TEMPORAL` mode: call `temporal.py` to get fragment density by week, identify spikes/gaps
- `PROJECT` mode: call `project_aggregator.py`, count by FragmentType, identify missing types
- `DIGEST` mode: combine all modes, return top-10 most actionable insights
- All modes call `call_llm` with insight prompt at `temperature=0.4`
- Suppress insights with `confidence < 0.6`
- Deduplicate against stored insights via `content_hash`

---

## PHASE 3 — ORCHESTRATION

### orchestration/task_router.py

Implement `classify_query_intent(query: str) -> RetrievalMode`:
- Check against `TEMPORAL_INDICATORS` → `TEMPORAL`
- Check against `SYNTHESIS_INDICATORS` → `SYNTHESIS`
- Check against `PROJECT_INDICATORS` → `PROJECT`
- Default → `SEMANTIC`

### orchestration/supervisor.py — SupervisorAgent

The central orchestrator. Implement as an async class `SupervisorAgent`:

**Ingestion pipeline (`run_ingestion(source_path, run_id)`):**
1. Create `ingestion_runs` record
2. `ParserAgent.run()` → conversations list
3. For each conversation (up to `max_fragmentation_concurrency` concurrent):
   a. `SegmentationAgent.run()` → blocks
   b. For each block: `FragmentationAgent.run()` → raw_fragments
   c. `MetadataAgent.run()` → enriched_fragments (parallel with step d)
   d. `EmbeddingAgent.run()` → embeddings
   e. Write all via storage tools (atomic transaction)
   f. Update `ingestion_progress` checkpoint
4. Async (non-blocking): `RelationshipAgent.run()` on all new fragment IDs
5. Update `ingestion_runs` with final stats + cost
6. Return ingestion summary

**Query pipeline (`run_query(query, filters, session_id)`):**
1. `RetrievalAgent.run()` → ranked_fragments
2. `SynthesisAgent.run()` → synthesis_response
3. Log to `query_logs` + `synthesis_logs`
4. Return `SynthesisResponse`

**Analysis pipeline (`run_analysis(analysis_type, scope, scope_filter)`):**
1. `InsightAgent.run()` → insights
2. Write to `insights` table
3. Return list of `Insight`

Handle `FAIL_SLOW` vs `FAIL_FAST` strategies. Track token costs across all sub-tasks. Emit progress via Rich live display when running in CLI context.

### orchestration/pipeline.py, query_pipeline.py, analysis_pipeline.py

Thin wrappers that create properly-typed `AgentTask` objects and call `SupervisorAgent` methods. Used by CLI commands.

---

## PHASE 4 — CLI INTERFACE

### interfaces/cli/main.py

```python
import typer
from rich.console import Console

app = typer.Typer(name="tikg", help="Time-Indexed Knowledge Graph CLI")
console = Console()

from interfaces.cli.ingest_cmd import ingest_app
from interfaces.cli.query_cmd import query_app
from interfaces.cli.insight_cmd import insight_app
from interfaces.cli.stats_cmd import stats_app
from interfaces.cli.maintenance_cmd import maintenance_app

app.add_typer(ingest_app, name="ingest")
app.add_typer(query_app, name="query")
app.add_typer(insight_app, name="insight")
app.add_typer(stats_app, name="stats")
app.add_typer(maintenance_app, name="maintenance")
```

### interfaces/cli/ingest_cmd.py

Implement `tikg ingest <path> [--format auto|claude|chatgpt] [--strategy fail-slow|fail-fast]`:
- Show Rich progress bar during ingestion
- Print ingestion summary table (conversations, fragments, cost, duration)
- On completion, print: `✓ Ingested N conversations → M fragments ($X.XX)`

### interfaces/cli/query_cmd.py

Implement `tikg query "<text>" [--domain X] [--project X] [--from YYYY-MM-DD] [--to YYYY-MM-DD] [--mode semantic|temporal|project|synthesis]`:
- Stream synthesis response to terminal
- Print citations table below response
- Print follow-up suggestions

### interfaces/cli/insight_cmd.py

Implement `tikg insight [--type cluster|gap|temporal|project|digest] [--project X] [--domain X]`:
- Print each insight as a Rich panel with title, description, evidence, next steps

### interfaces/cli/stats_cmd.py

Implement `tikg stats [--show-data-class-breakdown]`:
- Print the full stats display as specified in spec doc 10:
  - Fragment Store: total, embedded %, avg confidence, duplicates
  - Knowledge Graph: edge count, connectivity %
  - Last Ingestion Run: stats
  - API Costs (last 30 days)
  - Query Performance (last 7 days)
  - Warnings/Alerts section (any metric above threshold)
- If `--show-data-class-breakdown`: add DataClass breakdown table (count per PUBLIC/PERSONAL/CLINICAL)

### interfaces/cli/maintenance_cmd.py

Implement `tikg maintenance reindex-dirty [--limit 500]`:
- Queries `needs_reindex=1` fragments (limit N)
- Re-embeds each via `embedding_router` (CLINICAL → Ollama only)
- Updates `needs_reindex=0`, logs results

Implement `tikg maintenance prune-logs`:
- Deletes old logs per retention policy
- Runs `VACUUM`
- Reports rows deleted and space reclaimed

Implement `tikg init`:
- Creates `data/` directories
- Runs all pending SQL migrations
- Initialises Kuzu schema
- Prints setup complete message

### interfaces/cli/maintenance_cmd.py also includes:

`tikg tag --fragment <KF_id> --data-class CLINICAL|PERSONAL|PUBLIC`:
- Updates fragment's `data_class`
- Sets `is_embedded=False`, `needs_reindex=True` if data_class changed
- Logs override

### interfaces/obsidian_sync/exporter.py

Implement `def export_fragment_to_obsidian(fragment: EnrichedFragment, vault_path: str)`:
- Generate YAML frontmatter with all fields (id, title, type, created, source_conversation, tags, data_class, schema_version, linked_to)
- Exclude CLINICAL fragments if `OBSIDIAN_EXCLUDE_DATA_CLASSES=CLINICAL` in config
- Write to `vault_path/30-Resources/concepts/{slug}.md`
- Generate Daily Note entry in `vault_path/50-Daily/YYYY/MM/YYYY-MM-DD.md`

---

## PHASE 5 — TEST SCAFFOLD + MOCK FIXTURES

### tests/conftest.py

```python
import pytest
import tempfile
import os
from storage.db import init_db
from storage.graph_store import KuzuStore
from core.models import *

@pytest.fixture
def test_db(tmp_path):
    db_path = tmp_path / "test_tikg.db"
    init_db(str(db_path))
    return str(db_path)

@pytest.fixture
def populated_test_db(test_db):
    # Insert 10 fixture fragments with embeddings
    import json, sqlite3, numpy as np
    conn = sqlite3.connect(test_db)
    for i in range(10):
        conn.execute("""
            INSERT INTO fragments (fragment_id, temp_id, block_id, conversation_id,
            source_platform, content, summary, fragment_type, domain, project, tags,
            data_class, occurred_at, temporal_year, temporal_month, confidence,
            extraction_model, extraction_prompt_version, is_embedded, schema_version)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            f"KF_test{i:032x}", f"RAW_test{i}", f"block_{i}", f"CONV_test{i}",
            "claude", f"Test fragment content {i} about knowledge graphs and AI systems.",
            f"Test summary {i}", "INSIGHT",
            json.dumps(["AI Engineering"]), json.dumps(["TIKG"]),
            json.dumps(["test", "knowledge_graph"]),
            "PERSONAL" if i < 8 else "CLINICAL",
            "2026-03-01T10:00:00", 2026, 3, 0.85,
            "claude-sonnet-4-20250514", "v1.0", 1, "1.1"
        ))
    conn.commit()
    conn.close()
    return test_db

@pytest.fixture
def mock_llm_fragmentation_response():
    return json.dumps([{
        "content": "Vector databases like ChromaDB and Qdrant use approximate nearest neighbor search for efficient semantic retrieval at scale.",
        "summary": "Vector DBs use ANN search for semantic retrieval.",
        "fragment_type": "INSIGHT",
        "preliminary_tags": ["vector_database", "semantic_search", "ANN"],
        "preliminary_domain": ["AI Engineering"],
        "preliminary_project": ["TIKG"],
        "source_messages": [0, 1],
        "confidence": 0.88
    }])
```

### tests/fixtures/conversations/fixture_01_technical.json

Create a valid Claude.ai export format JSON with:
- `conversation_id`: `"CONV_fixture01"`
- Title: `"RAG Pipeline Architecture Discussion"`
- 8 messages alternating human/assistant discussing RAG pipelines, chunking strategies, and vector databases
- `created_at`: `"2026-03-01T10:00:00Z"`
- Uses Claude export format: `chat_messages` array with `sender`, `text`, `created_at`, `uuid`

### tests/fixtures/conversations/fixture_02_clinical.json

Create a valid ChatGPT export format JSON with:
- A conversation about HPCSA guidelines and clinical reasoning (hypothetical, anonymized)
- Should contain clinical terms that trigger `DataClass.CLINICAL` classification
- Uses ChatGPT `mapping` format

### tests/fixtures/conversations/fixture_03_trading.json

Create a valid Claude export with a trading strategy discussion (should classify as PERSONAL).

### Unit tests — tests/unit/test_models.py

Test:
- `EnrichedFragment` CLINICAL validator rejects external embedding model
- `EnrichedFragment` duplicate validator requires `superseded_by`
- `DataClass` enum values correct
- `TemporalHierarchy` builds correctly from datetime

### Unit tests — tests/unit/test_parsers.py

Test:
- Claude parser correctly maps `sender` to `MessageRole`
- ChatGPT parser correctly traverses mapping tree
- Format detector returns correct platform and confidence > 0.8
- Dedup: re-ingesting same content_hash returns empty conversation list

### Unit tests — tests/unit/test_tools.py

Test:
- `hybrid_ranker` RRF formula gives correct scores for known inputs
- `schema_validator` accepts valid fragment JSON and rejects missing fields
- `token_counter` returns 2 for "Hello world"
- `tag_normalizer` applies synonyms and deduplicates
- `citation_extractor` finds `[KF_abc123]` patterns in text
- `embedding_router` with `DataClass.CLINICAL` never calls voyage (mock Ollama failure → returns None, not voyage)

### tests/integration/test_ingestion_pipeline.py

Integration test: mock LLM calls (use `respx` to mock httpx), run full ingestion on `fixture_01_technical.json`, assert:
- Conversation record created in SQLite
- At least 1 fragment created
- FTS index queryable: `SELECT fragment_id FROM fragments_fts WHERE fragments_fts MATCH 'vector'`
- Fragment has `schema_version='1.1'`

### Smoke test — write to tools_scripts/validate_specs.py

A script that:
1. Runs `tikg init` (creates DB)
2. Ingests `tests/fixtures/conversations/fixture_01_technical.json` with mocked LLM
3. Runs `tikg stats` and asserts Fragment Store count > 0
4. Runs a mock query and asserts response is non-empty
5. Prints `✓ TIKG smoke test passed` or detailed failure info

---

## PHASE 6 — DOCUMENTATION

### README.md

Include: system overview (2-3 sentences), quick start (4 commands: clone, pip install, tikg init, tikg ingest), key commands table, architecture diagram (ASCII), links to other docs.

### INSTALL.md

Include: prerequisites (Python 3.12, Ollama, Anthropic API key), complete step-by-step setup for macOS/Linux, environment file configuration, Ollama model pull command (`ollama pull nomic-embed-text`), verification steps (`tikg stats` expected output).

### PIPELINE.md

Include: end-to-end data flow diagram (ASCII art from spec), stage-by-stage description matching the 7-stage pipeline, DataClass enforcement callout box, re-indexing cron setup instructions.

### USAGE.md

Include: all CLI commands with examples and flags, common workflows (first ingestion, querying, insight generation, maintenance), troubleshooting section (Ollama not running, API key missing, CLINICAL embedding warning).

### ARCHITECTURE.md

Include: storage layer boundary contract table, retrieval mode matrix with weights, technology choices rationale, scalability migration triggers, architecture decision log (copy from spec doc).

### docs/agent_prompts/ — all 5 prompt files

Write the exact prompt templates as specified in the prompt policy spec:

**fragmentation_v1.0.md**: SYSTEM prompt for fragment extraction (atomic, self-contained, declarative; 19 FragmentType values; output ONLY JSON array; confidence field required; no preamble). USER template: `{block_text}\n\nExisting knowledge hints:\n{existing_fragment_summaries}`.

**metadata_v1.0.md**: SYSTEM for classification (assign domains from taxonomy, projects from registry, normalize tags; return only JSON). USER template with `{content}`, `{fragment_type}`, `{preliminary_domain}`, `{preliminary_project}`, `{preliminary_tags}`.

**relationship_v1.0.md**: SYSTEM for relationship detection (7 RelationshipType values; return JSON or "NONE"; require rationale sentence; weight threshold 0.6). USER template with Fragment A and Fragment B.

**synthesis_v1.0.md**: SYSTEM for grounded synthesis (cite every claim as `[KF_xxxxx]`; no outside knowledge; narrative not list; handle zero-retrieval gracefully). USER template with `{fragment_context}` and `{query}`.

**insight_v1.0.md**: SYSTEM for insight generation (specific not generic; confidence >= 0.7 to surface; 1-3 actionable next steps each; return only JSON array). USER template with `{analysis_type}`, `{scope}`, `{analysis_results}`.

---

## PHASE 7 — FINAL VALIDATION

After building all files, run these validation steps in sequence. Fix any failures before completing.

```bash
# 1. Install dependencies
pip install -e ".[test]" --quiet

# 2. Ruff lint check
ruff check . --select E,F,W --ignore E501

# 3. Run unit tests
TIKG_ENV=test pytest tests/unit/ -v --tb=short

# 4. Run integration tests (with mocked LLM/embedding)
TIKG_ENV=test pytest tests/integration/ -v --tb=short --timeout=60

# 5. Initialise database
TIKG_ENV=development tikg init

# 6. Ingest mock fixture
TIKG_ENV=development tikg ingest tests/fixtures/conversations/fixture_01_technical.json

# 7. Run stats
TIKG_ENV=development tikg stats

# 8. Run smoke test script
python tools_scripts/validate_specs.py
```

If Ollama is not available (likely in CI), mock embedding calls to return random 768-dim float arrays. All test fixtures must work without real API calls.

---

## ASSUMPTIONS

Document every assumption you make as `# ASSUMPTION:` comments inline. Key pre-decisions:

1. **Embedding mock for tests**: When `TIKG_ENV=test`, `ollama_embedder` returns deterministic random 768-dim vectors seeded by input text hash. No real Ollama required for tests.
2. **Kuzu schema**: If Kuzu API has changed since spec, adapt — preserve the logical structure (Fragment nodes + typed edges). If Kuzu is unavailable, implement a SQLite-backed graph fallback using an `edges` table with `(source_id, target_id, rel_type, weight, rationale)`.
3. **sqlite-vec installation**: If `sqlite-vec` Python package cannot load the extension, fall back to a pure-Python cosine similarity search over numpy-stored embeddings. Log a WARNING.
4. **Presidio**: If spaCy `en_core_web_sm` model is not downloaded, skip PII detection (log WARNING). Run `python -m spacy download en_core_web_sm` in `tikg init`.
5. **LLM calls in tests**: Always mock via `respx` + fixture JSON files. Never make real API calls in unit or integration tests.
6. **DataClass CLINICAL enforcement**: This assumption is NOT overridable. The check in `embedding_router.py` is hardcoded. Do not add a config flag to bypass it.
7. **Fixture conversations**: Create synthetic conversations that look realistic but contain no real personal or patient data.

---

## CRITICAL CONSTRAINTS — READ BEFORE STARTING

1. **Do not skip any phase**. Build sequentially: schemas → tools → agents → orchestration → CLI → tests → docs → validation.
2. **The CLINICAL embedding rule is inviolable.** The `embedding_router.py` must contain a hardcoded check. No configuration flag bypasses it. This protects against HPCSA compliance violations.
3. **Every agent must handle failure gracefully.** No agent may raise an unhandled exception. Return `AgentResult(status="failed", errors=[...])` and let the SupervisorAgent apply the execution strategy.
4. **The schema in `core/models.py` is the single source of truth.** If any other file needs a field, import from models.py — never redefine it.
5. **All 47+ tools in `tools/` must be independently importable and testable.** No circular imports.
6. **Write real, working code.** No placeholders, no `# TODO: implement`, no `pass` bodies in production code. Test fixtures may use simplified implementations.
7. **The `tikg init` command must succeed before any other command.** Make it idempotent (safe to run multiple times).
8. **Commit nothing with real API keys.** The `.env.development` file uses placeholder values. The `.gitignore` must cover all `.env.*` files except `.env.example`.

---

Begin execution now. Start with Phase 0. Build everything.
