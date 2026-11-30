"""The window started on its own, so it outlives the terminal it was typed in (cli.on_its_own,
launch.detach_window): when it is, what runs, and what a start that fails at once says. Nothing is started:
the process start, the console and the window stand in."""

from __future__ import annotations

import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

from tabmancer import cli, desktop, launch


class Child:
    """A started window: still running (None), or ended with a code by the time it is asked."""

    def __init__(self, code: int | None, writes: str = "", home: Path | None = None) -> None:
        self.code = code
        if writes and home is not None:
            (home / launch.WINDOW_LOG).write_text(writes, encoding="utf-8")

    def poll(self) -> int | None:
        return self.code


def window_modules(monkeypatch, here) -> None:
    """The window's and the monitor's modules stood in for (no Qt imported): their run records the call."""
    dashboard = types.ModuleType("tabmancer.desktop.main")
    dashboard.run = lambda **kwargs: here(**kwargs)
    monitor = types.ModuleType("tabmancer.desktop.monitor")
    monitor.run = lambda team, demo=False, tabs_window="": here(team=team, demo=demo)
    monkeypatch.setitem(sys.modules, "tabmancer.desktop.main", dashboard)
    monkeypatch.setitem(sys.modules, "tabmancer.desktop.monitor", monitor)


@pytest.fixture
def started(monkeypatch, tmp_path):
    """What was started on its own ((argv, home) each), what ran here, with a terminal to outlive."""
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "home"))
    record: dict = {"detached": [], "here": [], "child": Child(None)}

    def detach(argv, home):
        record["detached"].append((list(argv), Path(home)))
        return record["child"]

    def here(**kwargs):
        record["here"].append(kwargs)
        return 0

    monkeypatch.setattr(launch, "has_terminal", lambda: True)
    monkeypatch.setattr(launch, "detach_window", detach)
    monkeypatch.setattr(launch, "EARLY_SECONDS", 0.2)
    monkeypatch.setattr(desktop, "available", lambda: True)
    monkeypatch.setattr(cli, "watched_team", lambda name: (name, ""))
    window_modules(monkeypatch, here)
    return record


def run(argv) -> int:
    try:
        cli.main(list(argv))
    except SystemExit as out:
        return out.code if isinstance(out.code, int) else 1
    return 0


@pytest.mark.parametrize("argv", [["desktop"], ["desktop", "--demo"], ["desktop", "--days", "3", "--all"],
                                  ["desktop", "--monitor", "shop"], ["--tabs-window", "mine", "desktop"]])
def test_typed_in_a_terminal_the_window_starts_on_its_own_with_the_same_command(started, argv):
    assert run(argv) == 0
    assert started["detached"] == [(argv, Path(os.environ["TABMANCER_CONFIG_DIR"]))] and started["here"] == []


@pytest.mark.parametrize("argv", [[], ["--demo"], ["live"], ["team", "watch", "shop"], ["--days", "2"]])
def test_bare_tabmancer_live_and_team_watch_start_it_so_too(started, argv):
    """Whichever opens the window, it is run again as it was typed: the child takes the same way to it."""
    assert run(argv) == 0 and [given for given, _ in started["detached"]] == [argv] and started["here"] == []


@pytest.mark.parametrize("argv", [["desktop", "--wait"], ["--wait", "desktop"], ["--wait"], ["--wait", "live"],
                                  ["desktop", "--monitor", "shop", "--wait"]])
def test_wait_keeps_the_window_with_the_terminal(started, argv):
    assert run(argv) == 0 and started["detached"] == [] and len(started["here"]) == 1


def test_no_terminal_to_outlive_runs_it_here(started, monkeypatch):
    """The desktop shortcut's and login's launchers (pythonw) have no console: nothing to outlive."""
    monkeypatch.setattr(launch, "has_terminal", lambda: False)
    assert run(["desktop"]) == 0 and started["detached"] == [] and len(started["here"]) == 1


@pytest.mark.parametrize("argv", [["desktop"], ["desktop", "--monitor", "shop"]])
def test_the_command_that_starts_it_on_its_own_imports_no_qt(started, monkeypatch, argv):
    """It is back at the prompt at once: the window's modules (and Qt with them) are the child's to import."""
    monkeypatch.setitem(sys.modules, "tabmancer.desktop.main", None)  # an import of either raises
    monkeypatch.setitem(sys.modules, "tabmancer.desktop.monitor", None)
    assert run(argv) == 0 and len(started["detached"]) == 1


def test_the_window_started_so_runs_itself_and_its_tabs_never_see_the_marker(started, monkeypatch):
    monkeypatch.setenv(launch.DETACHED_ENV, "1")
    assert run(["desktop"]) == 0 and started["detached"] == [] and len(started["here"]) == 1
    assert launch.DETACHED_ENV not in os.environ  # popped: what the window opens is typed in a terminal again


def test_the_shortcut_and_login_launchers_run_it_here(started, monkeypatch):
    monkeypatch.setattr(launch, "has_terminal", lambda: False)
    monkeypatch.setattr(sys, "argv", ["tabmancer-desktop"])
    with pytest.raises(SystemExit) as out:
        cli.desktop_main()
    assert out.value.code == 0 and started["detached"] == [] and len(started["here"]) == 1


def test_open_already_the_command_run_again_knocks_and_ends(started):
    started["child"] = Child(0)  # the child's run() knocked: that window came forward
    assert run(["desktop"]) == 0 and len(started["detached"]) == 1 and started["here"] == []


def test_a_start_that_fails_at_once_is_said_here_with_its_exit_code(started, capsys):
    home = Path(os.environ["TABMANCER_CONFIG_DIR"])
    home.mkdir(parents=True)
    lines = "".join(f"line {n}\n" for n in range(30)) + "qt.qpa.plugin: Could not load the Qt platform plugin\n"
    started["child"] = Child(3, lines, home)
    assert run(["desktop"]) == 3 and started["here"] == []
    err = capsys.readouterr().err.splitlines()
    assert err[0] == "The window did not start (exit code 3)."
    assert err[-1].startswith("qt.qpa.plugin") and len(err) == 16  # the last 15 lines it wrote


def test_one_that_cannot_start_on_its_own_runs_here_and_says_so(started, monkeypatch, capsys):
    def refused(argv, home):
        raise OSError("no pythonw")

    monkeypatch.setattr(launch, "detach_window", refused)
    assert run(["desktop"]) == 0 and len(started["here"]) == 1
    assert "could not start on its own (no pythonw): it runs here" in capsys.readouterr().err


def test_without_qt_or_with_a_wrong_team_nothing_starts(started, monkeypatch, capsys):
    monkeypatch.setattr(cli, "watched_team", lambda name: ("", "No team named nope."))
    assert run(["desktop", "--monitor", "nope"]) == 1 and started["detached"] == []
    assert run(["desktop", "shop"]) == 2 and started["detached"] == []  # a team without --monitor
    monkeypatch.setattr(desktop, "available", lambda: False)
    assert run(["desktop"]) == 1 and started["detached"] == []


def test_the_terminal_dashboard_stays_in_its_terminal(started, monkeypatch):
    shown = []
    monkeypatch.setattr(cli, "has_textual", lambda: True)
    monkeypatch.setattr(cli, "terminal_dashboard", lambda *args, **kwargs: shown.append(args))
    assert run(["--terminal"]) == 0 and shown and started["detached"] == []


# --- launch.detach_window: what it starts, and how ----------------------------------------------------

class Popen:
    """subprocess.Popen standing in: records each start; refuses the first when told to."""

    def __init__(self, refuse_first: Exception | None = None) -> None:
        self.calls: list[tuple[list[str], dict]] = []
        self.refuse_first = refuse_first

    def __call__(self, command, **kwargs):
        self.calls.append((list(command), kwargs))
        if self.refuse_first is not None:
            refused, self.refuse_first = self.refuse_first, None
            raise refused
        return "child"


def test_detach_window_runs_the_command_again_in_tabmancers_folder(monkeypatch, tmp_path, real_launch):
    popen = Popen()
    monkeypatch.setattr(launch.subprocess, "Popen", popen)
    monkeypatch.setenv("WT_SESSION", "the-tab")
    monkeypatch.setattr(launch, "window_python", lambda: ("C:/py/pythonw.exe", 0))
    assert launch.detach_window(["live", "--days", "3"], tmp_path / "home") == "child"
    ((command, given),) = popen.calls
    assert command == ["C:/py/pythonw.exe", "-m", "tabmancer", "live", "--days", "3"]
    assert given["cwd"] == tmp_path / "home" and given["stdin"] is subprocess.DEVNULL
    assert given["env"][launch.DETACHED_ENV] == "1" and given["env"]["WT_SESSION"] == "the-tab"  # tabs go as before
    assert launch.DETACHED_ENV not in os.environ  # only the child's environment has it
    assert given["stdout"] is given["stderr"] and given["stdout"].name == str(tmp_path / "home" / launch.WINDOW_LOG)
    assert given["stdout"].closed  # the child has its own handle
    if sys.platform == "win32":
        assert given["creationflags"] == subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_BREAKAWAY_FROM_JOB
    else:
        assert given["start_new_session"] is True


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' job objects")
def test_a_job_that_lets_nothing_leave_still_gets_a_window_of_its_own(monkeypatch, tmp_path, real_launch):
    popen = Popen(refuse_first=PermissionError(5, "Access is denied"))
    monkeypatch.setattr(launch.subprocess, "Popen", popen)
    monkeypatch.setattr(launch, "window_python", lambda: ("C:/py/python.exe", subprocess.CREATE_NO_WINDOW))
    assert launch.detach_window([], tmp_path) == "child"
    assert [given["creationflags"] for _, given in popen.calls] == [
        subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_BREAKAWAY_FROM_JOB,
        subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP]


def test_a_python_that_is_not_there_is_not_tried_twice(monkeypatch, tmp_path, real_launch):
    popen = Popen(refuse_first=FileNotFoundError(2, "No such file"))
    monkeypatch.setattr(launch.subprocess, "Popen", popen)
    with pytest.raises(FileNotFoundError):
        launch.detach_window([], tmp_path)
    assert len(popen.calls) == 1


@pytest.mark.skipif(sys.platform != "win32", reason="pythonw is Windows'")
def test_the_window_python_is_pythonw_beside_this_one(monkeypatch, tmp_path):
    (tmp_path / "python.exe").write_text("")
    monkeypatch.setattr(launch.sys, "executable", str(tmp_path / "python.exe"))
    assert launch.window_python() == (str(tmp_path / "python.exe"), subprocess.CREATE_NO_WINDOW)  # none beside
    (tmp_path / "pythonw.exe").write_text("")
    assert launch.window_python() == (str(tmp_path / "pythonw.exe"), 0)
    monkeypatch.setattr(launch.sys, "executable", str(tmp_path / "pythonw.exe"))  # the window's own: the same
    assert launch.window_python() == (str(tmp_path / "pythonw.exe"), 0)


@pytest.mark.skipif(sys.platform != "win32", reason="a console is Windows'")
def test_a_terminal_to_outlive_is_a_console(monkeypatch, real_launch):
    import ctypes

    kernel32 = ctypes.windll.kernel32
    monkeypatch.setattr(kernel32, "GetConsoleWindow", lambda: 0x1F0A)
    assert launch.has_terminal() is True
    monkeypatch.setattr(kernel32, "GetConsoleWindow", lambda: 0)  # pythonw: none
    assert launch.has_terminal() is False


def test_the_tests_never_start_a_window_on_their_own():
    """conftest: no terminal to outlive, and detach_window fails a test that reaches it unasked."""
    assert launch.has_terminal() is False
    with pytest.raises(AssertionError, match="on its own"):
        launch.detach_window([], Path("."))
