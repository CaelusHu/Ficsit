from ficsit.tools.workspace import WorkspacePathError, WorkspaceTool


class ReadFileTool(WorkspaceTool):
    @property
    def name(self) -> str:
        return "read_file"

    @property
    def description(self) -> str:
        return "Read a file inside the active workspace"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "File path relative to the active workspace",
                },
                "offset": {"type": "integer", "description": "Starting line offset"},
                "limit": {"type": "integer", "description": "Max lines to read"},
            },
            "required": ["path"],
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
        content = path.read_text()
        offset = args.get("offset")
        limit = args.get("limit")
        if offset is not None or limit is not None:
            lines = content.splitlines()
            start = offset or 0
            end = start + (limit or len(lines))
            content = "\n".join(lines[start:end])
        return {"success": True, "data": content}
