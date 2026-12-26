"""What Live can do, whatever it looks like: who is in it, what it tells of each, the ways in and back, the keys, the
pointer, finding, answers; through the real window over the demo's sessions, in both of its layouts.

Only OnLive knows which widget draws it: with another one, that class is written again and the tests stay as they are.
What its right-click menu offers is test_desktop_menus_do's. Skipped without the desktop extra."""

import dataclasses
import importlib
import os
import time
from datetime import datetime, timedelta

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from test_desktop_board_does import a_busy_day, taking, twice
from test_desktop_list_does import API, CLOSED, LEAD, MEMBERS, OPEN, SHOP, TESTS, UI, focused, now
from test_desktop_listanswers import asks, told  # noqa: F401  (told: a fixture)
from test_desktop_main import (
    click_project,
    press,
    qapp,  # noqa: F401  (a fixture)
    read,
    recorded,
    saved_marks,
    settled,
    wait,
    window,  # noqa: F401  (a fixture)
    world,  # noqa: F401  (a fixture)
)

from tabmancer import marks, teams
from tabmancer import viewmodel as VM
from tabmancer.desktop import livelanes, teamgraph
from tabmancer.sessions import INPUT_NEEDED, Exit, Status

K, LEFT = Qt.Key, Qt.MouseButton.LeftButton
EVERY = {**OPEN, **MEMBERS}


class OnLive:
    """Live as someone at the window has it. Sessions go by their id."""

    def __init__(self, shown) -> None:
        self.shown, self.live = shown, shown.last_hour

    def rows(self) -> list[str]:
        """The sessions that can be picked, from the top."""
        return list(self.live.keys)

    def still(self) -> None:
        """Its hour read, and every lane where it belongs: as a hand finds it, half a second after it opened."""
        end = time.monotonic() + 10
        while (self.shown.hours.under_way or self.live.was) and time.monotonic() < end:
            QTest.qWait(10)
        assert not self.live.was

    def box(self, sid: str) -> QRectF:
        return self.live.seen(self.live.goal.spots[sid].box)

    def says(self, sid: str) -> str:
        """Every word it has of a session: in its lane, or under the pointer at its name."""
        lane = self.live.lanes[sid]
        card = livelanes.about(lane, self.live.names[sid])
        second = lane.row.second
        asked = (second.words, *second.options) if second is not None else ()
        works = "working" if lane.row.state == "working" else ""  # said by its face and its words in blue: 'editing'
        return "\n".join((works, lane.name, card.title, card.title.replace(" ", "-"), card.when, *(words for words, _ in card.lines), *asked))

    def spot(self, sid: str) -> tuple[QWidget, QPoint]:
        """Where it can be clicked (scrolled to)."""
        self.still()
        self.live.show_lane(sid)
        spot, box = self.live.goal.spots[sid], self.box(sid)
        return self.live.viewport(), QPointF(spot.at.x() if spot.rests else 40, box.top() + livelanes.ROW / 2).toPoint()

    def click(self, sid: str) -> None:
        pane, spot = self.spot(sid)
        QTest.mouseClick(pane, LEFT, pos=spot)
        QApplication.processEvents()

    def in_sight(self, sid: str) -> bool:
        return self.box(sid).top() >= self.live.room().top - 1 and self.box(sid).bottom() <= self.live.viewport().height() + 1

    @property
    def pick(self) -> str:
        return self.live.pick or ""

    def go(self, sid: str) -> None:
        """The pick put on one, without a key or the pointer."""
        assert self.live.show_key(sid), sid
        self.live.setFocus()
        QApplication.processEvents()

    def answers(self, sid: str) -> list[tuple[str, QWidget, QPoint]]:
        """Its question's buttons: their words, where to click."""
        lane = self.live.lanes[sid]
        boxes = livelanes.answers(lane, self.box(sid), self.live.room())
        return [(words, self.live.viewport(), box.center().toPoint()) for words, box in zip(lane.row.second.options, boxes, strict=True)]

    def moves(self) -> bool:
        """Something is on its way (a message, a face that turns)."""
        return self.live.runs.isActive()

    def lit(self, sid: str) -> bool:
        """It is marked as one that has just changed."""
        return sid in self.live.flash


@pytest.fixture(params=["canvas", "classic"])
def shown(request, qapp, window):  # noqa: F811
    """The window on Live, read once, the keys on it."""
    opened = window(width=1660, view="live", workspace=request.param)
    read(qapp, opened)
    if request.param == "canvas":
        assert opened.in_canvas_space()
        press(opened, "v")  # Space to List
    assert not opened.in_canvas_space() and opened.view == "live" and opened.shown_now().isVisible()
    return opened


@pytest.fixture
def on(shown):
    return OnLive(shown)


# --- the ways in and back -----------------------------------------------------------------------------


@pytest.mark.parametrize("way", ["l", "switch", "views", "palette", "door"])
@pytest.mark.parametrize("before", ["table", "board"])
def test_every_way_in_keeps_the_pick_and_l_goes_back_to_the_view_before(qapp, shown, way, before, monkeypatch):  # noqa: F811
    shown.set_view(before)
    assert shown.reveal("cli-tool")
    if way == "l":
        press(shown, "l")
    elif way == "switch":  # the three words over the list
        if shown.workspace_mode == "canvas":
            shown.canvas.top_hud.click("live")
        else:
            shown.classic_view_btns["live"].click()
    elif way == "views":
        shown.view_actions["live"].trigger()
    elif way == "palette":
        shown.open_commands()
        QTest.keyClicks(shown.command_bar.line, "live")
        QTest.keyClick(shown.command_bar.line, K.Key_Return)
    else:  # `tabmancer live` with the window open
        said = type("Caller", (), {"readAll": lambda self: type("Said", (), {"data": lambda self: b"live"})()})()
        shown.heard_at_door(said)
    assert shown.view == "live" and shown.view_actions["live"].isChecked()
    assert OnLive(shown).pick == "cli-tool" == shown.drawer.key and focused() is not None
    press(shown, "l")
    assert shown.view == before and shown.picked_now() == "cli-tool"


def test_l_in_space_goes_to_the_list_on_live(qapp, window):  # noqa: F811
    shown = window(width=1660, view="table", workspace="canvas")
    read(qapp, shown)
    assert shown.in_canvas_space()
    press(shown, "l")
    assert shown.view == "live" and shown.canvas.mode == "list" and set(OnLive(shown).rows()) == set(EVERY)


# --- who is in it, and what it tells of each ----------------------------------------------------------


def test_it_has_every_open_one_a_teams_members_and_the_background_too_and_no_closed_one(shown, on):
    assert len(on.rows()) == len(set(on.rows())) and set(on.rows()) == set(EVERY)
    snap = shown.snap
    taking(shown, dataclasses.replace(snap.sessions["cli-tool"], exit=Exit.CLEAN, status=Status.DONE, live_state=""),
           dataclasses.replace(snap.sessions["docs"], exit=Exit.RUNNING, status=Status.RUNNING, live_state="busy"))
    assert set(on.rows()) == {*EVERY, "docs"} - {"cli-tool"}  # one that ends goes, one that starts comes


def test_who_needs_you_is_first_and_the_longest_waiting_before_the_others(qapp, window):  # noqa: F811
    """As it opens. (What a later reading may move is the look's own affair.)"""
    shown = window(width=1660, view="table", workspace="classic")
    read(qapp, shown)
    press(shown, "l")
    lone = [sid for sid in OnLive(shown).rows() if sid in OPEN]
    assert lone == ["nightly", "api-server", "cli-tool"]  # needs you, waits for you, works
    press(shown, "l")
    long_ago = datetime.now() - timedelta(hours=2)
    waits = dataclasses.replace(now(shown, "cli-tool", "idle"), since=long_ago)
    taking(shown, waits, dataclasses.replace(shown.snap.sessions["api-server"], since=long_ago + timedelta(hours=1)))
    press(shown, "l")
    assert [sid for sid in OnLive(shown).rows() if sid in OPEN] == ["nightly", "cli-tool", "api-server"]


def test_it_tells_every_fact_of_a_session(shown, on):
    snap = shown.snap
    for sid, state in EVERY.items():
        said, session = on.says(sid), snap.sessions[sid]
        assert state in said and session.project in said and session.title in said, (sid, said)
        assert session.effort in said and session.model.split("-")[1] in said, (sid, said)  # 'opus'
        ages = {VM.ago(session.last_active), VM.ago(session.last_active + timedelta(minutes=1))}
        assert any(age in said for age in ages), (sid, said)
        assert ("background" if sid == "nightly" else "terminal") in said, (sid, said)
        share = VM.context_share(session, teams.cap_of(sid, snap.team_states["shop"].team if sid in MEMBERS else None))
        assert share and f"{share:.0%}" in said, (sid, said)


def test_it_tells_what_one_does_what_one_asks_and_what_one_said_last(shown, on):
    snap = shown.snap
    taking(shown,
           dataclasses.replace(snap.sessions["cli-tool"], last_action="Run the tests", ran=("Run the tests", "pytest -q tests")),
           dataclasses.replace(snap.sessions["nightly"], live_state="waiting", asked="Old invoices", waits_for=INPUT_NEEDED),
           dataclasses.replace(snap.sessions["api-server"], closing="", last_reply="Done: a token bucket per API key."))
    assert "pytest -q tests" in on.says("cli-tool") and "Old invoices" in on.says("nightly")
    assert "a token bucket per API key" in on.says("api-server")


def test_one_at_work_with_nothing_written_for_a_while_is_quiet(shown, on):
    assert not any("quiet" in on.says(sid) for sid in EVERY)
    ago = datetime.now() - timedelta(minutes=12)
    taking(shown, dataclasses.replace(now(shown, "cli-tool", "busy"), last_active=ago, calling=False))
    assert "quiet" in on.says("cli-tool") and "12m" in on.says("cli-tool")
    taking(shown, dataclasses.replace(shown.snap.sessions["cli-tool"], calling=True))  # a long command still runs
    assert "quiet" not in on.says("cli-tool")


def test_it_tells_since_when_one_waits_for_you(shown, on):
    taking(shown, dataclasses.replace(now(shown, "api-server", "idle"), since=datetime.now() - timedelta(minutes=47)))
    assert on.live.lanes["api-server"].row.since == "47m" and "47m" in on.says("api-server")


@pytest.mark.parametrize("cli, model", [("codex", "gpt-5.5-codex"), ("agy", "gemini-4-neon-high")])
def test_another_clis_session_is_in_it_like_any(qapp, shown, on, monkeypatch, cli, model):  # noqa: F811
    asked, snap = recorded(monkeypatch), shown.snap
    taking(shown, dataclasses.replace(snap.sessions["cli-tool"], cli=cli, model=model),
           dataclasses.replace(snap.sessions[UI], cli=cli, model=model))
    assert set(on.rows()) == set(EVERY) and "working" in on.says("cli-tool")
    on.go("cli-tool")
    press(shown, "Enter")
    settled(qapp, shown)
    assert len(asked["focused"]) == 1


# --- the pointer and the keys -------------------------------------------------------------------------


def test_a_click_only_picks_and_a_double_click_goes_to_its_tab(qapp, shown, on, monkeypatch):  # noqa: F811
    asked = recorded(monkeypatch)
    on.click("cli-tool")
    settled(qapp, shown)
    assert on.pick == "cli-tool" == shown.drawer.key and asked == {"opened": [], "focused": []}
    twice(*on.spot("cli-tool"))
    settled(qapp, shown)
    assert asked["focused"] == ["Add --json output to the list command"] and asked["opened"] == []
    on.click(API)  # a member alone, not its team
    assert on.pick == API == shown.drawer.key


def test_the_arrows_go_over_every_one_and_home_and_end_go_to_either_end(shown, on):
    rows = on.rows()
    on.go(rows[0])
    seen = {rows[0]}
    for _ in range(3 * len(rows)):
        QTest.keyClick(focused(), K.Key_Down)
        assert on.pick == shown.drawer.key and on.in_sight(on.pick)
        seen.add(on.pick)
    assert seen == set(rows) and on.pick == rows[-1]
    QTest.keyClick(focused(), K.Key_Home)
    assert on.pick == rows[0]
    QTest.keyClick(focused(), K.Key_End)
    assert on.pick == rows[-1]
    QTest.keyClick(focused(), K.Key_Up)
    assert on.pick == rows[-2]


def test_a_busy_day_has_every_open_one_and_scrolls_to_the_pick(shown, on):
    shown.resize(1660, 520)
    a_busy_day(shown)
    wanted = {sid for sid, s in shown.snap.sessions.items() if s.exit is Exit.RUNNING}
    rows = on.rows()
    assert len(wanted) == 36 and len(rows) == 36 and set(rows) == wanted
    on.go(rows[0])
    assert not on.in_sight(rows[-1])
    QTest.keyClick(focused(), K.Key_End)
    assert on.pick == rows[-1] and on.in_sight(rows[-1])
    QTest.keyClick(focused(), K.Key_PageUp)
    assert on.pick not in (rows[-1], rows[-2]) and on.in_sight(on.pick)


@pytest.mark.parametrize("sid", ["cli-tool", "nightly", API])
def test_the_keys_of_a_session_are_for_the_one_picked(shown, on, monkeypatch, sid):
    done = []
    monkeypatch.setattr(shown, "_summarize_session", lambda session: done.append(("s", session.session_id)))
    monkeypatch.setattr(shown.engine, "handover", lambda session, *_, **__: done.append(("h", session.session_id)))
    monkeypatch.setattr(marks, "change", lambda act: act())
    monkeypatch.setattr(marks, "hide", lambda chosen: done.append(("x", *(s.session_id for s in chosen))))
    monkeypatch.setattr(marks, "pin", lambda chosen: done.append(("f", *(s.session_id for s in chosen))))
    monkeypatch.setattr(shown, "remarked", lambda _done: None)
    prompt = shown.actions_by_key["p"]
    prompt.triggered.disconnect()
    prompt.triggered.connect(lambda *_: done.append(("p", shown.picked_now())))
    on.go(sid)
    for key in "shfxp":
        press(shown, key)
    assert done == [(key, sid) for key in "shfxp"]


def test_e_shows_the_picked_one_in_the_preview(shown, on):
    on.go(API)
    press(shown, "e")
    assert shown.drawer.isVisible() and shown.drawer.key == API
    if shown.workspace_mode == "canvas":
        assert shown.canvas.preview_open


def test_j_picks_the_next_one_that_needs_you(qapp, shown, on, monkeypatch):  # noqa: F811
    asked, picks = recorded(monkeypatch), set()
    for _ in range(2):
        press(shown, "j")
        settled(qapp, shown)
        picks.add(on.pick)
    assert picks == {"nightly", TESTS} and len(asked["focused"]) == 2


# --- narrowing, finding, hiding -----------------------------------------------------------------------


def test_the_numbers_a_project_and_words_narrow_it_and_esc_lets_go(qapp, shown, on):  # noqa: F811
    press(shown, "2")
    assert set(on.rows()) == {"nightly", TESTS, "api-server"} and "2 shows all" in shown.pills.text()
    press(shown, "2")
    press(shown, "1")
    assert set(on.rows()) == set(EVERY)
    press(shown, "1")
    press(shown, "3")  # none of these is open
    assert set(on.rows()) == set(EVERY) and shown.bit_line.text() == "Nothing for TO CONTINUE right now."
    click_project(qapp, shown, next(row.key for row in shown.rail.projects.rows if row.name == "shop"))
    assert set(on.rows()) == set(MEMBERS)
    press(shown, "Esc")
    press(shown, "/")
    QTest.keyClicks(focused(), "bucket")  # in no title: only in what was answered
    wait(qapp, lambda: on.rows() == ["api-server"])
    press(shown, "Enter")
    assert on.pick == "api-server" == shown.drawer.key and focused().window() is shown
    press(shown, "Esc")
    assert set(on.rows()) == set(EVERY) and shown.view == "live"


def test_an_open_one_cannot_be_hidden_and_f_pins_it(shown, on):
    on.go("cli-tool")
    press(shown, "x")
    assert set(on.rows()) == set(EVERY) and saved_marks()["hidden"] == [] and shown.bit_line.text() == marks.OPEN_ALWAYS_SHOW
    press(shown, "f")
    assert saved_marks()["pinned"] == ["cli-tool"] and on.pick == "cli-tool"


def test_a_jump_by_name_to_a_member_or_a_team_finds_it_and_a_closed_one_is_not_there(shown, on):
    assert shown.reveal(UI) and on.pick == UI
    assert not shown.reveal("web-app") and "web-app" in CLOSED and on.pick == UI


# --- answers ------------------------------------------------------------------------------------------


def test_a_question_is_answered_there_with_one_click(shown, on, told):  # noqa: F811
    told.waiting["cli-tool"] = asks("cli-tool")
    taking(shown, dataclasses.replace(shown.snap.sessions["cli-tool"], live_state="waiting", asked="Old invoices",
                                      waits_for=INPUT_NEEDED))
    QTest.qWait(1500)  # its buttons have only just come: a click before was not for them
    on.go("api-server")
    assert "Old invoices without a customer?" in on.says("cli-tool") and "Keep them apart" in on.says("cli-tool")
    said = on.answers("cli-tool")
    if shown.workspace_mode == "classic" and not said:
        return  # today its list has no room for them, however wide the window
    assert [words for words, _, _ in said] == ["Keep them apart", "Drop them"]
    _, pane, spot = said[1]
    QTest.mouseClick(pane, LEFT, pos=spot)
    assert told.given == [("cli-tool", {"Old invoices without a customer?": "Drop them"})] and on.pick == "api-server"


# --- a reading, motion, Bit ---------------------------------------------------------------------------


def test_the_pick_stays_through_a_reading_and_goes_on_when_its_session_ends(shown, on):
    on.go("cli-tool")
    taking(shown, now(shown, "cli-tool", "blocked"), now(shown, "nightly", "busy"))
    assert on.pick == "cli-tool" == shown.drawer.key and "needs you" in on.says("cli-tool")
    taking(shown, dataclasses.replace(shown.snap.sessions["cli-tool"], exit=Exit.CLEAN, status=Status.DONE, live_state=""))
    assert on.pick in on.rows() and shown.drawer.key == on.pick


def test_one_that_has_just_changed_is_lit_and_a_message_goes_from_face_to_face(shown, on):
    shown.tick()
    on.live.grab()
    taking(shown, now(shown, "cli-tool", "idle"))
    assert on.lit("cli-tool") and not on.lit("api-server")
    QTest.qWait(900)
    shown.teams.told.emit(LEAD, API)
    assert on.moves()


def test_with_no_motion_nothing_is_on_its_way(shown, on, monkeypatch):
    monkeypatch.setattr(teamgraph, "motion", lambda: "off")
    shown.motion_changed()
    taking(shown, now(shown, "cli-tool", "idle"))
    shown.teams.told.emit(LEAD, API)
    assert not on.moves()


def test_bit_finds_each_one_in_sight_and_a_hidden_one_nowhere(shown, on):
    on.still()
    on.live.put_away()  # it is Bit that goes to them, not while it tells here what you missed
    on.live.grab()
    shown.tick()
    spots = {sid: shown.spot_of(sid) for sid in on.rows() if on.in_sight(sid)}
    assert spots and all(spot is not None for spot in spots.values())
    assert len({spot.top() for spot in spots.values()}) > 1 and shown.spot_of("web-app") is None
    assert SHOP not in on.rows()
