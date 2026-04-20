"""
tools/analysis/clusterer.py — Cluster fragment embeddings into thematic groups.
"""
from __future__ import annotations

import logging
import struct
import sqlite3
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)


def cluster_fragments(
    fragment_ids: list[str],
    db_conn: sqlite3.Connection,
    n_clusters: int = 10,
) -> dict[int, list[str]]:
    """
    Cluster fragments by their embeddings.
    Returns {cluster_id: [fragment_id, ...]} mapping.
    Uses HDBSCAN if available, falls back to KMeans.
    """
    if not fragment_ids:
        return {}

    embeddings, valid_ids = _load_embeddings(fragment_ids, db_conn)
    if len(embeddings) < 2:
        return {0: valid_ids}

    X = np.array(embeddings, dtype=np.float32)
    actual_clusters = min(n_clusters, len(X))

    labels = _cluster(X, actual_clusters)

    result: dict[int, list[str]] = {}
    for fid, label in zip(valid_ids, labels):
        cluster = int(label)
        result.setdefault(cluster, []).append(fid)

    return result


def _load_embeddings(
    fragment_ids: list[str],
    conn: sqlite3.Connection,
) -> tuple[list[list[float]], list[str]]:
    embeddings: list[list[float]] = []
    valid_ids: list[str] = []

    for fid in fragment_ids:
        row = conn.execute(
            "SELECT vec_embedding FROM fragment_embeddings WHERE fragment_id=?",
            (fid,),
        ).fetchone()
        if row and row[0]:
            try:
                dim = len(row[0]) // 4
                vec = list(struct.unpack(f"{dim}f", row[0]))
                embeddings.append(vec)
                valid_ids.append(fid)
            except Exception:
                pass

    return embeddings, valid_ids


def _cluster(X: np.ndarray, n_clusters: int) -> np.ndarray:
    try:
        import hdbscan
        clusterer = hdbscan.HDBSCAN(min_cluster_size=max(2, len(X) // n_clusters))
        return clusterer.fit_predict(X)
    except ImportError:
        pass

    from sklearn.cluster import KMeans
    km = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
    return km.fit_predict(X)
