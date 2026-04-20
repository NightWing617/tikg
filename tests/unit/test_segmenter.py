"""
tests/unit/test_segmenter.py — Segmenter block sizing and coverage tests.
"""
from __future__ import annotations

import json
import os
import pytest
from datetime import datetime, timezone

os.environ.setdefault("TIKG_ENV", "test")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")


def _make_conversation(n: int, tokens_each: int = 100):
    """Build a minimal Conversation object with n messages."""
    from core.models import Conversation, Message, MessageRole, IngestionStatus
    import hashlib

    messages = []
    for i in range(n):
        role = MessageRole.HUMAN if i % 2 == 0 else MessageRole.ASSISTANT
        content = f"Message {i}: " + ("word " * max(tokens_each // 3, 5))
        messages.append(Message(
            message_id=f"MSG_{i:04d}",
            conversation_id="CONV_test",
            role=role,
            content=content,
            created_at=datetime(2025, 1, 15, 10, i % 60, 0, tzinfo=timezone.utc),
            message_index=i,
            token_estimate=tokens_each,
        ))

    content_hash = hashlib.sha256(f"test_conv_{n}".encode()).hexdigest()[:12]
    return Conversation(
        conversation_id=f"CONV_{content_hash}",
        source_platform="claude",
        source_native_id="test-native-id",
        title="Test Conversation",
        created_at=datetime(2025, 1, 15, 10, 0, 0, tzinfo=timezone.utc),
        last_message_at=datetime(2025, 1, 15, 11, 0, 0, tzinfo=timezone.utc),
        message_count=n,
        human_message_count=n // 2,
        assistant_message_count=n - n // 2,
        raw_token_estimate=n * tokens_each,
        messages=messages,
        ingestion_status=IngestionStatus.PENDING,
        content_hash=content_hash,
    )


class TestSegmenter:
    def test_short_conversation_single_block(self):
        from ingestion.segmenter import segment_conversation
        conv = _make_conversation(4, tokens_each=100)
        blocks = segment_conversation(conv, target_block_tokens=2000, max_block_tokens=4000)
        assert len(blocks) >= 1

    def test_long_conversation_multiple_blocks(self):
        from ingestion.segmenter import segment_conversation
        conv = _make_conversation(20, tokens_each=300)
        blocks = segment_conversation(conv, target_block_tokens=500, max_block_tokens=1000)
        assert len(blocks) >= 2

    def test_coverage_completeness(self):
        """All messages must appear in at least one block."""
        from ingestion.segmenter import segment_conversation
        conv = _make_conversation(10, tokens_each=200)
        blocks = segment_conversation(conv, target_block_tokens=500, max_block_tokens=2000)

        covered_indices = set()
        for block in blocks:
            for msg in block.messages:
                covered_indices.add(msg.message_index)

        all_indices = set(m.message_index for m in conv.messages)
        assert all_indices.issubset(covered_indices), (
            f"Missing message indices: {all_indices - covered_indices}"
        )

    def test_block_ids_are_unique(self):
        from ingestion.segmenter import segment_conversation
        conv = _make_conversation(15, tokens_each=300)
        blocks = segment_conversation(conv, target_block_tokens=500, max_block_tokens=2000)
        ids = [b.block_id for b in blocks]
        assert len(ids) == len(set(ids))

    def test_single_message_handled(self):
        from ingestion.segmenter import segment_conversation
        conv = _make_conversation(1, tokens_each=50)
        blocks = segment_conversation(conv, target_block_tokens=1000, max_block_tokens=4000)
        assert len(blocks) >= 1
        assert len(blocks[0].messages) == 1

    def test_empty_conversation(self):
        from ingestion.segmenter import segment_conversation
        conv = _make_conversation(0)
        blocks = segment_conversation(conv)
        assert blocks == []
