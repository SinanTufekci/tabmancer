"""tabmancer's two optional extras, which go together as well as alone: desktop (Qt: the window, `tabmancer
desktop`) and terminal (Textual: the terminal dashboard, `tabmancer --terminal`). Since 0.2.0 the core has
neither: bare `tabmancer` opens the window where Qt is, else the terminal dashboard where Textual is, else says
how to add them (choices).

How to add one (install) names the extras already there too: a uv tool's requirement is replaced, not added to,
so `uv tool install "tabmancer[terminal]"` over a desktop install would take Qt away. It is said the way
tabmancer was installed (updates.upgrade_command): a uv tool, pipx, uvx, pip, or a checkout of the source.
Neither extra is imported here: both are found without it.
"""

from __future__ import annotations

import importlib.util
import sys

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


def requirement(*wanted: str) -> str:
    """'desktop,terminal': the extras wanted and the ones installed already, in a steady order."""
    return ",".join(extra for extra in (DESKTOP, TERMINAL) if extra in wanted or installed(extra))


def install(*wanted: str) -> str:
    """The one command that adds the wanted extras and keeps the ones there, the way tabmancer was installed."""
    from . import updates

    extras = requirement(*wanted)
    how = updates.upgrade_command()
    if how is None:  # a checkout of the source (editable), or run from it uninstalled
        where = sys.prefix.replace("\\", "/").lower()
        tool = "uv tool install -e" if "/uv/tools/" in where else "pip install -e"
        return f'{tool} ".[{extras}]"'
    named = f'"tabmancer[{extras}]"'
    if how.startswith("uv tool"):
        return f"uv tool install {named}"
    if how.startswith("pipx"):
        return f"pipx install --force {named}"
    if how.startswith("uvx"):
        return f"uvx --from {named} tabmancer"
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
