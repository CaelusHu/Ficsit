from ficsit.controller import Controller
from ficsit.guardian import Guardian
from ficsit.llm.errors import LLMConnectionError
from ficsit.llm.mock_client import MockLLMClient
from ficsit.models import ChatResult
from ficsit.repl import REPL
from ficsit.tools.registry import ToolRegistry


class StatusMockLLMClient(MockLLMClient):
    def __init__(self, responses: list[ChatResult]):
        super().__init__(responses)
        self.status_callback = None

    def set_status_callback(self, callback) -> None:
        self.status_callback = callback

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> ChatResult:
        self.status_callback("connecting")
        self.status_callback("thinking")
        self.status_callback("connecting")
        self.status_callback("thinking")
        return super().chat(messages, tools)


class FailingLLMClient(MockLLMClient):
    def __init__(self):
        super().__init__([])

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> ChatResult:
        raise LLMConnectionError()


def test_repl_process_command():
    client = MockLLMClient([ChatResult(content="ok")])
    controller = Controller(client, ToolRegistry(), Guardian(), verbose=False)
    repl = REPL(controller)
    assert repl.process_command("/help") == "show_help"
    assert repl.process_command("/status") == "show_status"
    assert repl.process_command("/exit") == "exit"
    assert repl.process_command("/unknown") == "unknown"


def test_repl_handle_input():
    client = MockLLMClient(
        [
            ChatResult(content="UNDERSTOOD: create calculator"),
            ChatResult(content="Plan done."),
            ChatResult(content="Done."),
        ]
    )
    controller = Controller(client, ToolRegistry(), Guardian(), verbose=False)
    repl = REPL(controller)
    result = repl.handle_input("create a calculator")
    assert result is not None


def test_repl_shows_connection_and_thinking_status(capsys):
    client = StatusMockLLMClient([ChatResult(content="Hello.")])
    controller = Controller(client, ToolRegistry(), Guardian(), verbose=False)
    repl = REPL(controller)

    repl.handle_input("hello")

    output = capsys.readouterr().out
    assert output.count("Connecting...") == 1
    assert output.count("Thinking...") == 1
    assert client.status_callback is None


def test_repl_shows_one_status_pair_when_route_fallback_adds_an_llm_call(capsys):
    client = StatusMockLLMClient(
        [
            ChatResult(
                content=(
                    '{"intent":"chat","requires_tools":false,'
                    '"confidence":0.99}'
                )
            ),
            ChatResult(content="可以正常对话。"),
        ]
    )
    repl = REPL(Controller(client, ToolRegistry(), Guardian(), verbose=False))

    result = repl.handle_input("清理项目后你还能正常对话吗？")

    output = capsys.readouterr().out
    assert output.count("Connecting...") == 1
    assert output.count("Thinking...") == 1
    assert result["messages"][-1]["content"] == "[chat] 可以正常对话。"
    assert client.call_count == 2


def test_repl_retains_context_after_connection_error():
    controller = Controller(
        FailingLLMClient(), ToolRegistry(), Guardian(), verbose=False
    )
    repl = REPL(controller)

    result = repl.handle_input("hello")

    assert repl.context is result
    assert result["task_status"] == "active"
    assert result["turn_status"] == "waiting_for_user"
    assert result["stop_reason"] == "llm_unavailable"
    assert "retained" in result["messages"][-1]["content"]


def test_repl_status_command_reports_recent_task_without_calling_llm(capsys):
    client = MockLLMClient([])
    repl = REPL(Controller(client, ToolRegistry(), Guardian(), verbose=False))
    repl.context = {
        "messages": [],
        "task_id": 2,
        "task_request": "test square.py",
        "intent": "coding",
        "task_status": "completed",
        "stop_reason": "validated",
        "artifact": {"test_exit_code": 0},
        "test_command": "python CODE/square.py",
    }

    repl.show_status()

    output = capsys.readouterr().out
    assert "[status] 任务 #2" in output
    assert "测试：通过（exit code 0）" in output
    assert client.call_count == 0


def test_natural_status_query_reports_retained_llm_error(capsys):
    client = MockLLMClient([])
    repl = REPL(Controller(client, ToolRegistry(), Guardian(), verbose=False))
    repl.context = {
        "messages": [],
        "task_id": 4,
        "task_request": "test square.py",
        "intent": "coding",
        "task_status": "active",
        "stop_reason": "llm_unavailable",
        "last_llm_error": LLMConnectionError(),
    }

    result = repl.handle_input("报告进度")

    output = capsys.readouterr().out
    assert result["messages"][-1]["content"].startswith("[status] 任务 #4")
    assert "模型错误：LLMConnectionError" in result["messages"][-1]["content"]
    assert "task context was retained" not in result["messages"][-1]["content"]
    assert "Connecting..." not in output
    assert client.call_count == 0


def test_mode_commands_clear_and_memory_stay_local(monkeypatch, tmp_path, capsys):
    client = MockLLMClient([ChatResult("Two steps.")])
    repl = REPL(Controller(client, ToolRegistry(), Guardian()))
    commands = iter(
        ["/plan", "/plan add caching", "/clear", "/memory", "/status", "/exit"]
    )
    monkeypatch.setattr("builtins.input", lambda _: next(commands))
    monkeypatch.setattr("ficsit.repl.get_config_dir", lambda: tmp_path)

    repl.run()

    output = capsys.readouterr().out
    assert "Usage: /plan" in output
    assert "[plan] Two steps." in output
    assert "No saved summaries" in output
    assert "[status] 当前没有可报告的任务记录" in output
    assert client.call_count == 1


def test_single_prompt_outputs_only_response_and_reports_failure(capsys):
    client = MockLLMClient([ChatResult("Hello.")])
    repl = REPL(Controller(client, ToolRegistry(), Guardian()))
    assert repl.run_once("/chat hello") == 0
    output = capsys.readouterr()
    assert output.out == "[chat] Hello.\n"
    assert "Working" in output.err

    repl = REPL(Controller(FailingLLMClient(), ToolRegistry(), Guardian()))
    assert repl.run_once("/chat hello") == 1
