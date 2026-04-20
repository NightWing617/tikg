"""
tests/smoke_test.py — End-to-end smoke test.

Verifies the full pipeline: init → ingest → query → citation.
Requires no real Ollama (TIKG_ENV=test uses deterministic embeddings).
All Anthropic API calls are mocked.

Usage:
    pytest tests/smoke_test.py -v
"""
from __future__ import annotations

import json
import os
import pytest
from pathlib import Path
from unittest.mock import AsyncMock, patch

os.environ.setdefault("TIKG_ENV", "test")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.asyncio
async def test_smoke_init_ingest_query(tmp_path):
    """
    Smoke test: init → ingest → query.
    Verifies at least 1 citation is returned in the synthesis response.
    """
    from storage.db import init_db
    from orchestration.supervisor import SupervisorAgent
    from core.models import TokenCost

    # ── 1. Init ──────────────────────────────────────────────────────────────
    db_path = str(tmp_path / "smoke_test.db")
    init_db(db_path)
    assert Path(db_path).exists(), "Database not created"

    # ── 2. Load fixture ──────────────────────────────────────────────────────
    fixture_path = FIXTURES / "conversations" / "fixture_01_technical.json"
    dest = tmp_path / "fixture_01_technical.json"
    dest.write_text(fixture_path.read_text())

    frag_response = (FIXTURES / "llm_responses" / "fragmentation" / "valid_response_standard.json").read_text()
    synth_response = (FIXTURES / "llm_responses" / "synthesis" / "grounded_response.txt").read_text()

    # LLM mock: fragmentation calls get frag_response, synthesis gets synth_response
    call_count = 0

    async def _mock_llm(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        agent_type = kwargs.get("agent_type", "")
        if agent_type == "synthesis":
            return (synth_response, TokenCost())
        if agent_type in ("metadata",):
            metadata_resp = json.dumps([{
                "domain": ["AI Engineering"],
                "project": ["TIKG"],
                "tags": ["rag", "vector_database", "embedding"],
                "data_class": "PUBLIC",
                "confidence": 0.9,
            }])
            return (metadata_resp, TokenCost())
        return (frag_response, TokenCost())

    # ── 3. Ingest ────────────────────────────────────────────────────────────
    with patch("tools.ai.llm_caller.call_llm", side_effect=_mock_llm):
        supervisor = SupervisorAgent(db_path=db_path)
        ingest_output = await supervisor.run_ingestion(
            source_path=str(dest),
            run_id="SMOKE_001",
        )

    assert ingest_output is not None, "Ingestion returned None"
    assert ingest_output.status in ("complete", "partial"), (
        f"Ingestion status: {ingest_output.status}, errors: {ingest_output.errors}"
    )

    # ── 4. Query ─────────────────────────────────────────────────────────────
    with patch("tools.ai.llm_caller.call_llm", side_effect=_mock_llm):
        import sqlite3
        with sqlite3.connect(db_path) as conn:
            conn.execute("UPDATE fragments SET is_embedded=1 WHERE 1=1")
            conn.commit()

        query_output = await supervisor.run_query(
            query="RAG pipeline architecture and embedding storage",
            top_k=10,
        )

    assert query_output is not None, "Query returned None"

    # ── 5. Verify citation in synthesis ──────────────────────────────────────
    synthesis_result = None
    for r in query_output.sub_task_results:
        if r.agent_type == "synthesis" and r.status == "success":
            synthesis_result = r.output
            break

    assert synthesis_result is not None, (
        f"No synthesis result. Sub-task statuses: "
        f"{[(r.agent_type, r.status) for r in query_output.sub_task_results]}"
    )

    response_text = synthesis_result.get("response", "")
    citations = synthesis_result.get("citations", [])

    assert len(citations) >= 1, (
        f"Expected at least 1 citation. Got: {citations}\n"
        f"Response snippet: {response_text[:200]}"
    )

    print(f"\n✓ Smoke test passed: {len(citations)} citation(s) returned")
    print(f"  Response snippet: {response_text[:150]}...")
