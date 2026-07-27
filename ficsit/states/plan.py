from ficsit.states.base import State
from ficsit.llm.client import LLMClient


class PlanState(State):
    def __init__(self, llm: LLMClient):
        self.llm = llm

    def run(self, context: dict) -> str:
        messages = context.get("messages", [])
        system_msg = {
            "role": "system",
            "content": "You are a coding assistant. Create a step-by-step plan "
                       "for implementing the clarified requirements. "
                       "List the files you will create and the steps you will take."
        }
        requirements = context.get("clarified_requirements", "")
        msgs = [system_msg] + messages + [{"role": "user", "content": f"Plan for: {requirements}"}]
        result = self.llm.chat(msgs)
        context["messages"].append({"role": "assistant", "content": result.content})
        context["plan"] = result.content or ""
        return "execute"