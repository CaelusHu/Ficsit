from ficsit.tools.base import Tool


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool):
        self._tools[tool.name] = tool

    def execute(self, name: str, args: dict) -> dict:
        if name not in self._tools:
            return {
                "success": False,
                "error": "Requested tool is not available.",
                "error_type": "unknown_tool",
            }

        try:
            result = self._tools[name].execute(args)
        except Exception as exc:  # noqa: BLE001 - preserve the agent loop on tool failure.
            return {
                "success": False,
                "error": "Tool execution failed unexpectedly.",
                "error_type": type(exc).__name__,
            }

        if not isinstance(result, dict):
            return {
                "success": False,
                "error": "Tool returned an invalid result.",
                "error_type": "invalid_tool_result",
            }
        return result

    def list_tools(self) -> list[dict]:
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                },
            }
            for tool in self._tools.values()
        ]
