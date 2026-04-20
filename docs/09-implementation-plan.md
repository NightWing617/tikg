# 09 — Implementation Plan

**Project:** Time-Indexed Knowledge Graph (TIKG)
**Version:** 1.1
**Date:** April 2026
**Status:** DRAFT
**Changelog:** v1.1 — Added schema migration task [P0-9], embedding router task [P1-24], DataClass auto-classifier task [P1-25], nightly reindex cron task [P1-26], async mobile capture pathway [P6+]. Resolves audit issues R6, R7, R9, R10.

---

## Project Phases

| Phase | Goal | Key Deliverables | Estimated Effort |
|-------|------|-----------------|-----------------|
| Phase 0: Foundation | Repo structure, schemas (v1.1), config, migrations, test harness | `core/models.py`, `core/config.py`, `core/constants.py`, `storage/migrations/001_initial.sql`, `storage/migrations/002_add_data_class.sql`, test fixtures, CI pipeline | 2–3 days |
| Phase 1: Ingestion MVP | Ingest real conversations, store fragments | ParserAgent, SegmentationAgent, FragmentationAgent, MetadataAgent (with DataClass classifier), EmbeddingAgent + embedding_router, nightly reindex cron, CLI `tikg ingest` | 6–8 days |
| Phase 2: Retrieval MVP | Query fragments semantically | RetrievalAgent (hybrid search + mode classification), SynthesisAgent (basic), CLI `tikg query` | 3–4 days |
| Phase 3: Knowledge Graph | Build and traverse relationship graph | RelationshipAgent, Kuzu integration, graph-expanded retrieval | 3–4 days |
| Phase 4: Intelligence | Insight generation, project analysis | InsightAgent, cluster analysis, gap detection, CLI `tikg insight` | 3–5 days |
| Phase 5: Quality & Hardening | Evaluation, benchmarking, edge cases | Benchmark suite, fixture dataset, quality audit tooling, prompt refinement | 3–5 days |
| Phase 6: Interface | Web UI and Obsidian sync | FastAPI web backend, basic React frontend, Obsidian markdown export | 4–6 days |
| Phase 7: Mobile Capture | Async capture from iPhone | Capture endpoint, queue processor, iPhone Shortcut docs, CLI capture command | 2–3 days (deferred) |

**Total estimated effort (solo developer with Claude Code):** 24–36 days (phases 0–6). Phase 7 is optional post-launch.

---

## Task Dependency Graph

```
Phase 0: Foundation
  ├── [P0-1] Create core/models.py (Pydantic schemas) — include DataClass enum, schema_version,
  │          needs_reindex, data_class fields on EnrichedFragment (schema v1.1)
  ├── [P0-2] Create core/config.py (settings, AGENT_CONFIG)
  ├── [P0-3] Create core/constants.py (taxonomy, registry, enums) — include DataClass enum,
  │          CLINICAL auto-classification patterns list
  ├── [P0-4] Create storage/migrations/001_initial.sql (schema v1.0 base tables)
  ├── [P0-5] Create storage/migrations/002_add_data_class.sql (schema v1.1 — see 04-data-spec.md)
  ├── [P0-6] Initialize SQLite DB with schema + sqlite-vec (run both 001 and 002 migrations)
  ├── [P0-7] Initialize Kuzu graph with schema
  ├── [P0-8] Create tests/conftest.py + DB fixtures
  └── [P0-9] Set up CI pipeline — add spec-validation step that checks schema_version consistency
              across all fixture fragments

Phase 1: Ingestion (depends on P0)
  ├── [P1-1] tools/io/file_extractor.py
  ├── [P1-2] tools/io/format_detector.py
  ├── [P1-3] ingestion/parsers/claude_parser.py       (depends P1-1, P1-2)
  ├── [P1-4] ingestion/parsers/chatgpt_parser.py      (depends P1-1, P1-2)
  ├── [P1-5] tools/nlp/token_counter.py
  ├── [P1-6] tools/nlp/topic_shift_detector.py        (depends P1-5)
  ├── [P1-7] ingestion/segmenter.py                   (depends P1-5, P1-6)
  ├── [P1-8] tools/ai/llm_caller.py
  ├── [P1-9] tools/nlp/schema_validator.py
  ├── [P1-10] agents/fragmentation_agent.py           (depends P1-8, P1-9)
  ├── [P1-11] tools/ai/ollama_embedder.py
  ├── [P1-12] tools/storage/vec0_writer.py
  ├── [P1-13] agents/embedding_agent.py               (depends P1-11, P1-12)
  ├── [P1-14] tools/nlp/domain_classifier.py
  ├── [P1-15] tools/nlp/project_classifier.py
  ├── [P1-16] tools/nlp/tag_normalizer.py
  ├── [P1-17] agents/metadata_agent.py                (depends P1-14..16)
  ├── [P1-18] tools/storage/fragment_writer.py
  ├── [P1-19] agents/parser_agent.py                  (depends P1-3, P1-4)
  ├── [P1-20] agents/segmentation_agent.py            (depends P1-7)
  ├── [P1-21] orchestration/supervisor.py
  ├── [P1-22] orchestration/pipeline.py               (Ingestion DAG)
  ├── [P1-23] interfaces/cli/ingest_cmd.py
  ├── [P1-24] tools/ai/embedding_router.py            (DataClass → provider routing logic;
  │            CLINICAL → Ollama only; cross-field validator integration)
  ├── [P1-25] Update agents/metadata_agent.py         (DataClass auto-classifier using
  │            CLINICAL_PATTERNS from core/constants.py; default to PERSONAL when uncertain)
  └── [P1-26] interfaces/cli/maintenance_cmd.py       (`tikg maintenance reindex-dirty`:
              nightly cron target; queries needs_reindex=1; re-embeds via Ollama only for
              CLINICAL, standard routing for others; updates needs_reindex=0 on success)

Phase 2: Retrieval (depends on P1)
  ├── [P2-1] tools/ai/query_embedder.py
  ├── [P2-2] tools/search/vector_searcher.py
  ├── [P2-3] tools/search/fts_searcher.py
  ├── [P2-4] tools/search/hybrid_ranker.py
  ├── [P2-5] tools/storage/fragment_hydrator.py
  ├── [P2-6] agents/retrieval_agent.py                (depends P2-1..5)
  ├── [P2-7] tools/ai/context_window_assembler.py
  ├── [P2-8] tools/nlp/citation_extractor.py
  ├── [P2-9] tools/nlp/citation_auditor.py
  ├── [P2-10] agents/synthesis_agent.py               (depends P2-6..9)
  ├── [P2-11] orchestration/query_pipeline.py
  └── [P2-12] interfaces/cli/query_cmd.py

Phase 3: Knowledge Graph (depends on P1)
  ├── [P3-1] storage/graph_store.py (Kuzu connection wrapper)
  ├── [P3-2] tools/storage/kuzu_edge_writer.py
  ├── [P3-3] tools/search/graph_expander.py
  ├── [P3-4] agents/relationship_agent.py             (depends P3-1..3)
  ├── [P3-5] Update retrieval_agent.py to use graph_expander (depends P2-6, P3-3)
  └── [P3-6] Add graph node writes to fragment_writer.py

Phase 4: Intelligence (depends on P2, P3)
  ├── [P4-1] tools/analysis/clusterer.py
  ├── [P4-2] tools/analysis/connectivity.py
  ├── [P4-3] tools/analysis/temporal.py
  ├── [P4-4] tools/analysis/project_aggregator.py
  ├── [P4-5] tools/analysis/gap_detector.py
  ├── [P4-6] agents/insight_agent.py                  (depends P4-1..5)
  ├── [P4-7] orchestration/analysis_pipeline.py
  └── [P4-8] interfaces/cli/insight_cmd.py

Phase 5: Quality
  ├── [P5-1] Create 25 fixture conversations in tests/fixtures/
  ├── [P5-2] Create 50 labeled retrieval queries in tests/fixtures/
  ├── [P5-3] Run first full benchmark suite
  ├── [P5-4] Refine fragmentation prompt based on audit
  └── [P5-5] Run tools/validate_specs.py and resolve all FAIL items

Phase 6: Interface (depends on P2, P3, P4)
  ├── [P6-1] interfaces/web/api/ (FastAPI routes)
  ├── [P6-2] interfaces/web/frontend/ (basic UI)
  └── [P6-3] interfaces/obsidian_sync/ (markdown export)

Phase 7: Async Mobile Capture (depends on P6 — optional, deferred)
  ├── [P7-1] interfaces/web/api/capture_endpoint.py
  │          FastAPI POST /capture endpoint. Accepts: {text, type, source, data_class}.
  │          Writes directly to Inbox queue (SQLite table: capture_queue).
  │          No LLM processing at capture time — minimal latency for iPhone use.
  ├── [P7-2] orchestration/capture_processor.py
  │          Scheduled job (runs every 30 min via n8n or cron).
  │          Reads capture_queue, runs full pipeline on each item,
  │          writes to fragments + Obsidian vault.
  ├── [P7-3] iPhone Shortcut configuration
  │          Shortcut: Share Sheet / Widget → POST to localhost capture endpoint.
  │          Voice memo flow: Shortcut → Whisper transcription → POST.
  │          (Documented in docs/mobile-capture-setup.md, not code)
  └── [P7-4] interfaces/cli/capture_cmd.py
              `tikg capture "quick thought text"` — CLI shortcut for desktop capture
              that bypasses the full pipeline and queues for async processing.
```

---

## Milestones

| Milestone | Description | Success Criteria | Target |
|-----------|-------------|-----------------|--------|
| M0: Scaffold | Repo structure, schemas, CI | `python tools/validate_specs.py` runs without error; all spec docs present; CI passing | Week 1 |
| M1: First Ingestion | Real conversations produce stored fragments | 10 real conversations ingested; fragments in DB; FTS queryable | Week 2 |
| M2: First Query | Semantic search returns relevant results | `tikg query` returns ≥ 3 relevant fragments for a known topic | Week 3 |
| M3: Graph Active | Knowledge graph built and used in retrieval | RelationshipAgent creating edges; graph expansion improving retrieval | Week 4 |
| M4: Insight Generation | InsightAgent produces actionable insights | At least one non-trivial insight per analysis run | Week 5 |
| M5: Production Corpus | Full historical conversation archive ingested | All available conversations processed; benchmark suite run | Week 6–7 |
| M6: Quality Gate | System meets all metric targets | All metrics in `07-evaluation-benchmark-plan.md` at or above target | Week 8 |

---

## Risk Register

| Risk | Probability | Impact | Mitigation | Owner |
|------|------------|--------|-----------|-------|
| Anthropic API rate limits slow batch ingestion | HIGH | MEDIUM | Implement proper backoff + concurrency limits; plan for overnight ingestion runs | Implementation |
| Fragment quality poor on first prompt version | MEDIUM | HIGH | Build benchmark suite before bulk ingestion; refine prompt on fixture set first | Prompt tuning |
| sqlite-vec performance insufficient at target scale | LOW | HIGH | Benchmark at 50k, 100k, 200k milestones; Qdrant migration path documented and ready | Architecture |
| Embedding model version lock-in creates migration pain | MEDIUM | MEDIUM | Track `embedding_model_version` from day 1; re-embedding pipeline scripted before needed | Data hygiene |
| Kuzu write contention during parallel ingestion | MEDIUM | LOW | Serialize Kuzu writes via asyncio lock; writes are non-blocking (async stage 6) | Implementation |
| LLM schema validation failures exceed 10% rate | MEDIUM | MEDIUM | Correction loop handles this; fallback extractor handles persistent failures | Resilience |
| Conversation export format changes by Claude/OpenAI | LOW | HIGH | Format detection + parser registry designed for extensibility; new parsers < 1 day to add | Maintainability |
| Personal data in fragments unintentionally exposed | LOW | HIGH | Local-only storage by default; API transmission covered by Anthropic privacy policy; documented in security spec | Security |
| CLINICAL fragment routed to external embedding API | LOW | CRITICAL | embedding_router.py hardcodes CLINICAL → Ollama only; Pydantic cross-field validator rejects at schema level; tikg stats shows data_class breakdown post-run | Security |
| Schema drift: inconsistent schema_version across corpus | MEDIUM | HIGH | schema_version field on every fragment from v1.0+; CI spec-validation checks consistency; migration scripts handle upgrades cleanly | Data hygiene |
| Insight quality too low to be useful | MEDIUM | MEDIUM | Quality threshold (0.6 min) suppresses poor insights; prompt refinement based on first runs | Prompt tuning |

---

## Rollout Strategy

### Phase 0–1 (Foundation + Ingestion)

Start with the fixture dataset (25 conversations) before touching real historical data. This allows:
- Prompt quality validation before incurring bulk ingestion costs
- Schema validation with known expected outputs
- Benchmark baseline establishment

### Phase 2–3 (Retrieval + Graph)

Test retrieval quality against the fixture corpus before ingesting the full archive. Run the 50-query benchmark suite to verify retrieval meets minimum targets (Precision@10 > 0.70 at minimum).

### Phase 4 (Full Archive Ingestion)

Only ingest the full historical conversation archive after:
- Fragment quality benchmark passes (atomicity > 80%, self-containedness > 80%)
- Retrieval benchmark passes minimum targets
- `tools/validate_specs.py` reports no FAIL items

**Estimated full archive ingestion cost:** At $0.003 per 1,000 tokens (sonnet-4) with ~3,000 tokens per conversation (input), a corpus of several thousand conversations ≈ $10–50 depending on size. With prompt caching reducing repeated system prompt cost by ~90%, actual cost is typically 60–80% lower than the naive estimate.

### Continuous Ingestion

After the initial archive is ingested:
- New exports ingested periodically via `tikg ingest ~/Downloads/claude_export_latest.zip`
- Incremental mode (default) skips all already-ingested conversations
- RelationshipAgent connects new fragments to existing graph automatically
- The corpus grows unboundedly as new conversations are exported and ingested

---

## Validation Checklist

- [x] Project phases table includes goal, deliverables, and estimated effort
- [x] Task dependency graph covers all 6 phases with explicit dependencies
- [x] Each task in dependency graph maps to a specific file path
- [x] Milestones have specific, measurable success criteria
- [x] Risk register covers at least 8 risks with probability, impact, and mitigation
- [x] Rollout strategy defines the sequence: fixture → benchmark → archive
- [x] Ingestion cost estimate provided without hardcoding a fixed corpus size
- [x] Continuous ingestion workflow described post-launch
- [ ] Specific timeline dates not set — effort estimates in days/weeks only
- [ ] Claude Code agent workflow for each phase not yet documented — add when Claude Code is configured for this repo
- [x] Phase 0 updated to include schema v1.1 migration files (P0-5, P0-9) (v1.1)
- [x] Phase 1 updated with embedding_router [P1-24], DataClass classifier [P1-25], reindex cron [P1-26] (v1.1)
- [x] Phase 7 (Async Mobile Capture) defined as deferred optional phase (v1.1)
- [x] Risk register updated with CLINICAL routing risk and schema drift risk (v1.1)
