from ficsit.states.base import State


class ReportState(State):
    def run(self, context: dict) -> str:
        if context.get("all_validations_passed"):
            context["messages"].append({
                "role": "assistant",
                "content": "All validations passed. Task complete!"
            })
        elif context.get("max_retries_exhausted"):
            lv = context.get("last_validation")
            lc = context.get("last_classification")
            msg = f"Max retries exhausted. Last error: {lv.message if lv else 'unknown'}"
            if lc:
                msg += f" (type: {lc.failure_type})"
            context["messages"].append({"role": "assistant", "content": msg})
        return "idle"