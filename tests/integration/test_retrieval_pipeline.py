"""
tests/integration/test_retrieval_pipeline.py — Retrieval + synthesis pipeline tests.
"""
from __future__ import annotations

import json
import os
import pytest
from unittest.mock import AsyncMock, patch

os.environ.setdefault("TIKG_ENV", "test")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")


@pytest.mark.asyncio
class TestRetrievalPipeline:
    async def test_retrieval_returns_fragments(self, populated_test_db):
        """RetrievalAgent should find fragments from populated DB."""
        from agents.retrieval_agent import RetrievalAgent
        from core.models import AgentTask

        # Embed test fragments first (TIKG_ENV=test → deterministic vectors)
        import sqlite3
        with sqlite3.connect(populated_test_db) as conn:
            conn.execute("UPDATE fragments SET is_embedded=1 WHERE 1=1")
            conn.commit()

        agent = RetrievalAgent(db_path=populated_test_db)
        task = AgentTask(
            request_id="TEST_REQ",
            agent_type="retrieval",
            payload={
                "query": "AI engineering RAG pipeline",
                "top_k": 5,
                "filters": None,
                "session_context": [],
            },
        )
        result = await agent.run(task)
        assert result.status == "success"
        # FTS should return results even without embeddings
        assert "fragments" in result.output

    async def test_fts_search_returns_results(self, populated_test_db):
        """FTS5 search should work independently of vector search."""
        from tools.search.fts_searcher import fts_search
        import sqlite3

        with sqlite3.connect(populated_test_db) as conn:
            results = fts_search("Test fragment content", top_k=5, db_conn=conn, filters=None)

        assert isinstance(results, list)

    async def test_hybrid_ranking_merges_results(self):
        """RRF should merge vector and FTS results correctly."""
        from tools.search.hybrid_ranker import reciprocal_rank_fusion

        vector_results = [("frag_a", 0.9), ("frag_b", 0.7), ("frag_c", 0.5)]
        fts_results = [("frag_c", 0.8), ("frag_a", 0.6)]
        graph_results = []

        merged = reciprocal_rank_fusion(
            [vector_results, fts_results, graph_results],
            weights=[0.5, 0.3, 0.2],
        )

        assert len(merged) == 3
        ids = [r[0] for r in merged]
        assert "frag_a" in ids
        assert "frag_b" in ids
        assert "frag_c" in ids

    async def test_query_pipeline_with_synthesis(
        self, populated_test_db, synthesis_grounded_response
    ):
        """Full query pipeline should call retrieval then synthesis."""
        from orchestration.supervisor import SupervisorAgent
        from core.models import TokenCost

        import sqlite3
        with sqlite3.connect(populated_test_db) as conn:
            conn.execute("UPDATE fragments SET is_embedded=1 WHERE 1=1")
            conn.commit()

        with patch("tools.ai.llm_caller.call_llm",
                   new_callable=AsyncMock,
                   return_value=(synthesis_grounded_response, TokenCost())):
            supervisor = SupervisorAgent(db_path=populated_test_db)
            output = await supervisor.run_query(
                query="What is RRF and how does hybrid search work?",
                top_k=5,
            )

        assert output is not None
        # Check synthesis result exists
        synthesis_results = [
            r for r in output.sub_task_results
            if r.agent_type == "synthesis"
        ]
        assert len(synthesis_results) == 1

    async def test_retrieval_domain_filter(self, populated_test_db):
        """Domain filter should be applied to search."""
        from agents.retrieval_agent import RetrievalAgent
        from core.models import AgentTask

        agent = RetrievalAgent(db_path=populated_test_db)
        task = AgentTask(
            request_id="TEST_REQ",
            agent_type="retrieval",
            payload={
                "query": "engineering concepts",
                "top_k": 10,
                "filters": {"domain": "AI Engineering"},
                "session_context": [],
            },
        )
        result = await agent.run(task)
        assert result.status == "success"

    async def test_retrieval_session_context_excluded(self, populated_test_db):
        """Fragments in session_context should not appear in results."""
        import sqlite3
        from agents.retrieval_agent import RetrievalAgent
        from core.models import AgentTask

        # Get a fragment_id to exclude
        with sqlite3.connect(populated_test_db) as conn:
            row = conn.execute("SELECT fragment_id FROM fragments LIMIT 1").fetchone()
        excluded_id = row[0]

        agent = RetrievalAgent(db_path=populated_test_db)
        task = AgentTask(
            request_id="TEST_REQ",
            agent_type="retrieval",
            payload={
                "query": "test content",
                "top_k": 20,
                "filters": None,
                "session_context": [excluded_id],
            },
        )
        result = await agent.run(task)
        assert result.status == "success"
        fragment_ids = [
            f["fragment"]["fragment_id"]
            for f in result.output.get("fragments", [])
        ]
        assert excluded_id not in fragment_ids
