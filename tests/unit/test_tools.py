"""
tests/unit/test_tools.py — Tool layer unit tests.
"""
from __future__ import annotations

import json
import os
import pytest

os.environ.setdefault("TIKG_ENV", "test")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")


# ─── RRF formula ─────────────────────────────────────────────────────────────

class TestHybridRanker:
    def test_rrf_single_list(self):
        from tools.search.hybrid_ranker import reciprocal_rank_fusion
        ranked = [("doc_a", 0.9), ("doc_b", 0.7), ("doc_c", 0.5)]
        result = reciprocal_rank_fusion([ranked], weights=[1.0])
        ids = [r[0] for r in result]
        # doc_a is rank 1 (first) → highest score
        assert ids[0] == "doc_a"
        assert ids[1] == "doc_b"

    def test_rrf_multiple_lists_same_doc(self):
        from tools.search.hybrid_ranker import reciprocal_rank_fusion
        list1 = [("doc_a", 0.9), ("doc_b", 0.5)]
        list2 = [("doc_b", 0.8), ("doc_a", 0.4)]
        result = reciprocal_rank_fusion([list1, list2], weights=[0.7, 0.3])
        assert len(result) == 2
        ids = [r[0] for r in result]
        assert set(ids) == {"doc_a", "doc_b"}

    def test_rrf_empty_list(self):
        from tools.search.hybrid_ranker import reciprocal_rank_fusion
        result = reciprocal_rank_fusion([[], []], weights=[0.5, 0.5])
        assert result == []

    def test_rrf_deduplicates(self):
        from tools.search.hybrid_ranker import reciprocal_rank_fusion
        list1 = [("doc_a", 0.9), ("doc_b", 0.5)]
        list2 = [("doc_a", 0.8), ("doc_c", 0.3)]
        result = reciprocal_rank_fusion([list1, list2], weights=[0.5, 0.5])
        ids = [r[0] for r in result]
        # doc_a appears in both lists → only once in output
        assert ids.count("doc_a") == 1
        assert len(set(ids)) == len(ids)

    def test_rrf_k_parameter(self):
        from tools.search.hybrid_ranker import reciprocal_rank_fusion
        # With k=60, rank=1 (start=1), score = weight / (60 + 1) ≈ 0.01639
        ranked = [("doc_a", 1.0)]
        result = reciprocal_rank_fusion([ranked], weights=[1.0], k=60)
        score = result[0][1]
        assert abs(score - 1/61) < 0.0001

    def test_rrf_scores_sum_is_positive(self):
        from tools.search.hybrid_ranker import reciprocal_rank_fusion
        list1 = [("doc_a", 0.9), ("doc_b", 0.5)]
        list2 = [("doc_b", 0.8), ("doc_a", 0.4)]
        result = reciprocal_rank_fusion([list1, list2], weights=[0.5, 0.5])
        for _, score in result:
            assert score > 0


# ─── Token counter ────────────────────────────────────────────────────────────

class TestTokenCounter:
    def test_count_simple(self):
        from tools.nlp.token_counter import count_tokens
        count = count_tokens("Hello, world!")
        assert isinstance(count, int)
        assert count > 0

    def test_count_empty(self):
        from tools.nlp.token_counter import count_tokens
        count = count_tokens("")
        assert count == 0

    def test_count_longer_text(self):
        from tools.nlp.token_counter import count_tokens
        short = count_tokens("Hello")
        long = count_tokens("Hello " * 100)
        assert long > short


# ─── Citation extractor / auditor ────────────────────────────────────────────

class TestCitationTools:
    def test_extract_citations(self):
        from tools.nlp.citation_extractor import extract_citations
        # IDs must be 8-32 lowercase hex chars
        text = "This is a claim [KF_abc123de] and another [KF_789a1234]."
        citations = extract_citations(text)
        assert "KF_abc123de" in citations
        assert "KF_789a1234" in citations

    def test_extract_no_citations(self):
        from tools.nlp.citation_extractor import extract_citations
        text = "No citations here at all."
        assert extract_citations(text) == []

    def test_audit_grounded_response(self):
        from tools.nlp.citation_auditor import audit_citations
        # cite KF_abc12345 which IS in retrieved_set (full KF_ prefixed)
        text = "Claim [KF_abc12345]."
        retrieved = ["KF_abc12345", "KF_def67890"]
        passed, coverage = audit_citations(text, retrieved)
        assert passed
        assert coverage > 0

    def test_audit_hallucinated_citation(self):
        from tools.nlp.citation_auditor import audit_citations
        # KF_11111111 is valid hex format but NOT in retrieved set → hallucination
        text = "Hallucinated claim [KF_11111111]."
        retrieved = ["KF_abc12345", "KF_def67890"]
        passed, coverage = audit_citations(text, retrieved)
        assert not passed

    def test_audit_no_citations(self):
        from tools.nlp.citation_auditor import audit_citations
        text = "No citations here."
        retrieved = ["KF_abc12345"]
        passed, coverage = audit_citations(text, retrieved)
        assert coverage == 0.0


# ─── Schema validator ────────────────────────────────────────────────────────

class TestSchemaValidator:
    def test_valid_json(self):
        from tools.nlp.schema_validator import validate_fragment_json
        valid = json.dumps([{
            "content": "Test content that is long enough for the validator to accept.",
            "summary": "Test summary",
            "fragment_type": "CONCEPT",
            "preliminary_tags": ["tag1", "tag2"],
            "preliminary_domain": ["AI Engineering"],
            "source_messages": [0],
            "confidence": 0.8,
            "extraction_model": "claude-sonnet-4-20250514",
            "extraction_prompt_version": "v1.0",
            "block_id": "BLOCK_001",
            "conversation_id": "CONV_001",
        }])
        is_valid, items, errors = validate_fragment_json(valid)
        assert is_valid
        assert len(items) == 1

    def test_invalid_json(self):
        from tools.nlp.schema_validator import validate_fragment_json
        result = validate_fragment_json("not json {{{")
        assert result[0] is False

    def test_empty_list(self):
        from tools.nlp.schema_validator import validate_fragment_json
        is_valid, items, errors = validate_fragment_json("[]")
        assert is_valid
        assert items == []

    def test_markdown_fenced_json(self):
        from tools.nlp.schema_validator import validate_fragment_json
        fenced = "```json\n[]\n```"
        is_valid, items, errors = validate_fragment_json(fenced)
        assert is_valid


# ─── Tag normalizer ───────────────────────────────────────────────────────────

class TestTagNormalizer:
    def test_normalizes_synonyms(self):
        from tools.nlp.tag_normalizer import normalize_tags
        tags = normalize_tags(["llm", "LLM", "large_language_model"])
        # All should resolve to same canonical tag
        assert len(set(tags)) == 1

    def test_lowercases(self):
        from tools.nlp.tag_normalizer import normalize_tags
        tags = normalize_tags(["AI", "MachineLearning"])
        assert all(t == t.lower() for t in tags)

    def test_deduplicates(self):
        from tools.nlp.tag_normalizer import normalize_tags
        tags = normalize_tags(["test", "test", "test"])
        assert len(tags) == 1


# ─── Query intent classifier ──────────────────────────────────────────────────

class TestQueryIntent:
    def test_temporal_query(self):
        from orchestration.task_router import classify_query_intent
        from core.models import RetrievalMode
        mode = classify_query_intent("What did I think about RAG in january?")
        assert mode == RetrievalMode.TEMPORAL

    def test_project_query(self):
        from orchestration.task_router import classify_query_intent
        from core.models import RetrievalMode
        mode = classify_query_intent("What decisions did I make about the TIKG project?")
        assert mode == RetrievalMode.PROJECT

    def test_synthesis_query(self):
        from orchestration.task_router import classify_query_intent
        from core.models import RetrievalMode
        # Use a synthesis indicator that doesn't match project indicators
        mode = classify_query_intent("How has my understanding of RAG changed over time?")
        assert mode == RetrievalMode.SYNTHESIS

    def test_semantic_default(self):
        from orchestration.task_router import classify_query_intent
        from core.models import RetrievalMode
        mode = classify_query_intent("What is RRF and how does it work?")
        assert mode == RetrievalMode.SEMANTIC
