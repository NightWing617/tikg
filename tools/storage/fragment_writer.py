"""
tools/storage/fragment_writer.py — Write EnrichedFragment records to SQLite.
FTS5 trigger handles fragments_fts index automatically.
"""
from __future__ import annotations

import json
import logging
import sqlite3

from core.models import EnrichedFragment

logger = logging.getLogger(__name__)


def write_fragment(
    fragment: EnrichedFragment,
    db_conn: sqlite3.Connection,
) -> str:
    """
    Insert an EnrichedFragment into the fragments table.
    FTS5 INSERT trigger fires automatically.
    Returns fragment_id.
    """
    db_conn.execute(
        """INSERT OR REPLACE INTO fragments (
            fragment_id, temp_id, block_id, conversation_id, source_platform,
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
        ) VALUES (
            ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
        )""",
        (
            fragment.fragment_id,
            fragment.temp_id,
            fragment.block_id,
            fragment.conversation_id,
            fragment.source_platform,
            fragment.schema_version,
            fragment.content,
            fragment.summary,
            fragment.fragment_type.value,
            json.dumps(fragment.domain),
            json.dumps(fragment.project),
            json.dumps(fragment.tags),
            fragment.data_class.value,
            fragment.occurred_at.isoformat(),
            fragment.ingested_at.isoformat(),
            fragment.temporal_hierarchy.year,
            fragment.temporal_hierarchy.month,
            fragment.temporal_hierarchy.week_of_year,
            fragment.temporal_hierarchy.day_of_year,
            json.dumps(fragment.source_messages),
            fragment.confidence,
            fragment.extraction_model,
            fragment.extraction_prompt_version,
            fragment.metadata_model,
            fragment.metadata_prompt_version,
            fragment.embedding_model,
            fragment.embedding_model_version,
            int(fragment.is_embedded),
            int(fragment.needs_reindex),
            int(fragment.is_duplicate),
            fragment.superseded_by,
            int(fragment.is_deleted),
            fragment.deleted_at.isoformat() if fragment.deleted_at else None,
        ),
    )
    return fragment.fragment_id


def soft_delete_fragment(fragment_id: str, db_conn: sqlite3.Connection) -> None:
    """Mark a fragment as deleted (never physically delete)."""
    db_conn.execute(
        "UPDATE fragments SET is_deleted=1, deleted_at=CURRENT_TIMESTAMP WHERE fragment_id=?",
        (fragment_id,),
    )


def mark_needs_reindex(fragment_id: str, db_conn: sqlite3.Connection) -> None:
    """Flag a fragment for re-embedding by the nightly reindex job."""
    db_conn.execute(
        "UPDATE fragments SET needs_reindex=1, is_embedded=0 WHERE fragment_id=?",
        (fragment_id,),
    )
