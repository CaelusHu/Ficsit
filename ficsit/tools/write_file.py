from ficsit.tools.workspace import WorkspacePathError, WorkspaceTool


class WriteFileTool(WorkspaceTool):
    @property
    def name(self) -> str:
        return "write_file"

    @property
    def description(self) -> str:
        return "Write content to a file inside the active workspace"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "File path relative to the active workspace",
                },
                "content": {"type": "string", "description": "Content to write"},
                "mode": {
                    "type": "string",
                    "description": "Write mode: 'overwrite' or 'append'",
                    "enum": ["overwrite", "append"],
                },
            },
            "required": ["path", "content"],
        }

    def execute(self, args: dict) -> dict:
        try:
            target = self.resolve_path(args["path"])
        except WorkspacePathError as error:
            return self.path_error(error)

        self.workspace_root.mkdir(parents=True, exist_ok=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        mode = args.get("mode", "overwrite")
        if mode == "append":
            with open(target, "a") as f:
                f.write(args["content"])
        else:
            target.write_text(args["content"])
        return {
            "success": True,
            "data": f"Written {len(args['content'])} bytes to {target}",
        }
