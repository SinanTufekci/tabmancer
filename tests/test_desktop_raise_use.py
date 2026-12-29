"""Bringing sessions back, tried the ways it can go wrong for the person at the window: somebody needs you meanwhile,
what is opened is gone again, or was open all along, and nothing is left running once it is over. Skipped without the
desktop extra."""

import importlib
import os
import time

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from test_desktop_raise import IDS, FakePet, desk_of, fly, life, qapp, snap, space, until, window  # noqa: F401  (fixtures)

from tabmancer import sessions
from tabmancer.desktop import bitpet, opening, raisedesk, spaceraise
from tabmancer.sessions import Status


@pytest.mark.parametrize("meanwhile", (0.3, 1.5))  # on its way there, and standing there
def test_somebody_who_needs_you_while_it_is_at_it_is_still_called_for(meanwhile):
    b = life()
    b.start_rite(400.0, 200.0, (250.0, 60.0), 1)
    fly(b, meanwhile)
    b.set_mood(1, 1)
    called = False
    for _ in range(round((bitpet.RITE_S + 12) * 60)):
        b.advance(400.0, 200.0, 1 / 60 if b.action in bitpet.FLYING else 1 / 12)
        called = called or b.action == "call"
        if called:
            break
    assert called


@pytest.mark.parametrize("status", (Status.RUNNING, Status.BACKGROUND))
def test_one_that_is_open_somewhere_already_is_not_brought_back(space, monkeypatch, status):  # noqa: F811
    monkeypatch.setattr(sessions, "_registry_sessions", list)
    pet = FakePet()
    desk = desk_of(space, pet)
    desk.begin({"api-id"}, snap(api_id=status))
    assert not pet.calls and not desk.looks and not space.raising.busy()


def test_one_at_its_limit_wakes_all_the_same(space, monkeypatch):  # noqa: F811
    monkeypatch.setattr(sessions, "_registry_sessions", list)
    desk = desk_of(space, FakePet())
    desk.begin({"api-id"}, snap(api_id=Status.LIMIT))
    assert space.raising.busy()
    space.raising.came(["api-id"])
    space.go(2.5)
    assert space.live() == {"api-id"} and not space.raising.busy()
    desk.settle(5)


@pytest.mark.parametrize("after", (0.1, 0.8, 1.6))
def test_taken_out_of_space_while_it_comes_back_nothing_is_left_of_it(space, after):  # noqa: F811
    space.raising.begin(IDS, 0.5)
    space.go(after)
    space.members = [one for one in space.members if one.name == "ui"]
    space.space.set_members(space.members)
    space.go(spaceraise.WAITS + 5)
    assert not space.raising.busy()
    space.space.grab()


def test_once_they_are_there_nothing_goes_on_looking(space, monkeypatch, qapp):  # noqa: F811
    monkeypatch.setattr(sessions, "_registry_sessions", lambda: [{"sessionId": one} for one in IDS])
    monkeypatch.setattr(raisedesk, "LOOK_S", 0.01)
    pet = FakePet()
    reads = []
    desk = desk_of(space, pet, reads=lambda: not reads.append(1))
    desk.begin(set(IDS), snap(**{one.replace("-", "_"): Status.DONE for one in IDS}))
    till = time.monotonic() + 10
    while (desk.looks[0][0].is_alive() or not reads) and time.monotonic() < till:
        qapp.processEvents()
        time.sleep(0.005)
    space.go(spaceraise.WAITS + 5)
    assert not desk.looks[0][0].is_alive() and not desk.again.isActive()
    assert not space.raising.busy() and pet.calls.count("raised") == 1


def test_one_that_never_comes_is_not_looked_for_for_ever(space, monkeypatch):  # noqa: F811
    monkeypatch.setattr(sessions, "_registry_sessions", list)
    monkeypatch.setattr(raisedesk, "LOOK_S", 0.01)
    monkeypatch.setattr(raisedesk, "LOOKS_S", 0.1)
    desk = desk_of(space, FakePet())
    desk.begin({"api-id"}, snap(api_id=Status.DONE))
    desk.looks[0][0].join(5)
    assert not desk.looks[0][0].is_alive()


def test_in_the_window_it_stands_still_again_when_all_is_done(qapp, window, monkeypatch):  # noqa: F811
    monkeypatch.setattr(opening, "open_tabs", lambda launches: [])
    raising = window.teams.space.raising
    window.opener.open([window.snap.sessions["pcb-router"]], window.snap)
    until(qapp, lambda: raising.busy())
    window.raisedesk.came.emit({"pcb-router"})
    until(qapp, lambda: not raising.busy() and window.pet.life.action not in bitpet.AIR)
    window.raisedesk.settle(5)
    assert not window.raisedesk.again.isActive() and not any(thread.is_alive() for thread, _ in window.raisedesk.looks)
    until(qapp, lambda: not window.pet.ticker.isActive() or window.pet.ticker.interval() == bitpet.FRAME_MS)


def test_closed_in_the_middle_of_it_the_window_goes_quietly(qapp, window, monkeypatch):  # noqa: F811
    raised = []
    monkeypatch.setattr(opening, "open_tabs", lambda launches: [])
    monkeypatch.setattr("sys.excepthook", lambda *told: raised.append(told))
    window.opener.open([window.snap.sessions["pcb-router"]], window.snap)
    until(qapp, lambda: window.teams.space.raising.busy())
    window.settle()
    window.close()
    for _ in range(50):
        qapp.processEvents()
        time.sleep(0.01)
    assert not raised and not any(thread.is_alive() for thread, _ in window.raisedesk.looks)
