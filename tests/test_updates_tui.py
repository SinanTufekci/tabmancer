"""The terminal dashboard's part of test_updates.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from conftest import wait_until

from tabmancer import updates
from tabmancer.app import SessionPicker
from tabmancer.widgets import TopBar


async def test_the_dashboard_tells_of_a_newer_tabmancer_once(fake_home, monkeypatch):
    calls = []

    def news():
        calls.append(1)
        return "9.0.0", "uv tool upgrade tabmancer"

    monkeypatch.setattr(updates, "news", news)
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_until(pilot, lambda: app.told_update)
        brand = app.query_one(TopBar).query_one("#brand").render()
        assert "↑ 9.0.0" in str(brand)
        assert any("9.0.0 is out" in n.message and "uv tool upgrade tabmancer" in n.message
                   for n in app._notifications)
        app.check_updates()
        await pilot.pause(0.3)
        assert len(calls) == 2 and sum("9.0.0 is out" in n.message for n in app._notifications) == 1  # told once
