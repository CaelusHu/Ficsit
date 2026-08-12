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
                "pattern": {"type": "string", "description": "Regex pattern to search"},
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
        for p in root.glob(include):
            try:
                p = self.resolve_path(p)
            except WorkspacePathError:
                continue
            if p.is_file():
                try:
                    for i, line in enumerate(p.read_text().splitlines(), 1):
                        if pattern in line:
                            relative = p.relative_to(self.workspace_root)
                            matches.append(f"{relative}:{i}: {line.strip()}")
                except (OSError, UnicodeDecodeError):
                    continue
        return {"success": True, "data": matches[:200]}
