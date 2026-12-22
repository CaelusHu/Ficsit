from collections.abc import Callable
from typing import ClassVar

from ficsit.classifier import FailureClassifier
from ficsit.context_builder import ContextBuilder
from ficsit.guardian import Guardian
from ficsit.lifecycle import TaskStatus, TurnStatus, set_lifecycle
from ficsit.llm.client import LLMClient
from ficsit.llm.errors import LLMError
from ficsit.states.chat import ChatState
from ficsit.states.clarify import ClarifyState
from ficsit.states.execute import ExecuteState
from ficsit.states.plan import PlanState
from ficsit.states.read import ReadState
from ficsit.states.report import ReportState
from ficsit.states.route import RouteState, split_mode
from ficsit.states.status import StatusState
from ficsit.states.summarize import SummarizeState
from ficsit.states.verify import VerifyState
from ficsit.tools.registry import ToolRegistry
from ficsit.validators.base import Validator


class Controller:
    TASK_STATE_KEYS: ClassVar[frozenset[str]] = frozenset(
        {
            "intent",
            "requested_mode",
            "route_reply",
            "route_source",
            "route_confidence",
            "route_requires_tools",
            "task_request",
            "clarified_requirements",
            "clarify_attempts",
            "awaiting_clarification",
            "plan",
            "feedback",
            "tool_executed",
            "execution_tool_reminder_sent",
            "tool_markup_retry_sent",
            "simple_test_reminder_sent",
            "executed_tools",
            "successful_tools",
            "written_files",
            "deleted_files",
            "unvalidated_operation",
            "test_ran",
            "test_command",
            "artifact",
            "guardian_denied",
            "guardian_events",
            "max_tool_calls_reached",
            "last_validation",
            "last_classification",
            "validation_missing",
            "unvalidated_completion",
            "task_incomplete",
            "incomplete_reason",
            "all_validations_passed",
            "max_retries_exhausted",
            "retry_count",
            "loop_count",
            "max_loop_reached",
            "agent_error",
            "last_llm_error",
            "turn_status",
            "task_status",
            "stop_reason",
        }
    )

    def __init__(
        self,
        llm: LLMClient,
        registry: ToolRegistry,
        guardian: Guardian,
        validators: list[Validator] | None = None,
        classifier: FailureClassifier | None = None,
        max_retries: int = 3,
        verbose: bool = False,
        user_confirm: Callable[[str], bool] | None = None,
        context_builder: ContextBuilder | None = None,
    ):
        self.llm = llm
        self.registry = registry
        self.guardian = guardian
        self.verbose = verbose
        self.max_retries = max_retries
        self.validators = validators or []
        self.classifier = classifier or FailureClassifier()
        self.context_builder = context_builder or ContextBuilder()

        self.states = {
            "route": RouteState(llm, self.context_builder),
            "status": StatusState(),
            "chat": ChatState(llm, self.context_builder),
            "read": ReadState(llm, registry, guardian, self.context_builder),
            "clarify": ClarifyState(llm, context_builder=self.context_builder),
            "plan": PlanState(llm, self.context_builder),
            "execute": ExecuteState(
                llm, registry, guardian, user_confirm, self.context_builder
            ),
            "verify": VerifyState(self.validators, self.classifier, max_retries),
            "summarize": SummarizeState(llm, self.context_builder),
            "report": ReportState(),
        }

    def run(self, user_input: str, context: dict | None = None) -> dict:
        if context is None:
            context = {"messages": []}

        route_state = self.states["route"]
        mode, user_input = split_mode(user_input)
        if mode and not user_input:
            raise ValueError("Add a request after the mode command.")
        is_status_request = not mode and route_state.is_status_request(user_input)
        response_intent = None
        if is_status_request:
            context["user_input"] = user_input
            response_intent = "status"
            current_state = "status"
        elif (
            context.get("awaiting_clarification")
            and not mode
            and not route_state.direct_intent(user_input)
            and not route_state.READ_ONLY_LIMIT.search(user_input)
        ):
            context["user_input"] = user_input
            context.pop("last_llm_error", None)
            current_state = "clarify"
        else:
            self._begin_task(context, user_input)
            if mode:
                context["requested_mode"] = mode
            current_state = "route"

        msg_count_before = len(context["messages"])
        max_loop = context.get("max_loop", 20)
        loop_count = 0

        while current_state != "idle" and loop_count < max_loop:
            loop_count += 1
            if self.verbose:
                print(f"  [State] {current_state}")
            state = self.states.get(current_state)
            if state is None:
                context["agent_error"] = f"Unknown state: {current_state}"
                current_state = "report"
                continue
            try:
                current_state = state.run(context)
                if self.verbose and state is route_state:
                    print(f"  [Route] {context['intent']} ({context['route_source']})")
            except LLMError as error:
                context["last_llm_error"] = error
                context["loop_count"] = loop_count
                set_lifecycle(
                    context,
                    TurnStatus.WAITING_FOR_USER,
                    TaskStatus.ACTIVE,
                    "llm_unavailable",
                )
                return context

        if current_state != "idle":
            context["max_loop_reached"] = True
            self.states["report"].run(context)

        if not is_status_request:
            context["loop_count"] = loop_count
        self._tag_response(context, msg_count_before, response_intent)
        return context

    def _begin_task(self, context: dict, user_input: str) -> None:
        """Reset task-scoped state while retaining the conversation transcript."""
        for key in self.TASK_STATE_KEYS:
            context.pop(key, None)

        context.setdefault("messages", [])
        context["task_id"] = context.get("task_id", 0) + 1
        context["user_input"] = user_input
        context["task_request"] = user_input
        context["retry_count"] = 0
        set_lifecycle(context, TurnStatus.RUNNING, TaskStatus.ACTIVE)

    def _tag_response(
        self, context: dict, start_index: int, intent_override: str | None = None
    ) -> None:
        intent = intent_override or context.get("intent", "chat")
        for msg in reversed(context.get("messages", [])[start_index:]):
            if msg["role"] == "assistant" and msg.get("content"):
                msg["content"] = f"[{intent}] {msg['content']}"
                break
