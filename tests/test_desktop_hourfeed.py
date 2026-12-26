"""What Live shows of the last hour, read off the window's thread (desktop/hourfeed.py), with a reader that only notes what
it is asked. Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os
import threading
import time
from datetime import datetime

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QObject, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_desktop_livehour import live, qapp, the_hour, world  # noqa: F401 (fixtures)

from tabmancer.desktop import hourfeed


class Reader:
    def __init__(self) -> None:
        self.did: list = []
        self.acts, self.whole, self.fails = False, True, False
        self.gate = threading.Event()
        self.gate.set()
        self.on: list[threading.Thread] = []

    def front(self, on: bool) -> None:
        self.did.append(("front", on))

    def look(self, snap) -> None:
        self.on.append(threading.current_thread())
        self.did.append("look")

    def read(self, snap, start: float, budget: float):
        self.gate.wait(5)
        if self.fails:
            raise OSError("held")
        self.did.append(("read", start))
        hour, self.whole = the_hour(whole=self.whole), True
        return hour

    def close(self) -> None:
        self.did.append("close")

    def reads(self) -> list[float]:
        return [one[1] for one in self.did if one[0] == "read"]


@pytest.fixture
def feed(live):  # noqa: F811
    view, owner = live(), QObject()
    made = hourfeed.HourFeed(view, owner, Reader())
    yield made
    made.reader.gate.set()
    made.close()
    owner.deleteLater()


def done(feed) -> None:
    end = time.monotonic() + 5
    while feed.under_way and time.monotonic() < end:
        QTest.qWait(5)
    assert not feed.under_way


def test_it_reads_while_live_is_in_sight_and_only_looks_else(feed):
    feed.refresh(world(), True)
    done(feed)
    (start,) = feed.reader.reads()
    assert feed.reader.acts and time.time() - 3610 < start < time.time() - 3590 and feed.view.hour == the_hour()
    feed.view.hide()
    feed.refresh(world(), False)
    done(feed)
    assert feed.reader.did[-1] == "look" and not feed.reader.acts and feed.reader.on[0] is not threading.main_thread()
    feed.view.show()  # opened: read at once, not at the next reading of the store
    done(feed)
    assert len(feed.reader.reads()) == 2


def test_today_is_read_from_its_first_minute_and_a_quarter_as_a_part_of_the_hour(feed):
    feed.refresh(world(), False)
    done(feed)
    feed.view.set_span("today")
    done(feed)
    midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    assert feed.reader.reads()[-1] == pytest.approx(min(midnight, time.time() - 3600), abs=10)
    feed.view.set_span("15")
    done(feed)
    assert feed.reader.reads()[-1] == pytest.approx(time.time() - 3600, abs=10)


def test_one_reading_at_a_time_then_once_more_for_all_that_was_asked_meanwhile(feed):
    feed.reader.gate.clear()
    for _ in range(4):
        feed.refresh(world(), False)
    feed.reader.gate.set()
    done(feed)
    assert len(feed.reader.reads()) == 2


def test_what_is_not_whole_yet_is_read_on_at_once(feed):
    feed.reader.whole = False
    feed.refresh(world(), False)
    done(feed)
    assert len(feed.reader.reads()) == 2 and feed.view.hour.whole


def test_the_parts_of_a_long_reading_are_shown_once_a_second_at_most_and_the_whole_at_once(feed, monkeypatch):
    shown = []
    monkeypatch.setattr(feed.view, "set_hour", shown.append)
    monkeypatch.setattr(feed, "go", lambda: None)
    parts = [the_hour(whole=False) for _ in range(5)] + [the_hour()]
    feed.shown_at = 0.0 - hourfeed.PARTS
    for part in parts:
        feed.take(part)
    assert [one.whole for one in shown] == [False, True]


def test_a_reading_that_fails_leaves_live_as_it_was(feed, tmp_path, monkeypatch):
    said = []
    monkeypatch.setattr(hourfeed.errorlog, "log_error", lambda where, _caught: said.append(where))
    feed.refresh(world(), False)
    done(feed)
    feed.reader.fails = True
    feed.refresh(world(), False)
    done(feed)
    assert said == ["desktop.hourfeed"] and feed.view.hour == the_hour()


def test_it_says_when_tabmancer_is_in_front_and_nothing_once_closed(feed):
    feed.front(Qt.ApplicationState.ApplicationActive)
    feed.front(Qt.ApplicationState.ApplicationInactive)
    assert feed.reader.did[-2:] == [("front", True), ("front", False)]
    feed.close()
    feed.close()
    feed.front(Qt.ApplicationState.ApplicationActive)
    feed.refresh(world(), False)
    assert feed.reader.did[-1] == "close" and feed.reader.did.count("close") == 1 and QApplication.instance() is not None
