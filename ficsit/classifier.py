from ficsit.models import ClassifierResult, ValidationResult


class FailureClassifier:
    def classify(self, result: ValidationResult) -> ClassifierResult:
        if result.passed:
            return ClassifierResult(failure_type="PASSED", confidence=1.0)

        message = result.message.lower()

        if result.validator_name == "test":
            if "assertionerror" in message or "assert " in message:
                suggestion = "Fix the assertion in the test. Check expected vs actual values."
                return ClassifierResult(
                    failure_type="TEST_FAIL", confidence=0.9, suggestion=suggestion
                )
            elif "modulenotfounderror" in message or "importerror" in message:
                suggestion = "Install missing dependency or fix the import path."
                return ClassifierResult(
                    failure_type="TEST_ERROR", confidence=0.9, suggestion=suggestion
                )
            else:
                return ClassifierResult(
                    failure_type="TEST_FAIL", confidence=0.7,
                    suggestion="Check test output for details."
                )

        if result.validator_name == "lint":
            suggestion = "Fix code style issues as indicated by the linter."
            return ClassifierResult(
                failure_type="LINT_ERROR", confidence=0.9, suggestion=suggestion
            )

        return ClassifierResult(failure_type="UNKNOWN", confidence=0.5)
