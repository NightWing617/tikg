"""
tools/search/graph_expander.py — Expand fragment set via Kuzu graph traversal.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from storage.graph_store import KuzuStore

logger = logging.getLogger(__name__)

MAX_EXPANDED = 50


def expand_via_graph(
    seed_fragment_ids: list[str],
    graph_store: "KuzuStore",
    hops: int = 2,
) -> list[str]:
    """
    Return up to MAX_EXPANDED additional fragment IDs reachable within `hops` hops
    from the seed fragments in the knowledge graph.

    Seeds are excluded from the result.
    """
    if not seed_fragment_ids:
        return []

    try:
        neighbors = graph_store.get_neighbors(seed_fragment_ids, hops=hops)
        # Exclude seeds
        seed_set = set(seed_fragment_ids)
        filtered = [n for n in neighbors if n not in seed_set]
        return filtered[:MAX_EXPANDED]
    except Exception as e:
        logger.warning("Graph expansion failed: %s", e)
        return []
