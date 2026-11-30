"""The terminal dashboard's part of test_teams_lock.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from conftest import wait_until
from test_teams_lock import TAKEN

from tabmancer import config, teams


async def test_the_dashboards_T_says_why_a_team_was_not_made(fake_home, tmp_path, monkeypatch):
    """Ctrl+S with another tabmancer changing the teams, then with a team of that name made meanwhile: not
    made, said, nothing opened, the other team kept; the names in use are read with a short wait."""
    from tabmancer import app as app_module
    from tabmancer.app import SessionPicker
    from tabmancer.teamview import NewTeamDialog

    opened = []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    loads: list[int | None] = []
    real_load = teams.load
    monkeypatch.setattr(teams, "load", lambda tries=None: loads.append(tries) or real_load(tries))
    folder = tmp_path / "shop"
    folder.mkdir()
    other = teams.new_team("shop", str(folder), "Another window's goal", teams.parse_members("docs: z"))
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_until(pilot, lambda: app.sessions)

        async def make_shop() -> None:
            await pilot.press("T")  # no teams yet: straight to a new one
            await wait_until(pilot, lambda: isinstance(app.screen, NewTeamDialog))
            dialog = app.screen
            dialog.query_one("#team-name").value = "shop"
            dialog.query_one("#team-folder").value = str(folder)
            dialog.query_one("#team-goal").text = "Add a checkout"

        def said(words: str) -> bool:
            return any(str(n.message) == words for n in app._notifications)

        await make_shop()
        assert config.UI_TRIES in loads  # the names in use, read on the UI thread
        with config.locked(teams.FILE):
            await pilot.press("ctrl+s")
            await wait_until(pilot, lambda: not isinstance(app.screen, NewTeamDialog))
        assert said(teams.not_saved_words("shop was not made", config.Busy("held")))
        assert teams.load() == {} and opened == []
        await make_shop()
        teams.put(other)  # made meanwhile, elsewhere
        await pilot.press("ctrl+s")
        await wait_until(pilot, lambda: said(TAKEN))
        assert teams.load() == {"shop": other} and opened == []
