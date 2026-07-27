from ficsit.controller import Controller
from ficsit.llm.mock_client import MockLLMClient
from ficsit.tools.registry import ToolRegistry
from ficsit.guardian import Guardian
from ficsit.models import ChatResult


def test_controller_complete_flow():
    client = MockLLMClient([
        ChatResult(content="UNDERSTOOD: You want a calculator."),
        ChatResult(content="Plan: 1. Create file"),
        ChatResult(content="Done, file created."),
    ])
    registry = ToolRegistry()
    guardian = Guardian()

    controller = Controller(llm=client, registry=registry, guardian=guardian, verbose=False)
    result = controller.run("create a calculator")
    assert result is not None
    assert "clarified_requirements" in result


def test_controller_with_retry_count():
    client = MockLLMClient([
        ChatResult(content="UNDERSTOOD: You want a function."),
        ChatResult(content="Plan: 1. Write code"),
        ChatResult(content="Done, code written."),
    ])
    registry = ToolRegistry()
    guardian = Guardian()

    controller = Controller(
        llm=client, registry=registry, guardian=guardian,
        verbose=False, max_retries=3,
    )
    result = controller.run("create a function")
    assert result is not None
    assert result.get("retry_count", 0) >= 0