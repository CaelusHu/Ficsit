from dataclasses import dataclass
from pathlib import Path

from ficsit.models import Action, GuardResult


@dataclass
class GuardRule:
    pattern: str
    severity: str
    intercept: str

    def matches(self, action: Action) -> bool:
        if action.tool_name == "run_shell":
            cmd = action.arguments.get("command", "").lower()
            return self.pattern.lower() in cmd
        if action.tool_name == "write_file":
            path = action.arguments.get("path", "")
            content = action.arguments.get("content", "")
            return (
                self.pattern.lower() in path.lower()
                or self.pattern.lower() in content.lower()
            )
        if action.tool_name == "delete_file":
            path = action.arguments.get("path", "")
            return self.pattern.lower() in path.lower()
        if action.tool_name in ("read_file", "read_lines"):
            path = action.arguments.get("path", "")
            return self.pattern.lower() in path.lower()
        return False


DANGER_RULES = [
    GuardRule("rm -rf /", "critical", "deny"),
    GuardRule("rm -rf /*", "critical", "deny"),
    GuardRule("shutdown", "critical", "deny"),
    GuardRule("reboot", "critical", "deny"),
    GuardRule("rm -rf .", "high", "ask"),
    GuardRule("chmod 777", "critical", "deny"),
    GuardRule("/etc/", "critical", "deny"),
    GuardRule("/.ssh/", "critical", "deny"),
    GuardRule(".git/", "critical", "deny"),
    GuardRule("sk-", "critical", "deny"),
    GuardRule("API_KEY", "critical", "deny"),
    GuardRule("DROP TABLE", "high", "ask"),
    GuardRule("DROP DATABASE", "high", "ask"),
    GuardRule("mkfs", "critical", "deny"),
    GuardRule("dd if=", "critical", "deny"),
    GuardRule("curl", "critical", "deny"),
    GuardRule("wget", "high", "ask"),
    GuardRule("../", "high", "deny"),
]


class Guardian:
    def __init__(
        self, rules: list[GuardRule] | None = None, project_root: str | None = None
    ):
        self.rules = DANGER_RULES if rules is None else rules
        self.project_root = Path(project_root).resolve() if project_root else None

    def _check_path_boundary(self, path: str) -> bool:
        if self.project_root is None:
            return True
        raw_path = Path(path)
        resolved = (
            raw_path.resolve()
            if raw_path.is_absolute()
            else (self.project_root / raw_path).resolve()
        )
        try:
            resolved.relative_to(self.project_root)
            return True
        except ValueError:
            return False

    def check(self, action: Action) -> GuardResult:
        if action.tool_name in (
            "read_file",
            "write_file",
            "delete_file",
            "read_lines",
            "list_dir",
            "search_files",
            "grep_code",
        ):
            path = action.arguments.get("path", ".")
            if not self._check_path_boundary(path):
                return GuardResult(
                    intercepted=True,
                    intercept="deny",
                    reason=f"Path escapes project root: {path}",
                )

        pending = GuardResult(intercepted=False)
        for rule in self.rules:
            if rule.matches(action):
                match = GuardResult(
                    intercepted=True,
                    intercept=rule.intercept,
                    reason=f"Matched rule: {rule.pattern} (severity={rule.severity})",
                )
                if rule.intercept == "deny":
                    return match
                if not pending.intercepted:
                    pending = match
        return pending
