from ficsit.classifier import FailureClassifier
from ficsit.controller import Controller
from ficsit.guardian import Guardian
from ficsit.llm.mock_client import MockLLMClient
from ficsit.models import ChatResult, ToolCall, ValidationResult
from ficsit.tools.base import Tool
from ficsit.tools.registry import ToolRegistry
from ficsit.validators.base import Validator
from ficsit.validators.lint_validator import LintValidator
from ficsit.validators.test_validator import TestValidator


class FakeWriteFileTool(Tool):
    @property
    def name(self) -> str:
        return "write_file"

    @property
    def description(self) -> str:
        return "Fake file writer"

    @property
    def parameters(self) -> dict:
        return {"type": "object", "properties": {}}

    def execute(self, args: dict) -> dict:
        return {"success": True, "data": "File written."}


class FakeRunShellTool(Tool):
    @property
    def name(self) -> str:
        return "run_shell"

    @property
    def description(self) -> str:
        return "Fake shell runner"

    @property
    def parameters(self) -> dict:
        return {"type": "object", "properties": {}}

    def execute(self, args: dict) -> dict:
        return {
            "success": True,
            "data": {"stdout": "2.0\n", "stderr": "", "exit_code": 0},
        }


class FakeDeleteFileTool(Tool):
    @property
    def name(self) -> str:
        return "delete_file"

    @property
    def description(self) -> str:
        return "Fake file deleter"

    @property
    def parameters(self) -> dict:
        return {"type": "object", "properties": {}}

    def execute(self, args: dict) -> dict:
        return {"success": True, "data": f"Deleted {args['path']}"}


class MockFailingValidator(Validator):
    def __init__(self):
        self.call_count = 0

    @property
    def name(self) -> str:
        return "mock"

    def validate(self, artifact: dict) -> ValidationResult:
        self.call_count += 1
        if self.call_count == 1:
            return ValidationResult(
                passed=False,
                validator_name="mock",
                message="AssertionError: expected 2, got 1",
                details={},
            )
        return ValidationResult(
            passed=True,
            validator_name="mock",
            message="All passed",
            details={},
        )

    def parse_output(self, output: str, exit_code: int) -> ValidationResult:
        return ValidationResult(
            passed=True,
            validator_name="mock",
            message="ok",
            details={},
        )


class MockRunTestTool(Tool):
    @property
    def name(self) -> str:
        return "run_test"

    @property
    def description(self) -> str:
        return "Fake pytest runner"

    @property
    def parameters(self) -> dict:
        return {"type": "object", "properties": {}}

    def execute(self, args: dict) -> dict:
        return {"success": True, "data": {"stdout": "failed", "exit_code": 1}}


def test_controller_chat_flow():
    """Controller should route to chat for conversational input."""
    client = MockLLMClient(
        [
            ChatResult(content="Hello! I'm Ficsit, a coding agent harness."),
        ]
    )
    registry = ToolRegistry()
    guardian = Guardian()

    controller = Controller(
        llm=client, registry=registry, guardian=guardian, verbose=False
    )
    result = controller.run("introduce yourself")
    assert result is not None
    assert result.get("intent") == "chat"


def test_controller_routes_ambiguous_operation_question_through_llm_fallback():
    client = MockLLMClient(
        [
            ChatResult(
                content=(
                    '{"intent":"chat","requires_tools":false,'
                    '"confidence":0.97}'
                )
            ),
            ChatResult(content="可以，清理项目不会影响普通对话。"),
        ]
    )
    controller = Controller(client, ToolRegistry(), Guardian())

    result = controller.run("清理项目后你还能正常对话吗？一句话回答。")

    assert result["intent"] == "chat"
    assert result["route_source"] == "llm_fallback"
    assert result["route_confidence"] == 0.97
    assert result["messages"] == [
        {
            "role": "user",
            "content": "清理项目后你还能正常对话吗？一句话回答。",
        },
        {
            "role": "assistant",
            "content": "[chat] 可以，清理项目不会影响普通对话。",
        },
    ]
    assert client.call_count == 2


def test_controller_read_flow():
    """Controller should route to read for code exploration input."""
    client = MockLLMClient(
        [
            ChatResult(content="This file defines the main controller class."),
        ]
    )
    registry = ToolRegistry()
    guardian = Guardian()

    controller = Controller(
        llm=client, registry=registry, guardian=guardian, verbose=False
    )
    result = controller.run("explain the controller code")
    assert result is not None
    assert result.get("intent") == "read"


def test_controller_complete_flow():
    client = MockLLMClient(
        [
            ChatResult(content="UNDERSTOOD: You want a calculator."),
            ChatResult(content="Plan: 1. Create file"),
            ChatResult(content="Done, file created."),
            ChatResult(content="Still no tool call."),
        ]
    )
    registry = ToolRegistry()
    guardian = Guardian()

    controller = Controller(
        llm=client, registry=registry, guardian=guardian, verbose=False
    )
    result = controller.run("create a calculator")
    assert result is not None
    assert result.get("intent") == "coding"


def test_controller_with_retry_count():
    client = MockLLMClient(
        [
            ChatResult(content="UNDERSTOOD: You want a function."),
            ChatResult(content="Plan: 1. Write code"),
            ChatResult(content="Done, code written."),
            ChatResult(content="Still no tool call."),
        ]
    )
    registry = ToolRegistry()
    guardian = Guardian()

    controller = Controller(
        llm=client,
        registry=registry,
        guardian=guardian,
        verbose=False,
        max_retries=3,
    )
    result = controller.run("create a function")
    assert result is not None
    assert result.get("retry_count", 0) >= 0


def test_controller_feedback_loop_correction():
    client = MockLLMClient(
        [
            ChatResult(content="UNDERSTOOD: Write a function."),
            ChatResult(content="Plan: write code."),
            ChatResult(
                content=None,
                tool_calls=[ToolCall(id="call_1", name="run_test", arguments={})],
            ),
            ChatResult(content="Fixed the bug."),
            ChatResult(content="Done after feedback."),
            ChatResult(content="Implemented the requested function and verified it."),
        ]
    )
    registry = ToolRegistry()
    registry.register(MockRunTestTool())
    guardian = Guardian()
    validator = MockFailingValidator()
    classifier = FailureClassifier()

    controller = Controller(
        llm=client,
        registry=registry,
        guardian=guardian,
        validators=[validator],
        classifier=classifier,
        verbose=False,
        max_retries=3,
    )
    result = controller.run("write a function")
    assert result is not None
    assert validator.call_count >= 1


def test_controller_tags_response():
    """Controller should prepend [intent] to the final user-visible response."""
    client = MockLLMClient(
        [
            ChatResult(content="Hello! I'm Ficsit."),
        ]
    )
    registry = ToolRegistry()
    guardian = Guardian()

    controller = Controller(
        llm=client, registry=registry, guardian=guardian, verbose=False
    )
    result = controller.run("introduce yourself")
    last_assistant = next(
        m
        for m in reversed(result["messages"])
        if m["role"] == "assistant" and m.get("content")
    )
    assert last_assistant["content"].startswith("[chat]")


def test_controller_tags_final_coding_report():
    client = MockLLMClient(
        [
            ChatResult(content="UNDERSTOOD: Create a hello world file."),
            ChatResult(content="Plan: Write hello.py."),
            ChatResult(content="Done."),
            ChatResult(content="Still no tool call."),
        ]
    )
    controller = Controller(client, ToolRegistry(), Guardian())

    result = controller.run("write a hello world Python file")

    assistant_messages = [
        message
        for message in result["messages"]
        if message["role"] == "assistant" and message.get("content")
    ]
    assert not assistant_messages[0]["content"].startswith("[coding]")
    assert assistant_messages[-1]["content"].startswith("[coding]")


def test_controller_summarizes_successful_simple_write_without_validation():
    client = MockLLMClient(
        [
            ChatResult(content="UNDERSTOOD: Create hello.py."),
            ChatResult(content="Plan: Write hello.py."),
            ChatResult(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="call_1",
                        name="write_file",
                        arguments={"path": "hello.py", "content": "print('hello')"},
                    )
                ],
            ),
            ChatResult(content="The file has been written."),
            ChatResult(content="Tests were not run."),
            ChatResult(
                content="Created hello.py with a hello world program. No tests were run."
            ),
        ]
    )
    registry = ToolRegistry()
    registry.register(FakeWriteFileTool())
    controller = Controller(client, registry, Guardian(), validators=[object()])

    result = controller.run("write a hello world Python file")

    assert result["unvalidated_completion"] is True
    assert result["task_status"] == "completed"
    assert result["stop_reason"] == "unvalidated_simple_write"
    assert result["messages"][-1]["content"].startswith("[coding] Created hello.py")


def test_controller_summarizes_a_simple_program_test_with_the_model():
    client = MockLLMClient(
        [
            ChatResult(content="UNDERSTOOD: Create average.py."),
            ChatResult(content="Plan: Write average.py and run a sample input."),
            ChatResult(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="write_1",
                        name="write_file",
                        arguments={"path": "average.py", "content": "print(2.0)"},
                    )
                ],
            ),
            ChatResult(content="The file is ready."),
            ChatResult(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="test_1",
                        name="run_shell",
                        arguments={"command": "python CODE/average.py"},
                    )
                ],
            ),
            ChatResult(content="The sample test passed."),
            ChatResult(
                content="Created average.py and verified its sample output is 2.0."
            ),
        ]
    )
    registry = ToolRegistry()
    registry.register(FakeWriteFileTool())
    registry.register(FakeRunShellTool())
    controller = Controller(
        client,
        registry,
        Guardian(),
        validators=[TestValidator(), LintValidator()],
    )

    result = controller.run("write an average program")

    assert result["test_ran"] is True
    assert result["all_validations_passed"] is True
    assert result["written_files"] == ["average.py"]
    assert "validation_missing" not in result
    assert result["messages"][-1]["content"].startswith("[coding] Created average.py")


def test_controller_summarizes_successful_file_deletion():
    client = MockLLMClient(
        [
            ChatResult(content="UNDERSTOOD: Delete average.py."),
            ChatResult(content="Plan: Delete average.py."),
            ChatResult(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="delete_1",
                        name="delete_file",
                        arguments={"path": "average.py"},
                    )
                ],
            ),
            ChatResult(content="The file was deleted."),
            ChatResult(content="Deleted average.py successfully."),
        ]
    )
    registry = ToolRegistry()
    registry.register(FakeDeleteFileTool())
    controller = Controller(client, registry, Guardian(), validators=[object()])

    result = controller.run("删除 average.py")

    assert result["deleted_files"] == ["average.py"]
    assert result["task_status"] == "completed"
    assert result["stop_reason"] == "unvalidated_file_delete"
    assert result["messages"][-1]["content"].startswith("[coding] Deleted average.py")


def test_controller_tags_only_new_message():
    """Tag should be on the new message, not the old one."""
    client = MockLLMClient(
        [
            ChatResult(content="Hello! I'm Ficsit."),
            ChatResult(content="Hi again!"),
        ]
    )
    registry = ToolRegistry()
    guardian = Guardian()

    controller = Controller(
        llm=client, registry=registry, guardian=guardian, verbose=False
    )
    result1 = controller.run("introduce yourself")
    result2 = controller.run("hello again", result1)
    messages = result2["messages"]
    assert messages[1]["content"].startswith("[chat]")
    assert messages[-1]["content"].startswith("[chat]")


def test_controller_continues_clarification_without_rerouting():
    client = MockLLMClient(
        [
            ChatResult(content="CLARIFY: What test framework should I use?"),
            ChatResult(content="UNDERSTOOD: Use pytest."),
            ChatResult(content="Plan: create tests."),
            ChatResult(content="Done."),
            ChatResult(content="Still no tool call."),
        ]
    )
    registry = ToolRegistry()
    guardian = Guardian()

    controller = Controller(llm=client, registry=registry, guardian=guardian)
    result1 = controller.run("create a calculator")
    assert result1["awaiting_clarification"] is True
    assert result1["task_id"] == 1

    result2 = controller.run("pytest", result1)

    assert result2["intent"] == "coding"
    assert result2.get("awaiting_clarification") is False
    assert result2["task_id"] == 1
    assert result2["clarify_attempts"] == 2


def test_controller_starts_new_coding_task_during_clarification():
    client = MockLLMClient(
        [
            ChatResult(content="CLARIFY: What input format should I use?"),
            ChatResult(content="UNDERSTOOD: Create a maximum calculator."),
            ChatResult(content="Plan: Write maximum.py."),
            ChatResult(content="Done."),
            ChatResult(content="Still no tool call."),
        ]
    )
    controller = Controller(client, ToolRegistry(), Guardian())

    first_result = controller.run("create an average calculator")
    first_task_id = first_result["task_id"]
    second_result = controller.run("generate a maximum calculator", first_result)

    assert first_task_id == 1
    assert second_result["task_id"] == 2
    assert second_result["task_request"] == "generate a maximum calculator"


def test_controller_resets_task_state_for_a_fresh_request():
    client = MockLLMClient([ChatResult(content="Hello.")])
    controller = Controller(client, ToolRegistry(), Guardian())
    context = {
        "messages": [{"role": "assistant", "content": "[coding] Old task reply."}],
        "task_id": 4,
        "intent": "coding",
        "clarified_requirements": "Old requirements",
        "plan": "Old plan",
        "feedback": "Old feedback",
        "retry_count": 2,
        "tool_executed": True,
        "artifact": {"test_exit_code": 1},
        "guardian_denied": True,
        "guardian_events": [{"action": "write_file"}],
        "last_validation": object(),
        "last_classification": object(),
        "validation_missing": True,
        "task_incomplete": True,
        "incomplete_reason": "Old task incomplete",
        "all_validations_passed": True,
        "max_retries_exhausted": True,
        "max_tool_calls_reached": True,
    }

    result = controller.run("introduce yourself", context)

    assert result["task_id"] == 5
    assert result["intent"] == "chat"
    assert result["retry_count"] == 0
    assert result["messages"][0]["content"] == "[coding] Old task reply."
    for key in (
        "clarified_requirements",
        "plan",
        "feedback",
        "tool_executed",
        "artifact",
        "guardian_denied",
        "guardian_events",
        "last_validation",
        "last_classification",
        "validation_missing",
        "task_incomplete",
        "incomplete_reason",
        "all_validations_passed",
        "max_retries_exhausted",
        "max_tool_calls_reached",
    ):
        assert key not in result


def test_controller_reports_loop_limit_as_a_terminal_outcome():
    client = MockLLMClient([])
    controller = Controller(client, ToolRegistry(), Guardian())

    result = controller.run("introduce yourself", {"messages": [], "max_loop": 0})

    assert result["turn_status"] == "limit_reached"
    assert result["task_status"] == "failed"
    assert result["stop_reason"] == "max_loop_reached"


def test_controller_status_query_preserves_recent_task_without_calling_llm():
    client = MockLLMClient([])
    controller = Controller(client, ToolRegistry(), Guardian())
    context = {
        "messages": [],
        "task_id": 7,
        "task_request": "create average.py",
        "intent": "coding",
        "task_status": "completed",
        "stop_reason": "validated",
        "loop_count": 9,
        "executed_tools": ["write_file", "run_shell"],
        "written_files": ["average.py"],
        "test_command": "python CODE/average.py",
        "artifact": {"test_exit_code": 0},
    }

    result = controller.run("报告进度，创建到哪了？", context)

    assert client.call_count == 0
    assert result["task_id"] == 7
    assert result["task_request"] == "create average.py"
    assert result["intent"] == "coding"
    assert result["task_status"] == "completed"
    assert result["loop_count"] == 9
    assert result["messages"][-1]["content"].startswith("[status] 任务 #7")
