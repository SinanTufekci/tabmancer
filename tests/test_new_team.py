"""The new-team dialog: the line-up one member a line, a model per member, what will open shown
as you type, and the project folder completed from the folders you have worked in."""

from __future__ import annotations

from tabmancer import teams


def test_a_model_per_member_and_a_lead_line_of_its_own():
    lineup = "lead @opus\napi: the endpoints @sonnet\nmail: write to admin@host\ntests @claude-haiku-5-5"
    members = teams.parse_members(lineup, lead_ok=True)
    assert [(m.name, m.focus, m.lead, m.model) for m in members] == [
        ("lead", teams.LEAD_FOCUS, True, "opus"), ("api", "the endpoints", False, "sonnet"),
        ("mail", "write to admin@host", False, ""),  # an @ inside the words is not a model
        ("tests", "", False, "claude-haiku-5-5")]
    assert [m.name for m in teams.parse_members(lineup)] == ["api", "mail", "tests"]  # adding members: no lead
    team = teams.new_team("shop", ".", "goal", members)
    assert team.members[0].lead and team.members[0].model == "opus"
    argv = teams.launch(team, team.members[1]).argv
    assert argv[argv.index("--model") + 1] == "sonnet"
    assert "--model" not in teams.launch(team, team.members[2]).argv  # none given: Claude Code's default
    plain = teams.new_team("shop", ".", "goal", teams.parse_members("api: x"))
    assert plain.members[0].lead and plain.members[0].focus == teams.LEAD_FOCUS  # the lead is always there


def test_models_are_kept_with_the_team(fake_home):
    team = teams.new_team("shop", ".", "goal", teams.parse_members("lead @opus\napi: x @sonnet", lead_ok=True))
    teams.save({team.name: team})
    again = teams.load()["shop"]
    assert [(m.name, m.model) for m in again.members] == [("lead", "opus"), ("api", "sonnet")]
