from ficsit.llm.client import LLMClient
from ficsit.llm.mock_client import MockLLMClient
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