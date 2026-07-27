import subprocess
from ficsit.tools.base import Tool


class RunShellTool(Tool):
    @property
    def name(self) -> str:
        return "run_shell"

    @property
    def description(self) -> str:
        return "Execute a shell command"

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
        try:
            result = subprocess.run(
                args["command"], shell=True, capture_output=True, text=True, timeout=timeout
            )
            return {
                "success": True,
                "data": {"stdout": result.stdout, "stderr": result.stderr, "exit_code": result.returncode},
            }
        except subprocess.TimeoutExpired:
            return {"success": False, "error": f"Command timed out after {timeout}s"}
        except Exception as e:
            return {"success": False, "error": str(e)}