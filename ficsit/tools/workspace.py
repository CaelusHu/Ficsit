from collections.abc import Iterator
from pathlib import Path

from ficsit.tools.base import Tool

SEARCH_EXCLUSIONS = {
    ".bench",
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "node_modules",
}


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
            raise WorkspacePathError(f"Path escapes workspace: {raw_path}") from exc
        return resolved

    def can_read_content(self, path: Path) -> bool:
        """Apply the same exclusions to direct reads and recursive searches."""
        parts = [
            part.casefold() for part in path.relative_to(self.workspace_root).parts
        ]
        if ".git" in parts or ".ssh" in parts:
            return False
        name = path.name.casefold()
        return name == ".env.example" or (
            name != ".env" and not name.startswith(".env.")
        )

    def search_paths(self, root: Path, pattern: str) -> Iterator[Path]:
        """Omit generated trees from broad searches. Explicit roots still work."""
        recursive = pattern.startswith("**/")
        for path in root.glob(pattern):
            if recursive and SEARCH_EXCLUSIONS.intersection(
                path.relative_to(root).parts
            ):
                continue
            try:
                resolved = self.resolve_path(path)
            except WorkspacePathError:
                continue
            if resolved.is_relative_to(root):
                yield resolved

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
