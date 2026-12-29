"""tabmancer's two optional extras, which go together as well as alone: desktop (Qt: the window, `tabmancer
desktop`) and terminal (Textual: the terminal dashboard, `tabmancer --terminal`). Since 0.2.0 the core has
neither: bare `tabmancer` opens the window where Qt is, else the terminal dashboard where Textual is, else says
how to add them (choices).

How to add one (install) names the extras already there too: a uv tool's requirement is replaced, not added to,
so `uv tool install "tabmancer[terminal]"` over a desktop install would take Qt away. It is said the way
tabmancer was installed (updates.upgrade_command): a uv tool, pipx, uvx, pip, uv pip, or a checkout of the source
(uv sync where uv made its .venv, which has no pip; pip install -e in a pip venv).
Neither extra is imported here: both are found without it.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

DESKTOP = "desktop"
TERMINAL = "terminal"
SINCE = "0.2.0"  # the release that took Textual out of the core: an upgrade from 0.1.x leaves it behind


def installed(extra: str) -> bool:
    """Whether the extra's library is there: Qt (desktop.available) or Textual."""
    if extra == DESKTOP:
        from . import desktop

        return desktop.available()
    try:
        return importlib.util.find_spec("textual") is not None
    except (ImportError, ValueError):
        return False


def uv_made(prefix: str) -> bool:
    """Whether uv made this environment: its pyvenv.cfg has a `uv = <version>` line (python -m venv and
    virtualenv write none). uv seeds no pip there, so `pip install` is not the way in."""
    try:
        lines = (Path(prefix) / "pyvenv.cfg").read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return False
    return any(line.partition("=")[0].strip() == "uv" for line in lines)


def requirement(*wanted: str) -> str:
    """'desktop,terminal': the extras wanted and the ones installed already, in a steady order."""
    return ",".join(extra for extra in (DESKTOP, TERMINAL) if extra in wanted or installed(extra))


def install(*wanted: str) -> str:
    """The one command that adds the wanted extras and keeps the ones there, the way tabmancer was installed."""
    from . import updates, winsetup

    if winsetup.home():  # it brings both extras, with a uv that is not on your PATH
        return f"start the setup again, {winsetup.SETUP_URL}"
    extras = requirement(*wanted)
    how = updates.upgrade_command()
    if how is None:  # a checkout of the source (editable), or run from it uninstalled
        where = sys.prefix.replace("\\", "/").lower()
        if "/uv/tools/" in where:
            return f'uv tool install -e ".[{extras}]"'
        if uv_made(sys.prefix):  # uv sync keeps only the extras it is given: each one there, named
            if Path(sys.prefix).name == ".venv":  # the checkout's own: uv sync's
                return "uv sync " + " ".join(f"--extra {extra}" for extra in extras.split(","))
            return f'uv pip install -e ".[{extras}]"'  # a uv venv of its own elsewhere
        return f'pip install -e ".[{extras}]"'
    named = f'"tabmancer[{extras}]"'
    if how.startswith("uv tool"):
        return f"uv tool install {named}"
    if how.startswith("pipx"):
        return f"pipx install --force {named}"
    if how.startswith("uvx"):
        return f"uvx --from {named} tabmancer"
    if into := updates.uv_pip():
        return f"{into} {named}"
    return f"pip install {named}"


def choices(what: str = "The dashboard") -> str:
    """What to add when neither extra is there (bare `tabmancer`, --demo, live, team watch, the shortcut)."""
    return (f"{what} comes with one of tabmancer's extras since {SINCE} (an upgrade from 0.1.x leaves it out):\n"
            f"  the window:        {install(DESKTOP)}\n"
            f"  the terminal one:  {install(TERMINAL)}\n"
            f"  both:              {install(DESKTOP, TERMINAL)}")


def terminal_missing() -> str:
    """`--terminal` (any form) without Textual: how to add it."""
    return f"The terminal dashboard is the terminal extra since {SINCE}: {install(TERMINAL)}"
