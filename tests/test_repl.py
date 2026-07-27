from ficsit.repl import REPL
from ficsit.controller import Controller
from ficsit.llm.mock_client import MockLLMClient
from ficsit.tools.registry import ToolRegistry
from ficsit.guardian import Guardian
from ficsit.models import ChatResult


def test_repl_process_command():
    client = MockLLMClient([ChatResult(content="ok")])
    controller = Controller(client, ToolRegistry(), Guardian(), verbose=False)
    repl = REPL(controller)
    assert repl.process_command("/help") == "show_help"
    assert repl.process_command("/status") == "show_status"
    assert repl.process_command("/exit") == "exit"
    assert repl.process_command("/unknown") == "unknown"


def test_repl_handle_input():
    client = MockLLMClient([
        ChatResult(content="UNDERSTOOD: create calculator"),
        ChatResult(content="Plan done."),
        ChatResult(content="Done."),
    ])
    controller = Controller(client, ToolRegistry(), Guardian(), verbose=False)
    repl = REPL(controller)
    result = repl.handle_input("create a calculator")
    assert result is not None