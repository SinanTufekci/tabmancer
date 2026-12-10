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

from tabmancer import actor, demo
from tabmancer.desktop import frame, look, main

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
