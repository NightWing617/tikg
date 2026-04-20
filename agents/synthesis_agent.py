"""
agents/synthesis_agent.py — Fragment-grounded response synthesis with citation audit.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

from core.models import AgentResult, AgentTask, RankedFragment, SynthesisResponse
from tools.ai.llm_caller import call_llm
from tools.nlp.citation_auditor import audit_citations
from tools.nlp.citation_extractor import extract_citations
from tools.nlp.token_counter import count_tokens

logger = logging.getLogger(__name__)

_CONTEXT_TOKEN_BUDGET = 6000

_DEFAULT_SYSTEM_PROMPT = """You are a knowledge synthesis assistant. You have access to a set of knowledge fragments extracted from the user's own conversations.

Rules:
1. Answer ONLY from the provided fragments. Do not introduce outside knowledge.
2. Cite every factual claim with [KF_<fragment_id>] inline.
3. Write in flowing prose, not bullet points (unless asked).
4. If fragments contain no relevant information, say so clearly.
5. Be specific and concrete — avoid vague generalisations.
6. End with a "---" separator followed by follow-up questions worth exploring."""


class SynthesisAgent:
    def __init__(self, db_path: str, model: str = ""):
        self.db_path = db_path
        self.model = model

    async def run(self, task: AgentTask) -> AgentResult:
        started = time.time()
        try:
            result = await self._run(task)
            return AgentResult(
                task_id=task.task_id,
                agent_type="synthesis",
                status="success",
                output=result.model_dump(mode="json"),
                duration_ms=int((time.time() - started) * 1000),
            )
        except Exception as e:
            logger.error("SynthesisAgent failed: %s", e)
            return AgentResult(
                task_id=task.task_id,
                agent_type="synthesis",
                status="failed",
                errors=[str(e)],
                duration_ms=int((time.time() - started) * 1000),
            )

    async def _run(self, task: AgentTask) -> SynthesisResponse:
        from core.config import settings

        query = task.payload["query"]
        ranked_fragments = [
            RankedFragment.model_validate(rf) for rf in task.payload["ranked_fragments"]
        ]
        model = self.model or settings.primary_llm_model

        # Load synthesis prompt
        prompt_path = Path("docs/agent_prompts/synthesis_v1.0.md")
        system_prompt = (
            prompt_path.read_text() if prompt_path.exists()
            else _DEFAULT_SYSTEM_PROMPT
        )

        if not ranked_fragments:
            return SynthesisResponse(
                query=query,
                response="I don't have any relevant knowledge fragments about this topic yet. "
                         "Try ingesting more conversations or rephrasing your query.",
                citations=[],
                source_fragments=[],
                audit_passed=True,
                citation_coverage=0.0,
                response_confidence=0.0,
                follow_up_suggestions=[],
                model_used=model,
                duration_ms=0,
            )

        # Assemble context window within token budget
        fragment_context = _assemble_context(ranked_fragments, _CONTEXT_TOKEN_BUDGET)
        retrieved_ids = [rf.fragment.fragment_id for rf in ranked_fragments]

        user_prompt = (
            f"KNOWLEDGE FRAGMENTS:\n{fragment_context}\n\n"
            f"USER QUERY: {query}\n\n"
            "Provide a synthesised answer with [KF_xxx] citations."
        )

        started_call = time.time()
        response_text, cost = await call_llm(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.3,
            max_tokens=1500,
            use_cache=True,
            db_path=self.db_path,
            agent_type="synthesis",
            task_id=task.task_id,
        )

        duration_ms = int((time.time() - started_call) * 1000)

        # Citation audit
        cited_ids = extract_citations(response_text)
        audit_passed, coverage = audit_citations(response_text, retrieved_ids)

        # Build citations list
        citations = [
            {"fragment_id": fid, "valid": fid in set(retrieved_ids)}
            for fid in cited_ids
        ]

        # Generate follow-up suggestions from uncited relevant fragments
        cited_set = set(cited_ids)
        uncited = [rf for rf in ranked_fragments if rf.fragment.fragment_id not in cited_set]
        suggestions = [
            f"Explore: {rf.fragment.summary}"
            for rf in uncited[:3]
        ]

        return SynthesisResponse(
            query=query,
            response=response_text,
            citations=citations,
            source_fragments=retrieved_ids,
            audit_passed=audit_passed,
            citation_coverage=coverage,
            response_confidence=float(sum(rf.fusion_score for rf in ranked_fragments[:5]) / 5)
                if ranked_fragments else 0.0,
            follow_up_suggestions=suggestions,
            model_used=model,
            duration_ms=duration_ms,
        )


def _assemble_context(ranked_fragments: list[RankedFragment], budget: int) -> str:
    """Build fragment context string within token budget."""
    lines: list[str] = []
    used_tokens = 0

    for rf in ranked_fragments:
        frag = rf.fragment
        fragment_text = (
            f"[{frag.fragment_id} | {frag.fragment_type.value} | "
            f"{frag.occurred_at.strftime('%Y-%m-%d')} | {frag.domain[0] if frag.domain else ''}]\n"
            f"{frag.content}\n[/FRAGMENT]\n"
        )
        tokens = count_tokens(fragment_text)
        if used_tokens + tokens > budget:
            break
        lines.append(fragment_text)
        used_tokens += tokens

    return "\n".join(lines)
