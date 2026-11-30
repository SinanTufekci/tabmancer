"""The terminal dashboard's part of test_wrapped.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from datetime import date

from conftest import wait_until

from tabmancer import card, wrapped


async def test_w_shows_the_card_in_pixels_saves_and_copies_it(fake_home, monkeypatch):
    from tabmancer import bitart, sixel
    from tabmancer.app import SessionPicker
    from tabmancer.wrappedview import CardPicture, WrappedScreen

    monkeypatch.setattr(sixel, "_terminal", sixel.Terminal(bitart.WT_CELL))
    saved, copied = [], []
    monkeypatch.setattr(card, "save", lambda canvas, name, folder=None: saved.append((canvas.width, name)) or name)
    monkeypatch.setattr(card, "copy_picture", lambda canvas: copied.append(canvas.height) or True)
    app = SessionPicker(days=14)
    async with app.run_test(size=(160, 50)) as pilot:
        await wait_until(pilot, lambda: app.token_report is not None)
        await pilot.press("W")
        await pilot.pause(0.3)
        assert isinstance(app.screen, WrappedScreen)
        shown = app.screen.query_one(CardPicture)
        assert shown.unit() >= 2 and shown.picture.data.startswith("\x1bP") and str(shown.render()) == ""
        today = date.today().isoformat()
        assert app.screen.slide == "you"  # the slides start with who you were
        await pilot.press("s", "c")
        await pilot.pause(0.1)
        assert saved == [(1200, f"claude-code-wrapped-{today}-you.png")] and copied == [675]
        await pilot.press("left")  # round to the last slide: the card that sums it up
        await pilot.pause(0.1)
        assert app.screen.slide == "summary" and shown.slide == "summary"
        await pilot.press("s")
        await pilot.pause(0.1)
        assert saved[-1] == (1200, f"claude-code-wrapped-{today}.png")
        await pilot.press("right", "right")
        assert app.screen.slide == "tokens"
        await pilot.press("escape")
        assert not isinstance(app.screen, WrappedScreen)


async def test_f_turns_the_card_to_a_story_and_p_takes_it_where_it_is_shared(fake_home, monkeypatch):
    from tabmancer import bitart, share, sixel
    from tabmancer.app import SessionPicker
    from tabmancer.wrappedview import CardPicture, ShareMenu, WrappedScreen

    monkeypatch.setattr(sixel, "_terminal", sixel.Terminal(bitart.WT_CELL))
    saved, copied, pages, shown = [], [], [], []
    monkeypatch.setattr(card, "save", lambda canvas, name, folder=None: saved.append((canvas.height, name)) or
                        fake_home / name)
    monkeypatch.setattr(card, "copy_picture", lambda canvas: copied.append(canvas.height) or True)
    monkeypatch.setattr(share, "open_page", pages.append)
    monkeypatch.setattr(share, "reveal", shown.append)
    app = SessionPicker(days=14)
    async with app.run_test(size=(160, 50)) as pilot:
        await wait_until(pilot, lambda: app.token_report is not None)
        await pilot.press("W")
        await pilot.pause(0.3)
        screen = app.screen
        assert isinstance(screen, WrappedScreen)
        await pilot.press("left")  # the card that sums it up
        await pilot.press("f")  # the story: 640 design pixels down, too tall for 50 rows at three a pixel
        picture = screen.query_one(CardPicture)
        assert screen.shape == "story" and picture.shape == "story" and 0 < picture.unit() < 3
        await pilot.press("s")
        await pilot.pause(0.1)
        assert saved[-1] == (1920, f"claude-code-wrapped-{date.today().isoformat()}-story.png")
        await pilot.press("p")
        await pilot.pause(0.2)
        assert isinstance(app.screen, ShareMenu) and "#ClaudeCodeWrapped" in str(app.screen.query_one("#share-words").render())
        await pilot.press("x")  # X: the wide card, whatever the screen shows, and a new post with the words
        await pilot.pause(0.2)
        assert app.screen is screen and saved[-1][0] == 675 and copied[-1] == 675
        assert pages[-1].startswith("https://x.com/intent/post?text=My+week+with+Claude+Code") and not shown
        await pilot.press("p", "i")  # Instagram: the story card, its folder shown, instagram.com
        await pilot.pause(0.2)
        assert saved[-1][0] == 1920 and pages[-1] == "https://www.instagram.com/" and shown


async def test_without_pixels_the_card_is_its_numbers_in_words(fake_home):
    from tabmancer.app import SessionPicker
    from tabmancer.wrappedview import CardPicture

    app = SessionPicker(days=14)
    async with app.run_test(size=(160, 50)) as pilot:
        await wait_until(pilot, lambda: app.token_report is not None)
        await pilot.press("W")
        await pilot.pause(0.3)
        words = app.screen.query_one(CardPicture).render().plain
        assert "CLAUDE CODE WRAPPED" in words and "side by side" in words and "s saves it" in words


async def test_on_friday_the_dashboard_says_the_week_is_ready_once(fake_home, monkeypatch):
    from tabmancer.app import SessionPicker

    told = []
    monkeypatch.setattr(wrapped, "due", lambda now=None: not told)
    monkeypatch.setattr(wrapped, "told", lambda now=None: told.append(True))
    app = SessionPicker(days=14)
    async with app.run_test(size=(160, 50)) as pilot:
        await pilot.pause(0.2)
        app.tell_wrapped()
        app.tell_wrapped()
        await pilot.pause(0.1)
        notes = [n.message for n in app._notifications if "Wrapped" in n.message]
        assert told == [True] and len(notes) == 1 and "W shows it" in notes[0]


async def test_a_session_opened_again_from_the_dashboard_is_noted_for_the_card(fake_home):
    from tabmancer.app import SessionPicker
    from tabmancer.launch import Launch, Mode

    app = SessionPicker(days=14)
    async with app.run_test(size=(160, 50)) as pilot:
        await pilot.pause(0.2)
        app.open_sessions([Launch("one", str(fake_home), Mode.AUTO, "one"),
                           Launch("fresh", str(fake_home), Mode.NEW, "")])
        await pilot.pause(0.1)
    assert [(e["session"], e["how"]) for e in wrapped.opened_sessions()] == [("one", "auto")]  # not a new one
