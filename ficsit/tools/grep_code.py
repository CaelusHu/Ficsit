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
                "include": {"type": "string", "description": "File glob pattern to include"},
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