import json

from ficsit.classifier import FailureClassifier
from ficsit.guardian import Guardian
from ficsit.llm.mock_client import MockLLMClient
from ficsit.models import ChatResult, ToolCall
from ficsit.states.base import State
from ficsit.states.chat import ChatState
from ficsit.states.clarify import ClarifyState
from ficsit.states.execute import ExecuteState
from ficsit.states.plan import PlanState
from ficsit.states.read import ReadState
from ficsit.states.report import ReportState
from ficsit.states.route import RouteState
from ficsit.states.status import StatusState
from ficsit.states.verify import VerifyState
from ficsit.tools.base import Tool
from ficsit.tools.list_dir import ListDirTool
from ficsit.tools.read_file import ReadFileTool
from ficsit.tools.registry import ToolRegistry
from ficsit.validators.test_validator import TestValidator


class RecordingLLMClient(MockLLMClient):
    def __init__(self, responses: list[ChatResult]):
        super().__init__(responses)
        self.calls = []

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> ChatResult:
        self.calls.append([dict(message) for message in messages])
        return super().chat(messages, tools)


class FakeRunTestTool(Tool):
    @property
    def name(self) -> str:
        return "run_test"

    @property
    def description(self) -> str:
        return "Fake test runner"

    @property
    def parameters(self) -> dict:
        return {"type": "object", "properties": {}}

    def execute(self, args: dict) -> dict:
        return {"success": False, "data": {"stdout": "runner failed"}}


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
            "data": {"stdout": "average: 2.0", "stderr": "", "exit_code": 0},
        }


class ExplodingTool(Tool):
    @property
    def name(self) -> str:
        return "exploding_tool"

    @property
    def description(self) -> str:
        return "Tool that raises an exception"

    @property
    def parameters(self) -> dict:
        return {"type": "object", "properties": {}}

    def execute(self, args: dict) -> dict:
        raise RuntimeError("unexpected failure")


def test_state_is_abstract():
    import inspect

    assert inspect.isabstract(State)


def test_clarify_state_transition():
    client = MockLLMClient(
        [
            ChatResult(
                content="UNDERSTOOD: You want a calculator that supports add, subtract, multiply, divide."
            )
        ]
    )
    state = ClarifyState(client)
    result = state.run({"user_input": "make a calculator", "messages": []})
    assert result == "plan"


def test_clarify_state_reasks():
    client = MockLLMClient(
        [ChatResult(content="CLARIFY: What operations do you need?")]
    )
    state = ClarifyState(client)
    context = {"user_input": "make a calculator", "messages": []}
    result = state.run(context)
    assert result == "idle"
    assert context["awaiting_clarification"] is True
    assert context["turn_status"] == "waiting_for_user"
    assert context["task_status"] == "waiting_for_user"


def test_clarify_state_proceeds_when_model_omits_protocol_marker():
    client = MockLLMClient([ChatResult(content="I will create the requested file.")])
    state = ClarifyState(client)
    context = {
        "user_input": "write a hello world program",
        "task_request": "write a hello world program",
        "messages": [],
    }

    result = state.run(context)

    assert result == "plan"
    assert context["awaiting_clarification"] is False
    assert context["clarified_requirements"] == "write a hello world program"


def test_plan_state_transition():
    client = MockLLMClient(
        [ChatResult(content="Plan: 1. Create file 2. Write tests 3. Implement")]
    )
    state = PlanState(client)
    result = state.run({"user_input": "make a calculator", "messages": []})
    assert result == "execute"


def test_execute_state_no_tool_call():
    client = MockLLMClient([ChatResult(content="Done. I've completed the task.")])
    registry = ToolRegistry()
    guardian = Guardian()
    state = ExecuteState(client, registry, guardian)
    result = state.run({"messages": [], "max_tool_calls": 10})
    assert result == "verify"


def test_execute_state_retries_once_when_coding_has_not_called_a_tool():
    client = RecordingLLMClient(
        [
            ChatResult(content="I will create the file."),
            ChatResult(
                content=None,
                tool_calls=[
                    ToolCall(id="call_1", name="list_dir", arguments={"path": "."})
                ],
            ),
            ChatResult(content="Done."),
        ]
    )
    registry = ToolRegistry()
    registry.register(ListDirTool())
    state = ExecuteState(client, registry, Guardian())

    result = state.run({"intent": "coding", "messages": [], "max_tool_calls": 10})

    assert result == "verify"
    assert len(client.calls) == 3
    assert any(
        (message.get("content") or "").startswith("No tool has been called")
        for message in client.calls[1]
    )


def test_execute_state_requires_a_simple_test_after_writing_a_file():
    context = {
        "intent": "coding",
        "tool_executed": True,
        "successful_tools": ["write_file"],
    }

    reminder = ExecuteState._next_tool_reminder(context)

    assert reminder is not None
    assert "Run a simple representative test" in reminder
    assert context["simple_test_reminder_sent"] is True


def test_execute_state_records_run_shell_as_a_test_result():
    client = MockLLMClient(
        [
            ChatResult(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="call_1",
                        name="run_shell",
                        arguments={"command": "python CODE/average.py"},
                    )
                ],
            ),
            ChatResult(content="The sample run succeeded."),
        ]
    )
    registry = ToolRegistry()
    registry.register(FakeRunShellTool())
    state = ExecuteState(client, registry, Guardian())
    context = {"intent": "coding", "messages": [], "max_tool_calls": 10}

    result = state.run(context)

    assert result == "verify"
    assert context["test_ran"] is True
    assert context["test_command"] == "python CODE/average.py"
    assert context["artifact"]["test_exit_code"] == 0


def test_execute_state_stops_when_tool_call_limit_is_reached():
    client = MockLLMClient(
        [
            ChatResult(
                content=None,
                tool_calls=[ToolCall(id="call_1", name="list_dir", arguments={})],
            )
        ]
    )
    state = ExecuteState(client, ToolRegistry(), Guardian())
    context = {"messages": [], "max_tool_calls": 0}

    result = state.run(context)

    assert result == "report"
    assert context["max_tool_calls_reached"] is True


def test_execute_state_returns_results_for_tool_calls_over_the_limit():
    client = MockLLMClient(
        [
            ChatResult(
                content=None,
                tool_calls=[
                    ToolCall(id="call_1", name="list_dir", arguments={}),
                    ToolCall(id="call_2", name="list_dir", arguments={}),
                ],
            )
        ]
    )
    state = ExecuteState(client, ToolRegistry(), Guardian())
    context = {"messages": [], "max_tool_calls": 1}

    result = state.run(context)

    assert result == "report"
    tool_messages = [
        message for message in context["messages"] if message["role"] == "tool"
    ]
    assert len(tool_messages) == 2
    assert json.loads(tool_messages[-1]["content"])["error_type"] == "tool_call_limit"


def test_execute_state_records_assistant_tool_call_before_tool_result():
    client = RecordingLLMClient(
        [
            ChatResult(
                content=None,
                tool_calls=[
                    ToolCall(id="call_1", name="list_dir", arguments={"path": "."})
                ],
            ),
            ChatResult(content="Done."),
        ]
    )
    registry = ToolRegistry()
    registry.register(ListDirTool())
    guardian = Guardian()
    state = ExecuteState(client, registry, guardian)

    result = state.run({"messages": [], "max_tool_calls": 10})

    assert result == "verify"
    second_call_messages = client.calls[1]
    assistant_index = next(
        i for i, msg in enumerate(second_call_messages) if msg["role"] == "assistant"
    )
    tool_index = next(
        i for i, msg in enumerate(second_call_messages) if msg["role"] == "tool"
    )
    assert assistant_index < tool_index
    assert second_call_messages[assistant_index]["tool_calls"][0]["id"] == "call_1"
    assert second_call_messages[tool_index]["tool_call_id"] == "call_1"


def test_execute_state_injects_plan_and_feedback_into_model_context():
    client = RecordingLLMClient(
        [ChatResult(content="Done."), ChatResult(content="Still no tool call.")]
    )
    state = ExecuteState(client, ToolRegistry(), Guardian())

    result = state.run(
        {
            "intent": "coding",
            "messages": [],
            "plan": "Create the requested module.",
            "feedback": "Run the test suite before reporting completion.",
            "retry_count": 1,
        }
    )

    assert result == "verify"
    system_content = client.calls[0][0]["content"]
    assert "Active plan: Create the requested module." in system_content
    assert "Latest validation feedback" in system_content
    assert client.calls[0][-1]["content"] == "Execute the active plan."


def test_execute_state_missing_run_test_exit_code_defaults_to_failure():
    client = MockLLMClient(
        [
            ChatResult(
                content=None,
                tool_calls=[ToolCall(id="call_1", name="run_test", arguments={})],
            ),
            ChatResult(content="Done."),
        ]
    )
    registry = ToolRegistry()
    registry.register(FakeRunTestTool())
    guardian = Guardian()
    state = ExecuteState(client, registry, guardian)
    context = {"messages": [], "max_tool_calls": 10}

    result = state.run(context)

    assert result == "verify"
    assert context["artifact"]["test_exit_code"] == 1


def test_execute_state_returns_invalid_arguments_as_tool_result():
    client = RecordingLLMClient(
        [
            ChatResult(
                content=None,
                tool_calls=[
                    ToolCall(id="call_1", name="list_dir", arguments="not json")
                ],
            ),
            ChatResult(content="I need valid arguments before I can continue."),
        ]
    )
    state = ExecuteState(client, ToolRegistry(), Guardian())
    context = {"messages": [], "max_tool_calls": 10}

    result = state.run(context)

    assert result == "verify"
    tool_result = json.loads(client.calls[1][-1]["content"])
    assert tool_result["error_type"] == "invalid_arguments"


def test_execute_state_recovers_from_tool_exception():
    client = RecordingLLMClient(
        [
            ChatResult(
                content=None,
                tool_calls=[ToolCall(id="call_1", name="exploding_tool", arguments={})],
            ),
            ChatResult(content="The tool failed, so I cannot complete the task."),
        ]
    )
    registry = ToolRegistry()
    registry.register(ExplodingTool())
    state = ExecuteState(client, registry, Guardian())

    result = state.run({"messages": [], "max_tool_calls": 10})

    assert result == "verify"
    tool_result = json.loads(client.calls[1][-1]["content"])
    assert tool_result["error_type"] == "RuntimeError"


def test_report_state():
    state = ReportState()
    result = state.run({"user_input": "done", "messages": []})
    assert result == "idle"


def test_route_chat():
    state = RouteState()
    result = state.run({"user_input": "introduce yourself", "messages": []})
    assert result == "chat"


def test_route_read():
    state = RouteState()
    result = state.run({"user_input": "explain this code", "messages": []})
    assert result == "read"


def test_route_coding():
    state = RouteState()
    result = state.run({"user_input": "create a calculator", "messages": []})
    assert result == "clarify"


def test_route_file_deletion_and_directory_queries():
    state = RouteState()

    assert state.run({"user_input": "先清空CODE里有关平均数的文件"}) == "clarify"
    assert state.run({"user_input": "先查一下code文件夹里有什么文件"}) == "read"
    assert state.run({"user_input": "查一下 e2e_delete_average_target.py"}) == "read"
    assert (
        state.run({"user_input": "核对 app.py 的异常处理，以实际文件内容为准"})
        == "read"
    )


def test_route_status_query_takes_priority_over_coding_keywords():
    state = RouteState()
    result = state.run({"user_input": "报告进度，创建到哪去了", "messages": []})
    assert result == "status"


def test_status_state_formats_structured_task_data():
    state = StatusState()
    context = {
        "user_input": "报告进度",
        "messages": [],
        "task_id": 3,
        "task_request": "create average.py",
        "intent": "coding",
        "task_status": "completed",
        "stop_reason": "validated",
        "executed_tools": ["write_file", "run_shell"],
        "written_files": ["average.py"],
        "deleted_files": ["old_average.py"],
        "test_command": "python CODE/average.py",
        "artifact": {"test_exit_code": 0},
    }

    result = state.run(context)

    assert result == "idle"
    content = context["messages"][-1]["content"]
    assert "任务 #3" in content
    assert "已写入文件：average.py" in content
    assert "已删除文件：old_average.py" in content
    assert "测试：通过（exit code 0）" in content
    assert "测试命令：python CODE/average.py" in content


def test_route_does_not_treat_status_in_a_filename_as_a_status_query():
    state = RouteState()
    result = state.run(
        {"user_input": "generate e2e_status_square.py and test it", "messages": []}
    )

    assert result == "clarify"


def test_route_treats_test_requests_as_coding_tasks():
    state = RouteState()

    assert state.run({"user_input": "测试 app.py", "messages": []}) == "clarify"
    assert state.run({"user_input": "test app.py", "messages": []}) == "clarify"
    assert state.is_coding_request("pytest") is False


def test_route_negated_coding_zh():
    state = RouteState()
    result = state.run({"user_input": "我不想写代码", "messages": []})
    assert result == "chat"


def test_route_negated_coding_en():
    state = RouteState()
    result = state.run({"user_input": "don't create any files", "messages": []})
    assert result == "chat"


def test_route_negated_coding_zh2():
    state = RouteState()
    result = state.run({"user_input": "无需修改任何东西", "messages": []})
    assert result == "chat"


def test_route_negated_read():
    state = RouteState()
    result = state.run({"user_input": "不要解释", "messages": []})
    assert result == "chat"


def test_route_uses_llm_fallback_for_ambiguous_operation_language():
    client = MockLLMClient(
        [
            ChatResult(
                content=(
                    '{"intent":"chat","requires_tools":false,'
                    '"confidence":0.98}'
                )
            )
        ]
    )
    state = RouteState(client)
    context = {
        "user_input": "清理项目后你还能正常对话吗？一句话回答。",
        "task_request": "清理项目后你还能正常对话吗？一句话回答。",
        "messages": [],
    }

    result = state.run(context)

    assert result == "chat"
    assert context["intent"] == "chat"
    assert context["route_source"] == "llm_fallback"
    assert context["route_confidence"] == 0.98
    assert context["route_requires_tools"] is False
    assert client.call_count == 1
    assert context["messages"] == []


def test_route_keeps_clear_requests_deterministic_without_llm():
    client = MockLLMClient([])
    state = RouteState(client)

    assert state.run({"user_input": "请修改 app.py", "messages": []}) == "clarify"
    assert state.run({"user_input": "删除 old.py", "messages": []}) == "clarify"
    assert state.run({"user_input": "读取 app.py", "messages": []}) == "read"
    assert state.run({"user_input": "你好，介绍一下自己", "messages": []}) == "chat"
    assert client.call_count == 0


def test_route_llm_fallback_can_choose_read_or_coding():
    read_client = MockLLMClient(
        [
            ChatResult(
                content='{"intent":"read","requires_tools":true,"confidence":0.9}'
            )
        ]
    )
    coding_client = MockLLMClient(
        [
            ChatResult(
                content=(
                    '{"intent":"coding","requires_tools":true,'
                    '"confidence":0.91}'
                )
            )
        ]
    )

    read_context = {"user_input": "刚才修改了哪些文件？", "messages": []}
    coding_context = {"user_input": "修改这个文件可以吗？", "messages": []}

    assert RouteState(read_client).run(read_context) == "read"
    assert RouteState(coding_client).run(coding_context) == "clarify"
    assert read_context["intent"] == "read"
    assert coding_context["intent"] == "coding"


def test_route_llm_fallback_defaults_to_chat_on_low_confidence_or_bad_json():
    low_confidence = RouteState(
        MockLLMClient(
            [
                ChatResult(
                    content=(
                        '{"intent":"coding","requires_tools":true,'
                        '"confidence":0.6}'
                    )
                )
            ]
        )
    )
    malformed = RouteState(MockLLMClient([ChatResult(content="coding")]))
    low_context = {"user_input": "清理是什么意思？", "messages": []}
    malformed_context = {"user_input": "清理是什么意思？", "messages": []}

    assert low_confidence.run(low_context) == "chat"
    assert malformed.run(malformed_context) == "chat"
    assert low_context["route_source"] == "llm_fallback_low_confidence"
    assert malformed_context["route_source"] == "llm_fallback_low_confidence"


def test_route_llm_fallback_rejects_inconsistent_tool_requirement():
    state = RouteState(
        MockLLMClient(
            [
                ChatResult(
                    content=(
                        '{"intent":"coding","requires_tools":false,'
                        '"confidence":0.99}'
                    )
                )
            ]
        )
    )
    context = {"user_input": "继续处理这个问题", "messages": []}

    assert state.run(context) == "chat"
    assert context["route_source"] == "llm_fallback_low_confidence"
    assert context["route_requires_tools"] is False


def test_chat_state():
    client = MockLLMClient([ChatResult(content="Hello! I'm Ficsit.")])
    state = ChatState(client)
    context = {"user_input": "introduce yourself", "messages": []}
    result = state.run(context)
    assert result == "idle"
    assert context["turn_status"] == "answered"
    assert context["task_status"] == "completed"


def test_read_state_no_tool_call():
    client = MockLLMClient([ChatResult(content="This file contains...")])
    registry = ToolRegistry()
    guardian = Guardian()
    state = ReadState(client, registry, guardian)
    result = state.run({"user_input": "explain this file", "messages": []})
    assert result == "idle"


def test_read_state_retries_with_a_tool_when_model_only_talks(tmp_path):
    client = RecordingLLMClient(
        [
            ChatResult(content="I cannot inspect the directory."),
            ChatResult(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="call_1",
                        name="list_dir",
                        arguments={"path": str(tmp_path)},
                    )
                ],
            ),
            ChatResult(content="The directory is empty."),
        ]
    )
    registry = ToolRegistry()
    registry.register(ListDirTool())
    state = ReadState(client, registry, Guardian())

    result = state.run({"user_input": "查一下目录", "messages": []})

    assert result == "idle"
    assert len(client.calls) == 3
    assert any(
        message.get("content", "").startswith("Use an appropriate read-only tool")
        for message in client.calls[1]
    )
    assert client.calls[2][-1]["role"] == "tool"


def test_read_state_supports_multiple_tool_rounds(tmp_path):
    source = tmp_path / "example.py"
    source.write_text("print('hello')")
    client = RecordingLLMClient(
        [
            ChatResult(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="list_1",
                        name="list_dir",
                        arguments={"path": str(tmp_path)},
                    )
                ],
            ),
            ChatResult(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="read_1",
                        name="read_file",
                        arguments={"path": str(source)},
                    )
                ],
            ),
            ChatResult(content="example.py prints hello."),
        ]
    )
    registry = ToolRegistry()
    registry.register(ListDirTool())
    registry.register(ReadFileTool())
    state = ReadState(client, registry, Guardian())
    context = {"user_input": "explain every file", "messages": []}

    result = state.run(context)

    assert result == "idle"
    assert len(client.calls) == 3
    assert client.calls[1][-1]["tool_call_id"] == "list_1"
    assert client.calls[2][-1]["tool_call_id"] == "read_1"
    assert context["messages"][-1]["content"] == "example.py prints hello."


def test_read_state_recovers_from_unknown_tool():
    client = RecordingLLMClient(
        [
            ChatResult(
                content=None,
                tool_calls=[ToolCall(id="call_1", name="not_a_tool", arguments={})],
            ),
            ChatResult(content="That tool is unavailable."),
        ]
    )
    state = ReadState(client, ToolRegistry(), Guardian())

    result = state.run({"user_input": "inspect the project", "messages": []})

    assert result == "idle"
    tool_result = json.loads(client.calls[1][-1]["content"])
    assert tool_result["error_type"] == "unknown_tool"


def test_guardian_denied_flag():
    """Verify that guard_result.intercepted with deny sets guardian_denied."""
    client = MockLLMClient(
        [
            ChatResult(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="call_1",
                        name="write_file",
                        arguments='{"path":"/etc/hosts","content":"x"}',
                    )
                ],
            ),
            ChatResult(content="I attempted to write but it was blocked."),
        ]
    )
    registry = ToolRegistry()
    guardian = Guardian()
    state = ExecuteState(client, registry, guardian)
    context = {"messages": [], "max_tool_calls": 10}
    result = state.run(context)
    assert result == "verify"
    assert context.get("guardian_denied") == True


def test_report_guardian_denied():
    state = ReportState()
    context = {"guardian_denied": True, "messages": []}
    result = state.run(context)
    assert result == "idle"
    last_msg = context["messages"][-1]["content"]
    assert "blocked" in last_msg.lower() or "Guardian" in last_msg
    assert context["turn_status"] == "blocked"
    assert context["task_status"] == "blocked"


def test_report_tool_call_limit_is_terminal():
    state = ReportState()
    context = {"max_tool_calls_reached": True, "messages": []}

    result = state.run(context)

    assert result == "idle"
    assert context["turn_status"] == "limit_reached"
    assert context["task_status"] == "failed"
    assert context["stop_reason"] == "max_tool_calls_reached"


def test_verify_marks_coding_without_tools_incomplete():
    state = VerifyState([], classifier=None)
    context = {"intent": "coding", "messages": []}
    result = state.run(context)
    assert result == "report"
    assert context["task_incomplete"] is True


def test_report_task_incomplete():
    state = ReportState()
    context = {"task_incomplete": True, "messages": []}
    result = state.run(context)
    assert result == "idle"
    assert "not completed" in context["messages"][-1]["content"].lower()
    assert context["turn_status"] == "failed"
    assert context["task_status"] == "failed"


def test_verify_marks_coding_without_artifact_unvalidated():
    state = VerifyState([object()], classifier=None)
    context = {"intent": "coding", "tool_executed": True, "messages": []}
    result = state.run(context)
    assert result == "report"
    assert context["validation_missing"] is True


def test_verify_allows_successful_simple_write_without_validation():
    state = VerifyState([object()], classifier=None)
    context = {
        "intent": "coding",
        "tool_executed": True,
        "successful_tools": ["write_file"],
        "messages": [],
    }

    result = state.run(context)

    assert result == "summarize"
    assert context["unvalidated_completion"] is True


def test_verify_requires_validation_after_non_write_tool():
    state = VerifyState([object()], classifier=None)
    context = {
        "intent": "coding",
        "tool_executed": True,
        "successful_tools": ["run_shell"],
        "messages": [],
    }

    result = state.run(context)

    assert result == "report"
    assert context["validation_missing"] is True


def test_verify_summarizes_a_final_test_failure():
    state = VerifyState(
        [TestValidator()], classifier=FailureClassifier(), max_retries=0
    )
    context = {
        "intent": "coding",
        "tool_executed": True,
        "artifact": {"test_output": "FAILED", "test_exit_code": 1},
        "messages": [],
    }

    result = state.run(context)

    assert result == "summarize"
    assert context["max_retries_exhausted"] is True


def test_report_validation_missing():
    state = ReportState()
    context = {"validation_missing": True, "messages": []}
    result = state.run(context)
    assert result == "idle"
    assert "no validation result" in context["messages"][-1]["content"].lower()
