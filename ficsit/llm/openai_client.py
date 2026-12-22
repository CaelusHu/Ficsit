from collections.abc import Callable

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI

from ficsit.llm.client import LLMClient
from ficsit.llm.errors import (
    LLMConnectionError,
    LLMError,
    LLMRequestError,
    LLMServerError,
    LLMTimeoutError,
)
from ficsit.models import ChatResult, ToolCall


class OpenAIClient(LLMClient):
    def __init__(
        self,
        api_key: str,
        model: str = "deepseek-v4-flash",
        base_url: str | None = None,
        timeout: float = 30.0,
    ):
        kwargs = {"api_key": api_key, "timeout": timeout, "max_retries": 0}
        if base_url:
            kwargs["base_url"] = base_url
        self.client = OpenAI(**kwargs)
        self.model = model
        self._status_callback: Callable[[str], None] | None = None

    def set_status_callback(self, callback: Callable[[str], None] | None) -> None:
        self._status_callback = callback

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> ChatResult:
        return self._request(messages, tools)

    def retry_tool_call(self, messages: list[dict], tools: list[dict]) -> ChatResult:
        return self._request(messages, tools, require_tool=True)

    def _request(
        self,
        messages: list[dict],
        tools: list[dict] | None,
        *,
        require_tool: bool = False,
    ) -> ChatResult:
        kwargs = {"model": self.model, "messages": messages}
        if tools:
            kwargs["tools"] = tools
            # DeepSeek rejects forced calls in thinking mode. A non-thinking
            # tool call also cannot be replayed in a thinking-mode request.
            host = self.client.base_url.host
            if host == "api.deepseek.com" and (
                require_tool
                or any(
                    m.get("tool_calls") and not m.get("reasoning_content")
                    for m in messages
                )
            ):
                kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
            if require_tool and host in {"api.deepseek.com", "api.openai.com"}:
                kwargs["tool_choice"] = "required"
        self._notify("connecting")

        try:
            stream = self.client.chat.completions.create(**kwargs, stream=True)
            return self._collect_stream(stream)
        except (APIConnectionError, APITimeoutError, APIStatusError) as exc:
            raise self._translate_error(exc) from exc

    def _collect_stream(self, stream) -> ChatResult:
        content_parts: list[str] = []
        reasoning_parts: list[str] = []
        tool_call_parts: dict[int, dict] = {}
        thinking_reported = False

        for chunk in stream:
            if not thinking_reported:
                self._notify("thinking")
                thinking_reported = True

            if not chunk.choices:
                continue
            if getattr(chunk.choices[0], "finish_reason", None) in {
                "length",
                "content_filter",
            }:
                raise LLMRequestError()
            delta = chunk.choices[0].delta
            if reasoning := getattr(delta, "reasoning_content", None):
                reasoning_parts.append(reasoning)
            if delta.content:
                content_parts.append(delta.content)

            for tool_call in delta.tool_calls or []:
                index = (
                    tool_call.index
                    if tool_call.index is not None
                    else len(tool_call_parts)
                )
                collected = tool_call_parts.setdefault(
                    index, {"id": None, "name": None, "arguments": []}
                )
                if tool_call.id:
                    collected["id"] = tool_call.id
                if tool_call.function:
                    if tool_call.function.name:
                        collected["name"] = tool_call.function.name
                    if tool_call.function.arguments:
                        collected["arguments"].append(tool_call.function.arguments)

        tool_calls = [
            ToolCall(
                id=collected["id"] or f"stream_tool_{index}",
                name=collected["name"] or "",
                arguments="".join(collected["arguments"]),
            )
            for index, collected in sorted(tool_call_parts.items())
            if collected["name"]
        ]
        content = "".join(content_parts)
        if not tool_calls and not content.strip():
            raise LLMRequestError()
        return ChatResult(
            content=content or None,
            tool_calls=tool_calls or None,
            reasoning_content="".join(reasoning_parts) or None,
        )

    def _notify(self, event: str) -> None:
        if self._status_callback:
            self._status_callback(event)

    @staticmethod
    def _translate_error(error: Exception) -> LLMError:
        if isinstance(error, APITimeoutError):
            return LLMTimeoutError()
        if isinstance(error, APIConnectionError):
            return LLMConnectionError()
        if isinstance(error, APIStatusError) and error.status_code >= 500:
            return LLMServerError()
        return LLMRequestError()
