"""
tools/nlp/topic_shift_detector.py — Score message boundaries for topic shift probability.
Pure heuristic — no LLM call.
"""
from __future__ import annotations

import re
from typing import Sequence

# Phrases that strongly indicate a topic shift
_SHIFT_PHRASES = [
    r"\bnow let'?s\b",
    r"\bswitching to\b",
    r"\bdifferent (question|topic|subject)\b",
    r"\bone more thing\b",
    r"\bchanging (gears|topic|subject)\b",
    r"\bmoving on\b",
    r"\banother (question|thing|topic)\b",
    r"\bby the way\b",
    r"\bactually[,\s]",
    r"\bunrelated[,\s]",
    r"\bseparate question\b",
]

_SHIFT_PATTERN = re.compile("|".join(_SHIFT_PHRASES), re.IGNORECASE)


def score_topic_shift(
    prev_messages: Sequence[str],
    next_messages: Sequence[str],
) -> float:
    """
    Return a 0.0–1.0 score indicating the probability of a topic shift
    between the last prev_message and the first next_message.

    Higher = more likely a boundary.
    """
    if not next_messages:
        return 0.0

    first_next = next_messages[0].strip()

    # Explicit topic shift phrases → high confidence
    if _SHIFT_PATTERN.search(first_next):
        return 0.85

    # Very short question from a long thread — likely a new topic
    if len(first_next) < 60 and first_next.endswith("?"):
        return 0.65

    # No overlap in key terms between previous and next
    if prev_messages and _low_overlap(prev_messages[-1], first_next):
        return 0.5

    # Default: mild likelihood of continuation
    return 0.2


def _low_overlap(text_a: str, text_b: str) -> bool:
    """Return True if the two texts share very few content words."""
    stop_words = {
        "the", "a", "an", "is", "it", "to", "of", "and", "or", "in", "on",
        "that", "this", "with", "for", "you", "i", "we", "be", "as", "at",
        "by", "do", "if", "my", "so", "up", "can", "has", "was", "are",
    }

    def keywords(text: str) -> set[str]:
        words = re.findall(r"[a-z]+", text.lower())
        return {w for w in words if w not in stop_words and len(w) > 3}

    kw_a = keywords(text_a)
    kw_b = keywords(text_b)
    if not kw_a or not kw_b:
        return False
    overlap = kw_a & kw_b
    jaccard = len(overlap) / len(kw_a | kw_b)
    return jaccard < 0.05
