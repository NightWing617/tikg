"""
tools/analysis/temporal.py — Fragment density and temporal pattern analysis.
"""
from __future__ import annotations

import logging
import sqlite3
from collections import defaultdict

logger = logging.getLogger(__name__)


def get_fragment_density_by_week(
    db_conn: sqlite3.Connection,
    domain: str | None = None,
    project: str | None = None,
) -> dict[str, int]:
    """
    Return fragment count per ISO week (YYYY-WW format).
    """
    params = []
    filter_clause = ""
    if domain:
        filter_clause += " AND domain LIKE ?"
        params.append(f"%{domain}%")
    if project:
        filter_clause += " AND project LIKE ?"
        params.append(f"%{project}%")

    rows = db_conn.execute(
        f"""SELECT temporal_year, temporal_week, COUNT(*) as cnt
            FROM fragments
            WHERE is_deleted=0 {filter_clause}
            GROUP BY temporal_year, temporal_week
            ORDER BY temporal_year, temporal_week""",
        params,
    ).fetchall()

    return {
        f"{row[0]}-W{row[1]:02d}": row[2]
        for row in rows
    }


def get_fragment_density_by_month(
    db_conn: sqlite3.Connection,
    domain: str | None = None,
) -> dict[str, int]:
    """Return fragment count per month (YYYY-MM format)."""
    params = []
    filter_clause = ""
    if domain:
        filter_clause += " AND domain LIKE ?"
        params.append(f"%{domain}%")

    rows = db_conn.execute(
        f"""SELECT temporal_year, temporal_month, COUNT(*) as cnt
            FROM fragments
            WHERE is_deleted=0 {filter_clause}
            GROUP BY temporal_year, temporal_month
            ORDER BY temporal_year, temporal_month""",
        params,
    ).fetchall()

    return {
        f"{row[0]}-{row[1]:02d}": row[2]
        for row in rows
    }


def detect_emerging_topics(
    db_conn: sqlite3.Connection,
    window_weeks: int = 4,
) -> list[dict]:
    """
    Detect domains with increasing fragment density in the last N weeks.
    Returns list of {domain, recent_count, prior_count, growth_rate}.
    """
    rows = db_conn.execute(
        """SELECT domain, temporal_year, temporal_week, COUNT(*) as cnt
           FROM fragments
           WHERE is_deleted=0
           GROUP BY domain, temporal_year, temporal_week
           ORDER BY temporal_year DESC, temporal_week DESC"""
    ).fetchall()

    # Group by domain
    domain_weeks: dict[str, list[int]] = defaultdict(list)
    for row in rows:
        # domain is a JSON array string; take first value
        try:
            import json
            domains = json.loads(row[0])
            for d in (domains if isinstance(domains, list) else [domains]):
                domain_weeks[d].append(row[3])
        except Exception:
            domain_weeks[str(row[0])].append(row[3])

    results = []
    for domain, counts in domain_weeks.items():
        if len(counts) < window_weeks * 2:
            continue
        recent = sum(counts[:window_weeks])
        prior = sum(counts[window_weeks : window_weeks * 2])
        if prior == 0:
            continue
        growth = (recent - prior) / prior
        if growth > 0.2:
            results.append({
                "domain": domain,
                "recent_count": recent,
                "prior_count": prior,
                "growth_rate": round(growth, 2),
            })

    return sorted(results, key=lambda x: x["growth_rate"], reverse=True)
