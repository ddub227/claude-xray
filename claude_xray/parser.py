"""Parse Claude Code JSONL transcripts into clean conversation turns.

Claude Code stores each session as a JSONL file where every line is a
JSON object representing a message, tool call, thinking block, progress
update, or file snapshot. This module extracts only the meaningful
conversation -- user prompts and assistant text responses -- filtering
out all internal noise.

Filtered out:
    - ``thinking`` blocks (internal chain-of-thought)
    - ``tool_use`` blocks (function calls)
    - ``tool_result`` entries (function return values)
    - ``progress`` entries (streaming chunks)
    - ``file-history-snapshot`` entries (file state tracking)

Kept:
    - User text messages (what the human typed)
    - Assistant text responses (what Claude said back)
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


DEFAULT_MAX_TEXT_LEN = 2000


@dataclass
class Turn:
    """A single conversation turn (one user message or assistant response)."""

    role: str
    text: str
    timestamp: str = ""

    def __str__(self) -> str:
        prefix = "You" if self.role == "user" else "Claude"
        return f"[{prefix}] {self.text}"


@dataclass
class Transcript:
    """A parsed conversation transcript with metadata."""

    session_id: str
    turns: List[Turn] = field(default_factory=list)
    total_lines: int = 0
    parse_errors: int = 0

    @property
    def turn_count(self) -> int:
        return len(self.turns)

    @property
    def user_turns(self) -> List[Turn]:
        return [t for t in self.turns if t.role == "user"]

    @property
    def assistant_turns(self) -> List[Turn]:
        return [t for t in self.turns if t.role == "assistant"]

    def last(self, n: int = 20) -> List[Turn]:
        """Return the last *n* turns."""
        return self.turns[-n:]

    def first(self, n: int = 3) -> List[Turn]:
        """Return the first *n* turns (usually the session plan)."""
        return self.turns[:n]

    def search(self, query: str, context: int = 5) -> List[Turn]:
        """Find turns containing *query* and return surrounding context.

        Args:
            query: Case-insensitive text to search for.
            context: Number of turns to include before and after each
                match.

        Returns:
            A list of turns surrounding the first match, or an empty
            list if no match is found.
        """
        query_lower = query.lower()
        for i, turn in enumerate(self.turns):
            if query_lower in turn.text.lower():
                start = max(0, i - context)
                end = min(len(self.turns), i + context + 1)
                return self.turns[start:end]
        return []


def parse_transcript(
    path: Path,
    max_text_len: int = DEFAULT_MAX_TEXT_LEN,
) -> Transcript:
    """Parse a JSONL transcript file into a :class:`Transcript`.

    Args:
        path: Path to the ``.jsonl`` file.
        max_text_len: Maximum character length for individual messages.
            Longer messages are truncated with an ellipsis.

    Returns:
        A :class:`Transcript` containing only user prompts and
        assistant text responses.
    """
    session_id = path.stem
    transcript = Transcript(session_id=session_id)
    seen_request_ids: set[str] = set()

    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                transcript.total_lines += 1
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    transcript.parse_errors += 1
                    continue

                msg_type = obj.get("type")

                if msg_type == "user":
                    text = _extract_user_text(obj)
                    if text:
                        truncated = _truncate(text, max_text_len)
                        transcript.turns.append(Turn(
                            role="user",
                            text=truncated,
                            timestamp=obj.get("timestamp", ""),
                        ))

                elif msg_type == "assistant":
                    text = _extract_assistant_text(obj)
                    if text:
                        req_id = obj.get("requestId", "")
                        truncated = _truncate(text, max_text_len)

                        if req_id and req_id in seen_request_ids:
                            # Assistant messages stream as multiple
                            # JSONL lines with the same requestId.
                            # Keep the longest text version.
                            for existing in reversed(transcript.turns):
                                if (
                                    existing.role == "assistant"
                                    and getattr(existing, "_req_id", "") == req_id
                                ):
                                    if len(truncated) > len(existing.text):
                                        existing.text = truncated
                                    break
                        else:
                            if req_id:
                                seen_request_ids.add(req_id)
                            turn = Turn(
                                role="assistant",
                                text=truncated,
                                timestamp=obj.get("timestamp", ""),
                            )
                            turn._req_id = req_id  # type: ignore[attr-defined]
                            transcript.turns.append(turn)

    except OSError:
        pass

    # Clean up internal tracking attributes
    for turn in transcript.turns:
        if hasattr(turn, "_req_id"):
            delattr(turn, "_req_id")

    return transcript


def _extract_user_text(obj: dict) -> Optional[str]:
    """Extract plain text from a user message.

    Skips ``tool_result`` entries which contain function return values
    rather than human-typed text.
    """
    content = obj.get("message", {}).get("content")
    if isinstance(content, str) and content.strip():
        return content.strip()
    if isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(item["text"])
            elif isinstance(item, str):
                parts.append(item)
        text = " ".join(parts).strip()
        return text if text else None
    return None


def _extract_assistant_text(obj: dict) -> Optional[str]:
    """Extract visible text from an assistant message.

    Skips ``thinking`` blocks (internal chain-of-thought) and
    ``tool_use`` blocks (function calls), returning only the text
    that was displayed to the user.
    """
    content = obj.get("message", {}).get("content")
    if not isinstance(content, list):
        return None
    parts: List[str] = []
    for item in content:
        if isinstance(item, dict) and item.get("type") == "text":
            text = item.get("text", "").strip()
            if text:
                parts.append(text)
    text = "\n".join(parts).strip()
    return text if text else None


def _truncate(text: str, max_len: int) -> str:
    """Truncate text to *max_len* characters, adding an ellipsis."""
    if len(text) <= max_len:
        return text
    return text[:max_len - 3] + "..."
