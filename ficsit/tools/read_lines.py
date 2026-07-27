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
                "start": {"type": "integer", "description": "Starting line number (1-indexed)"},
                "end": {"type": "integer", "description": "Ending line number (inclusive)"},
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