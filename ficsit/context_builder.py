import re

from ficsit.prompts import vendor_system_prompt

DISPLAY_TAG_RE = re.compile(r"^\[(?:chat|read|review|plan|coding|status)\]\s")


class ContextBuilder:
    """Build the model-visible context for one agent-state invocation."""

    def build_route(self, context: dict, prompt: str, user_input: str) -> list[dict]:
        """Route from recent dialogue, without replaying tool output or internal plans."""
        recent = []
        for message in reversed(context.get("messages", [])):
            role = message.get("role")
            content = message.get("content")
            if role not in ("user", "assistant") or not isinstance(content, str):
                continue
            if message.get("tool_calls") or content.startswith("[status] "):
                continue
            if role == "assistant" and recent and recent[-1]["role"] == "assistant":
                continue
            recent.append({"role": role, "content": content[:1500]})
            if len(recent) == 6:
                break
        return self.build({"messages": recent[::-1]}, prompt, user_input)

    def build(
        self,
        context: dict,
        system_prompt: str,
        user_message: str | None = None,
        preserve_tool_protocol: bool = False,
    ) -> list[dict]:
        system_content = "\n\n".join(
            part
            for part in (
                vendor_system_prompt(),
                system_prompt,
                self._runtime_context(context),
            )
            if part
        )
        messages = [{"role": "system", "content": system_content}]
        messages.extend(
            self._history(
                context.get("messages", []),
                preserve_tool_protocol=preserve_tool_protocol,
            )
        )
        if user_message is not None:
            messages.append({"role": "user", "content": user_message})
        return messages

    def _runtime_context(self, context: dict) -> str:
        lines = ["Runtime task context:"]

        intent = context.get("intent")
        if intent:
            lines.append(f"- Current intent: {intent}")

        task_request = context.get("task_request")
        if task_request:
            lines.append(f"- Original task request: {task_request}")

        requirements = context.get("clarified_requirements")
        if requirements:
            lines.append(f"- Confirmed requirements: {requirements}")

        plan = context.get("plan")
        if plan:
            lines.append(f"- Active plan: {plan}")

        feedback = context.get("feedback")
        if feedback:
            lines.append(f"- Latest validation feedback: {feedback}")

        retry_count = context.get("retry_count")
        if retry_count:
            lines.append(f"- Validation retries used: {retry_count}")

        if context.get("tool_executed"):
            lines.append("- Tools have been executed in this task.")

        successful_tools = context.get("successful_tools", [])
        if successful_tools:
            lines.append(f"- Successful tools: {', '.join(successful_tools)}")

        if context.get("unvalidated_completion"):
            lines.append("- This is an unvalidated simple file-write completion.")

        artifact = context.get("artifact")
        if isinstance(artifact, dict) and "test_exit_code" in artifact:
            lines.append(f"- Latest test exit code: {artifact['test_exit_code']}")

        if context.get("test_ran"):
            lines.append(
                f"- Latest test command: {context.get('test_command', 'unknown')}"
            )

        if context.get("guardian_denied"):
            lines.append("- A Guardian policy block occurred earlier in this task.")

        return "\n".join(lines)

    def _history(
        self, history: list[dict], preserve_tool_protocol: bool = False
    ) -> list[dict]:
        cleaned_history = []
        for message in history:
            cleaned_message = dict(message)
            if not preserve_tool_protocol:
                cleaned_message.pop("reasoning_content", None)
            content = cleaned_message.get("content")
            if cleaned_message.get("role") == "assistant" and isinstance(content, str):
                cleaned_message["content"] = DISPLAY_TAG_RE.sub("", content)
            if not preserve_tool_protocol and cleaned_message.get("tool_calls"):
                tool_names = [
                    call.get("function", {}).get("name", "unknown")
                    for call in cleaned_message["tool_calls"]
                ]
                prefix = f"Tool calls made: {', '.join(tool_names)}."
                cleaned_message = {
                    "role": "assistant",
                    "content": " ".join(
                        part
                        for part in (cleaned_message.get("content"), prefix)
                        if part
                    ),
                }
            elif not preserve_tool_protocol and cleaned_message.get("role") == "tool":
                tool_call_id = cleaned_message.get("tool_call_id", "unknown")
                cleaned_message = {
                    "role": "assistant",
                    "content": (
                        f"Tool result for {tool_call_id}: "
                        f"{cleaned_message.get('content', '')}"
                    ),
                }
            if (
                not preserve_tool_protocol
                and cleaned_message.get("role") == "assistant"
                and cleaned_history
                and cleaned_history[-1].get("role") == "assistant"
            ):
                previous = cleaned_history[-1].get("content") or ""
                current = cleaned_message.get("content") or ""
                cleaned_history[-1]["content"] = "\n".join(
                    part for part in (previous, current) if part
                )
                continue

            cleaned_history.append(cleaned_message)
        return cleaned_history
