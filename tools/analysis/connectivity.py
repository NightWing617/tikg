"""
tools/analysis/connectivity.py — Graph connectivity analysis via Kuzu or SQLite fallback.
"""
from __future__ import annotations

import logging
import sqlite3
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from storage.graph_store import KuzuStore

logger = logging.getLogger(__name__)


def get_isolated_fragments(
    db_conn: sqlite3.Connection,
    graph_store: "KuzuStore",
) -> list[str]:
    """Return fragment IDs that have no graph edges."""
    all_fragments = {
        row[0]
        for row in db_conn.execute(
            "SELECT fragment_id FROM fragments WHERE is_deleted=0 AND is_embedded=1"
        ).fetchall()
    }

    try:
        neighbors = graph_store.get_neighbors(list(all_fragments)[:500], hops=1)
        connected = set(neighbors)
        return list(all_fragments - connected)
    except Exception as e:
        logger.warning("Connectivity analysis failed: %s", e)
        return []


def get_connectivity_stats(
    db_conn: sqlite3.Connection,
    graph_store: "KuzuStore",
) -> dict:
    """Return connectivity statistics for the knowledge graph."""
    total = db_conn.execute(
        "SELECT COUNT(*) FROM fragments WHERE is_deleted=0"
    ).fetchone()[0]

    edge_count = graph_store.get_edge_count()
    isolated = get_isolated_fragments(db_conn, graph_store)

    connected_pct = (
        round((total - len(isolated)) / total * 100, 1) if total > 0 else 0.0
    )

    return {
        "total_fragments": total,
        "total_edges": edge_count,
        "isolated_fragments": len(isolated),
        "connected_pct": connected_pct,
        "avg_edges_per_fragment": round(edge_count / max(total, 1), 2),
    }
