from enum import StrEnum


class TurnStatus(StrEnum):
    RUNNING = "running"
    WAITING_FOR_USER = "waiting_for_user"
    ANSWERED = "answered"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    FAILED = "failed"
    LIMIT_REACHED = "limit_reached"


class TaskStatus(StrEnum):
    ACTIVE = "active"
    WAITING_FOR_USER = "waiting_for_user"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    FAILED = "failed"


def set_lifecycle(
    context: dict,
    turn_status: TurnStatus,
    task_status: TaskStatus,
    stop_reason: str | None = None,
) -> None:
    """Record the outcome of the current turn and the containing task."""
    context["turn_status"] = turn_status.value
    context["task_status"] = task_status.value
    if stop_reason is None:
        context.pop("stop_reason", None)
    else:
        context["stop_reason"] = stop_reason
