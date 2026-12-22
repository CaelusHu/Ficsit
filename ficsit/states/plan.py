from ficsit.context_builder import ContextBuilder
from ficsit.llm.client import LLMClient
from ficsit.states.base import State


class PlanState(State):
    def __init__(self, llm: LLMClient, context_builder: ContextBuilder | None = None):
        self.llm = llm
        self.context_builder = context_builder or ContextBuilder()

    def run(self, context: dict) -> str:
        context.setdefault("messages", [])
        system_msg = {
            "role": "system",
            "content": "You are the planner. Return at most four short steps in "
            "plain language for the executor to carry out. No tools are available "
            "during planning. Do not simulate calls, write commands or claim results.",
        }
        requirements = context.get("clarified_requirements", "")
        msgs = self.context_builder.build(
            context,
            system_msg["content"],
            f"Plan for: {requirements}",
        )
        result = self.llm.chat(msgs)
        # The plan is internal state, not a previous assistant/tool exchange.
        plan = (result.content or "").strip()
        if result.has_tool_markup():
            plan = "Inspect the relevant files, implement the request and verify it."
        context["plan"] = plan
        return "execute"
