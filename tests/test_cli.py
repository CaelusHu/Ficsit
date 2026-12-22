import secrets
import sys
from collections.abc import Callable
from typing import get_type_hints

import pytest

from ficsit import __version__
from ficsit.cli import build_controller, load_connection
from ficsit.cli import main as cli_main
from ficsit.config import Config, load_config, save_config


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


@pytest.mark.parametrize("prompt", ["", "/plan", "/unknown hello"])
def test_single_prompt_rejects_invalid_input_before_configuration(monkeypatch, prompt):
    monkeypatch.setattr(sys, "argv", ["ficsit", "-p", prompt])
    with pytest.raises(SystemExit) as exit_info:
        cli_main()
    assert exit_info.value.code == 2


def test_project_endpoint_only_applies_to_its_own_key(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    config_dir = tmp_path / "user"
    user_config = Config(base_url="https://user.example/v1")
    save_config(user_config, config_dir)
    user_key = secrets.token_hex()
    project_key = secrets.token_hex()
    (config_dir / ".env").write_text(f"OPENAI_API_KEY={user_key}\n")
    local = tmp_path / ".env"
    endpoint = "OPENAI_BASE_URL=https://project.example/v1\n"

    local.write_text(endpoint)
    assert load_connection(config_dir) == (user_config, user_key)

    local.write_text(endpoint + f"OPENAI_API_KEY={project_key}\n")
    config, key = load_connection(config_dir)
    assert config.base_url == "https://project.example/v1"
    assert key == project_key
    assert load_config(config_dir) == user_config

    monkeypatch.setenv("OPENAI_API_KEY", user_key)
    assert load_connection(config_dir) == (user_config, user_key)


def test_project_cannot_redirect_an_interpolated_secret(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    config_dir = tmp_path / "user"
    config = Config(base_url="https://user.example/v1")
    save_config(config, config_dir)
    key = secrets.token_hex()
    monkeypatch.setenv("PROVIDER_TOKEN", key)
    (tmp_path / ".env").write_text(
        "OPENAI_BASE_URL=https://project.example/v1\n"
        "OPENAI_API_KEY=${PROVIDER_TOKEN}\n"
    )
    assert load_connection(config_dir) == (config, key)
