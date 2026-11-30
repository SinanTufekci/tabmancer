"""The terminal dashboard's part of test_team_background.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from conftest import team_preview, wait_until
from test_new_team_tui import Host
from test_team_background import a_team
from textual.widgets import Input, Static, TextArea

from tabmancer import app as app_module
from tabmancer import teams
from tabmancer.app import SessionPicker
from tabmancer.teamview import NewTeamDialog


async def test_ctrl_b_in_the_dialog_runs_the_members_in_the_background(tmp_path):
    folder = tmp_path / "shop"
    folder.mkdir()
    dialog = NewTeamDialog(str(folder), set())
    host = Host(dialog)
    async with host.run_test(size=(120, 40)) as pilot:
        await pilot.pause(0.2)
        dialog.query_one("#team-name", Input).value = "shop"
        dialog.query_one("#team-goal", TextArea).text = "Add a checkout"
        await pilot.pause(0.1)
        assert "Opens 4 tabs" in team_preview(dialog)
        await pilot.press("ctrl+b")
        shown = team_preview(dialog)
        assert "Starts 3 in the background" in shown and "then opens a tab for shop-lead" in shown
        assert "● the members in the background" in str(dialog.query_one("#team-where", Static).render())
        await pilot.press("ctrl+s")
        await pilot.pause(0.1)
    assert isinstance(host.result, teams.Team) and host.result.background


async def test_the_members_start_in_the_background_before_the_leads_tab(fake_home, tmp_path, monkeypatch):
    order: list[tuple[str, str]] = []
    monkeypatch.setattr(app_module, "run_in_background",
                        lambda launch: order.append(("bg", launch.title)) or "started")
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: order.extend(("tab", x.title) for x in launches) or [])
    team = a_team(tmp_path)
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await pilot.pause(0.2)
        app.open_team(team, teams.start(team, {}))
        await wait_until(pilot, lambda: len(order) == 3)
    assert order == [("bg", "shop: api"), ("bg", "shop: ui"), ("tab", "shop: lead")]
