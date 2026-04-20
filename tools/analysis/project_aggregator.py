"""
tools/analysis/project_aggregator.py — Fragment inventory by project.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from collections import defaultdict

logger = logging.getLogger(__name__)


def aggregate_project(
    project_name: str,
    db_conn: sqlite3.Connection,
) -> dict:
    """
    Return fragment type breakdown and coverage metrics for a project.
    """
    rows = db_conn.execute(
        """SELECT fragment_type, data_class, confidence, is_embedded
           FROM fragments
           WHERE project LIKE ? AND is_deleted=0""",
        (f"%{project_name}%",),
    ).fetchall()

    if not rows:
        return {"project": project_name, "total": 0, "types": {}, "data_classes": {}}

    type_counts: dict[str, int] = defaultdict(int)
    class_counts: dict[str, int] = defaultdict(int)
    confidences: list[float] = []
    embedded_count = 0

    for row in rows:
        type_counts[row[0]] += 1
        class_counts[row[1]] += 1
        confidences.append(row[2] or 0.0)
        if row[3]:
            embedded_count += 1

    return {
        "project": project_name,
        "total": len(rows),
        "types": dict(type_counts),
        "data_classes": dict(class_counts),
        "avg_confidence": round(sum(confidences) / len(confidences), 3),
        "embedded_pct": round(embedded_count / len(rows) * 100, 1),
    }


def list_projects(db_conn: sqlite3.Connection) -> list[str]:
    """Return all distinct project names in the fragment store."""
    rows = db_conn.execute(
        "SELECT DISTINCT project FROM fragments WHERE is_deleted=0"
    ).fetchall()

    projects: set[str] = set()
    for row in rows:
        try:
            items = json.loads(row[0])
            if isinstance(items, list):
                projects.update(items)
            else:
                projects.add(str(items))
        except Exception:
            projects.add(str(row[0]))

    return sorted(p for p in projects if p)
