from pathlib import Path

import pytest

from ficsit.tools.delete_file import DeleteFileTool
from ficsit.tools.grep_code import GrepCodeTool
from ficsit.tools.list_dir import ListDirTool
from ficsit.tools.read_file import ReadFileTool
from ficsit.tools.read_lines import ReadLinesTool
from ficsit.tools.registry import ToolRegistry
from ficsit.tools.run_shell import RunShellTool
from ficsit.tools.run_test import RunTestTool
from ficsit.tools.search_files import SearchFilesTool
from ficsit.tools.write_file import WriteFileTool


class ExplodingTool:
    name = "exploding_tool"

    def execute(self, args: dict) -> dict:
        raise RuntimeError("unexpected failure")


def test_tool_registry_register_and_list():
    registry = ToolRegistry()
    registry.register(ReadFileTool())

    assert len(registry.list_tools()) == 1
    assert registry.list_tools()[0]["function"]["name"] == "read_file"


def test_read_file_uses_workspace_for_relative_and_absolute_paths(tmp_path):
    path = tmp_path / "test.txt"
    path.write_text("hello world")
    tool = ReadFileTool(tmp_path)

    relative_result = tool.execute({"path": "test.txt"})
    absolute_result = tool.execute({"path": str(path)})

    assert relative_result == {"success": True, "data": "hello world"}
    assert absolute_result == relative_result


def test_write_file_writes_directly_in_workspace(tmp_path):
    result = WriteFileTool(tmp_path).execute(
        {"path": "src/app.py", "content": "print('hi')"}
    )

    assert result["success"] is True
    assert (tmp_path / "src/app.py").read_text() == "print('hi')"
    assert not (tmp_path / "CODE").exists()


def test_delete_file_deletes_workspace_file(tmp_path):
    target = tmp_path / "average.py"
    target.write_text("print('average')")

    result = DeleteFileTool(tmp_path).execute({"path": "average.py"})

    assert result["success"] is True
    assert not target.exists()


def test_delete_file_refuses_directories(tmp_path):
    nested = tmp_path / "nested"
    nested.mkdir()

    result = DeleteFileTool(tmp_path).execute({"path": "nested"})

    assert result["success"] is False
    assert nested.exists()


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        (ReadFileTool, {"path": "../outside.txt"}),
        (ReadLinesTool, {"path": "../outside.txt", "start": 1, "end": 1}),
        (ListDirTool, {"path": ".."}),
        (SearchFilesTool, {"path": "..", "pattern": "*"}),
        (GrepCodeTool, {"path": "..", "pattern": "secret"}),
        (WriteFileTool, {"path": "../outside.txt", "content": "nope"}),
        (DeleteFileTool, {"path": "../outside.txt"}),
    ],
)
def test_file_tools_block_paths_outside_workspace(tmp_path, tool, arguments):
    result = tool(tmp_path).execute(arguments)

    assert result["success"] is False
    assert result["error_type"] == "path_outside_workspace"


def test_search_tools_block_globs_outside_workspace(tmp_path):
    search_result = SearchFilesTool(tmp_path).execute(
        {"path": ".", "pattern": "../*"}
    )
    grep_result = GrepCodeTool(tmp_path).execute(
        {"path": ".", "pattern": "x", "include": "../*"}
    )

    assert search_result["error_type"] == "path_outside_workspace"
    assert grep_result["error_type"] == "path_outside_workspace"


def test_file_tools_block_symlinks_that_resolve_outside_workspace(tmp_path):
    outside = tmp_path.parent / f"{tmp_path.name}-outside.txt"
    outside.write_text("outside")
    link = tmp_path / "outside-link.txt"
    link.symlink_to(outside)

    read_result = ReadFileTool(tmp_path).execute({"path": link.name})
    write_result = WriteFileTool(tmp_path).execute(
        {"path": link.name, "content": "changed"}
    )
    delete_result = DeleteFileTool(tmp_path).execute({"path": link.name})

    assert read_result["error_type"] == "path_outside_workspace"
    assert write_result["error_type"] == "path_outside_workspace"
    assert delete_result["error_type"] == "path_outside_workspace"
    assert outside.read_text() == "outside"


def test_read_lines_search_grep_and_list_use_workspace(tmp_path):
    (tmp_path / "a.py").write_text("first\nprint('hello')\nthird\n")
    (tmp_path / "b.txt").write_text("plain\n")

    lines = ReadLinesTool(tmp_path).execute(
        {"path": "a.py", "start": 2, "end": 2}
    )
    entries = ListDirTool(tmp_path).execute({"path": "."})
    files = SearchFilesTool(tmp_path).execute({"pattern": "*.py"})
    matches = GrepCodeTool(tmp_path).execute(
        {"pattern": "print", "include": "*.py"}
    )

    assert lines == {"success": True, "data": "print('hello')"}
    assert entries == {"success": True, "data": ["a.py", "b.txt"]}
    assert files == {"success": True, "data": ["a.py"]}
    assert matches["success"] is True
    assert matches["data"] == ["a.py:2: print('hello')"]


def test_run_shell_uses_workspace_as_cwd(tmp_path):
    result = RunShellTool(tmp_path).execute({"command": "pwd"})

    assert result["success"] is True
    assert Path(result["data"]["stdout"].strip()) == tmp_path


def test_run_test_uses_workspace_and_does_not_invoke_a_shell(tmp_path):
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_sample.py").write_text("def test_ok():\n    assert True\n")

    result = RunTestTool(tmp_path).execute(
        {"path": "tests/test_sample.py", "args": "-q"}
    )

    assert result["success"] is True
    assert result["data"]["exit_code"] == 0


def test_tool_execute_unknown():
    registry = ToolRegistry()

    result = registry.execute("unknown_tool", {})

    assert result["success"] is False
    assert result["error_type"] == "unknown_tool"


def test_tool_execute_converts_exception_to_result():
    registry = ToolRegistry()
    registry.register(ExplodingTool())

    result = registry.execute("exploding_tool", {})

    assert result["success"] is False
    assert result["error_type"] == "RuntimeError"


def test_read_file_not_found_inside_workspace(tmp_path):
    result = ReadFileTool(tmp_path).execute({"path": "missing.txt"})

    assert result["success"] is False
    assert "not found" in result["error"].lower()


def test_read_tools_skip_protected_files_and_resolved_aliases(tmp_path):
    private = tmp_path / ".env.local"
    private.write_text("private text")
    (tmp_path / "alias").symlink_to(private)
    (tmp_path / ".env.example").write_text("example text")

    assert not ReadFileTool(tmp_path).execute({"path": "alias"})["success"]
    assert not ReadLinesTool(tmp_path).execute(
        {"path": private.name, "start": 1, "end": 1}
    )["success"]
    result = GrepCodeTool(tmp_path).execute({"pattern": "text"})
    assert result["data"] == [".env.example:1: example text"]


def test_broad_searches_exclude_virtualenv_but_explicit_roots_work(tmp_path):
    cache = tmp_path / ".bench"
    cache.mkdir()
    (cache / "fixture.py").write_text("example")
    env = tmp_path / ".venv"
    env.mkdir()
    (env / "vendor.py").write_text("example")
    (tmp_path / "main.py").write_text("example")
    search = SearchFilesTool(tmp_path)
    assert search.execute({"pattern": "**/*.py"})["data"] == ["main.py"]
    explicit = search.execute({"pattern": "**/*.py", "path": ".venv"})
    assert explicit["data"] == ["vendor.py"]
    matches = GrepCodeTool(tmp_path).execute({"pattern": "example"})
    assert matches["data"] == ["main.py:1: example"]
