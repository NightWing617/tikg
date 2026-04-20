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
    PUBLIC = "PUBLIC"      # Safe for any API
    PERSONAL = "PERSONAL"  # Anthropic API only
    CLINICAL = "CLINICAL"  # Ollama local ONLY — never external embedding


class FragmentType(str, Enum):
    # Cognitive
    IDEA = "IDEA"
    INSIGHT = "INSIGHT"
    HYPOTHESIS = "HYPOTHESIS"
    QUESTION = "QUESTION"
    OBSERVATION = "OBSERVATION"
    STRATEGY = "STRATEGY"
    REFLECTION = "REFLECTION"
    DECISION = "DECISION"
    # Knowledge
    CONCEPT = "CONCEPT"
    ALGORITHM = "ALGORITHM"
    CODE_CONCEPT = "CODE_CONCEPT"
    ARCHITECTURE = "ARCHITECTURE"
    DESIGN_PATTERN = "DESIGN_PATTERN"
    WORKFLOW = "WORKFLOW"
    RESEARCH_FINDING = "RESEARCH_FINDING"
    # Personal
    GOAL = "GOAL"
    PROJECT_IDEA = "PROJECT_IDEA"
    STRATEGIC_PRIORITY = "STRATEGIC_PRIORITY"
    LONG_TERM_VISION = "LONG_TERM_VISION"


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


class RetrievalMode(str, Enum):
    SEMANTIC = "SEMANTIC"
    TEMPORAL = "TEMPORAL"
    PROJECT = "PROJECT"
    SYNTHESIS = "SYNTHESIS"


class AnalysisType(str, Enum):
    CLUSTER = "CLUSTER"
    GAP = "GAP"
    TEMPORAL = "TEMPORAL"
    PROJECT = "PROJECT"
    DIGEST = "DIGEST"


class TaskType(str, Enum):
    INGEST = "INGEST"
    QUERY = "QUERY"
    SYNTHESIZE = "SYNTHESIZE"
    ANALYZE = "ANALYZE"


class ExecutionStrategy(str, Enum):
    FAIL_FAST = "FAIL_FAST"
    FAIL_SLOW = "FAIL_SLOW"
    RETRY_ALL = "RETRY_ALL"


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
    year: int
    month: int        # 1–12
    week_of_year: int # 1–53
    day_of_year: int  # 1–366


class RawFragment(BaseModel):
    temp_id: str = Field(default_factory=lambda: f"RAW_{uuid4().hex[:8]}")
    block_id: str = ""
    conversation_id: str = ""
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
        if (
            self.data_class == DataClass.CLINICAL
            and self.is_embedded
            and self.embedding_model
            and self.embedding_model not in ("nomic-embed-text", "nomic-embed-text:v1.5")
        ):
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


# ─── Pipeline-specific I/O models ─────────────────────────────────────────────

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


class SupervisorOutput(BaseModel):
    request_id: str
    status: str  # "complete" | "partial" | "failed"
    pipeline_type: TaskType
    sub_task_results: list[AgentResult] = []
    final_output: dict = {}
    total_duration_ms: int = 0
    total_token_cost: TokenCost = Field(default_factory=TokenCost)
    fragments_processed: int = 0
    errors: list[str] = []


class ParseResult(BaseModel):
    conversations: list[Conversation]
    skipped_duplicates: list[str] = []
    parsing_report: dict = {}


class SegmentationResult(BaseModel):
    conversation_id: str
    blocks: list[DiscussionBlock]
    segmentation_method: str = "rule_based"


class FragmentationResult(BaseModel):
    block_id: str
    fragments: list[RawFragment]
    extraction_metadata: dict = {}


class EmbeddingResult(BaseModel):
    embedded_count: int = 0
    failed_fragment_ids: list[str] = []
    model_used: str = ""
    needs_reindex_ids: list[str] = []


class RelationshipResult(BaseModel):
    relationships_created: list[Relationship] = []
    candidates_evaluated: int = 0
    relationships_rejected: int = 0
    duration_ms: int = 0


class RetrievalResult(BaseModel):
    query: str
    fragments: list[RankedFragment]
    retrieval_mode: RetrievalMode = RetrievalMode.SEMANTIC
    vector_count: int = 0
    fts_count: int = 0
    graph_count: int = 0
    total_ms: int = 0


class InsightResult(BaseModel):
    analysis_type: AnalysisType
    insights: list[Insight]
    supporting_fragments: list[str] = []
    generated_at: datetime = Field(default_factory=datetime.utcnow)
