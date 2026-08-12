import json
from collections.abc import Callable

from ficsit.context_builder import ContextBuilder
from ficsit.guardian import Guardian
from ficsit.llm.client import LLMClient
from ficsit.models import Action
from ficsit.states.base import State
from ficsit.tools.call import parse_tool_arguments
from ficsit.tools.registry import ToolRegistry


class ExecuteState(State):
    def __init__(
        self,
        llm: LLMClient,
        registry: ToolRegistry,
        guardian: Guardian,
        user_confirm: Callable[[str], bool] | None = None,
        context_builder: ContextBuilder | None = None,
    ):
        self.llm = llm
        self.registry = registry
        self.guardian = guardian
        self.user_confirm = user_confirm or (lambda msg: False)
        self.context_builder = context_builder or ContextBuilder()

    def run(self, context: dict) -> str:
        context.setdefault("messages", [])
        plan = context.get("plan", "")
        tool_defs = self.registry.list_tools()

        system_msg = {
            "role": "system",
            "content": (
                "You are a coding agent. Use the available tools to implement the plan. "
                "Call one tool at a time. After each tool call, wait for the result. "
                "The active workspace is the directory where Ficsit was started. Use "
                "paths relative to that workspace and do not access parent directories. "
                "When the plan requires creating or changing a file, call the write tool "
                "before responding. When it requires deleting a file, call delete_file. "
                "Do not return progress text or claim completion before the required tool."
            ),
        }
        execution_request = "Execute the active plan." if plan else None
        msgs = self.context_builder.build(
            context,
            system_msg["content"],
            execution_request,
            preserve_tool_protocol=True,
        )

        max_calls = context.get("max_tool_calls", 20)
        call_count = 0

        while call_count < max_calls:
            result = self.llm.chat(msgs, tools=tool_defs)
            content = result.content
            tool_calls = result.tool_calls

            if not tool_calls:
                reminder = self._next_tool_reminder(context)
                if reminder:
                    assistant_msg = {"role": "assistant", "content": content}
                    reminder_msg = {
                        "role": "user",
                        "content": reminder,
                    }
                    msgs.extend([assistant_msg, reminder_msg])
                    context["messages"].append(assistant_msg)
                    continue
                context["messages"].append({"role": "assistant", "content": content})
                return "verify"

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
            context["messages"].append(assistant_msg)

            for tc in tool_calls:
                limit_reached = call_count >= max_calls
                if limit_reached:
                    tool_result = {
                        "success": False,
                        "error": "Tool call limit reached before this call could run.",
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
                            if guard_result.intercept == "ask":
                                approved = self.user_confirm(
                                    f"Guardian: {guard_result.reason}\nAllow this action? (y/n): "
                                )
                                if approved:
                                    tool_result = self.registry.execute(tc.name, args)
                                    self._record_tool_execution(
                                        context, tc.name, tool_result, args
                                    )
                                else:
                                    tool_result = f"[GUARDIAN] Action rejected by user: {guard_result.reason}"
                            else:
                                tool_result = (
                                    f"[GUARDIAN] Action blocked: {guard_result.reason}"
                                )
                                context["guardian_denied"] = True
                            context["guardian_events"] = context.get(
                                "guardian_events", []
                            ) + [
                                {
                                    "action": tc.name,
                                    "reason": guard_result.reason,
                                    "intercept": guard_result.intercept,
                                }
                            ]
                        else:
                            tool_result = self.registry.execute(tc.name, args)
                            self._record_tool_execution(
                                context, tc.name, tool_result, args
                            )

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
                context["messages"].append(tool_msg)

            if call_count >= max_calls:
                context["max_tool_calls_reached"] = True
                return "report"

        context["max_tool_calls_reached"] = True
        return "report"

    @staticmethod
    def _next_tool_reminder(context: dict) -> str | None:
        if context.get("intent") != "coding":
            return None

        if not context.get("tool_executed") and not context.get(
            "execution_tool_reminder_sent"
        ):
            context["execution_tool_reminder_sent"] = True
            return (
                "No tool has been called yet. The task requires implementation, so call "
                "the appropriate tool now instead of only describing progress."
            )

        wrote_file = "write_file" in context.get("successful_tools", [])
        if (
            wrote_file
            and not context.get("test_ran")
            and not context.get("simple_test_reminder_sent")
        ):
            context["simple_test_reminder_sent"] = True
            return (
                "A file was written but has not been tested. Run a simple representative "
                "test with run_shell now, then use its result before finishing."
            )

        return None

    @staticmethod
    def _record_tool_execution(
        context: dict, name: str, result: dict, args: dict
    ) -> None:
        context["tool_executed"] = True
        context["executed_tools"] = context.get("executed_tools", []) + [name]

        if result.get("success"):
            context["successful_tools"] = context.get("successful_tools", []) + [name]
            if name == "write_file" and args.get("path"):
                context["written_files"] = context.get("written_files", []) + [
                    args["path"]
                ]
            if name == "delete_file" and args.get("path"):
                context["deleted_files"] = context.get("deleted_files", []) + [
                    args["path"]
                ]

        result_data = result.get("data", {})
        if name == "run_test" and isinstance(result_data, dict):
            context["test_ran"] = True
            context["test_command"] = "pytest"
            context["artifact"] = {
                "test_output": result_data.get("stdout", ""),
                "test_exit_code": result_data.get("exit_code", 1),
            }
        elif (
            name == "run_shell"
            and isinstance(result_data, dict)
            and "exit_code" in result_data
        ):
            context["test_ran"] = True
            context["test_command"] = args.get("command", "unknown")
            context["artifact"] = {
                "test_output": result_data.get("stdout", ""),
                "test_exit_code": result_data["exit_code"],
            }
