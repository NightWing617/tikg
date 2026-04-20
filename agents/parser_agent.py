"""
agents/parser_agent.py — Normalize raw exports to internal Conversation schema.
Acts as deduplication gatekeeper.
"""
from __future__ import annotations

import logging
import sqlite3
import time
from uuid import uuid4

from core.models import AgentResult, AgentTask, Conversation, ParseResult
from ingestion.normaliser import normalise_conversation
from ingestion.parsers.claude_parser import parse_claude_export
from ingestion.parsers.chatgpt_parser import parse_chatgpt_export
from tools.io.file_extractor import extract_export
from tools.io.format_detector import detect_format

logger = logging.getLogger(__name__)


class ParserAgent:
    def __init__(self, db_path: str):
        self.db_path = db_path

    async def run(self, task: AgentTask) -> AgentResult:
        started = time.time()
        try:
            result = await self._run(task)
            return AgentResult(
                task_id=task.task_id,
                agent_type="parser",
                status="success",
                output=result.model_dump(mode="json"),
                duration_ms=int((time.time() - started) * 1000),
            )
        except Exception as e:
            logger.error("ParserAgent failed: %s", e)
            return AgentResult(
                task_id=task.task_id,
                agent_type="parser",
                status="failed",
                errors=[str(e)],
                duration_ms=int((time.time() - started) * 1000),
            )

    async def _run(self, task: AgentTask) -> ParseResult:
        source_path = task.payload["source_path"]
        source_format = task.payload.get("source_format", "AUTO_DETECT")

        # Extract file
        data = extract_export(source_path)

        # Detect format
        if source_format == "AUTO_DETECT":
            detected_format, confidence = detect_format(data)
        else:
            detected_format = source_format.lower()
            confidence = 1.0

        logger.info("Detected format: %s (confidence=%.2f)", detected_format, confidence)

        # Parse into Conversation objects
        if detected_format == "claude":
            raw_conversations = parse_claude_export(data)
        elif detected_format == "chatgpt":
            raw_conversations = parse_chatgpt_export(data)
        else:
            raise ValueError(f"Unknown format: {detected_format}")

        # Normalise content
        normalised = [normalise_conversation(c) for c in raw_conversations]

        # Deduplicate against DB
        accepted: list[Conversation] = []
        skipped: list[str] = []

        with sqlite3.connect(self.db_path) as conn:
            for conv in normalised:
                existing = conn.execute(
                    "SELECT conversation_id FROM conversations WHERE content_hash=?",
                    (conv.content_hash,),
                ).fetchone()
                if existing:
                    skipped.append(conv.conversation_id)
                    logger.debug("Skipping duplicate: %s", conv.conversation_id)
                else:
                    accepted.append(conv)

            # Write accepted conversations
            for conv in accepted:
                self._write_conversation(conn, conv)
            conn.commit()

        return ParseResult(
            conversations=accepted,
            skipped_duplicates=skipped,
            parsing_report={
                "format": detected_format,
                "confidence": confidence,
                "total_parsed": len(normalised),
                "accepted": len(accepted),
                "skipped_duplicates": len(skipped),
            },
        )

    def _write_conversation(self, conn: sqlite3.Connection, conv: Conversation) -> None:
        conn.execute(
            """INSERT OR IGNORE INTO conversations
               (conversation_id, source_platform, source_native_id, title,
                created_at, last_message_at, message_count, human_message_count,
                assistant_message_count, raw_token_estimate, ingestion_status,
                content_hash)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                conv.conversation_id, conv.source_platform, conv.source_native_id,
                conv.title,
                conv.created_at.isoformat(), conv.last_message_at.isoformat(),
                conv.message_count, conv.human_message_count,
                conv.assistant_message_count, conv.raw_token_estimate,
                conv.ingestion_status.value, conv.content_hash,
            ),
        )
        for msg in conv.messages:
            conn.execute(
                """INSERT OR IGNORE INTO messages
                   (message_id, conversation_id, role, content, created_at,
                    message_index, token_estimate, has_code, has_pii_candidates)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    msg.message_id, conv.conversation_id, msg.role.value,
                    msg.content, msg.created_at.isoformat(),
                    msg.message_index, msg.token_estimate,
                    int(msg.has_code), int(msg.has_pii_candidates),
                ),
            )
