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
        (Path(tmp) / "a.txt").touch()
        (Path(tmp) / "b.py").touch()
        registry = ToolRegistry()
        registry.register(ListDirTool())
        result = registry.execute("list_dir", {"path": tmp})
        assert result["success"] == True
        assert "a.txt" in result["data"]
        assert "b.py" in result["data"]