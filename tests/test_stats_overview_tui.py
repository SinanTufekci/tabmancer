"""The terminal dashboard's part of test_stats_overview.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import pytest
from conftest import wait_until

from tabmancer import stats


@pytest.fixture
def in_demo(tmp_path, monkeypatch):
    from tabmancer import demo

    monkeypatch.setenv("CODEX_HOME", "restored after the test")  # prepare() sets it too
    live = demo.prepare(tmp_path)
    app = demo.picker()
    for module, name, value in demo.stand_ins(tmp_path, live, app.told):
        monkeypatch.setattr(module, name, value)
    return app


async def test_the_screen_looks_back_over_all_time_and_one_project(in_demo):
    from tabmancer.statsview import StatsScreen

    app = in_demo
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_until(pilot, lambda: app.token_report is not None, "the token report")
        await pilot.press("u")
        screen = app.screen
        assert isinstance(screen, StatsScreen)

        async def counted():
            await pilot.pause(0.05)  # the key's count under way first
            await wait_until(pilot, lambda: not screen.counting, "the end of the count")

        await counted()
        await pilot.press("5")
        await counted()
        assert screen.period == stats.ALL_TIME and screen.report.whole and screen.before is None
        await pilot.press("p")
        await counted()
        assert screen.project == screen.projects[0][0] and screen.shown is not screen.report
        assert screen.projects[0][1] in str(screen.query_one("#stats-head").render())
        await pilot.press("P")
        await counted()
        assert screen.project == "" and screen.shown is screen.report
