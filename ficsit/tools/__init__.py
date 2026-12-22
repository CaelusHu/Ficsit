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

__all__ = [
    "DeleteFileTool",
    "GrepCodeTool",
    "ListDirTool",
    "ReadFileTool",
    "ReadLinesTool",
    "RunShellTool",
    "RunTestTool",
    "SearchFilesTool",
    "WriteFileTool",
    "default_registry",
]


def default_registry(workspace_root) -> ToolRegistry:
    registry = ToolRegistry()
    for tool_cls in [
        ReadFileTool,
        WriteFileTool,
        DeleteFileTool,
        RunShellTool,
        RunTestTool,
        ListDirTool,
        SearchFilesTool,
        GrepCodeTool,
        ReadLinesTool,
    ]:
        registry.register(tool_cls(workspace_root))

    return registry
