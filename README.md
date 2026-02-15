# Claude X-Ray

Bridge context between parallel [Claude Code](https://docs.anthropic.com/en/docs/claude-code) sessions.

When you're running multiple Claude Code sessions, each one is isolated -- it has no idea what the others are doing. Claude X-Ray breaks that wall. It reads any session's full conversation in real time, so you can understand context from Session A while working in Session B. Search across all your sessions at once, find exactly where a topic was discussed, and never lose context across parallel workstreams.

Claude Code stores every conversation as a JSONL file, but those files are packed with internal noise -- thinking blocks, tool calls, progress events, and streaming chunks. Claude X-Ray filters all of that out and gives you just the actual conversation: what you said, and what Claude said back.

## Features

- **Cross-session context** -- read any session's conversation in real time from another terminal
- **Search across sessions** -- find text across all your transcripts at once
- **Snippet search** -- locate specific text within a session and see surrounding context
- **Session discovery** -- list all sessions with dates, sizes, and first messages
- **Partial ID matching** -- no need to type full UUIDs, just enough to be unique
- **Zero dependencies** -- pure Python stdlib, installs in seconds
- **Privacy-first** -- everything runs locally, no data leaves your machine

## Installation

```bash
pip install claude-xray
```

Or install from source:

```bash
git clone https://github.com/ddub227/claude-xray.git
cd claude-xray
pip install .
```

## Quick Start

```bash
# List your recent sessions
claude-xray list

# Read the last 20 turns of a session (partial ID works)
claude-xray read a1b2c3

# Read more turns
claude-xray read a1b2c3 --last 50

# Search for text in a specific session
claude-xray read a1b2c3 --snippet "Kerberos"

# Search across ALL sessions
claude-xray search "authentication"
```

## Usage

### List Sessions

```
$ claude-xray list

Found 8 session(s):

  ID              Date              Size  First message
  ---             ---                ---  ---
  98e779e0-d44  2026-02-14 19:25    4.2 MB  is jaybrain active? give me your...
  b1dad586-66d  2026-02-14 19:29    1.8 MB  i'd like to get some type of not...
  2a6163a7-c6e  2026-02-14 16:35  892.3 KB  lets study
  6c310c10-b94  2026-02-14 16:33  256.0 KB  is jaybrain active?
```

### Read a Session

```
$ claude-xray read 98e779 --last 5

Session: 98e779e0-d441-44e2-8ed5-73d4d3bc730c
Project: C--Users-Joshua-jaybrain
   Size: 4.2 MB (28,451 lines)
  Turns: 326 (148 user, 178 assistant)
============================================================

  You  | 2026-02-15T02:50:58
  ------------------------------------------------------------
  > i remember

Claude | 2026-02-15T02:51:01
  ------------------------------------------------------------
    Go for it. Once you're at the flux@secondbrain:~$ prompt,
    paste the diagnostic block and send me what comes back.
```

### Search Across Sessions

```
$ claude-xray search "Splunk dashboard"

Match in session 98e779e0-d44 (2026-02-14 19:25):
  C:\Users\Joshua\.claude\projects\...\98e779e0.jsonl

Claude | 2026-02-15T01:30:22
  ------------------------------------------------------------
    Here's the plan for this session:
    3 Dashboards:
    1. Authentication Overview
    2. Kerberos Activity Monitor
    3. AD Object & Credential Access
```

## How It Works

Claude Code stores conversation transcripts as JSONL (JSON Lines) files at:

```
~/.claude/projects/<project-hash>/<session-id>.jsonl
```

Each line is a JSON object with a `type` field. Claude X-Ray reads these files and:

1. **Keeps** `user` messages (what you typed) and `assistant` messages (what Claude responded)
2. **Filters out** `thinking` blocks, `tool_use`/`tool_result` entries, `progress` events, and `file-history-snapshot` entries
3. **Deduplicates** streaming chunks (assistant messages arrive as multiple JSONL lines with the same `requestId`)
4. **Formats** the result for clean terminal output

No data leaves your machine. No API calls. Just local file parsing.

## Configuration

By default, Claude X-Ray looks for transcripts in `~/.claude/projects/`. Override this with the `CLAUDE_PROJECTS_DIR` environment variable:

```bash
export CLAUDE_PROJECTS_DIR=/custom/path/to/projects
claude-xray list
```

## Requirements

- Python 3.9+
- Claude Code (to have transcripts to read)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup and guidelines.

## License

[MIT](LICENSE)
