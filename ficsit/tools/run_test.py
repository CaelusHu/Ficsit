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
        command = ["pytest"]
        if args.get("path"):
            try:
                command.append(self.resolve_command_path(args["path"]))
            except ValueError as error:
                return self.path_error(error)
        if args.get("args"):
            try:
                command.extend(self.split_arguments(args["args"]))
            except ValueError:
                return {
                    "success": False,
                    "error": "Test arguments contain invalid shell quoting.",
                    "error_type": "invalid_arguments",
                }
        command.append("-v")
        return self._run(command, timeout=60, shell=False)
