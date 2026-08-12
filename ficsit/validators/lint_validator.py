from ficsit.models import ValidationResult
from ficsit.validators.base import Validator


class LintValidator(Validator):
    @property
    def name(self) -> str:
        return "lint"

    def validate(self, artifact: dict) -> ValidationResult:
        output = artifact.get("lint_output", "")
        exit_code = artifact.get("lint_exit_code", 0)
        return self.parse_output(output, exit_code)

    def parse_output(self, output: str, exit_code: int) -> ValidationResult:
        if exit_code == 0:
            return ValidationResult(
                passed=True, validator_name=self.name, message="No lint errors", details={}
            )
        error_lines = [l for l in output.splitlines() if "error" in l.lower() or "E" in l.split()[:1]]
        message = "; ".join(error_lines[:3]) if error_lines else "Lint errors found"
        return ValidationResult(
            passed=False, validator_name=self.name, message=message,
            details={"output": output[:2000]}
        )
