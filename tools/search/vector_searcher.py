"""
tools/search/vector_searcher.py — ANN vector search via sqlite-vec (vec0 table).
Falls back to numpy cosine similarity if vec extension is not loaded.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from typing import Optional

import numpy as np

from core.models import RetrievalFilters
from storage.db import vec_extension_loaded

logger = logging.getLogger(__name__)


def vector_search(
    query_embedding: list[float],
    top_k: int,
    db_conn: sqlite3.Connection,
    filters: Optional[RetrievalFilters] = None,
) -> list[tuple[str, float]]:
    """
    Search for fragments most similar to query_embedding.

    Returns list of (fragment_id, similarity_score) sorted descending.
    """
    if vec_extension_loaded():
        return _vec0_search(query_embedding, top_k, db_conn, filters)
    else:
        return _numpy_fallback_search(query_embedding, top_k, db_conn, filters)


def _vec0_search(
    query_embedding: list[float],
    top_k: int,
    conn: sqlite3.Connection,
    filters: Optional[RetrievalFilters],
) -> list[tuple[str, float]]:
    """Use sqlite-vec ANN search."""
    import struct
    query_bytes = struct.pack(f"{len(query_embedding)}f", *query_embedding)

    filter_clause, filter_params = _build_filter_clause(filters)

    sql = f"""
        SELECT fe.fragment_id, fe.distance
        FROM fragment_embeddings fe
        JOIN fragments f ON fe.fragment_id = f.fragment_id
        WHERE fe.vec_embedding MATCH ?
          AND k = ?
          {filter_clause}
          AND f.is_deleted = 0
        ORDER BY fe.distance
        LIMIT ?
    """
    try:
        rows = conn.execute(sql, [query_bytes, top_k * 2] + filter_params + [top_k]).fetchall()
        return [(row[0], max(0.0, 1.0 - row[1])) for row in rows]
    except Exception as e:
        logger.warning("vec0 search failed, using numpy fallback: %s", e)
        return _numpy_fallback_search(query_embedding, top_k, conn, filters)


def _numpy_fallback_search(
    query_embedding: list[float],
    top_k: int,
    conn: sqlite3.Connection,
    filters: Optional[RetrievalFilters],
) -> list[tuple[str, float]]:
    """Pure numpy cosine similarity over all stored embeddings."""
    filter_clause, filter_params = _build_filter_clause(filters)
    sql = f"""
        SELECT f.fragment_id FROM fragments f
        WHERE f.is_embedded = 1 AND f.is_deleted = 0
        {filter_clause}
    """
    rows = conn.execute(sql, filter_params).fetchall()
    if not rows:
        return []

    fragment_ids = [r[0] for r in rows]
    query_vec = np.array(query_embedding, dtype=np.float32)
    query_norm = np.linalg.norm(query_vec)
    if query_norm == 0:
        return []

    # Load embeddings from vec0 or fragment_embeddings table
    scores: list[tuple[str, float]] = []
    for fid in fragment_ids:
        try:
            row = conn.execute(
                "SELECT vec_embedding FROM fragment_embeddings WHERE fragment_id = ?",
                (fid,),
            ).fetchone()
            if row and row[0]:
                import struct
                vec = np.array(
                    struct.unpack(f"{len(query_embedding)}f", row[0]),
                    dtype=np.float32,
                )
                norm = np.linalg.norm(vec)
                if norm > 0:
                    sim = float(np.dot(query_vec, vec) / (query_norm * norm))
                    scores.append((fid, sim))
        except Exception:
            pass

    scores.sort(key=lambda x: x[1], reverse=True)
    return scores[:top_k]


def _build_filter_clause(
    filters: Optional[RetrievalFilters],
) -> tuple[str, list]:
    """Build SQL WHERE clause from RetrievalFilters."""
    if not filters:
        return "", []

    clauses: list[str] = []
    params: list = []

    if filters.domain:
        clauses.append("f.domain LIKE ?")
        params.append(f"%{filters.domain}%")
    if filters.project:
        clauses.append("f.project LIKE ?")
        params.append(f"%{filters.project}%")
    if filters.date_from:
        clauses.append("f.occurred_at >= ?")
        params.append(filters.date_from)
    if filters.date_to:
        clauses.append("f.occurred_at <= ?")
        params.append(filters.date_to)
    if filters.fragment_type:
        clauses.append("f.fragment_type = ?")
        params.append(filters.fragment_type.value)
    if filters.data_class:
        clauses.append("f.data_class = ?")
        params.append(filters.data_class.value)

    if clauses:
        return "AND " + " AND ".join(clauses), params
    return "", []
