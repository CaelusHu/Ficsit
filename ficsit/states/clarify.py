from ficsit.states.base import State
from ficsit.llm.client import LLMClient


class ClarifyState(State):
    def __init__(self, llm: LLMClient, max_attempts: int = 3):
        self.llm = llm
        self.max_attempts = max_attempts

    def run(self, context: dict) -> str:
        messages = context.get("messages", [])
        system_msg = {
            "role": "system",
            "content": (
                "You are a coding assistant. The user has a request. "
                "Ask clarifying questions to understand exactly what they need. "
                "If you already understand the requirements, reply with 'UNDERSTOOD:' "
                "followed by a summary of the requirements. "
                "If you need clarification, ask ONE question at a time."
            )
        }
        user_input = context.get("user_input", "")
        msgs = [system_msg] + messages + [{"role": "user", "content": user_input}]
        result = self.llm.chat(msgs)
        content = result.content or ""
        context["messages"].append({"role": "assistant", "content": content})

        attempts = context.get("clarify_attempts", 0) + 1
        context["clarify_attempts"] = attempts

        if "UNDERSTOOD" in content.upper() or attempts >= self.max_attempts:
            context["clarified_requirements"] = content
            return "plan"
        return "clarify"