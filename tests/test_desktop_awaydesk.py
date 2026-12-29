"""When the summary of your time away opens in the window, and what its rows do (awaydesk, touch). Over the demo's made-up
world, but as a window of your own. Skipped without the desktop extra."""

from __future__ import annotations

import importlib
import os
import time
from collections.abc import Iterator
from dataclasses import replace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog
from test_desktop_wrapday import qapp, window  # noqa: F401  (fixtures)

from tabmancer import asking, awaysum, lasthour
from tabmancer.asking import Asking, Option, Permit, Question
from tabmancer.awaysum import DONE, LINE, OPEN, WAITS, Item, Summary
from tabmancer.desktop import awaycard, awaydesk, bitpet, main, teamgraph, touch
from tabmancer.sessions import Exit


@pytest.fixture
def shown(window, monkeypatch) -> Iterator[main.MainWindow]:  # noqa: F811
    """The window at rest, its watch asked by the test alone."""
    monkeypatch.setattr(awaydesk, "QUIET_S", 0.0)
    monkeypatch.setattr(awaydesk, "AGAIN_MS", 30)
    monkeypatch.setattr(awaysum.Watch, "look", lambda self, snap: ("", None))
    made = window()
    made.away.timer.setInterval(30)
    settled(lambda: made.bit_is_down() and not (made.away.looker and made.away.looker.is_alive()))
    made.pet.hush()
    made.said_timer.stop()
    yield made
    made.away.settle(5)


def settled(ok, seconds: float = 10.0) -> None:
    end = time.monotonic() + seconds
    while not ok():
        assert time.monotonic() < end, "it did not come"
        QTest.qWait(10)


def summary(shown: main.MainWindow, *items: Item) -> Summary:
    now = time.time()
    if not items:
        one = next(s for s in shown.snap.sessions.values() if s.exit is Exit.RUNNING and s.session_id == "cli-tool")
        items = (Item(DONE, (one.session_id,), one.title, one.project, "", "list prints JSON now.", now - 7200, 2),)
    return Summary(now - 6 * 3600, now, items, len(items), 100.0, now)


def waiting(shown: main.MainWindow, session_id: str = "api-server") -> Item:
    return Item(WAITS, (session_id,), session_id, session_id, "", "Which one?", time.time() - 600)


def opened(shown: main.MainWindow, told: Summary) -> awaycard.AwayCard:
    shown.away.open(told)
    card = shown.away.card
    card.since -= 10
    QApplication.processEvents()
    return card


def test_after_a_long_time_it_opens_by_itself_once(shown, monkeypatch):
    noted = []
    monkeypatch.setattr(shown.away.watch, "shown", lambda: noted.append(1))
    shown.away.found((OPEN, summary(shown)))
    settled(lambda: shown.away.card is not None)
    settled(lambda: noted == [1])
    assert shown.away.due is None and shown.away.card.hasFocus()
    QTest.keyClick(shown.away.card, Qt.Key.Key_Escape)
    assert shown.away.card is None
    QTest.qWait(120)
    assert shown.away.card is None


def test_from_the_real_watch_to_the_card(window, monkeypatch):  # noqa: F811
    """Nothing stood in for between the two. In the demo's transcripts you wrote last some two and a half hours ago: a line."""
    now = time.time()
    monkeypatch.setattr(lasthour.Reader, "fronts", lambda self: ([[now - 9 * 3600, now - 8 * 3600], [now - 5, now]], True))
    shown = window()
    shown.away.timer.setInterval(30)
    settled(lambda: shown.bit_is_down() and not (shown.away.looker and shown.away.looker.is_alive()))
    shown.pet.hush()
    shown.said_timer.stop()
    shown.away.watch._shown = 0.0
    shown.away.look_now()
    settled(lambda: shown.pet.spoken is not None and shown.pet.spoken.link == awaydesk.LINK)
    settled(lambda: shown.away.watch._shown > 0 and shown.away.watch._pending is None)
    shown.bubble_picked(awaydesk.LINK)
    card = shown.away.card
    assert card is not None and card.told.items and [row.item for row in card.rows] == list(card.told.items)
    shown.away.settle(5)


def test_it_waits_for_what_is_open_or_being_written(shown, monkeypatch):
    dialog = QDialog(shown)
    dialog.show()
    shown.away.found((OPEN, summary(shown)))
    QTest.qWait(150)
    assert shown.away.card is None and shown.away.due is not None
    dialog.close()
    shown.activateWindow()  # nothing does it by itself offscreen
    assert QTest.qWaitForWindowActive(shown, 3000)
    monkeypatch.setattr(shown, "typing", lambda: True)
    shown.away.found((OPEN, summary(shown)))
    QTest.qWait(150)
    assert shown.away.card is None
    monkeypatch.setattr(shown, "typing", lambda: False)
    settled(lambda: shown.away.card is not None)


def test_the_first_click_after_your_return_does_what_it_does_and_the_card_comes_after_it(shown, monkeypatch):
    monkeypatch.setattr(awaydesk, "QUIET_S", 0.4)
    shown.away.found((OPEN, summary(shown)))
    assert shown.away.card is None
    QTest.qWait(250)
    began = time.monotonic()
    shown.away.touch.pressed = began  # a key, just now
    settled(lambda: shown.away.card is not None)
    assert time.monotonic() - began >= 0.4


def test_turned_off_nothing_comes_by_itself_and_its_key_still_shows_it(shown, monkeypatch):
    told = summary(shown)
    monkeypatch.setattr(shown.away.watch, "latest", lambda snap: told)
    shown.away_action.trigger()
    assert not awaysum.on() and not shown.away_action.isChecked()
    shown.away.found((OPEN, told))
    QTest.qWait(100)
    assert shown.away.card is None
    shown.actions_by_key["y"].trigger()
    settled(lambda: shown.away.card is not None)
    card = shown.away.card
    assert not card.switch.isVisible() and card.rule_said.text() == awaycard.KEY_ONLY
    shown.away.key()
    assert shown.away.card is None


def test_turn_off_in_the_card_turns_the_tick_in_settings_off(shown):
    card = opened(shown, summary(shown))
    QTest.mouseClick(card.switch, Qt.MouseButton.LeftButton)
    assert not awaysum.on() and not shown.away_action.isChecked() and card.rule_said.text() == awaycard.KEY_ONLY


def test_after_a_shorter_time_bit_says_a_line_and_a_click_on_it_opens_the_card(shown):
    told = summary(shown)
    shown.away.found((LINE, told))
    settled(lambda: shown.pet.spoken is not None and shown.pet.spoken.link == awaydesk.LINK)
    assert "1 done" in shown.pet.speech[0] and shown.away.card is None
    shown.bubble_picked(awaydesk.LINK)
    assert shown.away.card is not None and shown.away.card.told is told


def test_a_question_is_answered_the_way_the_list_answers_it(shown, monkeypatch):
    asked = Asking("tok", "api-server", time.time(), (Question("Which day?", options=(Option("Monday"), Option("Friday"))),))
    monkeypatch.setattr(shown.list_answers, "waiting", lambda: {"api-server": asked})
    given = []
    monkeypatch.setattr(shown.list_answers, "give", lambda *what: given.append(what))
    card = opened(shown, summary(shown, waiting(shown)))
    row = card.rows[0]
    assert row.way.kind == awaycard.OPTIONS and row.words.text() == "Which day?"
    row.press(1)
    assert given == [(asked, 1)]
    shown.list_answers.taken.emit("api-server", "Friday")
    assert row.way.over == "Answered: Friday" and shown.away.card is card


def test_a_permission_is_given_here_only_where_settings_allows_it(shown, monkeypatch):
    permit = Permit("tok", "api-server", time.time(), "Bash", {"command": "npm test", "description": "Run the tests"})
    session = shown.snap.sessions["api-server"]
    monkeypatch.setattr(asking, "permits_waiting", lambda: {"api-server": permit})
    monkeypatch.setattr(awaydesk.VM, "needs_attention", lambda one: one.session_id == "api-server")
    decided = []
    monkeypatch.setattr(shown.list_answers, "decide", lambda *what: decided.append(what))
    told = summary(shown, replace(waiting(shown), words="npm test"))
    monkeypatch.setattr(asking, "permits_on", lambda *_: False)
    row = opened(shown, told).rows[0]
    assert row.way.kind == awaycard.TAB and session.session_id == "api-server"
    row.press(0) if row.way.options else None
    assert not decided
    monkeypatch.setattr(asking, "permits_on", lambda *_: True)
    shown.away.follow()
    assert row.way.kind == awaycard.PERMIT and row.words.text() == "npm test" and row.note.text() == "Run the tests"
    row.press(0)
    assert decided == [(permit, True)]


@pytest.mark.parametrize(("doing", "ran", "words"), [
    ("Msg → lead", (), "Needs your OK"), ("TaskUpdate", (), "Needs your OK"), ("", (), "Needs your OK"),
    ("Edit map.ts", (), "Needs your OK to edit map.ts"), ("Run pytest", (), "Needs your OK to run pytest"),
    ("Try the maps offline", ("Try the maps offline", "npm test"), "Needs your OK to run npm test")])
def test_what_your_ok_is_wanted_for_is_said_in_plain_words(shown, doing, ran, words):
    session = replace(shown.snap.sessions["nightly"], last_action=doing, ran=ran)
    assert awaydesk.needs_ok(session) == words


def test_a_click_on_a_closed_session_picks_it_in_the_list(shown):
    closed = next(s for s in shown.snap.sessions.values() if s.exit is not Exit.RUNNING and s.session_id not in shown.snap.hidden)
    card = opened(shown, summary(shown, Item(DONE, (closed.session_id,), closed.title, closed.project, "", "Done.", time.time() - 9000)))
    QTest.mouseClick(card.rows[0], Qt.MouseButton.LeftButton, pos=QPoint(120, 12))
    assert shown.away.card is None and not shown.in_canvas_space() and shown.picked_now() == closed.session_id


def test_a_click_on_a_team_goes_to_the_team(shown, monkeypatch):
    team = next(iter(shown.snap.team_states))
    picked = []
    monkeypatch.setattr(shown, "pick_team", picked.append)
    lead = next(s.session_id for s in shown.snap.team_states[team].sessions.values() if s is not None)
    card = opened(shown, summary(shown, Item(DONE, (lead,), team, "shop", team, "Done.", time.time() - 9000)))
    QTest.mouseClick(card.rows[0], Qt.MouseButton.LeftButton, pos=QPoint(120, 12))
    assert picked == [team] and shown.away.card is None


def test_the_card_follows_the_windows_size(shown):
    card = opened(shown, summary(shown))
    shown.resize(900, 600)
    QApplication.processEvents()
    assert card.size() == shown.size() and card.rect().contains(card.at)


def test_a_touch_is_told_once_a_minute_and_says_nothing_of_itself(shown):
    seen = shown.away.touch
    seen.rest.stop()
    seen.deaf()
    seen.listen()
    told = []
    seen.touched.connect(lambda *what: told.append(what))
    assert seen.windows
    handle = shown.windowHandle()
    QTest.mouseMove(handle, QPoint(40, 40))
    QTest.mouseMove(handle, QPoint(41, 40))  # Windows' word of a mouse that did not move
    assert not told
    QTest.mouseClick(handle, Qt.MouseButton.LeftButton, pos=QPoint(700, 5))
    QTest.mouseClick(handle, Qt.MouseButton.LeftButton, pos=QPoint(700, 5))
    QTest.keyClick(handle, Qt.Key.Key_Shift)
    assert told == [()]
    QApplication.processEvents()
    assert not seen.windows  # deaf for the rest of the minute: it costs nothing then
    assert seen.rest.interval() == touch.REST_MS == 60_000
    seen.rest.stop()
    seen.rest.timeout.emit()
    assert seen.windows


def test_bit_flies_onto_the_cards_edge(shown, monkeypatch):
    monkeypatch.setattr(teamgraph, "motion", lambda: "full")
    shown.pet.set_motion("full")
    began = time.monotonic()
    card = opened(shown, summary(shown))
    settled(lambda: shown.pet.life.on == card.panel.objectName() and shown.pet.life.resting(), 6)
    assert time.monotonic() - began < 5


@pytest.mark.parametrize("mode", ["calm", "off"])
def test_with_bit_calm_or_no_motion_the_card_stands_there_at_once(shown, monkeypatch, mode):
    monkeypatch.setattr(teamgraph, "motion", lambda: mode)
    shown.pet.set_motion(mode)
    shown.pet.life.action = "hop"  # just then on its way
    card = opened(shown, summary(shown))
    assert not card.moves and card.panel.geometry() == card.at
    assert shown.pet.life.on == card.panel.objectName()
    assert shown.pet.life.action not in bitpet.AIR  # on its edge, without a flight


def test_with_bit_away_the_card_opens_without_it(shown):
    shown.pet.set_way("away")
    card = opened(shown, summary(shown))
    assert shown.away.card is card and card.isVisible() and not card.bit
    assert shown.pet.life.on != card.panel.objectName()
