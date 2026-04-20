"""
ingestion/parsers/claude_parser.py — Parse Claude.ai conversation exports.

Claude export format:
  Array of conversations, each with:
    uuid, name, created_at, updated_at,
    chat_messages: [{uuid, text, sender, created_at}]
"""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from typing import Union

from core.models import Conversation, Message, MessageRole

logger = logging.getLogger(__name__)


def parse_claude_export(data: Union[dict, list]) -> list[Conversation]:
    """
    Parse a Claude.ai export into Conversation objects.

    Accepts either:
    - A list of conversation dicts (standard export)
    - A single conversation dict
    """
    if isinstance(data, dict):
        items = [data]
    elif isinstance(data, list):
        items = data
    else:
        raise ValueError(f"Unexpected Claude export format: {type(data)}")

    conversations: list[Conversation] = []
    for item in items:
        try:
            conv = _parse_conversation(item)
            if conv:
                conversations.append(conv)
        except Exception as e:
            logger.warning("Skipping malformed conversation: %s", e)

    return conversations


def _parse_conversation(data: dict) -> Conversation | None:
    chat_messages = data.get("chat_messages", [])
    if not chat_messages:
        logger.debug("Skipping conversation with no messages: %s", data.get("uuid", "?"))
        return None

    messages: list[Message] = []
    conv_id = data.get("uuid", "")
    created_at = _parse_dt(data.get("created_at"))
    last_at = _parse_dt(data.get("updated_at")) or created_at

    for idx, msg in enumerate(chat_messages):
        role_str = msg.get("sender", msg.get("role", "unknown"))
        role = _map_role(role_str)
        content = msg.get("text", msg.get("content", ""))
        if not content:
            continue

        messages.append(Message(
            message_id=f"MSG_{msg.get('uuid', '')[:8] or f'c{idx:04d}'}",
            conversation_id=conv_id,
            role=role,
            content=content,
            created_at=_parse_dt(msg.get("created_at")) or created_at,
            message_index=idx,
            token_estimate=len(content.split()) * 1,
            has_code="```" in content,
        ))

        msg_at = _parse_dt(msg.get("created_at"))
        if msg_at and msg_at > last_at:
            last_at = msg_at

    if not messages:
        return None

    human_count = sum(1 for m in messages if m.role == MessageRole.HUMAN)
    assistant_count = sum(1 for m in messages if m.role == MessageRole.ASSISTANT)
    content_for_hash = "".join(m.content for m in messages)
    content_hash = hashlib.sha256(content_for_hash.encode()).hexdigest()

    return Conversation(
        conversation_id=f"CONV_{content_hash[:12]}",
        source_platform="claude",
        source_native_id=conv_id,
        title=data.get("name") or data.get("title"),
        created_at=created_at,
        last_message_at=last_at,
        message_count=len(messages),
        human_message_count=human_count,
        assistant_message_count=assistant_count,
        raw_token_estimate=sum(m.token_estimate for m in messages),
        messages=messages,
        content_hash=content_hash,
    )


def _map_role(sender: str) -> MessageRole:
    sender_lower = sender.lower()
    if sender_lower in ("human", "user"):
        return MessageRole.HUMAN
    if sender_lower in ("assistant", "claude", "bot"):
        return MessageRole.ASSISTANT
    return MessageRole.SYSTEM


def _parse_dt(val: str | None) -> datetime:
    if not val:
        return datetime.now(timezone.utc)
    for fmt in ("%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(val, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return datetime.now(timezone.utc)
