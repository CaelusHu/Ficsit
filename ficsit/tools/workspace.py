from pathlib import Path

from ficsit.tools.base import Tool


class WorkspacePathError(ValueError):
    pass


class WorkspaceTool(Tool):
    def __init__(self, workspace_root: str | Path = "."):
        self.workspace_root = Path(workspace_root).resolve()

    def resolve_path(self, raw_path: str | Path = ".") -> Path:
        path = Path(raw_path)
        candidate = path if path.is_absolute() else self.workspace_root / path
        resolved = candidate.resolve()
        try:
            resolved.relative_to(self.workspace_root)
        except ValueError as exc:
            raise WorkspacePathError(
                f"Path escapes workspace: {raw_path}"
            ) from exc
        return resolved

    @staticmethod
    def path_error(error: WorkspacePathError) -> dict:
        return {
            "success": False,
            "error": str(error),
            "error_type": "path_outside_workspace",
        }

    @staticmethod
    def validate_glob(pattern: str) -> None:
        pattern_path = Path(pattern)
        if pattern_path.is_absolute() or ".." in pattern_path.parts:
            raise WorkspacePathError(f"Glob escapes workspace: {pattern}")
