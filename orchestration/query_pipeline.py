"""
orchestration/query_pipeline.py — Query + Synthesis DAG.

Sequence:
  1. RetrievalAgent — hybrid vector+FTS+graph search → ranked fragments
  2. SynthesisAgent — fragment-grounded LLM response with citation audit
"""
from __future__ import annotations

import logging

from core.models import AgentResult, AgentTask, ExecutionStrategy

logger = logging.getLogger(__name__)


async def run_query_pipeline(
    query: str,
    top_k: int,
    filters: dict | None,
    session_context: list[str],
    request_id: str,
    db_path: str,
    graph_store=None,
    strategy: ExecutionStrategy = ExecutionStrategy.FAIL_FAST,
) -> list[AgentResult]:
    """Query pipeline: Retrieval → Synthesis."""
    from agents.retrieval_agent import RetrievalAgent
    from agents.synthesis_agent import SynthesisAgent

    results: list[AgentResult] = []

    def _task(agent_type: str, payload: dict) -> AgentTask:
        return AgentTask(
            request_id=request_id,
            agent_type=agent_type,
            payload=payload,
        )

    # ── Stage 1: Retrieval ───────────────────────────────────────────────────
    retrieval_agent = RetrievalAgent(db_path=db_path, graph_store=graph_store)
    retrieval_result = await retrieval_agent.run(
        _task("retrieval", {
            "query": query,
            "top_k": top_k,
            "filters": filters,
            "session_context": session_context,
        })
    )
    results.append(retrieval_result)

    if retrieval_result.status == "failed":
        logger.error("RetrievalAgent failed — cannot synthesize")
        return results

    ranked_fragments = retrieval_result.output.get("fragments", [])
    logger.info(
        "Retrieved %d fragments (mode: %s)",
        len(ranked_fragments),
        retrieval_result.output.get("retrieval_mode", "SEMANTIC"),
    )

    # ── Stage 2: Synthesis ───────────────────────────────────────────────────
    synthesis_agent = SynthesisAgent(db_path=db_path)
    synthesis_result = await synthesis_agent.run(
        _task("synthesis", {
            "query": query,
            "ranked_fragments": ranked_fragments,
        })
    )
    results.append(synthesis_result)

    if synthesis_result.status == "success":
        logger.info(
            "Synthesis complete. Coverage: %.1f%%, Audit: %s",
            synthesis_result.output.get("citation_coverage", 0.0) * 100,
            "PASS" if synthesis_result.output.get("audit_passed") else "WARN",
        )

    return results
