"""A team whose members each work in a git worktree of their own: claude --worktree <session name>
makes <project>/.claude/worktrees/<session name> on the branch worktree-<session name> (tried with
Claude Code 2.1.317), and the members are still known as the team's there."""

from __future__ import annotations

import subprocess
from datetime import datetime

from tabmancer import teams
from tabmancer.launch import Mode
from tabmancer.sessions import Session


def repository(folder):
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-C", str(folder), "init", "-q"], check=True, capture_output=True)
    return folder


def test_members_start_in_worktrees_of_their_own_and_the_lead_in_the_project(tmp_path):
    team = teams.new_team("shop", str(tmp_path), "Add a checkout", teams.parse_members("api: x\nui: y"), worktrees=True)
    lead, api, _ = team.members
    argv = teams.launch(team, api).argv
    assert argv[argv.index("--worktree") + 1] == "shop-api" and "--worktree" not in teams.launch(team, lead).argv
    assert team.branch(api) == "worktree-shop-api"
    assert "on the branch worktree-shop-api" in teams.role(team, api) and "tell shop-lead" in teams.role(team, api)
    assert "merge it into the project here" in teams.role(team, lead)
    peers = teams.new_team("docs", str(tmp_path), "Docs", teams.parse_members("a: x\nb: y"), peers=True, worktrees=True)
    assert all("--worktree" in teams.launch(peers, m).argv for m in peers.members)  # no lead: every one
    assert "tell the user when the branch is ready" in teams.role(peers, peers.members[0])
    plain = teams.new_team("plain", str(tmp_path), "Goal", teams.parse_members("api: x"))
    assert not any("--worktree" in teams.launch(plain, m).argv for m in plain.members)
    assert "git worktree of your own" not in teams.role(plain, plain.members[1])
    teams.save({"shop": team})
    assert teams.load()["shop"].worktrees and not teams.load()["shop"].background


def test_a_member_in_its_worktree_is_still_the_teams_and_goes_on_there(tmp_path):
    team = teams.new_team("shop", str(tmp_path / "shop"), "Goal", teams.parse_members("api: x"), worktrees=True)
    there = str(tmp_path / "shop" / ".claude" / "worktrees" / "shop-api")
    session = Session("s1", None, cwd=there, title="shop-api", last_active=datetime.now())
    assert teams.in_team_folder(team, there) and teams.member_of(session, {"shop": team})[1].name == "api"
    assert not teams.in_team_folder(team, str(tmp_path / "other" / ".claude" / "worktrees" / "shop-api"))
    # A member that went into a folder of the project is still the member, and goes on in the project.
    inside = Session("s2", None, cwd=str(tmp_path / "shop" / "src"), title="shop-api", last_active=datetime.now())
    assert teams.in_team_folder(team, inside.cwd) and teams.member_of(inside, {"shop": team})[1].name == "api"
    assert teams.launch(team, team.members[1], resume=inside).cwd == team.cwd
    deeper = Session("s3", None, cwd=str(tmp_path / "shop" / ".claude" / "worktrees" / "shop-api" / "src"),
                     title="shop-api", last_active=datetime.now())
    assert teams.launch(team, team.members[1], resume=deeper).cwd == there  # on in its worktree
    assert not teams.in_team_folder(team, str(tmp_path / "shopping"))
    assert teams.member_sessions(team, [session], live={})["api"] is session
    again = teams.launch(team, team.members[1], resume=session)
    assert again.mode is Mode.RESUME and again.cwd == there and "--worktree" not in again.argv  # made once


def test_a_member_whose_name_a_handover_keeps_goes_on_in_its_worktree(tmp_path):
    # The lead is asked to keep the name of a member whose part goes on, and the handover dialog
    # refused every such name while its worktree was still there. Now the fresh member starts in it,
    # on its branch, with what is not merged yet.
    project = repository(tmp_path / "shop")
    git = ["git", "-C", str(project), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "first"], check=True, capture_output=True)
    there = project / ".claude" / "worktrees" / "shop-api"
    subprocess.run([*git, "worktree", "add", "-q", "-b", "worktree-shop-api", str(there)], check=True,
                   capture_output=True)
    team = teams.new_team("shop", str(project), "Goal", teams.parse_members("api: x\nui: y"), worktrees=True)
    _, api, ui = team.members
    kept = teams.launch(team, api, prompt="Carry on.")
    assert kept.mode is Mode.NEW and kept.cwd == str(there) and "--worktree" not in kept.argv
    assert "--name" in kept.argv and kept.argv[kept.argv.index("--name") + 1] == "shop-api"
    fresh = teams.launch(team, ui, prompt="Start.")  # a new name: a worktree of its own, made by Claude Code
    assert fresh.cwd == str(project) and fresh.argv[fresh.argv.index("--worktree") + 1] == "shop-ui"
    (project / ".claude" / "worktrees" / "shop-ui").mkdir()  # a folder left behind, not a worktree: made anew
    assert "--worktree" in teams.launch(team, ui, prompt="Start.").argv


def test_only_a_repositorys_top_folder_takes_worktrees(tmp_path):
    top = repository(tmp_path / "repo")
    (top / "src").mkdir()
    assert teams.repository_root(str(top))
    assert not teams.repository_root(str(top / "src")) and not teams.repository_root(str(tmp_path))
