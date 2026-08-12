from ficsit.tools.workspace import WorkspacePathError, WorkspaceTool


class DeleteFileTool(WorkspaceTool):
    @property
    def name(self) -> str:
        return "delete_file"

    @property
    def description(self) -> str:
        return "Delete one file inside the active workspace. Directories are not deleted."

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "File path relative to the active workspace",
                },
            },
            "required": ["path"],
        }

    def execute(self, args: dict) -> dict:
        try:
            target = self.resolve_path(args["path"])
        except WorkspacePathError as error:
            return self.path_error(error)

        if not target.exists():
            return {"success": False, "error": f"File not found: {target}"}
        if not target.is_file():
            return {
                "success": False,
                "error": f"Directories cannot be deleted: {target}",
            }

        target.unlink()
        return {"success": True, "data": f"Deleted {target}"}
