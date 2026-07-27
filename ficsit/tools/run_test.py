from ficsit.tools.run_shell import RunShellTool


class RunTestTool(RunShellTool):
    @property
    def name(self) -> str:
        return "run_test"

    @property
    def description(self) -> str:
        return "Run tests using pytest"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Test file or directory path"},
                "args": {"type": "string", "description": "Additional pytest args"},
            },
            "required": [],
        }

    def execute(self, args: dict) -> dict:
        cmd = "pytest"
        if args.get("path"):
            cmd += f" {args['path']}"
        if args.get("args"):
            cmd += f" {args['args']}"
        cmd += " -v"
        return super().execute({"command": cmd, "timeout": 60})