from ficsit.classifier import FailureClassifier
from ficsit.states.base import State
from ficsit.validators.base import Validator


class VerifyState(State):
    def __init__(
        self,
        validators: list[Validator],
        classifier: FailureClassifier,
        max_retries: int = 3,
    ):
        self.validators = validators
        self.classifier = classifier
        self.max_retries = max_retries

    def run(self, context: dict) -> str:
        if context.get("guardian_denied"):
            return "report"
        if not context.get("tool_executed"):
            if context.get("intent") == "coding":
                context["task_incomplete"] = True
                context["incomplete_reason"] = (
                    "No tool was executed for this coding task."
                )
            return "report"

        retry_count = context.get("retry_count", 0)
        artifact = context.get("artifact", {})
        if context.get("intent") == "coding" and not artifact:
            if self._is_simple_unvalidated_write(context):
                context["unvalidated_completion"] = True
                return "summarize"
            if self._is_unvalidated_delete(context):
                context["unvalidated_completion"] = True
                context["unvalidated_operation"] = "delete"
                return "summarize"
            if self.validators:
                context["validation_missing"] = True
                return "report"

        all_passed = True
        ran_validator = False
        for validator in self.validators:
            if not self._has_artifact_for(validator, artifact):
                continue
            ran_validator = True
            result = validator.validate(artifact)
            if not result.passed:
                all_passed = False
                cr = self.classifier.classify(result)
                context["last_validation"] = result
                context["last_classification"] = cr

                if cr.failure_type == "PASSED":
                    continue

                if retry_count < self.max_retries:
                    context["retry_count"] = retry_count + 1
                    context["feedback"] = (
                        f"[FEEDBACK] Validation failed: {result.message}\n"
                        f"Type: {cr.failure_type}\n"
                        f"Suggestion: {cr.suggestion}"
                    )
                    return "execute"

        if all_passed and ran_validator:
            context["all_validations_passed"] = True
            return "summarize"

        if ran_validator:
            context["max_retries_exhausted"] = True
            return "summarize"

        if context.get("intent") == "coding":
            context["validation_missing"] = True
            return "report"

        return "report"

    @staticmethod
    def _is_simple_unvalidated_write(context: dict) -> bool:
        successful_tools = context.get("successful_tools", [])
        return bool(successful_tools) and set(successful_tools) == {"write_file"}

    @staticmethod
    def _is_unvalidated_delete(context: dict) -> bool:
        successful_tools = set(context.get("successful_tools", []))
        allowed_tools = {
            "delete_file",
            "grep_code",
            "list_dir",
            "read_file",
            "read_lines",
            "search_files",
        }
        return "delete_file" in successful_tools and successful_tools <= allowed_tools

    @staticmethod
    def _has_artifact_for(validator: Validator, artifact: dict) -> bool:
        validator_name = getattr(validator, "name", "")
        if validator_name == "test":
            return "test_exit_code" in artifact
        if validator_name == "lint":
            return "lint_exit_code" in artifact
        return True
