"""Only structured function calls may reach the execution layer."""

from types import SimpleNamespace

import pytest

from ficsit.controller import Controller
from ficsit.guardian import Guardian
from ficsit.llm.mock_client import MockLLMClient
from ficsit.llm.openai_client import OpenAIClient
from ficsit.models import ChatResult, ToolCall
from ficsit.tools import default_registry

PSEUDO = """<｜｜DSML｜｜ calls>
<｜｜DSML｜｜ invoke name="write_file">
<｜｜DSML｜｜ parameter name="path" string="true">unexpected.txt</｜｜DSML｜｜ parameter>
</｜｜DSML｜｜ invoke>
</｜｜DSML｜｜ calls>"""


class RecordingClient(MockLLMClient):
    def __init__(self, *answers):
        super().__init__(list(answers))
        self.requests = []
        self.retries = 0

    def chat(self, messages, tools=None):
        self.requests.append([dict(message) for message in messages])
        return super().chat(messages, tools)

    def retry_tool_call(self, messages, tools):
        self.retries += 1
        return super().retry_tool_call(messages, tools)


def test_pseudo_calls_never_become_actions_or_examples(tmp_path):
    client = RecordingClient(
        ChatResult("UNDERSTOOD: " + PSEUDO),
        ChatResult(PSEUDO),
        ChatResult(PSEUDO),
        ChatResult(None, [ToolCall("id", "list_dir", {"path": "."})]),
        ChatResult("Inspected."),
    )
    c = Controller(client, default_registry(tmp_path), Guardian())
    result = c.run("/code Inspect this workspace.")
    assert client.retries == 1
    assert result["executed_tools"] == ["list_dir"]
    assert not list(tmp_path.iterdir())
    assert "DSML" not in str(client.requests)
    assert "DSML" not in str(result["messages"])
    assert "DSML" not in result["plan"]
    assert client.requests[-1][-1]["tool_call_id"] == "id"


def test_repeated_pseudo_calls_fail_without_running_text(tmp_path):
    client = RecordingClient(
        ChatResult("UNDERSTOOD: inspect"),
        ChatResult("Inspect"),
        ChatResult(PSEUDO),
        ChatResult(PSEUDO),
    )
    result = Controller(client, default_registry(tmp_path), Guardian()).run(
        "/code Inspect."
    )
    assert client.retries == 1
    assert result["task_status"] == "failed"
    assert result["stop_reason"] == "agent_error"
    assert not result.get("executed_tools")


def test_recovered_native_call_still_goes_through_guardian(tmp_path):
    client = RecordingClient(
        ChatResult("UNDERSTOOD: inspect"),
        ChatResult("Inspect"),
        ChatResult("I will inspect."),
        ChatResult(None, [ToolCall("id", "read_file", {"path": "../private.txt"})]),
    )
    result = Controller(client, default_registry(tmp_path), Guardian()).run(
        "/code Inspect."
    )
    assert result["stop_reason"] == "guardian_denied"
    assert not result.get("executed_tools")


@pytest.mark.parametrize("mode", ["read", "review", "plan"])
def test_read_only_modes_retry_leaked_markup_with_restricted_tools(tmp_path, mode):
    client = RecordingClient(
        ChatResult(PSEUDO),
        ChatResult(None, [ToolCall("id", "run_shell", {"command": "pwd"})]),
        ChatResult("Cannot run commands."),
    )
    result = Controller(client, default_registry(tmp_path), Guardian()).run(
        f"/{mode} Inspect."
    )
    assert client.retries == 1
    assert "DSML" not in str(client.requests)
    assert not result.get("executed_tools")
    assert "unknown_tool" in client.requests[-1][-1]["content"]


@pytest.mark.parametrize(
    "host", ["api.deepseek.com", "api.openai.com", "gateway.example"]
)
def test_force_native_protocol_only_on_supported_hosts(monkeypatch, host):
    client = OpenAIClient(api_key="test-only", base_url="https://" + host)
    requests = []

    def create(**kwargs):
        requests.append(kwargs)
        delta = SimpleNamespace(content="ok", tool_calls=[])
        return iter([SimpleNamespace(choices=[SimpleNamespace(delta=delta)])])

    monkeypatch.setattr(client.client.chat.completions, "create", create)
    tools = [{"type": "function", "function": {"name": "list_dir"}}]
    client.chat([], tools)
    client.retry_tool_call([], tools)
    client.chat([{"role": "assistant", "tool_calls": [{"id": "abc"}]}], tools)
    client.chat(
        [
            {
                "role": "assistant",
                "tool_calls": [{"id": "abc"}],
                "reasoning_content": "metadata",
            }
        ],
        tools,
    )
    assert [r.get("tool_choice") for r in requests] == [
        None,
        "required" if host != "gateway.example" else None,
        None,
        None,
    ]
    disabled = (
        {"thinking": {"type": "disabled"}} if host == "api.deepseek.com" else None
    )
    assert [r.get("extra_body") for r in requests] == [None, disabled, disabled, None]
