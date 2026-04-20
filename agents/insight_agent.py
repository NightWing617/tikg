"""
agents/insight_agent.py — Cluster analysis, gap detection, and insight synthesis.
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import time
from pathlib import Path

from core.models import (
    AgentResult, AgentTask, AnalysisType, Insight, InsightResult,
)
from tools.ai.llm_caller import call_llm

logger = logging.getLogger(__name__)

_MIN_INSIGHT_CONFIDENCE = 0.6

_DEFAULT_SYSTEM_PROMPT = """You are a knowledge graph analyst. Analyse the provided structural data about a personal knowledge base and generate specific, actionable insights.

Rules:
1. Be specific — reference actual topics, domains, and patterns in the data.
2. Only surface insights with confidence >= 0.7.
3. Each insight must have 1–3 concrete actionable next steps.
4. Return ONLY a JSON array of insights.
5. Format: [{"title": "...", "description": "...", "evidence_fragments": [...], "actionable_next_steps": [...], "related_projects": [...], "confidence": 0.85}]"""


class InsightAgent:
    def __init__(self, db_path: str, graph_store=None, model: str = ""):
        self.db_path = db_path
        self.graph_store = graph_store
        self.model = model

    async def run(self, task: AgentTask) -> AgentResult:
        started = time.time()
        try:
            result = await self._run(task)
            return AgentResult(
                task_id=task.task_id,
                agent_type="insight",
                status="success",
                output={
                    "insight_count": len(result.insights),
                    "analysis_type": result.analysis_type.value,
                    "insights": [i.model_dump(mode="json") for i in result.insights],
                },
                duration_ms=int((time.time() - started) * 1000),
            )
        except Exception as e:
            logger.error("InsightAgent failed: %s", e)
            return AgentResult(
                task_id=task.task_id,
                agent_type="insight",
                status="failed",
                errors=[str(e)],
                duration_ms=int((time.time() - started) * 1000),
            )

    async def _run(self, task: AgentTask) -> InsightResult:
        from core.config import settings

        analysis_type_str = task.payload.get("analysis_type", "DIGEST")
        analysis_type = AnalysisType(analysis_type_str)
        scope_filter = task.payload.get("scope_filter", {})
        model = self.model or settings.primary_llm_model

        prompt_path = Path("docs/agent_prompts/insight_v1.0.md")
        system_prompt = (
            prompt_path.read_text() if prompt_path.exists()
            else _DEFAULT_SYSTEM_PROMPT
        )

        # Gather structural data
        analysis_data = self._gather_analysis_data(analysis_type, scope_filter)

        if analysis_data.get("total_fragments", 0) < 5:
            return InsightResult(
                analysis_type=analysis_type,
                insights=[],
                supporting_fragments=[],
            )

        user_prompt = (
            f"Analysis type: {analysis_type.value}\n"
            f"Scope: {scope_filter}\n\n"
            f"Analysis data:\n{json.dumps(analysis_data, indent=2)}\n\n"
            "Generate specific, actionable insights based on this data."
        )

        response, _ = await call_llm(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.4,
            max_tokens=2000,
            use_cache=True,
            db_path=self.db_path,
            agent_type="insight",
            task_id=task.task_id,
        )

        insights = self._parse_insights(response, analysis_type, model)
        # Filter by confidence threshold
        insights = [i for i in insights if i.confidence >= _MIN_INSIGHT_CONFIDENCE]
        # Deduplicate against stored insights
        insights = self._deduplicate(insights)

        # Store insights
        self._store_insights(insights)

        return InsightResult(
            analysis_type=analysis_type,
            insights=insights,
        )

    def _gather_analysis_data(self, analysis_type: AnalysisType, scope: dict) -> dict:
        from tools.analysis.gap_detector import find_unanswered_questions, find_thin_domains
        from tools.analysis.temporal import get_fragment_density_by_month
        from tools.analysis.project_aggregator import list_projects, aggregate_project

        with sqlite3.connect(self.db_path) as conn:
            total = conn.execute(
                "SELECT COUNT(*) FROM fragments WHERE is_deleted=0"
            ).fetchone()[0]

            type_dist = dict(conn.execute(
                "SELECT fragment_type, COUNT(*) FROM fragments WHERE is_deleted=0 GROUP BY fragment_type"
            ).fetchall())

            domain_dist = {}
            for row in conn.execute(
                "SELECT domain, COUNT(*) FROM fragments WHERE is_deleted=0 GROUP BY domain"
            ).fetchall():
                try:
                    domains = json.loads(row[0])
                    for d in (domains if isinstance(domains, list) else [str(domains)]):
                        domain_dist[d] = domain_dist.get(d, 0) + row[1]
                except Exception:
                    pass

            data = {
                "total_fragments": total,
                "fragment_types": type_dist,
                "domains": dict(sorted(domain_dist.items(), key=lambda x: x[1], reverse=True)[:10]),
            }

            if analysis_type in (AnalysisType.GAP, AnalysisType.DIGEST):
                data["unanswered_questions"] = find_unanswered_questions(conn)[:10]
                data["thin_domains"] = find_thin_domains(conn)[:5]

            if analysis_type in (AnalysisType.TEMPORAL, AnalysisType.DIGEST):
                data["monthly_density"] = get_fragment_density_by_month(conn)

            if analysis_type in (AnalysisType.PROJECT, AnalysisType.DIGEST):
                projects = list_projects(conn)[:5]
                data["projects"] = {p: aggregate_project(p, conn) for p in projects}

        return data

    def _parse_insights(
        self, response: str, analysis_type: AnalysisType, model: str
    ) -> list[Insight]:
        try:
            cleaned = response.strip()
            if cleaned.startswith("```"):
                lines = cleaned.split("\n")
                cleaned = "\n".join(lines[1:-1])
            data = json.loads(cleaned)
            if not isinstance(data, list):
                data = [data]
        except Exception:
            return []

        insights: list[Insight] = []
        for item in data:
            try:
                content_hash = hashlib.sha256(
                    (item.get("title", "") + item.get("description", "")).encode()
                ).hexdigest()[:16]
                insight = Insight(
                    analysis_type=analysis_type,
                    scope="ALL",
                    title=item["title"],
                    description=item["description"],
                    evidence_fragments=item.get("evidence_fragments", []),
                    actionable_next_steps=item.get("actionable_next_steps", []),
                    related_projects=item.get("related_projects", []),
                    confidence=float(item.get("confidence", 0.7)),
                    generation_model=model,
                    content_hash=content_hash,
                )
                insights.append(insight)
            except Exception as e:
                logger.debug("Skipping invalid insight: %s", e)

        return insights

    def _deduplicate(self, insights: list[Insight]) -> list[Insight]:
        with sqlite3.connect(self.db_path) as conn:
            try:
                existing_hashes = {
                    r[0] for r in conn.execute("SELECT content_hash FROM insights").fetchall()
                }
            except Exception:
                return insights

        return [i for i in insights if i.content_hash not in existing_hashes]

    def _store_insights(self, insights: list[Insight]) -> None:
        with sqlite3.connect(self.db_path) as conn:
            for insight in insights:
                try:
                    conn.execute(
                        """INSERT OR IGNORE INTO insights
                           (insight_id, analysis_type, scope, title, description,
                            evidence_fragments, next_steps, confidence,
                            generation_model, content_hash)
                           VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (
                            insight.insight_id, insight.analysis_type.value,
                            insight.scope, insight.title, insight.description,
                            json.dumps(insight.evidence_fragments),
                            json.dumps(insight.actionable_next_steps),
                            insight.confidence, insight.generation_model,
                            insight.content_hash,
                        ),
                    )
                except Exception as e:
                    logger.debug("Failed to store insight: %s", e)
            conn.commit()
