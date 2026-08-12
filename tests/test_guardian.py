from ficsit.guardian import Guardian
from ficsit.models import Action


def test_deny_critical_shell():
    guardian = Guardian()
    result = guardian.check(Action("run_shell", {"command": "rm -rf /"}, raw=""))
    assert result.intercepted == True
    assert result.intercept == "deny"


def test_allow_safe_command():
    guardian = Guardian()
    result = guardian.check(Action("run_shell", {"command": "ls -la"}, raw=""))
    assert result.intercepted == False


def test_ask_for_medium_risk():
    guardian = Guardian()
    result = guardian.check(Action("run_shell", {"command": "rm -rf ./node_modules"}, raw=""))
    assert result.intercepted == True
    assert result.intercept == "ask"


def test_deny_credential_in_code():
    guardian = Guardian()
    result = guardian.check(
        Action("write_file", {"path": "config.py", "content": "API_KEY = 'sk-xxx'"}, raw="")
    )
    assert result.intercepted == True
    assert result.intercept == "deny"


def test_deny_system_file_write():
    guardian = Guardian()
    result = guardian.check(
        Action("write_file", {"path": "/etc/passwd", "content": "hacker"}, raw="")
    )
    assert result.intercepted == True
    assert result.intercept == "deny"


def test_allow_normal_file_write():
    guardian = Guardian()
    result = guardian.check(
        Action("write_file", {"path": "src/main.py", "content": "print('hello')"}, raw="")
    )
    assert result.intercepted == False


def test_project_root_resolves_relative_paths_from_workspace(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    elsewhere = tmp_path / "elsewhere"
    workspace.mkdir()
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    guardian = Guardian(project_root=str(workspace))

    inside = guardian.check(Action("read_file", {"path": "src/app.py"}, raw=""))
    outside = guardian.check(Action("read_file", {"path": "../secret"}, raw=""))

    assert inside.intercepted is False
    assert outside.intercepted is True
    assert outside.intercept == "deny"


def test_drop_table():
    guardian = Guardian()
    result = guardian.check(Action("run_shell", {"command": "DROP TABLE users"}, raw=""))
    assert result.intercepted == True
    assert result.intercept == "ask"
