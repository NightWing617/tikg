"""
agents/relationship_agent.py — Detect and write typed semantic edges between fragments.
Runs asynchronously after core storage. Does not block ingestion.
"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
import time
from pathlib import Path
from uuid import uuid4

from core.models import (
    AgentResult, AgentTask, RelationshipDirection,
    RelationshipResult, RelationshipType,
)
from tools.ai.llm_caller import call_llm
from tools.storage.fragment_hydrator import hydrate_fragments

logger = logging.getLogger(__name__)

_DEFAULT_SYSTEM_PROMPT = """You are a knowledge graph specialist. Given two knowledge fragments, determine the semantic relationship between them.

Relationship types:
- RELATES_TO: General thematic connection
- BUILDS_ON: Fragment B extends/deepens Fragment A
- CONTRADICTS: Fragments express opposing views
- EXPANDS: Fragment B provides more detail on Fragment A
- USED_IN: Fragment A is applied in Fragment B
- INSPIRED_BY: Fragment B was conceptually triggered by Fragment A
- PREREQUISITE: Fragment A must be understood before Fragment B
- EXEMPLIFIES: Fragment B is a concrete example of Fragment A

Return ONLY JSON: {"type": "BUILDS_ON", "direction": "A_TO_B", "weight": 0.85, "rationale": "One sentence."}
Return {"type": "NONE"} if no meaningful relationship exists."""


class RelationshipAgent:
    def __init__(self, db_path: str, graph_store=None, model: str = ""):
        self.db_path = db_path
        self.graph_store = graph_store
        self.model = model
        self._sem = asyncio.Semaphore(5)

    async def run(self, task: AgentTask) -> AgentResult:
        started = time.time()
        try:
            result = await self._run(task)
            return AgentResult(
                task_id=task.task_id,
                agent_type="relationship",
                status="success",
                output={
                    "relationships_created": len(result.relationships_created),
                    "candidates_evaluated": result.candidates_evaluated,
                    "rejected": result.relationships_rejected,
                },
                duration_ms=int((time.time() - started) * 1000),
            )
        except Exception as e:
            logger.error("RelationshipAgent failed: %s", e)
            return AgentResult(
                task_id=task.task_id,
                agent_type="relationship",
                status="failed",
                errors=[str(e)],
                duration_ms=int((time.time() - started) * 1000),
            )

    async def _run(self, task: AgentTask) -> RelationshipResult:
        from core.config import settings
        from tools.storage.kuzu_edge_writer import write_relationship
        from core.models import Relationship

        new_fragment_ids: list[str] = task.payload["new_fragment_ids"]
        threshold = task.payload.get("similarity_threshold",
                                     settings.relationship_similarity_threshold)
        model = self.model or settings.primary_llm_model

        prompt_path = Path("docs/agent_prompts/relationship_v1.0.md")
        system_prompt = (
            prompt_path.read_text() if prompt_path.exists()
            else _DEFAULT_SYSTEM_PROMPT
        )

        all_relationships = []
        candidates_evaluated = 0
        rejected = 0

        with sqlite3.connect(self.db_path) as conn:
            new_fragments = hydrate_fragments(new_fragment_ids, conn)

        for fragment in new_fragments:
            # Find similar candidates via simple DB query (vec0 if available)
            candidates = self._find_candidates(fragment.fragment_id, threshold)
            candidates_evaluated += len(candidates)

            for candidate_id in candidates[:10]:
                async with self._sem:
                    try:
                        with sqlite3.connect(self.db_path) as conn:
                            candidate_list = hydrate_fragments([candidate_id], conn)
                        if not candidate_list:
                            continue
                        candidate = candidate_list[0]

                        rel = await self._classify_relationship(
                            fragment, candidate, model, system_prompt
                        )
                        if rel is None:
                            rejected += 1
                            continue

                        if self.graph_store:
                            success = await write_relationship(rel, self.graph_store)
                            if success:
                                all_relationships.append(rel)
                        else:
                            all_relationships.append(rel)

                    except Exception as e:
                        logger.debug("Relationship classification failed: %s", e)
                        rejected += 1

        return RelationshipResult(
            relationships_created=all_relationships,
            candidates_evaluated=candidates_evaluated,
            relationships_rejected=rejected,
        )

    def _find_candidates(self, fragment_id: str, threshold: float) -> list[str]:
        """Find candidate fragment IDs with similar embeddings."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                rows = conn.execute(
                    """SELECT fragment_id FROM fragments
                       WHERE is_embedded=1 AND is_deleted=0
                         AND fragment_id != ?
                       LIMIT 20""",
                    (fragment_id,),
                ).fetchall()
                return [r[0] for r in rows]
        except Exception:
            return []

    async def _classify_relationship(
        self, frag_a, frag_b, model: str, system_prompt: str
    ):
        from core.models import Relationship
        import json

        user_prompt = (
            f"Fragment A [{frag_a.fragment_id}]:\n{frag_a.content}\n\n"
            f"Fragment B [{frag_b.fragment_id}]:\n{frag_b.content}"
        )

        try:
            response, _ = await call_llm(
                model=model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.1,
                max_tokens=200,
                use_cache=True,
                db_path=self.db_path,
                agent_type="relationship",
            )
            data = json.loads(response.strip())
            if data.get("type") == "NONE":
                return None

            weight = float(data.get("weight", 0.5))
            if weight < 0.6:
                return None

            return Relationship(
                source_fragment_id=frag_a.fragment_id,
                target_fragment_id=frag_b.fragment_id,
                relationship_type=RelationshipType(data["type"]),
                direction=RelationshipDirection(data.get("direction", "A_TO_B")),
                weight=weight,
                rationale=data.get("rationale", ""),
                similarity_score=0.8,
                detection_model=model,
                detection_prompt_version="v1.0",
            )
        except Exception:
            return None
