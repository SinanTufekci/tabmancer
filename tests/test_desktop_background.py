"""B in the window (desktop/backgrounds.py): the background sessions listed as the terminal dashboard's B lists
them, read off the window's thread; x, d and c on a second press, run on a thread too; Enter attaches; the
list read again while shown. In backgroundwords.py's words. Offscreen over the made-up world of `tabmancer
--demo`, with made-up background sessions. Skipped without the desktop extra (pip install
"tabmancer[desktop]")."""

import importlib
import os
import threading
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_desktop_front import read
from test_desktop_handover import until

from tabmancer import backgroundwords, bgjobs, claudeupdate, demo, launch, shutdowns
from tabmancer.bgjobs import Job
from tabmancer.desktop import frame, look
from tabmancer.desktop.backgrounds import BackgroundDialog
from tabmancer.desktop.house import Act, Cell
from tabmancer.launch import Mode

MAIN = threading.main_thread()
NOW = datetime.now()


def made_up_jobs() -> list[Job]:
    """One of each kind, in the order `claude agents --json` is sorted into: needs you, working, idle, stopped."""
    return [Job("bg-1", "s-needs", "Answer the reviewer", "C:/work/shop", "blocked", True, NOW - timedelta(hours=2)),
            Job("bg-2", "s-work", "Nightly tests", "C:/work/api", "working", True, NOW - timedelta(minutes=30)),
            Job("bg-3", "s-idle", "Docs pass", "C:/work/docs", "idle", True, NOW - timedelta(minutes=5)),
            Job("bg-4", "s-old", "Old spike", "C:/work/lab", "done", False, NOW - timedelta(days=2))]


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def world(tmp_path, monkeypatch):
    """The demo's made-up world with made-up background sessions: what reading and acting on them did, and
    on which thread, kept."""
    for name in frame.DEMO_ENV:  # demo.prepare points these at its own home
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    for module, name, value in demo.stand_ins(tmp_path, live, print):
        monkeypatch.setattr(module, name, value)
    kept = SimpleNamespace(found=made_up_jobs(), reads=[], ran=[], gate=None,  # gate: an Event the CLI waits on
                           failing=set())  # ids `claude rm` refuses

    def wait():
        if kept.gate is not None:
            assert kept.gate.wait(10)

    def jobs():
        kept.reads.append(threading.current_thread())
        wait()
        return None if kept.found is None else list(kept.found)

    def stop(job_id):
        kept.ran.append(("stop", job_id, threading.current_thread()))
        wait()
        kept.found = [j if j.id != job_id else Job(j.id, j.session_id, j.name, j.cwd, "done", False, j.started)
                      for j in kept.found]
        return "stopped"

    def remove(job_id):
        if job_id in kept.failing:
            raise OSError("it has unpushed work")
        kept.ran.append(("rm", job_id, threading.current_thread()))
        kept.found = [j for j in kept.found if j.id != job_id]
        return "removed"

    monkeypatch.setattr(bgjobs, "jobs", jobs)
    monkeypatch.setattr(bgjobs, "stop", stop)
    monkeypatch.setattr(bgjobs, "remove", remove)
    monkeypatch.setattr(shutdowns, "open_at_shutdown", lambda listed, times: set())
    monkeypatch.setattr(launch, "open_tabs", lambda launches, *rest: [])
    monkeypatch.setattr(claudeupdate, "due", lambda today=None: False)
    return kept


@pytest.fixture
def window(qapp, world):
    from tabmancer.desktop import main

    made = []

    def make():
        shown = main.MainWindow(start=False)
        shown.resize(1500, 950)
        shown.show()
        QTest.qWaitForWindowActive(shown, 3000)
        made.append(shown)
        return shown

    yield make
    for shown in made:
        shown.settle()
        shown.close()
        shown.deleteLater()
    qapp.processEvents()


def shown_lists(shown) -> list[BackgroundDialog]:
    return [d for d in shown.findChildren(BackgroundDialog) if d.isVisible()]


def press_b(qapp, shown) -> BackgroundDialog:
    """B, and the list once read: the dialog, the active window (its keys are its shortcuts)."""
    shown.actions_by_key["B"].trigger()
    until(qapp, lambda: len(shown_lists(shown)) == 1)
    qapp.processEvents()
    (listed,) = shown_lists(shown)
    return listed


def cells(listed: BackgroundDialog, row: int) -> list[str]:
    """Its project, name, state, when it began and its id."""
    return [cell.words if isinstance(cell, Cell) else cell for cell in listed.rows.lines()[row].cells]


def foot(listed: BackgroundDialog) -> tuple[str, str]:
    """What the foot says, and its colour."""
    ink = next(ink for ink in (look.AMBER, look.RED, look.GREEN, look.QUIET) if ink in listed.now.styleSheet())
    return listed.now.text(), ink


def press(qapp, listed: BackgroundDialog, key: Qt.Key) -> None:
    QTest.keyClick(listed.rows, key)
    qapp.processEvents()


def test_b_lists_the_background_sessions_read_on_a_thread(qapp, window, world):
    shown = window()
    read(qapp, shown)
    listed = press_b(qapp, shown)
    assert world.reads and all(thread is not MAIN for thread in world.reads)
    assert listed.title.text() == "Background sessions" and listed.count.text() == "4 · 1 needs you · 2 idle or stopped"
    assert len(listed.rows.lines()) == 4 and listed.current().id == "bg-1"
    assert cells(listed, 0) == ["shop", "Answer the reviewer", "needs you", "2h ago", "bg-1"]
    assert cells(listed, 3)[2] == "stopped"
    first = listed.rows.lines()[0]
    assert first.cells[2].bold and first.cells[2].ink == look.RED and first.face.state == "needs"
    assert [made.key for made in listed.findChildren(Act)] == ["X", "D", "C", "Esc", "Enter"]
    assert listed.focusWidget() is listed.rows and foot(listed) == ("Opens a tab in shop, attached to it.", look.GREEN)


def test_x_stops_one_on_a_second_press_on_a_thread_and_moving_forgets_the_first(qapp, window, world, monkeypatch):
    shown = window()
    read(qapp, shown)
    polled: list = []
    monkeypatch.setattr(shown, "poll", lambda: polled.append(1))
    listed = press_b(qapp, shown)
    press(qapp, listed, Qt.Key.Key_X)  # bg-1 waits for you: asked
    assert world.ran == [] and listed.halt.text() == "Really stop shop?"
    assert foot(listed) == ("shop waits for you. Its conversation is kept.", look.AMBER)
    held = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_X, Qt.KeyboardModifier.NoModifier, "x", True)
    QApplication.sendEvent(listed.rows, held)  # X held down repeats: still one press
    assert world.ran == []
    press(qapp, listed, Qt.Key.Key_D)  # another key asks its own question, and this one is taken back
    assert listed.halt.text() == "Stop" and listed.gone.text() == "Really remove shop?" and world.ran == []
    press(qapp, listed, Qt.Key.Key_Down)  # another row: the first press forgotten
    assert foot(listed) == ("Opens a tab in api, attached to it.", look.GREEN) and listed.gone.text() == "Remove"
    press(qapp, listed, Qt.Key.Key_Up)
    press(qapp, listed, Qt.Key.Key_X)
    press(qapp, listed, Qt.Key.Key_X)
    until(qapp, lambda: foot(listed) == ("Stopped shop.", look.GREEN))
    ((what, job_id, thread),) = world.ran
    assert (what, job_id) == ("stop", "bg-1") and thread is not MAIN and polled == [1]
    assert cells(listed, 0)[2] == "stopped"  # read again after it
    press(qapp, listed, Qt.Key.Key_X)
    assert not listed.halt.isEnabled() and len(world.ran) == 1  # it does not run


def test_d_removes_and_c_clears_the_idle_and_stopped_ones(qapp, window, world):
    shown = window()
    read(qapp, shown)
    listed = press_b(qapp, shown)
    press(qapp, listed, Qt.Key.Key_Down)  # bg-2, at work
    press(qapp, listed, Qt.Key.Key_D)
    assert world.ran == [] and listed.gone.text() == "Really remove api?" and "stopped first" in listed.now.text()
    press(qapp, listed, Qt.Key.Key_D)
    until(qapp, lambda: "Removed api." in listed.now.text())
    assert [(what, job_id) for what, job_id, _ in world.ran] == [("stop", "bg-2"), ("rm", "bg-2")]
    assert len(listed.rows.lines()) == 3 and listed.current().id != "bg-2"
    world.ran.clear()
    press(qapp, listed, Qt.Key.Key_C)
    assert world.ran == [] and listed.tidy.text() == "Really remove 2?" and "docs and lab: idle or stopped" in listed.now.text()
    press(qapp, listed, Qt.Key.Key_C)
    until(qapp, lambda: "Removed 2 background sessions." in listed.now.text())
    assert [(what, job_id) for what, job_id, _ in world.ran] == [("stop", "bg-3"), ("rm", "bg-3"), ("rm", "bg-4")]
    assert len(listed.rows.lines()) == 1
    press(qapp, listed, Qt.Key.Key_C)
    assert not listed.tidy.isEnabled() and listed.tidy.text() == "Clean up"  # nothing idle or stopped is left
    world.failing = {"bg-1"}
    press(qapp, listed, Qt.Key.Key_D)
    press(qapp, listed, Qt.Key.Key_D)
    until(qapp, lambda: not listed.busy)
    assert foot(listed) == ("Removed 0 of 1. bg-1: it has unpushed work", look.RED)
    assert cells(listed, 0)[2] == "stopped"  # stopped before `claude rm` refused


def test_enter_attaches_to_the_picked_one_in_a_tab(qapp, window, world, monkeypatch):
    shown = window()
    read(qapp, shown)
    opened: list = []
    monkeypatch.setattr(shown.engine, "open", opened.append)
    listed = press_b(qapp, shown)
    press(qapp, listed, Qt.Key.Key_Down)
    press(qapp, listed, Qt.Key.Key_Return)
    assert shown_lists(shown) == []
    ((launched,),) = opened
    assert (launched.mode, launched.session_id, launched.cwd) == (Mode.ATTACH, "bg-2", "C:/work/api")


def test_the_list_is_read_again_while_shown_but_not_under_a_first_press(qapp, window, world):
    """Every few seconds (the ticker): a session started meanwhile shows; never while a second press is
    awaited; a read for the list shown opens no second one."""
    shown = window()
    read(qapp, shown)
    listed = press_b(qapp, shown)
    assert listed.ticker.isActive() and listed.ticker.interval() == backgroundwords.REFRESH_SECONDS * 1000
    press(qapp, listed, Qt.Key.Key_Down)  # bg-2 picked
    world.found = [Job("bg-5", "s-new", "Fresh one", "C:/work/new", "blocked", True, NOW), *made_up_jobs()]
    reads = len(world.reads)
    listed.refresh()
    until(qapp, lambda: len(listed.rows.lines()) == 5)
    assert len(world.reads) == reads + 1 and len(shown_lists(shown)) == 1
    assert listed.current().id == "bg-2"  # still picked, a row further down
    press(qapp, listed, Qt.Key.Key_X)  # armed
    world.found = made_up_jobs()
    listed.refresh()
    shown.jobs.settle()
    qapp.processEvents()
    assert len(world.reads) == reads + 1 and len(listed.rows.lines()) == 5


def test_a_read_under_way_when_x_is_pressed_does_not_replace_the_list(qapp, window, world):
    shown = window()
    read(qapp, shown)
    listed = press_b(qapp, shown)
    world.gate = threading.Event()
    listed.refresh()  # the CLI still answering
    world.found = [*made_up_jobs(), Job("bg-5", "s-new", "Fresh one", "C:/work/new", "working", True, NOW)]
    press(qapp, listed, Qt.Key.Key_X)
    world.gate.set()
    shown.jobs.settle()
    qapp.processEvents()
    assert len(listed.rows.lines()) == 4 and listed.asks[0].armed and not listed.reading
    assert listed.halt.text() == "Really stop shop?"


def test_while_commands_run_no_key_acts_and_the_list_is_not_read_again(qapp, window, world):
    shown = window()
    read(qapp, shown)
    listed = press_b(qapp, shown)
    press(qapp, listed, Qt.Key.Key_Down)
    press(qapp, listed, Qt.Key.Key_Down)  # bg-3, idle: x stops it at once
    world.gate = threading.Event()
    reads = len(world.reads)
    press(qapp, listed, Qt.Key.Key_X)
    assert listed.busy and foot(listed) == (backgroundwords.WORKING, look.QUIET)
    for key in (Qt.Key.Key_X, Qt.Key.Key_D, Qt.Key.Key_D, Qt.Key.Key_C, Qt.Key.Key_C):
        press(qapp, listed, key)
    listed.refresh()
    world.gate.set()
    until(qapp, lambda: not listed.busy)
    assert [(what, job_id) for what, job_id, _ in world.ran] == [("stop", "bg-3")]
    assert len(world.reads) == reads + 1  # once, by the commands run
    assert foot(listed) == ("Stopped docs.", look.GREEN)


def test_b_twice_before_the_list_is_read_opens_one_list_and_enter_twice_attaches_once(qapp, window, world,
                                                                                      monkeypatch):
    shown = window()
    read(qapp, shown)
    opened: list = []
    monkeypatch.setattr(shown.engine, "open", opened.append)
    world.gate = threading.Event()
    reads = len(world.reads)
    shown.actions_by_key["B"].trigger()
    shown.actions_by_key["B"].trigger()
    world.gate.set()
    until(qapp, lambda: len(shown_lists(shown)) == 1)
    shown.jobs.settle()
    qapp.processEvents()
    (listed,) = shown_lists(shown)
    assert len(world.reads) == reads + 1
    QTest.keyClick(listed.rows, Qt.Key.Key_Return)
    QTest.keyClick(listed.rows, Qt.Key.Key_Return)
    qapp.processEvents()
    assert [[launched.session_id for launched in launches] for launches in opened] == [["bg-1"]]


def test_no_answer_from_the_cli_is_said_and_none_listed_is_said_in_the_list(qapp, window, world):
    shown = window()
    read(qapp, shown)
    world.found = None
    shown.actions_by_key["B"].trigger()
    until(qapp, lambda: shown.bit_line.text() == backgroundwords.NO_ANSWER)
    assert shown_lists(shown) == [] and look.AMBER in shown.bit_line.styleSheet()
    world.found = []
    listed = press_b(qapp, shown)
    assert listed.rows.lines() == [] and foot(listed) == (backgroundwords.EMPTY, look.QUIET)
    press(qapp, listed, Qt.Key.Key_Return)
    press(qapp, listed, Qt.Key.Key_X)
    assert shown_lists(shown) == [listed] and world.ran == []
