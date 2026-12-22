# Ficsit

A lightweight coding agent harness with tool execution and validation loops.
"Fix it, just sit there."

## Installation

Use a local checkout for the 0.2 development version. PyPI and TestPyPI
publishing are paused.

```bash
git clone https://github.com/CaelusHu/Ficsit.git
cd Ficsit
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

## Quick Start

```bash
cd /path/to/your/project
ficsit
```

If no API key is configured, choose OpenAI, Google Gemini, DeepSeek or Qwen
by number or name. Check the displayed model and endpoint, then paste your
API key at the hidden prompt. Ficsit saves the key in `~/.ficsit/.env` and the
connection settings in `~/.ficsit/config.toml`, then starts the session.
Press Ctrl+C at any prompt to cancel without saving.

The Qwen preset uses Beijing. For [other Qwen regions or workspace endpoints](https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope)
and other OpenAI-compatible services, select the custom option and enter
the base URL and model name. Use a model that supports streaming tool calls.

```bash
# Check the connection or run a single request
ficsit config test
ficsit -p "/review Check the error handling in src/"
ficsit -p "/plan Propose a cache for this project"
```

The launch directory is the workspace. With `-p`, the final answer goes to stdout
and progress goes to stderr. The exit status is zero on completion and nonzero
on failure, a blocked action or a request that still needs clarification.

## Configuration

Use `ficsit config show` to check settings and `ficsit config set model`,
`ficsit config set base_url` or `ficsit config set key` to update them.
For non-interactive use, configure the key in advance. The `--model` and `--base-url`
flags override saved values for one invocation. The endpoint falls back to
`OPENAI_BASE_URL` when absent from `~/.ficsit/config.toml`. For the API key,
Ficsit checks `OPENAI_API_KEY` in the process environment, the workspace
`.env`, then `~/.ficsit/.env`. A workspace `.env` can pair its own literal key
with `OPENAI_BASE_URL` to override the saved endpoint for that project. The
`--base-url` flag takes precedence. Use `ficsit config delete key` to remove
the key stored in `~/.ficsit/.env`.

## Built-in Commands

Type a request for automatic routing. Clear commands and simple requests use
local rules. For ambiguous requests and follow-ups, the configured model receives
the current request and up to six recent dialogue messages to choose a mode.
Invalid or low-confidence decisions fall back to chat. Use `-v` to see routing
and state transitions. A mode prefix applies to one request.

| Command | Description |
|---------|-------------|
| `/chat <request>` | Talk without tools |
| `/read <request>` | Inspect files and explain the code |
| `/review <request>` | Look for bugs and regressions with file references |
| `/plan <request>` | Propose changes and verification steps |
| `/code <request>` | Implement changes, run commands and verify results |
| `/help` | Show help |
| `/status` | Show the latest task, route, tools and validation results locally |
| `/memory` | List existing summaries for this workspace |
| `/clear` | Clear the current conversation |
| `/exit` | Exit Ficsit |

The harness restricts `/read`, `/review` and `/plan` to file inspection tools.
For example, follow `/plan Add caching` with `/code Apply the second option`
to implement a proposal in the same conversation.

Recursive searches starting with `**/` skip the benchmark cache in `.bench`, virtual environments named `.venv`,
Git metadata, Python caches and `node_modules`. Specify a search root to inspect
dependencies explicitly. File reads and text searches exclude `.git`, `.ssh`
and environment files such as `.env.local`, with an exception for `.env.example`.

## Security

- API Key is stored in `~/.ficsit/.env` — a plaintext file. Ensure your home directory has appropriate permissions.
- Keep any workspace `.env` out of version control.
- Guardian blocks denied actions and prompts for high-risk actions that match its confirmation rules. Declining stops the task.
- File tools cannot resolve paths outside the directory where Ficsit was started.
- Shell commands run with the workspace as `cwd` and inherit the process's OS
  permissions. Use a container or system sandbox for untrusted code.
- Never hardcode credentials in code.

## Development

```bash
pip install -e ".[dev]"
pytest tests/ -v
ruff check .
```

## Benchmarking Ficsit

Use the [SWE-bench runner](benchmarks/README.md) to measure real GitHub issue
resolution across repositories. It scores patches with the official harness
and compares identical Verified task IDs with published mini-SWE-agent results.
Docker and the benchmark dependencies are optional for everyday CLI use.

## Building A Release

```bash
python3 -m build
python3 -m twine check dist/*
```

This creates a wheel and source distribution in `dist/`. Verify the wheel in a
fresh virtual environment by running `ficsit --version` and `ficsit --help` from
outside the source checkout.

CI still tests and builds distributions. To resume publishing, review the
trusted publisher settings and restore `.github/publish.yml.disabled` to
`.github/workflows/publish.yml` before creating a release tag.

## Project Structure

```
ficsit/
├── cli.py            # CLI entry point
├── setup.py          # First-run provider and API key setup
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

## License

Ficsit is licensed under the [Apache License 2.0](LICENSE).

## Known Limitations

- The CLI collects streamed responses and displays the completed answer.
- Tool execution is synchronous.
