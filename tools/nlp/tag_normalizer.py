"""
tools/nlp/tag_normalizer.py — Standardise tags using controlled vocabulary.
"""
from __future__ import annotations

import re

from core.constants import TAG_SYNONYMS


def normalize_tags(tags: list[str]) -> list[str]:
    """
    Normalise a list of tags:
    1. Lowercase and strip whitespace
    2. Replace spaces/hyphens with underscores
    3. Apply synonym mapping from TAG_SYNONYMS
    4. Deduplicate
    5. Return sorted list

    Returns at most 10 tags.
    """
    normalised: list[str] = []
    seen: set[str] = set()

    for tag in tags:
        # Clean
        t = tag.lower().strip()
        t = re.sub(r"[\s\-]+", "_", t)
        t = re.sub(r"[^a-z0-9_]", "", t)

        # Synonym resolution
        t = TAG_SYNONYMS.get(t, t)

        if t and t not in seen:
            seen.add(t)
            normalised.append(t)

    return sorted(normalised)[:10]
