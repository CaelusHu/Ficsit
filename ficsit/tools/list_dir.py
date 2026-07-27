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