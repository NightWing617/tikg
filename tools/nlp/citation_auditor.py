"""
tools/nlp/citation_auditor.py — Verify synthesis citations against retrieved fragments.
"""
from __future__ import annotations

from tools.nlp.citation_extractor import extract_citations


def audit_citations(
    response_text: str,
    retrieved_fragment_ids: list[str],
) -> tuple[bool, float]:
    """
    Verify that all cited fragment IDs exist in the retrieved set.

    Returns:
        (audit_passed, coverage_ratio)
        audit_passed = True when all cited IDs are valid and coverage >= 0.9.
    """
    cited = extract_citations(response_text)

    if not cited:
        # No citations — coverage = 0, treat as not passed if response is non-trivial
        has_content = len(response_text.strip()) > 100
        return not has_content, 0.0

    retrieved_set = set(retrieved_fragment_ids)
    valid_cited = [c for c in cited if c in retrieved_set]
    hallucinated = [c for c in cited if c not in retrieved_set]

    coverage = len(valid_cited) / len(cited) if cited else 0.0
    audit_passed = len(hallucinated) == 0 and coverage >= 0.9

    return audit_passed, round(coverage, 3)
