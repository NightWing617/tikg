"""
tools/ai/llm_caller.py — Universal LLM invocation with retry and token tracking.

Routing logic:
  - Model starts with "claude-"  → Anthropic API (with prompt caching + retry)
  - Any other model name         → Ollama /api/chat endpoint (local, free)

Set PRIMARY_LLM_MODEL=gemma4:26b in .env to use Gemma 4 via Ollama for all
non-embedding LLM tasks. ANTHROPIC_API_KEY is then only needed for cloud fallback.
"""
from __future__ import annotations

import logging
import os
import sqlite3
import time
from typing import Optional
from uuid import uuid4

import anthropic
import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from core.models import TokenCost
from core.constants import LLM_COSTS_PER_1K

logger = logging.getLogger(__name__)

_client: Optional[anthropic.AsyncAnthropic] = None


def _get_client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY", ""))
    return _client


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, anthropic.APIStatusError):
        return exc.status_code in (429, 529, 500, 503)
    return isinstance(exc, (anthropic.APIConnectionError, anthropic.APITimeoutError))


def _is_ollama_model(model: str) -> bool:
    """Return True if the model should be routed through Ollama (not Anthropic)."""
    return not model.startswith("claude-")


async def call_llm(
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.1,
    max_tokens: int = 2000,
    use_cache: bool = True,
    db_path: Optional[str] = None,
    agent_type: str = "unknown",
    task_id: Optional[str] = None,
    run_id: Optional[str] = None,
) -> tuple[str, TokenCost]:
    """
    Call an LLM with retry and token tracking. Routes to Ollama or Anthropic
    based on the model name. Returns (response_text, TokenCost).
    """
    if _is_ollama_model(model):
        return await _call_ollama(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            db_path=db_path,
            agent_type=agent_type,
            task_id=task_id,
            run_id=run_id,
        )
    return await _call_anthropic(
        model=model,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=temperature,
        max_tokens=max_tokens,
        use_cache=use_cache,
        db_path=db_path,
        agent_type=agent_type,
        task_id=task_id,
        run_id=run_id,
    )


async def _call_anthropic(
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
    use_cache: bool,
    db_path: Optional[str],
    agent_type: str,
    task_id: Optional[str],
    run_id: Optional[str],
) -> tuple[str, TokenCost]:
    """Anthropic API call with exponential backoff and prompt-cache support."""
    client = _get_client()
    started_at = time.time()

    system_block: list[dict] = [{"type": "text", "text": system_prompt}]
    if use_cache and os.getenv("ENABLE_PROMPT_CACHING", "true").lower() == "true":
        system_block[0]["cache_control"] = {"type": "ephemeral"}

    @retry(
        retry=retry_if_exception(_is_retryable),
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=2, min=2, max=30),
        reraise=True,
    )
    async def _call() -> anthropic.types.Message:
        return await client.messages.create(
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system_block,
            messages=[{"role": "user", "content": user_prompt}],
        )

    msg = await _call()

    content = "".join(
        block.text for block in msg.content if hasattr(block, "text")
    )

    cost = _compute_cost(model, msg.usage)
    duration_ms = int((time.time() - started_at) * 1000)

    if db_path:
        _log_to_db(db_path, agent_type, task_id, run_id, model, msg.usage, cost, duration_ms)

    logger.debug(
        "LLM call [%s] in=%d out=%d cache_read=%d cost=$%.4f",
        model,
        msg.usage.input_tokens,
        msg.usage.output_tokens,
        getattr(msg.usage, "cache_read_input_tokens", 0),
        cost.estimated_usd,
    )

    return content, cost


async def _call_ollama(
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
    db_path: Optional[str],
    agent_type: str,
    task_id: Optional[str],
    run_id: Optional[str],
) -> tuple[str, TokenCost]:
    """Ollama /api/chat call. No API cost — tokens tracked for logging only."""
    ollama_host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    started_at = time.time()

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
        "options": {
            "temperature": temperature,
            "num_predict": max_tokens,
        },
    }

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(f"{ollama_host}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()
    except httpx.ConnectError as e:
        raise ConnectionError(
            f"Ollama not reachable at {ollama_host}. "
            f"Start Ollama with: ollama serve\n{e}"
        ) from e
    except httpx.HTTPStatusError as e:
        raise RuntimeError(f"Ollama API error {e.response.status_code}: {e.response.text}") from e

    content = data.get("message", {}).get("content", "")
    input_tokens = data.get("prompt_eval_count", 0)
    output_tokens = data.get("eval_count", 0)
    duration_ms = int((time.time() - started_at) * 1000)

    cost = TokenCost(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=0,
        cache_write_tokens=0,
        estimated_usd=0.0,  # local — no API cost
    )

    if db_path:
        _log_ollama_to_db(db_path, agent_type, task_id, run_id, model, cost, duration_ms)

    logger.debug(
        "Ollama call [%s] in=%d out=%d duration=%dms",
        model, input_tokens, output_tokens, duration_ms,
    )

    return content, cost


def _compute_cost(model: str, usage: anthropic.types.Usage) -> TokenCost:
    rates = LLM_COSTS_PER_1K.get(model, {"input": 0.003, "output": 0.015})
    cache_read = getattr(usage, "cache_read_input_tokens", 0)
    cache_write = getattr(usage, "cache_creation_input_tokens", 0)
    usd = (
        (usage.input_tokens / 1000) * rates["input"]
        + (usage.output_tokens / 1000) * rates["output"]
        + (cache_read / 1000) * rates["input"] * 0.1   # cache read discount
    )
    return TokenCost(
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cache_read_tokens=cache_read,
        cache_write_tokens=cache_write,
        estimated_usd=round(usd, 6),
    )


def _log_to_db(
    db_path: str,
    agent_type: str,
    task_id: Optional[str],
    run_id: Optional[str],
    model: str,
    usage: anthropic.types.Usage,
    cost: TokenCost,
    duration_ms: int,
) -> None:
    try:
        conn = sqlite3.connect(db_path)
        conn.execute(
            """INSERT INTO agent_logs
               (log_id, task_id, run_id, agent_type, status, model_used,
                input_tokens, output_tokens, cache_read_tokens, cache_write_tokens,
                estimated_cost_usd, duration_ms)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                f"LOG_{uuid4().hex[:8]}",
                task_id, run_id, agent_type, "success", model,
                usage.input_tokens, usage.output_tokens,
                getattr(usage, "cache_read_input_tokens", 0),
                getattr(usage, "cache_creation_input_tokens", 0),
                cost.estimated_usd, duration_ms,
            ),
        )
        conn.commit()
        conn.close()
    except Exception as e:
        logger.debug("Failed to log LLM call to DB: %s", e)


def _log_ollama_to_db(
    db_path: str,
    agent_type: str,
    task_id: Optional[str],
    run_id: Optional[str],
    model: str,
    cost: TokenCost,
    duration_ms: int,
) -> None:
    try:
        conn = sqlite3.connect(db_path)
        conn.execute(
            """INSERT INTO agent_logs
               (log_id, task_id, run_id, agent_type, status, model_used,
                input_tokens, output_tokens, cache_read_tokens, cache_write_tokens,
                estimated_cost_usd, duration_ms)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                f"LOG_{uuid4().hex[:8]}",
                task_id, run_id, agent_type, "success", model,
                cost.input_tokens, cost.output_tokens, 0, 0,
                0.0, duration_ms,
            ),
        )
        conn.commit()
        conn.close()
    except Exception as e:
        logger.debug("Failed to log Ollama call to DB: %s", e)
