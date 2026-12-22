import json
from pathlib import Path

from ficsit.models import MemorySummary


class MemoryManager:
    def __init__(self, memory_dir: Path):
        self.memory_dir = memory_dir
        self.memory_dir.mkdir(parents=True, exist_ok=True)

    def save(self, summary: MemorySummary):
        path = self.memory_dir / f"session_{summary.session_id}.json"
        with open(path, "w") as f:
            json.dump({
                "session_id": summary.session_id,
                "timestamp": summary.timestamp,
                "project": summary.project,
                "summary": summary.summary,
                "decisions": summary.decisions,
                "completed_tasks": summary.completed_tasks,
                "pending_tasks": summary.pending_tasks,
                "conventions": summary.conventions,
            }, f, indent=2)

    def load_latest(self, project: str) -> MemorySummary | None:
        sessions = self.list_sessions(project)
        if not sessions:
            return None
        return sessions[-1]

    def list_sessions(self, project: str) -> list[MemorySummary]:
        sessions = []
        for p in sorted(self.memory_dir.glob("session_*.json")):
            try:
                with open(p) as f:
                    data = json.load(f)
                if isinstance(data, dict) and data.get("project") == project:
                    sessions.append(MemorySummary(**data))
            except (OSError, ValueError, TypeError):
                continue
        return sessions
