from ficsit.llm.client import LLMClient
from ficsit.tools.registry import ToolRegistry
from ficsit.guardian import Guardian
from ficsit.validators.base import Validator
from ficsit.classifier import FailureClassifier
from ficsit.states.clarify import ClarifyState
from ficsit.states.plan import PlanState
from ficsit.states.execute import ExecuteState
from ficsit.states.verify import VerifyState
from ficsit.states.report import ReportState


class Controller:
    def __init__(
        self,
        llm: LLMClient,
        registry: ToolRegistry,
        guardian: Guardian,
        validators: list[Validator] | None = None,
        classifier: FailureClassifier | None = None,
        max_retries: int = 3,
        verbose: bool = False,
        user_confirm: callable | None = None,
    ):
        self.llm = llm
        self.registry = registry
        self.guardian = guardian
        self.verbose = verbose
        self.max_retries = max_retries
        self.validators = validators or []
        self.classifier = classifier or FailureClassifier()

        self.states = {
            "clarify": ClarifyState(llm),
            "plan": PlanState(llm),
            "execute": ExecuteState(llm, registry, guardian, user_confirm),
            "verify": VerifyState(self.validators, self.classifier, max_retries),
            "report": ReportState(),
        }

    def run(self, user_input: str, context: dict | None = None) -> dict:
        if context is None:
            context = {"messages": [], "user_input": user_input, "retry_count": 0}
        else:
            context["user_input"] = user_input

        current_state = "clarify"
        max_loop = 20
        loop_count = 0

        while current_state != "idle" and loop_count < max_loop:
            loop_count += 1
            if self.verbose:
                print(f"  [State] {current_state}")
            state = self.states.get(current_state)
            if state is None:
                break
            current_state = state.run(context)

        context["loop_count"] = loop_count
        return context