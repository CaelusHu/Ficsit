# Ficsit

A coding agent harness with feedback loop. "Fix it, just sit there."

## Installation

```bash
pip install ficsit
```

## Quick Start

```bash
# First run — will prompt for API Key
ficsit

# Or start with a specific model
ficsit --model gpt-4o-mini
```

## Configuration

API Key is stored in `~/.ficsit/.env` (automatically .gitignored).

```bash
ficsit config set key     # Enter API Key (hidden input)
ficsit config show key    # Show if set
ficsit config delete key  # Remove API Key
```

## Built-in Commands

| Command | Description |
|---------|-------------|
| `/help` | Show help |
| `/status` | Show session status |
| `/memory` | View past session summaries |
| `/exit` | Exit and save session |

## Security

- API Key is stored in `~/.ficsit/.env` — a plaintext file. Ensure your home directory has appropriate permissions.
- `.env` is automatically added to `.gitignore` to prevent accidental commits.
- Guardian rules block dangerous operations (e.g., `rm -rf /`, system file writes).
- Never hardcode credentials in code.

## Development

```bash
pip install -e ".[dev]"
pytest tests/ -v
ruff check .
```

## Project Structure

```
ficsit/
├── cli.py            # CLI entry point
├── config.py         # Configuration (TOML)
├── controller.py     # State machine controller
├── guardian.py       # Danger action guardrails
├── classifier.py     # Failure classification
├── memory.py         # Session memory
├── models.py         # Data models
├── repl.py           # REPL interface
├── llm/              # LLM client abstraction
├── states/           # State machine states
├── tools/            # Tool system
└── validators/       # Validation system
tests/
└── ...
```

## Platform Support

Python 3.11+, macOS / Windows / Linux.

## Known Limitations

- Requires OpenAI API Key
- No streaming support
- Pure synchronous execution