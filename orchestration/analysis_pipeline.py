"""
orchestration/analysis_pipeline.py — Analysis/Insight DAG.

InsightAgent gathers structural data (cluster, gap, temporal, project)
and synthesizes Insight objects via LLM.
"""
from __future__ import annotations

import logging

from core.models import AgentResult, AgentTask

logger = logging.getLogger(__name__)


async def run_analysis_pipeline(
    analysis_type: str,
    scope_filter: dict,
    request_id: str,
    db_path: str,
    graph_store=None,
) -> list[AgentResult]:
    """Analysis pipeline: structural data gathering → InsightAgent."""
    from agents.insight_agent import InsightAgent

    results: list[AgentResult] = []

    insight_task = AgentTask(
        request_id=request_id,
        agent_type="insight",
        payload={
            "analysis_type": analysis_type,
            "scope_filter": scope_filter,
        },
    )
    insight_agent = InsightAgent(db_path=db_path, graph_store=graph_store)
    insight_result = await insight_agent.run(insight_task)
    results.append(insight_result)

    if insight_result.status == "success":
        logger.info(
            "InsightAgent generated %d insights (type: %s)",
            insight_result.output.get("insight_count", 0),
            analysis_type,
        )

    return results
