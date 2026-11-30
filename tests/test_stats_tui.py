"""The terminal dashboard's part of test_stats.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import time

from tabmancer import stats


async def until(pilot, check):
    """By the clock (20 s at most), not a count of pauses: a loaded machine may take longer."""
    end = time.monotonic() + 20
    while time.monotonic() < end:
        await pilot.pause(0.05)
        if check():
            return
    raise AssertionError("the condition never became true")


async def test_the_stats_screen_has_tabs_periods_and_export(fake_home, monkeypatch):
    from tabmancer.app import SessionPicker
    from tabmancer.statsview import StatsScreen

    saved = []
    monkeypatch.setattr(stats, "write_files", lambda report, sessions: saved.append(report.days) or (
        fake_home / "s.json", fake_home / "s.csv"))
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await until(pilot, lambda: app.token_report is not None)
        await pilot.press("u")
        await until(pilot, lambda: isinstance(app.screen, StatsScreen))
        screen = app.screen
        assert screen.report.days == 14

        def tab() -> str:
            return screen.query_one("TabbedContent").active

        await until(pilot, lambda: tab() == "overview")
        await pilot.press("right")
        await until(pilot, lambda: tab() == "tokens")
        await pilot.press("left", "left")
        await until(pilot, lambda: tab() == "report")  # round the end
        await pilot.press("left")
        await until(pilot, lambda: tab() == "limits")
        await until(pilot, lambda: not screen.counting)  # the first count with the kept days and the period before
        assert screen.before is not None
        await pilot.press("3")
        await until(pilot, lambda: screen.report.days == 30 and not screen.counting)
        await pilot.press("x")
        await until(pilot, lambda: saved)
        assert saved == [30]


def test_bars_under_each_other_keep_apart_and_show_any_value():
    from tabmancer.statsview import bar

    assert bar(10, 10, 24) == "▇" * 24 and bar(5, 10, 24) == "▇" * 12  # seven eighths high: a sliver between rows
    assert bar(0.01, 10, 24) == "▇"  # anything above nothing shows
    assert bar(0, 10) == "" and bar(3, 0) == ""
