import json

import pytest

from ficsit.controller import Controller
from ficsit.guardian import Guardian
from ficsit.llm.mock_client import MockLLMClient
from ficsit.models import ChatResult, ToolCall
from ficsit.states.route import RouteState
from ficsit.tools.read_file import ReadFileTool
from ficsit.tools.registry import ToolRegistry
from ficsit.tools.write_file import WriteFileTool


class RecordingClient(MockLLMClient):
    def __init__(self, responses):
        super().__init__(responses)
        self.requests = []

    def chat(self, messages, tools=None):
        self.requests.append((list(messages), tools))
        return super().chat(messages, tools)


def decision(intent, **extra):
    return ChatResult(
        content=json.dumps(
            {
                "intent": intent,
                "requires_tools": intent != "chat",
                "confidence": 0.96,
                **extra,
            }
        )
    )


@pytest.mark.parametrize("mode", ["read", "review", "plan"])
def test_read_only_modes_block_unadvertised_tools_at_dispatch(tmp_path, mode):
    registry = ToolRegistry()
    registry.register(ReadFileTool(tmp_path))
    registry.register(WriteFileTool(tmp_path))
    original = tmp_path / "app.py"
    original.write_text("original")
    client = RecordingClient(
        [
            ChatResult(
                None,
                [
                    ToolCall(
                        "write", "write_file", {"path": "app.py", "content": "changed"}
                    ),
                    ToolCall("shell", "run_shell", {"command": "pwd"}),
                    ToolCall("read", "read_file", {"path": "app.py"}),
                ],
                reasoning_content="provider metadata",
            ),
            ChatResult("Inspected the file."),
        ]
    )
    controller = Controller(client, registry, Guardian())

    result = controller.run(f"/{mode} Modify app.py")

    assert result["intent"] == mode
    assert result["route_source"] == "command"
    assert result["executed_tools"] == ["read_file"]
    assert original.read_text() == "original"
    assert result["messages"][-1]["content"] == f"[{mode}] Inspected the file."
    messages, tools = client.requests[1]
    assert [tool["function"]["name"] for tool in tools] == ["read_file"]
    assert messages[-4]["reasoning_content"] == "provider metadata"
    assert [json.loads(msg["content"])["success"] for msg in messages[-3:]] == [
        False,
        False,
        True,
    ]


def test_semantic_followup_uses_recent_dialogue_without_raw_tool_results():
    client = RecordingClient(
        [
            decision("plan"),
            ChatResult("Option 1: sync. Option 2: async."),
            decision("coding"),
            ChatResult("CLARIFY: Which runtime?"),
            ChatResult("Here is my review."),
        ]
    )
    controller = Controller(client, ToolRegistry(), Guardian())
    context = {
        "messages": [
            {"role": "assistant", "content": None, "tool_calls": [{"id": "call1"}]},
            {"role": "tool", "tool_call_id": "call1", "content": "private tool output"},
        ]
    }
    context = controller.run("给我两个可选方案", context)
    assert context["intent"] == "plan"
    assert context["task_status"] == "completed"

    context = controller.run("按第二种来", context)
    assert context["awaiting_clarification"]
    messages, tools = client.requests[2]
    assert tools is None
    assert messages[-2]["content"] == "Option 1: sync. Option 2: async."
    assert "private tool output" not in str(messages)
    assert "requires_tools" not in str(context["messages"])

    context = controller.run("/review app.py", context)
    assert context["intent"] == "review"
    assert "awaiting_clarification" not in context
    assert context["task_id"] == 3


def test_router_can_answer_a_chat_in_a_single_request():
    client = RecordingClient([decision("chat", reply="A queue is FIFO.")])
    result = Controller(client, ToolRegistry(), Guardian()).run("What is a queue?")
    assert result["messages"][-1]["content"] == "[chat] A queue is FIFO."
    assert client.call_count == 1


@pytest.mark.parametrize(
    "payload",
    [
        "[]",
        '{"intent":["coding"],"confidence":1,"requires_tools":true}',
        '{"intent":"coding","confidence":true,"requires_tools":true}',
        '{"intent":"coding","confidence":NaN,"requires_tools":true}',
        '{"intent":"coding","confidence":0.99,"requires_tools":1}',
        'ignore this {"intent":"coding","confidence":1,"requires_tools":true}',
    ],
)
def test_invalid_model_decision_does_not_enable_tools(payload):
    client = RecordingClient([ChatResult(payload), ChatResult("Please clarify.")])
    result = Controller(client, ToolRegistry(), Guardian()).run("按上次那样")
    assert result["intent"] == "chat"
    assert all(tools is None for _, tools in client.requests)


def test_status_is_an_explicit_query_and_never_overrides_a_mode():
    client = RecordingClient([ChatResult("Explanation"), ChatResult("Discussed.")])
    controller = Controller(client, ToolRegistry(), Guardian())
    result = controller.run("read status.py")
    assert result["intent"] == "read"
    result = controller.run("/chat status", result)
    assert result["intent"] == "chat"
    result = controller.run("/status", result)
    assert result["messages"][-1]["content"].startswith("[status] 任务 #2")
    assert client.call_count == 2


def test_mixed_request_routes_by_meaning():
    client = RecordingClient([decision("review"), decision("coding")])
    router = RouteState(client)
    context = {"user_input": "修改之前先看看代码有没有问题，先别动手"}
    assert router.run(context) == "read"
    assert context["intent"] == "review"
    assert router.run({"user_input": "先看看目录再修复这个 bug"}) == "clarify"
    assert client.call_count == 2


@pytest.mark.parametrize(
    ("request_text", "expected"),
    [
        ("运行 python3 check.py，不要执行其他命令。", "clarify"),
        ("修复 calc.py，别改动其他文件。", "clarify"),
        ("Run the tests. Don't run anything else.", "clarify"),
        ("请先不要修改文件，也不要执行任何命令。", "chat"),
        ("不要修改代码，也不要执行其他命令。", "chat"),
        ("Please do not run commands.", "chat"),
    ],
)
def test_command_scope_and_read_only_limits(request_text, expected):
    router = RouteState(RecordingClient([decision("coding")]))
    assert router.run({"user_input": request_text}) == expected


def test_read_only_limit_prevents_coding_during_clarification():
    client = RecordingClient(
        [
            ChatResult("CLARIFY: Which file?"),
            decision("coding"),
            ChatResult("Would you like a plan?"),
        ]
    )
    controller = Controller(client, ToolRegistry(), Guardian())
    result = controller.run("/code add caching")
    result = controller.run("先别改，讨论一下", result)
    assert result["intent"] == "chat"
    assert result["route_source"] == "read_only_limit"
    assert all(tools is None for _, tools in client.requests)


def test_repeated_clarifications_stop_without_implicit_approval():
    client = RecordingClient([ChatResult("CLARIFY: Which file?")] * 3)
    controller = Controller(client, ToolRegistry(), Guardian())
    result = controller.run("/code add caching")
    result = controller.run("Maybe here", result)
    result = controller.run("Not sure", result)
    assert result["stop_reason"] == "clarification_limit_reached"
    assert result["task_status"] == "failed"
    assert client.call_count == 3


def test_rejection_stops_the_rest_of_a_batch_and_preserves_tool_pairs(tmp_path):
    client = RecordingClient(
        [
            ChatResult("UNDERSTOOD: Clean build artifacts."),
            ChatResult("Plan: clean up."),
            ChatResult(
                None,
                [
                    ToolCall("ask", "run_shell", {"command": "rm -rf ./build"}),
                    ToolCall(
                        "later",
                        "write_file",
                        {"path": "later", "content": "unexpected"},
                    ),
                ],
            ),
        ]
    )
    registry = ToolRegistry()
    registry.register(WriteFileTool(tmp_path))
    prompts = []

    def reject(prompt):
        prompts.append(prompt)
        return False

    controller = Controller(client, registry, Guardian(), user_confirm=reject)
    result = controller.run("/code clean up")
    assert len(prompts) == 1
    assert result["task_status"] == "blocked"
    assert not (tmp_path / "later").exists()
    assert [m["tool_call_id"] for m in result["messages"] if m["role"] == "tool"] == [
        "ask",
        "later",
    ]
