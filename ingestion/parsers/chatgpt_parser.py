"""
ingestion/parsers/chatgpt_parser.py — Parse ChatGPT conversation exports.

ChatGPT export format:
  Array of conversations, each with:
    title, create_time, update_time,
    mapping: {node_id: {id, message, parent, children: [...]}}
"""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from typing import Union

from core.models import Conversation, Message, MessageRole

logger = logging.getLogger(__name__)


def parse_chatgpt_export(data: Union[dict, list]) -> list[Conversation]:
    """Parse ChatGPT export into Conversation objects."""
    if isinstance(data, dict):
        items = [data]
    elif isinstance(data, list):
        items = data
    else:
        raise ValueError(f"Unexpected ChatGPT export format: {type(data)}")

    conversations: list[Conversation] = []
    for item in items:
        try:
            conv = _parse_conversation(item)
            if conv:
                conversations.append(conv)
        except Exception as e:
            logger.warning("Skipping malformed ChatGPT conversation: %s", e)

    return conversations


def _parse_conversation(data: dict) -> Conversation | None:
    mapping = data.get("mapping", {})
    if not mapping:
        return None

    # Traverse parent→child to get ordered messages
    ordered = _traverse_mapping(mapping)
    if not ordered:
        return None

    conv_id = data.get("id", "")
    created_at = _ts(data.get("create_time"))
    last_at = _ts(data.get("update_time")) or created_at

    messages: list[Message] = []
    for idx, node in enumerate(ordered):
        msg_data = node.get("message")
        if not msg_data:
            continue
        role_str = msg_data.get("author", {}).get("role", "")
        if role_str not in ("user", "assistant", "system"):
            continue

        parts = msg_data.get("content", {}).get("parts", [])
        content = "\n".join(p for p in parts if isinstance(p, str)).strip()
        if not content:
            continue

        create_time = msg_data.get("create_time")
        messages.append(Message(
            message_id=f"MSG_{node.get('id', '')[:8] or f'g{idx:04d}'}",
            conversation_id=conv_id,
            role=_map_role(role_str),
            content=content,
            created_at=_ts(create_time) if create_time else created_at,
            message_index=idx,
            token_estimate=len(content.split()),
            has_code="```" in content,
        ))

    if not messages:
        return None

    human_count = sum(1 for m in messages if m.role == MessageRole.HUMAN)
    assistant_count = sum(1 for m in messages if m.role == MessageRole.ASSISTANT)
    content_for_hash = "".join(m.content for m in messages)
    content_hash = hashlib.sha256(content_for_hash.encode()).hexdigest()

    return Conversation(
        conversation_id=f"CONV_{content_hash[:12]}",
        source_platform="chatgpt",
        source_native_id=conv_id,
        title=data.get("title"),
        created_at=created_at,
        last_message_at=last_at,
        message_count=len(messages),
        human_message_count=human_count,
        assistant_message_count=assistant_count,
        raw_token_estimate=sum(m.token_estimate for m in messages),
        messages=messages,
        content_hash=content_hash,
    )


def _traverse_mapping(mapping: dict) -> list[dict]:
    """Traverse the mapping tree from root to leaves, returning ordered nodes."""
    # Find root (node with no parent or parent=None)
    root_id = None
    for node_id, node in mapping.items():
        if not node.get("parent"):
            root_id = node_id
            break

    if not root_id:
        # Fallback: sort by create_time if available
        nodes = list(mapping.values())
        nodes.sort(key=lambda n: (
            (n.get("message") or {}).get("create_time") or 0
        ))
        return nodes

    # BFS/DFS from root
    ordered: list[dict] = []
    queue = [root_id]
    visited: set[str] = set()

    while queue:
        node_id = queue.pop(0)
        if node_id in visited:
            continue
        visited.add(node_id)
        node = mapping.get(node_id)
        if not node:
            continue
        ordered.append(node)
        # Add children in order
        for child_id in node.get("children", []):
            if child_id not in visited:
                queue.append(child_id)

    return ordered


def _map_role(role: str) -> MessageRole:
    if role == "user":
        return MessageRole.HUMAN
    if role == "assistant":
        return MessageRole.ASSISTANT
    return MessageRole.SYSTEM


def _ts(val: float | None) -> datetime:
    if val is None:
        return datetime.now(timezone.utc)
    return datetime.fromtimestamp(float(val), tz=timezone.utc)
