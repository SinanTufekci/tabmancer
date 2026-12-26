"""What moves in the New window (desktop/crewmoves.py): each change gets to its end, on its way or at once, and nothing
moves where motion is off."""

from __future__ import annotations

import importlib
import os
import time

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QApplication, QPlainTextEdit

from tabmancer import facemarks, teams
from tabmancer.desktop import crewcards, crewmoves, look, teamgraph


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def clock(monkeypatch):
    """The moves' clock, set by hand."""
    now = [100.0]
    monkeypatch.setattr(crewmoves.time, "monotonic", lambda: now[0])
    return now


def moves(monkeypatch, mode: str, beats: list) -> tuple[crewmoves.Moves, QObject]:
    monkeypatch.setattr(teamgraph, "motion", lambda: mode)
    parent = QObject()
    made = crewmoves.Moves(parent, beats.append)
    made.start()
    return made, parent


def test_a_change_goes_there_and_rests(qapp, monkeypatch, clock):
    made, _parent = moves(monkeypatch, "full", [])
    seen, done = [], []
    made.run("one", 1.0, seen.append, delay=.5, done=lambda: done.append(1))
    assert seen == [0.0] and made.clock.interval() == crewmoves.STEP_MS
    clock[0] += .25
    made.tick()
    assert seen == [0.0]  # not begun
    clock[0] += .75
    made.tick()
    assert seen == [0.0, .5] and not done
    clock[0] += 5
    made.tick()
    assert seen[-1] == 1.0 and done == [1] and not made.ways and made.clock.interval() == crewmoves.BEAT_MS


def test_the_next_change_of_a_thing_finds_the_last_one_done(qapp, monkeypatch, clock):
    made, _parent = moves(monkeypatch, "full", [])
    said = []
    made.run("one", 1.0, lambda u: said.append(("a", u)))
    made.run("one", 1.0, lambda u: said.append(("b", u)))
    assert said == [("a", 0.0), ("a", 1.0), ("b", 0.0)]
    made.stop()
    assert said[-1] == ("b", 1.0) and not made.clock.isActive()


@pytest.mark.parametrize("mode", ["calm", "off"])
def test_with_less_motion_a_change_is_there_at_once(qapp, monkeypatch, clock, mode):
    beats: list = []
    made, _parent = moves(monkeypatch, mode, beats)
    seen = []
    made.run("one", 1.0, seen.append)
    assert seen == [1.0] and not made.ways
    assert made.clock.isActive() == (mode == "calm")  # calm: the faces breathe


def test_cards_are_dealt_turned_and_never_left_half_way(qapp, monkeypatch, tmp_path, clock):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path))
    text = QPlainTextEdit("lead: leads\napi: endpoints @opus")
    crew = crewcards.Crew(text, look.ACCENT, "#d08ac0")
    made, _parent = moves(monkeypatch, "full", [])
    crew.moves = made
    crew.resize(900, 260)
    crew.show()
    text.setPlainText("lead: leads\napi: endpoints @codex\nui: screens @agy")
    lead, api, ui = crew.cards
    assert (lead.here, api.here, ui.here) == (1.0, 1.0, 0.0) and api.before == "claude"
    assert "codex" in api.accessibleName().lower() or api.member.cli == "codex"  # what it is does not wait
    clock[0] += crewcards.TURNED / 2 + .001
    made.tick()
    assert api.before == "" and api.turn < .1 and ui.here > 0
    clock[0] += 3
    made.tick()
    assert (ui.here, api.turn, api.before, api.glad) == (1.0, 1.0, "", 0.0)
    crew.put_on(ui, "claude")  # from a card: nobody is dealt anew
    assert [card.here for card in crew.cards] == [1.0, 1.0, 1.0]
    crew.hide()


def test_a_card_taken_away_while_it_comes_is_moved_no_further(qapp, monkeypatch, tmp_path, clock):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path))
    text = QPlainTextEdit("lead: leads")
    crew = crewcards.Crew(text, look.ACCENT, "#d08ac0")
    made, _parent = moves(monkeypatch, "full", [])
    crew.moves = made
    crew.show()
    text.setPlainText("lead: leads\napi: endpoints\nui: screens")
    assert len(made.ways) == 2
    text.setPlainText("lead: leads")
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    assert not made.ways
    clock[0] += .1
    made.tick()
    crew.hide()


def test_each_card_has_the_face_its_member_will_have(qapp, monkeypatch, tmp_path):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(facemarks, "BOOK", facemarks.Book())
    text = QPlainTextEdit("lead: leads\napi: endpoints\nui: screens")
    crew = crewcards.Crew(text, look.ACCENT, "#d08ac0")
    crew.set_team("checkout")
    facemarks.greet(teams.Team("checkout", str(tmp_path), "", [card.member for card in crew.cards], created="now"))
    assert crew.owns == {who: facemarks.of(f"checkout/{who}") for who in ("lead", "api", "ui")}
    assert [crew.owns[who].top for who in ("api", "ui")] == ["helmet", "beret"]  # by what they do
    there = [card.member for card in crew.cards]
    text.setPlainText("tests: end to end")
    crew.set_team("checkout", joins=True)  # one more in a team at work: after those there
    facemarks.greet(teams.Team("checkout", str(tmp_path), "", [*there, *(card.member for card in crew.cards)], created="now"))
    assert crew.owns == {"tests": facemarks.of("checkout/tests")} and crew.owns["tests"].top == "goggles"


def test_the_clock_is_the_real_one(qapp, monkeypatch):
    beats: list = []
    made, _parent = moves(monkeypatch, "full", beats)
    until = time.monotonic() + 2
    while not beats and time.monotonic() < until:
        qapp.processEvents()
    made.stop()
    assert beats
