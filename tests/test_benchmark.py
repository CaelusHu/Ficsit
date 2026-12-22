"""Exercise the benchmark protocol without optional packages or network access."""

import io
import json
import tarfile
from types import SimpleNamespace

import pytest

from benchmarks import run
from benchmarks.data import paired, select
from benchmarks.sandbox import GradingContainers, RemoteTools, tools_archive


def test_selection_is_reproducible_and_balanced():
    rows = [
        {"instance_id": f"{repo}-{i}", "repo": repo}
        for repo in ("b", "a", "c")
        for i in range(4)
    ]
    sample = select(rows, limit=3)
    assert sample == select(rows[::-1], limit=3)
    assert [row["repo"] for row in sample] == ["a", "b", "c"]
    assert select(rows, ids=["a-1", "b-1"]) == [rows[5], rows[1]]
    for invalid in (["x"], ["a-1", "a-1"]):
        with pytest.raises(ValueError):
            select(rows, ids=invalid)
    with pytest.raises(ValueError):
        select(rows, limit=0)


def test_comparison_uses_only_common_instance_ids():
    ours = {"a": True, "b": False, "c": True, "d": False, "only-us": True}
    theirs = {"a": False, "b": True, "c": True, "d": False, "only-them": False}
    assert paired(ours, theirs) == {
        "matched": 4,
        "wins": 1,
        "losses": 1,
        "ties": 2,
        "ours": 2,
        "other": 2,
    }


def test_tool_bundle_excludes_config_and_secrets():
    with tarfile.open(fileobj=io.BytesIO(tools_archive())) as archive:
        paths = archive.getnames()
    assert "agent/ficsit/tools/run_shell.py" in paths
    assert all(
        p == "agent/ficsit/__init__.py"
        or (p.startswith("agent/ficsit/tools/") and p.endswith(".py"))
        for p in paths
    )


def test_isolated_execution_and_grading(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "host-only-value")

    def execute(cmd, **kwargs):
        assert kwargs["workdir"] == "/testbed"
        assert "host-only-value" not in str((cmd, kwargs))
        assert json.loads(cmd[-1]) == ["run_shell", {"command": "pwd"}]
        return 0, (b'{"success":true}', None)

    tools = RemoteTools(SimpleNamespace(exec_run=execute))
    assert tools.execute("run_shell", {"command": "pwd"})["success"]
    assert tools.calls == ["run_shell"]
    options = GradingContainers(SimpleNamespace(create=lambda **kw: kw)).create(
        cap_add=["SYS_ADMIN"]
    )
    assert "cap_add" not in options and options["network_disabled"]


def test_api_budget_retains_partial_diff_without_exposing_gold(monkeypatch):
    class Controller:
        def __init__(self):
            self.llm = SimpleNamespace(set_status_callback=self.set_callback)

        def set_callback(self, callback):
            self.event = callback

        def run(self, prompt, context):
            assert prompt == run.INSTRUCTION + "issue"
            self.event("connecting")
            self.event("thinking")
            self.event("connecting")
            pytest.fail("budget did not stop the second request")

    monkeypatch.setattr(run, "build_controller", lambda *args, **kwargs: Controller())
    monkeypatch.setattr(run, "git", lambda *args: "base")
    monkeypatch.setattr(run, "patch", lambda *args: "diff")
    result = run.solve(
        None,
        {"problem_statement": "issue", "patch": "gold", "test_patch": "hidden"},
        None,
        None,
        1,
    )
    assert result["stop"] == "api_call_limit"
    assert result["calls"] == 1 and result["model_patch"] == "diff"


def test_partial_results_and_resume_do_not_rerun_agent(tmp_path, monkeypatch):
    row = {"instance_id": "demo"}
    result = {
        "instance_id": "demo",
        "model_name_or_path": "agent",
        "model_patch": "diff",
        "agent_completed": True,
        "calls": 1,
        "seconds": 2,
        "tools": ["write_file"],
    }
    run.save(tmp_path / "demo.json", result)
    manifest = {"ids": ["demo"], "suite": "dev"}
    assert run.report(tmp_path, manifest, False) == 1
    assert not (tmp_path / "comparison.json").exists()
    monkeypatch.setattr(run, "workspace", lambda *args: pytest.fail("reran agent"))
    monkeypatch.setattr(run, "grade", lambda *args: False)
    monkeypatch.setattr(run, "check_environment", lambda *args: False)
    pending = run.solve_and_grade(None, row, tmp_path, None, None, 2, "agent")
    assert pending["grading_error"] == "reference_patch_failed"
    assert "resolved" not in pending
    monkeypatch.setattr(run, "check_environment", lambda *args: True)
    run.solve_and_grade(None, row, tmp_path, None, None, 2, "agent")
    monkeypatch.setattr(run, "grade", lambda *args: pytest.fail("repeated grading"))
    run.solve_and_grade(None, row, tmp_path, None, None, 2, "agent")
    assert run.report(tmp_path, manifest, False) == 0
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["false_completions"] == 1 and summary["resolved"] == 0
    assert json.loads((tmp_path / "predictions.jsonl").read_text()) == run.prediction(
        result
    )
