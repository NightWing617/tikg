# 07 — Evaluation & Benchmark Plan

**Project:** Time-Indexed Knowledge Graph (TIKG)
**Version:** 1.0
**Date:** March 2026
**Status:** DRAFT

---

## Evaluation Goals

The evaluation system serves three purposes:

1. **Quality assurance during development.** Automated metrics catch regressions before they reach production. Every pipeline change must be benchmarked before merge.

2. **Continuous system monitoring.** Running evaluations on a monthly cadence catches model drift, data quality degradation, and performance regressions in deployed systems.

3. **Prompt iteration guidance.** A/B evaluation of prompt versions provides objective signal for which prompt version performs better before promoting a new version.

---

## Metrics Defined

| Metric | Definition | Target Value | Measurement Frequency |
|--------|-----------|-------------|----------------------|
| Fragment extraction — Atomicity | % of sampled fragments that contain exactly one idea (human rated 1–5, score ≥ 4) | > 85% | Quarterly (100 fragments) |
| Fragment extraction — Self-containedness | % of sampled fragments understandable without conversation context (human rated) | > 85% | Quarterly |
| Fragment extraction — Type accuracy | % of sampled fragments with correct FragmentType assignment | > 88% | Quarterly |
| Fragment density | Fragments per 1,000 input tokens (expected: 2–8) | 2–8 range | Every ingestion run |
| Schema validation pass rate | % of LLM extraction responses passing Pydantic validation on first attempt | > 90% | Every ingestion run |
| Correction loop rate | % of extractions requiring correction prompts | < 10% | Every ingestion run |
| Fallback invocation rate | % of blocks falling back to rule-based extractor | < 2% | Every ingestion run |
| Average fragment confidence | Mean confidence score across all extracted fragments | > 0.78 | Every ingestion run |
| Domain classification accuracy | % of sampled fragments with correct domain (human rated) | > 92% | Monthly (50 fragments) |
| Project classification recall | % of project-relevant fragments correctly tagged | > 88% | Monthly |
| Dedup precision | % of fragments marked is_duplicate that are true semantic duplicates | > 97% | Quarterly |
| Dedup recall | % of true duplicate fragments that were correctly detected | > 85% | Quarterly |
| Embedding success rate | % of fragments successfully embedded | > 99.5% | Every ingestion run |
| Relationship precision | % of graph edges judged semantically valid (human rated) | > 88% | Quarterly |
| Graph connectivity | % of fragments reachable from any other within 4 hops | > 70% | Monthly |
| Retrieval Precision@5 | Of top-5 results, % judged relevant to query | > 0.80 | Monthly benchmark |
| Retrieval Precision@10 | Of top-10 results, % judged relevant | > 0.75 | Monthly benchmark |
| Retrieval Recall@10 | % of truly relevant fragments appearing in top-10 | > 0.65 | Monthly benchmark |
| MRR (Mean Reciprocal Rank) | Mean of reciprocal ranks of first relevant result | > 0.75 | Monthly benchmark |
| NDCG@10 | Normalized Discounted Cumulative Gain at 10 | > 0.70 | Monthly benchmark |
| Graph expansion value | % of final top-15 results from graph expansion only | 10–25% | Monthly benchmark |
| Retrieval latency P50 | Median end-to-end retrieval time | < 500ms | Every query |
| Retrieval latency P95 | 95th percentile retrieval time | < 1,500ms | Every query |
| Synthesis citation coverage | % of factual claims with valid citations | > 90% | Every synthesis |
| Synthesis citation validity | % of citations semantically relevant to their claim | > 85% | Monthly audit |
| Synthesis groundedness | % of responses introducing no outside knowledge | > 95% | Quarterly (50 responses) |
| Synthesis coherence | Human rating 1–5 of response narrative quality | > 3.8 | Quarterly |
| Query latency P95 | 95th percentile full query pipeline time | < 5,000ms | Every query |
| Ingestion failure rate | % of conversations failing all stages | < 2% | Every ingestion run |
| Insight actionability | % of insights rated actionable (human) | > 75% | After each analysis run |
| Insight novelty | % of insights not already obvious to user | > 60% | After each analysis run |

---

## Baseline Establishment Method

### Pre-Launch Baseline

Before the system processes real production data, establish baselines using the fixture dataset (see Test Dataset section):

1. Run the full ingestion pipeline on the fixture dataset (25 conversations, ~500 fragments)
2. Record all automated metrics in `.benchmarks/baseline_YYYY-MM-DD.json`
3. Run the retrieval benchmark suite against the 50 labeled queries
4. Record retrieval metrics in `.benchmarks/retrieval_baseline_YYYY-MM-DD.json`
5. Run 10 synthesis tasks against labeled queries and manually score citation coverage and groundedness

These baseline files become the regression floor: no metric may degrade more than 5% relative without a documented justification.

### Metric Tracking Schema

```json
{
  "run_id": "BENCH_20260310",
  "date": "2026-03-10",
  "pipeline_version": "v1.0",
  "prompt_versions": {
    "fragmentation": "v1.0",
    "metadata": "v1.0",
    "relationship": "v1.0",
    "synthesis": "v1.0"
  },
  "metrics": {
    "schema_validation_pass_rate": 0.94,
    "avg_fragment_confidence": 0.81,
    "retrieval_precision_at_10": 0.84,
    "synthesis_citation_coverage": 0.92
  },
  "notes": "Baseline run on fixture dataset"
}
```

---

## Test Dataset Description

### Fixture Dataset (Automated Testing)

**Location:** `tests/fixtures/conversations/`

**Composition:** 25 hand-selected conversations designed to exercise edge cases:

| Category | Count | Purpose |
|----------|-------|---------|
| Standard multi-domain technical discussion | 8 | Happy-path extraction |
| Code-heavy conversations | 4 | Code block handling |
| Short transactional exchanges (< 5 messages) | 3 | Empty extraction handling |
| Long conversations (> 50 messages) | 3 | Segmentation stress test |
| Conversations with ambiguous domain | 3 | Classification edge cases |
| Conversations referencing multiple projects | 2 | Multi-project tagging |
| Conversations with duplicate ideas | 2 | Dedup detection |

**Ground truth labels:** Each fixture conversation has a companion `.labels.json` file specifying:
- Expected fragment count range (min, max)
- Expected fragment types present
- Expected domain assignments
- Expected project assignments
- Any known dedup pairs

### Retrieval Benchmark Dataset

**Location:** `tests/fixtures/retrieval/benchmark_queries.json`

**Composition:** 50 hand-labeled (query, expected_fragment_ids) pairs

```json
[
  {
    "query_id": "RQ_001",
    "query": "RAG pipeline chunking strategy",
    "domain": "AI Engineering",
    "query_type": "FACTUAL",
    "expected_top_5": ["KF_xxx", "KF_yyy", "KF_zzz", "KF_aaa", "KF_bbb"],
    "expected_top_10": ["KF_xxx", "..."],
    "min_acceptable_recall_at_10": 0.60
  }
]
```

These queries cover:
- Factual technical queries (20)
- Exploratory synthesis queries (15)
- Project-scoped queries (10)
- Temporal queries (5)

### Synthesis Evaluation Dataset

**Location:** `tests/fixtures/synthesis/evaluation_tasks.json`

**Composition:** 30 (query, expected_citations, groundedness_facts) triples

---

## Scoring Rubric

### Fragment Quality Rubric (Human Audit)

Evaluators rate each fragment on three dimensions (1–5 scale):

**Atomicity**
- 5: Exactly one idea, perfectly bounded
- 4: One main idea with minimal supporting context
- 3: One main idea but contains unnecessary secondary information
- 2: Two ideas that could be separated
- 1: Multiple unrelated ideas conflated

**Self-containedness**
- 5: Fully understandable with zero conversation context
- 4: Understandable with minor domain knowledge inference
- 3: Understandable but loses nuance without context
- 2: Requires significant context to interpret correctly
- 1: Meaningless without surrounding conversation

**Type accuracy**
- 5: Assigned type is the best possible choice
- 4: Assigned type is correct, minor argument for alternative
- 3: Assigned type is plausible but another type is more accurate
- 2: Assigned type is incorrect but related
- 1: Assigned type is completely wrong

Target: Average ≥ 4.0 across all three dimensions for production fragments.

### Synthesis Quality Rubric (Human Audit)

**Citation coverage (automated)**
- PASS: ≥ 90% of factual claims have valid fragment citations
- WARN: 75–89% coverage
- FAIL: < 75% coverage

**Groundedness (human)**
- PASS: Response introduces no facts from outside retrieved fragments
- WARN: One sentence introduces outside knowledge that doesn't change the answer
- FAIL: Response materially relies on outside knowledge

**Coherence (human)**
- 5: Reads as expert synthesis, flows naturally
- 4: Clear and useful, minor awkwardness
- 3: Serviceable but reads like a list of summaries
- 2: Difficult to follow, poor integration
- 1: Incoherent or misleading

---

## Evaluation Cadence

| Evaluation Type | Frequency | Trigger | Output |
|----------------|-----------|---------|--------|
| Automated pipeline metrics | Every ingestion run | Automatic | Logged to `agent_logs`, alerts on threshold breach |
| Retrieval benchmark | Monthly | Manual + post-prompt-update | `.benchmarks/retrieval_YYYY-MM.json` |
| Fragment quality audit | Quarterly | Manual | `.benchmarks/fragment_audit_YYYY-Q{n}.json` |
| Synthesis quality audit | Quarterly | Manual | `.benchmarks/synthesis_audit_YYYY-Q{n}.json` |
| Relationship quality audit | Quarterly | Manual | `.benchmarks/relationship_audit_YYYY-Q{n}.json` |
| Prompt A/B evaluation | On prompt candidate release | Manual | `.benchmarks/prompt_ab_YYYY-MM-DD.json` |
| Full regression benchmark | Before any major version release | Manual | `.benchmarks/regression_vX.Y.json` |

### Prompt A/B Evaluation Process

1. Run both prompt versions on the same 25-conversation fixture dataset
2. Record all automated metrics for both
3. Run retrieval benchmark against both fragment sets
4. Human-audit 50 fragments from each version
5. Declare winner if: new version wins on ≥ 4 of 5 primary metrics AND no metric degrades > 5%
6. Update `PROMPT_VERSIONS` in `core/config.py` and document in Architecture Decision Log

---

## Validation Checklist

- [x] Evaluation goals clearly separate development QA, monitoring, and prompt iteration purposes
- [x] All metrics in the metrics table have: definition, target value, and measurement frequency
- [x] Metrics cover all pipeline stages (extraction, metadata, embedding, relationships, retrieval, synthesis, insight)
- [x] Baseline establishment method produces a specific output file format
- [x] Test dataset composition is specific (counts, categories, edge case types)
- [x] Retrieval benchmark dataset has 50 labeled queries with query types
- [x] Scoring rubric provides 5-level scales for human evaluation dimensions
- [x] Evaluation cadence table specifies frequency, trigger, and output for each type
- [x] Prompt A/B evaluation process is specific (pass criteria defined)
- [ ] Fixture conversations not yet created — pending Phase 1 implementation
- [ ] Retrieval benchmark queries not yet labeled — requires initial corpus to be built first
