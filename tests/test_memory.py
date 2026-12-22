import tempfile
from pathlib import Path

from ficsit.memory import MemoryManager
from ficsit.models import MemorySummary


def test_save_and_load():
    with tempfile.TemporaryDirectory() as tmp:
        mem = MemoryManager(Path(tmp))
        summary = MemorySummary(
            session_id="001", timestamp="2026-01-01T00:00:00Z", project="/test",
            summary="did work", decisions=["use pytest"], completed_tasks=["task1"],
            pending_tasks=["task2"], conventions=["type hints"],
        )
        mem.save(summary)
        loaded = mem.load_latest("/test")
        assert loaded is not None
        assert loaded.session_id == "001"
        assert loaded.summary == "did work"
        assert loaded.decisions == ["use pytest"]


def test_load_latest_by_project():
    with tempfile.TemporaryDirectory() as tmp:
        mem = MemoryManager(Path(tmp))
        s1 = MemorySummary("001", "2026-01-01T00:00:00Z", "/project-a", "work a", [], [], [], [])
        s2 = MemorySummary("002", "2026-01-02T00:00:00Z", "/project-a", "work b", [], [], [], [])
        s3 = MemorySummary("003", "2026-01-03T00:00:00Z", "/project-b", "work c", [], [], [], [])
        mem.save(s1)
        mem.save(s2)
        mem.save(s3)
        latest = mem.load_latest("/project-a")
        assert latest is not None
        assert latest.session_id == "002"


def test_load_latest_no_memory():
    with tempfile.TemporaryDirectory() as tmp:
        mem = MemoryManager(Path(tmp))
        result = mem.load_latest("/nonexistent")
        assert result is None


def test_list_sessions():
    with tempfile.TemporaryDirectory() as tmp:
        mem = MemoryManager(Path(tmp))
        s1 = MemorySummary("001", "2026-01-01T00:00:00Z", "/p", "a", [], [], [], [])
        s2 = MemorySummary("002", "2026-01-02T00:00:00Z", "/p", "b", [], [], [], [])
        mem.save(s1)
        mem.save(s2)
        sessions = mem.list_sessions("/p")
        assert len(sessions) == 2
