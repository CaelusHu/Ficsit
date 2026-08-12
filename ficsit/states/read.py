import json

from ficsit.context_builder import ContextBuilder
from ficsit.guardian import Guardian
from ficsit.lifecycle import TaskStatus, TurnStatus, set_lifecycle
from ficsit.llm.client import LLMClient
from ficsit.models import Action
from ficsit.states.base import State
from ficsit.tools.call import parse_tool_arguments
from ficsit.tools.registry import ToolRegistry

READ_ONLY_TOOLS = {"read_file", "grep_code", "search_files", "list_dir", "read_lines"}


class ReadState(State):
    def __init__(
        self,
        llm: LLMClient,
        registry: ToolRegistry,
        guardian: Guardian,
        context_builder: ContextBuilder | None = None,
    ):
        self.llm = llm
        self.registry = registry
        self.guardian = guardian
        self.context_builder = context_builder or ContextBuilder()

    def run(self, context: dict) -> str:
        messages = context.setdefault("messages", [])
        system_msg = {
            "role": "system",
            "content": (
                "You are a helpful coding assistant. You may read files and explore the "
                "codebase to answer the user's question, but do NOT modify any files. "
                "The active workspace is the directory where Ficsit was started. Use "
                "paths relative to that workspace and do not access parent directories. "
                "Only use read-only tools (read_file, grep_code, search_files, list_dir, "
                "read_lines). Respond conversationally."
            ),
        }
        user_input = context.get("user_input", "")
        msgs = self.context_builder.build(context, system_msg["content"], user_input)
        all_tools = self.registry.list_tools()
        read_tools = [t for t in all_tools if t["function"]["name"] in READ_ONLY_TOOLS]
        messages.append({"role": "user", "content": user_input})

        max_calls = context.get("max_read_tool_calls", 20)
        call_count = 0
        reminder_sent = False

        while call_count < max_calls:
            result = self.llm.chat(msgs, tools=read_tools)
            content = result.content
            tool_calls = result.tool_calls

            if not tool_calls:
                if read_tools and call_count == 0 and not reminder_sent:
                    reminder_sent = True
                    msgs.extend(
                        [
                            {"role": "assistant", "content": content},
                            {
                                "role": "user",
                                "content": (
                                    "Use an appropriate read-only tool now to inspect "
                                    "the requested repository information before answering."
                                ),
                            },
                        ]
                    )
                    continue

                messages.append({"role": "assistant", "content": content or ""})
                set_lifecycle(
                    context,
                    TurnStatus.ANSWERED,
                    TaskStatus.COMPLETED,
                    "response_ready",
                )
                return "idle"

            assistant_msg = {
                "role": "assistant",
                "content": content,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": (
                                tc.arguments
                                if isinstance(tc.arguments, str)
                                else json.dumps(tc.arguments)
                            ),
                        },
                    }
                    for tc in tool_calls
                ],
            }
            msgs.append(assistant_msg)
            messages.append(assistant_msg)

            for tc in tool_calls:
                if call_count >= max_calls:
                    tool_result = {
                        "success": False,
                        "error": "Read tool call limit reached.",
                        "error_type": "tool_call_limit",
                    }
                else:
                    call_count += 1
                    args, tool_result = parse_tool_arguments(tc.arguments)
                    if tool_result is None:
                        action = Action(
                            tool_name=tc.name,
                            arguments=args,
                            raw=tc.arguments,
                        )
                        guard_result = self.guardian.check(action)
                        if guard_result.intercepted:
                            tool_result = {
                                "success": False,
                                "error": f"Guardian blocked: {guard_result.reason}",
                            }
                        else:
                            tool_result = self.registry.execute(tc.name, args)

                tool_msg = {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": (
                        json.dumps(tool_result)
                        if isinstance(tool_result, dict)
                        else str(tool_result)
                    ),
                }
                msgs.append(tool_msg)
                messages.append(tool_msg)

        context["max_tool_calls_reached"] = True
        messages.append(
            {
                "role": "assistant",
                "content": "Read tool call limit reached before an answer was produced.",
            }
        )
        set_lifecycle(
            context,
            TurnStatus.LIMIT_REACHED,
            TaskStatus.FAILED,
            "max_read_tool_calls_reached",
        )
        return "idle"
