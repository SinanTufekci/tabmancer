"""The List's rows without a drawing: which face a session has, its second line, how high a row is, the columns' places."""

import importlib
import os
from dataclasses import replace
from datetime import date, datetime, timedelta
from itertools import pairwise
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tabmancer import rowwords, teams
from tabmancer import viewmodel as VM
from tabmancer.asking import Asking, Option, Question
from tabmancer.desktop import listrows as L
from tabmancer.sessions import INPUT_NEEDED, Exit, Session, Status

TODAY = date(2026, 5, 14)  # a Thursday
NOON = datetime(2026, 5, 14, 12)


def one(sid, live="", status=None, exit=None, ago=timedelta(0), **more):
    return Session(session_id=sid, path=None, title=f"The work of {sid}", cwd=f"C:/work/{sid}",
                   status=status or (Status.RUNNING if live else Status.DONE), live_state=live,
                   exit=exit or (Exit.RUNNING if live else Exit.CLEAN), last_active=NOON - ago, **more)


def listing_of(sessions, crews=(), unfolded=(), **more):
    """crews: (team's name, its members' sessions by name, the lead first)."""
    by_id = {s.session_id: s for s in sessions}
    states = {}
    for name, members in crews:
        team = teams.new_team(name, f"C:/work/{name}", "Goal", teams.parse_members(
            "; ".join(f"{m}: its part" for m in list(members)[1:])))
        states[name] = teams.TeamState(team, {m: by_id[s] for m, s in members.items()}, [])
    shown = VM.visible(sessions, lambda s: False)
    grouped = VM.group(shown, set(), states, by_state_too=True)
    return rowwords.Listing(grouped, by_id, states, "#d97757", 60, unfolded=frozenset(unfolded), **more)


def by_key(rows):
    return {row.key: row for row in rows}


SHOP = rowwords.TEAM_ROW + "shop"


def crew(api="busy", ui="teamwait", lead="busy", **api_more):
    return [one("a", lead), one("b", api, **api_more), one("c", ui)], [("shop", {"lead": "a", "api": "b", "ui": "c"})]


@pytest.mark.parametrize("session, state", [
    (one("s", "permission"), "needs"), (one("s", "blocked"), "needs"), (one("s", "idle"), "waiting"),
    (one("s", "busy"), "working"), (one("s", "aside"), "aside"), (one("s", "teamwait"), "idle"),
    (one("s", "waiting", waits_for=INPUT_NEEDED, asked="Auth method"), "asks"),
    (one("s", "idle", resets=NOON + timedelta(days=9000)), "stopped"),
    (one("s"), "closed"), (one("s", status=Status.CUT_OFF, exit=Exit.KILLED), "stopped"), (None, "closed")])
def test_a_rows_face_shows_what_its_session_does(session, state):
    assert L.state_of(session) == state


def test_the_second_line_says_what_the_row_does_not():
    def second(live, **more):
        session = one("s", live, **more)
        return L.second_of(session, L.state_of(session))

    assert second("busy", last_action="Edit auth.ts") == L.Second("does", what="auth.ts")
    assert second("busy", last_action="Run pytest -k pay") == L.Second("does", what="pytest -k pay")
    assert second("busy", last_action="Try the checkout in a browser") == L.Second("does", "Try the checkout in a browser")
    assert second("busy", last_action="Read the logs", ran=["Read the logs", "tail app.log"]) == L.Second(
        "does", "Read the logs", "tail app.log")
    assert second("busy", last_action="make all", ran=["make all", "make all"]) == L.Second("does", what="make all")
    assert second("permission", last_action="Run npm publish") == L.Second("needs", what="npm publish")
    assert second("idle", last_reply="Done. It has a test.", closing="Shall I open a pull request?") == L.Second(
        "said", "Shall I open a pull request?")
    assert second("busy", last_action="Msg -> api") is None  # its message is in its row
    assert second("busy") is second("idle") is second("teamwait", last_reply="Done.") is second("aside") is None


def test_the_status_says_what_one_at_work_does_and_a_closed_ones_sign_apart():
    sessions = [one("w", "busy", last_action="Edit auth.ts"), one("p", "permission"), one("i", "idle"), one("d"),
                one("c", status=Status.CUT_OFF, exit=Exit.KILLED), one("n", "busy")]
    for session in sessions:
        session.last_active = datetime.now()
    sessions += [one("q", "busy", last_action="Edit auth.ts"), one("r", "busy", last_action="Run make", calling=True)]
    sessions[-2].last_active = sessions[-1].last_active = datetime.now() - timedelta(minutes=12)
    rows = by_key(L.rows(listing_of(sessions), today=TODAY))
    assert {sid: (rows[sid].mark, rows[sid].status) for sid in rows if sid in "wpidcnqr"} == {
        "w": ("", "editing"), "n": ("", "working"), "p": ("", "needs your OK"), "i": ("", "waiting for you"),
        "d": ("✓", "done"), "c": ("▲", "cut off"),
        "q": ("", "working · quiet"), "r": ("", "running")}  # at work and silent; a long command is known to run


def test_a_question_is_said_whole_and_has_buttons_only_where_one_click_answers_it():
    session = one("s", "waiting", waits_for=INPUT_NEEDED, asked="Invoices")
    whole = Question("Old invoices: keep them or drop them?", "Invoices", (Option("Keep them"), Option("Drop them")))

    def said(*questions):
        return L.second_of(session, "asks", Asking("t", "s", 0.0, questions))

    assert said(whole) == L.Second("asks", whole.text, short="Invoices", options=("Keep them", "Drop them"), session="s")
    marked = replace(whole, options=(Option("Keep them (Recommended)"), Option("Drop them")))
    assert said(marked).options == ("Keep them", "Drop them")
    for other in ([replace(whole, multi=True)], [whole, replace(whole, text="And then?")], [replace(whole, options=())],
                  [replace(whole, options=tuple(Option(f"Way {n}") for n in range(L.ANSWERS + 1)))],
                  [replace(whole, options=(Option("Cards", preview="[ ]"), Option("Rows")))]):
        assert said(*other).options == () and said(*other).words == whole.text
    assert L.second_of(session, "asks") == L.Second("asks", "Invoices")  # not one that can be answered here


def test_a_folded_team_has_a_line_only_for_the_member_that_needs_you():
    sessions, crews = crew("permission", last_action="Run npm publish")
    row = by_key(L.rows(listing_of(sessions, crews), today=TODAY))[SHOP]
    assert (row.kind, row.state, row.opened) == ("team", "needs", True)
    assert row.second == L.Second("needs", what="npm publish", who="api")
    assert row.height == L.GAP + L.TEAM_H + L.LINE_H + L.GAP
    assert [(h.name, h.state, h.lead) for h in row.heads] == [("lead", "working", True), ("api", "needs", False),
                                                              ("ui", "idle", False)]
    assert row.counts == (("needs", 1), ("working", 1), ("idle", 1))
    sessions, crews = crew(last_action="Run npm publish")  # at work alone: the block is lower
    row = by_key(L.rows(listing_of(sessions, crews), today=TODAY))[SHOP]
    assert row.second is None and row.height == L.GAP + L.TEAM_H + L.GAP and row.state == "working"


def test_an_open_teams_members_are_rows_of_its_block_and_the_last_one_closes_it():
    sessions, crews = crew(last_action="Edit auth.ts")
    rows = L.rows(listing_of(sessions, crews, unfolded={"shop"}), today=TODAY)
    block = [row for row in rows if row.team == "shop"]
    assert [row.kind for row in block] == ["open_team", "member", "member", "member"]
    assert [row.last for row in block] == [False, False, False, True] and block[0].second is None
    member = by_key(rows)
    assert member["b"].height == L.TOLD_H and member["b"].member == "api" and not member["b"].lead
    assert member["a"].height == L.MEMBER_H and member["a"].lead
    assert member["c"].height == L.MEMBER_H + L.FOOT + L.GAP


def test_a_closed_team_is_quiet_and_says_when_it_can_go_on():
    sessions = [one("a", ago=timedelta(hours=1)), one("b", status=Status.CUT_OFF, exit=Exit.KILLED, ago=timedelta(days=1)),
                one("x", "busy")]
    row = by_key(L.rows(listing_of(sessions, [("shop", {"lead": "a", "api": "b"})]), today=TODAY))[SHOP]
    assert (row.opened, row.state, row.counts, row.second, row.day) == (False, "stopped", (), None, "Today")
    assert "1 to continue" in row.text("status")


def test_each_day_is_named_once_over_its_first_closed_one():
    ago = {"now": 0.1, "too": 0.2, "then": 1, "week": 3, "last": 8, "old": 40}
    sessions = [one("x", "busy"), *(one(sid, ago=timedelta(days=days)) for sid, days in ago.items())]
    rows = by_key(L.rows(listing_of(sessions), today=TODAY))
    assert {sid: rows[sid].day for sid in ago} == {"now": "Today", "too": "", "then": "Yesterday", "week": "Monday",
                                                   "last": "Last week", "old": "Older"}
    assert rows["now"].height == L.EARLY_H + L.DAY_H and rows["too"].height == L.EARLY_H
    assert rows["x"].day == "" and rows["x"].height == L.OPEN_H


def test_the_live_view_has_its_sessions_alone_with_their_second_lines():
    sessions, crews = crew(last_action="Edit auth.ts")
    rows = L.rows(replace(listing_of(sessions, crews), live=True), today=TODAY)
    assert [row.kind for row in rows] == ["session"] * 3 and all(row.height == L.OPEN_H for row in rows)
    assert by_key(rows)["b"].second.what == "auth.ts"


@pytest.mark.parametrize("live", [False, True])
def test_the_columns_all_fit_whatever_the_width_and_the_model_goes_first(live):
    before = None
    for width in range(480, 1700, 7):
        places = L.columns(width, live)
        cells = [places[name] for name in rowwords.COLUMNS]
        assert all(a.left + a.width == b.left for a, b in pairwise(cells))
        assert cells[-1].left + cells[-1].width == width
        assert all(c.width >= 30 for name, c in places.places.items() if name != "model")
        assert places["title"].width >= L.TITLE_LEAST - 20, width
        if before is not None and before["model"].width:
            assert places["model"].width  # once there, it stays
        before = places
    assert not L.columns(600, live)["model"].width and L.columns(1376, live)["model"].width
    assert L.columns(1376)["title"].width > 500


def test_wider_letters_take_wider_columns():
    assert L.columns(1376, scale=1.2)["status"].width > L.columns(1376)["status"].width
    far = L.columns(487, scale=2.5)  # no room for that: all are still in the list
    assert far["mode"].left + far["mode"].width == 487 and far["title"].width >= L.TITLE_LEAST - 20


def test_a_context_is_crowded_by_its_own_words_and_no_percent_in_a_title():
    sessions = [replace(one("a", "busy", model="claude-opus-5-6", context=50_000), title="Raise the cover to 90%"),
                one("b", "busy", model="claude-opus-5-6", context=900_000)]
    for live in (False, True):
        rows = by_key(L.rows(listing_of(sessions, live=live), today=TODAY))
        assert (rows["a"].crowded, rows["b"].crowded) == (False, True)


def test_a_question_of_unknown_words_is_said_once():
    row = L.rows(listing_of([one("s", "waiting", waits_for=INPUT_NEEDED)]), today=TODAY)[-1]
    assert (row.state, row.status, row.second) == ("asks", "asks you", None)


def test_the_words_may_be_the_windows_own():
    listing = listing_of([one("x", "busy")])
    empty = SimpleNamespace(cells=tuple([("same", "")] for _ in rowwords.COLUMNS))
    assert L.rows(listing, lambda key, session: empty, today=TODAY)[0].text("status") == "same"


def test_a_row_says_how_long_one_has_wanted_you_and_a_folded_team_that_of_its_first():
    def ago(minutes):
        return datetime.now() - timedelta(minutes=minutes, seconds=2)

    sessions, crews = crew("permission", ui="permission", since=ago(12))
    sessions[0].since, sessions[2].since, sessions[2].last_action = ago(50), ago(38), "Run npm publish"
    lone = [one("s", "idle", since=ago(22)), one("w", "busy", since=ago(9))]
    told = by_key(L.rows(listing_of([*sessions, *lone], crews), today=TODAY))
    assert (told[SHOP].since, told["s"].since, told["w"].since) == ("38m", "22m", "")
    assert told[SHOP].second.who == "ui"  # the one that has waited longest
    told = by_key(L.rows(listing_of([*sessions, *lone], crews, unfolded=["shop"]), today=TODAY))
    assert (told["a"].since, told["b"].since, told["c"].since) == ("", "12m", "38m")
