"""Live readings that end in another order than they looked in: a newer one stops the one under way, but not its thread,
which still comes. It needs the terminal extra (skipped without it)."""

from __future__ import annotations

import threading

import pytest
from conftest import wait_until, workers_done

from tabmancer import app as app_module
from tabmancer import sessions, store, toast
from tabmancer.app import SessionPicker


class Readings:
    """What the sessions do now (says), and the live readings under way: hold() keeps the next one back once it has looked."""

    def __init__(self, monkeypatch) -> None:
        self.says = {"one": "busy", "two": "busy"}
        self.background: list[str] = []
        self.gates: list[tuple[threading.Event, threading.Event]] = []
        self.came = 0  # readings the app has taken in, or dropped
        real, call = store.live_entries, SessionPicker.call_from_thread

        def look(full, kept):
            gate = self.gates.pop(0) if self.gates else None
            got = real(full, kept)
            if gate is not None:
                gate[0].set()
                gate[1].wait(30)
            return got

        def back(app, then, *args, **named):
            done = call(app, then, *args, **named)
            if then.__name__ in ("take_look", "apply_live_updates"):
                self.came += 1
            return done

        monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: self.entries())
        monkeypatch.setattr(store, "live_entries", look)
        monkeypatch.setattr(SessionPicker, "call_from_thread", back)
        monkeypatch.setattr(app_module, "LIVE_REFRESH_SECONDS", 3600)  # only the readings a test asks for

    def entries(self) -> list[dict]:
        return [*({"sessionId": sid, "kind": "interactive", "status": what} for sid, what in self.says.items()),
                *({"sessionId": sid, "kind": "background", "state": "working", "pid": 1} for sid in self.background)]

    async def ready(self, pilot, app) -> None:
        await wait_until(pilot, lambda: app.sessions.get("two") and app.sessions["two"].live_state == "busy", "the first reading")
        await workers_done(pilot, app, "live")

    async def hold(self, pilot, app) -> threading.Event:
        """A full reading that has looked and is not back; set what this gives, and it comes."""
        looked, go = threading.Event(), threading.Event()
        self.gates.append((looked, go))
        app.poll_live()
        await wait_until(pilot, looked.is_set, "the look")
        return go

    async def read(self, pilot, app) -> None:
        """One more full reading, back."""
        app.poll_live()
        await self.one_more(pilot, self.came)

    async def one_more(self, pilot, before: int) -> None:
        await wait_until(pilot, lambda: self.came > before, "the reading")


@pytest.fixture
def readings(monkeypatch):
    return Readings(monkeypatch)


async def test_one_finish_is_told_once_though_an_older_reading_comes_last(fake_home, readings, monkeypatch):
    shown = []
    monkeypatch.setattr(toast, "show", lambda title, body, dashboard: shown.append(title))
    app = SessionPicker(days=14)
    async with app.run_test() as pilot:
        await readings.ready(pilot, app)
        app.app_focus = False  # the terminal says you are elsewhere
        late = await readings.hold(pilot, app)  # it saw 'one' at work
        readings.says["one"] = "idle"
        await readings.read(pilot, app)
        await wait_until(pilot, lambda: shown, "the note")
        before = readings.came
        late.set()
        await readings.one_more(pilot, before)
        assert app.sessions["one"].live_state == "idle"  # not at work again
        await readings.read(pilot, app)
        await workers_done(pilot, app, "toast")
    assert shown == ["demo: waiting for you"]


async def test_an_older_reading_lets_nothing_go_into_a_session_at_work_again(fake_home, readings, monkeypatch):
    """A handover queued with h and a message left for a member wait till the session is done: done now, not a while ago."""
    handed, typed = [], []
    monkeypatch.setattr(SessionPicker, "hand_over", lambda self, session, how: handed.append(session.session_id))
    monkeypatch.setattr(SessionPicker, "type_note", lambda self, session, who, message: typed.append((who, message)))
    app = SessionPicker(days=14)
    async with app.run_test() as pilot:
        await readings.ready(pilot, app)
        readings.says = {"one": "idle", "two": "idle"}
        late = await readings.hold(pilot, app)  # it saw both done
        readings.says = {"one": "busy", "two": "busy"}
        await readings.read(pilot, app)
        app.queued["one"] = "self"
        app.engine.state.notes["two"] = ("api", "build the login")
        before = readings.came
        late.set()
        await readings.one_more(pilot, before)
        assert (handed, typed) == ([], []) and "one" in app.queued and "two" in app.engine.state.notes
        readings.says = {"one": "idle", "two": "idle"}  # done now
        await readings.read(pilot, app)
        assert (handed, typed) == (["one"], [("api", "build the login")])


async def test_quick_readings_wait_for_the_full_one_asked_for_last(fake_home, readings):
    """The first of two full ones is back: a quick one now would come before the second, whose background sessions, which
    quick ones do not see, would be dropped with it."""
    app = SessionPicker(days=14)
    async with app.run_test() as pilot:
        await readings.ready(pilot, app)
        first = await readings.hold(pilot, app)
        readings.says.pop("two")
        readings.background = ["two"]
        second = await readings.hold(pilot, app)
        before = readings.came
        first.set()
        await readings.one_more(pilot, before)
        assert app.full_poll_due and app.background_live == {}
        app.poll_live(full=False)  # the clock's
        await pilot.pause(0.2)
        assert readings.came == before + 1  # not begun
        second.set()
        await readings.one_more(pilot, before + 1)
        assert list(app.background_live) == ["two"] and not app.full_poll_due
        was = app.sessions["one"]
        app.full_poll_due = True
        app.take_look(0, app.full_asked, {"one": None}, True, {}, {})  # the last one asked for looked before one that is back
        assert app.sessions["one"] is was and list(app.background_live) == ["two"]
        assert not app.full_poll_due  # dropped, and the quick ones go on
