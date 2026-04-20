"""
storage/graph_store.py — Kuzu embedded graph database wrapper.

ASSUMPTION: If Kuzu is unavailable, falls back to a SQLite-backed edge table
so the rest of the system can operate without graph traversal.
"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

_KUZU_AVAILABLE = False
try:
    import kuzu
    _KUZU_AVAILABLE = True
except ImportError:
    logger.warning("kuzu not installed — graph store will use SQLite fallback.")

_KUZU_EDGE_TYPES = [
    "RELATES_TO", "BUILDS_ON", "CONTRADICTS", "EXPANDS",
    "USED_IN", "INSPIRED_BY", "PREREQUISITE", "EXEMPLIFIES",
]


class KuzuStore:
    """
    Wrapper around the Kuzu embedded graph database.
    All writes are serialised through an asyncio.Lock().
    Falls back to SQLite edges table if Kuzu is unavailable.
    """

    def __init__(self, kuzu_path: str, fallback_db_path: Optional[str] = None):
        self._kuzu_path = kuzu_path
        self._fallback_db_path = fallback_db_path
        self._lock = asyncio.Lock()
        self._db = None
        self._conn = None
        self._fallback_conn: Optional[sqlite3.Connection] = None

    # ── Initialisation ────────────────────────────────────────────────────────

    def init(self) -> None:
        """Create graph schema. Call once at startup."""
        if _KUZU_AVAILABLE:
            self._init_kuzu()
        else:
            self._init_fallback()

    def _init_kuzu(self) -> None:
        # Kuzu creates its own directory — do NOT pre-create it (causes error)
        kuzu_path = Path(self._kuzu_path)
        if not kuzu_path.exists():
            kuzu_path.parent.mkdir(parents=True, exist_ok=True)
        self._db = kuzu.Database(self._kuzu_path)
        self._conn = kuzu.Connection(self._db)

        # Node tables
        self._safe_exec("""
            CREATE NODE TABLE IF NOT EXISTS Fragment(
                id STRING,
                type STRING,
                summary STRING,
                domain STRING,
                data_class STRING,
                PRIMARY KEY(id)
            )
        """)
        self._safe_exec("""
            CREATE NODE TABLE IF NOT EXISTS Concept(name STRING, PRIMARY KEY(name))
        """)
        self._safe_exec("""
            CREATE NODE TABLE IF NOT EXISTS Project(name STRING, PRIMARY KEY(name))
        """)
        self._safe_exec("""
            CREATE NODE TABLE IF NOT EXISTS Domain(name STRING, PRIMARY KEY(name))
        """)

        # Relationship edge tables
        for rel_type in _KUZU_EDGE_TYPES:
            self._safe_exec(f"""
                CREATE REL TABLE IF NOT EXISTS {rel_type}(
                    FROM Fragment TO Fragment,
                    weight DOUBLE,
                    direction STRING,
                    rationale STRING
                )
            """)
        logger.info("Kuzu graph initialised at %s", self._kuzu_path)

    def _init_fallback(self) -> None:
        """SQLite fallback: simple edges table."""
        if not self._fallback_db_path:
            self._fallback_db_path = str(Path(self._kuzu_path).parent / "graph_fallback.db")
        self._fallback_conn = sqlite3.connect(self._fallback_db_path, check_same_thread=False)
        self._fallback_conn.execute("""
            CREATE TABLE IF NOT EXISTS edges (
                edge_id     TEXT PRIMARY KEY,
                source_id   TEXT NOT NULL,
                target_id   TEXT NOT NULL,
                rel_type    TEXT NOT NULL,
                direction   TEXT NOT NULL DEFAULT 'A_TO_B',
                weight      REAL DEFAULT 0.5,
                rationale   TEXT,
                created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self._fallback_conn.execute("""
            CREATE TABLE IF NOT EXISTS fragment_nodes (
                id          TEXT PRIMARY KEY,
                type        TEXT,
                summary     TEXT,
                domain      TEXT,
                data_class  TEXT
            )
        """)
        self._fallback_conn.commit()
        logger.info("Graph fallback (SQLite) initialised at %s", self._fallback_db_path)

    # ── Write operations ───────────────────────────────────────────────────────

    async def write_fragment_node(
        self, fragment_id: str, ftype: str, summary: str,
        domain: str, data_class: str
    ) -> None:
        async with self._lock:
            if _KUZU_AVAILABLE and self._conn:
                self._safe_exec(
                    "MERGE (f:Fragment {id: $id}) "
                    "SET f.type = $type, f.summary = $summary, "
                    "f.domain = $domain, f.data_class = $data_class",
                    {"id": fragment_id, "type": ftype, "summary": summary[:200],
                     "domain": domain, "data_class": data_class},
                )
            elif self._fallback_conn:
                self._fallback_conn.execute(
                    "INSERT OR REPLACE INTO fragment_nodes VALUES (?,?,?,?,?)",
                    (fragment_id, ftype, summary[:200], domain, data_class),
                )
                self._fallback_conn.commit()

    async def write_edge(
        self, source_id: str, target_id: str, rel_type: str,
        weight: float, direction: str, rationale: str
    ) -> None:
        async with self._lock:
            if _KUZU_AVAILABLE and self._conn:
                cypher = (
                    f"MATCH (a:Fragment {{id: $src}}), (b:Fragment {{id: $tgt}}) "
                    f"CREATE (a)-[:{rel_type} {{weight: $w, direction: $dir, rationale: $rat}}]->(b)"
                )
                self._safe_exec(cypher, {
                    "src": source_id, "tgt": target_id,
                    "w": weight, "dir": direction, "rat": rationale,
                })
            elif self._fallback_conn:
                import uuid
                self._fallback_conn.execute(
                    "INSERT OR IGNORE INTO edges VALUES (?,?,?,?,?,?,?,CURRENT_TIMESTAMP)",
                    (str(uuid.uuid4()), source_id, target_id, rel_type, direction, weight, rationale),
                )
                self._fallback_conn.commit()

    # ── Read operations ────────────────────────────────────────────────────────

    def get_neighbors(self, fragment_ids: list[str], hops: int = 2) -> list[str]:
        """Return up to 50 fragment IDs reachable within `hops` hops."""
        if not fragment_ids:
            return []

        if _KUZU_AVAILABLE and self._conn:
            return self._kuzu_neighbors(fragment_ids, hops)
        elif self._fallback_conn:
            return self._fallback_neighbors(fragment_ids)
        return []

    def _kuzu_neighbors(self, fragment_ids: list[str], hops: int) -> list[str]:
        neighbors: set[str] = set()
        for fid in fragment_ids[:10]:  # limit seeds
            try:
                result = self._conn.execute(
                    f"MATCH (a:Fragment {{id: $id}})-[*1..{hops}]-(b:Fragment) "
                    "RETURN DISTINCT b.id LIMIT 50",
                    {"id": fid},
                )
                while result.has_next():
                    row = result.get_next()
                    if row[0] not in fragment_ids:
                        neighbors.add(row[0])
            except Exception as e:
                logger.debug("Kuzu neighbor query failed for %s: %s", fid, e)
        return list(neighbors)[:50]

    def _fallback_neighbors(self, fragment_ids: list[str]) -> list[str]:
        placeholders = ",".join("?" * len(fragment_ids))
        rows = self._fallback_conn.execute(
            f"SELECT DISTINCT target_id FROM edges WHERE source_id IN ({placeholders}) "
            f"AND target_id NOT IN ({placeholders}) LIMIT 50",
            fragment_ids + fragment_ids,
        ).fetchall()
        return [r[0] for r in rows]

    def edge_exists(self, source_id: str, target_id: str, rel_type: str) -> bool:
        """Check if an edge already exists to avoid duplicates."""
        if _KUZU_AVAILABLE and self._conn:
            try:
                result = self._conn.execute(
                    f"MATCH (a:Fragment {{id: $src}})-[r:{rel_type}]->(b:Fragment {{id: $tgt}}) "
                    "RETURN count(r) AS cnt",
                    {"src": source_id, "tgt": target_id},
                )
                if result.has_next():
                    return result.get_next()[0] > 0
            except Exception:
                pass
        elif self._fallback_conn:
            row = self._fallback_conn.execute(
                "SELECT 1 FROM edges WHERE source_id=? AND target_id=? AND rel_type=? LIMIT 1",
                (source_id, target_id, rel_type),
            ).fetchone()
            return row is not None
        return False

    def get_edge_count(self) -> int:
        """Return total edge count across all edge types."""
        if _KUZU_AVAILABLE and self._conn:
            total = 0
            for rel_type in _KUZU_EDGE_TYPES:
                try:
                    result = self._conn.execute(f"MATCH ()-[r:{rel_type}]->() RETURN count(r)")
                    if result.has_next():
                        total += result.get_next()[0]
                except Exception:
                    pass
            return total
        elif self._fallback_conn:
            row = self._fallback_conn.execute("SELECT COUNT(*) FROM edges").fetchone()
            return row[0] if row else 0
        return 0

    # ── Helpers ────────────────────────────────────────────────────────────────

    def _safe_exec(self, cypher: str, params: Optional[dict] = None) -> None:
        try:
            if params:
                self._conn.execute(cypher, params)
            else:
                self._conn.execute(cypher)
        except Exception as e:
            # Kuzu raises on duplicate node creation — treat as idempotent
            if "already exists" not in str(e).lower():
                logger.debug("Kuzu exec warning: %s | Query: %s", e, cypher[:100])

    def close(self) -> None:
        if self._fallback_conn:
            self._fallback_conn.close()
