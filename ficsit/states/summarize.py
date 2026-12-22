from ficsit.context_builder import ContextBuilder
from ficsit.lifecycle import TaskStatus, TurnStatus, set_lifecycle
from ficsit.llm.client import LLMClient
from ficsit.states.base import State


class SummarizeState(State):
    def __init__(self, llm: LLMClient, context_builder: ContextBuilder | None = None):
        self.llm = llm
        self.context_builder = context_builder or ContextBuilder()

    def run(self, context: dict) -> str:
        messages = context.setdefault("messages", [])
        if context.get("max_retries_exhausted"):
            validation_status = (
                "The final test attempt failed. Explain the failure and state that the "
                "task remains incomplete."
            )
        elif context.get("unvalidated_completion"):
            operation = context.get("unvalidated_operation", "write")
            validation_status = (
                "No test was required because this was a successful file deletion."
                if operation == "delete"
                else "No test was run because this was a successful simple file write."
            )
        elif context.get("test_ran"):
            validation_status = "A command-based test was run and passed."
        else:
            validation_status = "All configured validation checks passed."
        system_prompt = (
            "You are a coding agent preparing the final response. Summarize what was "
            "completed in one or two concise sentences. State the validation status "
            "accurately. Do not claim tests passed when they were not run."
        )
        summary_request = f"Provide the final completion summary. {validation_status}"
        result = self.llm.chat(
            self.context_builder.build(context, system_prompt, summary_request)
        )
        response = result.assistant_message()
        if not response["content"]:
            response["content"] = validation_status
        messages.append(response)

        if context.get("max_retries_exhausted"):
            turn_status = TurnStatus.FAILED
            task_status = TaskStatus.FAILED
            stop_reason = "max_retries_exhausted"
        else:
            turn_status = TurnStatus.COMPLETED
            task_status = TaskStatus.COMPLETED
            if context.get("unvalidated_operation") == "delete":
                stop_reason = "unvalidated_file_delete"
            elif context.get("unvalidated_completion"):
                stop_reason = "unvalidated_simple_write"
            else:
                stop_reason = "validated"
        set_lifecycle(
            context,
            turn_status,
            task_status,
            stop_reason,
        )
        return "idle"
