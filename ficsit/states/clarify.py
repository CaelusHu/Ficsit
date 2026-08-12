from ficsit.context_builder import ContextBuilder
from ficsit.lifecycle import TaskStatus, TurnStatus, set_lifecycle
from ficsit.llm.client import LLMClient
from ficsit.states.base import State


class ClarifyState(State):
    def __init__(
        self,
        llm: LLMClient,
        max_attempts: int = 3,
        context_builder: ContextBuilder | None = None,
    ):
        self.llm = llm
        self.max_attempts = max_attempts
        self.context_builder = context_builder or ContextBuilder()

    def run(self, context: dict) -> str:
        messages = context.setdefault("messages", [])
        system_msg = {
            "role": "system",
            "content": (
                "You are a coding assistant. The user has a coding task. "
                "Ask clarifying questions about the implementation details. "
                "Return exactly one of these forms: 'UNDERSTOOD: <requirement summary>' "
                "when you can proceed, or 'CLARIFY: <one question>' only when a missing "
                "detail prevents implementation. Do not announce progress or implementation."
            ),
        }
        user_input = context.get("user_input", "")
        msgs = self.context_builder.build(context, system_msg["content"], user_input)
        result = self.llm.chat(msgs)
        content = result.content or ""
        if user_input:
            messages.append({"role": "user", "content": user_input})
        messages.append({"role": "assistant", "content": content})

        attempts = context.get("clarify_attempts", 0) + 1
        context["clarify_attempts"] = attempts

        is_clarification = content.strip().upper().startswith("CLARIFY:")
        if not is_clarification or attempts >= self.max_attempts:
            context["awaiting_clarification"] = False
            context["clarified_requirements"] = (
                content
                if content.strip().upper().startswith("UNDERSTOOD:")
                else context.get("task_request", user_input)
            )
            return "plan"
        context["awaiting_clarification"] = True
        set_lifecycle(
            context,
            TurnStatus.WAITING_FOR_USER,
            TaskStatus.WAITING_FOR_USER,
            "clarification_required",
        )
        return "idle"
