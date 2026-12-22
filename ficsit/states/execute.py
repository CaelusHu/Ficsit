import json
from collections.abc import Callable

from ficsit.context_builder import ContextBuilder
from ficsit.guardian import Guardian
from ficsit.llm.client import LLMClient
from ficsit.models import Action, ToolCall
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
                "Begin with a native function call to inspect the relevant files. "
                "Only use the provided functions. Never print tool markup or commands "
                "in place of a function call. After each call, inspect the result. "
                "The active workspace is the directory where Ficsit was started. Use "
                "paths relative to that workspace and do not access parent directories. "
                "Use write_file for complete files or run_shell for targeted edits to "
                "large files. When the task requires deletion, call delete_file. "
                "Run relevant checks after making changes. "
                "Do not return progress text or claim completion before the required tool."
            ),
        }
        execution_request = (
            "Execute the active plan." if plan else "Implement the request now."
        )
        msgs = self.context_builder.build(
            context,
            system_msg["content"],
            execution_request,
            preserve_tool_protocol=True,
        )

        max_calls = context.get("max_tool_calls", 20)
        call_count = 0

        retry_call = False
        while call_count < max_calls:
            if retry_call and tool_defs:
                result = self.llm.retry_tool_call(msgs, tool_defs)
                retry_call = False
            else:
                result = self.llm.chat(msgs, tools=tool_defs)
            assistant_msg = result.assistant_message(include_tools=True)
            if not result.tool_calls:
                reminder = self._next_tool_reminder(context)
                markup = result.has_tool_markup()
                if markup:
                    if context.get("tool_markup_retry_sent"):
                        context["agent_error"] = (
                            "Model returned tool markup instead of a native call."
                        )
                        return "report"
                    context["tool_markup_retry_sent"] = True
                    reminder = reminder or (
                        "Use a native function call now. Do not print tool markup."
                    )
                if reminder:
                    # A text-only attempt is not evidence of an action. Replaying
                    # it can cause the model to copy the same pseudo-call.
                    retry_call = not context.get("tool_executed") or markup
                    msgs.append({"role": "user", "content": reminder})
                    continue
                context["messages"].append(assistant_msg)
                return "verify"

            msgs.append(assistant_msg)
            context["messages"].append(assistant_msg)
            for tc in result.tool_calls:
                if context.get("guardian_denied"):
                    tool_result = {"success": False, "error": "Stopped by Guardian."}
                elif call_count >= max_calls:
                    tool_result = {
                        "success": False,
                        "error": "Tool call limit reached before this call could run.",
                        "error_type": "tool_call_limit",
                    }
                else:
                    call_count += 1
                    tool_result = self._execute_tool(context, tc)

                tool_msg = {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(tool_result, ensure_ascii=False),
                }
                msgs.append(tool_msg)
                context["messages"].append(tool_msg)

            if context.get("guardian_denied"):
                return "verify"

        context["max_tool_calls_reached"] = True
        return "report"

    def _execute_tool(self, context: dict, call: ToolCall) -> dict:
        args, error = parse_tool_arguments(call.arguments)
        if error:
            return error
        guard = self.guardian.check(Action(call.name, args, raw=call.arguments))
        if guard.intercepted:
            approved = guard.intercept == "ask" and self.user_confirm(
                f"Guardian: {guard.reason}\nAllow {call.name}? (y/n): "
            )
            context.setdefault("guardian_events", []).append(
                {
                    "action": call.name,
                    "reason": guard.reason,
                    "intercept": guard.intercept,
                    "approved": approved,
                }
            )
            if not approved:
                context["guardian_denied"] = True
                return {"success": False, "error": f"Guardian blocked: {guard.reason}"}

        result = self.registry.execute(call.name, args)
        self._record_tool_execution(context, call.name, result, args)
        return result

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
        context.setdefault("executed_tools", []).append(name)

        if result.get("success"):
            context.setdefault("successful_tools", []).append(name)
            if name in {"write_file", "delete_file"}:
                # A previous successful check cannot validate a subsequent edit.
                for key in (
                    "artifact",
                    "test_ran",
                    "test_command",
                    "simple_test_reminder_sent",
                ):
                    context.pop(key, None)
            if name == "write_file" and args.get("path"):
                context.setdefault("written_files", []).append(args["path"])
            if name == "delete_file" and args.get("path"):
                context.setdefault("deleted_files", []).append(args["path"])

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
