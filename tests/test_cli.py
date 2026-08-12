import sys
from collections.abc import Callable
from typing import get_type_hints

import pytest

from ficsit import __version__
from ficsit.cli import build_controller
from ficsit.cli import main as cli_main
from ficsit.config import Config


def test_cli_imports():
    """Just test that cli module can be imported without error."""
    from ficsit import cli

    assert hasattr(cli, "main")


def test_callback_type_hints_are_runtime_resolvable():
    from ficsit.controller import Controller
    from ficsit.states.execute import ExecuteState

    expected = Callable[[str], bool] | None

    assert get_type_hints(build_controller)["user_confirm"] == expected
    assert get_type_hints(Controller.__init__)["user_confirm"] == expected
    assert get_type_hints(ExecuteState.__init__)["user_confirm"] == expected


def test_version_flag_does_not_require_configuration(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["ficsit", "--version"])

    with pytest.raises(SystemExit) as exc_info:
        cli_main()

    assert exc_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"Ficsit {__version__}"


def test_build_controller_scopes_tools_and_guardian_to_launch_directory(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)

    controller = build_controller(Config(), "test-api-key")
    execute_state = controller.states["execute"]
    write_result = execute_state.registry.execute(
        "write_file", {"path": "app.py", "content": "print('ok')"}
    )
    escape_result = execute_state.registry.execute(
        "write_file", {"path": "../escape.py", "content": "nope"}
    )

    assert execute_state.guardian.project_root == tmp_path
    assert write_result["success"] is True
    assert (tmp_path / "app.py").exists()
    assert not (tmp_path / "CODE").exists()
    assert escape_result["error_type"] == "path_outside_workspace"
