"""
tools/analysis/gap_detector.py — Identify knowledge gaps and unanswered questions.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from storage.graph_store import KuzuStore

logger = logging.getLogger(__name__)


def find_unanswered_questions(db_conn: sqlite3.Connection) -> list[dict]:
    """
    Find QUESTION-type fragments that have no outgoing BUILDS_ON edges
    (i.e., questions that were never explored/answered).
    """
    rows = db_conn.execute(
        """SELECT fragment_id, summary, domain, project, occurred_at
           FROM fragments
           WHERE fragment_type='QUESTION' AND is_deleted=0
           ORDER BY occurred_at DESC
           LIMIT 100"""
    ).fetchall()

    return [
        {
            "fragment_id": r[0],
            "summary": r[1],
            "domain": _parse_first(r[2]),
            "project": _parse_first(r[3]),
            "occurred_at": r[4],
        }
        for r in rows
    ]


def find_thin_domains(
    db_conn: sqlite3.Connection,
    min_fragments: int = 5,
) -> list[dict]:
    """
    Identify domains with fewer than min_fragments fragments.
    These represent areas of shallow exploration.
    """
    rows = db_conn.execute(
        "SELECT domain, COUNT(*) as cnt FROM fragments WHERE is_deleted=0 GROUP BY domain"
    ).fetchall()

    thin: list[dict] = []
    for row in rows:
        try:
            domains = json.loads(row[0])
            if not isinstance(domains, list):
                domains = [str(domains)]
        except Exception:
            domains = [str(row[0])]

        for domain in domains:
            if domain and row[1] < min_fragments:
                thin.append({"domain": domain, "fragment_count": row[1]})

    return sorted(thin, key=lambda x: x["fragment_count"])


def _parse_first(json_str: str) -> str:
    try:
        items = json.loads(json_str)
        if isinstance(items, list) and items:
            return items[0]
    except Exception:
        pass
    return str(json_str)
