"""Tests for session discovery."""

import json
import os
import pytest
from pathlib import Path

from claude_xray.finder import (
    SessionInfo,
    discover_sessions,
    find_session,
    _read_first_user_message,
)


def _make_session(project_dir, session_id, user_msg="Hello"):
    """Create a minimal JSONL session file."""
    jsonl = project_dir / f"{session_id}.jsonl"
    line = json.dumps({
        "type": "user",
        "message": {"role": "user", "content": user_msg},
        "timestamp": "2026-01-15T10:00:00Z",
    })
    jsonl.write_text(line + "\n", encoding="utf-8")
    return jsonl


class TestSessionInfo:
    def test_size_human_bytes(self):
        info = SessionInfo("id", "proj", Path("."), 500, __import__("datetime").datetime.now())
        assert info.size_human == "500 B"

    def test_size_human_kb(self):
        info = SessionInfo("id", "proj", Path("."), 2048, __import__("datetime").datetime.now())
        assert info.size_human == "2.0 KB"

    def test_size_human_mb(self):
        info = SessionInfo("id", "proj", Path("."), 3 * 1024 * 1024, __import__("datetime").datetime.now())
        assert info.size_human == "3.0 MB"


class TestDiscoverSessions:
    def test_finds_sessions(self, tmp_path):
        proj = tmp_path / "C--Project"
        proj.mkdir()
        _make_session(proj, "session-aaa", "First message")
        _make_session(proj, "session-bbb", "Second message")

        sessions = discover_sessions(projects_dir=tmp_path)
        assert len(sessions) == 2

    def test_skips_subagents(self, tmp_path):
        proj = tmp_path / "C--Project"
        proj.mkdir()
        _make_session(proj, "session-main", "Main session")

        # Subagent files live inside a subdirectory that contains
        # "subagent" in the path -- discover_sessions only looks at
        # direct children of project dirs, so subagent files in nested
        # dirs are naturally excluded. But also test that a JSONL file
        # with "subagent" in the path at the project level is skipped.
        subagent_file = proj / "subagents-agent-abc123.jsonl"
        subagent_file.write_text("{}\n", encoding="utf-8")

        sessions = discover_sessions(projects_dir=tmp_path)
        # Only the main session, not the subagent file
        assert len(sessions) == 1
        assert sessions[0].session_id == "session-main"

    def test_sorted_newest_first(self, tmp_path):
        proj = tmp_path / "C--Project"
        proj.mkdir()
        f1 = _make_session(proj, "older", "Old")
        f2 = _make_session(proj, "newer", "New")

        # Make "older" actually older by backdating
        import time
        old_time = time.time() - 3600
        os.utime(f1, (old_time, old_time))

        sessions = discover_sessions(projects_dir=tmp_path)
        assert sessions[0].session_id == "newer"

    def test_limit(self, tmp_path):
        proj = tmp_path / "C--Project"
        proj.mkdir()
        for i in range(5):
            _make_session(proj, f"session-{i:03d}", f"Message {i}")

        sessions = discover_sessions(projects_dir=tmp_path, limit=2)
        assert len(sessions) == 2

    def test_empty_directory(self, tmp_path):
        sessions = discover_sessions(projects_dir=tmp_path)
        assert sessions == []

    def test_nonexistent_directory(self, tmp_path):
        sessions = discover_sessions(projects_dir=tmp_path / "nope")
        assert sessions == []

    def test_reads_first_user_message(self, tmp_path):
        proj = tmp_path / "C--Project"
        proj.mkdir()
        _make_session(proj, "session-xyz", "What is Python?")

        sessions = discover_sessions(projects_dir=tmp_path)
        assert sessions[0].first_user_message == "What is Python?"

    def test_env_var_override(self, tmp_path, monkeypatch):
        proj = tmp_path / "C--Project"
        proj.mkdir()
        _make_session(proj, "env-test", "Via env var")

        monkeypatch.setenv("CLAUDE_PROJECTS_DIR", str(tmp_path))
        from claude_xray.finder import get_projects_dir
        assert get_projects_dir() == tmp_path


class TestFindSession:
    def test_exact_match(self, tmp_path):
        proj = tmp_path / "C--Project"
        proj.mkdir()
        _make_session(proj, "abc-123-def", "Hello")

        info = find_session("abc-123-def", projects_dir=tmp_path)
        assert info is not None
        assert info.session_id == "abc-123-def"

    def test_partial_match(self, tmp_path):
        proj = tmp_path / "C--Project"
        proj.mkdir()
        _make_session(proj, "abc-123-def-456", "Hello")

        info = find_session("abc-123", projects_dir=tmp_path)
        assert info is not None
        assert info.session_id == "abc-123-def-456"

    def test_not_found(self, tmp_path):
        proj = tmp_path / "C--Project"
        proj.mkdir()

        info = find_session("nonexistent", projects_dir=tmp_path)
        assert info is None

    def test_ambiguous_raises(self, tmp_path):
        proj = tmp_path / "C--Project"
        proj.mkdir()
        _make_session(proj, "session-aaa-111", "One")
        _make_session(proj, "session-aaa-222", "Two")

        with pytest.raises(ValueError, match="Ambiguous"):
            find_session("session-aaa", projects_dir=tmp_path)

    def test_across_projects(self, tmp_path):
        proj1 = tmp_path / "C--ProjectA"
        proj1.mkdir()
        proj2 = tmp_path / "C--ProjectB"
        proj2.mkdir()
        _make_session(proj2, "unique-session", "Found me")

        info = find_session("unique-session", projects_dir=tmp_path)
        assert info is not None


class TestReadFirstUserMessage:
    def test_reads_string_content(self, tmp_path):
        f = tmp_path / "test.jsonl"
        line = json.dumps({
            "type": "user",
            "message": {"role": "user", "content": "Hello world"},
        })
        f.write_text(line + "\n", encoding="utf-8")
        assert _read_first_user_message(f) == "Hello world"

    def test_skips_non_user(self, tmp_path):
        f = tmp_path / "test.jsonl"
        lines = [
            json.dumps({"type": "file-history-snapshot", "snapshot": {}}),
            json.dumps({
                "type": "user",
                "message": {"role": "user", "content": "Found me"},
            }),
        ]
        f.write_text("\n".join(lines) + "\n", encoding="utf-8")
        assert _read_first_user_message(f) == "Found me"

    def test_truncates_long_message(self, tmp_path):
        f = tmp_path / "test.jsonl"
        line = json.dumps({
            "type": "user",
            "message": {"role": "user", "content": "A" * 200},
        })
        f.write_text(line + "\n", encoding="utf-8")
        assert len(_read_first_user_message(f)) == 120

    def test_missing_file(self, tmp_path):
        assert _read_first_user_message(tmp_path / "nope.jsonl") == ""
