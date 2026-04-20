"""
orchestration/pipeline.py — Ingestion DAG.

Sequence:
  1. ParserAgent   — parse export file → Conversation + Messages
  2. SegmentationAgent — split into DiscussionBlocks
  3. FragmentationAgent — extract RawFragments from each block (concurrent)
  4. MetadataAgent — enrich fragments with classification
  5. EmbeddingAgent — generate and store embeddings
  6. Fragment storage — write all EnrichedFragments to DB
  7. RelationshipAgent (async, fire-and-forget) — detect graph edges

Checkpoints written to ingestion_progress table after each major stage.
"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
from uuid import uuid4

from core.models import AgentResult, AgentTask, ExecutionStrategy

logger = logging.getLogger(__name__)


async def run_ingestion_pipeline(
    source_path: str,
    request_id: str,
    db_path: str,
    graph_store=None,
    strategy: ExecutionStrategy = ExecutionStrategy.FAIL_SLOW,
) -> list[AgentResult]:
    """Full ingestion DAG. Returns list of all AgentResult objects."""
    from core.config import settings
    from agents.parser_agent import ParserAgent
    from agents.segmentation_agent import SegmentationAgent
    from agents.fragmentation_agent import FragmentationAgent
    from agents.metadata_agent import MetadataAgent
    from agents.embedding_agent import EmbeddingAgent
    from tools.storage.fragment_writer import write_fragment

    results: list[AgentResult] = []

    def _task(agent_type: str, payload: dict) -> AgentTask:
        return AgentTask(
            request_id=request_id,
            agent_type=agent_type,
            payload=payload,
        )

    # ── Stage 1: Parse ──────────────────────────────────────────────────────
    _checkpoint(db_path, request_id, "PARSING", 0)
    parser = ParserAgent(db_path=db_path)
    parse_result = await parser.run(_task("parser", {"source_path": source_path}))
    results.append(parse_result)

    if parse_result.status == "failed":
        logger.error("Parser failed — aborting ingestion")
        _checkpoint(db_path, request_id, "FAILED", 0)
        return results

    # ParseResult.conversations is a list of Conversation model_dump dicts
    conversations = parse_result.output.get("conversations", [])
    if not conversations:
        logger.warning("No conversations parsed from %s", source_path)
        _checkpoint(db_path, request_id, "COMPLETE", 0)
        return results

    total_messages = sum(len(c.get("messages", [])) for c in conversations)
    logger.info("Parsed %d conversations (%d messages) from %s",
                len(conversations), total_messages, source_path)

    # Process each conversation through segmentation
    all_blocks: list[dict] = []
    for conversation in conversations:
        # ── Stage 2: Segmentation ─────────────────────────────────────────
        _checkpoint(db_path, request_id, "SEGMENTING", total_messages)
        seg_agent = SegmentationAgent(db_path=db_path)
        seg_result = await seg_agent.run(
            _task("segmentation", {"conversation": conversation})
        )
        results.append(seg_result)

        if seg_result.status == "failed":
            logger.warning("Segmentation failed for conversation %s",
                           conversation.get("conversation_id"))
            continue

        conv_blocks = seg_result.output.get("blocks", [])
        all_blocks.extend(conv_blocks)

    if not all_blocks:
        logger.warning("No blocks produced from segmentation")
        _checkpoint(db_path, request_id, "COMPLETE", 0)
        return results

    blocks = all_blocks
    logger.info("Segmented into %d discussion blocks", len(blocks))

    # ── Stage 3: Fragmentation (concurrent, bounded) ────────────────────────
    _checkpoint(db_path, request_id, "FRAGMENTING", len(blocks))
    frag_concurrency = getattr(settings, "max_fragmentation_concurrency", 5)
    frag_sem = asyncio.Semaphore(frag_concurrency)
    frag_agent = FragmentationAgent(db_path=db_path)

    async def _fragment_block(block: dict) -> AgentResult:
        async with frag_sem:
            return await frag_agent.run(_task("fragmentation", {"block": block}))

    frag_results = await asyncio.gather(
        *[_fragment_block(b) for b in blocks],
        return_exceptions=True,
    )

    all_raw_fragments: list[dict] = []
    for r in frag_results:
        if isinstance(r, Exception):
            logger.warning("Fragmentation coroutine raised: %s", r)
            continue
        results.append(r)
        if r.status == "success":
            all_raw_fragments.extend(r.output.get("fragments", []))

    logger.info("Extracted %d raw fragments", len(all_raw_fragments))

    if not all_raw_fragments:
        _checkpoint(db_path, request_id, "COMPLETE", 0)
        return results

    # ── Stage 4: Metadata enrichment ────────────────────────────────────────
    _checkpoint(db_path, request_id, "ENRICHING", len(all_raw_fragments))
    meta_agent = MetadataAgent(db_path=db_path)
    meta_result = await meta_agent.run(
        _task("metadata", {"fragments": all_raw_fragments})
    )
    results.append(meta_result)

    enriched_fragments = (
        meta_result.output.get("fragments", []) if meta_result.status == "success" else []
    )
    logger.info("Enriched %d fragments", len(enriched_fragments))

    # ── Stage 5: Store fragments ─────────────────────────────────────────────
    _checkpoint(db_path, request_id, "STORING", len(enriched_fragments))
    stored_ids: list[str] = []
    with sqlite3.connect(db_path) as conn:
        for frag_dict in enriched_fragments:
            try:
                from core.models import EnrichedFragment
                fragment = EnrichedFragment.model_validate(frag_dict)
                write_fragment(fragment, conn)
                stored_ids.append(fragment.fragment_id)
            except Exception as e:
                logger.warning("Failed to store fragment: %s", e)
        conn.commit()
    logger.info("Stored %d fragments", len(stored_ids))

    # ── Stage 6: Embedding ───────────────────────────────────────────────────
    _checkpoint(db_path, request_id, "EMBEDDING", len(stored_ids))
    embed_agent = EmbeddingAgent(db_path=db_path)
    embed_result = await embed_agent.run(
        _task("embedding", {"fragments": enriched_fragments})
    )
    results.append(embed_result)
    if embed_result.status == "success":
        logger.info(
            "Embedded %d fragments (%d failed, %d queued for reindex)",
            embed_result.output.get("embedded_count", 0),
            len(embed_result.output.get("failed_fragment_ids", [])),
            len(embed_result.output.get("needs_reindex_ids", [])),
        )

    # ── Stage 7: Relationship detection (async, fire-and-forget) ────────────
    if stored_ids:
        _checkpoint(db_path, request_id, "RELATING", len(stored_ids))
        asyncio.create_task(
            _run_relationship_agent(
                stored_ids=stored_ids,
                request_id=request_id,
                db_path=db_path,
                graph_store=graph_store,
            )
        )

    _checkpoint(db_path, request_id, "COMPLETE", len(stored_ids))
    logger.info("Ingestion complete: %d fragments stored.", len(stored_ids))
    return results


async def _run_relationship_agent(
    stored_ids: list[str],
    request_id: str,
    db_path: str,
    graph_store,
) -> None:
    """Fire-and-forget relationship detection."""
    from agents.relationship_agent import RelationshipAgent

    try:
        rel_agent = RelationshipAgent(db_path=db_path, graph_store=graph_store)
        rel_task = AgentTask(
            request_id=request_id,
            agent_type="relationship",
            payload={"new_fragment_ids": stored_ids, "similarity_threshold": 0.75},
        )
        result = await rel_agent.run(rel_task)
        if result.status == "success":
            logger.info(
                "RelationshipAgent: created %d edges from %d candidates",
                result.output.get("relationships_created", 0),
                result.output.get("candidates_evaluated", 0),
            )
    except Exception as e:
        logger.warning("RelationshipAgent (async) failed: %s", e)


def _checkpoint(db_path: str, run_id: str, stage: str, item_count: int) -> None:
    try:
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                """INSERT OR REPLACE INTO ingestion_progress
                   (run_id, stage, item_count, updated_at)
                   VALUES (?, ?, ?, datetime('now'))""",
                (run_id, stage, item_count),
            )
            conn.commit()
    except Exception:
        pass  # Non-fatal
