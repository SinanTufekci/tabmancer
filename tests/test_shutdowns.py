"""Shutdown preselection (shutdowns.py): expanding partial team matches so resuming after a
restart never launches workers while skipping a lead that idled earlier."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta

from tabmancer import shutdowns, teambus, teams
from tabmancer.sessions import Exit, Session, Status


def _member(sid: str, cwd: str, title: str, last: datetime, *, cli: str = "claude",
            exit: Exit = Exit.CLEAN, status: Status = Status.DONE) -> Session:
    return Session(
        session_id=sid, path=None, cwd=cwd, title=title, cli=cli,
        exit=exit, status=status, started=last - timedelta(minutes=20), last_active=last,
    )


def test_partial_team_shutdown_expands_to_include_earlier_idle_lead(tmp_path):
    """5-member team where 4 workers stopped inside the 3-minute shutdown window and lead was
    idle 10 minutes earlier: open_at_shutdown must include lead too so resuming doesn't drop it."""
    folder = tmp_path / "shop"
    folder.mkdir()
    other_folder = tmp_path / "other"
    other_folder.mkdir()

    moment = datetime.now().replace(microsecond=0) - timedelta(minutes=1)
    created = (moment - timedelta(hours=1)).astimezone().isoformat(timespec="seconds")

    team = replace(teams.new_team(
        "shop", str(folder), "Ship checkout",
        teams.parse_members("lead: steer; api: endpoints; ui: pages; tests: suite; docs: guides", lead_ok=True),
    ), created=created)
    other_team = replace(teams.new_team(
        "other", str(other_folder), "Separate project",
        teams.parse_members("lead: steer; api: endpoints", lead_ok=True),
    ), created=created)
    teams.save({"shop": team, "other": other_team})

    # 4 workers stopped within 30s of shutdown; lead was last active 10 minutes earlier.
    lead = _member("lead-1", str(folder), "shop-lead", moment - timedelta(minutes=10))
    api = _member("api-1", str(folder), "shop-api", moment - timedelta(seconds=20))
    ui = _member("ui-1", str(folder), "shop-ui", moment - timedelta(seconds=15))
    tests = _member("tests-1", str(folder), "shop-tests", moment - timedelta(seconds=10))
    docs = _member("docs-1", str(folder), "shop-docs", moment - timedelta(seconds=5))
    # Earlier session for lead within the same team must NOT be pulled in (only newest per member).
    old_lead = _member("lead-old", str(folder), "shop-lead", moment - timedelta(minutes=35))
    # Unrelated team and lone session outside the shutdown window must stay excluded.
    other_lead = _member("other-lead", str(other_folder), "other-lead", moment - timedelta(minutes=15))
    other_api = _member("other-api", str(other_folder), "other-api", moment - timedelta(minutes=14))
    lone = _member("lone-1", str(folder), "Random task", moment - timedelta(minutes=12))

    listed = [lead, api, ui, tests, docs, old_lead, other_lead, other_api, lone]
    picked = shutdowns.open_at_shutdown(listed, [moment])
    assert picked == {"lead-1", "api-1", "ui-1", "tests-1", "docs-1"}


def test_partial_agy_team_shutdown_expands_via_bus_bindings_and_skips_running(tmp_path):
    """Antigravity team matched via teambus bindings expands to closed lead, skipping any
    member that is already running."""
    folder = tmp_path / "shop"
    folder.mkdir()
    moment = datetime.now().replace(microsecond=0) - timedelta(minutes=1)
    created = (moment - timedelta(hours=1)).astimezone().isoformat(timespec="seconds")
    team = replace(teams.new_team(
        "shop", str(folder), "Upgrade UI",
        teams.parse_members("lead: steer @agy; panels: tokens @agy; space: canvas @agy", lead_ok=True),
    ), created=created)
    teams.save({"shop": team})
    teambus.save_binding("shop", "lead", "agy-lead", cli="agy", created=team.created)
    teambus.save_binding("shop", "panels", "agy-panels", cli="agy", created=team.created)
    teambus.save_binding("shop", "space", "agy-space", cli="agy", created=team.created)

    lead = _member("agy-lead", str(folder), "Upgrade UI", moment - timedelta(minutes=10),
                   cli="agy", exit=Exit.UNKNOWN, status=Status.DONE)
    panels = _member("agy-panels", str(folder), "Tokens panel", moment - timedelta(seconds=10),
                     cli="agy", exit=Exit.UNKNOWN, status=Status.DONE)
    space_running = _member("agy-space", str(folder), "Canvas space", moment - timedelta(minutes=5),
                            cli="agy", exit=Exit.RUNNING, status=Status.RUNNING)

    picked = shutdowns.open_at_shutdown([lead, panels, space_running], [moment])
    assert picked == {"agy-lead", "agy-panels"}


def test_shutdown_expansion_matches_first_prompt_tag_skips_old_closed_member_and_drop_cleans_files(tmp_path):
    """member_of falls back to [tabmancer:<team>-<member>] when bindings.json is missing; a member
    closed days earlier is not resurrected; teams.drop removes stale role and bus files."""
    folder = tmp_path / "shop"
    folder.mkdir()
    moment = datetime.now().replace(microsecond=0) - timedelta(minutes=1)
    created = (moment - timedelta(days=5)).astimezone().isoformat(timespec="seconds")
    team = replace(teams.new_team(
        "shop", str(folder), "Upgrade UI",
        teams.parse_members("lead: steer @agy; panels: tokens @agy; docs: guides @agy", lead_ok=True),
    ), created=created)
    teams.save({"shop": team})

    lead = _member("agy-lead", str(folder), "Renamed Title", moment - timedelta(minutes=12),
                   cli="agy", exit=Exit.UNKNOWN, status=Status.DONE)
    lead.first_prompt = "[tabmancer:shop-lead] Plan the UI upgrade"
    panels = _member("agy-panels", str(folder), "Tokens", moment - timedelta(seconds=10),
                     cli="agy", exit=Exit.UNKNOWN, status=Status.DONE)
    panels.first_prompt = "[tabmancer:shop-panels] Work on tokens"
    docs_old = _member("agy-docs", str(folder), "Old docs", moment - timedelta(days=3),
                       cli="agy", exit=Exit.UNKNOWN, status=Status.DONE)
    docs_old.first_prompt = "[tabmancer:shop-docs] Write docs"

    assert teams.member_of(lead) == (team, team.members[0])
    picked = shutdowns.open_at_shutdown([lead, panels, docs_old], [moment])
    assert picked == {"agy-lead", "agy-panels"}

    # teams.drop cleans up stale role files and teambus directory
    rfile = teams.role_file(team, team.members[0])
    bdir = teambus.team_dir("shop")
    teambus.install("shop", team.created, [m.name for m in team.members])
    assert rfile is not None and rfile.is_file() and bdir.is_dir()
    teams.drop("shop")
    assert not rfile.exists() and not bdir.exists()
