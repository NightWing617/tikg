"""
tools/io/format_detector.py — Identify the source AI platform from export structure.
"""
from __future__ import annotations

import logging
from typing import Union

logger = logging.getLogger(__name__)


def detect_format(data: Union[dict, list]) -> tuple[str, float]:
    """
    Detect the source platform from parsed export data.

    Returns:
        (platform, confidence) where platform is "claude", "chatgpt", or "unknown".
    """
    if isinstance(data, list):
        # Array of conversations — check first item
        if not data:
            return "unknown", 0.0
        first = data[0]
        if isinstance(first, dict):
            return _detect_single(first)
        return "unknown", 0.0

    if isinstance(data, dict):
        return _detect_single(data)

    return "unknown", 0.0


def _detect_single(data: dict) -> tuple[str, float]:
    # Claude.ai export: array of conversations each with 'chat_messages'
    if "chat_messages" in data:
        return "claude", 0.95

    # ChatGPT export: conversation with 'mapping' graph
    if "mapping" in data and isinstance(data.get("mapping"), dict):
        return "chatgpt", 0.95

    # Claude export at top level (sometimes the outer list is the export)
    if "uuid" in data and "name" in data and "created_at" in data:
        return "claude", 0.85

    # ChatGPT with title and create_time
    if "title" in data and "create_time" in data and "update_time" in data:
        return "chatgpt", 0.80

    return "unknown", 0.0
