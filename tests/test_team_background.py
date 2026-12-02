"""A team whose members run in the background: chosen in the new-team dialog (Ctrl+B), its
members started with claude --bg before the lead's tab, and stopped rather than closed."""

from __future__ import annotations

from datetime import datetime

from tabmancer import bgjobs, cli, focus, teams
from tabmancer import launch as launch_module
from tabmancer.actions import close_tabs
from tabmancer.launch import Launch, Mode
from tabmancer.sessions import Exit, Session


def a_team(tmp_path, background_too=True) -> teams.Team:
    return teams.new_team("shop", str(tmp_path), "Add a checkout", teams.parse_members("api: x; ui: y"),
                          background=background_too)


def test_the_choice_is_kept_and_the_lead_is_told(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    team = a_team(tmp_path)
    teams.save({team.name: team})
    assert teams.load()["shop"].background
    deciding = teams.new_team("solo", str(tmp_path), "goal", [], decide=3, background=True)
    assert "starts as a background session, with no tab" in teams.role(deciding, deciding.lead)
    lead, api = (teams.launch(team, m) for m in team.members[:2])
    assert not teams.in_background(team, lead) and teams.in_background(team, api)
    first = teams.background_start(team, api)
    assert first.prompt.startswith("You are on the team shop, in the background.")
    assert teams.from_tabmancer(team, first.prompt)  # tabmancer's words, not yours


def test_a_lead_adding_members_starts_them_in_the_background(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    started: list[Launch] = []
    monkeypatch.setattr(launch_module, "run_in_background", lambda launch: started.append(launch) or "started")
    monkeypatch.setattr(cli, "open_tabs", lambda launches: (_ for _ in ()).throw(AssertionError("no tabs")))
    team = teams.new_team("solo", str(tmp_path), "goal", [], decide=3, background=True)
    teams.save({team.name: team})
    assert cli.add_to_team("solo", "api: the endpoints; ui: the screens") == 0
    assert [launch.title for launch in started] == ["solo: api", "solo: ui"]
    assert all(launch.mode is Mode.NEW and "--name" in launch.options for launch in started)
    assert "starting in the background" in capsys.readouterr().out


def test_closing_stops_the_members_that_have_no_tab(monkeypatch):
    stopped: list[str] = []
    monkeypatch.setattr(focus, "close_tab", lambda title: title == "shop-lead")  # only the lead has a tab
    monkeypatch.setattr(bgjobs, "jobs", lambda: [
        bgjobs.Job("b1", "s1", "shop-api", "C:/shop", "idle", True, datetime.now()),
        bgjobs.Job("b2", "s2", "shop-ui", "C:/shop", "stopped", False, datetime.now())])
    monkeypatch.setattr(bgjobs, "stop", lambda job_id: stopped.append(job_id) or "stopped")
    def open_one(name: str) -> Session:
        return Session(session_id=name, path=None, title=name, exit=Exit.RUNNING, live_state="idle")

    said, severity = close_tabs({"shop-lead": open_one("shop-lead"), "shop-api": open_one("shop-api")})
    assert stopped == ["b1"] and severity == "information"
    assert said == "The team's members: closed 1 tab and stopped 1 in the background."
    said, severity = close_tabs({"shop-ui": open_one("shop-ui")})  # not running: nothing to stop, and it says so
    assert severity == "warning" and "shop-ui" in said
