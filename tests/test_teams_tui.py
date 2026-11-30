"""The terminal dashboard's part of test_teams.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from conftest import box_has_focus, wait_until
from test_teams import team

from tabmancer import app as app_module
from tabmancer import teams


def test_a_message_flies_along_the_wires(tmp_path):
    from tabmancer.teamview import TeamGraph

    made = team(tmp_path)
    graph = TeamGraph(made, "#d97757")
    places, rows = graph.layout_boxes(100)
    assert rows == [["api", "ui"]] and places["lead"][1] == 0 and places["api"][1] == places["ui"][1]
    down = graph.path("lead", "api", places)
    up = graph.path("api", "lead", places)
    across = graph.path("api", "ui", places)
    assert down == up[::-1] and down[0][1] < down[-1][1]
    assert across[0][0] < across[-1][0] and len({y for _, y in across}) <= 3
    assert graph.path("you", "api", places) == []


async def test_the_dashboard_creates_a_team_and_shows_it(fake_home, tmp_path, monkeypatch):
    from tabmancer.app import SessionPicker
    from tabmancer.newsessions import NewSessions
    from tabmancer.teamview import NewTeamDialog, TeamScreen

    opened = []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    folder = tmp_path / "shop"
    folder.mkdir()
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_until(pilot, lambda: app.sessions)
        await pilot.press("T")  # no teams yet: straight to a new one
        assert isinstance(app.screen, NewTeamDialog)
        dialog = app.screen
        await box_has_focus(pilot, app)
        assert dialog.focused.id == "team-name"
        await pilot.press("s", "h")  # letters go into the box, not to the dashboard's s and h
        assert dialog.query_one("#team-name").value == "sh" and app.screen is dialog
        await pilot.press("enter")  # Enter goes on to the next box: nothing is created yet
        assert dialog.focused.id == "team-folder" and app.screen is dialog
        await pilot.press("tab", "tab")  # so does Tab
        assert dialog.focused.id == "team-members"
        await pilot.press("shift+tab")
        assert dialog.focused.id == "team-goal"
        dialog.query_one("#team-name").value = "shop"
        dialog.query_one("#team-folder").value = str(folder)
        dialog.query_one("#team-goal").text = "Add a checkout"
        await pilot.press("ctrl+s")
        await wait_until(pilot, lambda: isinstance(app.screen, TeamScreen))  # a loaded machine takes a while
        assert isinstance(app.screen, TeamScreen)
        assert [launch.title for launch in opened] == ["shop: api", "shop: ui", "shop: tests", "shop: lead"]
        assert "shop" in teams.load()
        await pilot.press("n")  # the dashboard's keys stay behind the team view
        assert not isinstance(app.screen, NewSessions)
        await pilot.press("right", "right")
        assert app.screen.graph.selected_member().name == "ui"
        opened.clear()
        await pilot.press("enter")  # not open: open it
        assert [launch.title for launch in opened] == ["shop: ui"]
        await pilot.press("escape")
        assert not isinstance(app.screen, TeamScreen)
