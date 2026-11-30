"""The terminal dashboard's part of test_claude_update.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import threading

from conftest import wait_until

from tabmancer import app as app_module
from tabmancer import claudeupdate
from tabmancer.app import SessionPicker


async def test_the_dashboard_opens_sessions_once_claude_is_updated(fake_home, monkeypatch):
    claudeupdate.set_enabled(True)
    release = threading.Event()

    def slow_update(claude=None, timeout=0):
        release.wait(10)
        return claudeupdate.Outcome(True, "2.1.322", "2.1.323")

    monkeypatch.setattr(claudeupdate, "run", slow_update)
    monkeypatch.setattr("tabmancer.doctor.missing_from_cli", lambda claude: [])
    tabs = []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: tabs.extend(launches) or [])
    app = SessionPicker(days=14)
    async with app.run_test() as pilot:
        await wait_until(pilot, lambda: app.sessions)
        assert app.updating_claude
        await pilot.press("enter")
        await pilot.pause(0.1)
        assert not tabs and len(app.after_claude_update) == 1
        assert any("Claude Code is updating: the session opens" in n.message for n in app._notifications)
        release.set()
        await wait_until(pilot, lambda: tabs)
        assert len(tabs) == 1 and not app.updating_claude
        assert any("2.1.322 → 2.1.323" in n.message for n in app._notifications)
