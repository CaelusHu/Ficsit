import json
from ficsit.states.base import State
from ficsit.llm.client import LLMClient
from ficsit.tools.registry import ToolRegistry
from ficsit.guardian import Guardian
from ficsit.models import Action


class ExecuteState(State):
    def __init__(self, llm: LLMClient, registry: ToolRegistry, guardian: Guardian,
                 user_confirm: callable | None = None):
        self.llm = llm
        self.registry = registry
        self.guardian = guardian
        self.user_confirm = user_confirm or (lambda msg: False)

    def run(self, context: dict) -> str:
        messages = context.get("messages", [])
        plan = context.get("plan", "")
        feedback = context.get("feedback", "")
        tool_defs = self.registry.list_tools()

        system_msg = {
            "role": "system",
            "content": (
                "You are a coding agent. Use the available tools to implement the plan. "
                "Call one tool at a time. After each tool call, wait for the result."
                + (f"\n\nPrevious feedback:\n{feedback}" if feedback else "")
            )
        }
        msgs = [system_msg] + messages
        if plan:
            msgs.append({"role": "user", "content": f"Execute this plan:\n{plan}"})

        max_calls = context.get("max_tool_calls", 20)
        call_count = 0

        while call_count < max_calls:
            result = self.llm.chat(msgs, tools=tool_defs)
            content = result.content
            tool_calls = result.tool_calls

            if not tool_calls:
                context["messages"].append({"role": "assistant", "content": content})
                return "verify"

            for tc in tool_calls:
                call_count += 1
                try:
                    args = json.loads(tc.arguments) if isinstance(tc.arguments, str) else tc.arguments
                except json.JSONDecodeError:
                    args = {}

                action = Action(tool_name=tc.name, arguments=args, raw=tc.arguments)
                guard_result = self.guardian.check(action)

                if guard_result.intercepted:
                    if guard_result.intercept == "ask":
                        approved = self.user_confirm(
                            f"Guardian: {guard_result.reason}\nAllow this action? (y/n): "
                        )
                        if approved:
                            tool_result = self.registry.execute(tc.name, args)
                            if tc.name == "run_test":
                                result_data = tool_result.get("data", {}) if isinstance(tool_result, dict) else {}
                                context["artifact"] = {
                                    "test_output": result_data.get("stdout", ""),
                                    "test_exit_code": result_data.get("exit_code", 0),
                                }
                        else:
                            tool_result = f"[GUARDIAN] Action rejected by user: {guard_result.reason}"
                    else:
                        tool_result = f"[GUARDIAN] Action blocked: {guard_result.reason}"
                    context["guardian_events"] = context.get("guardian_events", []) + [{
                        "action": tc.name, "reason": guard_result.reason, "intercept": guard_result.intercept
                    }]
                else:
                    tool_result = self.registry.execute(tc.name, args)
                    if tc.name == "run_test":
                        result_data = tool_result.get("data", {}) if isinstance(tool_result, dict) else {}
                        context["artifact"] = {
                            "test_output": result_data.get("stdout", ""),
                            "test_exit_code": result_data.get("exit_code", 0),
                        }

                msgs.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(tool_result) if isinstance(tool_result, dict) else str(tool_result),
                })

        context["max_tool_calls_reached"] = True
        return "verify"