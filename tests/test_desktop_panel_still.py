"""The panel of the one picked (desktop/drawer.py) stands still while that one works: a lead that talks all the time, read
again every two seconds, moves nothing under its last words more than once. Told by what is painted, not by what is
there after it."""

from __future__ import annotations

import os
import random
from dataclasses import replace
from datetime import datetime, timedelta
from itertools import pairwise

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QApplication
from test_desktop_panels import _open_window, world  # noqa: F401  (a fixture)

from tabmancer import teams
from tabmancer import viewmodel as VM
from tabmancer.desktop import drawer, look, main
from tabmancer.sessions import Exit

look.fonts_for_offscreen()
WORDS = ["the", "checkout", "totals", "are", "ready", "to", "be", "read", "and", "invoice", "side", "takes", "them", "merge", "of", "last", "night"]
DOES = ["Run pytest", "Edit totals.py", "Run the whole suite again with the new fixtures and see which of the invoices still fail there"]


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


class Painted(QObject):
    """How high each part was in each picture of the panel, those alone that differ from the one before."""

    def __init__(self, win) -> None:
        super().__init__(win)
        self.win, self.seen = win, []
        win.drawer.top.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.Paint:
            d = self.win.drawer
            now = {name: part.height() if part.isVisibleTo(d) else 0 for name, part in (
                ("words", d.want_box), ("buttons", d.buttons), ("extra", d.extra_box), ("top", d.top), ("talk", d.talk),
                ("details", d.facts.parentWidget()))}
            now["panel"], now["bar"] = self.win.canvas.right_hud.height(), d.verticalScrollBar().maximum() > 0
            if not self.seen or now != self.seen[-1]:
                self.seen.append(now)
        return False

    def changes(self, name: str) -> int:
        told = [one[name] for one in self.seen]
        return sum(a != b for a, b in pairwise(told))


class Lead:
    """The demo's lead, picked in Space, with much said; one more reading of it at a time."""

    def __init__(self, win, monkeypatch, tall: int) -> None:
        self.win, self.dice, self.clock = win, random.Random(5), 1000.0
        monkeypatch.setattr(main.clis, "installed", lambda cli: True)  # so that its row says 'Hand over to Antigravity'
        monkeypatch.setattr(main.clis, "enabled", lambda *_: ["claude", "agy"])
        real = win.why_not
        monkeypatch.setattr(win, "why_not", lambda key: None if key == "h" else real(key))
        win.drawer.clock = lambda: self.clock
        win.canvas.set_mode("space")
        win.resize(1660, tall)
        self.state = win.snap.team_states["shop"]
        self.name = self.state.team.lead.name
        self.mates = [m.name for m in self.state.team.members if m.name != self.name]
        self.now = replace(self.state.sessions[self.name], context=300_000)
        start = datetime.now() - timedelta(hours=2)
        self.state.said[:] = [self.message(start + timedelta(seconds=n), 6) for n in range(300)]
        monkeypatch.setattr(win, "picked_now", lambda: self.now.session_id)
        win.canvas.open_preview("lead")
        self.read()
        self.turn()

    def message(self, at, words: int) -> teams.Message:
        return teams.Message(at, self.name, self.dice.choice(self.mates), " ".join(self.dice.choices(WORDS, k=words)), "a gist")

    def read(self, **changes) -> None:
        """Read again, as it is now."""
        self.clock += 2.0
        self.now = replace(self.now, **changes)
        snap = self.win.snap
        self.win.take(self.win.store, replace(snap, sessions={**snap.sessions, self.now.session_id: self.now}), False, "")
        self.turn()

    @staticmethod
    def turn() -> None:
        for _ in range(6):
            QApplication.processEvents()

    def says(self, words: int) -> None:
        self.state.said.append(self.message(datetime.now(), words))

    def a_minute(self) -> None:
        for n in range(30):
            changes = {}
            if n % 3 == 0:
                busy = self.dice.random() < 0.6
                changes = {"live_state": "busy" if busy else "idle", "turn_over": not busy, "last_action": self.dice.choice(DOES) if busy else ""}
            if n % 2 == 0:
                self.says(self.dice.choice([4, 12, 40, 90]))
            self.read(**changes)


@pytest.fixture
def lead(qapp, world, monkeypatch):  # noqa: F811
    made = []

    def make(tall: int) -> Lead:
        made.append(_open_window(qapp))
        return Lead(made[-1], monkeypatch, tall)

    yield make
    for win in made:
        win.settle()
        win.leaving = True
        win.close()


@pytest.mark.parametrize("tall", [1012, 860, 760])  # the first: a whole screen
def test_a_minute_of_a_busy_lead_moves_its_panel_once_at_most(lead, tall):
    one = lead(tall)
    painted = Painted(one.win)
    one.a_minute()
    assert len(one.win.drawer.extra_made) == 1 and one.now.exit is Exit.RUNNING
    told = {name: painted.changes(name) for name in painted.seen[0]}
    assert told["panel"] == told["buttons"] == told["extra"] == 0 and max(told.values()) <= 1, (told, painted.seen)


def test_the_same_read_again_makes_no_button_anew_and_paints_nothing_else(lead):
    one = lead(1012)
    painted = Painted(one.win)
    d = one.win.drawer
    made = [*d.made, *d.extra_made]
    for _ in range(5):
        one.read()
    assert made and all(a is b for a, b in zip(made, [*d.made, *d.extra_made], strict=True))
    d.top.update()
    one.turn()
    assert len(painted.seen) == 1


def test_a_whole_screen_keeps_five_lines_of_its_last_words(lead):
    one = lead(1012)
    one.says(90)
    one.read(live_state="busy", last_action="Run pytest")
    d = one.win.drawer
    assert d.want_last.most == drawer.LINES and d.want_box.height() >= d.want_whole(drawer.LINES)


def test_its_place_is_given_back_with_other_words_after_a_while_and_not_by_the_clock(lead):
    one, d = lead(1012), None
    d = one.win.drawer
    one.says(90)
    one.read()
    high = d.want_box.height()
    one.says(4)
    one.read()
    assert d.want_box.height() == high  # a moment later
    one.clock += 2 * drawer.HOLD
    one.read()
    assert d.want_box.height() == high  # the same words: nobody touched it
    one.says(18)
    one.read()
    assert d.want_box.height() < high  # words of another length: now


def test_another_one_picked_has_its_own_height(lead, monkeypatch):
    one = lead(1012)
    d = one.win.drawer
    one.says(90)
    one.read()
    high = d.want_box.height()
    other = one.state.sessions[one.mates[0]].session_id
    monkeypatch.setattr(one.win, "picked_now", lambda: other)
    one.read()
    assert d.key == other and d.want_box.height() != high
    one.win.show_pick("")
    one.turn()
    assert not d.nothing.isHidden() and d.want_box.isHidden() and d.extra_box.isHidden() and d.hint.parentWidget().isHidden()


def test_the_details_opened_by_hand_stay_so(lead):
    one = lead(1012)
    d = one.win.drawer
    was = d.facts_heading.opened
    d.fold_details()
    one.a_minute()
    assert d.facts_heading.opened is not was


def test_a_team_card_keeps_the_place_of_those_who_wanted_something(lead, monkeypatch):
    one = lead(1012)
    d, key = one.win.drawer, VM.TEAM_CARD + "shop"
    monkeypatch.setattr(one.win, "picked_now", lambda: key)
    one.read()
    assert d.wanting
    high, snap = d.askers_box.height(), one.win.snap
    calm = [replace(team, members=[replace(m, needs_you=False, tone="working", state="busy", asks="") for m in team.members])
            if team.name == "shop" else team for team in snap.view.teams]
    one.win.snap = replace(snap, view=replace(snap.view, teams=calm))
    one.read()
    assert not d.wanting and d.askers_box.height() == high
