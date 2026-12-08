"""The seam: the terminal dashboard (run_test) and the desktop window side by side over one made-up world
(`tabmancer --demo`'s), in one process, as they run beside each other. A pin or a hide made in either
shows in the other within one poll; the actor lock stays with the terminal dashboard, whatever the window
does; both tick the sessions open at the made-up shutdown when they start; the window's Table lists the
terminal's rows, row for row, in the same words, ticks and all; and once M's monitor has taken the keys,
the window's keys work again when it is clicked back. Skipped without the desktop
extra (pip install "tabmancer[desktop]")."""

from __future__ import annotations

import importlib
import os
import time
import traceback
from pathlib import Path

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import actor, demo, marks
from tabmancer import viewmodel as VM
from tabmancer.desktop import frame, look, main, monitor

look.fonts_for_offscreen()

WAIT_SECONDS = 60.0  # the bound on each wait below, reached only when something is wrong: a wait ends as
@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def side_by_side(qapp, tmp_path, monkeypatch):
    """The made-up world, with every actor.claim recorded by whether a window's code asked for it."""
    for name in frame.DEMO_ENV:  # demo.prepare points these at its own home
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    for module, name, value in demo.stand_ins(tmp_path, live, lambda words: None):
        monkeypatch.setattr(module, name, value)
    claims: list[bool] = []
    real = actor.claim

    def claim() -> bool:
        steps = [Path(step.filename) for step in traceback.extract_stack()]  # its store reads on a thread of its own
        claims.append(any("desktop" in step.parts or step.name == "store.py" for step in steps))
        return real()

    monkeypatch.setattr(actor, "claim", claim)
    made = []

    def window(width: int = 1500):
        shown = main.MainWindow(start=False, view="board", workspace="classic")  # on the board (the window's own view is the Table)
        shown.resize(width, 950)
        shown.show()
        assert active(shown), "the window never became the active one: its keys would do nothing"
        made.append(shown)
        return shown

    yield window, claims
    for shown in made:
        shown.settle()  # no read left running once the world is put back
        shown.close()
        shown.deleteLater()
    qapp.processEvents()


def active(shown) -> bool:
    return QTest.qWaitForWindowActive(shown, int(WAIT_SECONDS * 1000))


def read(qapp, shown, seconds: float = WAIT_SECONDS) -> None:
    """One poll of the window: read on its thread, then shown."""
    shown.poll()
    deadline = time.monotonic() + seconds
    while shown.waiting:
        assert time.monotonic() < deadline, "waited too long"
        qapp.processEvents()
        time.sleep(0.02)
    qapp.processEvents()


def press(shown, key: str) -> None:
    QTest.keySequence(shown, main.sequences(key)[0])
    QApplication.instance().processEvents()


def test_after_ms_monitor_took_the_keys_the_window_has_them_again_when_clicked_back(qapp, side_by_side):
    window, _claims = side_by_side
    shown = window()
    read(qapp, shown)
    shown.selected = set()  # the ones ticked at the start aside: f takes the one picked
    shown.show_ticked()
    team = next(iter(shown.snap.team_states))
    assert shown.board.reveal(VM.TEAM_CARD + team)
    press(shown, "M")
    watching = shown.monitors[team]
    assert isinstance(watching, monitor.MonitorWindow)
    active(watching)
    assert QApplication.activeWindow() is watching  # it took the keys, as a window opened in front does
    login = next(s.session_id for s in shown.snap.sessions.values() if s.title == "Fix the login redirect loop")
    assert shown.board.reveal(login)
    press(shown, "f")  # the keys are the monitor's now: the window's do nothing
    assert login not in shown.snap.pinned and marks.Marks.load().pinned == set()
    # Clicked back: the window manager makes a clicked window the active one (offscreen there is none, so
    # the test asks for what the click does), and the window's keys are its own again.
    shown.activateWindow()
    active(shown)
    assert QApplication.activeWindow() is shown
    press(shown, "f")
    assert login in shown.snap.pinned and marks.Marks.load().pinned == {login}
    assert shown.board.reveal(VM.TEAM_CARD + team)
    press(shown, "M")  # and M brings the monitor in front again
    assert shown.bit_line.text() == f"The monitor of {team} is in front." and shown.monitors == {team: watching}
