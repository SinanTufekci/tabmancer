"""A goal weighed against a team at work in its project (T's Ctrl+R): the suggestion is told of the team,
and says to make a team of its own, to add members to that one (its lead told), or that it has the goal
already (a warning, and the goal goes to its lead as a prompt)."""

from __future__ import annotations

from tabmancer import teams


def empire(folder):
    project = folder / "game"
    project.mkdir(exist_ok=True)
    return teams.new_team("arcade", str(project), "Build the idle game", teams.parse_members(
        "lead @opus\nui: the screens [src/ui]\nbuild: packaging [build]", lead_ok=True))


def test_a_team_at_work_is_told_to_the_suggestion_and_weighed_first(tmp_path):
    team = empire(tmp_path)
    prompt = teams.suggestion_prompt("Add sound effects", team.cwd, working=[(team, {"lead", "ui"})])
    assert "Team arcade (led by arcade-lead). Its goal: Build the idle game" in prompt
    assert "- arcade-ui: the screens [src/ui] (open)" in prompt
    assert "- arcade-build: packaging [build] (closed)" in prompt
    assert prompt.index("Decision: add to <team>") < prompt.index("Team size: N")  # decided first
    plain = teams.suggestion_prompt("Add sound effects", team.cwd)
    assert "Decision:" not in plain and "Already at work" not in plain


def test_adding_to_a_team_at_work_names_only_the_members_to_add_and_whom_to_tell(tmp_path):
    team = empire(tmp_path)
    answer = ("Decision: add to arcade\nTeam size: 1, because sound is a part of its own.\n"
              "lead: plans @opus\nsound: effects and music [src/sound] @sonnet @high\n"
              "To arcade-lead: Sound joins the game: arcade-sound makes the effects,\n"
              "hand it the moments that need them.")
    found = teams.read_suggestion(answer, [team], "Add sound effects")
    assert (found.kind, found.team, found.to, found.count, found.lead) == (
        teams.ADD_TO, "arcade", "arcade-lead", 1, False)
    assert found.lines == "sound: effects and music [src/sound] @sonnet @high"  # no lead line: it has one
    assert found.message == ("Sound joins the game: arcade-sound makes the effects, hand it the moments "
                             "that need them.")  # the message goes on to the answer's end
    assert found.why == "because sound is a part of its own."


def test_a_team_at_work_that_has_the_goal_gets_it_as_a_prompt(tmp_path):
    team = empire(tmp_path)
    found = teams.read_suggestion("**Decision:** arcade has it\nTo `arcade-ui`: Make the shop scroll.",
                                  [team], "the shop should scroll")
    assert (found.kind, found.to, found.message, found.lines) == (
        teams.HAS_IT, "arcade-ui", "Make the shop scroll.", "")
    found = teams.read_suggestion("Decision: arcade has it\nTo someone-else: x", [team], "g")
    assert found.to == "arcade-lead" and found.message == "x"  # nobody on it by that name: its lead
    found = teams.read_suggestion("Decision: arcade has it", [team], "Scroll the shop")
    assert found.message == "A request from the user for the team: Scroll the shop"
    added = teams.read_suggestion("Decision: add to arcade\nTo arcade-lead: do it", [team], "g")
    assert added.kind == teams.HAS_IT  # members to add, but none named: the team has it


def test_a_message_written_before_the_members_takes_none_of_them(tmp_path):
    team = empire(tmp_path)
    answer = ("Decision: add to arcade\nTo arcade-lead: Sound joins the game,\nhand it the moments.\n"
              "Team size: 2, because two parts.\nsound: effects [src/sound]\nmusic: the score")
    found = teams.read_suggestion(answer, [team], "g")
    assert (found.kind, found.lines, found.count) == (teams.ADD_TO, "sound: effects [src/sound]\nmusic: the score", 2)
    assert found.message == "Sound joins the game, hand it the moments."


def test_a_decision_for_no_team_at_work_is_a_new_team(tmp_path):
    team = empire(tmp_path)
    for decided in ("Decision: new team", "Decision: add to another-team", "Decision: other has it"):
        found = teams.read_suggestion(f"{decided}\nTeam size: 2, because x\napi: a\nweb: b", [team], "g")
        assert (found.kind, found.lines, found.count) == (teams.OWN_TEAM, "api: a\nweb: b", 2), decided
    assert teams.suggested_lines("Decision: new team\napi: a") == "api: a"  # the decision is no member


def test_the_goal_grows_and_joining_members_are_told_what_for(tmp_path):
    team = empire(tmp_path)
    teams.save({team.name: team})
    grown = teams.add_to_goal("arcade", "Add sound\neffects")
    assert grown.goal.startswith("Build the idle game\n\nAdded ") and grown.goal.endswith(": Add sound\neffects")
    assert teams.load()["arcade"].goal == grown.goal and teams.add_to_goal("nobody", "x") is None
    (launch,) = teams.joining(grown, teams.parse_members("sound: effects"), adds="Add sound\neffects")
    assert launch.prompt.startswith("You just joined the team arcade for what its goal now adds: Add sound "
                                    "effects. Introduce yourself to arcade-lead")
    assert teams.from_tabmancer(grown, launch.prompt)  # tabmancer's words, not yours, in the team's talk
    first = teams.launch(team, team.lead).prompt  # what the lead started with, before the goal grew
    assert first.startswith("Goal: Build the idle game ") and teams.from_tabmancer(grown, first)
    assert not teams.from_tabmancer(grown, "Goal: something you wrote yourself")


# --- the dashboard: the members join, the lead is told --------------------------------------------
