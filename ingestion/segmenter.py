"""
ingestion/segmenter.py — Split conversations into semantically coherent DiscussionBlocks.
"""
from __future__ import annotations

import logging
from datetime import datetime

from core.models import Conversation, DiscussionBlock, Message
from tools.nlp.token_counter import count_tokens
from tools.nlp.topic_shift_detector import score_topic_shift

logger = logging.getLogger(__name__)


def segment_conversation(
    conversation: Conversation,
    target_block_tokens: int = 3000,
    max_block_tokens: int = 4000,
    min_block_tokens: int = 500,
    topic_shift_threshold: float = 0.6,
) -> list[DiscussionBlock]:
    """
    Split conversation messages into DiscussionBlocks.

    Strategy:
    1. Accumulate messages until target_block_tokens reached
    2. At each boundary, check topic shift score
    3. Enforce min/max block sizes
    4. Add 2-message overlap context from prior block
    """
    messages = conversation.messages
    if not messages:
        return []

    # Count tokens for each message
    token_counts = [count_tokens(m.content) for m in messages]

    blocks: list[DiscussionBlock] = []
    current_start = 0
    current_tokens = 0

    for i, (msg, tokens) in enumerate(zip(messages, token_counts)):
        current_tokens += tokens

        is_last = (i == len(messages) - 1)
        over_target = current_tokens >= target_block_tokens
        over_max = current_tokens > max_block_tokens

        should_split = is_last or over_max

        if over_target and not over_max and i > current_start:
            # Check if this is a natural boundary
            prev_texts = [m.content for m in messages[max(0, i-2):i]]
            next_texts = [m.content for m in messages[i:min(len(messages), i+2)]]
            shift_score = score_topic_shift(prev_texts, next_texts)
            if shift_score >= topic_shift_threshold:
                should_split = True

        if should_split and i > current_start:
            block_messages = messages[current_start:i + 1]
            block = _make_block(
                block_messages, current_start, i, len(blocks), conversation.conversation_id
            )
            blocks.append(block)
            current_start = i + 1
            current_tokens = 0

    # Remaining messages
    if current_start < len(messages):
        remaining = messages[current_start:]
        remaining_tokens = sum(token_counts[current_start:])

        if blocks and remaining_tokens < min_block_tokens:
            # Merge into last block
            last = blocks[-1]
            merged_msgs = last.messages + remaining
            blocks[-1] = _make_block(
                merged_msgs, last.msg_start_idx, len(messages) - 1,
                last.block_index, conversation.conversation_id
            )
        else:
            block = _make_block(
                remaining, current_start, len(messages) - 1,
                len(blocks), conversation.conversation_id
            )
            blocks.append(block)

    return blocks


def _make_block(
    messages: list[Message],
    start_idx: int,
    end_idx: int,
    block_index: int,
    conversation_id: str,
) -> DiscussionBlock:
    token_est = sum(count_tokens(m.content) for m in messages)
    has_code = any(m.has_code for m in messages)

    return DiscussionBlock(
        block_id=f"{conversation_id}_block_{block_index:03d}",
        conversation_id=conversation_id,
        block_index=block_index,
        messages=messages,
        msg_start_idx=start_idx,
        msg_end_idx=end_idx,
        token_estimate=token_est,
        contains_code=has_code,
        segmentation_method="rule_based",
        created_at=datetime.utcnow(),
    )
