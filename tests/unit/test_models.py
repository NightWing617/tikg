"""
tests/unit/test_models.py — Pydantic model validators and field constraints.
"""
from __future__ import annotations

import json
import os
import pytest
from datetime import datetime

os.environ.setdefault("TIKG_ENV", "test")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")


from core.models import (
    AgentResult,
    AgentTask,
    DataClass,
    FragmentType,
    EnrichedFragment,
    TemporalHierarchy,
    Insight,
    AnalysisType,
    RetrievalMode,
    TokenCost,
)


# ─── EnrichedFragment validators ─────────────────────────────────────────────

class TestEnrichedFragmentValidators:
    def _base_fragment(self, **overrides) -> dict:
        base = {
            "temp_id": "RAW_test",
            "block_id": "CONV_test_block_001",
            "conversation_id": "CONV_test",
            "source_platform": "claude",
            "content": "This is a sufficiently long content string for the test fragment.",
            "summary": "Test fragment summary",
            "fragment_type": FragmentType.CONCEPT,
            "domain": ["AI Engineering"],
            "project": [],
            "tags": ["test", "unit"],
            "data_class": DataClass.PUBLIC,
            "occurred_at": datetime(2025, 1, 15, 10, 0, 0),
            "temporal_hierarchy": TemporalHierarchy(year=2025, month=1, week_of_year=3, day_of_year=15),
            "source_messages": [0, 1],
            "confidence": 0.85,
            "extraction_model": "claude-sonnet-4-20250514",
            "extraction_prompt_version": "v1.0",
        }
        base.update(overrides)
        return base

    def test_valid_public_fragment(self):
        fragment = EnrichedFragment(**self._base_fragment())
        assert fragment.data_class == DataClass.PUBLIC
        assert fragment.schema_version == "1.1"
        assert fragment.fragment_id.startswith("KF_")

    def test_valid_personal_fragment(self):
        fragment = EnrichedFragment(**self._base_fragment(data_class=DataClass.PERSONAL))
        assert fragment.data_class == DataClass.PERSONAL

    def test_valid_clinical_fragment_no_embedding(self):
        fragment = EnrichedFragment(**self._base_fragment(data_class=DataClass.CLINICAL))
        assert fragment.data_class == DataClass.CLINICAL
        assert not fragment.is_embedded

    def test_clinical_fragment_with_ollama_embedding_ok(self):
        """CLINICAL fragment with nomic-embed-text embedding is valid."""
        fragment = EnrichedFragment(**self._base_fragment(
            data_class=DataClass.CLINICAL,
            is_embedded=True,
            embedding_model="nomic-embed-text",
        ))
        assert fragment.data_class == DataClass.CLINICAL
        assert fragment.embedding_model == "nomic-embed-text"

    def test_clinical_fragment_with_external_embedding_rejected(self):
        """CLINICAL fragment with voyage-large-2 embedding must be rejected."""
        with pytest.raises(Exception):
            EnrichedFragment(**self._base_fragment(
                data_class=DataClass.CLINICAL,
                is_embedded=True,
                embedding_model="voyage-large-2",
            ))

    def test_fragment_id_format(self):
        fragment = EnrichedFragment(**self._base_fragment())
        assert fragment.fragment_id.startswith("KF_")
        assert len(fragment.fragment_id) > 8

    def test_duplicate_requires_superseded_by(self):
        """is_duplicate=True requires superseded_by to be set."""
        with pytest.raises(Exception):
            EnrichedFragment(**self._base_fragment(is_duplicate=True))

    def test_duplicate_with_superseded_by_ok(self):
        fragment = EnrichedFragment(**self._base_fragment(
            is_duplicate=True,
            superseded_by="KF_other_fragment_id",
        ))
        assert fragment.is_duplicate


# ─── AgentTask / AgentResult ─────────────────────────────────────────────────

class TestAgentModels:
    def test_agent_task_defaults(self):
        task = AgentTask(
            request_id="REQ_test",
            agent_type="fragmentation",
            payload={"block": {}},
        )
        assert task.task_id.startswith("TASK_")
        assert task.priority == 5
        assert task.max_retries == 3

    def test_agent_result_defaults(self):
        result = AgentResult(
            task_id="TASK_001",
            agent_type="fragmentation",
            status="success",
        )
        assert result.output == {}
        assert result.errors == []
        assert result.duration_ms == 0

    def test_token_cost_defaults(self):
        cost = TokenCost()
        assert cost.input_tokens == 0
        assert cost.output_tokens == 0
        assert cost.estimated_usd == 0.0


# ─── Enum validation ─────────────────────────────────────────────────────────

class TestEnums:
    def test_data_class_values(self):
        assert DataClass.PUBLIC == "PUBLIC"
        assert DataClass.PERSONAL == "PERSONAL"
        assert DataClass.CLINICAL == "CLINICAL"

    def test_fragment_type_count(self):
        assert len(FragmentType) == 19

    def test_retrieval_mode_values(self):
        modes = {m.value for m in RetrievalMode}
        assert "SEMANTIC" in modes
        assert "TEMPORAL" in modes
        assert "PROJECT" in modes
        assert "SYNTHESIS" in modes

    def test_analysis_type_values(self):
        types = {t.value for t in AnalysisType}
        assert "CLUSTER" in types
        assert "GAP" in types
        assert "DIGEST" in types
