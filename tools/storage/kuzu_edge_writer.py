"""
tools/storage/kuzu_edge_writer.py — Thin wrapper for writing Relationship edges to Kuzu.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from core.models import Relationship

if TYPE_CHECKING:
    from storage.graph_store import KuzuStore

logger = logging.getLogger(__name__)


async def write_relationship(
    relationship: Relationship,
    graph_store: "KuzuStore",
) -> bool:
    """
    Write a typed edge between two fragment nodes.
    Returns True on success, False if edge already exists.
    """
    if graph_store.edge_exists(
        relationship.source_fragment_id,
        relationship.target_fragment_id,
        relationship.relationship_type.value,
    ):
        logger.debug(
            "Edge %s→%s (%s) already exists, skipping",
            relationship.source_fragment_id,
            relationship.target_fragment_id,
            relationship.relationship_type.value,
        )
        return False

    await graph_store.write_edge(
        source_id=relationship.source_fragment_id,
        target_id=relationship.target_fragment_id,
        rel_type=relationship.relationship_type.value,
        weight=relationship.weight,
        direction=relationship.direction.value,
        rationale=relationship.rationale,
    )
    return True
