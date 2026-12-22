import json

from ficsit.context_builder import ContextBuilder
from ficsit.guardian import Guardian
from ficsit.lifecycle import TaskStatus, TurnStatus, set_lifecycle
from ficsit.llm.client import LLMClient
from ficsit.models import Action, ToolCall
from ficsit.states.base import State
from ficsit.tools.call import parse_tool_arguments
from ficsit.tools.registry import ToolRegistry

READ_ONLY_TOOLS = {"read_file", "grep_code", "search_files", "list_dir", "read_lines"}
READ_PROMPTS = {
    "read": "Inspect the requested workspace information and explain what you find.",
    "review": (
        "Inspect the relevant source and tests. Report concrete bugs and regressions "
        "in order of impact, with file and line references, triggers and suggested fixes. "
        "If none are evident, say so and identify any verification gaps."
    ),
    "plan": (
        "Propose an implementation plan only. Inspect the workspace when relevant. "
        "Identify affected files, key decisions, steps and verification. Ask one focused "
        "question if a missing decision materially changes the plan. Stop at the proposal."
    ),
}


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
        intent = context.get("intent", "read")
        prompt = (
            "You have read-only access to the launch directory. Use workspace-relative "
            "paths. Never edit files or run commands. Ground findings in tool results. "
            + READ_PROMPTS[intent]
        )
        user_input = context.get("user_input", "")
        msgs = self.context_builder.build(
            context, prompt, user_input, preserve_tool_protocol=True
        )
        read_tools = [
            tool
            for tool in self.registry.list_tools()
            if tool["function"]["name"] in READ_ONLY_TOOLS
        ]
        messages.append({"role": "user", "content": user_input})

        max_calls = context.get("max_read_tool_calls", 20)
        call_count = 0
        reminder_sent = False

        while call_count < max_calls:
            if reminder_sent and not call_count:
                result = self.llm.retry_tool_call(msgs, read_tools)
            else:
                result = self.llm.chat(msgs, tools=read_tools)
            assistant_msg = result.assistant_message(include_tools=True)
            if not result.tool_calls:
                if (
                    (intent != "plan" or result.has_tool_markup())
                    and read_tools
                    and call_count == 0
                    and not reminder_sent
                ):
                    reminder_sent = True
                    msgs.append(
                        {
                            "role": "user",
                            "content": (
                                "Use an appropriate read-only tool now to inspect "
                                "the requested repository information before answering."
                            ),
                        }
                    )
                    continue

                if result.has_tool_markup():
                    context["agent_error"] = (
                        "Model returned tool markup instead of a native call."
                    )
                    return "report"
                messages.append(assistant_msg)
                set_lifecycle(
                    context,
                    TurnStatus.ANSWERED,
                    TaskStatus.COMPLETED,
                    "response_ready",
                )
                return "idle"

            msgs.append(assistant_msg)
            messages.append(assistant_msg)
            for call in result.tool_calls:
                if call_count >= max_calls:
                    tool_result = {
                        "success": False,
                        "error": "Read tool call limit reached.",
                        "error_type": "tool_call_limit",
                    }
                else:
                    call_count += 1
                    tool_result = self._inspect(call, context)

                tool_msg = {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(tool_result, ensure_ascii=False),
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

    def _inspect(self, call: ToolCall, context: dict) -> dict:
        if call.name not in READ_ONLY_TOOLS:
            return {
                "success": False,
                "error": "Tool is unavailable in read-only mode.",
                "error_type": "unknown_tool",
            }
        args, error = parse_tool_arguments(call.arguments)
        if error:
            return error
        guard = self.guardian.check(Action(call.name, args, raw=call.arguments))
        if guard.intercepted:
            return {"success": False, "error": f"Guardian blocked: {guard.reason}"}
        context.setdefault("executed_tools", []).append(call.name)
        return self.registry.execute(call.name, args)
