from ficsit.states.base import State
from ficsit.states.clarify import ClarifyState
from ficsit.states.plan import PlanState
from ficsit.states.execute import ExecuteState
from ficsit.states.verify import VerifyState
from ficsit.states.report import ReportState
from ficsit.llm.mock_client import MockLLMClient
from ficsit.tools.registry import ToolRegistry
from ficsit.guardian import Guardian
from ficsit.models import ChatResult


def test_state_is_abstract():
    import inspect
    assert inspect.isabstract(State)


def test_clarify_state_transition():
    client = MockLLMClient([ChatResult(content="UNDERSTOOD: You want a calculator that supports add, subtract, multiply, divide.")])
    state = ClarifyState(client)
    result = state.run({"user_input": "make a calculator", "messages": []})
    assert result == "plan"


def test_clarify_state_reasks():
    client = MockLLMClient([ChatResult(content="What operations do you need?")])
    state = ClarifyState(client)
    result = state.run({"user_input": "make a calculator", "messages": []})
    assert result == "clarify"


def test_plan_state_transition():
    client = MockLLMClient([ChatResult(content="Plan: 1. Create file 2. Write tests 3. Implement")])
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


def test_report_state():
    state = ReportState()
    result = state.run({"user_input": "done", "messages": []})
    assert result == "idle"