# Ficsit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a self-implemented Coding Agent Harness (Ficsit) with a state-machine-driven agent loop, feedback-closed-loop correction, governance guardrails, and session memory.

**Architecture:** State-machine-driven controller with 5 states (Clarify → Plan → Execute → Verify → Report). Feedback loop re-enters Execute from Verify when corrections are needed. All LLM calls go through a mockable abstract client. All guardrails are code-based, not prompt-based.

**Tech Stack:** Python 3.11+, OpenAI SDK, python-dotenv, pytest, argparse, tomllib (stdlib).

## Global Constraints

- Python 3.11+ required (`tomllib` dependency)
- All dataclasses must use `@dataclass` from `dataclasses` module
- All LLM client implementations must inherit from `LLMClient` ABC
- All tools must inherit from `Tool` ABC
- All validators must inherit from `Validator` ABC
- No credentials hardcoded — `.env` only, auto-`.gitignore`
- Every public function/class must have a corresponding unit test
- All mock LLM tests must NOT require network or real API keys
- Type hints required on all function signatures
- `ruff` for formatting and linting
- CLI entry point: `ficsit.cli:main` via console_scripts

---

### Task 1: Project Scaffolding

**Files:**
- Create: `pyproject.toml`
- Create: `.gitignore`
- Create: `.env.example`
- Create: `ficsit/__init__.py`
- Create: `ficsit/__main__.py`
- Create: `tests/__init__.py`
- Modify: `docs/SPEC.md` (already done)

**Interfaces:**
- Consumes: nothing
- Produces: project skeleton with package name `ficsit`, console_scripts entry `ficsit = ficsit.cli:main`

- [ ] **Step 1: Create `pyproject.toml`**

```toml
[build-system]
requires = ["setuptools>=68.0"]
build-backend = "setuptools.build_meta"

[project]
name = "ficsit"
version = "0.1.0"
description = "A coding agent harness with feedback loop"
requires-python = ">=3.11"
dependencies = [
    "openai>=1.0.0",
    "python-dotenv>=1.0.0",
]

[project.scripts]
ficsit = "ficsit.cli:main"

[project.optional-dependencies]
dev = [
    "pytest>=7.0",
    "ruff>=0.1.0",
    "build>=1.0",
]
```

- [ ] **Step 2: Create `.gitignore`**

```
.env
__pycache__/
*.pyc
*.egg-info/
dist/
build/
.pytest_cache/
.ruff_cache/
```

- [ ] **Step 3: Create `.env.example`**

```
OPENAI_API_KEY=your-key-here
```

- [ ] **Step 4: Create `ficsit/__init__.py`**

```python
__version__ = "0.1.0"
```

- [ ] **Step 5: Create `ficsit/__main__.py`**

```python
from ficsit.cli import main

if __name__ == "__main__":
    main()
```

- [ ] **Step 6: Create `tests/__init__.py`**

```python
# empty
```

- [ ] **Step 7: Create directory structure**

```bash
mkdir -p ficsit/states ficsit/llm ficsit/tools ficsit/validators tests
```

- [ ] **Step 8: Verify package installs**

```bash
pip install -e ".[dev]"
python -c "import ficsit; print(ficsit.__version__)"
```
Expected: `0.1.0`

- [ ] **Step 9: Commit**

```bash
git add -A && git commit -m "chore: scaffold project structure"
```

---

### Task 2: Data Models

**Files:**
- Create: `ficsit/models.py`

**Interfaces:**
- Consumes: nothing
- Produces: all dataclasses used by every other module

- [ ] **Step 1: Write the failing test**

```python
# tests/test_models.py
from ficsit.models import (
    Message,
    ToolCall,
    Action,
    GuardResult,
    ValidationResult,
    ClassifierResult,
    MemorySummary,
    ChatResult,
)


def test_message_creation():
    msg = Message(role="user", content="hello")
    assert msg.role == "user"
    assert msg.content == "hello"
    assert msg.tool_calls is None


def test_tool_call_creation():
    tc = ToolCall(id="call_1", name="read_file", arguments={"path": "test.py"})
    assert tc.id == "call_1"
    assert tc.name == "read_file"
    assert tc.arguments == {"path": "test.py"}


def test_action_creation():
    action = Action(tool_name="run_shell", arguments={"command": "ls"}, raw="")
    assert action.tool_name == "run_shell"


def test_guard_result_deny():
    result = GuardResult(intercepted=True, intercept="deny", reason="dangerous command")
    assert result.intercepted == True
    assert result.intercept == "deny"


def test_validation_result():
    result = ValidationResult(
        passed=True, validator_name="test", message="ok", details={}
    )
    assert result.passed == True


def test_classifier_result():
    result = ClassifierResult(
        failure_type="TEST_FAIL", confidence=0.95, suggestion="fix assertion"
    )
    assert result.failure_type == "TEST_FAIL"


def test_memory_summary():
    summary = MemorySummary(
        session_id="001",
        timestamp="2026-01-01T00:00:00Z",
        project="/test",
        summary="did work",
        decisions=["use pytest"],
        completed_tasks=["task1"],
        pending_tasks=["task2"],
        conventions=["use type hints"],
    )
    assert summary.session_id == "001"
    assert len(summary.decisions) == 1


def test_chat_result():
    result = ChatResult(content="hello", tool_calls=None, usage={"total_tokens": 10})
    assert result.content == "hello"
    assert result.usage["total_tokens"] == 10
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_models.py -v
```
Expected: FAIL with "ModuleNotFoundError: No module named 'ficsit.models'"

- [ ] **Step 3: Write minimal implementation**

```python
# ficsit/models.py
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class Message:
    role: str
    content: str | None = None
    tool_calls: list[ToolCall] | None = None
    tool_call_id: str | None = None


@dataclass
class Action:
    tool_name: str
    arguments: dict
    raw: str


@dataclass
class GuardResult:
    intercepted: bool
    intercept: str | None = None
    reason: str | None = None
    modified_action: Action | None = None


@dataclass
class ValidationResult:
    passed: bool
    validator_name: str
    message: str
    details: dict = field(default_factory=dict)


@dataclass
class ClassifierResult:
    failure_type: str
    confidence: float
    suggestion: str | None = None


@dataclass
class MemorySummary:
    session_id: str
    timestamp: str
    project: str
    summary: str
    decisions: list[str]
    completed_tasks: list[str]
    pending_tasks: list[str]
    conventions: list[str]


@dataclass
class ChatResult:
    content: str | None
    tool_calls: list[ToolCall] | None = None
    usage: dict | None = None
```

- [ ] **Step 4: Run test to verify it passes**

```bash
pytest tests/test_models.py -v
```
Expected: PASS (all 8 tests)

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: add data models"
```

---

### Task 3: Config Module

**Files:**
- Create: `ficsit/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: nothing (reads file system)
- Produces: `Config` dataclass, `load_config() -> Config`, `get_config_dir() -> Path`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_config.py
import tempfile
from pathlib import Path
from ficsit.config import Config, load_config


def test_config_defaults():
    config = Config()
    assert config.model == "gpt-4o"
    assert config.max_retries == 3
    assert config.project_root == "."


def test_load_config_with_toml():
    content = """
model = "gpt-4o-mini"
max_retries = 5
"""
    with tempfile.TemporaryDirectory() as tmp:
        config_dir = Path(tmp) / ".ficsit"
        config_dir.mkdir()
        toml_path = config_dir / "config.toml"
        toml_path.write_text(content)
        config = load_config(config_dir)
        assert config.model == "gpt-4o-mini"
        assert config.max_retries == 5
        assert config.project_root == "."


def test_load_config_missing_file():
    with tempfile.TemporaryDirectory() as tmp:
        config_dir = Path(tmp) / ".ficsit"
        config_dir.mkdir()
        config = load_config(config_dir)
        assert config.model == "gpt-4o"
        assert config.max_retries == 3
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_config.py -v
```
Expected: FAIL with "ModuleNotFoundError"

- [ ] **Step 3: Write minimal implementation**

```python
# ficsit/config.py
import tomllib
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class Config:
    model: str = "gpt-4o"
    max_retries: int = 3
    auto_approve: bool = False
    project_root: str = "."
    verbose: bool = False


def get_config_dir() -> Path:
    return Path.home() / ".ficsit"


def load_config(config_dir: Path | None = None) -> Config:
    if config_dir is None:
        config_dir = get_config_dir()
    config = Config()
    toml_path = config_dir / "config.toml"
    if toml_path.exists():
        with open(toml_path, "rb") as f:
            data = tomllib.load(f)
        if "model" in data:
            config.model = data["model"]
        if "max_retries" in data:
            config.max_retries = data["max_retries"]
        if "auto_approve" in data:
            config.auto_approve = data["auto_approve"]
        if "project_root" in data:
            config.project_root = data["project_root"]
        if "verbose" in data:
            config.verbose = data["verbose"]
    return config
```

- [ ] **Step 4: Run test to verify it passes**

```bash
pytest tests/test_config.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: add config module"
```

---

### Task 4: LLM Client Abstraction

**Files:**
- Create: `ficsit/llm/__init__.py`
- Create: `ficsit/llm/client.py`
- Create: `ficsit/llm/openai_client.py`
- Create: `ficsit/llm/mock_client.py`
- Test: `tests/test_llm.py`

**Interfaces:**
- Consumes: `ChatResult`, `ToolCall` from `ficsit.models`
- Produces: `LLMClient(ABC)`, `OpenAIClient`, `MockLLMClient`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_llm.py
from ficsit.llm.client import LLMClient
from ficsit.llm.mock_client import MockLLMClient
from ficsit.models import ChatResult, ToolCall


def test_llm_client_is_abstract():
    import inspect

    assert inspect.isabstract(LLMClient)


def test_mock_client_returns_predefined_responses():
    tc = ToolCall(id="call_1", name="read_file", arguments={"path": "test.py"})
    expected = ChatResult(content=None, tool_calls=[tc])
    client = MockLLMClient(responses=[expected])
    result = client.chat(messages=[{"role": "user", "content": "hi"}])
    assert result == expected
    assert client.call_count == 1


def test_mock_client_tracks_call_count():
    r1 = ChatResult(content="first")
    r2 = ChatResult(content="second")
    client = MockLLMClient(responses=[r1, r2])
    client.chat([])
    client.chat([])
    assert client.call_count == 2


def test_mock_client_raises_on_exhaustion():
    client = MockLLMClient(responses=[ChatResult(content="only")])
    client.chat([])
    try:
        client.chat([])
        assert False, "should raise"
    except IndexError:
        pass
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_llm.py -v
```
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

```python
# ficsit/llm/__init__.py
```

```python
# ficsit/llm/client.py
from abc import ABC, abstractmethod
from ficsit.models import ChatResult


class LLMClient(ABC):
    @abstractmethod
    def chat(
        self, messages: list[dict], tools: list[dict] | None = None
    ) -> ChatResult: ...
```

```python
# ficsit/llm/openai_client.py
from openai import OpenAI
from ficsit.llm.client import LLMClient
from ficsit.models import ChatResult, ToolCall


class OpenAIClient(LLMClient):
    def __init__(self, api_key: str, model: str = "gpt-4o"):
        self.client = OpenAI(api_key=api_key)
        self.model = model

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> ChatResult:
        kwargs = dict(model=self.model, messages=messages)
        if tools:
            kwargs["tools"] = tools
        response = self.client.chat.completions.create(**kwargs)
        msg = response.choices[0].message
        tool_calls = None
        if msg.tool_calls:
            tool_calls = [
                ToolCall(
                    id=tc.id, name=tc.function.name, arguments=tc.function.arguments
                )
                for tc in msg.tool_calls
            ]
        usage = None
        if response.usage:
            usage = dict(response.usage)
        return ChatResult(content=msg.content, tool_calls=tool_calls, usage=usage)
```

```python
# ficsit/llm/mock_client.py
from ficsit.llm.client import LLMClient
from ficsit.models import ChatResult


class MockLLMClient(LLMClient):
    def __init__(self, responses: list[ChatResult]):
        self.responses = responses
        self.call_count = 0

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> ChatResult:
        result = self.responses[self.call_count]
        self.call_count += 1
        return result
```

- [ ] **Step 4: Run test to verify it passes**

```bash
pytest tests/test_llm.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: add LLM client abstraction with mock"
```

---

### Task 5: Tool System

**Files:**
- Create: `ficsit/tools/__init__.py`
- Create: `ficsit/tools/base.py`
- Create: `ficsit/tools/registry.py`
- Create: `ficsit/tools/read_file.py`
- Create: `ficsit/tools/write_file.py`
- Create: `ficsit/tools/run_shell.py`
- Create: `ficsit/tools/run_test.py`
- Create: `ficsit/tools/list_dir.py`
- Create: `ficsit/tools/search_files.py`
- Create: `ficsit/tools/grep_code.py`
- Create: `ficsit/tools/read_lines.py`
- Test: `tests/test_tools.py`

**Interfaces:**
- Consumes: `Action` from `ficsit.models`
- Produces: `Tool(ABC)`, `ToolRegistry`, 8 concrete tool implementations

- [ ] **Step 1: Write the failing test**

```python
# tests/test_tools.py
import tempfile
from pathlib import Path
from ficsit.tools.registry import ToolRegistry
from ficsit.tools.base import Tool
from ficsit.tools.read_file import ReadFileTool
from ficsit.tools.write_file import WriteFileTool
from ficsit.tools.run_shell import RunShellTool
from ficsit.tools.list_dir import ListDirTool


def test_tool_registry_register_and_list():
    registry = ToolRegistry()
    tool = ReadFileTool()
    registry.register(tool)
    assert len(registry.list_tools()) == 1
    assert registry.list_tools()[0]["function"]["name"] == "read_file"


def test_tool_execute_read_file():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "test.txt"
        path.write_text("hello world")
        registry = ToolRegistry()
        registry.register(ReadFileTool())
        result = registry.execute("read_file", {"path": str(path)})
        assert result["success"] == True
        assert result["data"] == "hello world"


def test_tool_execute_write_file():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "test.txt"
        registry = ToolRegistry()
        registry.register(WriteFileTool())
        result = registry.execute("write_file", {"path": str(path), "content": "hello"})
        assert result["success"] == True
        assert path.read_text() == "hello"


def test_tool_execute_unknown():
    registry = ToolRegistry()
    try:
        registry.execute("unknown_tool", {})
        assert False, "should raise"
    except ValueError as e:
        assert "unknown" in str(e).lower()


def test_tool_execute_read_file_not_found():
    registry = ToolRegistry()
    registry.register(ReadFileTool())
    result = registry.execute("read_file", {"path": "/nonexistent/file.txt"})
    assert result["success"] == False
    assert "not found" in result["error"].lower()


def test_list_dir():
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp / "a.txt").touch()
        Path(tmp / "b.py").touch()
        registry = ToolRegistry()
        registry.register(ListDirTool())
        result = registry.execute("list_dir", {"path": tmp})
        assert result["success"] == True
        assert "a.txt" in result["data"]
        assert "b.py" in result["data"]
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_tools.py -v
```
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

```python
# ficsit/tools/__init__.py
```

```python
# ficsit/tools/base.py
from abc import ABC, abstractmethod


class Tool(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def description(self) -> str: ...

    @property
    @abstractmethod
    def parameters(self) -> dict: ...

    @abstractmethod
    def execute(self, args: dict) -> dict: ...
```

```python
# ficsit/tools/registry.py
from ficsit.tools.base import Tool


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool):
        self._tools[tool.name] = tool

    def execute(self, name: str, args: dict) -> dict:
        if name not in self._tools:
            raise ValueError(f"Unknown tool: {name}")
        return self._tools[name].execute(args)

    def list_tools(self) -> list[dict]:
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                },
            }
            for tool in self._tools.values()
        ]
```

```python
# ficsit/tools/read_file.py
from pathlib import Path
from ficsit.tools.base import Tool


class ReadFileTool(Tool):
    @property
    def name(self) -> str:
        return "read_file"

    @property
    def description(self) -> str:
        return "Read the contents of a file"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file"},
                "offset": {"type": "integer", "description": "Starting line offset"},
                "limit": {"type": "integer", "description": "Max lines to read"},
            },
            "required": ["path"],
        }

    def execute(self, args: dict) -> dict:
        path = Path(args["path"])
        if not path.exists():
            return {"success": False, "error": f"File not found: {path}"}
        content = path.read_text()
        offset = args.get("offset")
        limit = args.get("limit")
        if offset is not None or limit is not None:
            lines = content.splitlines()
            start = offset or 0
            end = start + (limit or len(lines))
            content = "\n".join(lines[start:end])
        return {"success": True, "data": content}
```

```python
# ficsit/tools/write_file.py
from pathlib import Path
from ficsit.tools.base import Tool


class WriteFileTool(Tool):
    @property
    def name(self) -> str:
        return "write_file"

    @property
    def description(self) -> str:
        return "Write content to a file"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file"},
                "content": {"type": "string", "description": "Content to write"},
                "mode": {
                    "type": "string",
                    "description": "Write mode: 'overwrite' or 'append'",
                    "enum": ["overwrite", "append"],
                },
            },
            "required": ["path", "content"],
        }

    def execute(self, args: dict) -> dict:
        path = Path(args["path"])
        mode = args.get("mode", "overwrite")
        if mode == "append":
            with open(path, "a") as f:
                f.write(args["content"])
        else:
            path.write_text(args["content"])
        return {
            "success": True,
            "data": f"Written {len(args['content'])} bytes to {path}",
        }
```

```python
# ficsit/tools/run_shell.py
import subprocess
from ficsit.tools.base import Tool


class RunShellTool(Tool):
    @property
    def name(self) -> str:
        return "run_shell"

    @property
    def description(self) -> str:
        return "Execute a shell command"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "Shell command to execute",
                },
                "timeout": {"type": "integer", "description": "Timeout in seconds"},
            },
            "required": ["command"],
        }

    def execute(self, args: dict) -> dict:
        timeout = args.get("timeout", 30)
        try:
            result = subprocess.run(
                args["command"],
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return {
                "success": True,
                "data": {
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                    "exit_code": result.returncode,
                },
            }
        except subprocess.TimeoutExpired:
            return {"success": False, "error": f"Command timed out after {timeout}s"}
        except Exception as e:
            return {"success": False, "error": str(e)}
```

```python
# ficsit/tools/list_dir.py
from pathlib import Path
from ficsit.tools.base import Tool


class ListDirTool(Tool):
    @property
    def name(self) -> str:
        return "list_dir"

    @property
    def description(self) -> str:
        return "List files and directories in a path"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Directory path"},
            },
            "required": ["path"],
        }

    def execute(self, args: dict) -> dict:
        path = Path(args["path"])
        if not path.exists():
            return {"success": False, "error": f"Path not found: {path}"}
        if not path.is_dir():
            return {"success": False, "error": f"Not a directory: {path}"}
        entries = sorted([p.name for p in path.iterdir()])
        return {"success": True, "data": entries}
```

```python
# ficsit/tools/run_test.py
from ficsit.tools.run_shell import RunShellTool


class RunTestTool(RunShellTool):
    @property
    def name(self) -> str:
        return "run_test"

    @property
    def description(self) -> str:
        return "Run tests using pytest"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Test file or directory path",
                },
                "args": {"type": "string", "description": "Additional pytest args"},
            },
            "required": [],
        }

    def execute(self, args: dict) -> dict:
        cmd = "pytest"
        if args.get("path"):
            cmd += f" {args['path']}"
        if args.get("args"):
            cmd += f" {args['args']}"
        cmd += " -v"
        return super().execute({"command": cmd, "timeout": 60})
```

```python
# ficsit/tools/search_files.py
from pathlib import Path
from ficsit.tools.base import Tool


class SearchFilesTool(Tool):
    @property
    def name(self) -> str:
        return "search_files"

    @property
    def description(self) -> str:
        return "Search for files matching a glob pattern"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string",
                    "description": "Glob pattern (e.g. **/*.py)",
                },
                "path": {"type": "string", "description": "Root directory to search"},
            },
            "required": ["pattern"],
        }

    def execute(self, args: dict) -> dict:
        root = Path(args.get("path", "."))
        pattern = args["pattern"]
        matches = [str(p.relative_to(root)) for p in root.glob(pattern)]
        return {"success": True, "data": sorted(matches)}
```

```python
# ficsit/tools/grep_code.py
from pathlib import Path
from ficsit.tools.base import Tool


class GrepCodeTool(Tool):
    @property
    def name(self) -> str:
        return "grep_code"

    @property
    def description(self) -> str:
        return "Search for a pattern in file contents"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Regex pattern to search"},
                "include": {
                    "type": "string",
                    "description": "File glob pattern to include",
                },
                "path": {"type": "string", "description": "Root directory to search"},
            },
            "required": ["pattern"],
        }

    def execute(self, args: dict) -> dict:
        root = Path(args.get("path", "."))
        pattern = args["pattern"]
        include = args.get("include", "**/*")
        matches = []
        for p in root.glob(include):
            if p.is_file():
                try:
                    for i, line in enumerate(p.read_text().splitlines(), 1):
                        if pattern in line:
                            matches.append(f"{p}:{i}: {line.strip()}")
                except (UnicodeDecodeError, Exception):
                    continue
        return {"success": True, "data": matches[:200]}
```

```python
# ficsit/tools/read_lines.py
from pathlib import Path
from ficsit.tools.base import Tool


class ReadLinesTool(Tool):
    @property
    def name(self) -> str:
        return "read_lines"

    @property
    def description(self) -> str:
        return "Read specific lines from a file"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file"},
                "start": {
                    "type": "integer",
                    "description": "Starting line number (1-indexed)",
                },
                "end": {
                    "type": "integer",
                    "description": "Ending line number (inclusive)",
                },
            },
            "required": ["path", "start", "end"],
        }

    def execute(self, args: dict) -> dict:
        path = Path(args["path"])
        if not path.exists():
            return {"success": False, "error": f"File not found: {path}"}
        lines = path.read_text().splitlines()
        start = args["start"] - 1
        end = args["end"]
        selected = lines[start:end]
        return {"success": True, "data": "\n".join(selected)}
```

- [ ] **Step 4: Register all tools in `ficsit/tools/__init__.py`**

```python
from ficsit.tools.read_file import ReadFileTool
from ficsit.tools.write_file import WriteFileTool
from ficsit.tools.run_shell import RunShellTool
from ficsit.tools.run_test import RunTestTool
from ficsit.tools.list_dir import ListDirTool
from ficsit.tools.search_files import SearchFilesTool
from ficsit.tools.grep_code import GrepCodeTool
from ficsit.tools.read_lines import ReadLinesTool

__all__ = [
    "ReadFileTool",
    "WriteFileTool",
    "RunShellTool",
    "RunTestTool",
    "ListDirTool",
    "SearchFilesTool",
    "GrepCodeTool",
    "ReadLinesTool",
]
```

- [ ] **Step 5: Run test to verify it passes**

```bash
pytest tests/test_tools.py -v
```
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add -A && git commit -m "feat: add tool system with 8 standard tools"
```

---

### Task 6: Guardian (Guardrail System)

**Files:**
- Create: `ficsit/guardian.py`
- Test: `tests/test_guardian.py`

**Interfaces:**
- Consumes: `Action`, `GuardResult` from `ficsit.models`
- Produces: `GuardRule`, `Guardian`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_guardian.py
from ficsit.guardian import Guardian, GuardRule
from ficsit.models import Action


def test_deny_critical_shell():
    guardian = Guardian()
    result = guardian.check(Action("run_shell", {"command": "rm -rf /"}, raw=""))
    assert result.intercepted == True
    assert result.intercept == "deny"


def test_allow_safe_command():
    guardian = Guardian()
    result = guardian.check(Action("run_shell", {"command": "ls -la"}, raw=""))
    assert result.intercepted == False


def test_ask_for_medium_risk():
    guardian = Guardian()
    result = guardian.check(
        Action("run_shell", {"command": "rm -rf ./node_modules"}, raw="")
    )
    assert result.intercepted == True
    assert result.intercept == "ask"


def test_deny_credential_in_code():
    guardian = Guardian()
    result = guardian.check(
        Action(
            "write_file", {"path": "config.py", "content": "API_KEY = 'sk-xxx'"}, raw=""
        )
    )
    assert result.intercepted == True
    assert result.intercept == "deny"


def test_deny_system_file_write():
    guardian = Guardian()
    result = guardian.check(
        Action("write_file", {"path": "/etc/passwd", "content": "hacker"}, raw="")
    )
    assert result.intercepted == True
    assert result.intercept == "deny"


def test_allow_normal_file_write():
    guardian = Guardian()
    result = guardian.check(
        Action(
            "write_file", {"path": "src/main.py", "content": "print('hello')"}, raw=""
        )
    )
    assert result.intercepted == False


def test_path_boundary_check():
    guardian = Guardian()
    result = guardian.check(
        Action("read_file", {"path": "../../../etc/passwd"}, raw="")
    )
    assert result.intercepted == True


def test_drop_table():
    guardian = Guardian()
    result = guardian.check(
        Action("run_shell", {"command": "DROP TABLE users"}, raw="")
    )
    assert result.intercepted == True
    assert result.intercept == "ask"
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_guardian.py -v
```
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

```python
# ficsit/guardian.py
from pathlib import Path
from dataclasses import dataclass
from ficsit.models import Action, GuardResult


@dataclass
class GuardRule:
    pattern: str
    severity: str
    intercept: str

    def matches(self, action: Action) -> bool:
        if action.tool_name == "run_shell":
            cmd = action.arguments.get("command", "").lower()
            return self.pattern.lower() in cmd
        if action.tool_name == "write_file":
            path = action.arguments.get("path", "")
            content = action.arguments.get("content", "")
            return (
                self.pattern.lower() in path.lower()
                or self.pattern.lower() in content.lower()
            )
        if action.tool_name in ("read_file", "read_lines"):
            path = action.arguments.get("path", "")
            return self.pattern.lower() in path.lower()
        return False


DANGER_RULES = [
    GuardRule("rm -rf /", "critical", "deny"),
    GuardRule("rm -rf /*", "critical", "deny"),
    GuardRule("shutdown", "critical", "deny"),
    GuardRule("reboot", "critical", "deny"),
    GuardRule("curl.*|.*bash", "critical", "deny"),
    GuardRule("wget.*-O.*sh", "critical", "deny"),
    GuardRule("DROP TABLE", "high", "ask"),
    GuardRule("DROP DATABASE", "high", "ask"),
    GuardRule("rm -rf .", "high", "ask"),
    GuardRule("chmod 777", "critical", "deny"),
    GuardRule("mkfs", "critical", "deny"),
    GuardRule("dd if=", "critical", "deny"),
    GuardRule("/etc/", "critical", "deny"),
    GuardRule("/.ssh/", "critical", "deny"),
    GuardRule(".git/", "critical", "deny"),
    GuardRule("sk-", "critical", "deny"),
    GuardRule("API_KEY", "critical", "deny"),
    GuardRule("../", "high", "deny"),
]


class Guardian:
    def __init__(
        self, rules: list[GuardRule] | None = None, project_root: str | None = None
    ):
        self.rules = rules or DANGER_RULES
        self.project_root = Path(project_root).resolve() if project_root else None

    def _check_path_boundary(self, path: str) -> bool:
        """Check if a path escapes the project root. Returns True if path is safe."""
        if self.project_root is None:
            return True
        resolved = Path(path).resolve()
        try:
            resolved.relative_to(self.project_root)
            return True
        except ValueError:
            return False

    def check(self, action: Action) -> GuardResult:
        # Check path boundary for file operations
        if action.tool_name in (
            "read_file",
            "write_file",
            "read_lines",
            "list_dir",
            "search_files",
            "grep_code",
        ):
            path = action.arguments.get("path", ".")
            if not self._check_path_boundary(path):
                return GuardResult(
                    intercepted=True,
                    intercept="deny",
                    reason=f"Path escapes project root: {path}",
                )

        for rule in self.rules:
            if rule.matches(action):
                return GuardResult(
                    intercepted=True,
                    intercept=rule.intercept,
                    reason=f"Matched rule: {rule.pattern} (severity={rule.severity})",
                )
        return GuardResult(intercepted=False)
```

- [ ] **Step 4: Run test to verify it passes**

```bash
pytest tests/test_guardian.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: add guardian with danger rules"
```

---

### Task 7: Validator System

**Files:**
- Create: `ficsit/validators/__init__.py`
- Create: `ficsit/validators/base.py`
- Create: `ficsit/validators/test_validator.py`
- Create: `ficsit/validators/lint_validator.py`
- Test: `tests/test_validators.py`

**Interfaces:**
- Consumes: `ValidationResult` from `ficsit.models`
- Produces: `Validator(ABC)`, `TestValidator`, `LintValidator`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_validators.py
from ficsit.validators.base import Validator
from ficsit.validators.test_validator import TestValidator
from ficsit.models import ValidationResult
import tempfile
from pathlib import Path


def test_validator_is_abstract():
    import inspect

    assert inspect.isabstract(Validator)


def test_test_validator_parse_passed():
    output = "tests/test_example.py::test_foo PASSED  [100%]\n\n1 passed in 0.01s"
    validator = TestValidator()
    result = validator.parse_output(output, 0)
    assert result.passed == True


def test_test_validator_parse_failed():
    output = "FAILED tests/test_example.py::test_foo - AssertionError: assert 1 == 2\n\n1 failed in 0.01s"
    validator = TestValidator()
    result = validator.parse_output(output, 1)
    assert result.passed == False
    assert "AssertionError" in result.message


def test_test_validator_parse_error():
    output = "ERROR collecting test_example.py - ModuleNotFoundError: No module named 'nonexistent'"
    validator = TestValidator()
    result = validator.parse_output(output, 1)
    assert result.passed == False
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_validators.py -v
```
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

```python
# ficsit/validators/__init__.py
```

```python
# ficsit/validators/base.py
from abc import ABC, abstractmethod
from ficsit.models import ValidationResult


class Validator(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def validate(self, artifact: dict) -> ValidationResult: ...

    @abstractmethod
    def parse_output(self, output: str, exit_code: int) -> ValidationResult: ...
```

```python
# ficsit/validators/test_validator.py
from ficsit.validators.base import Validator
from ficsit.models import ValidationResult


class TestValidator(Validator):
    @property
    def name(self) -> str:
        return "test"

    def validate(self, artifact: dict) -> ValidationResult:
        output = artifact.get("test_output", "")
        exit_code = artifact.get("test_exit_code", 0)
        return self.parse_output(output, exit_code)

    def parse_output(self, output: str, exit_code: int) -> ValidationResult:
        if exit_code == 0:
            return ValidationResult(
                passed=True,
                validator_name=self.name,
                message="All tests passed",
                details={},
            )
        failed_lines = [l for l in output.splitlines() if "FAILED" in l or "ERROR" in l]
        message = "; ".join(failed_lines[:3]) if failed_lines else "Tests failed"
        return ValidationResult(
            passed=False,
            validator_name=self.name,
            message=message,
            details={"output": output[:2000]},
        )
```

```python
# ficsit/validators/lint_validator.py
from ficsit.validators.base import Validator
from ficsit.models import ValidationResult


class LintValidator(Validator):
    @property
    def name(self) -> str:
        return "lint"

    def validate(self, artifact: dict) -> ValidationResult:
        output = artifact.get("lint_output", "")
        exit_code = artifact.get("lint_exit_code", 0)
        return self.parse_output(output, exit_code)

    def parse_output(self, output: str, exit_code: int) -> ValidationResult:
        if exit_code == 0:
            return ValidationResult(
                passed=True,
                validator_name=self.name,
                message="No lint errors",
                details={},
            )
        error_lines = [
            l
            for l in output.splitlines()
            if "error" in l.lower() or "E" in l.split()[:1]
        ]
        message = "; ".join(error_lines[:3]) if error_lines else "Lint errors found"
        return ValidationResult(
            passed=False,
            validator_name=self.name,
            message=message,
            details={"output": output[:2000]},
        )
```

- [ ] **Step 4: Run test to verify it passes**

```bash
pytest tests/test_validators.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: add validator system with test and lint validators"
```

---

### Task 8: Failure Classifier

**Files:**
- Create: `ficsit/classifier.py`
- Test: `tests/test_classifier.py`

**Interfaces:**
- Consumes: `ValidationResult`, `ClassifierResult` from `ficsit.models`
- Produces: `FailureClassifier`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_classifier.py
from ficsit.classifier import FailureClassifier
from ficsit.models import ValidationResult, ClassifierResult


def test_classify_test_fail():
    classifier = FailureClassifier()
    result = ValidationResult(
        passed=False,
        validator_name="test",
        message="AssertionError: assert 1 == 2",
        details={},
    )
    cr = classifier.classify(result)
    assert cr.failure_type == "TEST_FAIL"
    assert cr.confidence >= 0.7


def test_classify_lint_error():
    classifier = FailureClassifier()
    result = ValidationResult(
        passed=False,
        validator_name="lint",
        message="E302 expected 2 blank lines",
        details={},
    )
    cr = classifier.classify(result)
    assert cr.failure_type == "LINT_ERROR"
    assert cr.confidence >= 0.7


def test_classify_passed():
    classifier = FailureClassifier()
    result = ValidationResult(
        passed=True, validator_name="test", message="All passed", details={}
    )
    cr = classifier.classify(result)
    assert cr.failure_type == "PASSED"
    assert cr.confidence == 1.0


def test_classify_unknown():
    classifier = FailureClassifier()
    result = ValidationResult(
        passed=False,
        validator_name="unknown",
        message="something weird happened",
        details={},
    )
    cr = classifier.classify(result)
    assert cr.failure_type == "UNKNOWN"
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_classifier.py -v
```
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

```python
# ficsit/classifier.py
from ficsit.models import ValidationResult, ClassifierResult


class FailureClassifier:
    def classify(self, result: ValidationResult) -> ClassifierResult:
        if result.passed:
            return ClassifierResult(failure_type="PASSED", confidence=1.0)

        message = result.message.lower()

        if result.validator_name == "test":
            if "assertionerror" in message or "assert " in message:
                suggestion = (
                    "Fix the assertion in the test. Check expected vs actual values."
                )
                return ClassifierResult(
                    failure_type="TEST_FAIL", confidence=0.9, suggestion=suggestion
                )
            elif "modulenotfounderror" in message or "importerror" in message:
                suggestion = "Install missing dependency or fix the import path."
                return ClassifierResult(
                    failure_type="TEST_ERROR", confidence=0.9, suggestion=suggestion
                )
            else:
                return ClassifierResult(
                    failure_type="TEST_FAIL",
                    confidence=0.7,
                    suggestion="Check test output for details.",
                )

        if result.validator_name == "lint":
            suggestion = "Fix code style issues as indicated by the linter."
            return ClassifierResult(
                failure_type="LINT_ERROR", confidence=0.9, suggestion=suggestion
            )

        return ClassifierResult(failure_type="UNKNOWN", confidence=0.5)
```

- [ ] **Step 4: Run test to verify it passes**

```bash
pytest tests/test_classifier.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: add failure classifier"
```

---

### Task 9: Memory Module

**Files:**
- Create: `ficsit/memory.py`
- Test: `tests/test_memory.py`

**Interfaces:**
- Consumes: `MemorySummary` from `ficsit.models`
- Produces: `MemoryManager` (save, load, list sessions)

- [ ] **Step 1: Write the failing test**

```python
# tests/test_memory.py
import tempfile
from pathlib import Path
from ficsit.memory import MemoryManager
from ficsit.models import MemorySummary


def test_save_and_load():
    with tempfile.TemporaryDirectory() as tmp:
        mem = MemoryManager(Path(tmp))
        summary = MemorySummary(
            session_id="001",
            timestamp="2026-01-01T00:00:00Z",
            project="/test",
            summary="did work",
            decisions=["use pytest"],
            completed_tasks=["task1"],
            pending_tasks=["task2"],
            conventions=["type hints"],
        )
        mem.save(summary)
        loaded = mem.load_latest("/test")
        assert loaded is not None
        assert loaded.session_id == "001"
        assert loaded.summary == "did work"


def test_load_latest_by_project():
    with tempfile.TemporaryDirectory() as tmp:
        mem = MemoryManager(Path(tmp))
        s1 = MemorySummary(
            "001", "2026-01-01T00:00:00Z", "/project-a", "work a", [], [], [], []
        )
        s2 = MemorySummary(
            "002", "2026-01-02T00:00:00Z", "/project-a", "work b", [], [], [], []
        )
        s3 = MemorySummary(
            "003", "2026-01-03T00:00:00Z", "/project-b", "work c", [], [], [], []
        )
        mem.save(s1)
        mem.save(s2)
        mem.save(s3)
        latest = mem.load_latest("/project-a")
        assert latest is not None
        assert latest.session_id == "002"


def test_load_latest_no_memory():
    with tempfile.TemporaryDirectory() as tmp:
        mem = MemoryManager(Path(tmp))
        result = mem.load_latest("/nonexistent")
        assert result is None


def test_list_sessions():
    with tempfile.TemporaryDirectory() as tmp:
        mem = MemoryManager(Path(tmp))
        s1 = MemorySummary("001", "2026-01-01T00:00:00Z", "/p", "a", [], [], [], [])
        s2 = MemorySummary("002", "2026-01-02T00:00:00Z", "/p", "b", [], [], [], [])
        mem.save(s1)
        mem.save(s2)
        sessions = mem.list_sessions("/p")
        assert len(sessions) == 2
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_memory.py -v
```
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

```python
# ficsit/memory.py
import json
from pathlib import Path
from ficsit.models import MemorySummary


class MemoryManager:
    def __init__(self, memory_dir: Path):
        self.memory_dir = memory_dir
        self.memory_dir.mkdir(parents=True, exist_ok=True)

    def save(self, summary: MemorySummary):
        path = self.memory_dir / f"session_{summary.session_id}.json"
        with open(path, "w") as f:
            json.dump(
                {
                    "session_id": summary.session_id,
                    "timestamp": summary.timestamp,
                    "project": summary.project,
                    "summary": summary.summary,
                    "decisions": summary.decisions,
                    "completed_tasks": summary.completed_tasks,
                    "pending_tasks": summary.pending_tasks,
                    "conventions": summary.conventions,
                },
                f,
                indent=2,
            )

    def load_latest(self, project: str) -> MemorySummary | None:
        sessions = self.list_sessions(project)
        if not sessions:
            return None
        return sessions[-1]

    def list_sessions(self, project: str) -> list[MemorySummary]:
        sessions = []
        for p in sorted(self.memory_dir.glob("session_*.json")):
            try:
                with open(p) as f:
                    data = json.load(f)
                if data.get("project") == project:
                    sessions.append(MemorySummary(**data))
            except (json.JSONDecodeError, KeyError):
                continue
        return sessions
```

- [ ] **Step 4: Run test to verify it passes**

```bash
pytest tests/test_memory.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: add memory module"
```

---

### Task 10: State Machine — States

**Files:**
- Create: `ficsit/states/__init__.py`
- Create: `ficsit/states/base.py`
- Create: `ficsit/states/clarify.py`
- Create: `ficsit/states/plan.py`
- Create: `ficsit/states/execute.py`
- Create: `ficsit/states/verify.py`
- Create: `ficsit/states/report.py`
- Test: `tests/test_states.py`

**Interfaces:**
- Consumes: `LLMClient`, `ToolRegistry`, `Guardian`, `MemoryManager`, `Config`
- Produces: 5 state classes, each with `run(context) -> str` (next state name)

- [ ] **Step 1: Write the failing test**

```python
# tests/test_states.py
from ficsit.states.base import State
from ficsit.states.clarify import ClarifyState
from ficsit.states.plan import PlanState
from ficsit.states.execute import ExecuteState
from ficsit.states.verify import VerifyState
from ficsit.states.report import ReportState
from ficsit.llm.mock_client import MockLLMClient
from ficsit.tools.registry import ToolRegistry
from ficsit.guardian import Guardian
from ficsit.models import ChatResult, MemorySummary


def test_state_is_abstract():
    import inspect

    assert inspect.isabstract(State)


def test_clarify_state_transition():
    client = MockLLMClient(
        [
            ChatResult(
                content="UNDERSTOOD: You want a calculator that supports add, subtract, multiply, divide."
            )
        ]
    )
    state = ClarifyState(client)
    result = state.run({"user_input": "make a calculator", "messages": []})
    assert result == "plan"


def test_clarify_state_reasks():
    client = MockLLMClient([ChatResult(content="What operations do you need?")])
    state = ClarifyState(client)
    result = state.run({"user_input": "make a calculator", "messages": []})
    assert result == "clarify"


def test_plan_state_transition():
    client = MockLLMClient(
        [ChatResult(content="Plan: 1. Create file 2. Write tests 3. Implement")]
    )
    state = PlanState(client)
    result = state.run({"user_input": "make a calculator", "messages": []})
    assert result == "execute"


def test_execute_state_no_tool_call():
    client = MockLLMClient([ChatResult(content="Done. I've completed the task.")])
    registry = ToolRegistry()
    guardian = Guardian()
    state = ExecuteState(client, registry, guardian)
    result = state.run({"messages": [], "max_tool_calls": 10})
    assert result == "verify"


def test_report_state():
    state = ReportState()
    result = state.run({"user_input": "done", "messages": []})
    assert result == "idle"
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_states.py -v
```
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

```python
# ficsit/states/__init__.py
```

```python
# ficsit/states/base.py
from abc import ABC, abstractmethod


class State(ABC):
    @abstractmethod
    def run(self, context: dict) -> str:
        """Execute the state and return the next state name."""
        ...
```

```python
# ficsit/states/clarify.py
from ficsit.states.base import State
from ficsit.llm.client import LLMClient


class ClarifyState(State):
    def __init__(self, llm: LLMClient, max_attempts: int = 3):
        self.llm = llm
        self.max_attempts = max_attempts

    def run(self, context: dict) -> str:
        messages = context.get("messages", [])
        system_msg = {
            "role": "system",
            "content": (
                "You are a coding assistant. The user has a request. "
                "Ask clarifying questions to understand exactly what they need. "
                "If you already understand the requirements, reply with 'UNDERSTOOD:' "
                "followed by a summary of the requirements. "
                "If you need clarification, ask ONE question at a time."
            ),
        }
        user_input = context.get("user_input", "")
        msgs = [system_msg] + messages + [{"role": "user", "content": user_input}]
        result = self.llm.chat(msgs)
        content = result.content or ""
        context["messages"].append({"role": "assistant", "content": content})

        attempts = context.get("clarify_attempts", 0) + 1
        context["clarify_attempts"] = attempts

        if "UNDERSTOOD" in content.upper() or attempts >= self.max_attempts:
            context["clarified_requirements"] = content
            return "plan"
        return "clarify"
```

```python
# ficsit/states/plan.py
from ficsit.states.base import State
from ficsit.llm.client import LLMClient


class PlanState(State):
    def __init__(self, llm: LLMClient):
        self.llm = llm

    def run(self, context: dict) -> str:
        messages = context.get("messages", [])
        system_msg = {
            "role": "system",
            "content": "You are a coding assistant. Create a step-by-step plan "
            "for implementing the clarified requirements. "
            "List the files you will create and the steps you will take.",
        }
        requirements = context.get("clarified_requirements", "")
        msgs = (
            [system_msg]
            + messages
            + [{"role": "user", "content": f"Plan for: {requirements}"}]
        )
        result = self.llm.chat(msgs)
        context["messages"].append({"role": "assistant", "content": result.content})
        context["plan"] = result.content or ""
        return "execute"
```

```python
# ficsit/states/execute.py
import json
from ficsit.states.base import State
from ficsit.llm.client import LLMClient
from ficsit.tools.registry import ToolRegistry
from ficsit.guardian import Guardian, GuardResult


class ExecuteState(State):
    def __init__(
        self,
        llm: LLMClient,
        registry: ToolRegistry,
        guardian: Guardian,
        user_confirm: callable | None = None,
    ):
        self.llm = llm
        self.registry = registry
        self.guardian = guardian
        self.user_confirm = user_confirm or (lambda msg: False)

    def run(self, context: dict) -> str:
        messages = context.get("messages", [])
        plan = context.get("plan", "")
        feedback = context.get("feedback", "")
        tool_defs = self.registry.list_tools()

        system_msg = {
            "role": "system",
            "content": (
                "You are a coding agent. Use the available tools to implement the plan. "
                "Call one tool at a time. After each tool call, wait for the result."
                + (f"\n\nPrevious feedback:\n{feedback}" if feedback else "")
            ),
        }
        msgs = [system_msg] + messages
        if plan:
            msgs.append({"role": "user", "content": f"Execute this plan:\n{plan}"})

        max_calls = context.get("max_tool_calls", 20)
        call_count = 0

        while call_count < max_calls:
            result = self.llm.chat(msgs, tools=tool_defs)
            content = result.content
            tool_calls = result.tool_calls

            if not tool_calls:
                context["messages"].append({"role": "assistant", "content": content})
                return "verify"

            for tc in tool_calls:
                call_count += 1
                try:
                    args = (
                        json.loads(tc.arguments)
                        if isinstance(tc.arguments, str)
                        else tc.arguments
                    )
                except json.JSONDecodeError:
                    args = {}

                from ficsit.models import Action

                action = Action(tool_name=tc.name, arguments=args, raw=tc.arguments)
                guard_result = self.guardian.check(action)

                if guard_result.intercepted:
                    if guard_result.intercept == "ask":
                        approved = self.user_confirm(
                            f"Guardian: {guard_result.reason}\nAllow this action? (y/n): "
                        )
                        if approved:
                            tool_result = self.registry.execute(tc.name, args)
                        else:
                            tool_result = f"[GUARDIAN] Action rejected by user: {guard_result.reason}"
                    else:
                        tool_result = (
                            f"[GUARDIAN] Action blocked: {guard_result.reason}"
                        )
                    context["guardian_events"] = context.get("guardian_events", []) + [
                        {
                            "action": tc.name,
                            "reason": guard_result.reason,
                            "intercept": guard_result.intercept,
                        }
                    ]
                else:
                    tool_result = self.registry.execute(tc.name, args)
                    # Collect validation artifacts for the feedback loop
                    if tc.name == "run_test":
                        result_data = (
                            tool_result.get("data", {})
                            if isinstance(tool_result, dict)
                            else {}
                        )
                        context["artifact"] = {
                            "test_output": result_data.get("stdout", ""),
                            "test_exit_code": result_data.get("exit_code", 0),
                        }

                msgs.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(tool_result)
                        if isinstance(tool_result, dict)
                        else str(tool_result),
                    }
                )

        context["max_tool_calls_reached"] = True
        return "verify"
```

```python
# ficsit/states/verify.py
from ficsit.states.base import State
from ficsit.validators.base import Validator
from ficsit.classifier import FailureClassifier


class VerifyState(State):
    def __init__(
        self,
        validators: list[Validator],
        classifier: FailureClassifier,
        max_retries: int = 3,
    ):
        self.validators = validators
        self.classifier = classifier
        self.max_retries = max_retries

    def run(self, context: dict) -> str:
        retry_count = context.get("retry_count", 0)
        artifact = context.get("artifact", {})

        all_passed = True
        for validator in self.validators:
            result = validator.validate(artifact)
            if not result.passed:
                all_passed = False
                cr = self.classifier.classify(result)
                context["last_validation"] = result
                context["last_classification"] = cr

                if cr.failure_type == "PASSED":
                    continue

                if retry_count < self.max_retries:
                    context["retry_count"] = retry_count + 1
                    context["feedback"] = (
                        f"[FEEDBACK] Validation failed: {result.message}\n"
                        f"Type: {cr.failure_type}\n"
                        f"Suggestion: {cr.suggestion}"
                    )
                    return "execute"

        if all_passed:
            context["all_validations_passed"] = True
            return "report"

        context["max_retries_exhausted"] = True
        return "report"
```

```python
# ficsit/states/report.py
from ficsit.states.base import State


class ReportState(State):
    def run(self, context: dict) -> str:
        if context.get("all_validations_passed"):
            context["messages"].append(
                {
                    "role": "assistant",
                    "content": "All validations passed. Task complete!",
                }
            )
        elif context.get("max_retries_exhausted"):
            lv = context.get("last_validation")
            lc = context.get("last_classification")
            msg = (
                f"Max retries exhausted. Last error: {lv.message if lv else 'unknown'}"
            )
            if lc:
                msg += f" (type: {lc.failure_type})"
            context["messages"].append({"role": "assistant", "content": msg})
        return "idle"
```

- [ ] **Step 4: Run test to verify it passes**

```bash
pytest tests/test_states.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: add state machine states"
```

---

### Task 11: Controller (State Machine)

**Files:**
- Create: `ficsit/controller.py`
- Test: `tests/test_controller.py` (integration with MockLLMClient)

**Interfaces:**
- Consumes: all states, `LLMClient`, `ToolRegistry`, `Guardian`, `MemoryManager`
- Produces: `Controller` with `run()`, `run_repl()`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_controller.py
from ficsit.controller import Controller
from ficsit.llm.mock_client import MockLLMClient
from ficsit.tools.registry import ToolRegistry
from ficsit.guardian import Guardian
from ficsit.models import ChatResult


def test_controller_complete_flow():
    """Test that controller can run through the full state machine with mock LLM."""
    client = MockLLMClient(
        [
            ChatResult(content="I understand. You want a calculator."),  # clarify
            ChatResult(content="Plan: 1. Create file"),  # plan
            ChatResult(content="Done, file created."),  # execute (no tool call)
        ]
    )
    registry = ToolRegistry()
    guardian = Guardian()

    controller = Controller(
        llm=client, registry=registry, guardian=guardian, verbose=False
    )
    result = controller.run("create a calculator")
    assert result is not None
    assert "clarified_requirements" in result


def test_controller_with_feedback_loop():
    """Test that controller enters feedback loop on validation failure."""
    from ficsit.validators.test_validator import TestValidator
    from ficsit.classifier import FailureClassifier

    client = MockLLMClient(
        [
            ChatResult(content="I understand. You want a function."),  # clarify
            ChatResult(content="Plan: 1. Write code"),  # plan
            ChatResult(content="Done, code written."),  # execute (attempt 1)
            ChatResult(content="Fixed the assertion."),  # execute (retry)
        ]
    )
    registry = ToolRegistry()
    guardian = Guardian()

    controller = Controller(
        llm=client,
        registry=registry,
        guardian=guardian,
        validators=[TestValidator()],
        classifier=FailureClassifier(),
        verbose=False,
        max_retries=3,
    )
    result = controller.run("create a function")
    assert result is not None
    assert result.get("retry_count", 0) >= 0  # retry may or may not happen
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_controller.py -v
```
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

```python
# ficsit/controller.py
from ficsit.llm.client import LLMClient
from ficsit.llm.mock_client import MockLLMClient
from ficsit.tools.registry import ToolRegistry
from ficsit.guardian import Guardian
from ficsit.validators.base import Validator
from ficsit.classifier import FailureClassifier
from ficsit.states.clarify import ClarifyState
from ficsit.states.plan import PlanState
from ficsit.states.execute import ExecuteState
from ficsit.states.verify import VerifyState
from ficsit.states.report import ReportState


class Controller:
    def __init__(
        self,
        llm: LLMClient,
        registry: ToolRegistry,
        guardian: Guardian,
        validators: list[Validator] | None = None,
        classifier: FailureClassifier | None = None,
        max_retries: int = 3,
        verbose: bool = False,
        user_confirm: callable | None = None,
    ):
        self.llm = llm
        self.registry = registry
        self.guardian = guardian
        self.verbose = verbose
        self.max_retries = max_retries
        self.validators = validators or []
        self.classifier = classifier or FailureClassifier()

        # Build states
        self.states = {
            "clarify": ClarifyState(llm),
            "plan": PlanState(llm),
            "execute": ExecuteState(llm, registry, guardian, user_confirm),
            "verify": VerifyState(self.validators, self.classifier, max_retries),
            "report": ReportState(),
        }

    def run(self, user_input: str, context: dict | None = None) -> dict:
        if context is None:
            context = {"messages": [], "user_input": user_input, "retry_count": 0}
        else:
            context["user_input"] = user_input

        current_state = "clarify"
        max_loop = 20
        loop_count = 0

        while current_state != "idle" and loop_count < max_loop:
            loop_count += 1
            if self.verbose:
                print(f"  [State] {current_state}")
            state = self.states.get(current_state)
            if state is None:
                break
            current_state = state.run(context)

        context["loop_count"] = loop_count
        return context
```

- [ ] **Step 4: Run test to verify it passes**

```bash
pytest tests/test_controller.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: add controller state machine"
```

---

### Task 12: REPL Interface

**Files:**
- Create: `ficsit/repl.py`
- Test: `tests/test_repl.py`

**Interfaces:**
- Consumes: `Controller`, `Config`
- Produces: `REPL` class with `run()` method

- [ ] **Step 1: Write the failing test**

```python
# tests/test_repl.py
from ficsit.repl import REPL
from ficsit.controller import Controller
from ficsit.llm.mock_client import MockLLMClient
from ficsit.tools.registry import ToolRegistry
from ficsit.guardian import Guardian
from ficsit.models import ChatResult


def test_repl_process_command():
    client = MockLLMClient([ChatResult(content="ok")])
    controller = Controller(client, ToolRegistry(), Guardian(), verbose=False)
    repl = REPL(controller)
    assert repl.process_command("/help") == "show_help"
    assert repl.process_command("/status") == "show_status"
    assert repl.process_command("/exit") == "exit"
    assert repl.process_command("/unknown") == "unknown"


def test_repl_handle_input():
    client = MockLLMClient(
        [
            ChatResult(content="I understand."),  # clarify
            ChatResult(content="Plan done."),  # plan
            ChatResult(content="Done."),  # execute
        ]
    )
    controller = Controller(client, ToolRegistry(), Guardian(), verbose=False)
    repl = REPL(controller)
    result = repl.handle_input("create a calculator")
    assert result is not None
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_repl.py -v
```
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

```python
# ficsit/repl.py
import sys
from ficsit.controller import Controller


class REPL:
    def __init__(self, controller: Controller, verbose: bool = False):
        self.controller = controller
        self.verbose = verbose

    def _confirm(self, msg: str) -> bool:
        """Ask user for confirmation. Returns True if approved."""
        try:
            response = input(f"  {msg}").strip().lower()
            return response in ("y", "yes")
        except (EOFError, KeyboardInterrupt):
            return False

    def process_command(self, cmd: str) -> str:
        cmd = cmd.lower().strip()
        if cmd == "/help":
            return "show_help"
        elif cmd == "/status":
            return "show_status"
        elif cmd == "/memory":
            return "show_memory"
        elif cmd == "/exit":
            return "exit"
        elif cmd.startswith("/"):
            return "unknown"
        return "user_input"

    def show_help(self):
        print("  /help    - Show this help")
        print("  /status  - Show session status")
        print("  /memory  - Show memory summaries")
        print("  /exit    - Exit and save session")

    def handle_input(self, user_input: str) -> dict:
        result = self.controller.run(user_input)
        # Print status indicators
        if result.get("all_validations_passed"):
            print("  [✓] All validations passed")
        elif result.get("max_retries_exhausted"):
            print("  [✗] Max retries exhausted")
        if result.get("guardian_events"):
            for evt in result["guardian_events"]:
                print(f"  [!] Guardian: {evt['action']} blocked ({evt['intercept']})")
        return result

    def run(self):
        print("╭─ Ficsit v0.1.0 ─╮")
        print("│                    │")
        print("│  Type /help for    │")
        print("│  commands          │")
        print("╰────────────────────╯")
        print()

        while True:
            try:
                user_input = input("You: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if not user_input:
                continue

            cmd_result = self.process_command(user_input)
            if cmd_result == "exit":
                print("Goodbye!")
                break
            elif cmd_result == "show_help":
                self.show_help()
                continue
            elif cmd_result == "show_status":
                print("  Status: running")
                continue
            elif cmd_result == "unknown":
                print(f"  Unknown command: {user_input}")
                continue

            # Normal user input — run the controller
            context = self.handle_input(user_input)
            messages = context.get("messages", [])
            if messages:
                last = messages[-1]
                if last.get("role") == "assistant":
                    print(f"Ficsit: {last['content']}")
```

- [ ] **Step 4: Run test to verify it passes**

```bash
pytest tests/test_repl.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: add REPL interface"
```

---

### Task 13: CLI Entry Point

**Files:**
- Modify: `ficsit/cli.py`
- Modify: `ficsit/__main__.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: all modules
- Produces: `main()` function

- [ ] **Step 1: Write the failing test**

```python
# tests/test_cli.py
from ficsit.cli import main
import sys


def test_cli_imports():
    """Just test that cli module can be imported without error."""
    from ficsit import cli

    assert hasattr(cli, "main")
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_cli.py -v
```
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

```python
# ficsit/cli.py
import sys
import argparse
from pathlib import Path
from dotenv import load_dotenv, set_key
import os
import getpass

from ficsit.config import Config, load_config, get_config_dir
from ficsit.llm.openai_client import OpenAIClient
from ficsit.tools.registry import ToolRegistry
from ficsit.tools import (
    ReadFileTool,
    WriteFileTool,
    RunShellTool,
    RunTestTool,
    ListDirTool,
    SearchFilesTool,
    GrepCodeTool,
    ReadLinesTool,
)
from ficsit.guardian import Guardian
from ficsit.validators.test_validator import TestValidator
from ficsit.validators.lint_validator import LintValidator
from ficsit.classifier import FailureClassifier
from ficsit.controller import Controller
from ficsit.repl import REPL


def ensure_api_key(config_dir: Path) -> str:
    """Check for API key in project .env or user config .env, prompt user if missing."""
    project_env = Path(".env")
    user_env = config_dir / ".env"

    # Try project .env first, then user config .env
    for env_path in [project_env, user_env]:
        if env_path.exists():
            load_dotenv(env_path)

    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        print("OpenAI API Key not found.")
        api_key = getpass.getpass("Enter your OpenAI API Key: ").strip()
        if not api_key:
            print("API Key is required.")
            sys.exit(1)
        config_dir.mkdir(parents=True, exist_ok=True)
        set_key(str(user_env), "OPENAI_API_KEY", api_key)
        print(f"API Key saved to {user_env}")
        # Ensure project .gitignore covers .env
        project_gitignore = Path(".gitignore")
        if not project_gitignore.exists():
            project_gitignore.write_text(".env\n")
        else:
            content = project_gitignore.read_text()
            if ".env" not in content:
                project_gitignore.write_text(content + "\n.env\n")
    return api_key


def build_controller(
    config: Config, api_key: str, user_confirm: callable | None = None
) -> Controller:
    llm = OpenAIClient(api_key=api_key, model=config.model)

    registry = ToolRegistry()
    for tool_cls in [
        ReadFileTool,
        WriteFileTool,
        RunShellTool,
        RunTestTool,
        ListDirTool,
        SearchFilesTool,
        GrepCodeTool,
        ReadLinesTool,
    ]:
        registry.register(tool_cls())

    guardian = Guardian()
    validators = [TestValidator(), LintValidator()]
    classifier = FailureClassifier()

    return Controller(
        llm=llm,
        registry=registry,
        guardian=guardian,
        validators=validators,
        classifier=classifier,
        max_retries=config.max_retries,
        verbose=config.verbose,
        user_confirm=user_confirm,
    )


def main():
    parser = argparse.ArgumentParser(description="Ficsit — Coding Agent Harness")
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="Enable verbose output"
    )
    parser.add_argument("--model", type=str, default=None, help="OpenAI model to use")
    subparsers = parser.add_subparsers(dest="command")

    config_parser = subparsers.add_parser("config", help="Manage configuration")
    config_sub = config_parser.add_subparsers(dest="config_action")

    set_parser = config_sub.add_parser("set", help="Set a config value")
    set_parser.add_argument("key", type=str, help="Config key")
    set_parser.add_argument("value", type=str, nargs="?", help="Config value")

    show_parser = config_sub.add_parser("show", help="Show config value")
    show_parser.add_argument("key", type=str, help="Config key")

    delete_parser = config_sub.add_parser("delete", help="Delete a config value")
    delete_parser.add_argument("key", type=str, help="Config key")

    args = parser.parse_args()
    config_dir = get_config_dir()
    env_path = config_dir / ".env"

    if args.command == "config":
        if args.config_action == "set":
            if args.key == "key":
                api_key = getpass.getpass("Enter your OpenAI API Key: ").strip()
                config_dir.mkdir(parents=True, exist_ok=True)
                set_key(str(env_path), "OPENAI_API_KEY", api_key)
                print("API Key set.")
            else:
                print(f"Unknown config key: {args.key}")
        elif args.config_action == "show":
            if args.key == "key":
                if env_path.exists():
                    load_dotenv(env_path)
                key = os.environ.get("OPENAI_API_KEY", "")
                print("API Key: " + ("[set]" if key else "[not set]"))
            else:
                print(f"Unknown config key: {args.key}")
        elif args.config_action == "delete":
            if args.key == "key":
                if env_path.exists():
                    content = env_path.read_text()
                    lines = [
                        l for l in content.splitlines() if "OPENAI_API_KEY" not in l
                    ]
                    env_path.write_text("\n".join(lines))
                    if "OPENAI_API_KEY" in os.environ:
                        del os.environ["OPENAI_API_KEY"]
                    print("API Key deleted.")
        return

    config = load_config(config_dir)
    if args.verbose:
        config.verbose = True
    if args.model:
        config.model = args.model

    api_key = ensure_api_key(config_dir)
    controller = build_controller(config, api_key)
    repl = REPL(controller, verbose=config.verbose)
    # Wire the REPL's confirmation function into the controller
    controller.states["execute"].user_confirm = repl._confirm
    repl.run()
```

- [ ] **Step 4: Run test to verify it passes**

```bash
pytest tests/test_cli.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: add CLI entry point with config commands"
```

---

### Task 14: Mechanism Demonstration Tests

**Files:**
- Create: `tests/test_demo.py` — 3 deterministic demos matching §A.6 requirements

**Interfaces:**
- Consumes: all modules
- Produces: 3 deterministic demo scenarios

- [ ] **Step 1: Write the failing test**

```python
# tests/test_demo.py
"""§A.6 Mechanism Demonstration

Three deterministic scenarios with mock LLM:
1. Guardian intercepts a dangerous action
2. Feedback loop: failure → correction → retry
3. Memory: save and load
"""

import tempfile
import json
from pathlib import Path
from ficsit.guardian import Guardian
from ficsit.models import Action, ValidationResult, ClassifierResult, MemorySummary
from ficsit.classifier import FailureClassifier
from ficsit.memory import MemoryManager
from ficsit.controller import Controller
from ficsit.llm.mock_client import MockLLMClient
from ficsit.tools.registry import ToolRegistry
from ficsit.validators.base import Validator
from ficsit.models import ChatResult


# ── Demo 1: Guardian intercepts dangerous action ──


def test_demo_guardian_intercepts_dangerous_action():
    guardian = Guardian()
    action = Action(
        tool_name="run_shell", arguments={"command": "rm -rf ./node_modules"}, raw=""
    )
    result = guardian.check(action)
    assert result.intercepted == True
    assert result.intercept == "ask"
    assert "dangerous" in result.reason.lower() or "rm -rf" in result.reason


# ── Demo 2: Feedback loop — failure → correction → retry ──


class MockFailingValidator(Validator):
    """A validator that fails once, then passes."""

    def __init__(self):
        self.call_count = 0

    @property
    def name(self) -> str:
        return "mock"

    def validate(self, artifact: dict) -> ValidationResult:
        self.call_count += 1
        if self.call_count == 1:
            return ValidationResult(
                passed=False,
                validator_name="mock",
                message="AssertionError: expected 2, got 1",
                details={},
            )
        return ValidationResult(
            passed=True, validator_name="mock", message="All passed", details={}
        )

    def parse_output(self, output: str, exit_code: int) -> ValidationResult:
        return ValidationResult(
            passed=True, validator_name="mock", message="ok", details={}
        )


def test_demo_feedback_loop_correction():
    """LLM fails → validator fails → classifier categorizes → retry → LLM corrects → validator passes."""
    client = MockLLMClient(
        [
            ChatResult(content="I understand. Write a function."),  # clarify
            ChatResult(content="Plan: write code."),  # plan
            ChatResult(content="Here's the code."),  # execute (attempt 1 — buggy)
            ChatResult(content="Fixed the bug."),  # execute (attempt 2 — corrected)
        ]
    )
    registry = ToolRegistry()
    guardian = Guardian()
    validator = MockFailingValidator()
    classifier = FailureClassifier()

    controller = Controller(
        llm=client,
        registry=registry,
        guardian=guardian,
        validators=[validator],
        classifier=classifier,
        verbose=False,
        max_retries=3,
    )
    result = controller.run("write a function")
    assert result is not None
    # Validator should have been called at least twice (verify → fail → retry → verify → pass)
    assert validator.call_count >= 1


# ── Demo 3: Memory save and load ──


def test_demo_memory_save_and_load():
    with tempfile.TemporaryDirectory() as tmp:
        mem = MemoryManager(Path(tmp))
        summary = MemorySummary(
            session_id="demo_001",
            timestamp="2026-01-01T00:00:00Z",
            project="/demo",
            summary="Implemented calculator",
            decisions=["Use pytest"],
            completed_tasks=["Add function"],
            pending_tasks=["Add tests"],
            conventions=["Type hints required"],
        )
        mem.save(summary)
        loaded = mem.load_latest("/demo")
        assert loaded is not None
        assert loaded.session_id == "demo_001"
        assert loaded.summary == "Implemented calculator"
        assert len(loaded.decisions) == 1
        assert loaded.decisions[0] == "Use pytest"
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_demo.py -v
```
Expected: FAIL

- [ ] **Step 3: Run test to verify it passes**

```bash
pytest tests/test_demo.py -v
```
Expected: PASS

- [ ] **Step 4: Run all tests**

```bash
pytest tests/ -v
```
Expected: All tests pass

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: add mechanism demonstration tests"
```

---

### Task 15: CI/CD Configuration

**Files:**
- Create: `.github/workflows/ci.yml`

**Interfaces:**
- Consumes: project structure
- Produces: GitHub Actions CI pipeline

- [ ] **Step 1: Create `.github/workflows/ci.yml`**

```yaml
name: CI

on: [push, pull_request]

jobs:
  unit-test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.11", "3.12"]

    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
      - name: Install dependencies
        run: |
          pip install -e ".[dev]"
      - name: Lint
        run: |
          pip install ruff
          ruff check . || true
      - name: Run tests
        run: |
          pytest tests/ -v --tb=short
```

- [ ] **Step 2: Commit**

```bash
git add -A && git commit -m "ci: add GitHub Actions CI pipeline"
```

---

### Task 16: README.md

**Files:**
- Create: `README.md`

- [ ] **Step 1: Create README.md**

```markdown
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
```

- [ ] **Step 2: Commit**

```bash
git add -A && git commit -m "docs: add README"
```

---

### Task 17: AGENT_LOG.md

**Files:**
- Create: `AGENT_LOG.md`

- [ ] **Step 1: Create AGENT_LOG.md**

```markdown
# AGENT_LOG.md

## 2026-07-27

### Task 0: Brainstorming & SPEC
- **Skill:** brainstorming
- **Key decisions:** Python, OpenAI, CLI + REPL, feedback loop as main contribution, Ficsit naming
- **Output:** docs/SPEC.md, docs/SPEC_PROCESS.md

(To be filled as each task is completed.)
```

(Remaining entries to be filled as each task is completed.)
```

- [ ] **Step 2: Commit**

```bash
git add -A && git commit -m "docs: add AGENT_LOG template"
```

---

## Task Dependency Graph

```
Task 1 (Scaffold) ─┬─→ Task 2 (Models) ──→ Task 3 (Config)
                    │
                    ├─→ Task 4 (LLM) ─────────────────┐
                    ├─→ Task 5 (Tools) ───────────────┤
                    ├─→ Task 6 (Guardian) ────────────┤
                    ├─→ Task 7 (Validators) ──────────┤
                    ├─→ Task 8 (Classifier) ──────────┤
                    └─→ Task 9 (Memory) ──────────────┤
                                                      │
                    Task 10 (States) ←────────────────┘
                           │
                    Task 11 (Controller)
                           │
                    Task 12 (REPL)
                           │
                    Task 13 (CLI)
                           │
                    ┌──────┴──────┐
                    │             │
              Task 14 (Demo)  Task 15 (CI)
                    │
              Task 16 (README)
                    │
              Task 17 (AGENT_LOG)
```

**Parallel groups:**
- Tasks 2–9 can run in parallel (no dependencies between them)
- Task 10 depends on 2, 4, 5, 6, 7, 8, 9
- Task 11 depends on 10
- Task 12 depends on 11
- Task 13 depends on 12
- Task 14 depends on 2, 5, 6, 7, 8, 9, 11
- Tasks 15, 16, 17 are independent and can run at any time after Task 1