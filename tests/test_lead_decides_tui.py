"""The terminal dashboard's part of test_lead_decides.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from conftest import team_preview, wait_until
from test_lead_decides import deciding
from textual.app import App
from textual.widgets import Input, Static, TextArea

from tabmancer import app as app_module
from tabmancer import teams
from tabmancer.teamview import NewTeamDialog, TeamScreen


class Host(App):
    def __init__(self, dialog: NewTeamDialog) -> None:
        super().__init__()
        self.dialog, self.result = dialog, None

    def on_mount(self) -> None:
        self.push_screen(self.dialog, lambda team: setattr(self, "result", team))


async def test_the_dialog_offers_the_lead_deciding_with_a_limit(tmp_path):
    dialog = NewTeamDialog(str(tmp_path), set())
    host = Host(dialog)
    async with host.run_test(size=(120, 40)) as pilot:
        await pilot.pause(0.2)
        assert not dialog.query_one("#team-most-row").display  # a line-up given: no limit to set
        for _ in range(len(teams.TEMPLATES) + len(teams.PEER_TEMPLATES)):  # past the ready-made line-ups
            await pilot.press("ctrl+t")
        assert "● lead decides" in str(dialog.query_one("#team-lineup", Static).render())
        assert dialog.query_one("#team-members", TextArea).text == "lead: " + teams.LEAD_FOCUS
        assert dialog.query_one("#team-most-row").display
        dialog.query_one("#team-name", Input).value = "shop"
        dialog.query_one("#team-goal", TextArea).text = "Add a checkout"
        dialog.query_one("#team-most", Input).value = "6"
        await pilot.pause(0.1)
        preview = team_preview(dialog)
        assert preview.startswith("Opens 1 tab in") and "adds up to 6 members itself" in preview
        await pilot.press("ctrl+s")
        await pilot.pause(0.1)
        assert host.result.decide == 6 and [m.name for m in host.result.members] == ["lead"]


async def test_written_members_mean_a_line_up_of_your_own(tmp_path):
    dialog = NewTeamDialog(str(tmp_path), set())
    async with Host(dialog).run_test(size=(120, 40)) as pilot:
        await pilot.pause(0.2)
        for _ in range(len(teams.TEMPLATES) + len(teams.PEER_TEMPLATES)):  # to lead decides
            await pilot.press("ctrl+t")
        assert dialog.deciding()
        dialog.query_one("#team-members", TextArea).text += "\napi: endpoints"
        await pilot.pause(0.1)
        assert not dialog.query_one("#team-most-row").display and not dialog.deciding()


async def test_the_team_view_shows_members_the_lead_adds(fake_home, tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: [])
    team = deciding(tmp_path)
    teams.save({team.name: team})

    class Viewer(App):
        def on_mount(self) -> None:
            self.push_screen(TeamScreen(team, "#d97757"))

    viewer = Viewer()
    async with viewer.run_test(size=(150, 44)) as pilot:
        await pilot.pause(0.3)
        screen = viewer.screen
        assert [m.name for m in screen.graph.order] == ["lead"]
        assert "the lead picks up to 3 members" in str(screen.query_one("#team-head", Static).render())
        teams.add_members(teams.load()["shop"], "api: endpoints; ui: screens")  # from the lead's tab
        await wait_until(pilot, lambda: len(screen.graph.order) == 3)
        assert [m.name for m in screen.graph.order] == ["lead", "api", "ui"]
