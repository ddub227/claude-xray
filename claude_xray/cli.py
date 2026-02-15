"""Command-line interface for Claude X-Ray.

Provides subcommands to list, read, and search Claude Code session
transcripts directly from the terminal.

Usage::

    claude-xray list                        # List all sessions
    claude-xray read <session-id>           # Read a session transcript
    claude-xray search "some text"          # Search across all sessions
    claude-xray read <id> --snippet "text"  # Find snippet in a session
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from . import __version__
from .finder import SessionInfo, discover_sessions, find_session
from .parser import Transcript, Turn, parse_transcript


def _safe_print(text: str) -> None:
    """Print text, replacing unencodable characters on Windows."""
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode(sys.stdout.encoding or "utf-8", errors="replace").decode(
            sys.stdout.encoding or "utf-8", errors="replace"
        ))


# -- Formatting helpers ---------------------------------------------------

def _format_turn(turn: Turn, width: int = 78) -> str:
    """Format a single conversation turn for terminal display."""
    if turn.role == "user":
        header = f"  You  | {turn.timestamp[:19] if turn.timestamp else ''}"
        prefix = "  > "
    else:
        header = f"Claude | {turn.timestamp[:19] if turn.timestamp else ''}"
        prefix = "    "

    lines = [header, "  " + "-" * min(width, 60)]

    for paragraph in turn.text.split("\n"):
        if not paragraph.strip():
            lines.append("")
        else:
            # Simple word wrapping
            words = paragraph.split()
            current_line = prefix
            for word in words:
                if len(current_line) + len(word) + 1 > width:
                    lines.append(current_line)
                    current_line = prefix + word
                else:
                    if current_line == prefix:
                        current_line += word
                    else:
                        current_line += " " + word
            if current_line.strip():
                lines.append(current_line)

    lines.append("")
    return "\n".join(lines)


def _format_session_row(info: SessionInfo) -> str:
    """Format a session info row for the list command."""
    date_str = info.modified.strftime("%Y-%m-%d %H:%M")
    short_id = info.session_id[:12]
    preview = info.first_user_message[:60] if info.first_user_message else "(no messages)"
    if len(info.first_user_message) > 60:
        preview += "..."
    return f"  {short_id}  {date_str}  {info.size_human:>8s}  {preview}"


def _print_turns(turns: List[Turn], width: int = 78) -> None:
    """Print a list of turns to stdout."""
    for turn in turns:
        _safe_print(_format_turn(turn, width))


# -- Subcommand handlers -------------------------------------------------

def cmd_list(args: argparse.Namespace) -> int:
    """Handle the ``list`` subcommand."""
    sessions = discover_sessions(limit=args.limit)

    if not sessions:
        print("No Claude Code sessions found.")
        print(f"  Looked in: ~/.claude/projects/")
        print()
        print("Make sure you have Claude Code installed and have run at")
        print("least one session.")
        return 1

    print(f"Found {len(sessions)} session(s):\n")
    print(f"  {'ID':<14s}{'Date':<18s}{'Size':>8s}  First message")
    print(f"  {'---':<14s}{'---':<18s}{'---':>8s}  ---")
    for info in sessions:
        print(_format_session_row(info))
    print()
    return 0


def cmd_read(args: argparse.Namespace) -> int:
    """Handle the ``read`` subcommand."""
    try:
        info = find_session(args.session_id)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    if info is None:
        print(f"Session not found: {args.session_id}", file=sys.stderr)
        return 1

    transcript = parse_transcript(info.path, max_text_len=args.max_length)

    if transcript.turn_count == 0:
        print(f"Session {info.session_id} has no conversation turns.")
        return 0

    # Header
    print(f"Session: {info.session_id}")
    print(f"Project: {info.project_dir}")
    print(f"   Size: {info.size_human} ({transcript.total_lines:,} lines)")
    print(f"  Turns: {transcript.turn_count} ({len(transcript.user_turns)} user, {len(transcript.assistant_turns)} assistant)")
    if transcript.parse_errors:
        print(f" Errors: {transcript.parse_errors} unparseable lines skipped")
    print("=" * 60)
    print()

    if args.snippet:
        turns = transcript.search(args.snippet, context=args.context)
        if not turns:
            print(f"Snippet not found: \"{args.snippet}\"")
            print(f"Showing last {args.last} turns instead.\n")
            turns = transcript.last(args.last)
        else:
            print(f"Found snippet match. Showing surrounding context:\n")
    else:
        # Show session opening + recent turns
        if transcript.turn_count > args.last + 3:
            print(f"--- Session opening (first 3 turns) ---\n")
            _print_turns(transcript.first(3))
            print(f"--- ... {transcript.turn_count - args.last - 3} turns omitted ... ---\n")

        turns = transcript.last(args.last)

    _print_turns(turns)
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    """Handle the ``search`` subcommand."""
    sessions = discover_sessions(limit=args.limit)

    if not sessions:
        print("No Claude Code sessions found.", file=sys.stderr)
        return 1

    query = args.query
    found_any = False

    for info in sessions:
        transcript = parse_transcript(info.path)
        matches = transcript.search(query, context=args.context)

        if matches:
            if found_any:
                print("\n" + "=" * 60 + "\n")
            found_any = True

            short_id = info.session_id[:12]
            date_str = info.modified.strftime("%Y-%m-%d %H:%M")
            print(f"Match in session {short_id} ({date_str}):")
            print(f"  {info.path}\n")
            _print_turns(matches)

    if not found_any:
        print(f"No matches found for: \"{query}\"")
        print(f"  Searched {len(sessions)} session(s).")
        return 1

    return 0


# -- Argument parser ------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with all subcommands."""
    parser = argparse.ArgumentParser(
        prog="claude-xray",
        description=(
            "Bridge context between parallel Claude Code sessions. "
            "Read, search, and understand what's happening in any "
            "session from anywhere. Filters out noise (thinking blocks, "
            "tool calls, progress events) and shows only the actual "
            "conversation."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"claude-xray {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # -- list --
    list_parser = subparsers.add_parser(
        "list",
        help="List all Claude Code sessions.",
        description="Discover and list all Claude Code session transcripts.",
    )
    list_parser.add_argument(
        "-n", "--limit",
        type=int,
        default=20,
        help="Maximum number of sessions to show (default: 20).",
    )

    # -- read --
    read_parser = subparsers.add_parser(
        "read",
        help="Read a session transcript.",
        description=(
            "Parse a session transcript and display the conversation. "
            "Supports partial session ID matching."
        ),
    )
    read_parser.add_argument(
        "session_id",
        help="Full or partial session ID (use 'list' to find IDs).",
    )
    read_parser.add_argument(
        "-l", "--last",
        type=int,
        default=20,
        help="Number of recent turns to show (default: 20).",
    )
    read_parser.add_argument(
        "-s", "--snippet",
        type=str,
        default="",
        help="Search for this text and show surrounding context.",
    )
    read_parser.add_argument(
        "-c", "--context",
        type=int,
        default=5,
        help="Turns of context around a snippet match (default: 5).",
    )
    read_parser.add_argument(
        "--max-length",
        type=int,
        default=2000,
        help="Max characters per message before truncation (default: 2000).",
    )

    # -- search --
    search_parser = subparsers.add_parser(
        "search",
        help="Search across all session transcripts.",
        description=(
            "Search for text across all Claude Code session transcripts. "
            "Shows matching turns with surrounding context."
        ),
    )
    search_parser.add_argument(
        "query",
        help="Text to search for (case-insensitive).",
    )
    search_parser.add_argument(
        "-c", "--context",
        type=int,
        default=5,
        help="Turns of context around each match (default: 5).",
    )
    search_parser.add_argument(
        "-n", "--limit",
        type=int,
        default=50,
        help="Maximum number of sessions to search (default: 50).",
    )

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point for the ``claude-xray`` command."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 0

    commands = {
        "list": cmd_list,
        "read": cmd_read,
        "search": cmd_search,
    }

    handler = commands.get(args.command)
    if handler is None:
        parser.print_help()
        return 1

    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
