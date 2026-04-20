"""
storage/db.py — SQLite connection manager and schema initialisation.

ASSUMPTION: sqlite-vec is installed via `pip install sqlite-vec`. If the extension
cannot be loaded, a pure-Python fallback cosine search is used (with WARNING).
"""
from __future__ import annotations

import logging
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

logger = logging.getLogger(__name__)

_MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_VEC_EXTENSION_LOADED = False


def _load_vec_extension(conn: sqlite3.Connection) -> bool:
    """Attempt to load sqlite-vec extension. Returns True on success."""
    global _VEC_EXTENSION_LOADED
    try:
        import sqlite_vec
        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        _VEC_EXTENSION_LOADED = True
        return True
    except Exception as e:
        logger.warning(
            "sqlite-vec extension could not be loaded (%s). "
            "Vector search will use numpy fallback.", e
        )
        _VEC_EXTENSION_LOADED = False
        return False


def _run_migrations(conn: sqlite3.Connection) -> None:
    """Run all pending SQL migration files in order."""
    # Ensure schema_migrations table exists first
    conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version     TEXT PRIMARY KEY,
            applied_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            description TEXT
        )
    """)
    conn.commit()

    applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}

    migration_files = sorted(_MIGRATIONS_DIR.glob("*.sql"))
    for migration_file in migration_files:
        version_key = migration_file.stem  # e.g. "001_initial"
        if version_key in applied:
            continue
        logger.info("Applying migration: %s", migration_file.name)
        sql = migration_file.read_text()
        # Execute statement by statement to handle multi-statement files
        try:
            conn.executescript(sql)
            conn.commit()
        except Exception as e:
            logger.error("Migration %s failed: %s", migration_file.name, e)
            raise


def _create_vec_table(conn: sqlite3.Connection) -> None:
    """Create the vec0 virtual table for fragment embeddings if vec is loaded."""
    if not _VEC_EXTENSION_LOADED:
        return
    try:
        conn.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS fragment_embeddings
            USING vec0(
                fragment_id TEXT PRIMARY KEY,
                vec_embedding FLOAT[768]
            )
        """)
        conn.commit()
    except Exception as e:
        logger.warning("Could not create vec0 table: %s", e)


def init_db(db_path: str) -> None:
    """Initialise the database: run migrations and create vec table. Idempotent."""
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    _load_vec_extension(conn)
    _run_migrations(conn)
    _create_vec_table(conn)
    conn.close()
    logger.info("Database initialised at %s", db_path)


@contextmanager
def get_conn(db_path: str) -> Generator[sqlite3.Connection, None, None]:
    """Context manager for a read-write SQLite connection."""
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    _load_vec_extension(conn)
    try:
        yield conn
    finally:
        conn.close()


def vec_extension_loaded() -> bool:
    """Return whether sqlite-vec loaded successfully."""
    return _VEC_EXTENSION_LOADED
