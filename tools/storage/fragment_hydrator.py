"""
tools/storage/fragment_hydrator.py — Reconstruct EnrichedFragment objects from SQLite rows.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime

from core.models import (
    DataClass,
    EnrichedFragment,
    FragmentType,
    TemporalHierarchy,
)

logger = logging.getLogger(__name__)


def hydrate_fragments(
    fragment_ids: list[str],
    db_conn: sqlite3.Connection,
) -> list[EnrichedFragment]:
    """
    Fetch and reconstruct EnrichedFragment objects for the given IDs.
    Preserves the order of fragment_ids in the result.
    """
    if not fragment_ids:
        return []

    placeholders = ",".join("?" * len(fragment_ids))
    sql = f"""
        SELECT fragment_id, temp_id, block_id, conversation_id, source_platform,
               schema_version, content, summary, fragment_type,
               domain, project, tags, data_class,
               occurred_at, ingested_at,
               temporal_year, temporal_month, temporal_week, temporal_day_of_year,
               source_messages, confidence,
               extraction_model, extraction_prompt_version,
               metadata_model, metadata_prompt_version,
               embedding_model, embedding_model_version,
               is_embedded, needs_reindex, is_duplicate, superseded_by,
               is_deleted, deleted_at
        FROM fragments
        WHERE fragment_id IN ({placeholders})
          AND is_deleted = 0
    """
    cursor = db_conn.execute(sql, fragment_ids)
    columns = [desc[0] for desc in cursor.description]
    row_map = {
        row[columns.index("fragment_id")]: dict(zip(columns, row))
        for row in cursor.fetchall()
    }

    result: list[EnrichedFragment] = []
    for fid in fragment_ids:
        row = row_map.get(fid)
        if not row:
            continue
        try:
            fragment = _row_to_fragment(row)
            result.append(fragment)
        except Exception as e:
            logger.warning("Failed to hydrate fragment %s: %s", fid, e)

    return result


def _row_to_fragment(row: dict) -> EnrichedFragment:
    def parse_dt(val: str | None) -> datetime | None:
        if not val:
            return None
        return datetime.fromisoformat(val.replace("Z", "+00:00"))

    def parse_list(val: str) -> list:
        if not val:
            return []
        try:
            return json.loads(val)
        except Exception:
            return []

    return EnrichedFragment(
        fragment_id=row["fragment_id"],
        temp_id=row["temp_id"] or "",
        block_id=row["block_id"] or "",
        conversation_id=row["conversation_id"] or "",
        source_platform=row["source_platform"] or "unknown",
        schema_version=row["schema_version"] or "1.1",
        content=row["content"],
        summary=row["summary"],
        fragment_type=FragmentType(row["fragment_type"]),
        domain=parse_list(row["domain"]),
        project=parse_list(row["project"]),
        tags=parse_list(row["tags"]),
        data_class=DataClass(row["data_class"] or "PERSONAL"),
        occurred_at=parse_dt(row["occurred_at"]) or datetime.utcnow(),
        ingested_at=parse_dt(row["ingested_at"]) or datetime.utcnow(),
        temporal_hierarchy=TemporalHierarchy(
            year=row["temporal_year"] or 0,
            month=row["temporal_month"] or 0,
            week_of_year=row["temporal_week"] or 0,
            day_of_year=row["temporal_day_of_year"] or 0,
        ),
        source_messages=parse_list(row["source_messages"]),
        confidence=row["confidence"] or 0.0,
        extraction_model=row["extraction_model"] or "",
        extraction_prompt_version=row["extraction_prompt_version"] or "v1.0",
        metadata_model=row["metadata_model"],
        metadata_prompt_version=row["metadata_prompt_version"],
        embedding_model=row["embedding_model"],
        embedding_model_version=row["embedding_model_version"],
        is_embedded=bool(row["is_embedded"]),
        needs_reindex=bool(row["needs_reindex"]),
        is_duplicate=bool(row["is_duplicate"]),
        superseded_by=row["superseded_by"],
        is_deleted=bool(row["is_deleted"]),
        deleted_at=parse_dt(row["deleted_at"]),
    )
