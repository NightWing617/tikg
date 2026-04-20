# 08 — Testing Plan

**Project:** Time-Indexed Knowledge Graph (TIKG)
**Version:** 1.0
**Date:** March 2026
**Status:** DRAFT

---

## Testing Philosophy

The TIKG system has three categories of components that require different testing approaches:

1. **Deterministic components** (parsers, segmenters, storage tools, ranking algorithms): Full unit test coverage with precise expected outputs. These should have zero flakiness.

2. **LLM-dependent components** (fragmentation, metadata, synthesis, relationship detection): Tested using mocked LLM responses for unit tests. Integration tests use real API calls against fixture data and evaluate output quality with tolerances, not exact matches.

3. **Agent orchestration** (SupervisorAgent DAG execution, error recovery, concurrency): Tested with injected failures to verify resilience behavior. Unit tests mock all executor agents.

The guiding principle: **test the contract, not the implementation.** Every agent and tool has typed Pydantic inputs and outputs. A test that verifies the output schema is valid and semantically reasonable is more valuable than a test that checks for exact string matches in LLM output.

---

## Unit Test Coverage Targets

| Module | Target Coverage | Notes |
|--------|----------------|-------|
| `core/models.py` | 100% | All Pydantic validators tested |
| `core/constants.py` | 100% | Taxonomy and registry completeness checks |
| `ingestion/parsers/claude_parser.py` | 95% | Full format coverage including edge cases |
| `ingestion/parsers/chatgpt_parser.py` | 95% | Full format coverage |
| `ingestion/segmenter.py` | 90% | Segmentation logic including overflow/underflow |
| `tools/io/file_extractor.py` | 90% | ZIP, JSON, directory modes |
| `tools/io/format_detector.py` | 95% | All known + unknown format cases |
| `tools/nlp/token_counter.py` | 100% | Deterministic |
| `tools/nlp/topic_shift_detector.py` | 85% | Heuristic scoring logic |
| `tools/nlp/schema_validator.py` | 100% | All validation paths |
| `tools/nlp/tag_normalizer.py` | 90% | Synonym resolution, dedup |
| `tools/search/hybrid_ranker.py` | 100% | RRF algorithm is deterministic |
| `tools/search/vector_searcher.py` | 80% | Requires test DB fixture |
| `tools/search/fts_searcher.py` | 80% | Requires test DB fixture |
| `tools/storage/fragment_writer.py` | 85% | Includes FTS trigger verification |
| `tools/storage/vec0_writer.py` | 85% | Includes validation failure paths |
| `tools/ai/llm_caller.py` | 85% | Retry logic tested with mock HTTP |
| `tools/ai/ollama_embedder.py` | 80% | Failover to Voyage AI tested |
| `agents/supervisor.py` | 85% | DAG construction, failure routing |
| `retrieval/rag_pipeline.py` | 80% | Pipeline assembly tested with mocks |

**Overall target:** > 85% line coverage across `tools/`, `core/`, and `ingestion/`. Agent files may be lower due to LLM dependency.

---

## Unit Test Scenarios

### Parser Tests (`tests/unit/test_parsers.py`)

```
test_claude_parser_standard_conversation
  Input: Valid claude.ai JSON with 10 messages
  Assert: Conversation model valid, message_count=10, content_hash set

test_claude_parser_empty_messages
  Input: Claude JSON with 0 chat_messages
  Assert: Conversation rejected with reason EMPTY_CONVERSATION

test_claude_parser_missing_fields
  Input: Claude JSON missing "created_at"
  Assert: Parser uses last_message_at as fallback; warning logged

test_chatgpt_parser_mapping_structure
  Input: Valid ChatGPT export with mapping graph
  Assert: Messages ordered correctly by parent→child traversal

test_format_detector_claude
  Input: Claude JSON sample
  Assert: detected_format="claude", confidence > 0.8

test_format_detector_chatgpt
  Input: ChatGPT JSON sample
  Assert: detected_format="chatgpt", confidence > 0.8

test_format_detector_unknown
  Input: Arbitrary JSON structure
  Assert: detected_format="unknown", confidence=0.0

test_deduplication_skips_existing
  Input: Conversation with hash already in conversations table
  Assert: Conversation added to skipped_duplicates list
```

### Segmentation Tests (`tests/unit/test_segmenter.py`)

```
test_segmentation_respects_max_tokens
  Input: Conversation with single 6,000-token message
  Assert: Block split at message boundary; no block exceeds 4,000 tokens

test_segmentation_merges_small_blocks
  Input: Conversation with 3 consecutive 200-token blocks
  Assert: Merged into single block > 500 tokens

test_segmentation_detects_topic_shift
  Input: Conversation with explicit "Now let's talk about X" message
  Assert: Block boundary created at that message

test_segmentation_coverage
  Input: Any conversation
  Assert: Sum of block.msg_end_idx - block.msg_start_idx == total messages (no gaps)
```

### Tool Tests (`tests/unit/test_tools.py`)

```
test_hybrid_ranker_rrf_formula
  Input: Three ranked lists with known items
  Assert: Fusion scores match manual RRF calculation

test_hybrid_ranker_empty_list
  Input: One empty ranked list, two non-empty
  Assert: Empty list contributes 0 score; other lists combined correctly

test_schema_validator_valid_fragment
  Input: Valid RawFragment JSON string
  Assert: is_valid=True, parsed_data populated

test_schema_validator_missing_field
  Input: JSON missing "confidence" field
  Assert: is_valid=False, validation_errors contains "confidence"

test_schema_validator_wrong_enum
  Input: JSON with fragment_type="RANDOM_TYPE"
  Assert: is_valid=False, validation_errors contains "fragment_type"

test_token_counter_accuracy
  Input: "Hello world" (known: 2 tokens)
  Assert: token_count == 2

test_temporal_hierarchy_builder
  Input: datetime(2026, 3, 10)
  Assert: year=2026, month=3, week_of_year=11, day_of_year=69
```

---

## Integration Test Scenarios

Integration tests use real SQLite databases (created in `/tmp` and cleaned up after each test) and mock LLM/embedding APIs.

### Ingestion Pipeline Integration (`tests/integration/test_ingestion_pipeline.py`)

```
test_full_ingestion_happy_path
  Setup: Empty test DB, 3 fixture conversations
  Action: Run full ingestion pipeline with mocked LLM/embeddings
  Assert:
    - conversations table has 3 records
    - fragments table has expected count (mock returns deterministic fragments)
    - fragment_embeddings has same count as fragments
    - FTS virtual table is queryable
    - Kuzu has Fragment nodes matching fragment count

test_ingestion_deduplication
  Setup: DB with 1 conversation already ingested
  Action: Re-ingest same export ZIP
  Assert:
    - conversation skipped_duplicates count = 1
    - No new fragments created
    - ingestion_runs.skipped_duplicates = 1

test_ingestion_resumable_on_failure
  Setup: Ingestion run with 5 conversations, inject failure at conversation 3
  Action: Resume ingestion
  Assert:
    - Conversations 1 and 2 not re-processed
    - Conversations 3, 4, 5 processed
    - ingestion_progress table has correct checkpoints

test_fragmentation_schema_validation_correction_loop
  Setup: Mock LLM returns invalid JSON on first call, valid on second
  Assert:
    - correction_prompter invoked once
    - fragments extracted from second (corrected) response
    - agent_logs records 2 LLM calls for this block

test_fragmentation_fallback_on_persistent_failure
  Setup: Mock LLM always returns invalid JSON
  Assert:
    - rule_based_fallback_extractor invoked after 3 attempts
    - Fragments have extraction_model = "rule_based_fallback"
    - Fragments have confidence = 0.4
```

### Retrieval Pipeline Integration (`tests/integration/test_retrieval_pipeline.py`)

```
test_vector_search_returns_relevant_fragments
  Setup: Test DB with 100 fragments including known similar ones
  Action: Search for fragment similar to known fragment
  Assert: That fragment appears in top-5 results

test_fts_search_keyword_match
  Setup: Test DB with fragment containing "Reciprocal Rank Fusion"
  Action: FTS search for "reciprocal rank fusion"
  Assert: That fragment appears in results

test_hybrid_ranking_combines_signals
  Setup: Test DB where vector search and FTS return different top-3
  Action: Hybrid search for query matching both
  Assert: Fragments from both result sets appear in top-10

test_graph_expansion_finds_related
  Setup: Test DB with two related fragments connected by BUILDS_ON edge
  Action: Search that retrieves only the first fragment in initial results
  Assert: Graph expansion includes the second fragment

test_filters_applied_correctly
  Setup: Test DB with fragments from 2026-01 and 2026-03
  Action: Search with date_from=2026-02-01
  Assert: Only 2026-03 fragments returned
```

### Query Pipeline Integration (`tests/integration/test_query_pipeline.py`)

```
test_end_to_end_query_with_synthesis
  Setup: Test DB with 50 fragments, mocked synthesis LLM
  Action: Run full query pipeline
  Assert:
    - SynthesisResponse returned
    - citations list is non-empty
    - audit_result.audit_passed = True
    - response_confidence > 0.5

test_synthesis_empty_retrieval_handling
  Setup: Empty test DB
  Action: Run query for a topic with no fragments
  Assert:
    - Response mentions no knowledge found
    - No exception raised
    - citations list is empty
```

---

## End-to-End Scenario Tests

These tests run against a real local environment (real Ollama, real SQLite). They are slower and are not run in CI by default — they run in the `e2e` test profile.

```
E2E-01: Full ingestion of 25-conversation fixture dataset
  Action: tikg ingest tests/fixtures/conversations/
  Assert:
    - All conversations ingested without FAILED status
    - Fragment count in expected range (400–600)
    - All fragments have embeddings
    - Graph has > 200 edges

E2E-02: Query returns grounded synthesis
  Action: tikg query "what have I designed about RAG pipeline architecture?"
  Assert:
    - Response returned in < 5 seconds
    - Response contains at least 3 fragment citations
    - citation_auditor reports audit_passed = True

E2E-03: Incremental ingestion skips duplicates
  Action: Run E2E-01 twice on same fixture
  Assert:
    - Second run skipped_duplicates = 25
    - Fragment count unchanged after second run

E2E-04: Insight generation identifies gap
  Action: tikg insight --type GAP --project "Horse Racing AI"
  Assert:
    - At least one insight returned
    - Insight has actionable_next_steps
    - Insight confidence > 0.6

E2E-05: Query with domain filter
  Action: tikg query "architecture decisions" --domain "AI Engineering"
  Assert:
    - All returned fragments have "AI Engineering" in domain field
```

---

## Test Data Strategy

### Fixture Conversations

25 fixture conversations are stored in `tests/fixtures/conversations/` as normalized JSON files (TIKG Conversation schema, not raw platform exports). This avoids dependence on export format parsing in retrieval/synthesis tests.

Each fixture file is accompanied by a `.labels.json` ground truth file.

### Mock LLM Responses

All unit and integration tests mock LLM calls via `tests/fixtures/llm_responses/`:

```
tests/fixtures/llm_responses/
  fragmentation/
    valid_response_standard.json    # 5-fragment valid response
    valid_response_empty.json       # [] (transactional block)
    invalid_json.json               # Malformed JSON
    schema_error.json               # Valid JSON but wrong schema
    valid_after_correction.json     # Valid response simulating correction loop success
  synthesis/
    grounded_response.txt           # Response with proper [KF_xxxxx] citations
    ungrounded_response.txt         # Response with hallucinated content (for audit tests)
```

### Test Database Fixtures

```python
# tests/conftest.py

@pytest.fixture
def test_db(tmp_path):
    """Creates a fresh SQLite test database with schema initialized."""
    db_path = tmp_path / "test_tikg.db"
    init_schema(db_path)
    return db_path

@pytest.fixture
def populated_test_db(test_db, fixture_fragments):
    """Test DB pre-populated with 50 fixture fragments and embeddings."""
    write_fragments(test_db, fixture_fragments)
    write_embeddings(test_db, generate_test_embeddings(fixture_fragments))
    return test_db
```

---

## CI Integration

### GitHub Actions Workflow (`.github/workflows/test.yml`)

```yaml
name: Test Suite

on: [push, pull_request]

jobs:
  unit-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v4
        with:
          python-version: "3.12"
      - run: pip install -e ".[test]"
      - run: pytest tests/unit/ -v --cov=. --cov-report=xml
      - run: python tools/validate_specs.py  # Validate all spec docs pass

  integration-tests:
    runs-on: ubuntu-latest
    env:
      ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY_TEST }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v4
      - run: pip install -e ".[test]"
      - run: pytest tests/integration/ -v --timeout=120
```

### Test Commands

```bash
# Run unit tests only (fast, no API calls)
pytest tests/unit/ -v

# Run unit + integration tests with mocked APIs
pytest tests/unit/ tests/integration/ -v

# Run with coverage report
pytest tests/unit/ tests/integration/ --cov=tikg --cov-report=html

# Run E2E tests (requires Ollama running locally)
pytest tests/ -m e2e -v

# Validate spec documents
python tools/validate_specs.py
```

---

## Validation Checklist

- [x] Testing philosophy distinguishes deterministic, LLM-dependent, and orchestration components
- [x] Coverage targets defined per module with justification for < 100% targets
- [x] Unit test scenarios named with Input/Assert structure
- [x] Integration tests cover happy path, dedup, resume, correction loop, and fallback
- [x] End-to-end scenarios numbered (E2E-XX) and cover ingestion, query, and insight
- [x] Test data strategy describes fixture structure and mock LLM response format
- [x] conftest.py fixtures defined for test DB and populated DB
- [x] CI workflow specified with unit and integration job separation
- [x] Test commands documented for local development
- [ ] E2E tests require Ollama running locally — CI pipeline does not currently run E2E tests
- [ ] Fixture conversations not yet created — pending Phase 1 implementation
