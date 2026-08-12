from ficsit.models import ValidationResult
from ficsit.validators.base import Validator


class TestValidator(Validator):
    @property
    def name(self) -> str:
        return "test"

    def validate(self, artifact: dict) -> ValidationResult:
        output = artifact.get("test_output", "")
        exit_code = artifact.get("test_exit_code", 0)
        return self.parse_output(output, exit_code)

    def parse_output(self, output: str, exit_code: int) -> ValidationResult:
        if exit_code == 0:
            return ValidationResult(
                passed=True, validator_name=self.name, message="All tests passed", details={}
            )
        failed_lines = [l for l in output.splitlines() if "FAILED" in l or "ERROR" in l]
        message = "; ".join(failed_lines[:3]) if failed_lines else "Tests failed"
        return ValidationResult(
            passed=False, validator_name=self.name, message=message,
            details={"output": output[:2000]}
        )
