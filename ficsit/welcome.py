"""Terminal welcome screen for interactive sessions."""

import os
import shutil
import sys
import unicodedata
from pathlib import Path

from ficsit import __version__


def _fit(value: str, width: int) -> str:
    """Keep the end of a path or model name, accounting for wide characters."""
    value = "".join(c if c.isprintable() else "?" for c in value)
    used = 0
    suffix_start = len(value)
    for index in range(len(value) - 1, -1, -1):
        char = value[index]
        if not unicodedata.combining(char):
            used += 2 if unicodedata.east_asian_width(char) in "WF" else 1
            if used < width:
                suffix_start = index
        if used > width:
            return "…" + value[suffix_start:]
    return value


def render_welcome(
    model: str, workspace: str, columns: int, lines: int, color: bool
) -> str:
    def paint(text: str, style: str) -> str:
        return f"\033[{style}m{text}\033[0m" if color else text

    amber, teal, muted = "38;5;214", "36", "2"
    width = max(1, min(columns - 4, 76))
    title = paint("Ficsit", "1") + paint(f"  v{__version__}", muted)
    rule = paint("━" * min(width, 3), amber) + paint("─" * (width - 3), muted)
    if width < 46 or lines < 13:
        if width < 21:
            title = paint("Ficsit", "1")
        if width >= 13:
            title += "  " + paint("/help", teal)
        return "\n".join(
            [
                "  " + title,
                "  " + _fit(model, width),
                "  " + paint(_fit(workspace, width), muted),
                "  " + rule,
            ]
        )

    robot = [
        paint("    ▄█▄    ", teal),
        paint("  ▄▄▄█▄▄▄  ", amber),
        paint("▄█▀▀▀▀▀▀▀█▄", amber),
        paint("█▌", amber) + paint(" █   █ ", teal) + paint("▐█", amber),
        paint(" ▀█▄▄▄▄▄█▀ ", amber),
        paint("  ▀▀   ▀▀  ", amber),
    ]
    # 11 columns for the mascot, four for the gap, eleven for labels.
    available = width - 26
    info = [
        title,
        paint("Fix it, just sit there.", muted),
        "",
        paint("Model      ", muted) + _fit(model, available),
        paint("Workspace  ", muted) + _fit(workspace, available),
        paint("Routing    ", muted) + paint("Auto", teal),
    ]
    rows = [
        f"  {art}    {text}".rstrip() for art, text in zip(robot, info, strict=True)
    ]
    gap = "   " if width >= 52 else "  "
    modes = gap.join(("/chat", "/read", "/review", "/plan", "/code"))
    commands = (
        paint(modes, teal) + " " * (width - len(modes) - 5) + paint("/help", muted)
    )
    return "\n".join(["", *rows, "", "  " + commands, "  " + rule])


def show_welcome(model: str) -> str:
    """Print the banner and return an escape-free prompt for readline."""
    cwd = Path.cwd()
    home = Path.home()
    workspace = (
        str(Path("~") / cwd.relative_to(home)) if cwd.is_relative_to(home) else str(cwd)
    )
    term = os.environ.get("TERM")
    encoding = sys.stdout.encoding or "ascii"
    if (
        not (sys.stdin.isatty() and sys.stdout.isatty())
        or term == "dumb"
        or encoding.lower().replace("-", "") != "utf8"
    ):
        print(f"Ficsit {__version__}  |  {model}  |  {workspace}")
        print("Auto routing  |  /chat  /read  /review  /plan  /code  |  /help\n")
        return "You: "

    size = shutil.get_terminal_size()
    color = "NO_COLOR" not in os.environ and (
        os.name != "nt" or bool(term or os.getenv("WT_SESSION"))
    )
    print(render_welcome(model, workspace, size.columns, size.lines, color))
    return "  ❯ "
