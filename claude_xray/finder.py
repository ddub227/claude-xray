"""Discover Claude Code session transcripts on disk.

Claude Code stores conversation transcripts as JSONL files under
``~/.claude/projects/<project-hash>/<session-id>.jsonl``. This module
locates those files and extracts basic metadata without parsing every
line, keeping session discovery fast even with hundreds of transcripts.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional


CLAUDE_PROJECTS_DIR = Path.home() / ".claude" / "projects"


@dataclass
class SessionInfo:
    """Lightweight metadata about a single session transcript."""

    session_id: str
    project_dir: str
    path: Path
    size_bytes: int
    modified: datetime
    first_user_message: str = ""

    @property
    def size_human(self) -> str:
        """Return a human-readable file size string."""
        if self.size_bytes < 1024:
            return f"{self.size_bytes} B"
        elif self.size_bytes < 1024 * 1024:
            return f"{self.size_bytes / 1024:.1f} KB"
        else:
            return f"{self.size_bytes / (1024 * 1024):.1f} MB"


def get_projects_dir() -> Path:
    """Return the Claude Code projects directory.

    Respects the ``CLAUDE_PROJECTS_DIR`` environment variable for
    overriding the default location (useful in tests or non-standard
    installations).
    """
    override = os.environ.get("CLAUDE_PROJECTS_DIR")
    if override:
        return Path(override)
    return CLAUDE_PROJECTS_DIR


def discover_sessions(
    projects_dir: Optional[Path] = None,
    limit: int = 0,
) -> List[SessionInfo]:
    """Find all session JSONL files across all projects.

    Args:
        projects_dir: Override the default ``~/.claude/projects`` path.
        limit: Maximum number of sessions to return (0 = unlimited).
            Sessions are sorted newest-first by modification time.

    Returns:
        A list of :class:`SessionInfo` objects sorted by modification
        time (most recent first).
    """
    root = projects_dir or get_projects_dir()
    if not root.exists():
        return []

    sessions: List[SessionInfo] = []

    for project_dir in root.iterdir():
        if not project_dir.is_dir():
            continue
        for jsonl_file in project_dir.iterdir():
            if not jsonl_file.suffix == ".jsonl":
                continue
            if not jsonl_file.is_file():
                continue
            # Skip subagent transcripts
            if "subagent" in jsonl_file.name:
                continue

            stat = jsonl_file.stat()
            info = SessionInfo(
                session_id=jsonl_file.stem,
                project_dir=project_dir.name,
                path=jsonl_file,
                size_bytes=stat.st_size,
                modified=datetime.fromtimestamp(stat.st_mtime),
            )

            # Read first user message for preview (fast: only reads
            # until the first user line is found, then stops)
            info.first_user_message = _read_first_user_message(jsonl_file)
            sessions.append(info)

    sessions.sort(key=lambda s: s.modified, reverse=True)

    if limit > 0:
        sessions = sessions[:limit]

    return sessions


def find_session(
    session_id: str,
    projects_dir: Optional[Path] = None,
) -> Optional[SessionInfo]:
    """Find a specific session by full or partial ID.

    Args:
        session_id: Full UUID or a unique prefix/substring.
        projects_dir: Override the default projects directory.

    Returns:
        A :class:`SessionInfo` if exactly one match is found, or
        ``None`` if no matches are found.

    Raises:
        ValueError: If the partial ID matches multiple sessions.
    """
    root = projects_dir or get_projects_dir()
    if not root.exists():
        return None

    # Try exact match first (fast path)
    for project_dir in root.iterdir():
        if not project_dir.is_dir():
            continue
        candidate = project_dir / f"{session_id}.jsonl"
        if candidate.exists():
            stat = candidate.stat()
            info = SessionInfo(
                session_id=candidate.stem,
                project_dir=project_dir.name,
                path=candidate,
                size_bytes=stat.st_size,
                modified=datetime.fromtimestamp(stat.st_mtime),
            )
            info.first_user_message = _read_first_user_message(candidate)
            return info

    # Partial match
    matches: List[SessionInfo] = []
    for project_dir in root.iterdir():
        if not project_dir.is_dir():
            continue
        for jsonl_file in project_dir.iterdir():
            if (
                jsonl_file.suffix == ".jsonl"
                and jsonl_file.is_file()
                and session_id in jsonl_file.stem
                and "subagent" not in jsonl_file.name
            ):
                stat = jsonl_file.stat()
                info = SessionInfo(
                    session_id=jsonl_file.stem,
                    project_dir=project_dir.name,
                    path=jsonl_file,
                    size_bytes=stat.st_size,
                    modified=datetime.fromtimestamp(stat.st_mtime),
                )
                info.first_user_message = _read_first_user_message(jsonl_file)
                matches.append(info)

    if len(matches) == 1:
        return matches[0]
    elif len(matches) > 1:
        ids = [m.session_id for m in matches]
        raise ValueError(
            f"Ambiguous session ID '{session_id}' matches {len(matches)} "
            f"sessions: {', '.join(ids[:5])}"
        )
    return None


def _read_first_user_message(path: Path) -> str:
    """Extract the first user message from a JSONL transcript.

    Reads line-by-line and stops as soon as the first user text is
    found, so this is fast even for large files.
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if obj.get("type") != "user":
                    continue
                content = obj.get("message", {}).get("content")
                if isinstance(content, str) and content.strip():
                    return content.strip()[:120]
                if isinstance(content, list):
                    for item in content:
                        if isinstance(item, dict) and item.get("type") == "text":
                            text = item.get("text", "").strip()
                            if text:
                                return text[:120]
    except OSError:
        pass
    return ""
