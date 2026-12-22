from ficsit.context_builder import ContextBuilder
from ficsit.lifecycle import TaskStatus, TurnStatus, set_lifecycle
from ficsit.llm.client import LLMClient
from ficsit.states.base import State


class ChatState(State):
    def __init__(self, llm: LLMClient, context_builder: ContextBuilder | None = None):
        self.llm = llm
        self.context_builder = context_builder or ContextBuilder()

    def run(self, context: dict) -> str:
        messages = context.setdefault("messages", [])
        system_msg = {
            "role": "system",
            "content": (
                "You are a helpful assistant. Respond directly to the user's message. "
                "Do NOT ask to create files, modify code, or run commands unless the user "
                "explicitly requests it."
            ),
        }
        user_input = context.get("user_input", "")
        reply = context.pop("route_reply", None)
        if reply:
            response = {"role": "assistant", "content": reply}
        else:
            prompt = system_msg["content"]
            if context.get("route_source") in {
                "llm_fallback_low_confidence",
                "read_only_limit",
            }:
                prompt += " If the request could require action, ask for clarification."
            msgs = self.context_builder.build(context, prompt, user_input)
            result = self.llm.chat(msgs)
            response = result.assistant_message()
        messages.append({"role": "user", "content": user_input})
        messages.append(response)
        set_lifecycle(
            context,
            TurnStatus.ANSWERED,
            TaskStatus.COMPLETED,
            "response_ready",
        )
        return "idle"
