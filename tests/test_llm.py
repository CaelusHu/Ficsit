from types import SimpleNamespace

import pytest

from ficsit.llm.client import LLMClient
from ficsit.llm.errors import LLMRequestError
from ficsit.llm.mock_client import MockLLMClient
from ficsit.llm.openai_client import OpenAIClient
from ficsit.models import ChatResult, ToolCall


def test_llm_client_is_abstract():
    import inspect

    assert inspect.isabstract(LLMClient)


def test_mock_client_returns_predefined_responses():
    tc = ToolCall(id="call_1", name="read_file", arguments={"path": "test.py"})
    expected = ChatResult(content=None, tool_calls=[tc])
    client = MockLLMClient(responses=[expected])
    result = client.chat(messages=[{"role": "user", "content": "hi"}])
    assert result == expected
    assert client.call_count == 1


def test_mock_client_tracks_call_count():
    r1 = ChatResult(content="first")
    r2 = ChatResult(content="second")
    client = MockLLMClient(responses=[r1, r2])
    client.chat([])
    client.chat([])
    assert client.call_count == 2


def test_mock_client_raises_on_exhaustion():
    client = MockLLMClient(responses=[ChatResult(content="only")])
    client.chat([])
    try:
        client.chat([])
        assert False, "should raise"
    except IndexError:
        pass


def test_openai_client_streams_response_and_reports_progress():
    chunks = iter(
        [
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        delta=SimpleNamespace(content="Hello", tool_calls=[])
                    )
                ]
            ),
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        delta=SimpleNamespace(content=" world", tool_calls=[])
                    )
                ]
            ),
        ]
    )
    completions = SimpleNamespace(create=lambda **kwargs: chunks)
    client = OpenAIClient.__new__(OpenAIClient)
    client.client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    client.model = "test-model"
    events = []
    client.set_status_callback(events.append)

    result = client.chat([{"role": "user", "content": "hello"}])

    assert result.content == "Hello world"
    assert result.tool_calls is None
    assert events == ["connecting", "thinking"]


def test_openai_client_collects_streamed_tool_calls():
    chunks = iter(
        [
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        delta=SimpleNamespace(
                            content=None,
                            reasoning_content="part1",
                            tool_calls=[
                                SimpleNamespace(
                                    index=0,
                                    id="call_1",
                                    function=SimpleNamespace(
                                        name="write_file", arguments='{"path":"'
                                    ),
                                )
                            ],
                        )
                    )
                ]
            ),
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        delta=SimpleNamespace(
                            content=None,
                            reasoning_content="part2",
                            tool_calls=[
                                SimpleNamespace(
                                    index=0,
                                    id=None,
                                    function=SimpleNamespace(
                                        name=None, arguments='hello.py"}'
                                    ),
                                )
                            ],
                        )
                    )
                ]
            ),
        ]
    )
    client = OpenAIClient.__new__(OpenAIClient)
    client._status_callback = None

    result = client._collect_stream(chunks)

    assert result.content is None
    assert (
        result.assistant_message(include_tools=True)["reasoning_content"]
        == "part1part2"
    )
    assert result.tool_calls == [
        ToolCall(id="call_1", name="write_file", arguments='{"path":"hello.py"}')
    ]


@pytest.mark.parametrize("reason", ["length", "content_filter"])
def test_truncated_stream_is_rejected_before_dispatch(reason):
    client = OpenAIClient.__new__(OpenAIClient)
    client._status_callback = None
    choice = SimpleNamespace(
        delta=SimpleNamespace(content="partial", tool_calls=[]), finish_reason=reason
    )
    with pytest.raises(LLMRequestError):
        client._collect_stream([SimpleNamespace(choices=[choice])])
