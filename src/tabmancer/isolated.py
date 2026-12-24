"""tabmancer's modules run by an isolated Python (-I), from the commands agy keeps in its own settings.

Isolated, because they start in a project's folder, whose files must not be imported in the place of Python's own.
But -I also leaves out your own site folder, where `pip install --user` puts tabmancer: `python -I -m tabmancer...`
finds nothing there. Only for such an install the command names this file instead, which adds that folder, last, and
runs the module. Everywhere else the command stays word for word what it was, so nobody has to install again.
"""

from __future__ import annotations

import runpy
import sys
from collections.abc import Callable
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent


def in_user_site() -> bool:
    """Whether this tabmancer lies in the user's own site folder (pip install --user)."""
    import site

    try:
        return PACKAGE.parent == Path(site.getusersitepackages()).resolve()
    except (OSError, RuntimeError, TypeError, AttributeError):  # a Python with no such folder
        return False


def arguments(module: str, word: Callable[[str], str]) -> str:
    """What follows the interpreter to run this module isolated. word: quotes a path for the shell it goes to."""
    return f"-I {word(str(PACKAGE / Path(__file__).name))} {module}" if in_user_site() else f"-I -m {module}"


if __name__ == "__main__":
    sys.path.append(str(PACKAGE.parent))
    del sys.argv[0]  # the module's own name takes this file's place
    if sys.argv and sys.argv[0].startswith("tabmancer."):
        runpy.run_module(sys.argv[0], run_name="__main__", alter_sys=True)
