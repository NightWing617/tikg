"""
tools/nlp/citation_extractor.py — Extract fragment citation references from text.
"""
from __future__ import annotations

import re

# Matches [KF_<hex>] with 8 or 32 hex chars
_CITATION_PATTERN = re.compile(r"\[KF_([a-f0-9]{8,32})\]")


def extract_citations(response_text: str) -> list[str]:
    """
    Extract all [KF_xxxxx] citation references from synthesised text.
    Returns unique fragment IDs (with KF_ prefix).
    """
    matches = _CITATION_PATTERN.findall(response_text)
    seen: set[str] = set()
    result: list[str] = []
    for hex_id in matches:
        full_id = f"KF_{hex_id}"
        if full_id not in seen:
            seen.add(full_id)
            result.append(full_id)
    return result
