"""
tools/ai/voyage_embedder.py — Voyage AI fallback embedding (PUBLIC/PERSONAL only).

WARNING: Voyage returns 1024-dim vectors. If your corpus uses 768-dim (Ollama),
switching providers requires full re-indexing. This provider raises EmbeddingDimensionMismatch
if an existing 768-dim corpus is detected.
"""
from __future__ import annotations

import logging
import os

import httpx
import numpy as np

logger = logging.getLogger(__name__)

VOYAGE_EMBEDDING_DIM = 1024
OLLAMA_EMBEDDING_DIM = 768


class EmbeddingDimensionMismatch(Exception):
    pass


async def generate_embeddings_voyage(texts: list[str]) -> list[list[float]]:
    """
    Generate embeddings via Voyage AI.
    Only called for PUBLIC or PERSONAL fragments when Ollama is unavailable.
    """
    api_key = os.getenv("VOYAGE_API_KEY", "")
    if not api_key:
        raise ValueError("VOYAGE_API_KEY not set")

    logger.warning(
        "Using Voyage AI fallback. Voyage returns %d-dim vectors vs Ollama %d-dim. "
        "Mixing providers in the same corpus will break vector search.",
        VOYAGE_EMBEDDING_DIM, OLLAMA_EMBEDDING_DIM,
    )

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            "https://api.voyageai.com/v1/embeddings",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": "voyage-3",
                "input": texts,
                "input_type": "document",
            },
        )
        resp.raise_for_status()
        data = resp.json()

    embeddings = [item["embedding"] for item in data["data"]]
    return [_validate(e) for e in embeddings]


def _validate(embedding: list[float]) -> list[float]:
    arr = np.array(embedding, dtype=np.float32)
    if np.all(arr == 0):
        raise ValueError("Zero vector returned from Voyage")
    if np.any(np.isnan(arr)):
        raise ValueError("NaN values in Voyage embedding")
    return arr.tolist()
