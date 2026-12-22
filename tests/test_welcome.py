import os
import re
import sys

import pytest

from ficsit import __version__
from ficsit.welcome import render_welcome, show_welcome


def test_banner_color_preserves_layout():
    args = ("deepseek-v4-flash", "~/Projects/Ficsit", 80, 24)
    plain = render_welcome(*args, color=False)
    colored = render_welcome(*args, color=True)
    assert "\033[" in colored
    assert re.sub(r"\033\[[0-9;]*m", "", colored) == plain
    assert f"Ficsit  v{__version__}" in plain
    assert "deepseek-v4-flash" in plain
    assert "~/Projects/Ficsit" in plain
    assert all(
        command in plain
        for command in ("/chat", "/read", "/review", "/plan", "/code", "/help")
    )


@pytest.mark.parametrize("columns,lines", [(50, 24), (42, 24), (80, 10), (20, 15)])
def test_small_terminals_and_wide_paths(columns, lines):
    welcome = render_welcome(
        "model-" * 10, "目录/" * 20 + "项目", columns, lines, False
    )
    assert "项目" in welcome
    assert "……" not in welcome
    assert ("▄█▄" in welcome) == (columns >= 50 and lines >= 13)
    for row in welcome.splitlines():
        width = sum(2 if char in "目录项目" else 1 for char in row)
        assert width < columns


def test_terminal_prompt_and_no_color(monkeypatch, capsys):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setattr("shutil.get_terminal_size", lambda: os.terminal_size((80, 24)))
    assert show_welcome("model") == "  ❯ "
    output = capsys.readouterr().out
    assert "▄█▄" in output
    assert "\033" not in output


def test_redirected_output_has_no_terminal_graphics(capsys):
    assert show_welcome("model") == "You: "
    output = capsys.readouterr().out
    assert "Ficsit" in output
    assert "▄█▄" not in output
    assert "\033" not in output
