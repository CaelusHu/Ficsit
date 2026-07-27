from ficsit.states.base import State
from ficsit.validators.base import Validator
from ficsit.classifier import FailureClassifier


class VerifyState(State):
    def __init__(self, validators: list[Validator], classifier: FailureClassifier, max_retries: int = 3):
        self.validators = validators
        self.classifier = classifier
        self.max_retries = max_retries

    def run(self, context: dict) -> str:
        retry_count = context.get("retry_count", 0)
        artifact = context.get("artifact", {})

        all_passed = True
        for validator in self.validators:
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

        if all_passed:
            context["all_validations_passed"] = True
            return "report"

        context["max_retries_exhausted"] = True
        return "report"