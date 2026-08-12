from ficsit.lifecycle import TaskStatus, TurnStatus, set_lifecycle
from ficsit.states.base import State


class ReportState(State):
    def run(self, context: dict) -> str:
        if context.get("agent_error"):
            set_lifecycle(
                context,
                TurnStatus.FAILED,
                TaskStatus.FAILED,
                "agent_error",
            )
            context["messages"].append(
                {
                    "role": "assistant",
                    "content": f"Agent stopped: {context['agent_error']}",
                }
            )
        elif context.get("max_loop_reached"):
            set_lifecycle(
                context,
                TurnStatus.LIMIT_REACHED,
                TaskStatus.FAILED,
                "max_loop_reached",
            )
            context["messages"].append(
                {
                    "role": "assistant",
                    "content": "Agent loop limit reached. Task not completed.",
                }
            )
        elif context.get("max_tool_calls_reached"):
            set_lifecycle(
                context,
                TurnStatus.LIMIT_REACHED,
                TaskStatus.FAILED,
                "max_tool_calls_reached",
            )
            context["messages"].append(
                {
                    "role": "assistant",
                    "content": "Tool call limit reached. Task not completed.",
                }
            )
        elif context.get("guardian_denied"):
            set_lifecycle(
                context,
                TurnStatus.BLOCKED,
                TaskStatus.BLOCKED,
                "guardian_denied",
            )
            context["messages"].append(
                {
                    "role": "assistant",
                    "content": "Actions were blocked by Guardian. Task not completed.",
                }
            )
        elif context.get("task_incomplete"):
            set_lifecycle(
                context,
                TurnStatus.FAILED,
                TaskStatus.FAILED,
                "task_incomplete",
            )
            reason = context.get("incomplete_reason", "Task did not complete.")
            context["messages"].append(
                {
                    "role": "assistant",
                    "content": f"Task not completed: {reason}",
                }
            )
        elif context.get("validation_missing"):
            set_lifecycle(
                context,
                TurnStatus.FAILED,
                TaskStatus.FAILED,
                "validation_missing",
            )
            context["messages"].append(
                {
                    "role": "assistant",
                    "content": (
                        "Task actions completed, but no validation result was produced."
                    ),
                }
            )
        elif context.get("all_validations_passed"):
            set_lifecycle(
                context,
                TurnStatus.COMPLETED,
                TaskStatus.COMPLETED,
                "validated",
            )
            context["messages"].append(
                {
                    "role": "assistant",
                    "content": "All validations passed. Task complete!",
                }
            )
        elif context.get("max_retries_exhausted"):
            set_lifecycle(
                context,
                TurnStatus.FAILED,
                TaskStatus.FAILED,
                "max_retries_exhausted",
            )
            lv = context.get("last_validation")
            lc = context.get("last_classification")
            msg = (
                f"Max retries exhausted. Last error: {lv.message if lv else 'unknown'}"
            )
            if lc:
                msg += f" (type: {lc.failure_type})"
            context["messages"].append({"role": "assistant", "content": msg})
        return "idle"
