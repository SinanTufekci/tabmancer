"""The terminal dashboard's part of test_store.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import test_store
from conftest import wait_until
from teamworld import shop
from test_store import comparable

from tabmancer import sessions, store, tokens
from tabmancer import viewmodel as VM
from tabmancer.store import DashboardStore, TeamStore

quiet = test_store.quiet  # test_store.py's fixture


async def test_the_store_and_the_terminal_monitor_show_the_same_team(fake_home, tmp_path, monkeypatch, quiet):
    """The seam: what the desktop monitor will draw is what `tabmancer team watch` draws (but for the window's
    own word for a member waiting for its team, which the frozen terminal does not have)."""
    import time as clock

    from tabmancer.app import SessionPicker
    from tabmancer.monitorview import TeamMonitor

    monkeypatch.setattr(VM, "team_rested", lambda *_: {})  # the terminal is frozen: it never says "waiting for team"
    shop(fake_home, tmp_path, monkeypatch)
    app = SessionPicker(days=14, watch="shop")
    async with app.run_test(size=(200, 50)) as pilot:
        end = clock.monotonic() + 20
        while clock.monotonic() < end:
            await pilot.pause(0.05)
            screen = app.screen
            if isinstance(screen, TeamMonitor) and screen.view is not None and screen.view.open == 2:
                break
        assert isinstance(app.screen, TeamMonitor) and app.screen.view is not None
        tui = app.screen.view
    assert tui.open == 2  # the live poll landed: not two empty views alike
    ours = TeamStore("shop").poll().view

    def facts(view):
        return [(m.name, m.session, m.state, m.label, m.tone, m.needs_you, m.cli, m.model, m.last and m.last.text)
                for m in view.members]

    assert facts(ours) == facts(tui)
    assert (ours.open, ours.wires, [m.text for m in ours.latest]) == (tui.open, tui.wires, [m.text for m in tui.latest])


async def test_the_dashboards_live_read_tells_of_idle_background_sessions_once(fake_home, monkeypatch):
    """What stayed in app.read_live around the store's read: the background sessions are kept before
    the transcripts are read, and Bit says once that some sit idle."""
    from tabmancer import app as app_module
    from tabmancer.app import SessionPicker

    idle = {"sessionId": "bg", "kind": "background", "status": "idle", "pid": 7}
    monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: [idle])
    said: list[str] = []
    monkeypatch.setattr(app_module.Mascot, "react", lambda self, mood, words, *args, **kwargs: said.append(words))
    app = SessionPicker(days=14)
    async with app.run_test() as pilot:
        await wait_until(pilot, lambda: app.full_polls)
        assert app.background_live == {"bg": idle}
        app.poll_live(full=True)
        await wait_until(pilot, lambda: app.full_polls > 1)
        assert app.full_polls > 1
    assert said == ["1 background session sits idle. B tidies up."]


async def test_the_dashboard_store_and_the_terminal_dashboard_show_the_same(fake_home, tmp_path, monkeypatch, quiet):
    """The seam: what the desktop main window will draw is what the terminal dashboard holds (but for the
    window's own word for a member waiting for its team)."""
    import time as clock

    from test_team_tree_tui import ready

    from tabmancer.app import SessionPicker

    monkeypatch.setattr(VM, "team_rested", lambda *_: {})  # the terminal is frozen: it never says "waiting for team"
    shop(fake_home, tmp_path, monkeypatch)
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await ready(pilot, app)
        end = clock.monotonic() + 20
        while clock.monotonic() < end and not (app.token_report is not None and app.full_polls):
            await pilot.pause(0.05)
        app.queued["one"] = "self"  # h on a busy one: the store reads it from the queue file
        app.save_queued()
        tui = comparable(app.view())
    assert {"lead-1", "api-1", "ui-1", "one", "two"} <= {s["id"] for s in tui["sessions"]}
    assert next(s for s in tui["sessions"] if s["id"] == "one")["queued"] == "self"
    assert tui["teams"] and tui["cards"]["open"]  # the live poll landed: not two empty views alike
    snap = DashboardStore().poll()
    assert comparable(snap.view) == tui
    assert set(snap.sessions) == {s["id"] for s in tui["sessions"]} and set(snap.team_states) == {"shop"}


def test_the_dashboard_store_keeps_the_dashboards_timings():
    from tabmancer import app as app_module

    assert store.CHART_DAYS == app_module.CHART_DAYS
    assert app_module.KEEP_BACK_DAYS == tokens.KEEP_BACK_DAYS  # one copy (app imports it)
    assert (store.FULL_EVERY, store.USAGE_SECONDS, store.TOKENS_SECONDS, store.GIT_SECONDS, store.ACCOUNTS_SECONDS,
            store.ACTOR_SECONDS) == (app_module.FULL_POLL_EVERY, app_module.USAGE_SECONDS, app_module.TOKENS_SECONDS,
                                     app_module.GIT_SECONDS, app_module.ACCOUNTS_SECONDS, app_module.ACTOR_SECONDS)
