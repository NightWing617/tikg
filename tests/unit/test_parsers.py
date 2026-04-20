"""
tests/unit/test_parsers.py — Parser, format detector, and deduplication tests.
"""
from __future__ import annotations

import json
import os
import pytest
from pathlib import Path
from datetime import datetime

os.environ.setdefault("TIKG_ENV", "test")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")

FIXTURES = Path(__file__).parent.parent / "fixtures" / "conversations"


# ─── Format detector ─────────────────────────────────────────────────────────

class TestFormatDetector:
    def test_detect_claude(self):
        from tools.io.format_detector import detect_format
        data = {"chat_messages": [{"uuid": "1", "text": "hello", "sender": "human"}]}
        fmt, confidence = detect_format(data)
        assert fmt == "claude"
        assert confidence > 0.8

    def test_detect_chatgpt(self):
        from tools.io.format_detector import detect_format
        data = {
            "mapping": {
                "root": {"id": "root", "parent": None, "children": [], "message": None}
            }
        }
        fmt, confidence = detect_format(data)
        assert fmt == "chatgpt"
        assert confidence > 0.8

    def test_detect_unknown(self):
        from tools.io.format_detector import detect_format
        fmt, confidence = detect_format({"random_key": "random_value"})
        assert fmt == "unknown"

    def test_detect_list_of_claude(self):
        from tools.io.format_detector import detect_format
        data = [{"chat_messages": []}]
        fmt, confidence = detect_format(data)
        assert fmt == "claude"


# ─── Claude parser ────────────────────────────────────────────────────────────

class TestClaudeParser:
    def _make_claude_raw(self) -> dict:
        """Build a minimal raw Claude export dict."""
        return {
            "uuid": "test-uuid-001",
            "name": "Test Conversation",
            "created_at": "2025-01-15T09:00:00.000Z",
            "updated_at": "2025-01-15T09:30:00.000Z",
            "chat_messages": [
                {
                    "uuid": "msg-001",
                    "text": "What is RAG and how does it work for knowledge retrieval?",
                    "sender": "human",
                    "created_at": "2025-01-15T09:00:00.000Z",
                    "files": [],
                },
                {
                    "uuid": "msg-002",
                    "text": "RAG (Retrieval-Augmented Generation) combines vector search with LLM generation. You embed a query, retrieve relevant documents, then pass them to the LLM as context.",
                    "sender": "assistant",
                    "created_at": "2025-01-15T09:05:00.000Z",
                    "files": [],
                },
            ],
        }

    def test_parse_single_conversation(self):
        from ingestion.parsers.claude_parser import parse_claude_export
        raw = self._make_claude_raw()
        conversations = parse_claude_export(raw)
        assert len(conversations) >= 1
        conv = conversations[0]
        assert conv.conversation_id.startswith("CONV_")
        assert conv.source_platform == "claude"
        assert len(conv.messages) == 2

    def test_parse_message_roles(self):
        from ingestion.parsers.claude_parser import parse_claude_export
        raw = self._make_claude_raw()
        conversations = parse_claude_export(raw)
        messages = conversations[0].messages
        assert messages[0].role.value == "human"
        assert messages[1].role.value == "assistant"

    def test_content_hash_deterministic(self):
        from ingestion.parsers.claude_parser import parse_claude_export
        raw = self._make_claude_raw()
        convs1 = parse_claude_export(raw)
        convs2 = parse_claude_export(raw)
        assert convs1[0].content_hash == convs2[0].content_hash

    def test_parse_list_of_conversations(self):
        from ingestion.parsers.claude_parser import parse_claude_export
        raw_list = [self._make_claude_raw(), self._make_claude_raw()]
        # Second one needs different uuid to avoid same content_hash dedup
        raw_list[1]["uuid"] = "test-uuid-002"
        raw_list[1]["name"] = "Second Conversation"
        conversations = parse_claude_export(raw_list)
        assert len(conversations) >= 1


# ─── ChatGPT parser ───────────────────────────────────────────────────────────

class TestChatGPTParser:
    def _make_chatgpt_raw(self) -> dict:
        return {
            "id": "chatcmpl-test",
            "title": "Test Conversation",
            "create_time": 1709654400.0,
            "update_time": 1709658000.0,
            "mapping": {
                "root": {
                    "id": "root",
                    "parent": None,
                    "children": ["msg1"],
                    "message": None,
                },
                "msg1": {
                    "id": "msg1",
                    "parent": "root",
                    "children": ["msg2"],
                    "message": {
                        "id": "msg1",
                        "author": {"role": "user"},
                        "content": {"content_type": "text", "parts": ["Hello, how does RAG work?"]},
                        "create_time": 1709654400.0,
                    },
                },
                "msg2": {
                    "id": "msg2",
                    "parent": "msg1",
                    "children": [],
                    "message": {
                        "id": "msg2",
                        "author": {"role": "assistant"},
                        "content": {"content_type": "text", "parts": ["RAG retrieves documents and passes them to the LLM as context."]},
                        "create_time": 1709654410.0,
                    },
                },
            },
        }

    def test_parse_basic(self):
        from ingestion.parsers.chatgpt_parser import parse_chatgpt_export
        raw = self._make_chatgpt_raw()
        conversations = parse_chatgpt_export(raw)
        assert len(conversations) >= 1
        assert len(conversations[0].messages) == 2

    def test_parse_message_roles(self):
        from ingestion.parsers.chatgpt_parser import parse_chatgpt_export
        raw = self._make_chatgpt_raw()
        conversations = parse_chatgpt_export(raw)
        messages = conversations[0].messages
        assert messages[0].role.value == "human"
        assert messages[1].role.value == "assistant"

    def test_parse_message_content(self):
        from ingestion.parsers.chatgpt_parser import parse_chatgpt_export
        raw = self._make_chatgpt_raw()
        conversations = parse_chatgpt_export(raw)
        assert "RAG" in conversations[0].messages[0].content or "Hello" in conversations[0].messages[0].content
