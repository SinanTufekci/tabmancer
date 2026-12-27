"""An update from the window, a step at a time, so that the window can show where it is (Updater, Progress).

With uv the new version is first installed into a folder aside and started there once; nothing of the installed one is
touched, and it can be called off. Then it is ready, and the window says when it goes in the place of the old one
(restart, updates.upgrade): at once, unless something in it is unfinished (MainWindow.update_waits_for), as a window left
open over the new files would load them into the old version. pip and pipx have no such folder: they upgrade first, and
then it waits for the restart.

The window closes its own way after that, and opens again as the last thing it does (reopen)."""

from __future__ import annotations

import contextlib
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import __version__, updates, whatsnew
from .config import config_dir

FOLDER = "update"  # in tabmancer's folder: the new version aside, gone at the next start
TAKEN = "Another tabmancer cleared the folder it was got ready in. Nothing was changed: please try again."
PART = re.compile(r"\s*(Downloading|Downloaded)\s+(\S+)(?:\s+\(([\d.]+)\s*([KMG])iB\))?\s*")
MB = {"K": 1 / 1024, "M": 1.0, "G": 1024.0}
FIXED = re.compile(r'name = "tabmancer"[^}\n]*specifier = "==')  # in uv's receipt: installed as one version


@dataclass(frozen=True)
class Part:
    """Something uv downloads."""

    name: str
    mb: float = 0.0  # 0: not said
    done: bool = False


@dataclass(frozen=True)
class Progress:
    """Where an update is. stage: "" (not begun), "preparing", "trying", "ready" (waits for restart),
    "swapping", "restarting", "restart_waits" (all is in place, but the window stayed open), "failed", "cancelled"."""

    stage: str = ""
    version: str = ""
    parts: tuple[Part, ...] = ()
    can_cancel: bool = False
    why: str = ""  # failed: one line
    command: str = ""  # failed, and trying again would not help: what to run by hand
    news: tuple[str, ...] = ()  # what is new, once the new version is here
    asked: bool = False  # it goes in now: the window closes and comes back once it is in place
    touched: bool = False  # the installed version was being replaced (failed: it may not be whole)
    since: float = field(default_factory=time.time, compare=False)  # when this stage began

    @property
    def seconds(self) -> float:
        return max(0.0, time.time() - self.since)


def aside() -> bool:
    """Whether the new version can be got ready aside: installed with uv, and uv is there."""
    return updates.upgrade_command() == "uv tool upgrade tabmancer" and updates.uv() is not None


def tidy() -> None:
    """The folder of an update that was not finished, gone. Once, as the window opens."""
    shutil.rmtree(config_dir() / FOLDER, ignore_errors=True)


def _fixed() -> bool:
    """Whether uv was told one version, which its upgrade never leaves."""
    try:
        return bool(FIXED.search((Path(sys.prefix) / "uv-receipt.toml").read_text(encoding="utf-8")))
    except (OSError, UnicodeDecodeError):
        return False


class Updater:
    """One update to `version`. tell is called with each Progress, from a thread of its own; progress is the last."""

    def __init__(self, version: str, tell: Callable[[Progress], None]) -> None:
        self.progress = Progress(version=version)
        self._tell = tell
        self._lock = threading.Lock()
        self._run: subprocess.Popen | None = None
        self._called_off = False
        self._swapped = False

    # --- what the window asks for ---------------------------------------------------------------------------------

    def start(self) -> None:
        """Get the new version ready. Nothing while one is under way; again after "failed" or "cancelled"."""
        with self._lock:
            if self.progress.stage not in ("", "failed", "cancelled"):
                return
            self._called_off = self._swapped = False
            self.progress = replace(self.progress, stage="preparing", since=time.time(), touched=False)
        self._thread(self._prepare)

    def cancel(self) -> None:
        """Call it off, while the new version is still aside."""
        with self._lock:
            if self.progress.stage not in ("preparing", "trying", "ready") or self._swapped:
                return
            waits, self._called_off = self.progress.stage == "ready", True
            if self._run is not None:
                self._run.kill()
        if waits:  # nothing runs that would say so
            self._thread(self._drop)

    def restart(self, close: Callable[[], None]) -> None:
        """The new version put in place, then close(), called from a thread: the window's to close
        itself and then to reopen()."""
        with self._lock:
            if self.progress.stage not in ("ready", "restart_waits") or self._called_off:
                return
            self.progress = replace(self.progress, stage="restarting" if self._swapped else "swapping", since=time.time(),
                                    asked=True, touched=True)
        self._thread(self._put_in_place, close)

    def stayed(self) -> None:
        """The window was not closed after all (a handover waits in it)."""
        if self.progress.stage == "restarting":
            self._say("restart_waits", asked=False)

    # --- how it is done -------------------------------------------------------------------------------------------

    def _thread(self, work: Callable, *args: object) -> None:
        threading.Thread(target=work, args=args, daemon=True, name="tabmancer-update").start()

    def _say(self, stage: str, **more: object) -> bool:
        """Told on; False, and nothing told, once it was called off."""
        with self._lock:
            if self._called_off and stage != "cancelled":
                return False
            now = {"stage": stage, "since": time.time(), "can_cancel": False}
            self.progress = replace(self.progress, **(now | more))
        self._tell(self.progress)
        return True

    def _failed(self, why: str, command: str = "") -> None:
        tidy()
        self._say("failed", why=why[:240], command=command)

    def _drop(self) -> None:
        tidy()
        self._say("cancelled", parts=(), news=())

    def _prepare(self) -> None:
        self._get_ready()
        if self._called_off:
            self._drop()

    def _get_ready(self) -> object:
        clean = {"why": "", "command": "", "news": (), "parts": (), "asked": False, "touched": False}
        if updates.upgrade_argv() is None:
            return self._failed("This install is not one tabmancer can upgrade.", updates.upgrade_command() or "")
        if not aside():
            self._say("swapping", **(clean | {"touched": True}))
            return self._upgraded("ready")
        if _fixed():
            return self._failed(f"tabmancer was installed as the fixed version {__version__}, so uv keeps it there.",
                                updates.by_hand())
        self._say("preparing", can_cancel=True, **clean)
        tidy()
        mark = config_dir() / FOLDER / ".under-way"  # cleared first, by its name
        with contextlib.suppress(OSError):
            mark.parent.mkdir(parents=True, exist_ok=True)
            mark.touch()
        if why := self._install():
            return self._failed(why if mark.exists() else TAKEN)
        if not self._say("trying", can_cancel=True):
            return None
        python = self._python()
        found, broken = updates.starts(python)
        if not mark.exists():
            return self._failed(TAKEN)
        if not found or updates.newer(self.progress.version, found):
            return self._failed(f"The new version does not start here: {broken}" if not found else f"uv found only {found}.")
        home = python.parent.parent
        there = next((p for at in ("Lib", "lib/python*") for p in home.glob(f"{at}/site-packages/tabmancer")), home)
        return self._say("ready", can_cancel=True, version=found, news=whatsnew.lines(found, there))

    def _python(self) -> Path:
        home = config_dir() / FOLDER / "tools" / "tabmancer"
        return home / "Scripts" / "python.exe" if updates.WINDOWS else home / "bin" / "python"

    def _install(self) -> str:
        """uv installs the new version aside. "" when it did, else why not."""
        from . import extras

        named = extras.requirement()
        here = config_dir() / FOLDER
        env = {**updates.uv_env(), "UV_TOOL_DIR": str(here / "tools"), "UV_TOOL_BIN_DIR": str(here / "bin")}
        argv = [updates.uv() or "uv", "tool", "install", "--force", "--python", getattr(sys, "_base_executable", "") or sys.executable,
                f"tabmancer{f'[{named}]' if named else ''}=={self.progress.version}"]
        said = ""
        try:
            with self._lock:
                if self._called_off:
                    return "called off"
                self._run = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, env=env,
                                             stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as error:
            return str(error)
        late = threading.Timer(updates.UPGRADE_SECONDS, self._run.kill)
        late.daemon = True
        late.start()
        try:
            for line in self._run.stderr:
                if found := PART.fullmatch(line.rstrip()):
                    self._part(*found.groups())
                elif line.strip():
                    said = line
            code = self._run.wait()
        finally:
            late.cancel()
            self._run.stderr.close()
            self._run = None
        return "" if code == 0 else updates.last_line(said) or f"uv ended with exit code {code}"

    def _part(self, what: str, name: str, size: str | None, unit: str | None) -> None:
        parts = {p.name: p for p in self.progress.parts}
        mb = round(float(size) * MB[unit], 1) if size and unit else parts[name].mb if name in parts else 0.0
        parts[name] = Part(name, mb, what == "Downloaded")
        self.progress = replace(self.progress, parts=tuple(parts.values()))
        self._tell(self.progress)

    def _upgraded(self, then: str) -> bool:
        """The new version in the place of the old one."""
        done = updates.upgrade(self.progress.version)
        if not done.ok:
            self._failed(done.why, done.command)
            return False
        tidy()
        self._swapped = True
        self._say(then, version=done.version, news=self.progress.news or whatsnew.lines(done.version))
        return True

    def _put_in_place(self, close: Callable[[], None]) -> None:
        self._say(self.progress.stage)
        if self._swapped or self._upgraded("restarting"):
            close()


def reopen(args: list[str]) -> None:
    """The window again, on the version there is now: `tabmancer desktop` with these arguments, on its own, its tabs
    in the same Windows Terminal window. The last thing a closed window does: its lock and its door are let go."""
    from . import launch

    tabs = ["--tabs-window", launch._gui_window] if launch._gui_chosen and launch._gui_window else []
    launch.detach_window([*tabs, "desktop", *args], config_dir())
