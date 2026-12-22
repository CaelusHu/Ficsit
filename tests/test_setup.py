import getpass
import os
import secrets
import sys
from types import SimpleNamespace

import pytest
from dotenv import dotenv_values

from ficsit import cli
from ficsit.config import Config, load_config, save_config


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(sys, "argv", ["ficsit"])
    directory = tmp_path / "user"
    monkeypatch.setattr(cli, "get_config_dir", lambda: directory)
    return directory


def respond(monkeypatch, answers, keys):
    inputs = iter(answers)
    passwords = iter(keys)
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    monkeypatch.setattr(getpass, "getpass", lambda prompt: next(passwords))


@pytest.mark.parametrize(
    ("choice", "model", "endpoint"),
    [
        ("1", "gpt-4.1-mini", "https://api.openai.com/v1"),
        (
            "Google",
            "gemini-4-hydrogen",
            "https://generativelanguage.googleapis.com/v1beta/openai/",
        ),
        ("DPSK", "deepseek-v4-flash", "https://api.deepseek.com"),
        ("千问", "qwen-plus", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
    ],
)
def test_first_launch_then_reuse(
    settings, monkeypatch, capsys, choice, model, endpoint
):
    token = secrets.token_hex()
    clients = []
    monkeypatch.setattr(cli, "OpenAIClient", lambda **kwargs: clients.append(kwargs))
    respond(monkeypatch, [choice, "/exit", "/exit"], [token])
    cli.main()
    cli.main()
    output = capsys.readouterr()
    assert output.err.count("首次配置") == 1
    assert output.out.count("Goodbye!") == 2
    expected = {"api_key": token, "model": model, "base_url": endpoint, "timeout": 30.0}
    assert clients == [expected, expected]
    assert token not in output.out + output.err + (settings / "config.toml").read_text()
    assert dotenv_values(settings / ".env")["OPENAI_API_KEY"] == token
    if os.name == "posix":
        assert (settings / ".env").stat().st_mode & 0o777 == 0o600


def test_custom_setup_retries_invalid_inputs_and_preserves_settings(
    settings, monkeypatch
):
    save_config(Config(llm_timeout=90), settings)
    (settings / ".env").write_text("OTHER=value\nOPENAI_API_KEY=  \n")
    token = secrets.token_hex()
    endpoint = "http://localhost:8000/v1"
    respond(
        monkeypatch,
        ["0", "5", "host", "https://host:99999", endpoint, "", "local"],
        [" ", "your-key-here", token],
    )
    config, key = cli.prepare_connection(
        settings, model="temp", base_url="https://temp.example"
    )
    assert (config.model, config.base_url, key) == (
        "temp",
        "https://temp.example",
        token,
    )
    assert load_config(settings) == Config(
        model="local", base_url=endpoint, llm_timeout=90
    )
    assert dotenv_values(settings / ".env") == {
        "OTHER": "value",
        "OPENAI_API_KEY": token,
    }


@pytest.mark.parametrize("value", ["your-key-here", "'  '", "${MISSING_TEST_TOKEN}"])
def test_unconfigured_project_does_not_redirect_saved_key(
    settings, tmp_path, monkeypatch, value
):
    monkeypatch.delenv("MISSING_TEST_TOKEN", raising=False)
    (tmp_path / ".env").write_text(
        f"OPENAI_API_KEY={value}\nOPENAI_BASE_URL=https://project.example\n"
    )
    token = secrets.token_hex()
    respond(monkeypatch, ["3"], [token])
    assert (
        cli.prepare_connection(settings)
        == cli.prepare_connection(settings)
        == (Config(base_url="https://api.deepseek.com"), token)
    )


@pytest.mark.parametrize("error", [KeyboardInterrupt, EOFError, getpass.GetPassWarning])
def test_cancel_or_unsafe_terminal_does_not_save(settings, monkeypatch, error):
    monkeypatch.setattr("builtins.input", lambda prompt: "3")

    def interrupted(prompt):
        raise error

    monkeypatch.setattr(getpass, "getpass", interrupted)
    with pytest.raises(SystemExit, match="取消|隐藏"):
        cli.main()
    assert not settings.exists()


def test_noninteractive_missing_key(settings, monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    monkeypatch.setattr(sys, "argv", ["ficsit", "-p", "hello"])
    with pytest.raises(SystemExit, match="interactive terminal"):
        cli.main()
    assert not settings.exists()


def test_failed_key_save_restores_old_config(settings, monkeypatch):
    previous = Config(model="previous", base_url="https://previous.example")
    save_config(previous, settings)
    respond(monkeypatch, ["1"], [secrets.token_hex()])
    replace = os.replace

    def fail_key_write(src, dest):
        if dest == settings / ".env":
            raise PermissionError
        replace(src, dest)

    monkeypatch.setattr(os, "replace", fail_key_write)
    with pytest.raises(SystemExit, match="无法保存配置"):
        cli.main()
    assert load_config(settings) == previous
    assert list(settings.iterdir()) == [settings / "config.toml"]
