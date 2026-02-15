"""Tests for the CLI interface."""

import json
import pytest
from pathlib import Path
from unittest.mock import patch

from claude_xray.cli import main, build_parser, _format_turn, _format_session_row
from claude_xray.parser import Turn
from claude_xray.finder import SessionInfo
from datetime import datetime


def _make_session(project_dir, session_id, messages):
    """Create a JSONL session with multiple user/assistant turns."""
    jsonl = project_dir / f"{session_id}.jsonl"
    lines = []
    for i, (role, text) in enumerate(messages):
        if role == "user":
            lines.append(json.dumps({
                "type": "user",
                "message": {"role": "user", "content": text},
                "timestamp": f"2026-01-15T10:{i:02d}:00Z",
            }))
        else:
            lines.append(json.dumps({
                "type": "assistant",
                "message": {
                    "role": "assistant",
                    "content": [{"type": "text", "text": text}],
                },
                "requestId": f"req_{i:03d}",
                "timestamp": f"2026-01-15T10:{i:02d}:01Z",
            }))
    jsonl.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return jsonl


class TestFormatting:
    def test_format_turn_user(self):
        t = Turn(role="user", text="hello", timestamp="2026-01-15T10:00:00Z")
        output = _format_turn(t)
        assert "You" in output
        assert "hello" in output

    def test_format_turn_assistant(self):
        t = Turn(role="assistant", text="world", timestamp="2026-01-15T10:00:01Z")
        output = _format_turn(t)
        assert "Claude" in output
        assert "world" in output

    def test_format_session_row(self):
        info = SessionInfo(
            session_id="abc-123-def-456",
            project_dir="C--Project",
            path=Path("."),
            size_bytes=2048,
            modified=datetime(2026, 1, 15, 10, 0),
            first_user_message="What is Python?",
        )
        row = _format_session_row(info)
        assert "abc-123-def-" in row
        assert "2026-01-15" in row
        assert "2.0 KB" in row
        assert "What is Python?" in row


class TestCLIList:
    def test_list_sessions(self, tmp_path, capsys):
        proj = tmp_path / "C--Project"
        proj.mkdir()
        _make_session(proj, "session-001", [("user", "Hello")])

        with patch("claude_xray.cli.discover_sessions") as mock:
            mock.return_value = [SessionInfo(
                session_id="session-001",
                project_dir="C--Project",
                path=proj / "session-001.jsonl",
                size_bytes=1024,
                modified=datetime(2026, 1, 15, 10, 0),
                first_user_message="Hello",
            )]
            ret = main(["list"])

        assert ret == 0
        output = capsys.readouterr().out
        assert "session-001" in output

    def test_list_empty(self, capsys):
        with patch("claude_xray.cli.discover_sessions", return_value=[]):
            ret = main(["list"])
        assert ret == 1
        assert "No Claude Code sessions" in capsys.readouterr().out


class TestCLIRead:
    def test_read_session(self, tmp_path, capsys):
        proj = tmp_path / "C--Project"
        proj.mkdir()
        _make_session(proj, "test-session", [
            ("user", "What is Python?"),
            ("assistant", "A programming language."),
        ])

        info = SessionInfo(
            session_id="test-session",
            project_dir="C--Project",
            path=proj / "test-session.jsonl",
            size_bytes=512,
            modified=datetime(2026, 1, 15),
            first_user_message="What is Python?",
        )

        with patch("claude_xray.cli.find_session", return_value=info):
            ret = main(["read", "test-session"])

        assert ret == 0
        output = capsys.readouterr().out
        assert "What is Python?" in output
        assert "programming language" in output

    def test_read_not_found(self, capsys):
        with patch("claude_xray.cli.find_session", return_value=None):
            ret = main(["read", "nonexistent"])
        assert ret == 1

    def test_read_ambiguous(self, capsys):
        with patch("claude_xray.cli.find_session", side_effect=ValueError("Ambiguous")):
            ret = main(["read", "ambig"])
        assert ret == 1


class TestCLISearch:
    def test_search_found(self, tmp_path, capsys):
        proj = tmp_path / "C--Project"
        proj.mkdir()
        _make_session(proj, "search-session", [
            ("user", "Tell me about Kerberos"),
            ("assistant", "Kerberos is an authentication protocol."),
        ])

        info = SessionInfo(
            session_id="search-session",
            project_dir="C--Project",
            path=proj / "search-session.jsonl",
            size_bytes=512,
            modified=datetime(2026, 1, 15),
            first_user_message="Tell me about Kerberos",
        )

        with patch("claude_xray.cli.discover_sessions", return_value=[info]):
            ret = main(["search", "Kerberos"])

        assert ret == 0
        output = capsys.readouterr().out
        assert "Kerberos" in output

    def test_search_not_found(self, tmp_path, capsys):
        proj = tmp_path / "C--Project"
        proj.mkdir()
        _make_session(proj, "empty-session", [("user", "Hello")])

        info = SessionInfo(
            session_id="empty-session",
            project_dir="C--Project",
            path=proj / "empty-session.jsonl",
            size_bytes=256,
            modified=datetime(2026, 1, 15),
            first_user_message="Hello",
        )

        with patch("claude_xray.cli.discover_sessions", return_value=[info]):
            ret = main(["search", "XYZZY_NOTHING"])

        assert ret == 1


class TestCLIGeneral:
    def test_no_command_shows_help(self, capsys):
        ret = main([])
        assert ret == 0
        output = capsys.readouterr().out
        assert "claude-xray" in output

    def test_version(self, capsys):
        with pytest.raises(SystemExit) as exc_info:
            main(["--version"])
        assert exc_info.value.code == 0

    def test_parser_has_all_commands(self):
        parser = build_parser()
        # Verify subcommands exist by checking help text
        help_text = parser.format_help()
        assert "list" in help_text
        assert "read" in help_text
        assert "search" in help_text
