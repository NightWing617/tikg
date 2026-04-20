"""
orchestration/task_router.py — Query intent classification → RetrievalMode.
Deterministic, no LLM calls.
"""
from __future__ import annotations

import re

from core.constants import (
    PROJECT_INDICATORS,
    SYNTHESIS_INDICATORS,
    TEMPORAL_INDICATORS,
)
from core.models import RetrievalMode


def classify_query_intent(query: str) -> RetrievalMode:
    """
    Classify a natural-language query into a RetrievalMode.

    Priority: TEMPORAL > PROJECT > SYNTHESIS > SEMANTIC (default).

    Returns RetrievalMode enum value.
    """
    q = query.lower()

    # Check temporal signals
    for indicator in TEMPORAL_INDICATORS:
        if indicator in q:
            return RetrievalMode.TEMPORAL

    # Check for explicit date patterns (YYYY, YYYY-MM, "last N days/weeks")
    if re.search(r"\b(20\d{2})\b|\blast\s+\d+\s+(day|week|month|year)", q):
        return RetrievalMode.TEMPORAL

    # Check project signals
    for indicator in PROJECT_INDICATORS:
        if indicator in q:
            return RetrievalMode.PROJECT

    # Check synthesis signals
    for indicator in SYNTHESIS_INDICATORS:
        if indicator in q:
            return RetrievalMode.SYNTHESIS

    return RetrievalMode.SEMANTIC
