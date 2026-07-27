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