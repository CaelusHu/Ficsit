from abc import ABC, abstractmethod
from ficsit.models import ChatResult


class LLMClient(ABC):
    @abstractmethod
    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> ChatResult:
        ...