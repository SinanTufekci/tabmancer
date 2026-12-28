"""What the Board can do, whatever it looks like: what a card tells of its session or team, where it stands, narrowing,
finding, the keys, the pointer, ticks; through the real window over the demo's sessions, in both of its layouts.

Only OnBoard knows which widgets draw the Board: with others, that class is written again and the tests stay as they are.
What each right-click menu offers is test_desktop_menus_do's. Skipped without the desktop extra."""

import dataclasses
import importlib
import os
from datetime import datetime, timedelta
from unittest import mock

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent, QPainter, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from test_desktop_list_does import (
    API,
    CLOSED,
    LEAD,
    MEMBERS,
    OPEN,
    SHOP,
    SITE,
    TESTS,
    TO_CONTINUE,
    UI,
    focused,
    now,
    with_site,
)
from test_desktop_list_does import a_busy_day as a_long_day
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

from tabmancer import actions, marks
from tabmancer import viewmodel as VM
from tabmancer.desktop import banddraw, bands, listdraw, teamgraph
from tabmancer.launch import Mode
from tabmancer.sessions import Exit, Status

K, LEFT = Qt.Key, Qt.MouseButton.LeftButton
LANES = ("waiting", "open", "continue", "done")
NUMBER = {"open": "1", "waiting": "2", "continue": "3"}


def taking(shown, *changed, **more) -> None:
    """A reading like the last one with these sessions as they are now, its view made of them as the store makes it."""
    snap = shown.snap
    snap = dataclasses.replace(snap, sessions={**snap.sessions, **{s.session_id: s for s in changed}}, **more)
    shown.take(shown.store, snap.with_marks(marks.Marks.load()), False, "")
    QApplication.processEvents()


def a_busy_day(shown) -> list[str]:
    names = a_long_day(shown)
    taking(shown)
    return names


def twice(pane: QWidget, spot: QPoint) -> None:
    """A double click as a mouse does it: down, up, the second one down, up."""
    QTest.mouseClick(pane, LEFT, pos=spot)
    for kind in (QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseButtonRelease):
        down = Qt.MouseButton.NoButton if kind is QEvent.Type.MouseButtonRelease else LEFT
        QApplication.sendEvent(pane, QMouseEvent(kind, QPointF(spot), QPointF(pane.mapToGlobal(spot)), LEFT, down,
                                                 Qt.KeyboardModifier.NoModifier))
    QApplication.processEvents()


class OnBoard:
    """The Board as someone at the window has it: what its bands and headings say and what a pointer does on them. A band
    (or a card) goes by the drawer's words: a session's id, or a team's card (VM.TEAM_CARD + its name)."""

    def __init__(self, shown) -> None:
        self.shown, self.board = shown, shown.board

    # what is on it

    def lanes(self) -> dict[str, list[str]]:
        """The ones that can be picked, by lane."""
        return {lane.key: [] if lane.folded else self.board.lane_keys(lane) for lane in self.board.lanes}

    def count(self, lane: str) -> int:
        return next(one.count for one in self.board.lanes if one.key == lane)

    def folded(self, lane: str) -> bool:
        return next(one.folded for one in self.board.lanes if one.key == lane)

    def says(self, key: str) -> str:
        """Every word drawn on it (cut where it is cut), and what it says under the pointer."""
        pane, drawn, say = self.pane(key), [], listdraw.say
        band = self.board.cards[key]

        def heard(p, x, mid, words, colour, kind, room=9999.0, **more):
            long = say(p, x, mid, words, colour, kind, room, **more)
            if long:
                drawn.append(listdraw.font(kind)[1].elidedText(words, Qt.TextElideMode.ElideRight, max(1, int(room) + 1)))
            return long

        picture = QPixmap(max(1, pane.viewport().width()), 600)
        p = QPainter(picture)
        with mock.patch.object(banddraw, "say", heard), mock.patch.object(listdraw, "say", heard):
            pane.draw_words(p, band, pane.rect_of(key).translated(0, -pane.rect_of(key).top()))
        p.end()
        return "\n".join([*drawn, band.tip])

    def tick(self, key: str) -> str:
        """✓ ticked, – some of a team's, '' not."""
        return self.board.cards[key].tick

    def starred(self, key: str) -> bool:
        return self.board.cards[key].pinned

    def title(self, lane: str):
        """Its heading, and what it stands on."""
        return next((head, one) for head in self.board.heads.values() for one in head.titles if one.lane.key == lane)

    def heading(self, lane: str) -> str:
        """What a lane's heading says, and under the pointer."""
        _, one = self.title(lane)
        return "\n".join([bands.TITLES[lane], str(one.lane.count), *one.words, one.tip])

    def lit(self, lane: str) -> bool:
        return self.title(lane)[1].lit

    # the pointer

    def pane(self, key: str):
        return next(pane for pane in self.board.columns() if pane.rect_of(key) is not None)

    def spot(self, key: str) -> tuple[QWidget, QPoint]:
        """Where it can be clicked, beside its faces and answers (scrolled to)."""
        pane = self.pane(key)
        pane.show_band(key)
        box = pane.rect_of(key)
        for x in range(4, int(box.width()), 4):
            spot = QPointF(box.left() + x, box.center().y())
            if not pane.member_at(spot) and pane.button_at(spot) is None and pane.band_at(spot) is not None:
                return pane.viewport(), spot.toPoint()
        raise AssertionError(f"no place on {key}")

    def click(self, key: str) -> None:
        pane, spot = self.spot(key)
        QTest.mouseClick(pane, LEFT, pos=spot)
        QApplication.processEvents()

    def double_click(self, key: str) -> None:
        twice(*self.spot(key))

    def click_heading(self, lane: str) -> None:
        head, one = self.title(lane)
        QTest.mouseClick(head, LEFT, pos=QPoint(round(one.x) + 12, 18))
        QApplication.processEvents()

    def click_folded(self) -> None:
        """On DONE while it is folded."""
        QTest.mouseClick(self.board.shelf, LEFT)
        QApplication.processEvents()

    def in_sight(self, key: str) -> bool:
        """Its top and bottom between its pane's edges."""
        pane = self.pane(key)
        box = pane.rect_of(key)
        return box.top() >= -1 and box.bottom() <= pane.viewport().height() + 1

    # the pick

    @property
    def pick(self) -> str:
        return self.board.pick or ""

    def go(self, key: str) -> None:
        """The pick put on one, without a key or the pointer."""
        assert self.board.reveal(key), key
        QApplication.processEvents()

    def key(self, key: Qt.Key) -> str:
        """An arrow, Home or End: where the pick is then."""
        QTest.keyClick(focused(), key)
        return self.pick


@pytest.fixture(params=["canvas", "classic"])
def shown(request, qapp, window):  # noqa: F811
    """The window on its Board, read once, the keys on it."""
    opened = window(width=1660, view="board", workspace=request.param)
    read(qapp, opened)
    if request.param == "canvas":
        assert opened.in_canvas_space()
        press(opened, "v")  # Space to List
    assert not opened.in_canvas_space() and opened.view == "board" and opened.board.isVisible()
    return opened


@pytest.fixture
def on(shown):
    return OnBoard(shown)


# --- what is where ------------------------------------------------------------------------------------


def test_each_is_in_the_lane_of_its_state_a_team_one_card_where_its_most_urgent_member_is(shown, on):
    assert {lane: set(cards) for lane, cards in on.lanes().items()} == {
        "waiting": {"nightly", "api-server", SHOP}, "open": {"cli-tool"}, "continue": set(TO_CONTINUE), "done": set()}
    assert on.folded("done") and [on.count(lane) for lane in LANES] == [3, 4, 4, 3]  # a member counts by its own state
    assert on.lanes()["continue"] == TO_CONTINUE  # the newest first
    taking(shown, now(shown, TESTS, "busy"))  # answered: nobody in the team wants you
    assert set(on.lanes()["open"]) == {"cli-tool", SHOP} and [on.count(lane) for lane in LANES] == [2, 5, 4, 3]
    taking(shown, now(shown, "cli-tool", "idle"))
    assert set(on.lanes()["waiting"]) == {"nightly", "api-server", "cli-tool"}


def test_a_heading_says_its_number_and_what_it_counts(shown, on):
    waiting = on.heading("waiting").casefold()
    assert "waiting for you" in waiting and "3" in waiting and "2 need you" in waiting and "1 your turn" in waiting
    going = on.heading("open").casefold()
    assert "open now" in going and "4" in going and "working" in going  # what they do
    left = on.heading("continue").casefold()
    assert "to continue" in left and "4" in left and any(name in left for name in ("ml-experiments", "pcb-router"))


def test_done_is_folded_until_a_click_opens_it_and_its_heading_folds_it_again(shown, on):
    on.click_folded()
    assert not on.folded("done") and set(on.lanes()["done"]) == {"web-app", "docs", "mobile"}
    taking(shown)  # a reading leaves it open
    assert not on.folded("done") and "done" in on.heading("done").casefold()
    on.click_heading("done")
    assert on.folded("done") and on.lanes()["done"] == [] and shown.card is None  # it narrows nothing
    on.go("web-app")  # one asked for by name: opened for it
    assert on.pick == "web-app" and not on.folded("done")


# --- what a card says ---------------------------------------------------------------------------------


def test_a_card_says_every_fact_of_its_session(shown, on):
    snap = shown.snap
    on.click_folded()
    for sid, state in {**OPEN, **CLOSED}.items():
        said, session = on.says(sid), snap.sessions[sid]
        assert state in said, (sid, said)
        assert session.title in said and session.project in said and session.effort in said, (sid, said)
        assert any(word in said for word in session.model.split("-")[1:2]), (sid, said)  # 'opus'
        ages = {VM.ago(session.last_active), VM.ago(session.last_active + timedelta(minutes=1))}
        assert any(age in said for age in ages), (sid, said)
    for sid in OPEN:  # how full its context is, in a number
        share = VM.context_share(snap.sessions[sid], None)
        assert share and f"{share:.0%}" in on.says(sid), sid
    views = {view.id: view for view in snap.view.sessions}
    assert all(views[sid].folder in on.says(sid) for sid in {**OPEN, **CLOSED})  # where it is on the disk
    dirty = [sid for sid in on.board.cards if sid in views and (views[sid].git or {}).get("changed")]
    ahead = [sid for sid in on.board.cards if sid in views and (views[sid].git or {}).get("ahead")]
    assert dirty and all("±" in on.says(sid) for sid in dirty) and all("↑" in on.says(sid) for sid in ahead)


def test_a_teams_card_says_its_goal_and_each_member(shown, on):
    said, state = on.says(SHOP), shown.snap.team_states["shop"]
    assert "shop" in said and state.team.goal.split("\n")[0][:18] in said and "4 of 4 open" in said
    for sid, doing in MEMBERS.items():
        name = sid.split("-")[1]
        assert f"{name}: {doing}" in said, (name, said)
    assert "★ lead" in said


def test_a_card_that_is_set_to_go_on_or_to_be_handed_over_says_so(shown, on):
    at = datetime.now().replace(second=0, microsecond=0) + timedelta(hours=2)
    taking(shown, armed={"ml": at}, queued={"cli-tool": "transcript"})
    assert f"{at:%H:%M}" in on.says("ml") and "hand over" in on.says("cli-tool")


# --- the pointer --------------------------------------------------------------------------------------


def test_a_click_only_picks_and_a_double_click_opens_or_goes_to_its_tab(qapp, shown, on, monkeypatch):  # noqa: F811
    asked = recorded(monkeypatch)
    on.click("data")
    settled(qapp, shown)
    assert on.pick == "data" == shown.drawer.key and on.board.hasFocus() and asked == {"opened": [], "focused": []}
    on.double_click("pcb-router")
    settled(qapp, shown)
    assert [one.session_id for opened in asked["opened"] for one in opened] == ["pcb-router"]
    on.double_click("cli-tool")
    settled(qapp, shown)
    assert asked["focused"] == ["Add --json output to the list command"] and len(asked["opened"]) == 1


def test_a_team_double_clicked_is_shown_among_the_teams_and_a_closed_one_started(shown, on, monkeypatch):
    canvas, started = shown.workspace_mode == "canvas", []
    monkeypatch.setattr(shown.front, "start_team", lambda team, members: started.append(team.name))
    with_site(shown)
    taking(shown)
    on.go(SITE)
    on.double_click(SITE)
    assert started == ["site"] * canvas
    on.shown.set_view("board")
    on.double_click(SHOP)
    assert shown.teams.space.focused == "shop" and started == ["site"] * canvas


def test_enter_twice_opens_a_closed_team_from_the_board_too(shown, on, monkeypatch):
    opened = []
    monkeypatch.setattr(shown.front, "open_team", lambda team, launches: opened.append((team.name, len(launches))))
    with_site(shown)
    taking(shown)
    on.go(SITE)
    press(shown, "Enter")
    assert opened == [] and shown.bit_line.text().startswith("Enter again opens the 2 of site.")
    press(shown, "Enter")
    assert opened == [("site", 2)]


@pytest.fixture
def in_space(shown, monkeypatch):
    """Space with the closed team "site" picked; what opens."""
    opened = []
    shown.apply_workspace("canvas", save=False)
    monkeypatch.setattr(shown.front, "open_team", lambda team, launches: opened.append((team.name, len(launches))))
    with_site(shown)
    taking(shown)
    shown.show_teams()
    shown.pick_team("site")
    assert shown.in_canvas_space() and shown.picked_team() == "site"
    return opened


def test_enter_twice_opens_a_closed_team_in_space_too_and_the_first_says_so(shown, in_space):
    press(shown, "Enter")
    assert in_space == [] and shown.bit_line.text().startswith("Enter again opens the 2 of site.") and shown.in_canvas_space()
    press(shown, "Enter")
    assert in_space == [("site", 2)]
    press(shown, "Enter")
    assert len(in_space) == 1  # a first one again


def test_in_space_the_first_enter_says_what_a_cold_team_costs(shown, in_space, monkeypatch):
    monkeypatch.setattr(actions, "cold", lambda *_: actions.Cold(2, 340_000, 280_000, datetime.now()))
    press(shown, "Enter")
    assert "writes 340k of conversation again" in shown.bit_line.text() and in_space == []
    press(shown, "Enter")
    assert in_space == [("site", 2)]


@pytest.mark.parametrize("between", ["f", "click"])
def test_in_space_another_key_or_a_click_takes_the_first_enter_back(shown, in_space, between):
    press(shown, "Enter")
    if between == "click":
        QTest.mouseClick(shown.teams.space, Qt.MouseButton.LeftButton, pos=QPoint(4, 4))
    else:
        press(shown, between)
    shown.pick_team("site")
    press(shown, "Enter")
    assert in_space == []


# --- the keys -----------------------------------------------------------------------------------------


def test_the_arrows_reach_every_card_from_any_and_home_and_end_go_far(shown, on):
    on.click_folded()
    every = {key for cards in on.lanes().values() for key in cards}
    assert len(every) == 11
    ways = {}
    for key in every:
        there = set()
        for arrow in (K.Key_Up, K.Key_Down, K.Key_Left, K.Key_Right, K.Key_Home, K.Key_End):
            on.go(key)
            on.board.setFocus()
            there.add(on.key(arrow))
            assert shown.drawer.key == on.pick and on.in_sight(on.pick), (key, arrow)
        ways[key] = there
    for start in every:
        seen, to_see = {start}, [start]
        while to_see:
            to_see += (new := ways[to_see.pop()] - seen)
            seen |= new
        assert seen == every, start
    lane = on.lanes()["continue"]
    on.go(lane[1])
    assert on.key(K.Key_Home) == lane[0] == on.key(K.Key_Up)  # it stops at either end
    assert on.key(K.Key_End) == lane[-1] == on.key(K.Key_Down)
    assert on.key(K.Key_Up) == lane[-2]


def test_a_low_window_scrolls_to_the_pick(shown, on):
    shown.resize(1660, 520)
    a_busy_day(shown)
    cards = on.lanes()["continue"]
    assert len(cards) > 20 and not on.in_sight(cards[-1])
    on.go(cards[0])
    on.board.setFocus()
    for card in cards[1:15]:
        assert on.key(K.Key_Down) == card and on.in_sight(card), card
    assert on.key(K.Key_End) == cards[-1] and on.in_sight(cards[-1])


def test_a_long_day_has_every_session_on_one_card(shown, on):
    names = a_busy_day(shown)
    on.click_folded()
    cards = [key for keys in on.lanes().values() for key in keys]
    members = {s.session_id for state in shown.snap.team_states.values() for s in state.sessions.values()}
    assert len(cards) == len(set(cards)) and set(cards) == {VM.TEAM_CARD + name for name in names} | (
        shown.snap.sessions.keys() - members)
    assert sum(on.count(lane) for lane in LANES) == 156


def test_enter_opens_a_closed_one_and_goes_to_an_open_ones_tab_and_to_a_team(qapp, shown, on, monkeypatch):  # noqa: F811
    asked = recorded(monkeypatch)
    on.go("pcb-router")
    press(shown, "Enter")
    settled(qapp, shown)
    assert [one.session_id for opened in asked["opened"] for one in opened] == ["pcb-router"]
    on.go("cli-tool")
    press(shown, "Enter")
    settled(qapp, shown)
    assert asked["focused"] == ["Add --json output to the list command"]
    on.go(SHOP)
    press(shown, "Enter")
    assert shown.teams.space.focused == "shop" and shown.teams.space.hasFocus()


def test_m_changes_how_the_picked_card_opens(qapp, shown, on, monkeypatch):  # noqa: F811
    asked = recorded(monkeypatch)
    on.go("web-app")
    press(shown, "m")
    mode = shown.opener.mode(shown.snap.sessions["web-app"])
    assert mode is not Mode.RESUME
    press(shown, "Enter")
    settled(qapp, shown)
    assert [one.mode for opened in asked["opened"] for one in opened] == [mode]


def test_e_shows_the_picked_card_in_the_preview_and_shift_e_says_where_teams_unfold(shown, on):
    on.go("pcb-router")
    press(shown, "e")
    assert shown.drawer.isVisible() and shown.drawer.key == "pcb-router"
    if shown.workspace_mode == "canvas":
        assert shown.canvas.preview_open
    press(shown, "E")
    assert "Table" in shown.bit_line.text() and SHOP in on.lanes()["waiting"]


def test_j_picks_the_next_one_that_needs_you(qapp, shown, on, monkeypatch):  # noqa: F811
    asked, picks = recorded(monkeypatch), set()
    for _ in range(2):
        press(shown, "j")
        settled(qapp, shown)
        picks.add(on.pick)
    assert picks == {"nightly", SHOP} and len(asked["focused"]) == 2


@pytest.mark.parametrize("key, did", [("s", "summary"), ("p", "prompt"), ("h", "hand over"), ("r", "rename")])
@pytest.mark.parametrize("sid", ["cli-tool", "web-app"])
def test_the_other_keys_are_for_the_picked_card(shown, on, monkeypatch, key, did, sid):
    done = []
    monkeypatch.setattr(shown, "_summarize_session", lambda session: done.append(("summary", session.session_id)))
    monkeypatch.setattr(shown.engine, "handover", lambda session, *_, **__: done.append(("hand over", session.session_id)))
    action = shown.actions_by_key[key]
    if did in ("prompt", "rename"):  # both open a box about the pick
        action.triggered.disconnect()
        action.triggered.connect(lambda *_: done.append((did, shown.picked_now())))
    on.go(sid)
    press(shown, key)
    assert done == [(did, sid)]


# --- narrowing and finding ----------------------------------------------------------------------------


@pytest.mark.parametrize("lane", ["open", "waiting", "continue"])
@pytest.mark.parametrize("by", ["key", "heading"])
def test_a_number_or_a_heading_narrows_to_what_it_counts_and_the_same_again_shows_all(shown, on, lane, by):
    every = on.lanes()

    def ask() -> None:
        press(shown, NUMBER[lane]) if by == "key" else on.click_heading(lane)

    assert not on.lit(lane) and f"or {NUMBER[lane]}" in on.heading(lane)  # it says the key
    ask()
    wanted = {"open": {"nightly", "api-server", SHOP, "cli-tool"}, "waiting": {"nightly", "api-server", SHOP},
              "continue": set(TO_CONTINUE)}[lane]
    assert {key for cards in on.lanes().values() for key in cards} == wanted
    assert on.lit(lane) and shown.card == lane and f"{NUMBER[lane]} shows all" in shown.pills.text()
    ask()
    assert on.lanes() == every and not on.lit(lane) and shown.pills.text() == ""


def test_a_project_and_words_narrow_it_and_esc_lets_go(qapp, shown, on):  # noqa: F811
    every = on.lanes()
    click_project(qapp, shown, next(row.key for row in shown.rail.projects.rows if row.name == "shop"))
    assert {key for cards in on.lanes().values() for key in cards} == {SHOP}
    press(shown, "Esc")
    assert on.lanes() == every
    press(shown, "/")
    QTest.keyClicks(focused(), "bucket")  # in no title: only in what was answered
    wait(qapp, lambda: {key for cards in on.lanes().values() for key in cards} == {"api-server"})
    press(shown, "Enter")
    assert on.board.hasFocus() and on.pick == "api-server"
    press(shown, "Esc")
    assert on.lanes() == every and shown.isVisible()


def test_a_narrowing_to_nothing_says_so_and_leaves_the_board(shown, on):
    shown.set_project(next(row.key for row in shown.rail.projects.rows if row.name == "cli-tool"))
    on.click_heading("continue")
    assert on.lanes()["open"] == ["cli-tool"] and shown.card is None
    assert shown.bit_line.text() == "Nothing for TO CONTINUE right now."


# --- ticks, pins, hiding ------------------------------------------------------------------------------


def test_space_ticks_a_closed_one_and_goes_on_down_and_enter_opens_the_ticked(qapp, shown, on, monkeypatch):  # noqa: F811
    asked = recorded(monkeypatch)
    lane = on.lanes()["continue"]
    on.go(lane[0])
    press(shown, "Space")
    assert on.tick(lane[0]) == "✓" and on.pick == lane[1] and "1 ticked" in shown.pills.text()
    press(shown, "Space")
    on.go("cli-tool")
    press(shown, "Space")  # open in a tab: nothing to tick
    assert shown.selected == set(lane[:2]) and on.tick("cli-tool") == ""
    taking(shown)
    assert on.tick(lane[0]) == on.tick(lane[1]) == "✓"
    press(shown, "Enter")
    settled(qapp, shown)
    assert {one.session_id for opened in asked["opened"] for one in opened} == set(lane[:2]) and not shown.selected


def test_a_closed_team_is_ticked_as_one_and_says_when_only_some_are(shown, on):
    with_site(shown)
    taking(shown)
    on.go(SITE)
    press(shown, "Space")
    assert shown.selected == {"docs", "mobile"} and on.tick(SITE) == "✓"
    shown.flip({"docs"})
    assert on.tick(SITE) == "–"
    on.go(SHOP)
    press(shown, "Space")  # one at work has none
    assert shown.selected == {"mobile"} and on.tick(SHOP) == ""


def test_a_ticks_every_closed_one_shown_then_none(shown, on):
    press(shown, "3")
    on.go("data")
    press(shown, "a")
    assert shown.selected == set(TO_CONTINUE) and all(on.tick(sid) == "✓" for sid in TO_CONTINUE)
    press(shown, "a")
    assert not shown.selected and not any(on.tick(sid) for sid in TO_CONTINUE)


def test_f_puts_a_card_first_with_a_star_and_x_takes_it_away_till_shift_x(shown, on):
    on.go("data")
    press(shown, "f")
    assert on.lanes()["continue"][0] == "data" and on.starred("data") and on.pick == "data"
    press(shown, "f")
    assert on.lanes()["continue"] == TO_CONTINUE and not on.starred("data")
    press(shown, "x")
    assert saved_marks()["hidden"] == ["data"] and "data" not in on.lanes()["continue"]
    assert on.pick in on.lanes()["continue"]  # the one in its place
    press(shown, "X")
    assert "data" in on.lanes()["continue"] and "hidden" in on.says("data")


# --- a reading ----------------------------------------------------------------------------------------


def test_the_pick_stays_with_its_card_wherever_a_reading_puts_it(shown, on):
    on.go("cli-tool")
    for state, lane in (("blocked", "waiting"), ("busy", "open")):
        taking(shown, now(shown, "cli-tool", state))
        assert "cli-tool" in on.lanes()[lane] and on.pick == "cli-tool" == shown.drawer.key
    taking(shown, dataclasses.replace(shown.snap.sessions["cli-tool"], exit=Exit.CLEAN, status=Status.CUT_OFF, live_state=""))
    assert "cli-tool" in on.lanes()["continue"] and on.pick == "cli-tool"


def test_another_clis_session_is_a_card_like_any(qapp, shown, on, monkeypatch):  # noqa: F811
    snap = shown.snap
    codex = dataclasses.replace(snap.sessions["pcb-router"], cli="codex", model="gpt-5.5-codex")
    agy = dataclasses.replace(snap.sessions["cli-tool"], cli="agy", model="gemini-4-neon-high")
    taking(shown, codex, agy, dataclasses.replace(snap.sessions[UI], cli="agy"))
    assert "pcb-router" in on.lanes()["continue"] and "cli-tool" in on.lanes()["open"]
    asked = recorded(monkeypatch)
    on.double_click("pcb-router")
    settled(qapp, shown)
    assert [one.session_id for opened in asked["opened"] for one in opened] == ["pcb-router"]
    on.double_click("cli-tool")
    settled(qapp, shown)
    assert len(asked["focused"]) == 1


def test_with_no_motion_two_looks_at_the_board_are_the_same(shown, on, monkeypatch):
    monkeypatch.setattr(teamgraph, "motion", lambda: "off")
    shown.motion_changed()
    taking(shown, now(shown, "cli-tool", "idle"))
    first = on.board.grab().toImage()
    for _ in range(3):
        shown.tick()
        QTest.qWait(40)
    assert on.board.grab().toImage() == first


def test_bit_has_a_place_at_every_card_in_sight(shown, on):
    for key in ("nightly", SHOP, "cli-tool", "ml"):
        _, _ = on.spot(key)
        lane, edge = on.board.place_of(key), on.board.edge_of(key)
        assert lane is not None and lane.width() > 40 and edge is not None and on.board.picture_of(key) is not None, key
    assert on.board.card_of(LEAD) == on.board.card_of(API) == SHOP and on.board.tops() is not None
