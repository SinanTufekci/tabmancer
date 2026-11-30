"""The terminal dashboard's part of test_picks.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from conftest import box_has_focus
from conftest import wait_until as until

from tabmancer import app as app_module
from tabmancer import newsessions, picks
from tabmancer.app import SessionPicker
from tabmancer.newsessions import NewSessions
from tabmancer.picks import Pick


async def test_the_new_team_dialog_keeps_its_keys_on_a_120x30_screen(fake_home):
    # A second help line under the members box once pushed the keys off the bottom.
    from tabmancer.teamview import NewTeamDialog

    app = SessionPicker(days=14)
    async with app.run_test(size=(120, 30)) as pilot:
        await until(pilot, lambda: bool(app.sessions))
        app.push_screen(NewTeamDialog(str(fake_home), set()))
        await until(pilot, lambda: isinstance(app.screen, NewTeamDialog))
        await pilot.pause(0.2)
        hint = app.screen.query_one(".hint")
        assert "Ctrl+S" in str(hint.render()) and 0 < hint.region.bottom <= 30


async def test_the_n_dialog_picks_a_model_and_an_effort(fake_home, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    folder = tmp_path / "api"
    folder.mkdir()
    monkeypatch.setattr(newsessions, "projects", lambda sessions: [newsessions.Project(str(folder))])
    app = SessionPicker(days=14)
    async with app.run_test(size=(120, 30)) as pilot:
        await until(pilot, lambda: bool(app.sessions))
        await pilot.press("n")
        await until(pilot, lambda: isinstance(app.screen, NewSessions))
        await box_has_focus(pilot, app)
        dialog = app.screen
        words = dialog.query_one("#new-pick-words")
        assert "settings pick" in str(words.render())  # nothing picked: nothing is passed
        await pilot.press("space", "tab", "tab")  # tick the folder; past the first message to Model
        assert dialog.focused.id == "new-model"
        await pilot.press("right", "right")  # your default -> opus -> sonnet
        assert "sonnet: about half" in str(words.render())
        await pilot.press("tab", "left")  # Effort: your default -> max (it goes round)
        assert "max: as deep" in str(words.render())
        await pilot.press("left", "left")  # max -> xhigh -> high
        # Everything fits a 120x30 window: the keys line is still on screen.
        assert dialog.query_one(".hint").region.bottom <= 30
        await pilot.press("enter")
        await until(pilot, lambda: len(opened) == 1)
    launch = opened[0]
    assert (launch.model, launch.effort) == ("sonnet", "high") and launch.argv[1] == "--session-id"
    assert picks.recall(launch.new_id) == Pick("sonnet", "high", picks.NO_CAP)
