from abc import ABC, abstractmethod
from collections.abc import Callable

from ficsit.models import ChatResult


class LLMClient(ABC):
    def set_status_callback(self, callback: Callable[[str], None] | None) -> None:
        """Register a callback for connection and response-progress events."""

    def retry_tool_call(self, messages: list[dict], tools: list[dict]) -> ChatResult:
        """Retry a missing native call, with the strongest supported tool choice."""
        return self.chat(messages, tools=tools)

    @abstractmethod
    def chat(
        self, messages: list[dict], tools: list[dict] | None = None
    ) -> ChatResult: ...
