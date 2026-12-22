from ficsit.tools.workspace import WorkspacePathError, WorkspaceTool


class ReadLinesTool(WorkspaceTool):
    @property
    def name(self) -> str:
        return "read_lines"

    @property
    def description(self) -> str:
        return "Read specific lines from a file inside the active workspace"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "File path relative to the active workspace",
                },
                "start": {"type": "integer", "description": "Starting line number (1-indexed)"},
                "end": {"type": "integer", "description": "Ending line number (inclusive)"},
            },
            "required": ["path", "start", "end"],
        }

    def execute(self, args: dict) -> dict:
        try:
            path = self.resolve_path(args["path"])
        except WorkspacePathError as error:
            return self.path_error(error)
        if not self.can_read_content(path):
            return {"success": False, "error": "Protected file."}
        if not path.exists():
            return {"success": False, "error": f"File not found: {path}"}
        if not path.is_file():
            return {"success": False, "error": f"Not a file: {path}"}
        lines = path.read_text().splitlines()
        start = args["start"] - 1
        end = args["end"]
        selected = lines[start:end]
        return {"success": True, "data": "\n".join(selected)}
