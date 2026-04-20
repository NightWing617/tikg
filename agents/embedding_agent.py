"""
agents/embedding_agent.py — Generate and store fragment embeddings.
Enforces CLINICAL → Ollama-only routing via embedding_router.
"""
from __future__ import annotations

import logging
import sqlite3
import time

from core.models import AgentResult, AgentTask, EnrichedFragment, EmbeddingResult
from tools.ai.embedding_router import route_embedding
from tools.storage.vec0_writer import write_embedding

logger = logging.getLogger(__name__)


class EmbeddingAgent:
    def __init__(self, db_path: str):
        self.db_path = db_path

    async def run(self, task: AgentTask) -> AgentResult:
        started = time.time()
        try:
            result = await self._run(task)
            return AgentResult(
                task_id=task.task_id,
                agent_type="embedding",
                status="success",
                output=result.model_dump(mode="json"),
                duration_ms=int((time.time() - started) * 1000),
            )
        except Exception as e:
            logger.error("EmbeddingAgent failed: %s", e)
            return AgentResult(
                task_id=task.task_id,
                agent_type="embedding",
                status="failed",
                errors=[str(e)],
                duration_ms=int((time.time() - started) * 1000),
            )

    async def _run(self, task: AgentTask) -> EmbeddingResult:
        from core.config import settings

        fragments = [
            EnrichedFragment.model_validate(f)
            for f in task.payload["fragments"]
        ]

        embedded_count = 0
        failed_ids: list[str] = []
        needs_reindex_ids: list[str] = []
        model_used = settings.ollama_embedding_model

        with sqlite3.connect(self.db_path) as conn:
            for fragment in fragments:
                # Build embedding input string
                embedding_input = f"{fragment.fragment_type.value}: {fragment.summary}. {fragment.content}"

                try:
                    vector = await route_embedding(embedding_input, fragment)

                    if vector is None:
                        # CLINICAL + Ollama unavailable → queue for reindex
                        needs_reindex_ids.append(fragment.fragment_id)
                        conn.execute(
                            "UPDATE fragments SET needs_reindex=1 WHERE fragment_id=?",
                            (fragment.fragment_id,),
                        )
                        logger.info(
                            "Fragment %s queued for reindex (Ollama unavailable)",
                            fragment.fragment_id,
                        )
                        continue

                    write_embedding(
                        fragment_id=fragment.fragment_id,
                        embedding=vector,
                        model=model_used,
                        model_version="v1.5",
                        db_conn=conn,
                    )
                    embedded_count += 1

                except Exception as e:
                    logger.warning(
                        "Embedding failed for %s: %s", fragment.fragment_id, e
                    )
                    failed_ids.append(fragment.fragment_id)

            conn.commit()

        return EmbeddingResult(
            embedded_count=embedded_count,
            failed_fragment_ids=failed_ids,
            model_used=model_used,
            needs_reindex_ids=needs_reindex_ids,
        )
