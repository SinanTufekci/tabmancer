"""Wake in the window: on the member's card in the Preview and in its menu in Space (wake.py).
Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os
import time

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import demo, shutdowns, wake, wakehook
from tabmancer.actions import Told
from tabmancer.desktop import flowing, frame, look, main

look.fonts_for_offscreen()


def until(ok, most: int) -> bool:
    """Whether it came true within so many milliseconds, the window's events going on meanwhile."""
    end = time.monotonic() + most / 1000
    while not ok() and time.monotonic() < end:
        QTest.qWait(20)
    return bool(ok())


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def shown(qapp, tmp_path, monkeypatch):
    """The window in Space over the demo's world, with a member picked that belongs to a team."""
    for name in frame.DEMO_ENV:
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    for module, name, value in demo.stand_ins(tmp_path, live, print):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(shutdowns, "open_at_shutdown", lambda listed, times: set())
    window = main.MainWindow(start=False, workspace="canvas")
    window.resize(1500, 950)
    window.show()
    window.poll()
    assert until(lambda: window.snap is not None and not window.waiting, 30000)
    yield window
    window.settle()
    window.close()


def a_member(window) -> tuple[str, str, str]:
    """(team, member, session id) of one that is there, its team taken for one on the bus."""
    for name, state in window.snap.team_states.items():
        for member, session in state.sessions.items():
            if session is not None and session.session_id in window.snap.sessions:
                return name, member, session.session_id
    raise AssertionError("the demo has no team member")


def extras(window) -> dict[str, str]:
    return {b.property("action_id"): b.text() for b in window.drawer.extra_made}


def test_the_card_and_the_menu_offer_it_and_a_click_wakes_that_member(shown, monkeypatch):
    team, member, sid = a_member(shown)
    monkeypatch.setattr(shown, "_bus_member", lambda session_id: (team, member) if session_id == sid else None)
    offered = [None]
    monkeypatch.setattr(wake, "offer", lambda view, session: offered[0] if view.name == member else None)
    shown.show_pick(sid)
    assert "wake" not in extras(shown)  # nothing to wake it for
    offered[0] = wake.Offer()
    shown.show_pick(sid)
    assert extras(shown)["wake"] == "Wake"
    [button] = [b for b in shown.drawer.extra_made if b.property("action_id") == "wake"]
    assert "half typed" in button.toolTip()
    asked = []
    monkeypatch.setattr(wake, "wake", lambda t, m, s: asked.append((t.name, m.name, s.session_id)) or Told("Woke it."))
    monkeypatch.setattr(shown, "demo", False)
    monkeypatch.setattr(shown, "picked_now", lambda: sid)
    shown.drawer.extra_action.emit("wake")
    assert until(lambda: bool(asked), 5000) and asked == [(team, member, sid)]
    offered[0] = wake.Offer(wake.NOT_SURE)
    shown.show_pick(sid)
    assert extras(shown)["wake"] == "Wake (not now)"
    shown.drawer.extra_action.emit("wake")
    QTest.qWait(50)
    assert len(asked) == 1  # said why, nothing typed

    shown.member_menu(team, sid, QPoint(10, 10))
    [action] = [a for a in shown.popup.actions() if a.text().startswith("Wake")]
    assert not action.isEnabled() and action.toolTip() == wake.NOT_SURE
    shown.popup.close()
    offered[0] = wake.Offer()
    shown.member_menu(team, sid, QPoint(10, 10))
    [action] = [a for a in shown.popup.actions() if a.text().startswith("Wake")]
    action.trigger()
    assert until(lambda: len(asked) == 2, 5000)
    shown.popup.close()


def test_a_team_off_the_bus_has_nothing_to_wake(shown, monkeypatch):
    _team, _member, sid = a_member(shown)
    monkeypatch.setattr(shown, "_bus_member", lambda session_id: None)
    monkeypatch.setattr(wake, "offer", lambda view, session: wake.Offer())
    assert shown.wake_offer(sid) is None


def test_the_setting_turns_waking_off_and_on_and_says_when_it_was_not_saved(shown, monkeypatch):
    assert shown.waking in shown.menus_by_group["Settings and the rest"].actions()
    assert shown.waking.text() == "Wake idle members for team messages" and shown.waking.isChecked()  # on by default
    said = []
    monkeypatch.setattr(shown, "say", lambda words, *a: said.append(words))
    shown.waking.trigger()
    assert not wakehook.enabled() and "no longer wake" in said[-1]
    shown.waking.trigger()
    assert wakehook.enabled() and "at most 10 times an hour" in said[-1]
    assert shown.specials.text() == "Special message animations" and shown.specials.isChecked()  # on by default too
    shown.specials.trigger()
    assert not flowing.specials_on() and "plain form" in said[-1]
    shown.specials.trigger()
    assert flowing.specials_on()
    monkeypatch.setattr(wakehook, "set_enabled", lambda on: False)
    shown.waking.trigger()
    assert shown.waking.isChecked() and said[-1].startswith("Not saved")
