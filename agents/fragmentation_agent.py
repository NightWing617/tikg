"""
agents/fragmentation_agent.py — Extract atomic knowledge fragments from DiscussionBlocks.
The most critical agent in the system. Fragment quality here determines everything downstream.
"""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path

from core.models import (
    AgentResult, AgentTask, DiscussionBlock, FragmentType,
    FragmentationResult, RawFragment,
)
from tools.ai.llm_caller import call_llm
from tools.nlp.schema_validator import validate_fragment_json
from tools.nlp.token_counter import count_tokens

logger = logging.getLogger(__name__)

_PROMPT_CACHE: dict[str, str] = {}
_DENSITY_THRESHOLD = 15  # max fragments per 1000 input tokens


def _load_prompt(version: str) -> str:
    if version not in _PROMPT_CACHE:
        prompt_path = Path("docs/agent_prompts") / f"fragmentation_{version}.md"
        if prompt_path.exists():
            _PROMPT_CACHE[version] = prompt_path.read_text()
        else:
            _PROMPT_CACHE[version] = _default_system_prompt()
    return _PROMPT_CACHE[version]


def _default_system_prompt() -> str:
    return """You are a knowledge extraction expert. Extract atomic, self-contained knowledge fragments from AI conversation excerpts.

Each fragment must:
- Represent a single, complete idea (20–300 words)
- Be understandable without the conversation context
- Have a clear fragment_type from: IDEA, INSIGHT, HYPOTHESIS, QUESTION, OBSERVATION, STRATEGY, REFLECTION, DECISION, CONCEPT, ALGORITHM, CODE_CONCEPT, ARCHITECTURE, DESIGN_PATTERN, WORKFLOW, RESEARCH_FINDING, GOAL, PROJECT_IDEA, STRATEGIC_PRIORITY, LONG_TERM_VISION
- Include 2–10 lowercase_underscore tags
- Have a confidence score (0.0–1.0) reflecting your certainty

Return ONLY a JSON array. No preamble. No explanation.

Format:
[{
  "content": "The atomic knowledge content here.",
  "summary": "One sentence summary (max 200 chars).",
  "fragment_type": "INSIGHT",
  "preliminary_tags": ["tag1", "tag2"],
  "preliminary_domain": ["AI Engineering"],
  "preliminary_project": [],
  "source_messages": [0, 1],
  "confidence": 0.85
}]

If the block contains no extractable knowledge (transactional content only), return []."""


class FragmentationAgent:
    def __init__(self, db_path: str, model: str = ""):
        self.db_path = db_path
        self.model = model

    async def run(self, task: AgentTask) -> AgentResult:
        started = time.time()
        try:
            result = await self._run(task)
            return AgentResult(
                task_id=task.task_id,
                agent_type="fragmentation",
                status="success" if result.fragments else "partial",
                output={
                    "block_id": result.block_id,
                    "fragment_count": len(result.fragments),
                    "fragments": [f.model_dump(mode="json") for f in result.fragments],
                    "extraction_metadata": result.extraction_metadata,
                },
                duration_ms=int((time.time() - started) * 1000),
            )
        except Exception as e:
            logger.error("FragmentationAgent failed on block %s: %s",
                         task.payload.get("block_id"), e)
            return AgentResult(
                task_id=task.task_id,
                agent_type="fragmentation",
                status="failed",
                errors=[str(e)],
                duration_ms=int((time.time() - started) * 1000),
            )

    async def _run(self, task: AgentTask) -> FragmentationResult:
        from core.config import settings

        block_dict = task.payload["block"]
        block = DiscussionBlock.model_validate(block_dict)
        prompt_version = task.payload.get("prompt_version",
                                          settings.fragmentation_prompt_version)
        model = self.model or settings.primary_llm_model

        system_prompt = _load_prompt(prompt_version)
        block_text = _format_block(block)
        existing_hints = task.payload.get("existing_fragment_summaries", [])

        user_prompt = f"{block_text}\n\nExisting knowledge hints (avoid duplicating):\n"
        if existing_hints:
            user_prompt += "\n".join(f"- {h}" for h in existing_hints[:10])
        else:
            user_prompt += "(none)"

        input_tokens = count_tokens(block_text)

        # Attempt extraction with correction loop (max 3 attempts)
        fragments: list[RawFragment] = []
        errors: list[str] = []

        for attempt in range(1, 4):
            try:
                if attempt == 1:
                    prompt = user_prompt
                else:
                    prompt = (
                        f"Your previous response had errors:\n{chr(10).join(errors)}\n\n"
                        f"Please fix and return valid JSON only:\n\n{user_prompt}"
                    )

                response, cost = await call_llm(
                    model=model,
                    system_prompt=system_prompt,
                    user_prompt=prompt,
                    temperature=0.1,
                    max_tokens=3000,
                    use_cache=(attempt == 1),
                    db_path=self.db_path,
                    agent_type="fragmentation",
                    task_id=task.task_id,
                )

                is_valid, fragments, errors = validate_fragment_json(response)

                if is_valid:
                    # Check fragment density
                    density = len(fragments) / (max(input_tokens, 500) / 1000)
                    if density > _DENSITY_THRESHOLD:
                        logger.warning(
                            "Fragment density too high (%.1f/1k tokens), re-extracting",
                            density,
                        )
                        errors = ["Too many fragments — prefer fewer, higher-quality extractions"]
                        fragments = []
                        continue
                    break

            except Exception as e:
                errors = [str(e)]
                logger.warning("Fragmentation attempt %d failed: %s", attempt, e)

        # Fallback after 3 failed attempts
        if not is_valid or not fragments:
            if input_tokens > 200:  # non-trivial block
                logger.warning("Using rule-based fallback for block %s", block.block_id)
                fragments = _rule_based_fallback(block)
                is_valid = True

        # Attach metadata
        for f in fragments:
            f.__dict__["block_id"] = block.block_id
            f.__dict__["conversation_id"] = block.conversation_id
            f.__dict__["extraction_model"] = model
            f.__dict__["extraction_prompt_version"] = prompt_version

        # Re-validate with block context
        enriched: list[RawFragment] = []
        for f in fragments:
            try:
                r = RawFragment(
                    block_id=block.block_id,
                    conversation_id=block.conversation_id,
                    content=f.content,
                    summary=f.summary,
                    fragment_type=f.fragment_type,
                    preliminary_tags=f.preliminary_tags,
                    preliminary_domain=f.preliminary_domain,
                    preliminary_project=f.preliminary_project,
                    source_messages=f.source_messages,
                    confidence=f.confidence,
                    extraction_model=model,
                    extraction_prompt_version=prompt_version,
                )
                enriched.append(r)
            except Exception as e:
                logger.debug("Dropping invalid fragment: %s", e)

        return FragmentationResult(
            block_id=block.block_id,
            fragments=enriched,
            extraction_metadata={
                "input_tokens": input_tokens,
                "attempts": attempt if fragments else 3,
                "fallback_used": not is_valid,
            },
        )


def _format_block(block: DiscussionBlock) -> str:
    lines: list[str] = []
    for msg in block.messages:
        lines.append(f"[MSG {msg.message_index} | {msg.role.value.upper()}]")
        lines.append(msg.content)
        lines.append("")
    return "\n".join(lines)


def _rule_based_fallback(block: DiscussionBlock) -> list[RawFragment]:
    """Split block into paragraph-level OBSERVATION fragments."""
    fragments: list[RawFragment] = []
    for msg in block.messages:
        paragraphs = [p.strip() for p in msg.content.split("\n\n") if len(p.strip()) > 50]
        for para in paragraphs[:3]:
            try:
                fragments.append(RawFragment(
                    block_id=block.block_id,
                    conversation_id=block.conversation_id,
                    content=para,
                    summary=para[:197] + "..." if len(para) > 200 else para,
                    fragment_type=FragmentType.OBSERVATION,
                    preliminary_tags=["extracted", "fallback"],
                    preliminary_domain=["Other"],
                    source_messages=[msg.message_index],
                    confidence=0.4,
                    extraction_model="rule_based_fallback",
                    extraction_prompt_version="v0",
                ))
            except Exception:
                pass
    return fragments
