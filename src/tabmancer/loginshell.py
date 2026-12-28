"""What your shell would have told tabmancer, where no shell started it: from an applications menu, Finder or at login on
macOS and Linux a program gets a short PATH and none of what your shell's own files set, so claude, tmux or uv are not
found, and a CLAUDE_CONFIG_DIR of yours is not known. ask() starts your login shell once, beside whatever else is made
ready, to print its environment; take() has it, or goes on without after SECONDS. Started from a terminal, or on Windows,
neither does anything."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import IO

SECONDS = 5.0  # a shell that takes longer (it waits for a key, say) is ended, and its answer done without
# Beside PATH, what says where the CLIs' and tabmancer's folders are: else the menu's window would be another one than
# the terminal's.
FOLDERS = ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "TABMANCER_CONFIG_DIR", "XDG_CONFIG_HOME")
PLACES = ("~/.local/bin", "/opt/homebrew/bin", "/usr/local/bin")  # where they mostly are, should the shell say nothing
ENV = "/usr/bin/env"  # a program by its path: fish and the others have a syntax of their own
# A terminal on Linux starts bash as no login shell: it reads .bashrc, which a .bash_profile of somebody's (nvm's or
# rustup's, say) need not. So bash prints what its login files said, then reads .bashrc unless they name it, and prints
# again: the later one counts, and the first is there should .bashrc take too long.
BASH = f"""{ENV}
for _tabmancer in ~/.bash_profile ~/.bash_login ~/.profile; do [ ! -r "$_tabmancer" ] || break; done
_tabmancer=$(<"$_tabmancer")
case $_tabmancer in *.profile*) _tabmancer+=$(<~/.profile) ;; esac
case $_tabmancer in *bashrc*) ;; *) builtin source ~/.bashrc; {ENV} ;; esac"""
_asked = False  # once is enough for a process


@dataclass(frozen=True)
class Asked:
    shell: subprocess.Popen | None  # None: it did not start
    says: IO[bytes]
    until: float


def ask() -> Asked | None:
    """Your login shell started, to print its environment; None where nothing is to be asked."""
    global _asked
    from . import launch

    if _asked or sys.platform == "win32" or launch.has_terminal():
        return None
    _asked = True
    # A file, no pipe: what the shell's files start in the background would hold a pipe open. Interactive too: most
    # write their PATH in .zshrc or .bashrc.
    says = tempfile.TemporaryFile()  # noqa: SIM115 - take() closes it
    yours = your_shell()
    prints = BASH if sys.platform == "linux" and os.path.basename(yours) == "bash" else ENV
    try:
        shell = subprocess.Popen([yours, "-i", "-l", "-c", prints], stdin=subprocess.DEVNULL, stdout=says,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        shell = None
    return Asked(shell, says, time.monotonic() + SECONDS)


def take(asked: Asked | None) -> None:
    """Its answer, into this process's environment."""
    if asked is None:
        return
    with asked.says:
        if asked.shell is not None:
            try:
                asked.shell.wait(max(0.0, asked.until - time.monotonic()))
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(asked.shell.pid, signal.SIGKILL)  # a group of its own (start_new_session)
                except OSError:
                    pass  # it ended just now
                asked.shell.wait()
        asked.says.seek(0)
        said = os.fsdecode(asked.says.read())
    os.environ.update(news(said, os.environ))


def your_shell() -> str:
    if os.environ.get("SHELL"):
        return os.environ["SHELL"]
    import pwd

    try:
        return pwd.getpwuid(os.getuid()).pw_shell or "/bin/sh"
    except KeyError:
        return "/bin/sh"


def news(said: str, now: Mapping[str, str]) -> dict[str, str]:
    """What a shell's environment, as it printed it (its files may have said more before), changes in the one there is:
    its PATH first, as in your terminal, with what was there and the usual places behind; the folders that were not said."""
    told = dict(line.split("=", 1) for line in said.splitlines() if line.split("=", 1)[0] in ("PATH", *FOLDERS) and "=" in line)
    parts = [part for part in told.get("PATH", "").split(":") if part.startswith("/")]
    parts += [part for part in now.get("PATH", "").split(":") if part]
    parts += [place for place in map(os.path.expanduser, PLACES) if Path(place).is_dir()]
    return {"PATH": ":".join(dict.fromkeys(parts)), **{name: told[name] for name in FOLDERS if told.get(name) and not now.get(name)}}
