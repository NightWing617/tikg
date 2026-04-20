"""
agents/retrieval_agent.py — Hybrid search: vector + FTS + graph expansion + RRF.
Deterministic — no LLM calls.
"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
import time

from core.constants import RETRIEVAL_WEIGHTS
from core.models import (
    AgentResult, AgentTask, RankedFragment, RetrievalFilters,
    RetrievalMode, RetrievalResult,
)
from tools.ai.query_embedder import embed_query
from tools.search.fts_searcher import fts_search
from tools.search.graph_expander import expand_via_graph
from tools.search.hybrid_ranker import reciprocal_rank_fusion
from tools.search.vector_searcher import vector_search
from tools.storage.fragment_hydrator import hydrate_fragments

logger = logging.getLogger(__name__)


class RetrievalAgent:
    def __init__(self, db_path: str, graph_store=None):
        self.db_path = db_path
        self.graph_store = graph_store

    async def run(self, task: AgentTask) -> AgentResult:
        started = time.time()
        try:
            result = await self._run(task)
            return AgentResult(
                task_id=task.task_id,
                agent_type="retrieval",
                status="success",
                output={
                    "query": result.query,
                    "fragment_count": len(result.fragments),
                    "retrieval_mode": result.retrieval_mode.value,
                    "fragments": [rf.model_dump(mode="json") for rf in result.fragments],
                    "vector_count": result.vector_count,
                    "fts_count": result.fts_count,
                    "graph_count": result.graph_count,
                },
                duration_ms=int((time.time() - started) * 1000),
            )
        except Exception as e:
            logger.error("RetrievalAgent failed: %s", e)
            return AgentResult(
                task_id=task.task_id,
                agent_type="retrieval",
                status="failed",
                errors=[str(e)],
                duration_ms=int((time.time() - started) * 1000),
            )

    async def _run(self, task: AgentTask) -> RetrievalResult:
        from orchestration.task_router import classify_query_intent

        query = task.payload["query"]
        top_k = task.payload.get("top_k", 15)
        filters_dict = task.payload.get("filters")
        filters = RetrievalFilters.model_validate(filters_dict) if filters_dict else None
        session_context: list[str] = task.payload.get("session_context", [])

        # Classify retrieval mode
        mode = classify_query_intent(query)
        weights = RETRIEVAL_WEIGHTS.get(mode.value, RETRIEVAL_WEIGHTS["SEMANTIC"])

        # Embed query
        query_embedding = await embed_query(query)

        with sqlite3.connect(self.db_path) as conn:
            # Run all three branches
            vector_results = vector_search(query_embedding, top_k + 5, conn, filters)
            fts_results = fts_search(query, top_k + 5, conn, filters)

            # Graph expansion from top vector results
            top_vector_ids = [fid for fid, _ in vector_results[:10]]
            graph_ids: list[str] = []
            if self.graph_store and top_vector_ids:
                graph_ids = expand_via_graph(top_vector_ids, self.graph_store, hops=2)
            graph_results = [(fid, 0.5) for fid in graph_ids]

            # RRF fusion
            fused = reciprocal_rank_fusion(
                [vector_results, fts_results, graph_results],
                weights=[weights["vector"], weights["fts"], weights["graph"]],
            )

            # Remove already-seen fragments (multi-turn)
            fused = [(fid, score) for fid, score in fused if fid not in session_context]

            # Hydrate top_k
            top_ids = [fid for fid, _ in fused[:top_k]]
            fragments = hydrate_fragments(top_ids, conn)

        # Build RankedFragment objects
        score_map = {fid: score for fid, score in fused}
        vector_score_map = {fid: score for fid, score in vector_results}
        fts_score_map = {fid: score for fid, score in fts_results}
        graph_score_map = {fid: 0.5 for fid in graph_ids}

        ranked: list[RankedFragment] = []
        for fragment in fragments:
            fid = fragment.fragment_id
            ranked.append(RankedFragment(
                fragment=fragment,
                vector_score=vector_score_map.get(fid, 0.0),
                fts_score=fts_score_map.get(fid, 0.0),
                graph_score=graph_score_map.get(fid, 0.0),
                fusion_score=score_map.get(fid, 0.0),
            ))

        return RetrievalResult(
            query=query,
            fragments=ranked,
            retrieval_mode=mode,
            vector_count=len(vector_results),
            fts_count=len(fts_results),
            graph_count=len(graph_ids),
        )
