"""The terminal dashboard's part of test_stats_charts.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import pytest
from conftest import wait_until

from tabmancer import bitart, demo, sixel


@pytest.fixture
def in_demo(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", "restored after the test")  # prepare() sets it too
    live = demo.prepare(tmp_path)
    app = demo.picker()
    for module, name, value in demo.stand_ins(tmp_path, live, app.told):
        monkeypatch.setattr(module, name, value)
    return app


async def open_stats(app, pilot):
    await wait_until(pilot, lambda: app.token_report is not None)
    await pilot.press("u")
    # counted again with the kept days, and the period before for the overview
    await wait_until(pilot, lambda: not app.screen.counting)
    await pilot.pause(0.3)
    return app.screen


async def test_in_pixels_the_charts_are_pictures_over_blank_cells(in_demo, monkeypatch):
    from tabmancer.statsview import BarsPicture, WeekPicture

    monkeypatch.setattr(sixel, "_terminal", sixel.Terminal(bitart.WT_CELL))
    app = in_demo
    async with app.run_test(size=(160, 60)) as pilot:
        screen = await open_stats(app, pilot)
        await pilot.press("right")  # from the overview to the tokens
        await pilot.pause(0.3)
        days, projects = screen.query_one("#tokens-scroll").query(BarsPicture)  # BY DAY, BY PROJECT
        for bars in (days, projects):
            assert bars.picture is not None and bars.picture.data.startswith("\x1bP")
            assert bars.in_sight() and str(bars.render()) == ""
        assert days.picture.place()[2:] == (24, 14) and projects.picture.place()[2] == 16
        await pilot.press("right")  # when you work
        await pilot.pause(0.3)
        week = screen.query_one(WeekPicture)
        assert week.picture is not None and week.picture.data.startswith("\x1bP") and week.picture.place()[2:] == (72, 7)
        assert week.in_sight() and str(week.render()) == ""
        assert not days.in_sight() and days.render().plain.strip()  # on a tab not shown: its blocks


async def test_without_pixels_the_charts_are_the_block_characters_of_tabmancer_stats(in_demo):
    from tabmancer.statsview import (
        BarChart,
        BarsPicture,
        WeekChart,
        WeekPicture,
        bar,
        charts,
        tools_parts,
        work_parts,
    )

    app = in_demo
    async with app.run_test(size=(160, 60)) as pilot:
        screen = await open_stats(app, pilot)
        await pilot.press("right", "right")
        await pilot.pause(0.3)
        parts = charts(work_parts(screen.report, screen.sessions, screen.accent))
        week = next(p for p in parts if isinstance(p, WeekChart))
        days = next(p for p in parts if isinstance(p, BarChart))
        shown = screen.query_one(WeekPicture)
        assert shown.picture is None
        assert shown.render().plain.split("\n") == [week.tiles(day, screen.accent).plain for day in range(7)]
        bars = screen.query_one("#work-scroll").query_one(BarsPicture)
        assert bars.render().plain.split("\n") == [bar(value, max(days.values)) for value in days.values]
        tools = next(p for p in charts(tools_parts(screen.report, screen.sessions, screen.accent))
                     if isinstance(p, BarChart))
        shown = screen.query_one("#tools-scroll").query_one(BarsPicture)
        assert shown.render().plain.split("\n") == [bar(v, max(tools.values), 20) for v in tools.values]


async def test_scrolled_partly_out_of_sight_the_part_in_sight_is_shown_and_under_a_dialog_the_blocks(
        in_demo, monkeypatch):
    from tabmancer.keysview import KeysScreen
    from tabmancer.statsview import WeekPicture

    monkeypatch.setattr(sixel, "_terminal", sixel.Terminal(bitart.WT_CELL))
    app = in_demo
    async with app.run_test(size=(160, 40)) as pilot:
        screen = await open_stats(app, pilot)
        await pilot.press("right", "right")
        await pilot.pause(0.3)
        week = screen.query_one(WeekPicture)
        scroll = screen.query_one("#work-scroll")

        async def sent():
            """What the host does after each update Textual writes (not written in a test: headless)."""
            app.send_pictures(None)
            await pilot.pause(0.2)

        await sent()
        x = week.picture.place()[0]
        assert week.picture.seen and week.drawn[-4:] == (0, 0, 720, 138)  # all of it
        scroll.scroll_to(y=week.region.y - scroll.content_region.y + 3, animate=False)  # its top three rows above
        await pilot.pause(0.3)
        await sent()
        assert week.picture.seen and week.picture.place() == (x, scroll.content_region.y, 72, 4)  # the rest in sight
        assert week.drawn[-4:] == (0, 60, 720, 78)  # the picture of the rows in sight, from the fourth
        assert week.in_sight() and str(week.render()) == ""
        app.push_screen(KeysScreen())
        await pilot.pause(0.3)
        await sent()
        assert not week.picture.seen and not week.in_sight() and "██" in week.render().plain  # the blocks under it
