from ficsit.tools.workspace import WorkspacePathError, WorkspaceTool


class ListDirTool(WorkspaceTool):
    @property
    def name(self) -> str:
        return "list_dir"

    @property
    def description(self) -> str:
        return "List files and directories inside the active workspace"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Directory path relative to the active workspace",
                },
            },
            "required": ["path"],
        }

    def execute(self, args: dict) -> dict:
        try:
            path = self.resolve_path(args["path"])
        except WorkspacePathError as error:
            return self.path_error(error)
        if not path.exists():
            return {"success": False, "error": f"Path not found: {path}"}
        if not path.is_dir():
            return {"success": False, "error": f"Not a directory: {path}"}
        entries = sorted([p.name for p in path.iterdir()])
        return {"success": True, "data": entries}
