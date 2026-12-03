"""Where an agy model is picked: the n dialog's Model row and a team member's command line."""

from __future__ import annotations

import pytest

from tabmancer import agy, teams

NEON, HYDROGEN = agy.DEFAULT_CHAIN
ARGON, FLASH = "gemini-4-argon-high", "gemini-3.8-flash-high"
# Argon at 0% says nothing of the chain; Neon's own 429 is noted (neon_out): Hydrogen next.
TABLE = ("Gemini Models\tWeekly Limit Remaining\t54%\t2099-11-25T08:53:36Z\n"
         "Gemini 4 Argon\tGemini 4 Argon Weekly Limit\t0%\t2099-11-25T07:02:59Z\n")
BOTH_OUT = "Gemini Models\tWeekly Limit Remaining\t0%\t2099-11-25T08:53:36Z\n"


def neon_out() -> None:
    from datetime import datetime, timedelta, timezone

    agy.note_out_of_quota(NEON, datetime.now(timezone.utc) + timedelta(hours=3))


@pytest.fixture
def usage(monkeypatch):
    """agy's /usage as a test sets it; no agy is run."""
    said = {"table": None, "asked": 0}
    monkeypatch.setattr(agy, "_last_read", None)

    def run(timeout):
        said["asked"] += 1
        return said["table"]

    monkeypatch.setattr(agy, "_run_usage", run)
    return said


def _agy_member(tmp_path, tags: str) -> tuple[teams.Team, teams.Member]:
    members = teams.parse_members(f"lead: plans @opus\nui: screens {tags}", lead_ok=True)
    team = teams.new_team("shop", str(tmp_path), "Build it", members)
    return team, team.members[1]


@pytest.mark.parametrize(("tags", "model"), [
    ("@agy", NEON), ("@agy @opus", NEON), ("@agy @claude-sonnet-5-5-high", NEON),
    ("@agy @gemini-4-neon", "gemini-4-neon"), ("@agy @gpt-oss-120b-medium", NEON),
    ("@gemini-4-hydrogen-high", HYDROGEN), ("@agy @gemini-3.8-flash-high", FLASH), ("@agy @gemini-4-argon-high", ARGON),
])
def test_an_agy_member_runs_on_the_chain_never_claude(tmp_path, usage, tags, model):
    team, member = _agy_member(tmp_path, tags)
    assert member.cli == "agy"
    flags = teams.options(team, member)
    assert flags[flags.index("--model") + 1] == model
    assert not any(agy.barred(flag) for flag in flags)


def test_an_agy_member_follows_the_quota(tmp_path, usage):
    usage["table"] = TABLE
    neon_out()
    assert agy.refresh_quota()
    team, member = _agy_member(tmp_path, "@agy")
    flags = teams.options(team, member)
    assert flags[flags.index("--model") + 1] == HYDROGEN


def test_both_out_an_agy_member_gets_no_model_flag(tmp_path, usage):
    usage["table"] = BOTH_OUT
    assert agy.refresh_quota()
    team, member = _agy_member(tmp_path, "@agy")
    assert "--model" not in teams.options(team, member)  # none put in; its launch refuses (below)


def test_agy_notes_name_the_members_whose_model_was_replaced(tmp_path, usage):
    members = teams.parse_members("lead: plans @opus\nui: screens @agy @opus\nqa: tests @agy\n"
                                  "neon: tries @agy @gemini-4-neon-high", lead_ok=True)
    team = teams.new_team("shop", str(tmp_path), "Build it", members)
    notes = teams.agy_notes(team)
    assert len(notes) == 1 and notes[0].startswith("ui: opus never runs through Antigravity: Neon instead")
    assert teams.agy_notes(team, {"qa"}) == []


def test_team_start_says_when_an_agy_member_gets_another_model(fake_home, tmp_path, monkeypatch, capsys, usage):
    from tabmancer import cli

    opened = []
    monkeypatch.setattr(cli, "open_tabs", lambda launches: opened.extend(launches) or [])
    members = teams.parse_members("lead: plans @opus\nui: screens @agy @claude-sonnet-5-5-high", lead_ok=True)
    teams.save({"shop": teams.new_team("shop", str(tmp_path), "Build it", members)})
    assert cli.start_team("shop", "ui") == 0
    said = capsys.readouterr().out
    assert "ui: claude-sonnet-5-5-high never runs through Antigravity: Neon instead" in said
    argv = opened[0].argv
    assert argv[argv.index("--model") + 1] == NEON


def test_team_start_with_both_out_opens_nothing_and_says_why(fake_home, tmp_path, monkeypatch, capsys, usage):
    """The seam: team start, the member's launch, open_tabs building its command line."""
    from tabmancer import cli

    opened = []

    def open_tabs(launches):
        lines = [launch.argv for launch in launches]  # as the real one builds them first: raises here
        opened.extend(lines)
        return []

    monkeypatch.setattr(cli, "open_tabs", open_tabs)
    usage["table"] = BOTH_OUT
    assert agy.refresh_quota()
    members = teams.parse_members("lead: plans @opus\nui: screens @agy", lead_ok=True)
    teams.save({"shop": teams.new_team("shop", str(tmp_path), "Build it", members)})
    assert cli.start_team("shop", "ui") != 0
    said = capsys.readouterr()
    assert opened == []
    assert "no Antigravity model: Neon and Hydrogen out until" in said.out + said.err
