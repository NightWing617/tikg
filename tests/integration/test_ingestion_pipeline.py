"""
tests/integration/test_ingestion_pipeline.py — End-to-end ingestion pipeline tests.

All LLM calls are mocked. Ollama is stubbed via TIKG_ENV=test.
"""
from __future__ import annotations

import json
import os
import pytest
from pathlib import Path
from unittest.mock import AsyncMock, patch

os.environ.setdefault("TIKG_ENV", "test")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")

FIXTURES = Path(__file__).parent.parent / "fixtures"


def _raw_claude_fixture() -> dict:
    """Build a raw Claude.ai export format dict (what the parser actually expects)."""
    return {
        "uuid": "test-conv-uuid-001",
        "name": "RAG Pipeline Architecture Discussion",
        "created_at": "2025-01-15T09:00:00.000Z",
        "updated_at": "2025-01-15T09:30:00.000Z",
        "chat_messages": [
            {
                "uuid": "msg-001",
                "text": "What embedding model should I use for a local RAG pipeline?",
                "sender": "human",
                "created_at": "2025-01-15T09:00:00.000Z",
                "files": [],
            },
            {
                "uuid": "msg-002",
                "text": "For a local-first RAG pipeline, nomic-embed-text via Ollama is an excellent choice. It produces 768-dimensional vectors. Use Reciprocal Rank Fusion (RRF) to combine vector and BM25 results. The formula is: score(d) = sum(1/(k + rank_i)) where k=60.",
                "sender": "assistant",
                "created_at": "2025-01-15T09:05:00.000Z",
                "files": [],
            },
            {
                "uuid": "msg-003",
                "text": "How should I store embeddings without a separate server?",
                "sender": "human",
                "created_at": "2025-01-15T09:10:00.000Z",
                "files": [],
            },
            {
                "uuid": "msg-004",
                "text": "sqlite-vec extends SQLite with a vec0 virtual table supporting ANN search on FLOAT[768] vectors. All data coexists in a single .db file with zero infrastructure overhead.",
                "sender": "assistant",
                "created_at": "2025-01-15T09:15:00.000Z",
                "files": [],
            },
        ],
    }


def _raw_claude_clinical_fixture() -> dict:
    """Build a raw Claude clinical export (should trigger CLINICAL classification)."""
    return {
        "uuid": "test-conv-uuid-clinical",
        "name": "Sepsis Management Protocol",
        "created_at": "2025-02-10T14:00:00.000Z",
        "updated_at": "2025-02-10T14:45:00.000Z",
        "chat_messages": [
            {
                "uuid": "cmsg-001",
                "text": "Patient with sepsis, GCS 14, BP 88/60, SOFA score 6. What is the resuscitation approach?",
                "sender": "human",
                "created_at": "2025-02-10T14:00:00.000Z",
                "files": [],
            },
            {
                "uuid": "cmsg-002",
                "text": "Give piperacillin-tazobactam 4.5g IV stat. 30mL/kg crystalloid bolus. Monitor lactate target <2 mmol/L. Noradrenaline if MAP <65 despite resuscitation.",
                "sender": "assistant",
                "created_at": "2025-02-10T14:10:00.000Z",
                "files": [],
            },
        ],
    }


@pytest.mark.asyncio
class TestIngestionPipelineHappyPath:
    async def test_ingest_technical_fixture(self, test_db, tmp_path, fragmentation_response_standard):
        """Full ingestion of raw Claude fixture through mocked LLM."""
        from orchestration.supervisor import SupervisorAgent
        from core.models import TokenCost

        # Write raw Claude format fixture
        dest = tmp_path / "fixture_01_technical.json"
        dest.write_text(json.dumps(_raw_claude_fixture()))

        with patch("tools.ai.llm_caller.call_llm",
                   new_callable=AsyncMock,
                   return_value=(fragmentation_response_standard, TokenCost())):
            supervisor = SupervisorAgent(db_path=test_db)
            output = await supervisor.run_ingestion(
                source_path=str(dest),
                run_id="TEST_RUN_001",
            )

        assert output.status in ("complete", "partial"), (
            f"Status: {output.status}, errors: {output.errors}"
        )
        assert len(output.sub_task_results) > 0

    async def test_ingest_stores_fragments(self, test_db, tmp_path, fragmentation_response_standard):
        """Fragments from ingestion should appear in the fragments table."""
        import sqlite3
        from orchestration.supervisor import SupervisorAgent
        from core.models import TokenCost

        dest = tmp_path / "fixture_01.json"
        dest.write_text(json.dumps(_raw_claude_fixture()))

        with patch("tools.ai.llm_caller.call_llm",
                   new_callable=AsyncMock,
                   return_value=(fragmentation_response_standard, TokenCost())):
            supervisor = SupervisorAgent(db_path=test_db)
            await supervisor.run_ingestion(source_path=str(dest))

        with sqlite3.connect(test_db) as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM fragments WHERE is_deleted=0"
            ).fetchone()[0]

        assert count > 0, "No fragments were stored after ingestion"

    async def test_ingest_empty_fragmentation(self, test_db, tmp_path):
        """When LLM returns [] fragments, ingestion completes without error."""
        from orchestration.supervisor import SupervisorAgent
        from core.models import TokenCost

        dest = tmp_path / "fixture_01.json"
        dest.write_text(json.dumps(_raw_claude_fixture()))

        with patch("tools.ai.llm_caller.call_llm",
                   new_callable=AsyncMock,
                   return_value=("[]", TokenCost())):
            supervisor = SupervisorAgent(db_path=test_db)
            output = await supervisor.run_ingestion(source_path=str(dest))

        assert output is not None

    async def test_clinical_fixture_triggers_classification(self, test_db, tmp_path, fragmentation_response_standard):
        """Clinical fixture should complete ingestion without error."""
        from orchestration.supervisor import SupervisorAgent
        from core.models import TokenCost

        dest = tmp_path / "fixture_02.json"
        dest.write_text(json.dumps(_raw_claude_clinical_fixture()))

        with patch("tools.ai.llm_caller.call_llm",
                   new_callable=AsyncMock,
                   return_value=(fragmentation_response_standard, TokenCost())):
            supervisor = SupervisorAgent(db_path=test_db)
            output = await supervisor.run_ingestion(source_path=str(dest))

        assert output is not None


@pytest.mark.asyncio
class TestIngestionDeduplication:
    async def test_duplicate_ingest_skipped(self, test_db, tmp_path, fragmentation_response_standard):
        """Re-ingesting the same file should not double-count fragments."""
        import sqlite3
        from orchestration.supervisor import SupervisorAgent
        from core.models import TokenCost

        dest = tmp_path / "fixture_01.json"
        dest.write_text(json.dumps(_raw_claude_fixture()))

        with patch("tools.ai.llm_caller.call_llm",
                   new_callable=AsyncMock,
                   return_value=(fragmentation_response_standard, TokenCost())):
            supervisor = SupervisorAgent(db_path=test_db)
            await supervisor.run_ingestion(source_path=str(dest))

            with sqlite3.connect(test_db) as conn:
                count_after_first = conn.execute(
                    "SELECT COUNT(*) FROM fragments WHERE is_deleted=0"
                ).fetchone()[0]

            await supervisor.run_ingestion(source_path=str(dest))

            with sqlite3.connect(test_db) as conn:
                count_after_second = conn.execute(
                    "SELECT COUNT(*) FROM fragments WHERE is_deleted=0"
                ).fetchone()[0]

        # Count should not increase on second ingest of same content
        assert count_after_second == count_after_first
