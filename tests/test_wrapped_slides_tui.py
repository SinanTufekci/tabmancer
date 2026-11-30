"""The terminal dashboard's part of test_wrapped_slides.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from datetime import date

import pytest
from conftest import wait_until

from tabmancer import card, wrapped


@pytest.fixture
def in_demo(tmp_path, monkeypatch):
    """The demo dashboard, with the demo's stand-ins in place."""
    from tabmancer import demo

    monkeypatch.setenv("CODEX_HOME", "restored after the test")  # prepare() sets it too
    live = demo.prepare(tmp_path)
    app = demo.picker()
    for module, name, value in demo.stand_ins(tmp_path, live, app.told):
        monkeypatch.setattr(module, name, value)
    return app


async def test_the_screen_goes_through_slides_periods_and_saves_one_moving(in_demo, monkeypatch, tmp_path):
    from tabmancer.wrappedview import CardPicture, WrappedScreen

    saved = []
    monkeypatch.setattr(card, "save_data", lambda data, name, folder=None: saved.append((data[:6], name)) or
                        tmp_path / name)
    monkeypatch.setattr(wrapped, "moving", lambda week, accent, shape, slide, names=False, **_: b"GIF89a" + slide.encode())
    app = in_demo
    async with app.run_test(size=(160, 50)) as pilot:
        await wait_until(pilot, lambda: app.token_report is not None)
        await pilot.press("W")
        await pilot.pause(0.3)
        screen = app.screen
        assert isinstance(screen, WrappedScreen) and screen.period == 7 and screen.slide == "you"
        picture = screen.query_one(CardPicture)
        await pilot.press("right")
        assert screen.slide == "tokens" and picture.slide == "tokens"
        assert "the tokens" in screen.query_one("#wrapped-about").render().plain
        await pilot.press("n")
        assert screen.names and picture.names and "n leaves it off" in screen.query_one("#wrapped-about").render().plain
        await pilot.press("2")
        await wait_until(pilot, lambda: not screen.counting)
        assert screen.period == 30 and screen.week.days == 30 and picture.week is screen.week
        assert "month" in screen.query_one("#wrapped-title").render().plain
        await pilot.press("3")
        await wait_until(pilot, lambda: not screen.counting)
        assert screen.period == 0 and screen.week.whole
        await pilot.press("g")
        await wait_until(pilot, lambda: saved)
        assert saved == [(b"GIF89a", f"claude-code-wrapped-{date.today().isoformat()}-all-time-tokens.gif")]


async def test_the_picture_follows_the_slide_the_shape_the_names_and_the_period(in_demo, monkeypatch):
    from tabmancer import bitart, sixel
    from tabmancer.wrappedview import CardPicture

    monkeypatch.setattr(sixel, "_terminal", sixel.Terminal(bitart.WT_CELL))
    app = in_demo
    async with app.run_test(size=(160, 50)) as pilot:
        await wait_until(pilot, lambda: app.token_report is not None)
        await pilot.press("W")
        await pilot.pause(0.3)
        shown = app.screen.query_one(CardPicture)
        seen = [shown.picture.data]
        # a slide, the story shape, on to the tools slide (the one the top project's name is on), the names, the month
        for key in ("right", "f", "right", "right", "right", "n", "2"):
            await pilot.press(key)
            await wait_until(pilot, lambda: not app.screen.counting)
            assert shown.drawn is not None and shown.drawn[0] == shown.picture_key(), key  # not the last one's
            assert shown.picture.data != seen[-1], key
            seen.append(shown.picture.data)


async def test_a_card_larger_than_the_room_is_in_words_with_no_picture_over_them(in_demo, monkeypatch):
    from tabmancer import bitart, sixel
    from tabmancer.wrappedview import CardPicture

    monkeypatch.setattr(sixel, "_terminal", sixel.Terminal(bitart.WT_CELL))
    app = in_demo
    async with app.run_test(size=(120, 40)) as pilot:  # the story card needs more rows than this has
        await wait_until(pilot, lambda: app.token_report is not None)
        await pilot.press("W")
        await pilot.pause(0.3)
        shown = app.screen.query_one(CardPicture)
        assert shown.unit() == 2 and shown.picture.data.startswith("\x1bP")  # the wide card fits
        await pilot.press("f")
        await pilot.pause(0.2)
        assert shown.unit() == 0 and shown.picture.data == ""  # no clipped card sent over the words
        assert "larger than this window" in shown.render().plain
        await pilot.press("f")  # and back: the picture comes again
        await pilot.pause(0.2)
        assert shown.unit() == 2 and shown.picture.data.startswith("\x1bP")
