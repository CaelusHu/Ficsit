import json
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict | str


@dataclass
class Message:
    role: str
    content: str | None = None
    tool_calls: list[ToolCall] | None = None
    tool_call_id: str | None = None


@dataclass
class Action:
    tool_name: str
    arguments: dict
    raw: str | dict


@dataclass
class GuardResult:
    intercepted: bool
    intercept: str | None = None
    reason: str | None = None
    modified_action: Action | None = None


@dataclass
class ValidationResult:
    passed: bool
    validator_name: str
    message: str
    details: dict = field(default_factory=dict)


@dataclass
class ClassifierResult:
    failure_type: str
    confidence: float
    suggestion: str | None = None


@dataclass
class MemorySummary:
    session_id: str
    timestamp: str
    project: str
    summary: str
    decisions: list[str]
    completed_tasks: list[str]
    pending_tasks: list[str]
    conventions: list[str]


@dataclass
class ChatResult:
    content: str | None
    tool_calls: list[ToolCall] | None = None
    usage: dict | None = None
    reasoning_content: str | None = field(default=None, repr=False)

    def has_tool_markup(self) -> bool:
        """Identify leaked tool syntax without interpreting it as an action."""
        text = (self.content or "").replace("｜", "|")
        return "<||DSML||" in text or "<tool_call>" in text

    def assistant_message(self, *, include_tools: bool = False) -> dict:
        """Keep provider metadata with its assistant turn for subsequent tool calls."""
        message = {"role": "assistant", "content": self.content or ""}
        if self.reasoning_content:
            message["reasoning_content"] = self.reasoning_content
        if include_tools and self.tool_calls:
            message["content"] = self.content
            message["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.name,
                        "arguments": (
                            call.arguments
                            if isinstance(call.arguments, str)
                            else json.dumps(call.arguments, ensure_ascii=False)
                        ),
                    },
                }
                for call in self.tool_calls
            ]
        return message
