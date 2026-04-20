"""
tools/storage/vec0_writer.py — Write fragment embeddings to sqlite-vec (vec0 table).
Falls back to a simple float array stored in a plain table if vec is not loaded.
"""
from __future__ import annotations

import logging
import sqlite3
import struct

import numpy as np

from storage.db import vec_extension_loaded

logger = logging.getLogger(__name__)

EXPECTED_DIM = 768


def write_embedding(
    fragment_id: str,
    embedding: list[float],
    model: str,
    model_version: str,
    db_conn: sqlite3.Connection,
) -> None:
    """
    Validate and write an embedding to the vec0 table.
    Updates the fragments table to set is_embedded=1.
    """
    _validate_embedding(embedding)

    embedding_bytes = struct.pack(f"{len(embedding)}f", *embedding)

    if vec_extension_loaded():
        try:
            db_conn.execute(
                "INSERT OR REPLACE INTO fragment_embeddings(fragment_id, vec_embedding) VALUES (?,?)",
                (fragment_id, embedding_bytes),
            )
        except Exception as e:
            logger.warning("vec0 write failed for %s, using fallback: %s", fragment_id, e)
            _write_fallback(fragment_id, embedding_bytes, db_conn)
    else:
        _write_fallback(fragment_id, embedding_bytes, db_conn)

    db_conn.execute(
        """UPDATE fragments SET
           is_embedded=1, needs_reindex=0,
           embedding_model=?, embedding_model_version=?
           WHERE fragment_id=?""",
        (model, model_version, fragment_id),
    )


def _write_fallback(
    fragment_id: str, embedding_bytes: bytes, conn: sqlite3.Connection
) -> None:
    """Fallback: store raw bytes in fragment_embeddings if vec0 unavailable."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS fragment_embeddings (
            fragment_id   TEXT PRIMARY KEY,
            vec_embedding BLOB NOT NULL
        )
    """)
    conn.execute(
        "INSERT OR REPLACE INTO fragment_embeddings(fragment_id, vec_embedding) VALUES (?,?)",
        (fragment_id, embedding_bytes),
    )


def _validate_embedding(embedding: list[float]) -> None:
    arr = np.array(embedding, dtype=np.float32)
    if len(arr) != EXPECTED_DIM:
        raise ValueError(f"Expected {EXPECTED_DIM}-dim embedding, got {len(arr)}")
    if np.all(arr == 0):
        raise ValueError("Zero vector — embedding invalid")
    if np.any(np.isnan(arr)):
        raise ValueError("NaN values in embedding")
