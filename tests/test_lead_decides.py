"""A team whose lead decides: it starts alone, reads the goal and adds the members it needs, up to
a limit, with `tabmancer team add`, the one command it may run without asking."""

from __future__ import annotations

from conftest import role_of

from tabmancer import cli, teams


def deciding(tmp_path, most=3) -> teams.Team:
    folder = tmp_path / "shop"
    folder.mkdir(exist_ok=True)
    return teams.new_team("shop", str(folder), "Add a checkout", teams.parse_members("lead @opus", lead_ok=True),
                          decide=most)


def test_the_lead_is_told_to_make_the_team_and_may_run_only_the_add_command(tmp_path):
    team = deciding(tmp_path)
    lead = team.lead
    argv = teams.launch(team, lead).argv
    tools = next(a for a in argv if a.startswith("--allowedTools="))
    assert tools == (f"--allowedTools=SendMessage,ListAgents,Bash(tabmancer team start {team.name}:*),"
                     f"Bash(tabmancer team add {team.name}:*)")
    role = role_of(argv)
    assert 'tabmancer team add shop "name: area @model @effort; name: area"' in role and "at most 3" in role
    assert "There are no other members yet" in role
    assert "tabmancer team add shop" in argv[-1]  # its first prompt: make the team, then hand out work
    fixed = teams.new_team("fixed", str(tmp_path), "goal", teams.parse_members("api: x"))
    for member in fixed.members:  # a line-up given: nobody adds members unasked; the lead may start closed ones
        tools = next(a for a in teams.launch(fixed, member).argv if a.startswith("--allowedTools="))
        assert tools == "--allowedTools=SendMessage,ListAgents" + (
            f",Bash(tabmancer team start {fixed.name}:*)" if member.lead else "")


def test_members_join_up_to_the_limit_and_are_kept(fake_home, tmp_path):
    team = deciding(tmp_path, most=2)
    teams.save({team.name: team})
    added, note = teams.add_members(team, "api: endpoints @sonnet; ui: screens; docs: the guide")
    assert [(m.name, m.model) for m in added] == [("api", "sonnet"), ("ui", "")]
    assert "docs did not join" in note
    assert [m.name for m in teams.load()["shop"].members] == ["lead", "api", "ui"]
    added, note = teams.add_members(teams.load()["shop"], "api: again")
    assert not added and "already on the team: api" in note


def test_the_add_command_opens_their_tabs_and_says_whom_to_message(fake_home, tmp_path, monkeypatch, capsys):
    opened = []
    monkeypatch.setattr(cli, "open_tabs", lambda launches: opened.extend(launches) or [])
    team = deciding(tmp_path)
    teams.save({team.name: team})
    assert cli.add_to_team("nosuch", "api: x") == 1 and "no team called nosuch" in capsys.readouterr().out
    assert cli.add_to_team("shop", "api: the endpoints @sonnet; ui: the screens") == 0
    said = capsys.readouterr().out
    assert "shop-api (the endpoints, sonnet), shop-ui (the screens)" in said and "SendMessage" in said
    assert [launch.title for launch in opened] == ["shop: api", "shop: ui"]
    assert "Introduce yourself to shop-lead" in opened[0].argv[-1]
    role = role_of(opened[1].argv)
    assert "shop-api" in role and "shop-lead (orchestrator)" in role  # the newcomer knows the others
