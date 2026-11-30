"""A whole team handed over (h in its view): its lead writes the handover and the line-up for the rest,
you see both, and the team starts again as a new generation of itself: a fresh lead, fresh members."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from tabmancer import handover, teams
from tabmancer.launch import Mode
from tabmancer.sessions import Session

ANSWER = ("Here it is.\n<handover>\n## Goal\nA checkout.\n## Next steps\nWire the payment page.\n</handover>\n"
          "<lineup>\nTeam size: 2\n- api: the payment endpoint [src/api] @sonnet @medium\n"
          "lead: plans @opus\ntests: end to end tests [tests] @haiku @low\n</lineup>")


def lead_session(**changes) -> Session:
    return Session(session_id="lead-1", path=None, cwd="C:/shop", title="shop-lead",
                   last_active=datetime.now() - timedelta(minutes=5), **changes)


# --- what the lead is asked, and how its answer is read --------------------------------------------

def test_the_lead_is_asked_for_a_handover_and_a_line_up():
    team = teams.new_team("shop", "C:/shop", "A checkout", teams.parse_members("api: endpoints @sonnet @high; ui: screens"))
    asked = handover.team_request(team)
    assert "- api: endpoints @sonnet @high" in asked and "- ui: screens" in asked  # named as in a line-up
    assert handover.START in asked and handover.LINEUP_START in asked and "No lead line" in asked
    from tabmancer import router

    assert router.GUIDE in asked  # members picked the router's way: the cheapest that will do


def test_the_answer_is_a_handover_and_a_line_up_without_a_lead():
    written, lineup = handover.read_team(ANSWER)
    assert written == "## Goal\nA checkout.\n## Next steps\nWire the payment page."
    assert lineup == "api: the payment endpoint [src/api] @sonnet @medium\ntests: end to end tests [tests] @haiku @low"
    assert handover.read_team("<handover>\nonly this\n</handover>") == ("only this", "")
    # A lead knows its members by their session names, and a real one wrote the line-up so (shop-ui).
    team = teams.new_team("shop", "C:/shop", "A checkout", teams.parse_members("api: x; ui: y"))
    named = "<handover>h</handover><lineup>\nshop-ui: the success page @sonnet @medium\nshop-e2e: tests\n</lineup>"
    assert handover.read_team(named, team)[1] == "ui: the success page @sonnet @medium\ne2e: tests"


def test_the_next_generation_keeps_the_name_and_lead_and_takes_the_line_up(monkeypatch):
    monkeypatch.delenv("TABMANCER_CONTEXT_CAP", raising=False)
    old = teams.new_team("shop", "C:/shop", "A checkout", teams.parse_members("lead: leads @opus @xhigh; api: x; ui: y", lead_ok=True))
    old.created = (datetime.now() - timedelta(hours=3)).isoformat(timespec="seconds")
    fresh = handover.next_team(old, handover.read_team(ANSWER)[1])
    assert fresh.name == "shop" and fresh.goal == old.goal and fresh.lead.pick.model == "opus"
    assert [m.name for m in fresh.members] == ["lead", "api", "tests"] and fresh.cap == "300k"
    # Made now: the old generation's sessions are its members no more.
    old_lead = Session(session_id="was", path=None, cwd="C:/shop", title="shop-lead",
                       started=datetime.now() - timedelta(hours=2))
    assert teams.since_made(old, old_lead) and not teams.since_made(fresh, old_lead)


def test_a_team_of_peers_has_no_next_generation_and_no_lead_made_up():
    from tabmancer import actions

    peers = teams.new_team("shop", "C:/shop", "A checkout", teams.parse_members("api: x; ui: y"), peers=True)
    assert peers.lead is None
    with pytest.raises(handover.HandoverError) as refused:
        handover.next_team(peers, "api: x; tests: z")
    assert str(refused.value) == actions.team_handover_problem(peers, {})  # as the dashboard says it before
    assert [(m.name, m.lead) for m in peers.members] == [("api", False), ("ui", False)]  # left as it was


def test_the_new_generation_opens_its_members_then_the_lead_with_the_handover():
    fresh = handover.next_team(teams.new_team("shop", "C:/shop", "A checkout", []),
                               "api: endpoint @sonnet @medium\ntests: tests @haiku @low")
    launches = handover.team_launches(fresh, lead_session(), "## Goal\nA checkout.")
    assert [launch.title for launch in launches] == ["shop: api", "shop: tests", "shop: lead"]
    assert all(launch.mode is Mode.NEW for launch in launches)  # fresh sessions, not resumes
    prompt = launches[-1].argv[-1]
    assert prompt.startswith("You are the new lead of the team shop") and prompt.endswith("## Goal\nA checkout.")
    assert launches[0].argv[launches[0].argv.index("--model") + 1] == "sonnet"


# --- in the team's view ------------------------------------------------------------------------------

# --- what git shows left in the team's folders -----------------------------------------------------

def git(folder, *args):
    import subprocess

    subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True,
                   env={**__import__("os").environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})


def test_the_handover_names_what_git_shows_left_in_the_teams_folders(tmp_path):
    import shutil

    import pytest

    if not shutil.which("git"):
        pytest.skip("no git")
    project = tmp_path / "shop"
    project.mkdir()
    git(project, "init", "-q", "-b", "main")
    (project / "a.txt").write_text("a", encoding="utf-8")
    git(project, "add", "a.txt")
    git(project, "commit", "-q", "-m", "first")
    worktree = project / ".claude" / "worktrees" / "shop-api"
    git(project, "worktree", "add", "-q", "-b", "worktree-shop-api", str(worktree))
    (worktree / "api.txt").write_text("api", encoding="utf-8")
    git(worktree, "add", "api.txt")
    git(worktree, "commit", "-q", "-m", "api")
    (worktree / "wip.txt").write_text("half done", encoding="utf-8")  # not committed
    team = teams.new_team("shop", str(project), "A checkout", teams.parse_members("api: endpoints; ui: screens"),
                          worktrees=True)
    api = Session(session_id="api-1", path=None, cwd=str(worktree / "src"), title="shop-api")  # in a folder of it
    left = handover.work_left(team, {"lead": None, "api": api, "ui": None})
    assert left.splitlines() == [(f"- api ({worktree}, branch worktree-shop-api): 1 file not committed, "
                                  "1 commit not merged into the project's branch")]  # the project is clean: no line
    asked = handover.team_request(team, left)
    assert left in asked and "to commit, to merge or to drop" in asked and "whether it is merged" in asked
    assert handover.work_left(teams.new_team("x", str(tmp_path / "none"), "g", []), {}) == ""  # not in git


def test_what_git_shows_is_added_to_the_handover_as_it_is(monkeypatch):
    team = teams.new_team("shop", "C:/shop", "A checkout", teams.parse_members("api: x"))
    monkeypatch.setattr(handover, "write_itself", lambda session, request: ANSWER)
    text, _ = handover.write_team(lead_session(), team, "- api (C:/shop/w, branch b): 2 files not committed")
    assert text.endswith(f"## {handover.LEFT_HEADING}\n\n- api (C:/shop/w, branch b): 2 files not committed")
    assert handover.write_team(lead_session(), team)[0].endswith("Wire the payment page.")  # clean: nothing added
