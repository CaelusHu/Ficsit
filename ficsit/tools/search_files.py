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
                "pattern": {"type": "string", "description": "Glob pattern (e.g. **/*.py)"},
                "path": {"type": "string", "description": "Root directory to search"},
            },
            "required": ["pattern"],
        }

    def execute(self, args: dict) -> dict:
        root = Path(args.get("path", "."))
        pattern = args["pattern"]
        matches = [str(p.relative_to(root)) for p in root.glob(pattern)]
        return {"success": True, "data": sorted(matches)}