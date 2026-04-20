"""
agents/segmentation_agent.py — Split conversations into DiscussionBlocks.
"""
from __future__ import annotations

import logging
import sqlite3
import time

from core.models import AgentResult, AgentTask, Conversation, SegmentationResult
from ingestion.segmenter import segment_conversation

logger = logging.getLogger(__name__)


class SegmentationAgent:
    def __init__(self, db_path: str):
        self.db_path = db_path

    async def run(self, task: AgentTask) -> AgentResult:
        started = time.time()
        try:
            result = await self._run(task)
            return AgentResult(
                task_id=task.task_id,
                agent_type="segmentation",
                status="success",
                output={
                    "conversation_id": result.conversation_id,
                    "block_count": len(result.blocks),
                    "method": result.segmentation_method,
                    "blocks": [b.model_dump(mode="json") for b in result.blocks],
                },
                duration_ms=int((time.time() - started) * 1000),
            )
        except Exception as e:
            logger.error("SegmentationAgent failed: %s", e)
            return AgentResult(
                task_id=task.task_id,
                agent_type="segmentation",
                status="failed",
                errors=[str(e)],
                duration_ms=int((time.time() - started) * 1000),
            )

    async def _run(self, task: AgentTask) -> SegmentationResult:
        from core.config import settings

        conversation_dict = task.payload["conversation"]
        conversation = Conversation.model_validate(conversation_dict)

        blocks = segment_conversation(
            conversation,
            target_block_tokens=settings.target_block_tokens,
            max_block_tokens=settings.max_block_tokens,
            min_block_tokens=settings.min_block_tokens,
        )

        # Persist blocks to DB
        with sqlite3.connect(self.db_path) as conn:
            for block in blocks:
                conn.execute(
                    """INSERT OR IGNORE INTO discussion_blocks
                       (block_id, conversation_id, block_index,
                        msg_start_idx, msg_end_idx, token_estimate,
                        segmentation_method, contains_code)
                       VALUES (?,?,?,?,?,?,?,?)""",
                    (
                        block.block_id, block.conversation_id, block.block_index,
                        block.msg_start_idx, block.msg_end_idx, block.token_estimate,
                        block.segmentation_method, int(block.contains_code),
                    ),
                )
            conn.commit()

        return SegmentationResult(
            conversation_id=conversation.conversation_id,
            blocks=blocks,
        )
