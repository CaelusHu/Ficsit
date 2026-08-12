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
            "content": "You are a coding assistant. Create a step-by-step plan "
            "for implementing the clarified requirements. "
            "List the files you will create and the steps you will take.",
        }
        requirements = context.get("clarified_requirements", "")
        msgs = self.context_builder.build(
            context,
            system_msg["content"],
            f"Plan for: {requirements}",
        )
        result = self.llm.chat(msgs)
        context["messages"].append({"role": "assistant", "content": result.content})
        context["plan"] = result.content or ""
        return "execute"
