"""
orchestration/supervisor.py — SupervisorAgent: DAG orchestration of all executor agents.

No executor agent imports another. All cross-agent flow routes through here.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any
from uuid import uuid4

from core.models import (
    AgentResult,
    AgentTask,
    ExecutionStrategy,
    SupervisorOutput,
    TaskType,
    TokenCost,
)

logger = logging.getLogger(__name__)


class SupervisorAgent:
    """
    Orchestrates executor agents for ingestion, query, and analysis pipelines.

    Responsibilities:
    - Build task DAGs for each pipeline type
    - Dispatch tasks with asyncio semaphore concurrency control
    - Implement FAIL_FAST vs FAIL_SLOW execution strategies
    - Assemble SupervisorOutput from all results
    """

    def __init__(self, db_path: str, graph_store=None):
        self.db_path = db_path
        self.graph_store = graph_store

    # ─── Public pipeline entry points ─────────────────────────────────────────

    async def run_ingestion(
        self,
        source_path: str,
        run_id: str | None = None,
        strategy: ExecutionStrategy = ExecutionStrategy.FAIL_SLOW,
    ) -> SupervisorOutput:
        """Full ingestion pipeline: Parse→Segment→Fragment→(Metadata‖Embed)→Store→Relate."""
        from orchestration.pipeline import run_ingestion_pipeline

        request_id = run_id or f"RUN_{uuid4().hex[:10]}"
        started = time.time()
        results: list[AgentResult] = []
        errors: list[str] = []

        try:
            pipeline_results = await run_ingestion_pipeline(
                source_path=source_path,
                request_id=request_id,
                db_path=self.db_path,
                graph_store=self.graph_store,
                strategy=strategy,
            )
            results.extend(pipeline_results)
        except Exception as e:
            logger.error("Ingestion pipeline failed: %s", e)
            errors.append(str(e))

        return self._assemble_output(
            request_id=request_id,
            pipeline_type=TaskType.INGEST,
            results=results,
            errors=errors,
            started=started,
        )

    async def run_query(
        self,
        query: str,
        top_k: int = 15,
        filters: dict | None = None,
        session_context: list[str] | None = None,
        strategy: ExecutionStrategy = ExecutionStrategy.FAIL_FAST,
    ) -> SupervisorOutput:
        """Query pipeline: Retrieval → Synthesis."""
        from orchestration.query_pipeline import run_query_pipeline

        request_id = f"REQ_{uuid4().hex[:10]}"
        started = time.time()
        results: list[AgentResult] = []
        errors: list[str] = []

        try:
            pipeline_results = await run_query_pipeline(
                query=query,
                top_k=top_k,
                filters=filters,
                session_context=session_context or [],
                request_id=request_id,
                db_path=self.db_path,
                graph_store=self.graph_store,
                strategy=strategy,
            )
            results.extend(pipeline_results)
        except Exception as e:
            logger.error("Query pipeline failed: %s", e)
            errors.append(str(e))

        return self._assemble_output(
            request_id=request_id,
            pipeline_type=TaskType.QUERY,
            results=results,
            errors=errors,
            started=started,
        )

    async def run_analysis(
        self,
        analysis_type: str = "DIGEST",
        scope_filter: dict | None = None,
        strategy: ExecutionStrategy = ExecutionStrategy.FAIL_SLOW,
    ) -> SupervisorOutput:
        """Analysis pipeline: structural data gathering → InsightAgent."""
        from orchestration.analysis_pipeline import run_analysis_pipeline

        request_id = f"ANA_{uuid4().hex[:10]}"
        started = time.time()
        results: list[AgentResult] = []
        errors: list[str] = []

        try:
            pipeline_results = await run_analysis_pipeline(
                analysis_type=analysis_type,
                scope_filter=scope_filter or {},
                request_id=request_id,
                db_path=self.db_path,
                graph_store=self.graph_store,
            )
            results.extend(pipeline_results)
        except Exception as e:
            logger.error("Analysis pipeline failed: %s", e)
            errors.append(str(e))

        return self._assemble_output(
            request_id=request_id,
            pipeline_type=TaskType.ANALYZE,
            results=results,
            errors=errors,
            started=started,
        )

    # ─── DAG dispatch ─────────────────────────────────────────────────────────

    async def dispatch(
        self,
        tasks: list[AgentTask],
        strategy: ExecutionStrategy = ExecutionStrategy.FAIL_SLOW,
        max_concurrent: int = 10,
    ) -> list[AgentResult]:
        """
        Dispatch a list of AgentTasks concurrently, respecting:
        - FAIL_FAST: stop after first failure
        - FAIL_SLOW: run all tasks, collect all errors
        """
        sem = asyncio.Semaphore(max_concurrent)
        results: list[AgentResult] = []

        async def _run_task(task: AgentTask) -> AgentResult:
            async with sem:
                agent = self._build_agent(task)
                if agent is None:
                    return AgentResult(
                        task_id=task.task_id,
                        agent_type=task.agent_type,
                        status="failed",
                        errors=[f"No agent registered for type: {task.agent_type}"],
                    )
                return await agent.run(task)

        coros = [_run_task(t) for t in tasks]

        if strategy == ExecutionStrategy.FAIL_FAST:
            for coro in coros:
                result = await coro
                results.append(result)
                if result.status == "failed":
                    logger.warning(
                        "FAIL_FAST: stopping after task %s failed", result.task_id
                    )
                    break
        else:
            gathered = await asyncio.gather(*coros, return_exceptions=True)
            for item in gathered:
                if isinstance(item, Exception):
                    results.append(
                        AgentResult(
                            task_id="unknown",
                            agent_type="unknown",
                            status="failed",
                            errors=[str(item)],
                        )
                    )
                else:
                    results.append(item)

        return results

    # ─── Agent factory ────────────────────────────────────────────────────────

    def _build_agent(self, task: AgentTask) -> Any:
        agent_type = task.agent_type

        if agent_type == "parser":
            from agents.parser_agent import ParserAgent
            return ParserAgent(db_path=self.db_path)

        if agent_type == "segmentation":
            from agents.segmentation_agent import SegmentationAgent
            return SegmentationAgent(db_path=self.db_path)

        if agent_type == "fragmentation":
            from agents.fragmentation_agent import FragmentationAgent
            return FragmentationAgent(db_path=self.db_path)

        if agent_type == "metadata":
            from agents.metadata_agent import MetadataAgent
            return MetadataAgent(db_path=self.db_path)

        if agent_type == "embedding":
            from agents.embedding_agent import EmbeddingAgent
            return EmbeddingAgent(db_path=self.db_path)

        if agent_type == "relationship":
            from agents.relationship_agent import RelationshipAgent
            return RelationshipAgent(db_path=self.db_path, graph_store=self.graph_store)

        if agent_type == "retrieval":
            from agents.retrieval_agent import RetrievalAgent
            return RetrievalAgent(db_path=self.db_path, graph_store=self.graph_store)

        if agent_type == "synthesis":
            from agents.synthesis_agent import SynthesisAgent
            return SynthesisAgent(db_path=self.db_path)

        if agent_type == "insight":
            from agents.insight_agent import InsightAgent
            return InsightAgent(db_path=self.db_path, graph_store=self.graph_store)

        return None

    # ─── Output assembly ──────────────────────────────────────────────────────

    def _assemble_output(
        self,
        request_id: str,
        pipeline_type: TaskType,
        results: list[AgentResult],
        errors: list[str],
        started: float,
    ) -> SupervisorOutput:
        succeeded = [r for r in results if r.status == "success"]
        failed = [r for r in results if r.status not in ("success", "partial")]

        all_errors = list(errors)
        for r in failed:
            all_errors.extend(r.errors or [])

        pipeline_status = "complete" if not failed and not errors else (
            "partial" if succeeded else "failed"
        )

        return SupervisorOutput(
            request_id=request_id,
            status=pipeline_status,
            pipeline_type=pipeline_type,
            sub_task_results=results,
            total_duration_ms=int((time.time() - started) * 1000),
            errors=all_errors,
        )
