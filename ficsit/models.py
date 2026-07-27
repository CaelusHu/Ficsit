from dataclasses import dataclass, field


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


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
    raw: str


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
