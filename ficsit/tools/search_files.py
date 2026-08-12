from ficsit.tools.workspace import WorkspacePathError, WorkspaceTool


class SearchFilesTool(WorkspaceTool):
    @property
    def name(self) -> str:
        return "search_files"

    @property
    def description(self) -> str:
        return "Search for files matching a glob pattern inside the active workspace"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Glob pattern (e.g. **/*.py)"},
                "path": {
                    "type": "string",
                    "description": "Search root relative to the active workspace",
                },
            },
            "required": ["pattern"],
        }

    def execute(self, args: dict) -> dict:
        pattern = args["pattern"]
        try:
            root = self.resolve_path(args.get("path", "."))
            self.validate_glob(pattern)
        except WorkspacePathError as error:
            return self.path_error(error)
        if not root.exists():
            return {"success": False, "error": f"Path not found: {root}"}
        if not root.is_dir():
            return {"success": False, "error": f"Not a directory: {root}"}

        matches = []
        for path in root.glob(pattern):
            try:
                resolved = self.resolve_path(path)
            except WorkspacePathError:
                continue
            matches.append(str(resolved.relative_to(root)))
        return {"success": True, "data": sorted(matches)}
