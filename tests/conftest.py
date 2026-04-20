"""
tests/conftest.py — Shared pytest fixtures for TIKG test suite.
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Generator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Force test environment before any other imports
os.environ.setdefault("TIKG_ENV", "test")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key-not-real")
os.environ.setdefault("DB_PATH", ":memory:")

FIXTURES_DIR = Path(__file__).parent / "fixtures"


# ─── Database fixtures ────────────────────────────────────────────────────────

@pytest.fixture
def test_db(tmp_path) -> Generator[str, None, None]:
    """SQLite DB with full schema applied. Torn down after each test."""
    db_path = str(tmp_path / "test_tikg.db")
    from storage.db import init_db
    init_db(db_path)
    yield db_path


@pytest.fixture
def populated_test_db(test_db) -> str:
    """test_db with 10 fixture fragments + basic embeddings pre-inserted."""
    import hashlib
    from core.models import DataClass, FragmentType

    fragments = [
        {
            "fragment_id": f"KF_{hashlib.sha256(f'frag{i}'.encode()).hexdigest()[:30]}",
            "temp_id": f"RAW_{i:04d}",
            "block_id": f"CONV_fixture_block_{i:03d}",
            "conversation_id": "CONV_fixture_technical_01",
            "source_platform": "claude",
            "schema_version": "1.1",
            "content": f"Test fragment content number {i}. This is sufficiently long to meet the minimum content length requirement for fragments in the TIKG system. Fragment discusses topic {i % 3}.",
            "summary": f"Test fragment {i} summary",
            "fragment_type": ["CONCEPT", "INSIGHT", "ALGORITHM", "STRATEGY"][i % 4],
            "domain": json.dumps(["AI Engineering"]),
            "project": json.dumps(["TIKG"]),
            "tags": json.dumps(["test", f"tag_{i}"]),
            "data_class": "PUBLIC" if i % 3 != 2 else "PERSONAL",
            "confidence": 0.85,
            "occurred_at": f"2025-0{(i % 9) + 1}-15T10:00:00",
            "ingested_at": datetime.utcnow().isoformat(),
            "is_embedded": 0,
            "is_deleted": 0,
            "needs_reindex": 0,
            "embedding_model": "",
            "source_messages": json.dumps([0, 1]),
            "temporal_year": 2025,
            "temporal_month": (i % 9) + 1,
            "temporal_week": 3,
            "temporal_day_of_year": 15,
            "extraction_model": "claude-sonnet-4-20250514",
            "extraction_prompt_version": "v1.0",
        }
        for i in range(10)
    ]

    with sqlite3.connect(test_db) as conn:
        for f in fragments:
            conn.execute(
                """INSERT OR IGNORE INTO fragments (
                    fragment_id, temp_id, block_id, conversation_id, source_platform,
                    schema_version, content, summary, fragment_type,
                    domain, project, tags, data_class, confidence,
                    occurred_at, ingested_at, is_embedded, is_deleted, needs_reindex,
                    embedding_model, source_messages,
                    temporal_year, temporal_month, temporal_week, temporal_day_of_year,
                    extraction_model, extraction_prompt_version
                ) VALUES (
                    :fragment_id, :temp_id, :block_id, :conversation_id, :source_platform,
                    :schema_version, :content, :summary, :fragment_type,
                    :domain, :project, :tags, :data_class, :confidence,
                    :occurred_at, :ingested_at, :is_embedded, :is_deleted, :needs_reindex,
                    :embedding_model, :source_messages,
                    :temporal_year, :temporal_month, :temporal_week, :temporal_day_of_year,
                    :extraction_model, :extraction_prompt_version
                )""",
                f,
            )
        conn.commit()

    return test_db


# ─── LLM response fixtures ────────────────────────────────────────────────────

@pytest.fixture
def fragmentation_response_standard() -> str:
    path = FIXTURES_DIR / "llm_responses" / "fragmentation" / "valid_response_standard.json"
    return path.read_text()


@pytest.fixture
def fragmentation_response_empty() -> str:
    return "[]"


@pytest.fixture
def fragmentation_response_invalid() -> str:
    return '{"broken json: this is not valid ['


@pytest.fixture
def synthesis_grounded_response() -> str:
    path = FIXTURES_DIR / "llm_responses" / "synthesis" / "grounded_response.txt"
    return path.read_text()


@pytest.fixture
def synthesis_ungrounded_response() -> str:
    path = FIXTURES_DIR / "llm_responses" / "synthesis" / "ungrounded_response.txt"
    return path.read_text()


# ─── Mock LLM caller ──────────────────────────────────────────────────────────

@pytest.fixture
def mock_llm_standard(fragmentation_response_standard):
    """Mock call_llm to return a valid fragmentation response."""
    from core.models import TokenCost
    with patch("tools.ai.llm_caller.call_llm") as mock:
        mock.return_value = (fragmentation_response_standard, TokenCost())
        yield mock


@pytest.fixture
def mock_llm_empty():
    """Mock call_llm to return an empty fragment list."""
    from core.models import TokenCost
    with patch("tools.ai.llm_caller.call_llm") as mock:
        mock.return_value = ("[]", TokenCost())
        yield mock


# ─── Conversation fixtures ────────────────────────────────────────────────────

@pytest.fixture
def fixture_conversation_technical() -> dict:
    path = FIXTURES_DIR / "conversations" / "fixture_01_technical.json"
    return json.loads(path.read_text())


@pytest.fixture
def fixture_conversation_clinical() -> dict:
    path = FIXTURES_DIR / "conversations" / "fixture_02_clinical.json"
    return json.loads(path.read_text())


@pytest.fixture
def fixture_conversation_trading() -> dict:
    path = FIXTURES_DIR / "conversations" / "fixture_03_trading.json"
    return json.loads(path.read_text())
