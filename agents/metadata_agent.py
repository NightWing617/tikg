"""
agents/metadata_agent.py — Classify fragments: domain, project, tags, DataClass.
"""
from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime, timezone

from core.constants import CLINICAL_PATTERNS, DOMAIN_TAXONOMY, PROJECT_REGISTRY
from core.models import (
    AgentResult, AgentTask, DataClass, EnrichedFragment,
    FragmentType, RawFragment, TemporalHierarchy,
)
from tools.ai.llm_caller import call_llm
from tools.nlp.tag_normalizer import normalize_tags

logger = logging.getLogger(__name__)

_CLINICAL_REGEXES = [re.compile(p, re.IGNORECASE) for p in CLINICAL_PATTERNS]


def _classify_data_class(content: str, tags: list[str]) -> DataClass:
    """
    Classify fragment data class. Over-classifies to CLINICAL rather than under.
    """
    text = content + " " + " ".join(tags)
    for pattern in _CLINICAL_REGEXES:
        if pattern.search(text):
            return DataClass.CLINICAL
    return DataClass.PERSONAL


def _build_temporal_hierarchy(dt: datetime) -> TemporalHierarchy:
    return TemporalHierarchy(
        year=dt.year,
        month=dt.month,
        week_of_year=int(dt.strftime("%W")),
        day_of_year=int(dt.strftime("%j")),
    )


class MetadataAgent:
    def __init__(self, db_path: str, model: str = ""):
        self.db_path = db_path
        self.model = model

    async def run(self, task: AgentTask) -> AgentResult:
        started = time.time()
        try:
            enriched = await self._run(task)
            data_class_summary = {}
            for f in enriched:
                dc = f.data_class.value
                data_class_summary[dc] = data_class_summary.get(dc, 0) + 1

            return AgentResult(
                task_id=task.task_id,
                agent_type="metadata",
                status="success",
                output={
                    "enriched_count": len(enriched),
                    "data_class_summary": data_class_summary,
                    "fragments": [f.model_dump(mode="json") for f in enriched],
                },
                duration_ms=int((time.time() - started) * 1000),
            )
        except Exception as e:
            logger.error("MetadataAgent failed: %s", e)
            return AgentResult(
                task_id=task.task_id,
                agent_type="metadata",
                status="failed",
                errors=[str(e)],
                duration_ms=int((time.time() - started) * 1000),
            )

    async def _run(self, task: AgentTask) -> list[EnrichedFragment]:
        from core.config import settings
        from pathlib import Path

        raw_fragments = [
            RawFragment.model_validate(f) for f in task.payload["fragments"]
        ]
        conversation_platform = task.payload.get("source_platform", "claude")
        occurred_at_str = task.payload.get("occurred_at")
        occurred_at = (
            datetime.fromisoformat(occurred_at_str.replace("Z", "+00:00"))
            if occurred_at_str
            else datetime.now(timezone.utc)
        )

        model = self.model or settings.lightweight_llm_model

        # Load metadata prompt
        prompt_path = Path("docs/agent_prompts/metadata_v1.0.md")
        if prompt_path.exists():
            system_prompt = prompt_path.read_text()
        else:
            system_prompt = self._default_system_prompt()

        enriched: list[EnrichedFragment] = []

        for raw in raw_fragments:
            try:
                ef = await self._enrich_fragment(
                    raw, model, system_prompt, conversation_platform, occurred_at
                )
                enriched.append(ef)
            except Exception as e:
                logger.warning("Failed to enrich fragment %s: %s", raw.temp_id, e)
                # Create minimal enriched fragment with defaults
                ef = self._minimal_enrich(raw, conversation_platform, occurred_at)
                enriched.append(ef)

        return enriched

    async def _enrich_fragment(
        self,
        raw: RawFragment,
        model: str,
        system_prompt: str,
        source_platform: str,
        occurred_at: datetime,
    ) -> EnrichedFragment:
        from core.config import settings

        user_prompt = (
            f"Fragment type: {raw.fragment_type.value}\n"
            f"Content: {raw.content}\n"
            f"Preliminary tags: {raw.preliminary_tags}\n"
            f"Preliminary domain: {raw.preliminary_domain}\n"
            f"Preliminary project: {raw.preliminary_project}\n\n"
            f"Available domains: {DOMAIN_TAXONOMY[:10]}\n"
            f"Known projects: {PROJECT_REGISTRY[:8]}\n\n"
            "Return JSON: {\"domain\": [...], \"project\": [...], \"tags\": [...]}"
        )

        try:
            response, _ = await call_llm(
                model=model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.1,
                max_tokens=500,
                use_cache=True,
                db_path=self.db_path,
                agent_type="metadata",
            )
            classification = json.loads(response.strip())
            domain = classification.get("domain", raw.preliminary_domain) or raw.preliminary_domain
            project = classification.get("project", raw.preliminary_project) or []
            raw_tags = classification.get("tags", raw.preliminary_tags) or raw.preliminary_tags
        except Exception:
            domain = raw.preliminary_domain or ["Other"]
            project = raw.preliminary_project or []
            raw_tags = raw.preliminary_tags

        tags = normalize_tags(raw_tags)
        data_class = _classify_data_class(raw.content, tags)

        return EnrichedFragment(
            temp_id=raw.temp_id,
            block_id=raw.block_id,
            conversation_id=raw.conversation_id,
            source_platform=source_platform,
            content=raw.content,
            summary=raw.summary,
            fragment_type=raw.fragment_type,
            domain=domain[:5],
            project=project[:5],
            tags=tags,
            data_class=data_class,
            occurred_at=occurred_at,
            temporal_hierarchy=_build_temporal_hierarchy(occurred_at),
            source_messages=raw.source_messages,
            confidence=raw.confidence,
            extraction_model=raw.extraction_model,
            extraction_prompt_version=raw.extraction_prompt_version,
            metadata_model=model,
            metadata_prompt_version="v1.0",
        )

    def _minimal_enrich(
        self,
        raw: RawFragment,
        source_platform: str,
        occurred_at: datetime,
    ) -> EnrichedFragment:
        tags = normalize_tags(raw.preliminary_tags)
        data_class = _classify_data_class(raw.content, tags)
        return EnrichedFragment(
            temp_id=raw.temp_id,
            block_id=raw.block_id,
            conversation_id=raw.conversation_id,
            source_platform=source_platform,
            content=raw.content,
            summary=raw.summary,
            fragment_type=raw.fragment_type,
            domain=raw.preliminary_domain or ["Other"],
            project=raw.preliminary_project or [],
            tags=tags,
            data_class=data_class,
            occurred_at=occurred_at,
            temporal_hierarchy=_build_temporal_hierarchy(occurred_at),
            source_messages=raw.source_messages,
            confidence=raw.confidence,
            extraction_model=raw.extraction_model,
            extraction_prompt_version=raw.extraction_prompt_version,
        )

    def _default_system_prompt(self) -> str:
        return (
            "Classify the given knowledge fragment. "
            "Return only JSON with keys: domain (array), project (array), tags (array). "
            "Use the provided domain taxonomy and project registry where possible."
        )
