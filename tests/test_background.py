"""Background sessions: listing, stopping, removing, and the dialog's confirmations."""

from __future__ import annotations

import time

import pytest

from tabmancer import bgjobs, sessions
from tabmancer import launch as L

NOW_MS = time.time() * 1000
ENTRIES = [
    {"kind": "interactive", "sessionId": "terminal", "pid": 1, "status": "busy"},
    {"kind": "background", "id": "idle1", "sessionId": "s-idle", "pid": 10, "state": "done", "status": "idle",
     "name": "Finished task", "cwd": "C:/work/web-app", "startedAt": NOW_MS - 3_600_000},
    {"kind": "background", "id": "busy1", "sessionId": "s-busy", "pid": 11, "state": "working",
     "status": "busy", "name": "Long refactor", "cwd": "C:/work/api", "startedAt": NOW_MS - 60_000},
    {"kind": "background", "id": "ask1", "sessionId": "s-ask", "pid": 12, "state": "blocked",
     "name": "Needs a decision", "cwd": "C:/work/api", "startedAt": NOW_MS - 120_000},
    {"kind": "background", "id": "gone1", "sessionId": "s-gone", "state": "done", "name": "Old one",
     "cwd": "C:/work/docs", "startedAt": NOW_MS - 40 * 86_400_000},
]


@pytest.fixture
def cli(monkeypatch):
    """A fake `claude`: agents --json --all lists ENTRIES; stop and rm edit them."""
    entries = [dict(e) for e in ENTRIES]
    calls: list[tuple[str, ...]] = []

    def agents(include_finished=False):
        return [dict(e) for e in entries if include_finished or e.get("pid")]

    def run(*args):
        calls.append(args)
        target = next(e for e in entries if e.get("id") == args[1])
        if args[0] == "stop":
            target.pop("pid", None)
        else:
            entries.remove(target)
        return f"{args[0]} {args[1]}"

    monkeypatch.setattr(sessions, "_agents_json", agents)
    monkeypatch.setattr(bgjobs, "_run", run)
    return calls


def test_jobs_lists_background_sessions_most_urgent_first(cli):
    found = bgjobs.jobs()
    assert [job.id for job in found] == ["ask1", "busy1", "idle1", "gone1"]
    assert [bgjobs.kind(job) for job in found] == ["needs", "working", "idle", "stopped"]
    assert [job.tidy for job in found] == [False, False, True, True]
    assert found[2].project == "web-app" and found[2].session_id == "s-idle"
    assert bgjobs.ago(found[3].started) == "40d ago"


def test_a_working_job_whose_turn_is_over_is_idle_in_b_as_in_the_list(monkeypatch):
    # Claude Code says state working, status idle for it: the list took the turn's word, B the job's,
    # so B showed it at work and c did not clear it away.
    entry = {"kind": "background", "id": "w1", "sessionId": "s-w", "pid": 13, "state": "working", "status": "idle",
             "cwd": "C:/work/api", "startedAt": NOW_MS}
    monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: [entry])
    job = bgjobs.jobs()[0]
    session = sessions.Session("s-w", None)
    sessions.mark_live(session, entry)
    assert bgjobs.kind(job) == "idle" and job.tidy and session.live_state == "idle"
    assert bgjobs.state_of({"state": "working", "status": "waiting"}) == "waiting"
    assert bgjobs.state_of({"state": "blocked", "status": "idle"}) == "blocked"


def test_commands_go_to_the_cli_with_a_clean_environment(monkeypatch):
    seen = {}

    class Done:
        returncode, stdout, stderr = 0, "stopped idle1\n", ""

    def fake_run(argv, **kwargs):
        seen.update(argv=argv, env=kwargs["env"])
        return Done()

    monkeypatch.setattr(bgjobs.shutil, "which", lambda name: "claude")
    monkeypatch.setattr(bgjobs.subprocess, "run", fake_run)
    monkeypatch.setenv("CLAUDECODE", "1")
    assert bgjobs.stop("idle1") == "stopped idle1"
    assert seen["argv"] == ["claude", "stop", "idle1"] and "CLAUDECODE" not in seen["env"]
    Done.returncode, Done.stdout, Done.stderr = 1, "", "has unpushed commits"
    with pytest.raises(OSError, match="unpushed"):
        bgjobs.remove("idle1")


def test_attach_mode_runs_claude_attach():
    launch = L.Launch(title="t", cwd="", mode=L.Mode.ATTACH, session_id="idle1")
    assert launch.argv == ["claude", "attach", "idle1"]
