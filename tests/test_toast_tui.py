"""The terminal dashboard's part of test_toast.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from conftest import wait_until as wait_for

from tabmancer import app as app_module
from tabmancer import sessions, toast
from tabmancer.app import SessionPicker
from tabmancer.config import write_json


async def test_a_session_that_stops_working_is_told_on_the_desktop(fake_home, monkeypatch):
    state = {"value": [{"sessionId": "one", "kind": "interactive", "status": "busy"},
                       {"sessionId": "two", "kind": "interactive", "status": "busy"}]}
    monkeypatch.setattr(sessions, "_agents_json", lambda: state["value"])
    monkeypatch.setattr(app_module, "LIVE_REFRESH_SECONDS", 0.1)
    monkeypatch.setattr(app_module, "FULL_POLL_EVERY", 1)
    shown = []
    monkeypatch.setattr(toast, "show", lambda title, body, dashboard: shown.append((title, body, dashboard)))
    app = SessionPicker(days=14)
    async with app.run_test() as pilot:
        await wait_for(pilot, lambda: app.sessions.get("one") and app.sessions["one"].live_state == "busy")
        app.app_focus = False  # the terminal says you are elsewhere
        state["value"] = [{"sessionId": "one", "kind": "interactive", "status": "idle"},
                          {"sessionId": "two", "kind": "interactive", "status": "busy"}]
        await wait_for(pilot, lambda: shown)
        assert shown[0] == ("demo: waiting for you", "First task", "tabmancer")
        state["value"] = [{"sessionId": "one", "kind": "interactive", "status": "busy"},
                          {"sessionId": "two", "kind": "interactive", "status": "busy"}]
        await wait_for(pilot, lambda: app.sessions["one"].live_state == "busy")
        state["value"] = [{"sessionId": "one", "kind": "interactive", "status": "idle"},
                          {"sessionId": "two", "kind": "interactive", "status": "blocked"}]
        await wait_for(pilot, lambda: len(shown) == 2)  # two at once: one notification
        assert shown[1][0] == "2 sessions want you back" and "needs you" in shown[1][1]
        write_json("config.json", {"desktop_notifications": False})  # tabmancer notifications off
        app.tell_desktop([app.sessions["one"]])
        await pilot.pause(0.2)
        assert len(shown) == 2


async def test_nothing_is_shown_while_you_look_at_the_dashboard_off_windows(fake_home, monkeypatch):
    shown = []
    monkeypatch.setattr(toast, "show", lambda title, body, dashboard: shown.append(title))
    monkeypatch.setattr(app_module.sys, "platform", "linux")
    app = SessionPicker(days=14)
    async with app.run_test() as pilot:
        await wait_for(pilot, lambda: app.sessions)
        app.app_focus = True
        app.tell_desktop([app.sessions["one"]])
        await pilot.pause(0.2)
        assert not shown
        app.app_focus = False
        app.tell_desktop([app.sessions["one"]])
        await wait_for(pilot, lambda: shown)
