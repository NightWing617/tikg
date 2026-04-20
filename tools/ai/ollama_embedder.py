"""
tools/ai/ollama_embedder.py — Local embedding via Ollama nomic-embed-text.

ASSUMPTION: When TIKG_ENV=test, returns deterministic random 768-dim vectors
seeded by input text hash. No real Ollama required for tests.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import os
from typing import Optional

import httpx
import numpy as np

logger = logging.getLogger(__name__)

_SEMAPHORE: Optional[asyncio.Semaphore] = None
EMBEDDING_DIM = 768


def _get_semaphore() -> asyncio.Semaphore:
    global _SEMAPHORE
    if _SEMAPHORE is None:
        _SEMAPHORE = asyncio.Semaphore(8)
    return _SEMAPHORE


def _test_embedding(text: str) -> list[float]:
    """Deterministic 768-dim vector seeded by text hash. Used in test environment."""
    seed = int(hashlib.sha256(text.encode()).hexdigest(), 16) % (2**32)
    rng = np.random.default_rng(seed)
    vec = rng.standard_normal(EMBEDDING_DIM).astype(np.float32)
    vec = vec / (np.linalg.norm(vec) + 1e-8)
    return vec.tolist()


async def generate_embeddings_ollama(
    texts: list[str],
    mode: str = "document",  # "document" or "query"
) -> list[list[float]]:
    """
    Generate 768-dim embeddings via Ollama.

    Args:
        texts: Input strings to embed.
        mode: "document" uses "search_document:" prefix; "query" uses "search_query:".

    Raises:
        ConnectionError: If Ollama is unreachable (triggers fallback in router).
    """
    if os.getenv("TIKG_ENV", "development") == "test":
        return [_test_embedding(t) for t in texts]

    ollama_host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    model = os.getenv("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text")
    prefix = "search_query: " if mode == "query" else "search_document: "

    results: list[list[float]] = []
    sem = _get_semaphore()

    async def embed_one(text: str) -> list[float]:
        async with sem:
            prefixed = prefix + text
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    resp = await client.post(
                        f"{ollama_host}/api/embed",
                        json={"model": model, "input": prefixed},
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    embedding = data.get("embeddings", [[]])[0]
                    return _validate_embedding(embedding)
            except httpx.ConnectError as e:
                raise ConnectionError(f"Ollama not reachable at {ollama_host}: {e}") from e

    tasks = [embed_one(t) for t in texts]
    results = await asyncio.gather(*tasks)
    return results


def _validate_embedding(embedding: list[float]) -> list[float]:
    """Validate dimensions, zero-vectors, and NaN values."""
    arr = np.array(embedding, dtype=np.float32)
    if len(arr) != EMBEDDING_DIM:
        raise ValueError(
            f"Expected {EMBEDDING_DIM}-dim embedding, got {len(arr)}"
        )
    if np.all(arr == 0):
        raise ValueError("Zero vector returned from embedding model")
    if np.any(np.isnan(arr)):
        raise ValueError("NaN values in embedding")
    return arr.tolist()
