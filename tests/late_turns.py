"""A pytest plugin, off unless asked for: what the window puts off to the next turn of the event loop (a timer of 0 ms)
comes 250 ms later, as on a busy runner. A test that looks after one or two processEvents() falls under it every time, not
once in fifty runs on CI; it should wait for what it checks (until, wait). One file at a time:

    uv run python -m pytest -p tests.late_turns tests/test_desktop_main.py

LATE_TURNS=<ms> for another delay (30 was too short to find every one). Only timers made in Python are late: Qt's own layouts, and timers
with a time of their own, come as ever."""

import os

from PySide6.QtCore import QTimer

LATE = int(os.environ.get("LATE_TURNS", "250"))
interval, shot, start = QTimer.setInterval, QTimer.singleShot, QTimer.start


def pytest_report_header() -> str:
    return f"late turns: timers of 0 ms come after {LATE} ms"


def pytest_configure() -> None:
    QTimer.setInterval = lambda self, ms: interval(self, ms or LATE)
    QTimer.singleShot = staticmethod(lambda ms, *more: shot(ms or LATE, *more))
    QTimer.start = lambda self, *ms: start(self, *(one or LATE for one in ms))


def pytest_unconfigure() -> None:
    QTimer.setInterval, QTimer.singleShot, QTimer.start = interval, staticmethod(shot), start
