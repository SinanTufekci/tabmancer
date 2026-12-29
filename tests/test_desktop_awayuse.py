"""The time away as it is lived through, over more than one window: what was told is not told again by the next one,
and switched off it stays quiet there too. Skipped without the desktop extra."""

from __future__ import annotations

import importlib
import os
import time

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtTest import QTest
from test_desktop_awaydesk import settled
from test_desktop_wrapday import qapp, window  # noqa: F401  (fixtures)

from tabmancer import awaysum, config, lasthour
from tabmancer.desktop import awaydesk


@pytest.fixture
def away_since_the_morning(monkeypatch):
    """The window was last in front nine to eight hours ago, and is again now; it has run before (nothing was told)."""
    now = time.time()
    monkeypatch.setattr(lasthour.Reader, "fronts", lambda self: ([[now - 9 * 3600, now - 8 * 3600], [now - 5, now]], True))
    config.write_json(awaysum.FILE, {"shown": 0})


def rested(window):  # noqa: F811
    shown = window()
    shown.away.timer.setInterval(30)
    settled(lambda: shown.bit_is_down() and not (shown.away.looker and shown.away.looker.is_alive()))
    shown.pet.hush()
    shown.said_timer.stop()
    return shown


def closed(shown) -> None:
    shown.away.settle(5)
    shown.settle()
    shown.leaving = True
    shown.close()


def said_the_line(shown) -> bool:
    return shown.pet.spoken is not None and shown.pet.spoken.link == awaydesk.LINK


def test_the_next_window_does_not_tell_the_same_time_away_again(window, away_since_the_morning):  # noqa: F811
    first = rested(window)
    first.away.look_now()
    settled(lambda: said_the_line(first) or first.away.card is not None)
    settled(lambda: first.away.watch._shown > 0 and first.away.watch._pending is None)
    closed(first)
    second = rested(window)
    second.away.look_now()
    second.away.settle(5)
    QTest.qWait(200)
    assert not said_the_line(second) and second.away.card is None and second.away.due is None


def test_switched_off_the_next_window_says_nothing_and_shows_it_as_off(window, away_since_the_morning):  # noqa: F811
    first = rested(window)
    first.away_action.trigger()
    closed(first)
    config.write_json(awaysum.FILE, {"shown": 0})  # as if nothing had ever been told: only the switch holds it back
    second = rested(window)
    assert not second.away_action.isChecked()
    second.away.look_now()
    second.away.settle(5)
    QTest.qWait(200)
    assert not said_the_line(second) and second.away.card is None
