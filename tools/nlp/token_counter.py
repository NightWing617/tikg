"""
tools/nlp/token_counter.py — Deterministic token counting via tiktoken.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

_encoder = None


def _get_encoder():
    global _encoder
    if _encoder is None:
        try:
            import tiktoken
            _encoder = tiktoken.get_encoding("cl100k_base")
        except Exception as e:
            logger.warning("tiktoken not available, falling back to word estimate: %s", e)
    return _encoder


def count_tokens(text: str) -> int:
    """Return the number of tokens in the given text (cl100k_base encoding)."""
    enc = _get_encoder()
    if enc is not None:
        return len(enc.encode(text))
    # Fallback: rough word-based estimate (~1.3 tokens per word)
    return int(len(text.split()) * 1.3)
