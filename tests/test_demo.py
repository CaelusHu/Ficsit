"""§A.6 Mechanism Demonstration

Three deterministic scenarios with mock LLM:
1. Guardian intercepts a dangerous action
2. Feedback loop: failure → correction → retry
3. Memory: save and load
"""

import tempfile
from pathlib import Path
from ficsit.guardian import Guardian
from ficsit.models import Action, ValidationResult, MemorySummary, ChatResult
from ficsit.classifier import FailureClassifier
from ficsit.memory import MemoryManager
from ficsit.controller import Controller
from ficsit.llm.mock_client import MockLLMClient
from ficsit.tools.registry import ToolRegistry
from ficsit.validators.base import Validator


def test_demo_guardian_intercepts_dangerous_action():
    guardian = Guardian()
    action = Action(tool_name="run_shell", arguments={"command": "rm -rf ./node_modules"}, raw="")
    result = guardian.check(action)
    assert result.intercepted == True
    assert result.intercept == "ask"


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
                passed=False, validator_name="mock",
                message="AssertionError: expected 2, got 1", details={},
            )
        return ValidationResult(
            passed=True, validator_name="mock", message="All passed", details={},
        )

    def parse_output(self, output: str, exit_code: int) -> ValidationResult:
        return ValidationResult(
            passed=True, validator_name="mock", message="ok", details={},
        )


def test_demo_feedback_loop_correction():
    client = MockLLMClient([
        ChatResult(content="UNDERSTOOD: Write a function."),
        ChatResult(content="Plan: write code."),
        ChatResult(content="Here's the code."),
        ChatResult(content="Fixed the bug."),
    ])
    registry = ToolRegistry()
    guardian = Guardian()
    validator = MockFailingValidator()
    classifier = FailureClassifier()

    controller = Controller(
        llm=client, registry=registry, guardian=guardian,
        validators=[validator], classifier=classifier,
        verbose=False, max_retries=3,
    )
    result = controller.run("write a function")
    assert result is not None
    assert validator.call_count >= 1


def test_demo_memory_save_and_load():
    with tempfile.TemporaryDirectory() as tmp:
        mem = MemoryManager(Path(tmp))
        summary = MemorySummary(
            session_id="demo_001",
            timestamp="2026-01-01T00:00:00Z",
            project="/demo",
            summary="Implemented calculator",
            decisions=["Use pytest"],
            completed_tasks=["Add function"],
            pending_tasks=["Add tests"],
            conventions=["Type hints required"],
        )
        mem.save(summary)
        loaded = mem.load_latest("/demo")
        assert loaded is not None
        assert loaded.session_id == "demo_001"
        assert loaded.summary == "Implemented calculator"
        assert len(loaded.decisions) == 1
        assert loaded.decisions[0] == "Use pytest"