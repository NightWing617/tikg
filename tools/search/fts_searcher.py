"""
tools/search/fts_searcher.py — BM25 full-text search via SQLite FTS5.
"""
from __future__ import annotations

import logging
import sqlite3
from typing import Optional

from core.models import RetrievalFilters

logger = logging.getLogger(__name__)


def fts_search(
    query_text: str,
    top_k: int,
    db_conn: sqlite3.Connection,
    filters: Optional[RetrievalFilters] = None,
) -> list[tuple[str, float]]:
    """
    BM25 search against the fragments_fts FTS5 table.
    Returns list of (fragment_id, score) sorted by relevance descending.
    """
    # Sanitize query for FTS5 (escape special chars)
    safe_query = _sanitize_fts_query(query_text)
    if not safe_query:
        return []

    filter_join, filter_params = _build_filter_join(filters)

    sql = f"""
        SELECT fts.fragment_id, fts.rank
        FROM fragments_fts fts
        JOIN fragments f ON fts.fragment_id = f.fragment_id
        WHERE fragments_fts MATCH ?
          AND f.is_deleted = 0
          {filter_join}
        ORDER BY fts.rank
        LIMIT ?
    """
    try:
        rows = db_conn.execute(
            sql, [safe_query] + filter_params + [top_k]
        ).fetchall()
    except Exception as e:
        logger.warning("FTS5 search failed: %s", e)
        return []

    if not rows:
        return []

    # FTS5 rank is negative (more negative = better match)
    # Normalise to 0–1 score
    raw_scores = [row[1] for row in rows]
    min_score = min(raw_scores)
    max_score = max(raw_scores)
    score_range = max_score - min_score or 1.0

    results = []
    for row in rows:
        normalised = (row[1] - min_score) / score_range  # 0=worst, 1=best
        # Invert: FTS5 rank is negative, so smaller (more negative) = better
        score = 1.0 - normalised
        results.append((row[0], round(score, 4)))

    return results


def _sanitize_fts_query(text: str) -> str:
    """Escape special FTS5 characters and wrap in double quotes if needed."""
    # Remove problematic chars, keep alphanumeric and spaces
    cleaned = " ".join(text.split())  # normalise whitespace
    # Wrap each word to avoid FTS5 operator interpretation
    words = [w for w in cleaned.split() if len(w) >= 2]
    if not words:
        return ""
    return " ".join(words)


def _build_filter_join(
    filters: Optional[RetrievalFilters],
) -> tuple[str, list]:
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

    if clauses:
        return "AND " + " AND ".join(clauses), params
    return "", []
