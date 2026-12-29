import atexit
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import timedelta
from pathlib import Path

import pytest

# The whole run has settings folders of its own, set before anything of tabmancer is loaded and kept till the process
# ends: what saves itself at exit comes after every test's own folder has been put back, and would write yours
# (test_space_end_to_end wrote its few records over the real tokens.json, 2026-12-29). Registered first, the folder's
# removal runs last.
RUN_HOME = Path(tempfile.mkdtemp(prefix="tabmancer-tests-"))
atexit.register(shutil.rmtree, RUN_HOME, ignore_errors=True)
for name, folder in (("APPDATA", "appdata"), ("XDG_CONFIG_HOME", "config"), ("TABMANCER_CONFIG_DIR", "tabmancer"),
                     ("TABMANCER_BUS_DIR", "bus")):
    os.environ[name] = str(RUN_HOME / folder)

from tabmancer import launch, sessions

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before any Qt: no test opens a window on your screen, the file run by itself or not

try:  # the terminal dashboard (Textual): its own copies are guarded below, where it is installed
    from tabmancer import app as app_module
except ImportError:
    app_module = None


def _textual_found() -> bool:
    try:
        return importlib.util.find_spec("textual") is not None
    except (ImportError, ValueError):
        return False


# The terminal dashboard's tests are the *_tui.py files (the name is the rule: test_tui_names keeps it). Without
# the terminal extra each such file is one skip; where TABMANCER_NEEDS_TEXTUAL is set (the CI jobs that install
# it) it is imported as it is, so a Textual missing there fails, never skips, as TABMANCER_NEEDS_QT does for Qt.
TUI_SKIPPED = not (_textual_found() or os.environ.get("TABMANCER_NEEDS_TEXTUAL"))
TUI_REASON = 'the terminal extra is not installed (pip install "tabmancer[terminal]")'


class _TuiSkipped(pytest.Module):
    def collect(self):
        pytest.skip(TUI_REASON, allow_module_level=True)


def pytest_pycollect_makemodule(module_path, parent):
    if TUI_SKIPPED and module_path.name.endswith("_tui.py"):
        return _TuiSkipped.from_parent(parent, path=module_path)
    return None


CWD = "C:/work/demo"
# The real ones, for a test of them (real_launch): every other test has stand-ins (isolated).
REAL_LAUNCH = {name: getattr(launch, name)
               for name in ("terminal_kind", "run_in_background", "has_terminal", "detach_window")}


def team_preview(dialog) -> str:
    """What the new-team form says will open: the title of the card with the drawing, then the line
    under it ("Opens 4 tabs in shop. The lead starts last..."), or what is still needed."""
    from rich.text import Text

    title = Text.from_markup(str(dialog.query_one("#graph-card").border_title)).plain  # kept as markup
    return f"{title}. {dialog.query_one('#team-preview').render()}"


class _Gone:
    def __init__(self, names):
        self.names = set(names)

    def find_spec(self, name, path=None, target=None):
        if name in self.names:
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)  # as for a file not there


def modules_gone(monkeypatch, *names: str) -> None:
    """These modules deleted, as in an install without the terminal dashboard's modules, not only Textual
    missing: not loaded, not on their package, and not found again. Put back after the test."""
    for name in names:
        monkeypatch.delitem(sys.modules, name, raising=False)
        package, _, leaf = name.rpartition(".")
        if package in sys.modules:
            monkeypatch.delattr(sys.modules[package], leaf, raising=False)
    monkeypatch.setattr(sys, "meta_path", [_Gone(names), *sys.meta_path])


def role_of(argv) -> str:
    """The role a team member starts with: the file its command line names."""
    return Path(argv[list(argv).index("--append-system-prompt-file") + 1]).read_text(encoding="utf-8")


async def box_has_focus(pilot, app, tries: int = 150) -> None:
    """Wait until the dialog just opened has given its box the focus, before typing into it.

    pilot.press waits for the screen that was in front when its key went in. A dialog that key
    opened may still be putting itself together, and keys typed before its box has the focus are
    lost: on the slower Windows runner the rename test typed into nothing (seen at least twice).
    """
    for _ in range(tries):
        if app.screen.focused is not None:
            return
        await pilot.pause(0.02)
    raise AssertionError(f"{type(app.screen).__name__} never gave anything the focus")


LOADED_SECONDS = 30.0  # how long a TUI test waits for work on another thread: a full run beside four more


async def wait_until(pilot, check, what: str = "the condition", seconds: float = LOADED_SECONDS) -> None:
    """Wait on the app's own loop until check() is true, by the clock: work on a thread (a token report,
    a count) takes many times longer while other suites share the machine, so a few seconds' bound
    fails a test that is right (test_stats_overview failed once so under five parallel lanes)."""
    deadline = time.monotonic() + seconds
    while True:
        await pilot.pause(0.05)
        if check():
            return
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} did not come within {seconds:.0f} s")


async def sessions_read(pilot, app, *ids: str) -> None:
    """Till the sessions with these ids are in the list: a worker reads them (SessionPicker.load), and a
    slow runner is not through with it after a fixed pause, nor when a monitor is up (KeyError: 'one')."""
    await wait_until(pilot, lambda: all(sid in app.sessions for sid in ids), "the sessions")


async def workers_done(pilot, app, *groups: str, seconds: float = 20) -> None:
    """Till no worker of these groups (none named: of any) is at work, by the clock. Not workers.wait_for_complete():
    a group is exclusive, so a refresh asked for while the mount's own still runs (under load) cancels that one, and
    waiting on a cancelled worker raises WorkerCancelled. A test that asks for one more waits here before it too: a
    cancelled worker's thread runs on, and would write what it read after the test's own."""
    end = time.monotonic() + seconds
    while busy := [worker.name for worker in app.workers if (not groups or worker.group in groups) and not worker.is_finished]:
        assert time.monotonic() < end, busy
        await pilot.pause(0.05)


def let_windows_go() -> None:
    """The windows a test closed are let go now: deleteLater waits for an event loop, and no test runs one, so every
    window stayed till the end (a file of Space tests held 640 MB for it, 210 without)."""
    widgets = sys.modules.get("PySide6.QtWidgets")
    if widgets is not None and widgets.QApplication.instance() is not None:
        from PySide6.QtCore import QEvent

        widgets.QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)


def left_stand_ins() -> list[str]:
    """The names of tabmancer that still hold one of the demo's stand-ins (demo.stand_ins, as_found, made_up)."""
    demo = sys.modules.get("tabmancer.demo")
    if demo is None:
        return []
    left = []
    for where, module in list(sys.modules.items()):
        if not where.startswith("tabmancer.") or module is demo:
            continue
        for name, value in list(vars(module).items()):
            if value is demo.no_handover or (type(value) is type(left_stand_ins) and value.__module__ == demo.__name__
                                             and "<locals>" in value.__qualname__):
                left.append(f"{where}.{name}")
    return left


# Each name a stand-in was found under after a test, with the first test of that unbroken run.
_STAND_INS_SINCE: dict[str, str] = {}
_STAND_INS_SAID: set[str] = set()


@pytest.hookimpl(wrapper=True)
def pytest_runtest_teardown(item, nextitem):
    """After the fixtures are torn down: the windows are let go, and at a file's end everything the demo stood in
    for is real again, or the file fails, naming the test. A test that monkeypatches such a name while the demo's world
    is up keeps the stand-in as the old value: the world puts the real one back first, then monkeypatch the stand-in,
    for every later test of the process (test_desktop_updatecard, then test_winsetup failed for it, 2026-12-29).
    Inside the world, use `with monkeypatch.context()`."""
    yield
    let_windows_go()
    left = left_stand_ins()
    for name in [name for name in _STAND_INS_SINCE if name not in left]:
        del _STAND_INS_SINCE[name]
    for name in left:
        _STAND_INS_SINCE.setdefault(name, item.nodeid)
    if nextitem is not None and nextitem.path == item.path:
        return  # a world the whole file shares may still be up
    new = [name for name in left if name not in _STAND_INS_SAID]
    _STAND_INS_SAID.update(new)
    assert not new, "stand-ins of the demo left in place: " + ", ".join(f"{name} (since {_STAND_INS_SINCE[name]})" for name in new)


def demo_as_of_now(monkeypatch) -> None:
    """The demo's sessions ended so many minutes before it was imported: a moment ago for `tabmancer --demo`, but in a
    run of the whole suite many minutes ago. Four minutes in, cli-tool, at work a minute ago, had 'gone quiet'
    (seen on CI). Its times are moved to now, all by as much; put back after the test."""
    demo = sys.modules.get("tabmancer.demo")
    if demo is None:
        return  # imported by the test itself: as of then
    late = time.time() - demo.NOW
    monkeypatch.setattr(demo, "NOW", demo.NOW + late)
    monkeypatch.setattr(demo, "SHUTDOWN", demo.SHUTDOWN + timedelta(seconds=late))
    monkeypatch.setattr(demo, "SESSIONS", [(*first, ended + late, branch) for *first, ended, branch in demo.SESSIONS])


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """Keep tests off the real CLI (`claude agents --json`, `claude -p /usage`) and config folder."""
    from tabmancer import cli, focus, handover, rename, summarize, toast, typein, usage

    def no_background(launch):
        raise OSError("no background sessions in tests")

    def no_model(prompt, model, timeout=180, effort=""):
        raise summarize.SummaryError("no model calls in tests")

    def no_resume(session):
        raise handover.HandoverError("no model calls in tests")

    def no_rename(session, name):
        raise OSError("no claude calls in tests")

    class NoInstalls(subprocess.Popen):
        """No test installs, upgrades or takes away anything on this machine: once one that pressed 'Restart now' ran the
        real `uv tool upgrade tabmancer` (2026-12-27)."""

        def __init__(self, args, *more, **named):
            said = [args] if isinstance(args, (str, Path)) else list(args)
            first = Path(str(said[0]).split()[0] if len(said) == 1 else str(said[0])).stem.lower()
            if first in ("uv", "uvx", "pipx", "pip") or [str(word) for word in said[1:3]] == ["-m", "pip"]:
                raise AssertionError(f"a test ran {said}: stand in for it")
            super().__init__(args, *more, **named)

    def no_detach(argv, home):
        raise AssertionError("a test started the window on its own: stand in for launch.detach_window")

    demo_as_of_now(monkeypatch)
    monkeypatch.setattr(subprocess, "Popen", NoInstalls)  # run goes through it too
    monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: [])
    monkeypatch.setattr(summarize, "ask", no_model)  # reports fall back
    monkeypatch.setattr(handover, "write_itself", no_resume)
    monkeypatch.setattr(rename, "rename", no_rename)
    monkeypatch.setattr(usage, "read_usage", list)
    # No context cap unless a test asks for one: the tests of everything else see the command lines
    # as they were before caps (test_router, test_picks: caps).
    monkeypatch.setenv("TABMANCER_CONTEXT_CAP", "auto")
    monkeypatch.setattr(usage, "read_codex", lambda now=None: [])  # never the real ~/.codex
    # Never the real Desktop or Startup folder (doctor reads the desktop shortcut): a test's own.
    monkeypatch.setenv("TABMANCER_SHORTCUT_DIR", str(tmp_path / "shortcuts"))
    from tabmancer import agy, clis, doctor, winprocs

    monkeypatch.setattr(doctor, "installs_check", lambda: None)  # nor how many tabmancers are (test_installs has its own)
    monkeypatch.setattr(clis, "off_words", lambda: "")  # what is installed on this machine is no test's business
    monkeypatch.setattr(agy, "_run_usage", lambda timeout: None)  # never the real `agy -p /usage`
    monkeypatch.setattr(agy, "_run_models", lambda timeout: None)  # never the real `agy models`
    monkeypatch.setattr(agy, "_running_agys", lambda: None)  # never the real agy processes
    monkeypatch.setattr(agy, "_agy_processes", lambda: None)  # nor their pids
    monkeypatch.setattr(winprocs, "holders", lambda path: None)  # nor which files they have open
    monkeypatch.setattr(agy, "_last_read", None)
    monkeypatch.setattr(agy, "_last_models_read", None)
    monkeypatch.setattr(agy, "_version", None)  # no agy version carried from one test to the next
    monkeypatch.setattr(focus, "focus_tab", lambda title: False)  # never switch the real tabs
    monkeypatch.setattr(focus, "close_tab", lambda title: False)  # nor close them
    monkeypatch.setattr(focus, "focus_process", lambda pid, timeout=10: False)  # nor name a real console
    monkeypatch.setattr(focus, "close_process", lambda pid, timeout=10: False)  # nor close its tab
    monkeypatch.setattr(focus, "foreground", lambda: 0)  # nor take the keys back to a window
    monkeypatch.setattr(focus, "give_back", lambda hwnd, wait=3.0, timeout=20: False)
    monkeypatch.setattr(focus, "tab_open", lambda start, timeout=5: False)  # nor look through the real tabs
    if "PySide6" in sys.modules:  # never an icon in the real system tray (the window's: its tests stand in)
        from tabmancer.desktop import tray

        monkeypatch.setattr(tray, "available", lambda: False)
    monkeypatch.setattr(typein, "write_keys", lambda pid, text: False)  # nor type into a real console
    # Never real tabs or windows, whatever a test presses: a test that wants to see what would
    # open puts its own recorder in their place.
    monkeypatch.setattr(cli, "open_tabs", lambda launches: [])
    # At the core too, where the window's openers reach them (launch.open_tabs, looked up when called):
    # no terminal that opens tabs, so launch.open_tabs gives the commands back and starts nothing; never
    # `claude --bg`. A test of these takes real_launch. They hold without the terminal dashboard
    # (test_test_guards).
    from tabmancer import actions

    monkeypatch.setattr(launch, "terminal_kind", lambda: "none")
    # The window runs in the test, never started on its own (cli.on_its_own): no terminal to outlive, and a test
    # that says there is one stands in for detach_window too (test_detach), or this fails it.
    monkeypatch.setattr(launch, "has_terminal", lambda: False)
    monkeypatch.setattr(launch, "detach_window", no_detach)
    monkeypatch.setattr(launch, "run_in_background", no_background)
    from tabmancer import loginshell

    monkeypatch.setattr(loginshell, "ask", lambda: None)  # nor your login shell asked for its PATH (test_appmenu does)
    monkeypatch.setattr(actions, "run_in_background", no_background)
    if app_module is not None:  # the terminal dashboard's own copies (imported by name)
        monkeypatch.setattr(app_module, "open_tabs", lambda launches: [])
        monkeypatch.setattr(app_module, "run_in_background", no_background)
        # Unasked tabs (a limit lifted) as anywhere but Windows Terminal: test_monitor asks for its way.
        monkeypatch.setattr(app_module, "terminal_kind", lambda: "none")
    monkeypatch.setattr(toast, "show", lambda title, body, dashboard: toast.FAILED)  # no real toasts
    from tabmancer import share

    monkeypatch.setattr(share, "open_page", lambda address: None)  # never a real browser
    monkeypatch.setattr(share, "reveal", lambda path: None)  # nor a real folder window
    from tabmancer import browsers

    monkeypatch.setattr(browsers, "places", list)  # nor your browsers' profiles
    # browsers.main sets one and drops the other for what it starts: put back after every test.
    monkeypatch.delenv(browsers.OPENING, raising=False)
    monkeypatch.delenv("BROWSER", raising=False)
    from tabmancer import card

    monkeypatch.setattr(card, "copy_picture", lambda canvas: False)  # nor your clipboard
    from tabmancer import updates

    monkeypatch.setattr(updates, "ask_pypi", lambda timeout=5: None)  # never PyPI
    from tabmancer import claudeupdate

    monkeypatch.setattr(claudeupdate, "_tried", False)  # each test a process of its own (it is off anyway)
    monkeypatch.setattr(claudeupdate, "_elsewhere", False)
    from tabmancer import wrapped

    # The week's word only where a test asks for it: run on a Friday afternoon, every dashboard said it.
    monkeypatch.setattr(wrapped, "due", lambda now=None: False)
    from tabmancer import wrapdays

    monkeypatch.setattr(wrapdays, "asked", lambda: True)  # and no card that asks for its day
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "tabmancer-config"))
    monkeypatch.setenv("TABMANCER_BUS_DIR", str(tmp_path / "tabmancer-bus"))
    from tabmancer import actor

    monkeypatch.setattr(actor, "_registered", True)  # no atexit hook reaching real actor.json after teardown
    # An empty ~/.claude and ~/.gemini/antigravity-cli unless a test builds one.
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "no-claude-home"))
    from tabmancer import agy

    monkeypatch.setattr(agy, "home", lambda: tmp_path / "no-agy-home")
    monkeypatch.setattr(agy, "_exe", "")  # looked for anew in each test
    # Bit in block characters, whatever terminal runs the tests: a test that wants real pixels says so.
    from tabmancer import sixel

    monkeypatch.setenv("TABMANCER_SIXEL", "0")
    monkeypatch.setattr(sixel, "_terminal", None)
    monkeypatch.setattr(sixel, "_asked", False)
    sessions.UNREADABLE.clear()
    yield
    sessions.UNREADABLE.clear()


def _records(prompt, reply, title):
    return [
        {"type": "user", "cwd": CWD, "entrypoint": "cli", "message": {"content": prompt}},
        {"type": "assistant", "cwd": CWD,
         "message": {"content": [{"type": "text", "text": reply}], "stop_reason": "end_turn"}},
        {"type": "ai-title", "aiTitle": title},
        {"type": "cost-state", "totalLinesAdded": 1, "totalLinesRemoved": 0},
    ]


@pytest.fixture
def real_launch(monkeypatch):
    """The real launch.terminal_kind, run_in_background, has_terminal and detach_window, for a test of them.
    It stands in for what they reach itself (shutil.which, subprocess, the console), so still nothing starts."""
    for name, real in REAL_LAUNCH.items():
        monkeypatch.setattr(launch, name, real)


@pytest.fixture
def fake_home(tmp_path, monkeypatch):
    """A ~/.claude with two finished sessions, "one" and "two", in the same folder."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    from tabmancer import cli, doctor, shutdowns

    # Never the system's own log of shutdowns (wevtutil, journalctl, last), where it is read by name too.
    for module in (shutdowns, cli, doctor):
        monkeypatch.setattr(module, "recent_shutdowns", lambda limit=30: [])
    monkeypatch.setattr(cli, "open_at_shutdown", lambda sessions, shutdowns: set())
    if app_module is not None:
        monkeypatch.setattr(app_module, "recent_shutdowns", list)
        monkeypatch.setattr(app_module, "open_at_shutdown", lambda sessions, shutdowns: set())
    project = tmp_path / "projects" / "C--work-demo"
    project.mkdir(parents=True)
    for name, title in [("one", "First task"), ("two", "Second task")]:
        lines = [json.dumps(r, separators=(",", ":")) for r in _records(f"do {name}", "done", title)]
        (project / f"{name}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return tmp_path
