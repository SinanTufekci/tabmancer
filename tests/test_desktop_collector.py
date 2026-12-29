"""What the first reading loaded is set aside from Python's cycle collector (frame.Collector), and what of it is let go of
later still goes, in a quiet moment; and Windows' calls about processes are made once."""

from __future__ import annotations

import gc
import os
import sys
import weakref
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication

from tabmancer import teambus, winprocs
from tabmancer.desktop import frame, main


@pytest.fixture
def held(monkeypatch):
    """A Collector over a window of its own, its clock the test's; the collector as it was afterwards."""
    app = QApplication.instance() or QApplication([])
    clock = [1000.0]
    monkeypatch.setattr(frame.time, "monotonic", lambda: clock[0])
    one = frame.Collector(app)
    one.clock = clock
    one.window = QObject()
    one.close = one.hold(one.window)
    yield one
    one.close()
    one.setParent(None)
    gc.unfreeze()


class Closed:
    """A dialog closed that something in it still holds."""

    def __init__(self) -> None:
        self.me = self


def test_what_was_loaded_is_set_aside_and_a_cycle_let_go_of_since_goes_in_the_quiet_moment(held):
    one = Closed()
    gone = weakref.ref(one)
    held.loaded()
    assert gc.get_freeze_count() > 1000
    del one
    gc.collect()
    assert gone() is not None  # set aside: no collection sees it
    held.quiet()
    assert gone() is not None  # not due yet
    held.clock[0] += frame.LOOK_SOON
    held.quiet()
    assert gone() is None and gc.get_freeze_count() > 1000  # and set aside again


def test_what_came_after_is_collected_as_ever(held):
    held.loaded()
    one = Closed()
    gone = weakref.ref(one)
    del one
    gc.collect()
    assert gone() is None


def test_it_is_looked_through_once_soon_then_once_an_hour(held, monkeypatch):
    looks = []
    monkeypatch.setattr(frame.gc, "freeze", lambda: looks.append(held.clock[0]))
    held.quiet()
    assert looks == []  # nothing is loaded yet
    for _ in range(3 * 3600 // 10):
        held.loaded()  # at every reading
        held.quiet()
        held.clock[0] += 10
    assert looks == [1000.0, 1060.0, 4660.0, 8260.0]


def test_the_last_window_gone_nothing_stays_set_aside(held):
    one = Closed()
    gone = weakref.ref(one)
    held.loaded()
    del one
    held.close()
    assert gone() is None and gc.get_freeze_count() < 1000  # Python keeps a few there by itself
    held.loaded()
    assert gc.get_freeze_count() < 1000  # a reading that comes in after


@pytest.mark.parametrize("more, rest", [({}, True), ({"shown": False, "busy": True}, True), ({"small": True, "busy": True}, True),
                                        ({"touched": 80}, False), ({"busy": True}, False), ({"bit": True}, False)])
def test_a_quiet_moment_is_one_nobody_sees_or_in_which_nothing_moves(monkeypatch, more, rest):
    QApplication.instance() or QApplication([])
    now = {"shown": True, "small": False, "touched": 100, "busy": False, "bit": False} | more
    monkeypatch.setattr(main.time, "monotonic", lambda: 5000.0)
    window = SimpleNamespace(
        isMinimized=lambda: now["small"], isVisible=lambda: now["shown"], away=SimpleNamespace(last_touch=5000.0 - now["touched"]),
        teams=SimpleNamespace(space=SimpleNamespace(frames=SimpleNamespace(isActive=lambda: now["busy"]))),
        pet=SimpleNamespace(life=SimpleNamespace(moving=lambda: now["bit"])))
    assert main.MainWindow.at_rest(window) is rest


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' calls")
def test_asking_about_processes_again_and_again_leaves_nothing_behind():
    def ask():
        teambus.process_info(os.getpid())
        teambus._windows_parent(os.getpid())
        winprocs._name(os.getpid())
        winprocs._enum()

    ask()  # the calls are made at the first
    gc.collect()
    gc.disable()
    try:
        for _ in range(20):
            ask()
        assert gc.collect() < 200  # it was some 100 each
    finally:
        gc.enable()
