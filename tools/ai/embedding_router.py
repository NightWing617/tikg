"""
tools/ai/embedding_router.py
CLINICAL data_class → Ollama ONLY. This is hardcoded, not configurable.
No environment variable, no config flag, no override path exists for CLINICAL fragments.
"""
from __future__ import annotations

import logging
from typing import Optional

from core.models import DataClass, EnrichedFragment

logger = logging.getLogger(__name__)

# The only models permitted for CLINICAL fragments
CLINICAL_ALLOWED_MODELS = {"nomic-embed-text", "nomic-embed-text:v1.5"}


async def route_embedding(
    text: str,
    fragment: EnrichedFragment,
) -> Optional[list[float]]:
    """
    Route embedding generation based on data_class.

    CLINICAL: Ollama ONLY. If Ollama unavailable → return None.
              Caller MUST set needs_reindex=True. Never falls back to external API.

    PUBLIC/PERSONAL: Ollama primary → Voyage fallback.
    """
    # Import here to avoid circular dependencies
    from tools.ai.ollama_embedder import generate_embeddings_ollama
    from tools.ai.voyage_embedder import generate_embeddings_voyage

    if fragment.data_class == DataClass.CLINICAL:
        # HARDCODED: No fallback for CLINICAL fragments. Ever.
        try:
            result = await generate_embeddings_ollama([text])
            return result[0] if result else None
        except Exception as e:
            logger.error(
                "CLINICAL embedding failed — Ollama unavailable. "
                "Fragment %s queued for reindex. Error: %s",
                fragment.fragment_id, e,
            )
            return None  # Caller sets needs_reindex=True

    # PUBLIC or PERSONAL: try Ollama, fall back to Voyage
    try:
        result = await generate_embeddings_ollama([text])
        return result[0] if result else None
    except Exception as e:
        logger.warning(
            "Ollama unavailable for %s fragment, falling back to Voyage: %s",
            fragment.data_class.value, e,
        )
        try:
            result = await generate_embeddings_voyage([text])
            return result[0] if result else None
        except Exception as e2:
            logger.error("Both embedding providers failed: %s", e2)
            return None
