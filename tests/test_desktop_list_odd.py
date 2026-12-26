"""The List's rows over odd data: long names, many states, a session its team knows and the list does not, a context
worth a handover, another CLI's question."""

import importlib
import os
import sys
from dataclasses import replace
from datetime import datetime, timedelta
from itertools import pairwise

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from test_desktop_listdraw import app, seen  # noqa: F401  (app: Qt's application, for this module too)
from test_desktop_listrows import TODAY, listing_of, one

from tabmancer import viewmodel as VM
from tabmancer.desktop import listdraw as D
from tabmancer.desktop import listrows as L
from tabmancer.desktop import look
from tabmancer.sessions import Status

WIDTHS = (487, 685, 880, 1130, 1376, 1900, 2500)


def team(states, unfolded=(), **more):
    """A listing of one team, 'shop': its members' live states by name, the lead first."""
    sessions = [one(name, live, **more) for name, live in states.items()]
    return listing_of(sessions, [("shop", {name: name for name in states})], unfolded)


def said_of(row, width, monkeypatch, live=False):
    """(left, right, middle, the words as they stand there, cut or not, their colour) of a row."""
    out, plain = [], D.say

    def noted(p, x, mid, words, colour, kind, room=9999.0, *, alpha=1.0, middle=False, name=False):
        long = plain(p, x, mid, words, colour, kind, room, alpha=alpha, middle=middle, name=name)
        shown = D.font(kind)[1].elidedText(words, Qt.TextElideMode.ElideMiddle if name else Qt.TextElideMode.ElideRight, room)
        out.append((x - (long / 2 if middle else 0), x + (long / 2 if middle else long), mid, shown, colour))
        return long

    with monkeypatch.context() as patched:
        patched.setattr(D, "say", noted)
        image = QImage(width, 200, QImage.Format.Format_RGB32)
        p = QPainter(image)
        D.draw_row(p, row, QRectF(0, 0, width, row.height), seen(width, live))
        p.end()
    return out


@pytest.mark.parametrize("width", WIDTHS)
def test_names_of_two_neighbours_that_need_you_do_not_run_into_each_other(width, monkeypatch):
    row = L.rows(team({"lead": "busy", "checkout-api": "permission", "checkout-ui": "permission", "tests": "busy"}),
                 today=TODAY)[-1]
    names = sorted(one_ for one_ in said_of(row, width, monkeypatch) if one_[3].startswith("checkout"))
    under = [one_ for one_ in names if sum(abs(one_[2] - other[2]) < 2 for other in names) > 1]
    for left, right in pairwise(under):
        assert left[1] <= right[0], (left, right)


def test_two_names_that_begin_the_same_are_not_cut_to_the_same_words(monkeypatch):
    listing = team({"lead": "busy", "checkout-service-api": "permission", "checkout-service-ui": "permission"}, {"shop"})
    said = {row.member: said_of(row, round(700 * D.scale()), monkeypatch)[0][3] for row in L.rows(listing, today=TODAY) if row.member}
    names = [said["checkout-service-api"], said["checkout-service-ui"]]
    assert all("…" in name for name in names) and names[0] != names[1]


def test_a_folded_team_counts_every_member_that_is_open(monkeypatch):
    states = {"lead": "permission", "a": "idle", "b": "busy", "c": "aside", "d": "teamwait", "e": "busy"}
    row = L.rows(team(states), today=TODAY)[-1]
    words = [one_[3] for one_ in said_of(row, 2500, monkeypatch)]
    assert sum(int(w.split()[0]) for w in words if w[:1].isdigit() and "member" not in w) == len(states), words


def test_a_context_worth_a_handover_is_amber_as_in_todays_list(monkeypatch):
    listing = replace(listing_of([one("s", "busy", model="claude-opus-5-6", context=620_000)]), default_cap=300_000)
    row = L.rows(listing, today=TODAY)[-1]
    share = next(one_ for one_ in said_of(row, 1376, monkeypatch) if one_[3].strip() == "62%")
    assert share[4] == look.AMBER


def test_a_session_that_asks_stands_above_one_that_waits():
    asks = one("asks", "busy", cli="codex", asked="Which port?")
    rows = [row for row in L.rows(listing_of([one("a-waits", "idle"), asks]), today=TODAY) if row.kind == "session"]
    assert {row.key: row.state for row in rows} == {"asks": "asks", "a-waits": "waiting"}
    assert [row.key for row in rows] == ["asks", "a-waits"]


def test_a_member_whose_session_the_list_has_not_read_yet_does_not_stop_the_list():
    whole = team({"lead": "busy", "api": "permission"})
    lead = whole.sessions["lead"]
    listing = replace(whole, sessions={"lead": lead},
                      grouped=VM.group([lead], set(), whole.team_states, by_state_too=True))
    assert L.rows(listing, today=TODAY)[-1].state == "needs"


def test_a_folded_teams_row_costs_as_much_as_its_members():
    """Not their number times itself: the rows are made anew each second."""
    def calls(many):
        listing, count = team({("lead" if n == 0 else f"m{n}"): "busy" for n in range(many)}), 0

        def seen_call(_frame, event, _arg):
            nonlocal count
            count += event == "call"

        sys.setprofile(seen_call)
        try:
            L.rows(listing, today=TODAY)
        finally:
            sys.setprofile(None)
        return count

    assert calls(40) < 3 * calls(20)


@pytest.mark.parametrize("width", WIDTHS)
def test_live_says_whole_that_a_session_at_work_has_gone_quiet(width, monkeypatch):
    silent = replace(one("s", "busy"), last_active=datetime.now() - timedelta(minutes=12))
    row = next(row for row in L.rows(listing_of([silent], live=True), today=TODAY) if row.key == "s")
    assert any(one_[3].endswith("quiet") for one_ in said_of(row, width, monkeypatch, live=True))


@pytest.mark.parametrize("width", WIDTHS)
def test_the_list_says_whole_that_one_has_gone_quiet(width, monkeypatch):
    silent = replace(one("s", "busy", status=Status.BACKGROUND), last_active=datetime.now() - timedelta(minutes=12))
    row = next(row for row in L.rows(listing_of([silent]), today=TODAY) if row.key == "s")
    assert any(one_[3].endswith("quiet") for one_ in said_of(row, width, monkeypatch))


@pytest.mark.parametrize("live, words", [("permission", "needs your OK"), ("idle", "waiting for you")])
def test_how_long_it_has_waited_stands_beside_its_state_or_goes_first(live, words, monkeypatch):
    row = next(row for row in L.rows(listing_of([one("s", live, since=datetime.now() - timedelta(minutes=12, seconds=2))]), today=TODAY)
               if row.key == "s")
    for width in WIDTHS:
        told = said_of(row, width, monkeypatch)
        state = next(one_ for one_ in told if one_[3].startswith(words[:5]))
        long = [one_ for one_ in told if one_[3] == "· 12m"]
        assert len(long) <= 1 and (long or width < max(WIDTHS))  # whole or not at all
        if long:
            columns = seen(width).columns
            assert state[3] == words and state[1] < long[0][0] and long[0][4] == look.QUIET
            assert long[0][1] <= columns["status"].left + columns["status"].width
