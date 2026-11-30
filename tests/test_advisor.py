"""An advisor for a session (Claude Code's --advisor): picked in n and for a team's lead, given as a
flag so it holds for that session only, kept with the pick and given again on resume; never one
weaker than the session's model."""

from __future__ import annotations

from tabmancer import cli, picks, teams
from tabmancer.launch import Launch, Mode
from tabmancer.picks import Pick


def test_only_a_model_as_strong_or_stronger_advises():
    assert picks.advisor_ok("sonnet", "opus") and picks.advisor_ok("sonnet", "fable")
    assert picks.advisor_ok("opus", "fable") and picks.advisor_ok("claude-opus-5-5", "opus")
    assert not picks.advisor_ok("fable", "opus")  # a Fable session takes only Fable
    assert picks.advisor_ok("fable", "fable") and picks.advisor_ok("", "opus")  # your default: not known here
    assert picks.advisor_ok("haiku", "") and not picks.advisor_ok("opus", "nonsense")


def test_the_advisor_is_a_flag_kept_and_given_again_on_resume():
    fresh = picks.fresh(Launch("api: new", ".", Mode.NEW, ""), Pick("opus", "high", "300k", "fable"))
    argv = fresh.argv
    assert argv[argv.index("--advisor") + 1] == "fable" and fresh.new_id
    assert picks.recall(fresh.new_id) == Pick("opus", "high", "300k", "fable")
    again = picks.resumed(Launch("api", ".", Mode.RESUME, fresh.new_id))
    assert again.argv.count("--advisor") == 1 and again.advisor == "fable"
    plain = picks.resumed(Launch("other", ".", Mode.RESUME, "never-picked"))
    assert "--advisor" not in plain.argv  # nothing picked, nothing given


def test_a_teams_lead_runs_with_its_advisor_and_keeps_it(fake_home):
    team = teams.new_team("shop", ".", "goal", teams.parse_members("lead @opus\napi: x @sonnet", lead_ok=True))
    team.members[0] = teams.Member(**{**team.members[0].__dict__, "advisor": "fable"})
    lead, api = team.members
    argv = teams.launch(team, lead).argv
    assert argv[argv.index("--advisor") + 1] == "fable" and argv.count("--advisor") == 1
    assert "--advisor" not in teams.launch(team, api).argv  # the lead's alone
    teams.save({team.name: team})
    assert teams.load()["shop"].members[0].advisor == "fable"


def test_tabmancer_new_takes_an_advisor(monkeypatch, tmp_path, capsys):
    started = []
    monkeypatch.setattr(cli, "open_tabs", lambda launches: started.extend(launches) or [])
    cli.main(["new", str(tmp_path), "--model", "sonnet", "--advisor", "opus"])
    assert started and started[0].advisor == "opus"
    try:
        cli.main(["new", str(tmp_path), "--model", "fable", "--advisor", "opus"])
    except SystemExit as stop:
        assert "opus cannot advise fable" in str(stop)
    else:
        raise AssertionError("a weaker advisor was taken")
