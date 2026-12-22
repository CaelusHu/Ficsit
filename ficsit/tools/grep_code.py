from ficsit.tools.workspace import WorkspacePathError, WorkspaceTool


class GrepCodeTool(WorkspaceTool):
    @property
    def name(self) -> str:
        return "grep_code"

    @property
    def description(self) -> str:
        return "Search file contents inside the active workspace"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Literal text to search"},
                "include": {"type": "string", "description": "File glob pattern to include"},
                "path": {
                    "type": "string",
                    "description": "Search root relative to the active workspace",
                },
            },
            "required": ["pattern"],
        }

    def execute(self, args: dict) -> dict:
        pattern = args["pattern"]
        include = args.get("include", "**/*")
        try:
            root = self.resolve_path(args.get("path", "."))
            self.validate_glob(include)
        except WorkspacePathError as error:
            return self.path_error(error)
        if not root.exists():
            return {"success": False, "error": f"Path not found: {root}"}
        if not root.is_dir():
            return {"success": False, "error": f"Not a directory: {root}"}

        matches = []
        for path in self.search_paths(root, include):
            if not self.can_read_content(path) or not path.is_file():
                continue
            relative = path.relative_to(self.workspace_root)
            try:
                with path.open() as source:
                    for i, line in enumerate(source, 1):
                        if pattern in line:
                            matches.append(f"{relative}:{i}: {line.strip()}")
                            if len(matches) == 200:
                                return {"success": True, "data": matches}
            except (OSError, UnicodeDecodeError):
                continue
        return {"success": True, "data": matches}
