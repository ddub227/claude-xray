"""Tests for the JSONL transcript parser."""

import json
import pytest
from pathlib import Path

from claude_xray.parser import (
    Turn,
    Transcript,
    parse_transcript,
    _extract_user_text,
    _extract_assistant_text,
    _truncate,
)


# -- Helpers ---------------------------------------------------------------

def _user_line(text, ts="2026-01-15T10:00:00Z"):
    return json.dumps({
        "type": "user",
        "message": {"role": "user", "content": text},
        "timestamp": ts,
    })


def _assistant_line(text, req_id="req_001", ts="2026-01-15T10:00:01Z"):
    return json.dumps({
        "type": "assistant",
        "message": {
            "role": "assistant",
            "content": [{"type": "text", "text": text}],
        },
        "requestId": req_id,
        "timestamp": ts,
    })


def _thinking_line(req_id="req_001"):
    return json.dumps({
        "type": "assistant",
        "message": {
            "role": "assistant",
            "content": [{"type": "thinking", "thinking": "internal thought"}],
        },
        "requestId": req_id,
    })


def _tool_use_line(req_id="req_001"):
    return json.dumps({
        "type": "assistant",
        "message": {
            "role": "assistant",
            "content": [{"type": "tool_use", "id": "t_1", "name": "Read", "input": {}}],
        },
        "requestId": req_id,
    })


def _tool_result_line():
    return json.dumps({
        "type": "user",
        "message": {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": "t_1", "content": "data"}],
        },
    })


def _progress_line():
    return json.dumps({"type": "progress", "data": "chunk"})


def _snapshot_line():
    return json.dumps({"type": "file-history-snapshot", "snapshot": {}})


def _write(path, lines):
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# -- Turn tests ------------------------------------------------------------

class TestTurn:
    def test_str_user(self):
        t = Turn(role="user", text="hello")
        assert str(t) == "[You] hello"

    def test_str_assistant(self):
        t = Turn(role="assistant", text="hi there")
        assert str(t) == "[Claude] hi there"


# -- Transcript tests ------------------------------------------------------

class TestTranscript:
    def test_counts(self):
        t = Transcript(session_id="test", turns=[
            Turn(role="user", text="q1"),
            Turn(role="assistant", text="a1"),
            Turn(role="user", text="q2"),
            Turn(role="assistant", text="a2"),
        ])
        assert t.turn_count == 4
        assert len(t.user_turns) == 2
        assert len(t.assistant_turns) == 2

    def test_last(self):
        t = Transcript(session_id="test", turns=[
            Turn(role="user", text=f"msg{i}") for i in range(10)
        ])
        assert len(t.last(3)) == 3
        assert t.last(3)[-1].text == "msg9"

    def test_first(self):
        t = Transcript(session_id="test", turns=[
            Turn(role="user", text=f"msg{i}") for i in range(10)
        ])
        assert len(t.first(2)) == 2
        assert t.first(2)[0].text == "msg0"

    def test_search_found(self):
        t = Transcript(session_id="test", turns=[
            Turn(role="user", text="hello"),
            Turn(role="assistant", text="world"),
            Turn(role="user", text="find this needle here"),
            Turn(role="assistant", text="found it"),
            Turn(role="user", text="great"),
        ])
        results = t.search("needle", context=1)
        assert len(results) == 3
        assert "needle" in results[1].text

    def test_search_not_found(self):
        t = Transcript(session_id="test", turns=[
            Turn(role="user", text="hello"),
        ])
        assert t.search("nonexistent") == []

    def test_search_case_insensitive(self):
        t = Transcript(session_id="test", turns=[
            Turn(role="user", text="Hello World"),
        ])
        assert len(t.search("hello world")) == 1


# -- Extraction tests ------------------------------------------------------

class TestExtractUserText:
    def test_string_content(self):
        obj = {"message": {"content": "Hello"}}
        assert _extract_user_text(obj) == "Hello"

    def test_whitespace_only(self):
        obj = {"message": {"content": "   "}}
        assert _extract_user_text(obj) is None

    def test_list_with_text(self):
        obj = {"message": {"content": [{"type": "text", "text": "Hi"}]}}
        assert _extract_user_text(obj) == "Hi"

    def test_list_with_tool_result_only(self):
        obj = {"message": {"content": [{"type": "tool_result", "content": "x"}]}}
        assert _extract_user_text(obj) is None

    def test_empty(self):
        assert _extract_user_text({}) is None
        assert _extract_user_text({"message": {}}) is None


class TestExtractAssistantText:
    def test_text_block(self):
        obj = {"message": {"content": [{"type": "text", "text": "Response"}]}}
        assert _extract_assistant_text(obj) == "Response"

    def test_thinking_only(self):
        obj = {"message": {"content": [{"type": "thinking", "thinking": "hmm"}]}}
        assert _extract_assistant_text(obj) is None

    def test_tool_use_only(self):
        obj = {"message": {"content": [{"type": "tool_use", "name": "X"}]}}
        assert _extract_assistant_text(obj) is None

    def test_mixed(self):
        obj = {"message": {"content": [
            {"type": "thinking", "thinking": "hmm"},
            {"type": "text", "text": "Visible"},
            {"type": "tool_use", "name": "X"},
        ]}}
        assert _extract_assistant_text(obj) == "Visible"

    def test_non_list(self):
        obj = {"message": {"content": "plain"}}
        assert _extract_assistant_text(obj) is None


# -- Truncate tests --------------------------------------------------------

class TestTruncate:
    def test_short_text(self):
        assert _truncate("hello", 100) == "hello"

    def test_exact_limit(self):
        assert _truncate("hello", 5) == "hello"

    def test_over_limit(self):
        result = _truncate("hello world", 8)
        assert len(result) == 8
        assert result.endswith("...")


# -- Parse transcript tests ------------------------------------------------

class TestParseTranscript:
    def test_basic_conversation(self, tmp_path):
        f = tmp_path / "session.jsonl"
        _write(f, [
            _user_line("What is Python?"),
            _assistant_line("A programming language."),
        ])
        t = parse_transcript(f)
        assert t.session_id == "session"
        assert t.turn_count == 2
        assert t.turns[0].role == "user"
        assert t.turns[0].text == "What is Python?"
        assert t.turns[1].role == "assistant"

    def test_filters_noise(self, tmp_path):
        f = tmp_path / "session.jsonl"
        _write(f, [
            _snapshot_line(),
            _user_line("Hello"),
            _thinking_line(),
            _tool_use_line(),
            _tool_result_line(),
            _assistant_line("Hi"),
            _progress_line(),
        ])
        t = parse_transcript(f)
        assert t.turn_count == 2

    def test_deduplicates_streaming(self, tmp_path):
        f = tmp_path / "session.jsonl"
        _write(f, [
            _user_line("Q"),
            _assistant_line("Partial", "req_A"),
            _assistant_line("Partial with more text", "req_A"),
        ])
        t = parse_transcript(f)
        assert t.turn_count == 2
        assert t.turns[1].text == "Partial with more text"

    def test_truncates_long_messages(self, tmp_path):
        f = tmp_path / "session.jsonl"
        _write(f, [_user_line("A" * 5000)])
        t = parse_transcript(f, max_text_len=100)
        assert len(t.turns[0].text) == 100
        assert t.turns[0].text.endswith("...")

    def test_handles_malformed_json(self, tmp_path):
        f = tmp_path / "session.jsonl"
        _write(f, [
            "not valid json",
            _user_line("Good line"),
            "",
        ])
        t = parse_transcript(f)
        assert t.turn_count == 1
        assert t.parse_errors == 1

    def test_missing_file(self, tmp_path):
        t = parse_transcript(tmp_path / "nonexistent.jsonl")
        assert t.turn_count == 0

    def test_total_lines_counted(self, tmp_path):
        f = tmp_path / "session.jsonl"
        _write(f, [
            _snapshot_line(),
            _user_line("Hello"),
            _progress_line(),
            _assistant_line("Hi"),
        ])
        t = parse_transcript(f)
        assert t.total_lines == 4
