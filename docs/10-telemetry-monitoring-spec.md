# 10 — Telemetry & Monitoring Specification

**Project:** Time-Indexed Knowledge Graph (TIKG)
**Version:** 1.0
**Date:** March 2026
**Status:** DRAFT

---

## What Gets Logged

All telemetry is written to the local SQLite database (`tikg.db`). There is no external telemetry service. This is a personal, local-first system — observability is for the operator's own benefit.

### Event Log Table

| Event | Log Format | Destination Table | Trigger |
|-------|-----------|-------------------|---------|
| Ingestion run started | `{run_id, source_file, source_format, started_at, execution_strategy}` | `ingestion_runs` | `tikg ingest` command |
| Ingestion run completed | `{run_id, status, stats, completed_at, error_log}` | `ingestion_runs` (UPDATE) | Pipeline completion |
| Conversation processed | `{run_id, conversation_id, stage, completed_at}` | `ingestion_progress` | Each pipeline stage completion |
| Agent task executed | `{task_id, run_id, agent_type, status, model_used, input_tokens, output_tokens, cost_usd, duration_ms}` | `agent_logs` | Every agent execution |
| Fragment created | `{fragment_id, conversation_id, fragment_type, domain, confidence, occurred_at}` | `fragments` (standard row) | FragmentationAgent output stored |
| Fragment duplicate detected | `{fragment_id, superseded_by, similarity_score}` | `fragments` (is_duplicate=True) | MetadataAgent dedup pass |
| Embedding generated | `{fragment_id, model, model_version, duration_ms}` | `fragment_embeddings` | EmbeddingAgent |
| Relationship created | `{relationship_id, source_id, target_id, type, weight, detected_at}` | Kuzu edges | RelationshipAgent |
| Query executed | `{query_hash, query_type, retrieval_duration_ms, total_duration_ms, fragments_returned}` | `query_logs` | `tikg query` command |
| Synthesis generated | `{query_hash, citation_count, citation_coverage, audit_passed, model_used, duration_ms}` | `synthesis_logs` | SynthesisAgent |
| Insight generated | `{insight_id, analysis_type, scope, confidence, generated_at}` | `insights` | InsightAgent |
| Schema validation failure | `{agent_type, block_id, attempt_number, error_summary, prompt_version}` | `validation_failures` | schema_validator |
| LLM API error | `{agent_type, error_code, retry_attempt, duration_ms}` | `api_errors` | llm_caller |
| Embedding failure | `{fragment_id, provider, error_type}` | `embedding_failures` | EmbeddingAgent |

### Additional Log Tables Required

```sql
CREATE TABLE query_logs (
    query_hash          TEXT PRIMARY KEY,   -- SHA-256 of query text
    query_text          TEXT NOT NULL,
    query_type          TEXT,
    vector_results      INTEGER DEFAULT 0,
    fts_results         INTEGER DEFAULT 0,
    graph_expanded      INTEGER DEFAULT 0,
    final_fragments     INTEGER DEFAULT 0,
    retrieval_ms        INTEGER,
    total_ms            INTEGER,
    session_id          TEXT,
    executed_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE synthesis_logs (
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

CREATE TABLE validation_failures (
    failure_id          TEXT PRIMARY KEY,
    agent_type          TEXT NOT NULL,
    block_id            TEXT,
    attempt_number      INTEGER NOT NULL,
    prompt_version      TEXT,
    error_summary       TEXT,
    corrected           INTEGER DEFAULT 0,  -- 1 if correction loop succeeded
    fallback_used       INTEGER DEFAULT 0,
    failed_at           TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE api_errors (
    error_id            TEXT PRIMARY KEY,
    agent_type          TEXT NOT NULL,
    provider            TEXT NOT NULL,    -- "anthropic" | "ollama" | "voyage"
    error_code          TEXT,
    retry_attempt       INTEGER DEFAULT 1,
    resolved            INTEGER DEFAULT 0,
    duration_ms         INTEGER,
    occurred_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

---

## Metrics Tracked

### Pipeline Health Metrics

| Metric | Computation | Alert Threshold |
|--------|------------|----------------|
| Ingestion success rate | successful_conversations / total_conversations per run | < 98% |
| Fragment extraction rate | fragments_extracted / expected_fragments (based on token estimate) | < 2 fragments/1k tokens |
| Schema validation pass rate | (1 - validation_failures) / total_extraction_calls | < 90% |
| Fallback extractor rate | fallback_used / total_blocks | > 2% |
| Embedding success rate | successful_embeddings / total_attempted | < 99.5% |
| Dedup rate | duplicates_detected / total_fragments_processed | Track trend (no threshold) |
| Average fragment confidence | AVG(confidence) from fragments table | < 0.70 |

### API Cost Metrics

| Metric | Computation | Alert Threshold |
|--------|------------|----------------|
| Cost per conversation | total_cost_usd / conversations_processed | > $0.50/conversation |
| Daily token spend | SUM(input_tokens + output_tokens) per day from agent_logs | > 5,000,000 tokens/day |
| Monthly estimated cost | SUM(estimated_cost_usd) from agent_logs last 30 days | > $50/month |
| Prompt cache hit rate | cache_read_tokens / (cache_read_tokens + input_tokens) | < 50% (indicates caching not working) |

### Query Performance Metrics

| Metric | Computation | Alert Threshold |
|--------|------------|----------------|
| Query latency P50 | 50th percentile of total_ms from query_logs | > 800ms |
| Query latency P95 | 95th percentile of total_ms from query_logs | > 3,000ms |
| Retrieval precision proxy | citation_coverage from synthesis_logs (indirect) | < 0.85 |
| Zero-result rate | queries with final_fragments = 0 / total queries | > 20% (indicates coverage gap) |
| Citation audit fail rate | (1 - audit_passed) from synthesis_logs | > 10% |

### System Health Metrics

| Metric | Computation | Alert Threshold |
|--------|------------|----------------|
| Database file size | os.path.getsize("tikg.db") | > 3GB |
| Fragment count total | COUNT(*) FROM fragments WHERE is_deleted=0 | Track growth (no threshold) |
| Embedding coverage | fragments with is_embedded=1 / total fragments | < 99% |
| Graph edge count | COUNT(*) from Kuzu edge tables | Track growth (no threshold) |
| Orphaned fragments | fragments with no embedding | > 50 (indicates EmbeddingAgent failure) |

---

## Alerting Thresholds

Since TIKG is a personal system with no external monitoring infrastructure, "alerting" means:
1. `tikg stats` CLI command displays current metric values vs. thresholds
2. Post-ingestion summary surfaces any threshold breaches
3. The `tools/validate_specs.py` script checks system health alongside spec validation

### `tikg stats` Output Format

```
TIKG System Status
══════════════════════════════════════
Fragment Store
  Total fragments:         12,847  ✓
  Embedded:               12,843  ✓ (99.97%)
  Avg confidence:           0.81  ✓
  Duplicates:                 94  ✓ (0.73%)

Knowledge Graph
  Total edges:             31,204  ✓
  Connectivity:             73.2%  ✓ (target: >70%)

Last Ingestion Run (2026-03-10)
  Conversations:               87  ✓
  Fragments created:        1,753  ✓
  Validation failures:          4  ✓ (0.9%)
  Fallback extractions:         2  ✓ (0.5%)
  Cost: $1.23

API Costs (last 30 days)
  Total spend:              $8.43  ✓
  Token cache hit rate:     84.2%  ✓

Query Performance (last 7 days)
  Queries run:                 23
  Latency P50:               412ms  ✓
  Latency P95:             1,847ms  ✓
  Zero-result rate:          4.3%  ✓
  Citation audit pass:       91.3%  ✓

⚠ WARNINGS:
  - None

✗ ALERTS:
  - None
```

---

## Cost Tracking Method

### Per-Call Cost Tracking

Every `llm_caller` invocation records token usage in `agent_logs`:

```python
# After each LLM call
cost_per_1k_input = {
    "claude-sonnet-4-20250514": 0.003,
    "claude-haiku-4-5-20251001": 0.00025,
}
cost_per_1k_output = {
    "claude-sonnet-4-20250514": 0.015,
    "claude-haiku-4-5-20251001": 0.00125,
}

# Prompt cache: cache_read_tokens billed at 10% of input rate
# Prompt cache: cache_write_tokens billed at 125% of input rate

estimated_usd = (
    (input_tokens / 1000) * cost_per_1k_input[model]
    + (output_tokens / 1000) * cost_per_1k_output[model]
    + (cache_read_tokens / 1000) * cost_per_1k_input[model] * 0.1
    + (cache_write_tokens / 1000) * cost_per_1k_input[model] * 1.25
)
```

### Cost Reports

```sql
-- Cost by agent type (last 30 days)
SELECT agent_type,
       COUNT(*) as calls,
       SUM(input_tokens) as total_input,
       SUM(output_tokens) as total_output,
       SUM(estimated_cost_usd) as total_cost_usd
FROM agent_logs
WHERE started_at > datetime('now', '-30 days')
GROUP BY agent_type
ORDER BY total_cost_usd DESC;

-- Cost by ingestion run
SELECT r.run_id, r.source_file, r.estimated_cost_usd, r.fragments_stored
FROM ingestion_runs r
ORDER BY r.started_at DESC LIMIT 10;
```

---

## Dashboard Plan

The monitoring dashboard is a CLI command (`tikg stats`) rather than a web dashboard for the MVP. A web dashboard is planned for Phase 6.

### `tikg stats` Sections

1. **Fragment Store** — counts, embedding coverage, avg confidence
2. **Knowledge Graph** — edge counts, connectivity percentage
3. **Last Ingestion Run** — conversation/fragment counts, validation failures, cost
4. **API Costs** — last 30 days total, cache hit rate, per-agent breakdown
5. **Query Performance** — latency percentiles, zero-result rate, audit pass rate
6. **Warnings and Alerts** — any metrics above threshold

### Phase 6 Web Dashboard Metrics (planned)

When the web interface is built:
- Fragment timeline (fragments added per week over time)
- Domain distribution pie chart
- Project fragment counts bar chart
- Query latency trend over time
- Monthly cost trend
- Knowledge graph connectivity score over time

---

## Log Retention

All telemetry tables grow over time. The following retention policy applies to prevent unbounded database growth.

### Retention Policy by Table

| Table | Default Retention | Configurable Via | Pruning Method |
|-------|------------------|-----------------|----------------|
| `agent_logs` | 1 year | `LOG_RETENTION_DAYS` | DELETE WHERE started_at < cutoff |
| `query_logs` | 6 months | `QUERY_LOG_RETENTION_DAYS` | DELETE WHERE executed_at < cutoff |
| `synthesis_logs` | 6 months | `QUERY_LOG_RETENTION_DAYS` | DELETE WHERE executed_at < cutoff |
| `validation_failures` | 1 year | `LOG_RETENTION_DAYS` | DELETE WHERE failed_at < cutoff |
| `api_errors` | 1 year | `LOG_RETENTION_DAYS` | DELETE WHERE occurred_at < cutoff |
| `ingestion_runs` | Indefinite | N/A — small table | No pruning |
| `ingestion_progress` | Indefinite | N/A — small table | No pruning |
| `fragments` | Indefinite | N/A — core data | Soft-delete only (is_deleted=1) |

### Pruning Command

```bash
tikg maintenance prune-logs
```

This command:
1. Reads retention config from `Settings`
2. Deletes rows from `agent_logs`, `query_logs`, `synthesis_logs`, `validation_failures`, `api_errors` older than the configured cutoff
3. Runs `VACUUM` to reclaim disk space
4. Reports rows deleted and space reclaimed

### SQLite Database Size Management

SQLite does not shrink the database file after deletes without a `VACUUM`. The pruning command runs `VACUUM` automatically. For databases > 1GB, use `VACUUM INTO` to avoid locking the primary file:

```sql
VACUUM INTO 'data/tikg_compacted.db';
-- Then swap files
```

### Retention Config Defaults

```python
# core/config.py
LOG_RETENTION_DAYS: int = 365        # agent_logs, validation_failures, api_errors
QUERY_LOG_RETENTION_DAYS: int = 180  # query_logs, synthesis_logs
```

---

## Validation Checklist

- [x] Every logged event has: format, destination table, and trigger
- [x] Additional log tables defined with SQL schema (query_logs, synthesis_logs, validation_failures, api_errors)
- [x] Pipeline health metrics table covers all pipeline stages
- [x] API cost metrics include cache hit rate (critical for cost optimization)
- [x] Query performance metrics include zero-result rate (important UX signal)
- [x] Alert thresholds defined for all metrics with specific numeric values
- [x] `tikg stats` output format shown with actual example values
- [x] Cost calculation method shows exact formula including cache pricing
- [x] SQL cost report queries provided
- [x] Dashboard plan distinguishes MVP (CLI) from Phase 6 (web) scope
- [ ] Log rotation policy not yet defined — SQLite database could grow indefinitely without pruning old agent_logs entries
- [ ] `tikg stats` command not yet implemented — pending Phase 1 CLI work
