"""The terminal dashboard's part of test_roles.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from conftest import wait_until as until
from textual.app import App
from textual.widgets import Input, Static, TextArea

from tabmancer import summarize, teams
from tabmancer.teamview import NewTeamDialog, RoleDialog


class Host(App):
    def __init__(self, dialog: NewTeamDialog) -> None:
        super().__init__()
        self.dialog = dialog

    def on_mount(self) -> None:
        self.push_screen(self.dialog)


async def test_ctrl_r_writes_a_suggested_line_up_and_ctrl_g_shows_a_role(tmp_path, monkeypatch):
    asked = []

    def answer(prompt, model, timeout=180, effort=""):
        asked.append((model, effort))
        return ("Team size: 2, because the pages and the index are separate parts.\n"
                "web: the pages [src/web] @sonnet @high\nsearch: the index [src/search] @sonnet @medium")

    monkeypatch.setattr(summarize, "ask", answer)
    dialog = NewTeamDialog(str(tmp_path), set())
    notes = []
    real_notify = dialog.notify
    monkeypatch.setattr(dialog, "notify", lambda message, **kw: notes.append(message) or real_notify(message, **kw))
    async with Host(dialog).run_test(size=(120, 30)) as pilot:
        await pilot.pause(0.2)
        await pilot.press("ctrl+r")  # no goal yet: nothing is asked
        await pilot.pause(0.1)
        assert not asked and not dialog.asking
        dialog.query_one("#team-name", Input).value = "docs"
        dialog.query_one("#team-goal", TextArea).text = "Search on the docs site"
        await pilot.press("ctrl+r")
        await until(pilot, lambda: "web: the pages" in dialog.query_one("#team-members", TextArea).text)
        assert asked == [("", "medium")]  # your default model, a medium effort
        assert "Team size" not in dialog.query_one("#team-members", TextArea).text
        assert notes[-1].startswith("Claude suggests 2 members, as peers — because the pages and the index are "
                                    "separate parts. Change what you like")  # the size, and why
        assert dialog.peers() and "Nobody leads" in str(dialog.query_one("#team-preview", Static).render())
        box = dialog.query_one("#team-members", TextArea)
        box.focus()
        box.move_cursor((1, 0))  # the search line
        await pilot.press("ctrl+g")
        await until(pilot, lambda: isinstance(dialog.app.screen, RoleDialog))
        shown = dialog.app.screen
        assert shown.member.name == "search"
        role = str(shown.query_one("#role-text Static").render())
        assert "one of the peers" in role and "Yours to edit: src/search" in role
        await pilot.press("escape")
        await until(pilot, lambda: dialog.app.screen is dialog)


async def test_where_the_lead_decides_ctrl_r_suggests_how_many_it_may_pick(tmp_path, monkeypatch):
    monkeypatch.setattr(summarize, "ask", lambda prompt, model, timeout=180, effort="": (
        "Team size: 3, because the endpoints, the pages and the tests can go on at once.\n"
        "lead: plans @opus @xhigh\napi: endpoints\nweb: pages\ntests: e2e"))
    notes = []
    dialog = NewTeamDialog(str(tmp_path), set())
    monkeypatch.setattr(dialog, "notify", lambda message, **kw: notes.append(message))
    async with Host(dialog).run_test(size=(120, 30)) as pilot:
        await pilot.pause(0.2)
        dialog.query_one("#team-name", Input).value = "shop"
        dialog.query_one("#team-goal", TextArea).text = "Add a checkout"
        dialog.template = dialog.lineups.index(teams.DECIDE) - 1
        dialog.action_template()  # to lead decides: the lead line alone
        assert dialog.deciding()
        box = dialog.query_one("#team-members", TextArea).text
        dialog.query_one("#team-most", Input).value = "7"
        await pilot.press("ctrl+r")
        await until(pilot, lambda: not dialog.asking and notes)
        assert dialog.query_one("#team-most", Input).value == "3"  # the size, as its limit
        assert dialog.query_one("#team-members", TextArea).text == box and dialog.deciding()  # still the lead's pick
        assert notes[-1].startswith("Claude suggests at most 3 members — because the endpoints, the pages and the "
                                    "tests can go on at once. The lead picks them")


async def test_a_failed_suggestion_leaves_the_box_and_says_why(tmp_path, monkeypatch):
    def fail(prompt, model, timeout=180, effort=""):
        raise summarize.SummaryError("You've hit your limit")

    monkeypatch.setattr(summarize, "ask", fail)
    notes = []
    dialog = NewTeamDialog(str(tmp_path), set())
    monkeypatch.setattr(dialog, "notify", lambda message, **kw: notes.append(message))
    async with Host(dialog).run_test(size=(120, 30)) as pilot:
        await pilot.pause(0.2)
        before = dialog.query_one("#team-members", TextArea).text
        dialog.query_one("#team-goal", TextArea).text = "Anything"
        await pilot.press("ctrl+r")
        await until(pilot, lambda: not dialog.asking and notes)
        assert dialog.query_one("#team-members", TextArea).text == before
        assert notes == ["No line-up suggested: You've hit your limit"]
