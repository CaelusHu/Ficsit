from pathlib import Path
from ficsit.tools.base import Tool


class WriteFileTool(Tool):
    @property
    def name(self) -> str:
        return "write_file"

    @property
    def description(self) -> str:
        return "Write content to a file"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file"},
                "content": {"type": "string", "description": "Content to write"},
                "mode": {"type": "string", "description": "Write mode: 'overwrite' or 'append'", "enum": ["overwrite", "append"]},
            },
            "required": ["path", "content"],
        }

    def execute(self, args: dict) -> dict:
        path = Path(args["path"])
        mode = args.get("mode", "overwrite")
        if mode == "append":
            with open(path, "a") as f:
                f.write(args["content"])
        else:
            path.write_text(args["content"])
        return {"success": True, "data": f"Written {len(args['content'])} bytes to {path}"}