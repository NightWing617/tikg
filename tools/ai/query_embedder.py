"""
tools/ai/query_embedder.py — Embed a query string using the corpus embedding model.
Must match the model used during ingestion.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


async def embed_query(query_text: str) -> list[float]:
    """
    Embed a query using the same model as the stored corpus.
    Uses "search_query:" prefix (important for nomic-embed-text).
    Raises ConnectionError if Ollama is unavailable (query cannot proceed).
    """
    from tools.ai.ollama_embedder import generate_embeddings_ollama

    results = await generate_embeddings_ollama([query_text], mode="query")
    if not results or not results[0]:
        raise RuntimeError("Query embedding returned empty result")
    return results[0]
