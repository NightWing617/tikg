-- Schema v1.0 — TIKG initial tables
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS conversations (
    conversation_id         TEXT PRIMARY KEY,
    source_platform         TEXT NOT NULL,
    source_native_id        TEXT NOT NULL,
    title                   TEXT,
    created_at              TIMESTAMP NOT NULL,
    last_message_at         TIMESTAMP NOT NULL,
    message_count           INTEGER DEFAULT 0,
    human_message_count     INTEGER DEFAULT 0,
    assistant_message_count INTEGER DEFAULT 0,
    raw_token_estimate      INTEGER DEFAULT 0,
    ingestion_status        TEXT DEFAULT 'PENDING',
    content_hash            TEXT NOT NULL UNIQUE,
    estimated_domain        TEXT,
    ingested_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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
    schema_version          TEXT DEFAULT '1.1',
    content                 TEXT NOT NULL,
    summary                 TEXT NOT NULL,
    fragment_type           TEXT NOT NULL,
    domain                  TEXT NOT NULL,
    project                 TEXT NOT NULL,
    tags                    TEXT NOT NULL,
    data_class              TEXT DEFAULT 'PERSONAL',
    occurred_at             TIMESTAMP NOT NULL,
    ingested_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    temporal_year           INTEGER,
    temporal_month          INTEGER,
    temporal_week           INTEGER,
    temporal_day_of_year    INTEGER,
    source_messages         TEXT,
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

CREATE TRIGGER IF NOT EXISTS fragments_ad AFTER DELETE ON fragments BEGIN
    INSERT INTO fragments_fts(fragments_fts, rowid, fragment_id, content, summary, tags, domain)
    VALUES ('delete', old.rowid, old.fragment_id, old.content, old.summary, old.tags, old.domain);
END;

CREATE TRIGGER IF NOT EXISTS fragments_au AFTER UPDATE ON fragments BEGIN
    INSERT INTO fragments_fts(fragments_fts, rowid, fragment_id, content, summary, tags, domain)
    VALUES ('delete', old.rowid, old.fragment_id, old.content, old.summary, old.tags, old.domain);
    INSERT INTO fragments_fts(rowid, fragment_id, content, summary, tags, domain)
    VALUES (new.rowid, new.fragment_id, new.content, new.summary, new.tags, new.domain);
END;

CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id                  TEXT PRIMARY KEY,
    source_file             TEXT NOT NULL,
    source_format           TEXT,
    started_at              TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at            TIMESTAMP,
    status                  TEXT DEFAULT 'RUNNING',
    conversations_total     INTEGER DEFAULT 0,
    conversations_ok        INTEGER DEFAULT 0,
    conversations_skipped   INTEGER DEFAULT 0,
    fragments_stored        INTEGER DEFAULT 0,
    estimated_cost_usd      REAL DEFAULT 0.0,
    error_log               TEXT
);

CREATE TABLE IF NOT EXISTS ingestion_progress (
    run_id          TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    stage           TEXT NOT NULL,
    completed_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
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
    query_hash      TEXT PRIMARY KEY,
    query_text      TEXT NOT NULL,
    retrieval_mode  TEXT,
    vector_results  INTEGER DEFAULT 0,
    fts_results     INTEGER DEFAULT 0,
    graph_expanded  INTEGER DEFAULT 0,
    final_fragments INTEGER DEFAULT 0,
    retrieval_ms    INTEGER,
    total_ms        INTEGER,
    session_id      TEXT,
    executed_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS synthesis_logs (
    log_id            TEXT PRIMARY KEY,
    query_hash        TEXT REFERENCES query_logs(query_hash),
    model_used        TEXT NOT NULL,
    input_tokens      INTEGER DEFAULT 0,
    output_tokens     INTEGER DEFAULT 0,
    citation_count    INTEGER DEFAULT 0,
    citation_coverage REAL DEFAULT 0.0,
    audit_passed      INTEGER DEFAULT 0,
    duration_ms       INTEGER,
    executed_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS validation_failures (
    failure_id      TEXT PRIMARY KEY,
    agent_type      TEXT NOT NULL,
    block_id        TEXT,
    attempt_number  INTEGER NOT NULL,
    prompt_version  TEXT,
    error_summary   TEXT,
    corrected       INTEGER DEFAULT 0,
    fallback_used   INTEGER DEFAULT 0,
    failed_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS api_errors (
    error_id        TEXT PRIMARY KEY,
    agent_type      TEXT NOT NULL,
    provider        TEXT NOT NULL,
    error_code      TEXT,
    retry_attempt   INTEGER DEFAULT 1,
    resolved        INTEGER DEFAULT 0,
    duration_ms     INTEGER,
    occurred_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS insights (
    insight_id          TEXT PRIMARY KEY,
    analysis_type       TEXT NOT NULL,
    scope               TEXT,
    title               TEXT NOT NULL,
    description         TEXT NOT NULL,
    evidence_fragments  TEXT,
    next_steps          TEXT,
    confidence          REAL DEFAULT 0.0,
    generation_model    TEXT,
    content_hash        TEXT NOT NULL,
    generated_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version     TEXT PRIMARY KEY,
    applied_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    description TEXT
);

INSERT OR IGNORE INTO schema_migrations (version, description)
VALUES ('1.0', 'Initial schema');
