# Contributing to Claude X-Ray

Thanks for your interest in contributing! Here's how to get started.

## Development Setup

1. Clone the repository:
   ```bash
   git clone https://github.com/ddub227/claude-xray.git
   cd claude-xray
   ```

2. Create a virtual environment:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # Linux/macOS
   .venv\Scripts\activate     # Windows
   ```

3. Install in development mode:
   ```bash
   pip install -e ".[dev]"
   ```

4. Run the tests:
   ```bash
   pytest
   ```

## Running Tests

```bash
# All tests
pytest

# With verbose output
pytest -v

# Specific test file
pytest tests/test_parser.py
```

## Code Style

- Type hints on all public functions
- Docstrings on all public functions and classes (Google style)
- Keep it simple -- this project has zero external dependencies and should stay that way

## Pull Request Guidelines

1. Fork the repo and create a feature branch
2. Write tests for new functionality
3. Make sure all tests pass
4. Keep commits focused and well-described
5. Open a PR with a clear description of what and why

## Reporting Issues

Use [GitHub Issues](https://github.com/ddub227/claude-xray/issues). Include:

- Python version (`python --version`)
- OS (Windows, macOS, Linux)
- Steps to reproduce
- Expected vs actual behavior
