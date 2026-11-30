"""A team of peers: no lead, each member on a topic of its own, you talking to each, and the members
telling each other what touches the other's work. Made by leaving the lead line out."""

from __future__ import annotations

from datetime import datetime, timedelta

from conftest import role_of

from tabmancer import teams


def pair(folder) -> teams.Team:
    team = teams.new_team("docs", str(folder), "Ship the docs site",
                          teams.parse_members("api: the API reference @sonnet\nweb: the site's pages", lead_ok=True),
                          peers=True)
    team.created = (datetime.now() - timedelta(hours=1)).isoformat(timespec="seconds")  # before its sessions
    return team


def test_peers_have_no_lead_and_each_starts_on_its_own_part(tmp_path):
    team = pair(tmp_path)
    assert team.lead is None and team.peers and [m.name for m in team.ordered] == ["api", "web"]
    api, web = team.members
    argv = teams.launch(team, api).argv
    role = role_of(argv)
    assert "one of the peers" in role and "Nobody leads" in role and "docs-web (the site's pages)" in role
    assert "orchestrator" not in role and "--allowedTools=SendMessage,ListAgents" in argv
    assert argv[-1].startswith("Goal: Ship the docs site Your part: the API reference.")  # it starts by itself
    assert teams.from_tabmancer(team, argv[-1])  # ...and that prompt is not taken for yours
    assert [launch.title for launch in teams.start(team, {})] == ["docs: api", "docs: web"]
    team.background = True  # never for peers: you talk to each of them
    assert not any(teams.in_background(team, launch) for launch in teams.start(team, {}))
    hello = teams.joining(team, [web])[0].argv[-1]
    assert hello.startswith("You just joined the team docs. Introduce yourself to the others (docs-api)")
    assert "leave it out" in teams.left_note(team, "old") and "tell the others" in teams.goal_note(team)
    teams.save({"docs": team})
    again = teams.load()["docs"]
    assert again.lead is None and [(m.name, m.model) for m in again.members] == [("api", "sonnet"), ("web", "")]


def test_a_lead_line_still_makes_a_lead():
    team = teams.new_team("shop", "C:/shop", "goal", teams.parse_members("lead\napi: x", lead_ok=True))
    assert team.lead is not None and team.lead.name == "lead" and not team.peers
    assert teams.new_team("shop", "C:/shop", "goal", teams.parse_members("api: x")).lead.name == "lead"  # as before
