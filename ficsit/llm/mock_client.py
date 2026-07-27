from ficsit.llm.client import LLMClient
from ficsit.models import ChatResult


class MockLLMClient(LLMClient):
    def __init__(self, responses: list[ChatResult]):
        self.responses = responses
        self.call_count = 0

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> ChatResult:
        result = self.responses[self.call_count]
        self.call_count += 1
        return result