from ficsit.models import (
    Action,
    ChatResult,
    ClassifierResult,
    GuardResult,
    MemorySummary,
    Message,
    ToolCall,
    ValidationResult,
)


def test_message_creation():
    msg = Message(role="user", content="hello")
    assert msg.role == "user"
    assert msg.content == "hello"
    assert msg.tool_calls is None


def test_tool_call_creation():
    tc = ToolCall(id="call_1", name="read_file", arguments={"path": "test.py"})
    assert tc.id == "call_1"
    assert tc.name == "read_file"
    assert tc.arguments == {"path": "test.py"}


def test_action_creation():
    action = Action(tool_name="run_shell", arguments={"command": "ls"}, raw="")
    assert action.tool_name == "run_shell"


def test_guard_result_deny():
    result = GuardResult(intercepted=True, intercept="deny", reason="dangerous command")
    assert result.intercepted is True
    assert result.intercept == "deny"


def test_validation_result():
    result = ValidationResult(
        passed=True, validator_name="test", message="ok", details={}
    )
    assert result.passed is True


def test_classifier_result():
    result = ClassifierResult(
        failure_type="TEST_FAIL", confidence=0.95, suggestion="fix assertion"
    )
    assert result.failure_type == "TEST_FAIL"


def test_memory_summary():
    summary = MemorySummary(
        session_id="001",
        timestamp="2026-01-01T00:00:00Z",
        project="/test",
        summary="did work",
        decisions=["use pytest"],
        completed_tasks=["task1"],
        pending_tasks=["task2"],
        conventions=["use type hints"],
    )
    assert summary.session_id == "001"
    assert len(summary.decisions) == 1


def test_chat_result():
    result = ChatResult(content="hello", tool_calls=None, usage={"total_tokens": 10})
    assert result.content == "hello"
    assert result.usage["total_tokens"] == 10
