"""An idle Claude Code member woken for a team message (tabmancer/wakehook.py): where nobody listens, at its prompt
only, never after you stopped it, and MOST times an hour without a word from you."""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from tabmancer import claudeupdate, teambus, teams, teamwords, viewmodel, wake, wakehook
from tabmancer.config import read_json
from tabmancer.sessions import Exit, Session, Status

SID = "11111111-0000-4000-8000-000000000002"
YOU = {"type": "user", "origin": {"kind": "human"}, "message": {"role": "user", "content": "go on"}}
# What Claude Code 2.1.358 writes for a wake by this hook, and for a listen that ended: no words of yours.
WOKEN = {"type": "user", "origin": {"kind": "task-notification", "producer": "session-task"}, "message": {
    "role": "user", "content": "<task-notification>\n<summary>Stop hook feedback</summary>\n</task-notification>"}}
PEER = {"type": "user", "origin": {"kind": "peer", "name": "shop-lead"}, "message": {"role": "user", "content": "hello"}}


class Member:
    """The member api of team shop, its session's pid file and transcript."""

    def __init__(self, home: Path) -> None:
        self.pid_file = home / "sessions" / "4242.json"
        self.pid_file.parent.mkdir(parents=True, exist_ok=True)
        self.transcript = home / "t.jsonl"
        self.transcript.write_text("", encoding="utf-8")
        self.says(YOU)
        self.is_("idle")

    def is_(self, status: str, **more: str) -> None:
        written = self.pid_file.with_suffix(".new")
        written.write_text(json.dumps({"pid": 4242, "sessionId": SID, "status": status, **more}), encoding="utf-8")
        for left in reversed(range(100)):
            try:
                return os.replace(written, self.pid_file)
            except PermissionError:  # Windows: the hook reads it at this very moment
                if not left:
                    raise
                time.sleep(0.01)

    def says(self, *records: dict) -> None:
        with self.transcript.open("a", encoding="utf-8") as file:
            file.writelines(json.dumps(r) + "\n" for r in records)

    def event(self, name: str = "Stop", **more: object) -> dict:
        return {"hook_event_name": name, "session_id": SID, "transcript_path": str(self.transcript), **more}

    def stop(self) -> int:
        return wakehook.stopped("shop", "api", self.event())

    def in_background(self) -> tuple[threading.Thread, list]:
        got: list = []
        thread = threading.Thread(target=lambda: got.append(self.stop()), daemon=True)
        thread.start()
        return thread, got


@pytest.fixture
def api(tmp_path, monkeypatch) -> Member:
    folder = tmp_path / "shop"
    folder.mkdir()
    made = teams.new_team("shop", str(folder), "Build checkout",
                          teams.parse_members("lead: plans\napi: endpoints\nui: screens @agy", lead_ok=True))
    teams.save({"shop": made})
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setattr(wakehook, "SETTLE", 0.0)
    monkeypatch.setattr(wakehook, "POLL", 0.02)
    monkeypatch.setattr(wakehook, "IDLE_WITHIN", 0.3)
    monkeypatch.setattr(teambus, "agent_pid", os.getpid)
    monkeypatch.setattr(claudeupdate, "installed", lambda: "2.1.358")
    # The turn begins, and the process that looks for it marks the messages read: here at once.
    monkeypatch.setattr(wakehook, "look_for_the_turn", lambda team, member, session, ids:
                        teambus.mark_delivered(team, member, ids))
    return Member(tmp_path / "claude")


def until(ok, most: float = 10.0) -> None:
    end = time.monotonic() + most
    while not ok():
        assert time.monotonic() < end, "waited too long"
        time.sleep(0.01)


def own_listen(member: str = "api") -> None:
    teambus._write_claim("shop", member, {**teambus._pid_info(os.getpid()), "token": "own"})


# --- it wakes -------------------------------------------------------------------------------------------------

def test_a_message_that_comes_wakes_it_and_is_read_once(api, capfdbinary):
    thread, got = api.in_background()
    until(lambda: teambus.listener("shop", "api"))
    assert teambus.listener("shop", "api")["hook"] is True  # seen as hearing messages, and as a stand-in
    teambus.send("shop", "lead", "api", "Şimdi sıra sende.")
    thread.join(10)
    assert got == [wakehook.WAKE]
    said = capfdbinary.readouterr()
    assert said.out == b"" and "from lead]: Şimdi sıra sende." in said.err.decode("utf-8")
    assert "`tabmancer team listen shop api`" in said.err.decode("utf-8")
    assert teambus.unread("shop", "api") == [] and teambus.listener("shop", "api") is None
    assert len(teambus.read_wakes("shop", "api")["wakes"]) == 1


def test_a_message_that_came_during_the_turn_wakes_it_at_its_end(api, monkeypatch):
    monkeypatch.setattr(wakehook, "IDLE_WITHIN", 10.0)  # a slow machine is late with the pid file
    teambus.send("shop", "lead", "api", "next")
    api.is_("busy")  # the pid file is a moment behind
    threading.Timer(0.1, lambda: api.is_("idle")).start()
    assert api.stop() == wakehook.WAKE


def test_a_very_long_message_is_left_to_its_listen(api, capfdbinary):
    teambus.send("shop", "lead", "api", "x" * (wakehook.MOST_TEXT + 1))
    assert api.stop() == wakehook.WAKE
    said = capfdbinary.readouterr().err.decode()
    assert len(said) < 500 and "Start `tabmancer team listen shop api`" in said
    assert len(teambus.unread("shop", "api")) == 1


def test_the_command_in_the_settings_wakes_with_exit_code_2_and_says_nothing_else(api, tmp_path):
    given = json.loads(teams.settings_file().read_text(encoding="utf-8"))["hooks"]
    assert sorted(given) == ["Interrupt", "PermissionRequest", "PreToolUse", "Stop"]
    [hook] = given["Stop"][0]["hooks"]
    assert hook["asyncRewake"] is True and hook["timeout"] == wakehook.TIMEOUT
    assert given["Interrupt"][0]["matcher"] == "user"
    project = tmp_path / "project"
    project.mkdir()
    (project / "json.py").write_text("raise SystemExit('the project was imported')", encoding="utf-8")
    teambus.send("shop", "lead", "api", "next")

    def run(**env: str) -> subprocess.CompletedProcess:
        return subprocess.run([hook["command"], *hook["args"]], input=json.dumps(api.event()).encode(), cwd=project,
                              env={**os.environ, **env}, capture_output=True, timeout=60, check=False)

    outside = run(TABMANCER_TEAM="", TABMANCER_MEMBER="")  # a team that is not on the bus
    assert (outside.returncode, outside.stdout, outside.stderr) == (0, b"", b"")
    done = run(TABMANCER_TEAM="shop", TABMANCER_MEMBER="api")
    assert (done.returncode, done.stdout) == (2, b"") and b"from lead]: next" in done.stderr
    assert len(teambus.unread("shop", "api")) == 1  # handed out, but no turn has begun with it yet
    api.is_("busy")
    until(lambda: not teambus.unread("shop", "api"), 20)  # the process it left behind saw the turn begin


def test_a_message_whose_wake_was_dropped_stays_unread(api, monkeypatch):
    """Claude Code drops a wake after 8 quick ones: the session stays at its prompt."""
    monkeypatch.setattr(wakehook, "TAKEN_WITHIN", 0.2)
    message = teambus.send("shop", "lead", "api", "next")
    assert wakehook.taken("shop", "api", SID, [message["id"]]) is False
    assert len(teambus.unread("shop", "api")) == 1
    api.is_("busy")
    assert wakehook.taken("shop", "api", SID, [message["id"]]) is True and not teambus.unread("shop", "api")


@pytest.mark.parametrize(("version", "knows"), [("2.1.335", True), ("2.1.358", True), ("2.2.0", True), ("3.0.0", True),
                                                ("2.1.334", False), ("2.0.999", False), ("", False), ("x", False)])
def test_an_older_claude_code_is_not_given_an_event_it_does_not_know(version, knows, tmp_path):
    assert list(wakehook.hooks(tmp_path, version)) == (["Stop", "Interrupt"] if knows else ["Stop"])


def test_the_version_is_asked_once_for_each_claude(tmp_path, monkeypatch):
    claude, asked = tmp_path / "claude.exe", []
    monkeypatch.setattr(claudeupdate.shutil, "which", lambda name: str(claude))
    monkeypatch.setattr(claudeupdate, "version", lambda path: asked.append(path) or f"2.1.{len(asked)}")
    monkeypatch.setattr(claudeupdate, "_versions", {})
    assert claudeupdate.installed() == ""  # none there
    claude.write_text("one", encoding="utf-8")
    assert claudeupdate.installed() == claudeupdate.installed() == "2.1.1"
    claude.write_text("another", encoding="utf-8")
    assert claudeupdate.installed() == "2.1.2" and len(asked) == 2


# --- it leaves, or never starts ---------------------------------------------------------------------------------

def test_it_ends_when_the_session_leaves_its_prompt(api):
    for status, more in (("busy", {}), ("waiting", {"waitingFor": "input needed"})):
        api.is_("idle")
        thread, got = api.in_background()
        until(lambda: teambus.listener("shop", "api"))
        api.is_(status, **more)
        thread.join(10)
        assert got == [0] and teambus.listener("shop", "api") is None
    teambus.send("shop", "lead", "api", "next")
    assert api.stop() == 0 and len(teambus.unread("shop", "api")) == 1  # at a question: not woken


def test_the_members_own_listen_goes_before_it(api):
    own_listen()
    teambus.send("shop", "lead", "api", "next")
    assert api.stop() == 0 and len(teambus.unread("shop", "api")) == 1  # that listen hands it over
    teambus._claim_path("shop", "api").unlink()
    teambus.mark_delivered("shop", "api", [m["id"] for m in teambus.unread("shop", "api")])
    thread, got = api.in_background()
    until(lambda: teambus.listener("shop", "api"))
    own_listen()  # it starts while the hook waits
    thread.join(10)
    assert got == [0] and teambus.listener("shop", "api")["token"] == "own"


def test_the_next_turns_hook_takes_over_from_one_still_there(api):
    first, was = api.in_background()
    until(lambda: teambus.listener("shop", "api"))
    token = teambus.listener("shop", "api")["token"]
    second, now = api.in_background()
    first.join(10)
    assert was == [0]
    until(lambda: (teambus.listener("shop", "api") or {}).get("token") not in (None, token))
    teambus.send("shop", "lead", "api", "next")
    second.join(10)
    assert now == [wakehook.WAKE]


def test_turned_off_it_wakes_nobody_at_once(api):
    assert wakehook.enabled()  # on by default
    thread, got = api.in_background()
    until(lambda: teambus.listener("shop", "api"))
    assert wakehook.set_enabled(False) and read_json("config.json")["wake_members"] is False
    teambus.send("shop", "lead", "api", "next")
    thread.join(10)
    assert got == [0] and len(teambus.unread("shop", "api")) == 1
    assert api.stop() == 0
    wakehook.set_enabled(True)
    assert api.stop() == wakehook.WAKE


# --- after Esc ------------------------------------------------------------------------------------------------

def test_after_you_stopped_it_nothing_wakes_it_until_you_write(api):
    wakehook.interrupted("shop", "api", api.event("Interrupt", source="user", reason="stop"))
    teambus.send("shop", "lead", "api", "next")
    assert teambus.held("shop", "api") == "stopped by you, waits for you"
    api.says(WOKEN, PEER)  # a background command's end or another session's message: a turn, but not yours
    assert api.stop() == 0 and teambus.held("shop", "api")
    api.says(YOU)
    assert api.stop() == wakehook.WAKE and teambus.held("shop", "api") == ""


def test_an_interrupt_of_another_session_or_the_system_holds_nothing(api):
    for source in ("session", "system"):
        wakehook.interrupted("shop", "api", api.event("Interrupt", source=source))
    assert teambus.held("shop", "api") == ""


def test_a_new_session_of_the_member_starts_free(api):
    teambus.write_wakes("shop", "api", {"session": "another", "stopped": True, "wakes": [], "capped": False, "read": 0})
    teambus.send("shop", "lead", "api", "next")
    assert api.stop() == wakehook.WAKE


def test_a_listen_left_running_holds_back_too(api, monkeypatch, capsys):
    wakehook.interrupted("shop", "api", api.event("Interrupt", source="user"))
    teambus.send("shop", "lead", "api", "next")
    done: list = []
    thread = threading.Thread(target=lambda: done.append(teambus.listen_command("shop", "api", timeout=20)), daemon=True)
    thread.start()
    time.sleep(0.8)
    assert not done and len(teambus.unread("shop", "api")) == 1
    teambus.write_wakes("shop", "api", {**teambus.read_wakes("shop", "api"), "stopped": False})
    thread.join(10)
    assert done == [0] and "from lead]: next" in capsys.readouterr().out


def test_what_was_looked_through_is_not_read_again(api, monkeypatch):
    wakehook.interrupted("shop", "api", api.event("Interrupt", source="user"))
    api.says(*[WOKEN] * 50)
    assert api.stop() == 0
    size = api.transcript.stat().st_size
    assert teambus.read_wakes("shop", "api")["read"] == size and teambus.held("shop", "api")
    half = json.dumps(YOU)
    with api.transcript.open("a", encoding="utf-8") as file:
        file.write(half[:40])  # being written as the turn ends: not passed over
    assert api.stop() == 0 and teambus.read_wakes("shop", "api")["read"] == size
    with api.transcript.open("a", encoding="utf-8") as file:
        file.write(half[40:] + "\n")
    teambus.send("shop", "lead", "api", "next")
    assert api.stop() == wakehook.WAKE


# --- the cap --------------------------------------------------------------------------------------------------

def test_the_cap_ends_it_until_you_write_and_says_so(api):
    for n in range(wakehook.MOST):
        teambus.send("shop", "lead", "api", f"message {n}")
        assert api.stop() == wakehook.WAKE
        api.says(WOKEN)
    teambus.send("shop", "lead", "api", "one more")
    assert api.stop() == 0 and len(teambus.unread("shop", "api")) == 1
    assert teambus.held("shop", "api") == f"woken {wakehook.MOST} times in an hour, waits for you"
    kept = teambus.read_wakes("shop", "api")
    teambus.write_wakes("shop", "api", {**kept, "wakes": [at - 7200 for at in kept["wakes"]]})
    assert api.stop() == 0  # it waits for you, not for the hour to pass: a loop would go on all night
    api.says(YOU)
    assert api.stop() == wakehook.WAKE and len(teambus.read_wakes("shop", "api")["wakes"]) == 1


def test_wakes_over_an_hour_old_do_not_count(api):
    old = time.time() - wakehook.HOUR - 5
    teambus.write_wakes("shop", "api", {"session": SID, "stopped": False, "capped": False, "wakes": [old] * 30,
                                        "read": api.transcript.stat().st_size})
    teambus.send("shop", "lead", "api", "next")
    assert api.stop() == wakehook.WAKE and teambus.held("shop", "api") == ""


# --- what is said of it -----------------------------------------------------------------------------------------

def test_the_card_the_sender_and_wake_know_of_a_held_member(api, monkeypatch):
    from tabmancer import sessions

    monkeypatch.setattr(wake, "SETTLES", 0.0)
    monkeypatch.setattr(wake.sys, "platform", "win32")
    monkeypatch.setattr(teambus, "_process_state", lambda pid: (teambus.RUNNING, None))  # off Windows there is no such call
    monkeypatch.setattr(sessions, "_registry_sessions", lambda: [{"sessionId": SID, "name": "shop-api", "pid": 4242,
                                                                  "status": "idle"}])
    monkeypatch.setattr(wake.typein, "_registry_sessions", sessions._registry_sessions)
    team = teams.load()["shop"]
    session = Session(session_id=SID, path=None, cwd="", exit=Exit.RUNNING, status=Status.RUNNING, live_state="idle")
    teambus.send("shop", "lead", "api", "next")

    def view(now: Session) -> viewmodel.MemberView:
        found = viewmodel.team_view(teams.TeamState(team, {"api": now}, []), {}, {SID: now})
        return next(m for m in found.members if m.name == "api")

    assert view(session).held == ""
    wakehook.interrupted("shop", "api", api.event("Interrupt", source="user"))
    own_listen()  # left running: it holds back, so Wake is still what helps
    member = view(session)
    assert ("stopped by you, waits for you", teamwords.AMBER) in teamwords.facts(member)
    assert wake.offer(member, session).why == ""
    assert wake.deaf(team, "lead", "api") == "api reads this once its user writes to it (they stopped it)."
    session.live_state = "busy"
    assert view(session).held == ""  # at work: nothing to say


def test_the_hook_file_needs_nothing_but_the_standard_library_to_leave(tmp_path):
    """It runs after every turn of every member: off the bus it is gone before tabmancer is imported."""
    code = ("import runpy, sys, os; os.environ.pop('TABMANCER_TEAM', None); sys.argv = ['x', '.']\n"
            f"m = runpy.run_path({str(Path(wakehook.__file__))!r}); print(m['main']('.'), 'tabmancer' in sys.modules)")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, check=False)
    assert done.stdout.split() == ["0", "False"], done.stderr
