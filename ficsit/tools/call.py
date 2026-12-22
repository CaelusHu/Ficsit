import json


def parse_tool_arguments(raw: object) -> tuple[dict | None, dict | None]:
    """Parse model-supplied tool arguments without exposing their raw contents."""
    if isinstance(raw, str):
        try:
            arguments = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return None, {
                "success": False,
                "error": "Tool arguments must be valid JSON.",
                "error_type": "invalid_arguments",
            }
    else:
        arguments = raw

    if not isinstance(arguments, dict):
        return None, {
            "success": False,
            "error": "Tool arguments must be a JSON object.",
            "error_type": "invalid_arguments",
        }

    for field in ("path", "command", "content", "args", "pattern", "include"):
        if field in arguments and not isinstance(arguments[field], str):
            return None, {
                "success": False,
                "error": f"Tool argument '{field}' must be a string.",
                "error_type": "invalid_arguments",
            }
    return arguments, None
