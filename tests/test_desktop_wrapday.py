"""The day your Wrapped comes, in the window: the card that asks for it once, Settings ▸ Your Wrapped, and the word on the
day itself, in Bit's bubble and on the desktop, a click on either of which plays it. Skipped without the desktop extra."""

from __future__ import annotations

import importlib
import os
from collections.abc import Callable, Iterator
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_desktop_front import read
from test_desktop_handover import until

from tabmancer import alerts, config, launch, shutdowns, toast, wrapdays, wrapped
from tabmancer import demo as made_up
from tabmancer.config import read_json
from tabmancer.desktop import frame, front, main, wrapday
from tabmancer.desktop.shows import demo
from tabmancer.desktop.wrapped import WrappedDialog
from tabmancer.wrapstory import MONTH, WEEK

HOUR = 3_600_000  # a poll timer this slow never reads by itself in a test: read() does
real_asked = wrapdays.asked  # the tests' own setup turns it off


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def window(qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., main.MainWindow]]:
    """The window over the demo's made-up world; it acts. tour: a first start, over which the Quick Tour opens 0.9 s after the
    window. Elsewhere it is over: on a slow runner it stood there before the test asked for the day, and no card came."""
    for name in frame.DEMO_ENV:  # demo.prepare points these at its own home
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = made_up.prepare(tmp_path)
    for module, name, value in made_up.stand_ins(tmp_path, live, print):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(shutdowns, "open_at_shutdown", lambda listed, times: set())
    monkeypatch.setattr(launch, "open_tabs", lambda launches, *rest: [])
    monkeypatch.setattr(alerts, "newer_tabmancer", lambda told: None)
    made = []

    def make(tour: bool = False) -> main.MainWindow:
        if not tour:
            frame.save_tutorial_seen()
        shown = main.MainWindow(start=True, poll_ms=HOUR)
        shown.resize(1500, 950)
        shown.show()
        QTest.qWaitForWindowActive(shown, 3000)
        made.append(shown)
        read(qapp, shown)
        return shown
    yield make
    for shown in made:
        shown.settle()
        shown.leaving = True
        shown.close()
        shown.deleteLater()
    qapp.processEvents()


@pytest.fixture
def unasked(monkeypatch):
    monkeypatch.setattr(wrapdays, "asked", real_asked)


def test_it_asks_once_and_the_day_is_kept(window, unasked):
    shown = window()
    shown.ask_wrapped_day()
    card = shown._day_card
    assert card.isVisible() and [button.text() for button in card.days] == ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
    assert shown.rect().contains(card.geometry()) and not shown.pet.isVisible()  # one Bit: the card has it
    shown.ask_wrapped_day()
    assert shown._day_card is card
    QTest.mouseClick(card.days[2], Qt.MouseButton.LeftButton)
    assert shown._day_card is None and not card.isVisible() and shown.pet.isVisible()
    assert wrapdays.days().day == 2 and wrapped.enabled() and "on Wednesdays" in shown.bit_line.text()
    shown.ask_wrapped_day()
    assert shown._day_card is None


def test_closed_it_stays_friday_and_not_at_all_turns_it_off(window, unasked):
    shown = window()
    shown.ask_wrapped_day()
    shown._day_card.shut.click()
    assert wrapdays.days().day == wrapdays.FRIDAY and wrapped.enabled() and wrapdays.asked()
    shown.set_wrapped_day(None)
    assert not wrapped.enabled()


def test_answered_in_another_window_the_card_goes_and_the_day_stays(window, unasked):
    shown = window()
    shown.ask_wrapped_day()
    wrapdays.choose(2, date.today())
    shown._day_card.shut.click()
    assert shown._day_card is None and wrapdays.days().day == 2


def test_it_goes_by_itself_once_answered_and_where_the_window_only_watches_now(window, unasked):
    shown = window()
    shown.ask_wrapped_day()
    assert shown.asking_the_day()
    wrapdays.choose(2, date.today())
    shown.front.tell_wrapped()
    assert shown._day_card is None and shown.pet.isVisible()
    kept = {key: one for key, one in read_json("config.json").items() if key != "wrapped_day"}
    config.write_json("config.json", kept)
    shown.ask_wrapped_day()
    assert shown.asking_the_day()
    shown.front.stop_acting()
    assert shown._day_card is None and not wrapdays.asked()


def test_a_card_left_alone_does_not_keep_the_week_from_you(qapp, window, unasked, monkeypatch):
    shown = window()
    shown.ask_wrapped_day()
    monkeypatch.setattr(wrapped, "due", lambda now=None: True)
    monkeypatch.setattr(front, "told_once", lambda tell, last, period: demo.week())
    shown.front.tell_wrapped()
    shown.front.settle()
    qapp.processEvents()
    assert shown.asking_the_day() and read_json("config.json")["wrapped_told"] == wrapdays.last(date.today()).isoformat()
    speech = shown.pet.stage.speech
    assert speech.isVisible() and shown.pet.seat == shown._day_card.bit_at()  # said by the Bit in the card
    shown._day_card.days[4].click()
    assert shown.pet.seat is None and shown.pet.isVisible()


def test_not_at_all_from_the_card(window, unasked):
    shown = window()
    shown.ask_wrapped_day()
    shown._day_card.none.click()
    assert not wrapped.enabled() and wrapdays.asked() and shown._day_card is None


def test_it_does_not_ask_over_an_updates_card_nor_in_a_window_that_only_watches(window, unasked):
    shown = window()
    shown._update_card = SimpleNamespace()
    shown.ask_wrapped_day()
    shown._update_card = None
    assert shown._day_card is None
    shown.engine.state.acts = False
    shown.ask_wrapped_day()
    assert shown._day_card is None


def test_without_bit_the_card_has_none(window):
    shown = window()
    card = wrapday.DayCard(shown, bit=False)
    other = wrapday.DayCard(shown, bit=True)
    card.show()
    assert not card.timer.isActive() and card.height() < other.height()
    for one in (card, other):
        assert all(button.geometry().right() < one.width() for button in one.days)
        assert one.none.geometry().bottom() < one.height()


def test_settings_have_the_same_days(window):
    shown = window()
    choices = shown.wrapped_days.actions()
    shown.check_wrapped_day()
    assert [one.text() for one in choices if one.isChecked()] == ["On Fridays"]
    choices[0].trigger()
    assert wrapdays.days().day == 0
    shown.check_wrapped_day()
    assert [one.data() for one in choices if one.isChecked()] == [0]
    choices[-1].trigger()
    shown.check_wrapped_day()
    assert choices[-1].text() == wrapday.NOT and choices[-1].isChecked() and not wrapped.enabled()


def test_the_words_have_a_click_in_bits_bubble_and_on_the_desktop(qapp, window, monkeypatch):
    shown = window()
    noted, opened = [], []
    monkeypatch.setattr(wrapped, "due", lambda now=None: True)
    monkeypatch.setattr(toast, "enabled", lambda: True)
    monkeypatch.setattr(shown.front, "looked_at", lambda: False)
    monkeypatch.setattr(shown, "peek_wrapped", lambda: opened.append(1))
    monkeypatch.setattr(shown, "tray", SimpleNamespace(note=lambda title, words, then: noted.append((title, words, then)),
                                                       remove=lambda: None, tell=lambda *_: None))
    assert shown.engine.wrapped()
    shown.tray, tray = None, shown.tray
    assert tray is not None and [title for title, *_ in noted] == ["Your week, wrapped"]
    noted[0][2]()
    assert opened == [1]
    shown.bubble_picked(alerts.WRAPPED)
    assert opened == [1, 1]
    assert read_json("config.json")["wrapped_told"] == wrapdays.last(date.today()).isoformat()


def test_a_week_in_which_nothing_ran_is_not_spoken_of(qapp, window, monkeypatch):
    shown = window()
    brought = []
    monkeypatch.setattr(shown.pet, "present", lambda: brought.append(1))
    monkeypatch.setattr(wrapped, "due", lambda now=None: True)
    monkeypatch.setattr(front, "told_once", lambda tell, last, period: SimpleNamespace(sessions=0))
    shown.front.tell_wrapped()
    shown.front.settle()
    qapp.processEvents()
    assert not brought and read_json("config.json")["wrapped_told"] == wrapdays.last(date.today()).isoformat()


def test_the_month_is_read_and_said_with_its_week(qapp, window, monkeypatch):
    monkeypatch.setattr(wrapdays, "month_full", lambda ended: True)
    monkeypatch.setattr(wrapped, "due", lambda now=None: True)
    asked = []
    monkeypatch.setattr(front, "told_once", lambda tell, last, period: asked.append(period) or demo.week())
    shown = window()
    shown.front.tell_wrapped()
    shown.front.settle()
    qapp.processEvents()
    assert asked == [WEEK, MONTH]
    event = alerts.wrapped_event(datetime.now())
    assert event.note.words == "tabmancer Wrapped: your week and your month are ready. W shows it."


def test_w_opens_one_window(qapp, window, monkeypatch):
    monkeypatch.setattr(main.wraptell, "told", lambda last, period, **_: demo.week())
    shown = window()
    shown.wrapped_key()
    shown.wrapped_key()
    open_ones = [one for one in shown.findChildren(WrappedDialog) if one.isVisible()]
    assert len(open_ones) == 1
    open_ones[0].reject()
    QApplication.processEvents()


def test_it_comes_after_the_tour(qapp, window, unasked):
    shown = window(tour=True)
    until(qapp, lambda: shown._tour is not None)  # a first start: it opens by itself
    shown.ask_wrapped_day()
    assert not shown.asking_the_day()  # not over it
    shown._tour.dismiss()
    until(qapp, shown.asking_the_day)
    assert shown._tour is None


def told(shown) -> str:
    return "" if shown._update_card is None else shown._update_card.telling().title


def test_first_the_tour_then_the_newer_version_then_the_day(qapp, window, unasked):
    shown = window(tour=True)
    shown.resize(1000, 700)  # there its card would lie over the tour's Next
    until(qapp, lambda: shown._tour is not None)
    shown.show_update("9.9.9", "the command", defer_while_loading=True)
    shown.front.tell_wrapped()
    for _ in range(4):
        shown._tour.next_step()
        assert shown._update_card is None and not shown.asking_the_day()
    shown._tour.next_step()  # the last card's button
    assert shown._tour is None and told(shown) == "tabmancer 9.9.9 is out" and not shown.asking_the_day()
    QTest.qWait(main.ASK_AFTER_MS + 200)
    assert not shown.asking_the_day()
    shown._update_card.press("Later")
    assert shown._update_card is None
    until(qapp, shown.asking_the_day)  # by itself, not at the next look


def test_a_tour_by_hand_has_the_window_to_itself_and_all_comes_back(qapp, window, unasked):
    shown = window(tour=True)
    shown.resize(1000, 700)
    until(qapp, lambda: shown._tour is not None)
    shown._tour.dismiss()
    until(qapp, shown.asking_the_day)
    shown.start_tour()
    assert not shown.asking_the_day() and shown.pet.isVisible()
    shown.start_tour()  # and once more while it is there
    QTest.qWait(main.ASK_AFTER_MS + 200)
    assert shown._tour is not None and shown._tour.isVisible() and not shown.asking_the_day()
    shown._tour.dismiss()
    until(qapp, shown.asking_the_day)
    shown.show_update("9.9.9", "the command")  # one at a time
    assert not shown.asking_the_day() and told(shown)
    shown.start_tour()
    assert shown._update_card is None
    shown._tour.dismiss()
    assert told(shown) == "tabmancer 9.9.9 is out"
    shown.open_update_card(("9.9.8", ("A line",)))
    shown.start_tour()
    assert shown._update_card is None
    shown._tour.dismiss()
    assert told(shown) == "New in 9.9.8"
    shown._update_card.press("Got it")
    assert shown._update_card is None and shown.new_here is None
    until(qapp, shown.asking_the_day)


def test_an_update_under_way_does_not_wait_for_the_tour(qapp, window, unasked, monkeypatch):
    shown, placed = window(tour=True), []
    until(qapp, lambda: shown._tour is not None)
    shown.show_update("9.9.9", "the command", defer_while_loading=True)
    begun = []
    monkeypatch.setattr(main.updating.Updater, "start", lambda self: begun.append(self.progress.version))
    monkeypatch.setattr(main.updates, "upgrade_argv", lambda: ["uv"])
    shown.update_now()  # the desktop's note was clicked
    assert begun == ["9.9.9"] and shown._update_card is not None and shown._tour is not None and not shown.update_wanted
    monkeypatch.setattr(shown, "put_update_in_place", lambda: placed.append(1))
    under_way = main.updating.Progress("preparing", "9.9.9")
    shown.updater.progress = under_way
    shown.update_told(under_way)
    shown.start_tour()
    assert shown._update_card is not None and shown._update_card.now.stage == "preparing"  # what is under way stays in sight
    shown.update_told(main.updating.Progress("ready", "9.9.9"))
    assert placed == [1]
