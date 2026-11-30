"""The terminal dashboard's part of test_worktrees.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from conftest import team_preview
from test_worktrees import repository
from textual.app import App
from textual.widgets import Input, Static, TextArea

from tabmancer.teamview import NewTeamDialog


class Host(App):
    def __init__(self, dialog: NewTeamDialog) -> None:
        super().__init__()
        self.dialog, self.result = dialog, None

    def on_mount(self) -> None:
        self.push_screen(self.dialog, lambda team: setattr(self, "result", team))


async def test_ctrl_o_gives_the_members_worktrees_in_a_repository_only(tmp_path):
    plain, top = tmp_path / "plain", repository(tmp_path / "repo")
    plain.mkdir()
    dialog = NewTeamDialog(str(plain), set())
    host = Host(dialog)
    async with host.run_test(size=(120, 30)) as pilot:
        await pilot.pause(0.2)
        dialog.query_one("#team-name", Input).value = "shop"
        dialog.query_one("#team-goal", TextArea).text = "Add a checkout"
        await pilot.press("ctrl+o")
        await pilot.pause(0.1)
        assert "[x] own git worktrees" in str(dialog.query_one("#team-where", Static).render())
        assert "for worktrees, the top folder of a git repository" in str(dialog.query_one("#team-preview",
                                                                                             Static).render())
        assert dialog.query_one(".hint").region.bottom <= 30
        dialog.query_one("#team-folder", Input).value = str(top)
        await pilot.pause(0.1)
        assert team_preview(dialog).startswith("Opens 4 tabs")
        # An earlier team "shop" left its worktrees: a fresh member would start in the old one's.
        (top / ".claude" / "worktrees" / "shop-api").mkdir(parents=True)
        dialog.query_one("#team-name", Input).value = "shop "  # a change, to look again
        await pilot.pause(0.1)
        assert "an earlier team shop left its worktrees" in team_preview(dialog)
        dialog.query_one("#team-name", Input).value = "shop2"
        await pilot.pause(0.1)
        assert team_preview(dialog).startswith("Opens 4 tabs")
        await pilot.press("ctrl+s")
        await pilot.pause(0.1)
    assert host.result.worktrees and host.result.name == "shop2"
