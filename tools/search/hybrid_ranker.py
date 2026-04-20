"""
tools/search/hybrid_ranker.py — Reciprocal Rank Fusion for hybrid search results.
"""
from __future__ import annotations

from collections import defaultdict


def reciprocal_rank_fusion(
    ranked_lists: list[list[tuple[str, float]]],
    weights: list[float],
    k: int = 60,
) -> list[tuple[str, float]]:
    """
    Standard RRF: score(d) = Σ weight_i / (k + rank_i(d))

    Args:
        ranked_lists: Each list is [(fragment_id, score), ...] sorted desc by relevance.
        weights: Per-list weight multipliers (must match len(ranked_lists)).
        k: RRF constant (typically 60).

    Returns:
        Sorted list of (fragment_id, fusion_score) descending.
    """
    if not ranked_lists:
        return []

    # Pad weights if needed
    if len(weights) < len(ranked_lists):
        weights = list(weights) + [1.0] * (len(ranked_lists) - len(weights))

    scores: dict[str, float] = defaultdict(float)

    for ranked_list, weight in zip(ranked_lists, weights):
        for rank, (fragment_id, _) in enumerate(ranked_list, start=1):
            scores[fragment_id] += weight / (k + rank)

    sorted_results = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return sorted_results
