"""What the window's List can do, whatever it looks like: the facts it says of a session, ticks, folding a team,
narrowing, finding, the keys, the order by state, the row menu; through the real window over the demo's sessions,
in both of its layouts (the canvas and the classic panels).

Only Listed knows which widget draws the list: with another one, that class is written again and the tests stay as
they are. Their colours, fonts and motion are test_desktop_table's. Skipped without the desktop extra."""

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

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QWidget
from test_desktop_main import (
    menu_items,
    menu_key,
    press,
    qapp,  # noqa: F401  (a fixture)
    read,
    recorded,
    right_click,
    saved_marks,
    settled,
    wait,
    window,  # noqa: F401  (a fixture)
    world,  # noqa: F401  (a fixture)
)

from tabmancer import actions, rowwords, teams
from tabmancer import viewmodel as VM
from tabmancer.desktop import listdraw
from tabmancer.desktop.table import COLUMN, KEY, PARTS, drawer_key
from tabmancer.lasthour import NEEDS, Away, Hour, Missed
from tabmancer.launch import Mode
from tabmancer.sessions import Exit, Status

SHOP = VM.TEAM_CARD + "shop"
SITE = VM.TEAM_CARD + "site"  # a closed team (with_site)
LEAD, API, UI, TESTS = (f"shop-{name}-id" for name in ("lead", "api", "ui", "tests"))
# The demo's lone sessions, by id, and the word for each one's state: written here, not asked of the code.
OPEN = {"nightly": "needs you", "api-server": "waiting for you", "cli-tool": "working"}
CLOSED = {"ml": "limit", "wiki": "limit", "web-app": "done", "pcb-router": "cut off", "data": "unanswered",
          "docs": "stopped", "mobile": "done"}
MEMBERS = {LEAD: "working", TESTS: "needs you", API: "working", UI: "waiting for team"}
TO_CONTINUE = ["ml", "wiki", "pcb-router", "data"]  # closed in the middle of something, the newest first
SHORTEST_TITLE = 18  # letters of a title that are always there


class Listed:
    """The list as someone at the window has it: what its rows say and what a pointer does on them. Rows go by the
    drawer's words: a session's id, or a team's card (VM.TEAM_CARD + its name)."""

    def __init__(self, shown) -> None:
        self.shown, self.table = shown, shown.table

    def rows(self) -> list[str]:
        """The rows one can pick, from the top."""
        return [drawer_key(key) for key in self.table.keys if not key.startswith(rowwords.HEADING)]

    def groups(self) -> list[tuple[str, list[str]]]:
        """The headings' words, each with the rows under it."""
        out: list[tuple[str, list[str]]] = []
        for at, key in enumerate(self.table.keys):
            if key.startswith(rowwords.HEADING):
                out.append((self.words(at, "project"), []))
            else:
                out[-1][1].append(drawer_key(key))
        return out

    def words(self, at: int, column: str) -> str:
        return "".join(words for words, _style in self.table.grid.item(at, COLUMN[column]).data(PARTS) or [])

    def at(self, key: str) -> int:
        return [drawer_key(k) for k in self.table.keys].index(key)

    def said(self, key: str) -> dict[str, str]:
        return {column: self.words(self.at(key), column) for column in COLUMN}

    def box(self, key: str) -> str:
        """'x' ticked, '-' some of a team's, ' ' not, '' where there is nothing to tick."""
        words = self.said(key)["sel"]
        return words[1:-1] if words.startswith("[") else ""

    @property
    def pick(self) -> str:
        return drawer_key(self.table.pick or "")

    def go(self, key: str) -> None:
        """The pick put on a row, without a key or the pointer."""
        assert self.table.show_key(key), key
        QApplication.processEvents()

    def spot(self, key: str, column: str = "title") -> QPoint:
        index = self.table.grid.index(self.at(key), COLUMN[column])
        self.table.scrollTo(index)
        rect = self.table.visualRect(index)
        assert drawer_key(self.table.indexAt(rect.center()).data(KEY)) == key  # the pointer is on that row
        return rect.center()

    def click(self, key: str, column: str = "title") -> None:
        QTest.mouseClick(self.table.viewport(), Qt.MouseButton.LeftButton, pos=self.spot(key, column))
        QApplication.processEvents()

    def double_click(self, key: str) -> None:
        """As a mouse does it: down, up, the second one down, up."""
        spot, pane = self.spot(key), self.table.viewport()
        QTest.mouseClick(pane, Qt.MouseButton.LeftButton, pos=spot)
        for kind in (QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseButtonRelease):
            down = Qt.MouseButton.NoButton if kind is QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
            QApplication.sendEvent(pane, QMouseEvent(kind, QPointF(spot), QPointF(pane.mapToGlobal(spot)),
                                                     Qt.MouseButton.LeftButton, down,
                                                     Qt.KeyboardModifier.NoModifier))
        QApplication.processEvents()

    def menu(self, key: str) -> list[tuple[str, bool, str]]:
        right_click(self.table.viewport(), self.spot(key))
        return menu_items(self.shown)

    def has_keys(self) -> bool:
        return self.table.hasFocus()

    def refresh(self) -> None:
        """The list told of the same reading again."""
        self.table.set(self.shown.snap, self.shown.shown(), self.shown.selected)

    def paint(self) -> None:
        """All of it that is in sight, drawn once."""
        assert not self.table.viewport().grab().isNull()

    def in_sight(self, key: str) -> bool:
        """The row between the list's edges, all of its last words too."""
        last, table = len(COLUMN) - 1, self.table
        index = table.grid.index(self.at(key), last)
        rect = table.visualRect(index)
        words = "".join(part for part, _ in index.data(PARTS) or [])
        rect.setWidth(int(listdraw.wide(words, listdraw.MONO)))
        return table.viewport().rect().contains(rect)


def focused() -> QWidget:
    """What has the keys."""
    has = QApplication.focusWidget()
    assert has is not None
    return has


@pytest.fixture(params=["canvas", "classic"])
def shown(request, qapp, window):  # noqa: F811
    """The window on its List, read once, the keys on it."""
    opened = window(width=1660, view=None, workspace=request.param)
    read(qapp, opened)
    if request.param == "canvas":
        assert opened.in_canvas_space()
        press(opened, "v")  # Space to List
    assert not opened.in_canvas_space() and opened.view == "table"
    return opened


@pytest.fixture
def listed(shown):
    return Listed(shown)


def taking(shown, *changed, **more) -> None:
    """A reading like the last one with these sessions as they are now (more: the reading's other fields)."""
    snap = shown.snap
    sessions = {**snap.sessions, **{s.session_id: s for s in changed}}
    shown.take(shown.store, dataclasses.replace(snap, sessions=sessions, **more), False, "")
    QApplication.processEvents()


def now(shown, sid: str, live: str):
    """This open session, doing that."""
    return dataclasses.replace(shown.snap.sessions[sid], live_state=live)


def with_site(shown) -> None:
    """A second team, "site", with nobody open: docs leads it, mobile is its pages."""
    snap = shown.snap
    docs, mobile = snap.sessions["docs"], snap.sessions["mobile"]
    site = teams.new_team("site", docs.cwd, "A new site", teams.parse_members("pages: the pages"))
    state = teams.TeamState(site, {"lead": docs, "pages": mobile}, [])
    taking(shown, team_states={**snap.team_states, "site": state})


def a_busy_day(shown) -> list[str]:
    """156 sessions: five teams at work (13, 6, 5, 4 and 3), five alone, 120 earlier ones; the teams' names."""
    snap = shown.snap
    sessions, states = {}, {}
    doing = ("busy", "idle", "busy", "blocked", "busy", "shell")
    for name, many in (("atlas", 13), ("shop", 6), ("billing", 5), ("search", 4), ("launch", 3)):
        team = teams.new_team(name, f"C:/work/{name}", f"What {name} is for",
                              teams.parse_members("; ".join(f"part-{n}: its part {n}" for n in range(1, many))))
        members = {}
        for n, member in enumerate(team.members):
            one = dataclasses.replace(snap.sessions[API], session_id=f"{name}-{n}", title=f"{name}-{member.name}",
                                      cwd=team.cwd, live_state=doing[n % len(doing)])
            members[member.name] = sessions[one.session_id] = one
        states[name] = teams.TeamState(team, members, [])
    for n in range(5):
        sessions[f"alone-{n}"] = dataclasses.replace(snap.sessions["cli-tool"], session_id=f"alone-{n}",
                                                     cwd=f"C:/work/alone-{n}", live_state=doing[n])
    for n in range(120):
        was = snap.sessions[list(CLOSED)[n % len(CLOSED)]]
        sessions[f"earlier-{n}"] = dataclasses.replace(was, session_id=f"earlier-{n}", title=f"{n}: {was.title}",
                                                       last_active=was.last_active - timedelta(hours=n))
    shown.take(shown.store, dataclasses.replace(snap, sessions=sessions, team_states=states), False, "")
    QApplication.processEvents()
    return list(states)


# --- what a row says ----------------------------------------------------------------------------------


def test_a_row_says_every_fact_of_its_session(shown, listed):
    press(shown, "E")  # the members' rows too
    snap = shown.snap
    states = {**OPEN, **CLOSED, **MEMBERS}
    assert set(listed.rows()) == {*states, SHOP}
    for sid, state in states.items():
        said, session = listed.said(sid), snap.sessions[sid]
        assert state in said["status"], sid
        model, _, effort = said["model"].partition("·")
        assert model.split()[0] in session.model and effort == session.effort != "", sid
        ages = {VM.ago(session.last_active), VM.ago(session.last_active + timedelta(minutes=1))}
        assert said["active"] in ages, sid  # read a moment ago: a minute may have passed since
        if sid in MEMBERS:  # its name, and the last that was said to or by it
            assert said["project"].split()[-1] == sid.split("-")[1], sid
            assert said["title"][0] in "→←" and len(said["title"]) >= SHORTEST_TITLE, sid
            continue
        title = said["title"].removesuffix("…")
        assert said["project"] == session.project and session.title.startswith(title), sid
        assert len(title) >= min(SHORTEST_TITLE, len(session.title)) - 1, sid
    for sid in (*OPEN, *MEMBERS):  # how full its context is, in a number
        team = snap.team_states["shop"].team if sid in MEMBERS else None
        share = VM.context_share(snap.sessions[sid], teams.cap_of(sid, team))
        assert share and f"{share:.0%}" in listed.said(sid)["exit"], sid
    assert "bg" in listed.said("nightly")["status"]  # in the background, not in a tab


def test_a_closed_one_says_how_it_opens_and_m_changes_it(shown, listed):
    assert {sid for sid in CLOSED if "auto" in listed.said(sid)["mode"]} == set(TO_CONTINUE)
    assert not any(listed.said(sid)["mode"] for sid in OPEN)
    listed.go("web-app")
    seen = []
    for _ in range(4):
        press(shown, "m")
        seen.append((shown.opener.mode(shown.snap.sessions["web-app"]), listed.said("web-app")["mode"]))
    assert {mode for mode, _ in seen} == {Mode.RESUME, Mode.AUTO, Mode.FORK, Mode.NEW}
    assert len({words for _, words in seen}) == 4  # each its own word
    assert "fork" in dict(seen)[Mode.FORK] and "new" in dict(seen)[Mode.NEW] and "auto" in dict(seen)[Mode.AUTO]


def test_how_a_closed_ones_process_ended_and_another_clis_name_are_in_the_context_column(shown, listed):
    snap = shown.snap
    killed = next(end for end in Exit if end not in (Exit.RUNNING, Exit.CLEAN))
    taking(shown, dataclasses.replace(snap.sessions["web-app"], exit=killed),
           dataclasses.replace(snap.sessions["docs"], cli="codex"), dataclasses.replace(snap.sessions["mobile"], cli="agy"))
    assert listed.said("web-app")["exit"] == killed.value
    assert "Codex" in listed.said("docs")["exit"] and "Antigravity" in listed.said("mobile")["exit"]


def test_the_groups_say_how_many_are_in_each_and_pinned_ones_have_their_own(shown, listed):
    (first, going), (last, earlier) = listed.groups()
    assert "OPEN NOW" in first and "7" in first and set(going) == {*OPEN, SHOP}  # the members counted, not the team
    assert "EARLIER" in last and "7" in last and earlier == list(CLOSED)  # the newest first
    listed.go("docs")
    press(shown, "f")
    names, rows = zip(*listed.groups(), strict=True)
    assert "PINNED" in names[1] and "1" in names[1] and rows[1] == ["docs"] and "docs" not in rows[2]
    assert "★" in listed.said("docs")["title"] and listed.pick == "docs"
    press(shown, "f")  # again: back in its place
    assert [rows for _, rows in listed.groups()][-1] == list(CLOSED)


def test_a_small_window_cuts_the_titles_and_the_classic_one_leaves_the_model_out(qapp, shown, listed):  # noqa: F811
    canvas = shown.workspace_mode == "canvas"
    shown.resize(1130, 680)
    QApplication.processEvents()
    for sid, state in {**OPEN, **CLOSED}.items():
        said, session = listed.said(sid), shown.snap.sessions[sid]
        title = said["title"].removesuffix("…")
        assert said["project"] == session.project and state in said["status"] and said["active"], sid
        assert session.title.startswith(title) and len(title) >= SHORTEST_TITLE - 1, sid
        assert bool(said["model"]) == canvas, sid
        listed.spot(sid)  # scrolled to
        assert listed.in_sight(sid) or not canvas, sid  # (the classic one cuts Open as here: not held)


# --- the order ----------------------------------------------------------------------------------------


def test_what_needs_you_is_first_and_a_row_moves_when_its_state_does(shown, listed):
    def going() -> list[str]:
        return listed.groups()[0][1]

    assert going() == ["nightly", SHOP, "api-server", "cli-tool"]  # needs you, waits for you, works
    listed.go("cli-tool")
    taking(shown, now(shown, "cli-tool", "idle"))  # done: it waits for you now
    assert going() == ["nightly", SHOP, "api-server", "cli-tool"]
    taking(shown, now(shown, "cli-tool", "blocked"), now(shown, "nightly", "busy"))  # it asks; the other one works
    assert going() == ["cli-tool", SHOP, "api-server", "nightly"]
    assert listed.pick == "cli-tool" == shown.drawer.key  # the pick went up with its row
    taking(shown, dataclasses.replace(shown.snap.sessions["cli-tool"], exit=Exit.CLEAN, status=Status.DONE,
                                      live_state=""))
    assert going() == [SHOP, "api-server", "nightly"] and listed.groups()[1][1].count("cli-tool") == 1
    assert listed.pick == "cli-tool"  # closed: among the earlier ones, still picked


def test_a_team_is_one_block_at_its_most_urgent_members_place(shown, listed):
    assert "needs you" in listed.said(SHOP)["status"]  # tests asks: the team's row says it without being unfolded
    press(shown, "E")
    rows = listed.rows()
    at = rows.index(SHOP)
    assert rows[at + 1:at + 5] == [LEAD, TESTS, API, UI]  # the lead, then who needs you
    taking(shown, now(shown, TESTS, "busy"))  # answered: nobody in the team wants you
    rows = listed.rows()
    at = rows.index(SHOP)
    assert rows[:at] == ["nightly", "api-server", "cli-tool"] and rows[at + 1] == LEAD  # down among those at work
    assert set(rows[at + 1:at + 5]) == set(MEMBERS) and "needs you" not in listed.said(SHOP)["status"]


def test_a_teams_row_says_who_is_in_it_and_its_messages(shown, listed):
    said = listed.said(SHOP)
    assert "shop" in said["project"] and all(name in said["title"] for name in ("lead", "api", "ui", "tests"))
    assert said["exit"] and said["active"]  # its tokens, and when it last spoke
    listed.go(SHOP)
    press(shown, "e")
    said = listed.said(SHOP)
    assert "6 messages" in said["title"] and "4" in said["title"]  # unfolded: how much was said, how many are open


# --- folding ------------------------------------------------------------------------------------------


def test_a_team_unfolds_by_its_key_its_arrow_and_a_double_click(shown, listed):
    folded = listed.rows()
    assert SHOP in folded and not set(MEMBERS) & set(folded)
    listed.go(SHOP)
    for turn in (lambda: press(shown, "e"), lambda: listed.click(SHOP, "sel"), lambda: listed.double_click(SHOP)):
        turn()
        assert set(MEMBERS) <= set(listed.rows()) and listed.pick == SHOP and not shown.in_canvas_space()
        turn()
        assert listed.rows() == folded and listed.pick == SHOP
    listed.go(API)  # one asked for by name: its team opens
    assert listed.pick == API and set(MEMBERS) <= set(listed.rows())
    taking(shown)  # read again: it stays open, the pick where it was
    assert listed.pick == API
    press(shown, "E")  # every team folded: the pick on its team
    assert listed.rows() == folded and listed.pick == SHOP


# --- narrowing ----------------------------------------------------------------------------------------


def test_1_2_3_narrow_the_list_and_the_same_again_shows_all(shown, listed):
    every = listed.rows()
    for key, wanted in (("1", ["nightly", SHOP, "api-server", "cli-tool"]), ("2", ["nightly", SHOP, "api-server"]),
                        ("3", TO_CONTINUE)):
        press(shown, key)
        assert listed.rows() == wanted, key
        assert f"{key} shows all" in shown.pills.text()
        press(shown, key)
        assert listed.rows() == every and shown.pills.text() == "", key
    press(shown, "1")
    press(shown, "3")  # from one to the other, not to all
    assert listed.rows() == TO_CONTINUE
    press(shown, "Esc")
    assert listed.rows() == every and shown.isVisible()


def test_2_shows_of_a_team_only_who_wants_you(shown, listed):
    press(shown, "E")
    press(shown, "2")
    assert listed.rows() == ["nightly", SHOP, TESTS, "api-server"]


def test_a_narrowing_to_nothing_says_so_and_leaves_the_list(shown, listed):
    shown.set_project(next(row.key for row in shown.rail.projects.rows if row.name == "cli-tool"))
    assert listed.rows() == ["cli-tool"]
    press(shown, "3")
    assert listed.rows() == ["cli-tool"] and shown.card is None
    assert shown.bit_line.text() == "Nothing for TO CONTINUE right now."
    press(shown, "Esc")
    assert len(listed.rows()) > 1


def test_slash_finds_as_you_type_and_enter_gives_the_keys_back_to_the_list(qapp, shown, listed):  # noqa: F811
    every = listed.rows()
    press(shown, "/")
    box = focused()
    assert isinstance(box, QLineEdit)
    QTest.keyClicks(box, "fix")  # f, x: letters here, not the keys that pin and hide
    assert listed.rows() == ["web-app"] and saved_marks()["pinned"] == saved_marks()["hidden"] == []
    press(shown, "Enter")
    assert listed.has_keys() and listed.rows() == ["web-app"] and listed.pick == "web-app"
    press(shown, "/")
    assert focused() is box
    box.selectAll()
    QTest.keyClicks(box, "bucket")  # in no title: only in what was answered
    wait(qapp, lambda: listed.rows() == ["api-server"])
    press(shown, "Esc")
    assert listed.rows() == every and listed.has_keys() and shown.isVisible()


def test_what_is_found_in_a_folded_team_shows_the_team_with_that_member(shown, listed):
    press(shown, "E")
    press(shown, "/")
    QTest.keyClicks(focused(), "shop-tests")
    assert listed.rows() == [SHOP, TESTS]


# --- the keys -----------------------------------------------------------------------------------------


def test_the_arrows_go_over_every_row_and_stop_at_the_ends(shown, listed):
    press(shown, "E")
    rows = listed.rows()
    assert listed.pick == rows[0] and listed.has_keys()  # from the start, without a click
    for key, way in ((Qt.Key.Key_Down, rows), (Qt.Key.Key_Up, rows[::-1])):
        seen = [listed.pick]
        for _ in rows[1:]:
            QTest.keyClick(focused(), key)
            seen.append(listed.pick)
            assert shown.drawer.key == listed.pick and listed.in_sight(listed.pick)
        assert seen == way
        QTest.keyClick(focused(), key)
        assert listed.pick == way[-1]


def test_a_low_window_scrolls_to_the_pick_and_a_reading_leaves_it_in_sight(shown, listed):
    shown.resize(1660, 520)
    press(shown, "E")
    QApplication.processEvents()
    rows = listed.rows()
    assert not listed.in_sight(rows[-1])  # there is something to scroll to
    for _ in rows[1:]:
        QTest.keyClick(focused(), Qt.Key.Key_Down)
    assert listed.pick == rows[-1] and listed.in_sight(rows[-1])
    taking(shown, now(shown, "cli-tool", "blocked"))  # the rows in another order
    assert listed.pick == rows[-1] and listed.in_sight(rows[-1])


def test_a_page_at_a_time_and_to_either_end(shown, listed):
    shown.resize(1660, 620)
    a_busy_day(shown)
    rows = listed.rows()
    listed.go(rows[0])
    for page, end, way in ((Qt.Key.Key_PageDown, Qt.Key.Key_Home, 1), (Qt.Key.Key_PageUp, Qt.Key.Key_End, -1)):
        far, steps = rows[::way][-1], []
        while listed.pick != far:
            was = rows.index(listed.pick)
            QTest.keyClick(focused(), page)
            steps.append((rows.index(listed.pick) - was) * way)
            assert steps[-1] > 0 and listed.in_sight(listed.pick)  # a row each time, never a heading, never stuck
        assert max(steps) > 5 and len(steps) < len(rows) / 3
        QTest.keyClick(focused(), end)  # back where it began,
        assert listed.pick == rows[::way][0] and listed.in_sight(listed.pick)
        QTest.keyClick(focused(), Qt.Key.Key_End if way == 1 else Qt.Key.Key_Home)  # and to the far end at once
        assert listed.pick == far and listed.in_sight(far)


def test_down_in_the_search_box_goes_to_the_list(shown, listed):
    press(shown, "/")
    box = focused()
    QTest.keyClicks(box, "rate")
    assert listed.rows() == ["api-server"] and not listed.has_keys()
    QTest.keyClick(box, Qt.Key.Key_Down)
    assert listed.has_keys() and shown.words == "rate" and listed.rows() == ["api-server"]


def test_a_long_day_lists_every_session_once_and_says_how_long_it_takes(shown, listed):
    """156 sessions. The times are printed to be compared, not held to a limit (pytest -rP shows them)."""
    names = a_busy_day(shown)
    assert len(shown.snap.sessions) == 156 and len(listed.rows()) == 5 + 5 + 120

    def least(act) -> float:
        """The quickest of ten, in milliseconds: what the machine does beside it left out."""
        took = []
        for _ in range(10):
            began = time.perf_counter()
            act()
            took.append((time.perf_counter() - began) * 1000)
        return min(took)

    for state in ("folded", "unfolded"):
        print(f"{shown.workspace_mode}, 156 sessions, teams {state}: refresh {least(listed.refresh):.1f} ms, "
              f"full paint {least(listed.paint):.1f} ms")
        if state == "folded":
            press(shown, "E")
    rows = listed.rows()
    assert len(rows) == len(set(rows)) == 156 + len(names)
    assert set(rows) == {*shown.snap.sessions, *(VM.TEAM_CARD + name for name in names)}
    for name in names:  # each team's members right under its row
        at = rows.index(VM.TEAM_CARD + name)
        many = len(shown.snap.team_states[name].sessions)
        assert {row.rpartition("-")[0] for row in rows[at + 1:at + 1 + many]} == {name}


def test_enter_opens_a_closed_one_and_goes_to_an_open_ones_tab(qapp, shown, listed, monkeypatch):  # noqa: F811
    asked = recorded(monkeypatch)
    listed.go("web-app")
    press(shown, "Enter")
    settled(qapp, shown)
    assert [[(one.session_id, one.mode) for one in opened] for opened in asked["opened"]] == [[("web-app", Mode.RESUME)]]
    listed.go("cli-tool")
    press(shown, "Enter")
    settled(qapp, shown)
    assert asked["focused"] == ["Add --json output to the list command"] and len(asked["opened"]) == 1
    listed.go(API)  # a member: its own tab, not its team
    press(shown, "Enter")
    settled(qapp, shown)
    assert len(asked["focused"]) == 2 and not shown.in_canvas_space()


def test_a_click_only_picks_and_a_double_click_opens(qapp, shown, listed, monkeypatch):  # noqa: F811
    asked = recorded(monkeypatch)
    listed.click("data")
    settled(qapp, shown)
    assert listed.pick == "data" == shown.drawer.key and asked == {"opened": [], "focused": []}
    listed.double_click("web-app")
    settled(qapp, shown)
    assert [one.session_id for opened in asked["opened"] for one in opened] == ["web-app"]
    listed.double_click("cli-tool")
    settled(qapp, shown)
    assert asked["focused"] == ["Add --json output to the list command"] and len(asked["opened"]) == 1


def test_enter_on_a_team_at_work_shows_it_among_the_teams(shown, listed):
    listed.go(SHOP)
    press(shown, "Enter")
    assert shown.teams.space.focused == "shop" and shown.teams.space.hasFocus()
    assert shown.in_canvas_space() == (shown.workspace_mode == "canvas")


@pytest.fixture
def closed_team(shown, listed, monkeypatch) -> list[tuple[str, int]]:
    """The closed team picked; what opens is kept here: which team, how many."""
    with_site(shown)
    opened = []
    monkeypatch.setattr(shown.front, "open_team", lambda team, launches: opened.append((team.name, len(launches))))
    listed.go(SITE)
    return opened


def test_enter_twice_on_a_closed_team_opens_all_of_it_and_the_first_says_so(shown, closed_team):
    press(shown, "Enter")
    assert closed_team == [] and shown.bit_line.text().startswith("Enter again opens the 2 of site.")
    assert shown.teams.space.hasFocus() == (shown.workspace_mode == "classic")  # there it is shown among the teams, as before
    press(shown, "Enter")
    assert closed_team == [("site", 2)]
    press(shown, "Enter")
    assert len(closed_team) == 1  # a first one again


@pytest.mark.parametrize("between", ["Down", "f", "click", "late", "shift"])
def test_another_key_a_click_or_some_seconds_take_the_first_enter_back(qapp, shown, listed, closed_team, monkeypatch, between):  # noqa: F811
    press(shown, "Enter")
    if between == "click":
        QTest.mouseClick(shown.rail, Qt.MouseButton.LeftButton, pos=QPoint(4, 4))
    elif between == "late":
        now = time.monotonic()
        monkeypatch.setattr(time, "monotonic", lambda: now + 60)
    else:
        key = {"Down": Qt.Key.Key_Down, "f": Qt.Key.Key_F, "shift": Qt.Key.Key_Shift}[between]
        QTest.keyClick(QApplication.focusWidget() or shown, key)
    listed.go(SITE)
    press(shown, "Enter")
    assert closed_team == ([("site", 2)] if between == "shift" else [])


def test_the_first_enter_says_what_a_cold_team_costs_and_the_second_does_not_ask_again(shown, closed_team, monkeypatch):
    monkeypatch.setattr(actions, "cold", lambda *_: actions.Cold(2, 340_000, 280_000, datetime.now()))
    press(shown, "Enter")
    assert "writes 340k of conversation again" in shown.bit_line.text() and "280k less" in shown.bit_line.text()
    press(shown, "Enter")
    assert closed_team == [("site", 2)]


def test_taken_back_the_first_enter_was_no_yes_to_the_cost_for_s_either(shown, listed, closed_team, monkeypatch):
    monkeypatch.setattr(actions, "cold", lambda *_: actions.Cold(2, 340_000, 280_000, datetime.now()))
    press(shown, "Enter")
    QTest.mouseClick(shown.rail, Qt.MouseButton.LeftButton, pos=QPoint(4, 4))
    listed.go(SITE)
    shown.run_key("s")
    assert closed_team == []  # it says the cost first
    shown.run_key("s")
    assert closed_team == [("site", 2)]


def test_s_after_the_first_enter_is_for_that_team_though_space_has_no_head_of_it(shown, closed_team, monkeypatch):
    monkeypatch.setattr(actions, "cold", lambda *_: None)
    press(shown, "Enter")
    assert closed_team == []
    press(shown, "s")
    assert closed_team == [("site", 2)]


def test_a_closed_teams_button_shows_it_among_the_teams_as_it_says(shown, closed_team):
    shown.run_key("Enter")
    assert closed_team == [] and shown.teams.space.focused == "site" and shown.teams.space.hasFocus()


def test_ticked_ones_open_at_once_with_a_closed_team_picked(qapp, shown, listed, closed_team, monkeypatch):  # noqa: F811
    asked = recorded(monkeypatch)
    shown.selected = {"web-app"}
    press(shown, "Enter")
    settled(qapp, shown)
    assert [one.session_id for opened in asked["opened"] for one in opened] == ["web-app"] and closed_team == []


def test_j_picks_the_next_one_that_needs_you_in_the_list(qapp, shown, listed, monkeypatch):  # noqa: F811
    asked = recorded(monkeypatch)
    picks = []
    for _ in range(2):
        press(shown, "j")
        settled(qapp, shown)
        picks.append(listed.pick)
    assert set(picks) == {"nightly", TESTS}  # a folded team's member too: its team opened for it
    assert len(asked["focused"]) == 2


def test_e_shows_the_picked_one_in_the_preview_and_the_arrows_change_it(shown, listed):
    listed.go("web-app")
    press(shown, "e")
    if shown.workspace_mode == "canvas":
        assert shown.canvas.preview_open and shown.canvas.right_hud.isVisible()
    assert shown.drawer.isVisible() and shown.drawer.key == "web-app"
    shown.shown_now().setFocus()
    QTest.keyClick(focused(), Qt.Key.Key_Down)
    assert listed.pick == "pcb-router" == shown.drawer.key


# --- ticks --------------------------------------------------------------------------------------------


def test_ticked_ones_open_together_by_space_or_the_box_and_only_closed_ones_have_one(qapp, shown, listed,  # noqa: F811
                                                                                     monkeypatch):
    asked = recorded(monkeypatch)
    press(shown, "E")
    assert {sid for sid in listed.rows() if listed.box(sid)} == set(CLOSED)
    listed.go("web-app")
    press(shown, "Space")
    assert listed.box("web-app") == "x" and listed.pick == "pcb-router"  # and on down, for the next one
    listed.click("docs", "sel")
    assert listed.box("docs") == "x" and listed.pick == "docs" and "2 ticked" in shown.pills.text()
    listed.click("mobile", "sel")
    listed.click("mobile", "sel")
    assert listed.box("mobile") == " "
    for open_one in ("cli-tool", LEAD):  # open in a tab: nothing to tick, by the key or the pointer
        listed.go(open_one)
        press(shown, "Space")
        listed.click(open_one, "sel")
    assert shown.selected == {"web-app", "docs"}
    listed.go("data")
    press(shown, "Enter")  # the ticked ones, not the picked one
    settled(qapp, shown)
    assert [{one.session_id for one in opened} for opened in asked["opened"]] == [{"web-app", "docs"}]
    assert shown.selected == set() and listed.box("web-app") == listed.box("docs") == " "


def test_ticks_stay_while_the_list_is_narrowed_or_read_again_or_shown_another_way(shown, listed):
    listed.go("web-app")
    press(shown, "Space")
    press(shown, "1")  # out of sight
    assert "web-app" not in listed.rows() and "1 ticked" in shown.pills.text()
    press(shown, "1")
    assert listed.box("web-app") == "x"
    taking(shown, now(shown, "cli-tool", "idle"))
    assert listed.box("web-app") == "x"
    shown.set_view("board")
    assert "web-app" in shown.board.ticked
    shown.set_view("table")
    assert listed.box("web-app") == "x" and shown.selected == {"web-app"}


def test_a_closed_team_is_ticked_as_one(shown, listed):
    with_site(shown)
    assert listed.box(SITE) == " " and listed.box(SHOP) == ""  # one at work has none
    listed.click(SITE, "sel")
    assert shown.selected == {"docs", "mobile"} and listed.box(SITE) == "x"
    listed.go("docs")  # its team opens
    press(shown, "Space")
    assert shown.selected == {"mobile"} and listed.box(SITE) == "-"  # some of it
    listed.go(SITE)
    press(shown, "Space")
    assert shown.selected == {"docs", "mobile"} and listed.box("docs") == listed.box("mobile") == "x"


def test_a_ticks_every_closed_one_shown_then_none(shown, listed):
    press(shown, "3")
    listed.go("data")
    press(shown, "a")
    assert shown.selected == set(TO_CONTINUE)  # of those in the list now, not of all
    press(shown, "a")
    assert shown.selected == set()


# --- the row's menu -----------------------------------------------------------------------------------


@pytest.mark.parametrize("key, name, acts", [
    ("cli-tool", "Add --json output", ["Enter", "s", "p", "h", "f"]),
    ("web-app", "Fix the login", ["Enter", "s", "p", "h", "f", "x"]),
    ("ml", "Compare three", ["Enter", "s", "p", "h", "c", "f", "x"]),
    (SHOP, "Team shop", ["Enter", "s", "h", "a", "g", "x", "Del"])])
def test_a_right_click_offers_what_can_be_done_with_that_row_and_each_does_its_key(shown, listed, monkeypatch, key,
                                                                                   name, acts):
    ran = []
    monkeypatch.setattr(shown, "run_key", lambda pressed: ran.append((pressed, listed.pick)))
    items = listed.menu(key)
    assert listed.pick == key and items[0][0].startswith(name)
    keyed = [item for item in shown.popup.actions() if item.data() is not None]
    assert [item.data() for item in keyed] == acts
    assert all(item.isEnabled() == (shown.menu_why(item.data()) is None) for item in keyed)
    for item in keyed:
        item.trigger()
    assert ran == [(act, key) for act in acts if shown.menu_why(act) is None] and ran


def test_the_menu_of_the_one_picked_already_is_about_it_as_it_is_now_with_the_preview_closed(shown, listed):
    def offered() -> list[str]:
        listed.menu("cli-tool")
        words = [item.text().partition("\t")[0] for item in shown.popup.actions() if item.data() is not None]
        shown.popup.close()
        return words

    if shown.workspace_mode == "canvas":
        shown.canvas.close_preview()
    assert offered() == ["Its tab", "Summary", "Tell it…", "Hand over", "Pin"]
    one = shown.snap.sessions["cli-tool"]
    taking(shown, dataclasses.replace(one, exit=Exit.CLEAN, status=Status.DONE, live_state=""))  # it ended meanwhile
    assert offered() == ["Open", "Summary", "Tell it…", "Hand over", "Pin", "Hide"]


def test_the_menu_opens_pins_and_hides_the_row_and_x_lists_the_hidden_ones(qapp, shown, listed, monkeypatch):  # noqa: F811
    asked = recorded(monkeypatch)

    def act(key: str, pressed: str) -> None:
        listed.menu(key)
        next(item for item in shown.popup.actions() if item.data() == pressed).trigger()
        if shown.popup is not None:
            shown.popup.close()
        shown.activateWindow()  # offscreen, a menu closed leaves no window active: the keys are this one's again
        assert QTest.qWaitForWindowActive(shown, 3000)
        settled(qapp, shown)

    listed.go("cli-tool")  # the menu is for the row under the pointer, not the one picked before
    act("web-app", "Enter")
    assert [one.session_id for opened in asked["opened"] for one in opened] == ["web-app"]
    act("docs", "f")
    assert saved_marks()["pinned"] == ["docs"] and "PINNED" in listed.groups()[1][0]
    act("mobile", "x")
    assert saved_marks()["hidden"] == ["mobile"] and "mobile" not in listed.rows()
    press(shown, "X")
    assert "hidden" in listed.said("mobile")["title"]
    act("mobile", "x")  # hidden already: back in sight
    press(shown, "X")
    assert saved_marks()["hidden"] == [] and "mobile" in listed.rows()


def test_the_menu_of_a_row_is_for_that_row_or_for_all_the_ticked_when_it_is_one_of_them(qapp, shown, listed,  # noqa: F811
                                                                                        monkeypatch):
    asked = recorded(monkeypatch)
    for one in ("web-app", "docs"):
        listed.go(one)
        press(shown, "Space")

    def act(key: str, pressed: str) -> list[str]:
        said = [name for name, *_ in listed.menu(key)]
        next(item for item in shown.popup.actions() if item.data() == pressed).trigger()
        if shown.popup is not None:
            shown.popup.close()
        settled(qapp, shown)
        return said

    said = act("mobile", "f")  # not one of them: only itself
    assert not any("ticked" in words for words in said) and saved_marks()["pinned"] == ["mobile"]
    said = act("web-app", "f")
    assert said[0] == "2 ticked sessions" and [words.split("\t")[0] for words in said if words][1:] == ["Open 2", "Pin 2", "Hide 2"]
    assert sorted(saved_marks()["pinned"]) == ["docs", "mobile", "web-app"]
    assert any(words.startswith("Unpin 2") for words, *_ in listed.menu("docs"))
    shown.popup.close()
    act("mobile", "x")
    assert saved_marks()["hidden"] == ["mobile"]
    act("data", "Enter")
    assert [{one.session_id for one in opened} for opened in asked["opened"]] == [{"data"}]
    assert shown.selected == {"web-app", "docs"}
    act("docs", "Enter")
    assert {one.session_id for one in asked["opened"][-1]} == {"web-app", "docs"}


def test_the_previews_buttons_say_how_many_they_are_for(qapp, shown, listed, monkeypatch):  # noqa: F811
    recorded(monkeypatch)
    for one in ("web-app", "docs"):
        listed.go(one)
        press(shown, "Space")
    listed.go("web-app")
    said = dict(shown.drawer.offered)
    assert (said["Enter"], said["f"], said["x"]) == ("Open 2", "Pin 2", "Hide 2")
    listed.go("mobile")
    said = dict(shown.drawer.offered)
    assert (said["Enter"], said["f"], said["x"]) == ("Open 2", "Pin", "Hide")
    shown.run_key("x")
    settled(qapp, shown)
    assert saved_marks()["hidden"] == ["mobile"]


def test_the_menu_key_opens_the_picked_rows_menu(shown, listed):
    listed.go("web-app")
    menu_key(focused())
    assert menu_items(shown)[0][0].startswith("Fix the login")
    shown.popup.close()


# --- the other two views ------------------------------------------------------------------------------


def test_the_pick_goes_along_to_the_board_and_the_live_view_and_back(shown, listed):
    listed.go("cli-tool")
    if shown.workspace_mode == "canvas":  # its switch in the top bar
        shown.canvas.top_hud.click("board")
    else:
        shown.view_actions["board"].trigger()
    assert shown.view == "board" and shown.board.isVisible() and shown.board.pick == "cli-tool"
    press(shown, "l")
    assert shown.view == "live" and shown.last_hour.pick == shown.picked_now() == "cli-tool" and not shown.in_canvas_space()
    press(shown, "l")
    assert shown.view == "board"
    if shown.workspace_mode == "canvas":
        shown.canvas.top_hud.click("table")
    else:
        shown.view_actions["table"].trigger()
    assert shown.view == "table" and listed.pick == "cli-tool" and listed.has_keys()


def test_the_live_view_has_the_open_ones_alone_each_member_too_by_what_they_do(shown, listed):
    press(shown, "l")
    live = shown.last_hour
    assert set(live.keys) == {*OPEN, *MEMBERS} and live.hasFocus()
    for sid, state in {**OPEN, **MEMBERS}.items():
        row, session = live.lanes[sid].row, shown.snap.sessions[sid]
        said = {"needs-you": ("needs", "asks"), "shell": ("shell", "aside")}.get(VM.state_id(session), (VM.state_id(session),))
        assert row.state in said, (sid, state)
        assert live.names[sid] == (f"shop {row.member}" if sid in MEMBERS else session.project), sid


def test_in_live_the_keys_the_ticks_and_the_menu_are_for_the_picked_lane(shown, listed):
    press(shown, "l")
    live = shown.last_hour
    assert live.show_key("cli-tool") and shown.drawer.key == "cli-tool"
    menu_key(live)
    assert menu_items(shown)
    shown.popup.close()
    press(shown, "f")
    settled(QApplication.instance(), shown)
    assert "cli-tool" in saved_marks()["pinned"]
    before = shown.view
    press(shown, "E")  # no teams to unfold here: it says where
    assert shown.view == before == "live"


def test_there_is_one_bit_while_live_tells_what_you_missed(shown, listed, monkeypatch):
    monkeypatch.setattr(shown.hours, "go", lambda *_: None)
    shown.hours.relay.done.disconnect()  # nor what is being read by now: it knows nothing of the hour made up below
    pet, now = shown.pet, time.time()
    was = pet.isVisibleTo(shown)
    press(shown, "l")
    away = Away(now - 2000, now - 60, (Missed("cli-tool", now - 900, NEEDS),))
    shown.hours.close()  # what it reads here has nobody away
    shown.last_hour.set_hour(Hour(now, now - 3600, away=away))
    assert shown.last_hour.bit_stands and not pet.isVisibleTo(shown)
    press(shown, "l")  # the Table: it is the window's again
    assert not shown.last_hour.bit_stands and pet.isVisibleTo(shown) == was
    press(shown, "l")
    assert not pet.isVisibleTo(shown)
    shown.last_hour.put_away()
    assert pet.isVisibleTo(shown) == was
