"""
ingestion/normaliser.py — 4-stage content normalisation pipeline.
Operates on Message.content fields within a Conversation.
Never modifies the raw export file.
"""
from __future__ import annotations

import html
import logging
import re

from core.models import Conversation, Message

logger = logging.getLogger(__name__)

# PII scrubbing is advisory; does not block ingestion
_PII_AVAILABLE = False
try:
    from presidio_analyzer import AnalyzerEngine
    _PII_AVAILABLE = True
except ImportError:
    logger.debug("presidio-analyzer not available; PII detection skipped.")

_analyzer = None


def get_analyzer():
    global _analyzer
    if _PII_AVAILABLE and _analyzer is None:
        try:
            _analyzer = AnalyzerEngine()
        except Exception as e:
            logger.warning("presidio init failed: %s", e)
    return _analyzer


def normalise_conversation(conversation: Conversation) -> Conversation:
    """
    Apply 4-stage normalisation to all messages in a conversation.
    Returns a new Conversation with normalised message content.
    (Original raw export is never touched.)
    """
    normalised_messages = []
    for message in conversation.messages:
        try:
            normalised = _normalise_message(message)
            normalised_messages.append(normalised)
        except Exception as e:
            logger.warning("Failed to normalise message %s: %s", message.message_id, e)
            normalised_messages.append(message)

    return conversation.model_copy(update={"messages": normalised_messages})


def _normalise_message(message: Message) -> Message:
    content = message.content

    # Stage 1: Decode HTML entities, strip null bytes and zero-width chars
    content = html.unescape(content)
    content = content.replace("\x00", "")
    content = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", content)

    # Stage 2: Normalise line endings and excessive whitespace
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    content = re.sub(r"\n{3,}", "\n\n", content)
    content = re.sub(r"[ \t]+", " ", content)
    content = content.strip()

    # Stage 3: PII detection (advisory, non-blocking)
    has_pii = False
    analyzer = get_analyzer()
    if analyzer and content:
        try:
            results = analyzer.analyze(text=content, language="en")
            has_pii = len(results) > 0
        except Exception:
            pass

    # Stage 4: Detect code presence
    has_code = bool(re.search(r"```[\s\S]*?```", content) or
                    re.search(r"^\s{4,}", content, re.MULTILINE))

    return message.model_copy(update={
        "content": content,
        "has_code": has_code,
        "has_pii_candidates": has_pii,
    })
