import shlex
import subprocess

from ficsit.tools.workspace import WorkspaceTool


class RunShellTool(WorkspaceTool):
    @property
    def name(self) -> str:
        return "run_shell"

    @property
    def description(self) -> str:
        return "Execute a shell command with the active workspace as its working directory"

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Shell command to execute"},
                "timeout": {"type": "integer", "description": "Timeout in seconds"},
            },
            "required": ["command"],
        }

    def execute(self, args: dict) -> dict:
        timeout = args.get("timeout", 30)
        return self._run(args["command"], timeout=timeout, shell=True)

    def _run(
        self, command: str | list[str], timeout: int, shell: bool
    ) -> dict:
        try:
            result = subprocess.run(
                command,
                shell=shell,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=self.workspace_root,
                check=False,
            )
            return {
                "success": True,
                "data": {
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                    "exit_code": result.returncode,
                },
            }
        except subprocess.TimeoutExpired:
            return {"success": False, "error": f"Command timed out after {timeout}s"}
        except OSError as error:
            return {"success": False, "error": str(error)}

    def resolve_command_path(self, raw_path: str) -> str:
        resolved = self.resolve_path(raw_path)
        return str(resolved.relative_to(self.workspace_root))

    @staticmethod
    def split_arguments(raw_arguments: str) -> list[str]:
        return shlex.split(raw_arguments)
