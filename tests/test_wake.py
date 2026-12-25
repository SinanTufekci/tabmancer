"""A team member idle at its prompt with mail and no listen (tabmancer/wake.py): who writes to it is told, and a
click on Wake types one line into its tab, never while it works or asks you something."""

import json
from pathlib import Path

import pytest

from tabmancer import agy, cli, mcpserver, sessions, teambus, teams, typein, wake
from tabmancer.mcpserver import Identity
from tabmancer.sessions import Exit, Session, Status
from tabmancer.viewmodel import MemberView

IDS = {"lead": "11111111-0000-4000-8000-000000000001", "api": "11111111-0000-4000-8000-000000000002",
       "ui": "11111111-0000-4000-8000-000000000003", "rev": "11111111-0000-4000-8000-000000000004"}


@pytest.fixture
def team(tmp_path, monkeypatch) -> teams.Team:
    folder = tmp_path / "shop"
    folder.mkdir()
    lineup = "lead: plans\napi: endpoints\nui: screens @agy\nrev: reviews @codex"
    made = teams.new_team("shop", str(folder), "Build checkout", teams.parse_members(lineup, lead_ok=True))
    teams.save({"shop": made})
    monkeypatch.setattr(wake, "SETTLES", 0.0)
    monkeypatch.setattr(wake.sys, "platform", "win32")
    monkeypatch.setattr(teambus, "_process_state", lambda pid: (teambus.RUNNING, None))  # off Windows there is no such call
    monkeypatch.setattr(wake, "_woken", {})
    return made


@pytest.fixture
def claude(monkeypatch):
    """The open Claude sessions, as their pid files tell of them: name -> status (and what it waits for)."""
    now: dict[str, dict] = {}
    monkeypatch.setattr(sessions, "_registry_sessions", lambda: [
        {"sessionId": IDS[name], "name": f"shop-{name}", "pid": 40 + n, **said} for n, (name, said) in enumerate(now.items())])
    monkeypatch.setattr(typein, "_registry_sessions", sessions._registry_sessions)
    return now


@pytest.fixture
def typed(monkeypatch) -> list:
    keys: list = []
    monkeypatch.setattr(typein, "write_keys", lambda pid, text: keys.append((pid, text)) or True)
    return keys


def member(team: teams.Team, name: str) -> teams.Member:
    return next(m for m in team.members if m.name == name)


def session(name: str = "api", live: str = "idle", tool: str = "claude", **kw) -> Session:
    return Session(session_id=IDS[name], path=None, cwd="", cli=tool, exit=Exit.RUNNING, status=Status.RUNNING,
                   live_state=live, **kw)


def view(name: str = "api", unread: int = 1, listening: bool = False, tool: str = "claude") -> MemberView:
    return MemberView(name, False, "", IDS[name], "waiting", "idle", "done", cli=tool, unread=unread,
                      bus={"runner": True, "listening": listening, "since": None})


def listens(team: teams.Team, name: str) -> None:
    import os

    teambus._write_claim(team.name, name, {**teambus._pid_info(os.getpid()), "token": "t"})


# --- who writes to it is told ----------------------------------------------------------------------------------

def test_a_sender_is_told_of_an_idle_member_that_does_not_listen_and_what_helps(team, claude, capsys):
    claude["api"] = {"status": "idle"}
    assert cli.team_send("shop", ["--from", "lead", "api", "next", "task"]) == 0
    said = capsys.readouterr().out
    assert said.startswith("Sent to api (id ")
    assert "api is idle and not listening" in said and "until it is woken" in said
    assert "SendMessage tool wakes shop-api" in said and "Wake on its card in tabmancer" in said
    cli.team_send("shop", ["--from", "ui", "api", "hello"])
    assert "SendMessage" not in capsys.readouterr().out  # an Antigravity member has no such tool


def test_the_team_send_tool_says_it_too(team, claude):
    import io

    claude["api"] = {"status": "idle"}
    server = mcpserver.Server(Identity("shop", "lead"), io.StringIO())
    said, _ = server.tool_team_send({"to": "api", "message": "next task"}, None)
    assert said.startswith("Sent to api") and "api is idle and not listening" in said


@pytest.mark.parametrize("now", [{"status": "busy"}, {"status": "waiting", "waitingFor": "input needed"}, None])
def test_nothing_is_said_of_one_at_work_one_that_asks_you_or_one_not_open(team, claude, now):
    if now is not None:
        claude["api"] = now
    teambus.send("shop", "lead", "api", "next")
    assert wake.deaf(team, "lead", "api") == ""


def test_nothing_is_said_of_one_that_listens_or_has_just_taken_the_message(team, claude):
    claude["api"] = {"status": "idle"}
    message = teambus.send("shop", "lead", "api", "next")
    listens(team, "api")
    assert wake.deaf(team, "lead", "api") == ""
    teambus._claim_path("shop", "api").unlink()
    assert wake.deaf(team, "lead", "api")
    teambus.mark_delivered("shop", "api", [message["id"]])  # its listen printed it and ended: it is waking up
    assert wake.deaf(team, "lead", "api") == ""


def test_one_that_starts_to_work_while_it_is_looked_at_is_not_called_idle(team, claude, monkeypatch):
    claude["api"] = {"status": "idle"}
    teambus.send("shop", "lead", "api", "next")
    monkeypatch.setattr(wake.time, "sleep", lambda s: claude.update(api={"status": "busy"}) if s == wake.SETTLES else None)
    monkeypatch.setattr(wake, "SETTLES", 0.01)
    assert wake.deaf(team, "lead", "api") == ""


def test_a_message_to_all_names_each_and_codex_never(team, claude):
    claude |= {"lead": {"status": "idle"}, "api": {"status": "idle"}, "rev": {"status": "idle"}}
    teambus.send("shop", "ui", "all", "stand up")
    said = wake.deaf(team, "ui", "all")
    assert said.startswith("lead and api are idle and not listening") and "rev" not in said


def test_a_message_goes_out_whatever_cannot_be_read_of_its_receiver(team, monkeypatch, capsys):
    monkeypatch.setattr(wake, "deaf", lambda *a: 1 / 0)
    assert cli.team_send("shop", ["--from", "lead", "api", "next"]) == 0
    assert capsys.readouterr().out.startswith("Sent to api")
    assert len(teambus.unread("shop", "api")) == 1


# --- the click -------------------------------------------------------------------------------------------------

def test_wake_is_offered_only_where_it_helps(team, claude):
    claude["api"] = {"status": "idle"}
    offered = wake.offer(view(), session())
    assert offered is not None and offered.why == "" and "half typed" in offered.tip
    for live in ("resting", "teamwait"):
        assert wake.offer(view(), session(live=live)) is not None
    for live in ("busy", "aside", "waiting", "permission"):
        assert wake.offer(view(), session(live=live)) is None
    assert wake.offer(view(unread=0), session()) is None
    assert wake.offer(view(listening=True), session()) is None
    assert wake.offer(view(), None) is None
    assert wake.offer(view("rev", tool="codex"), session("rev", tool="codex")) is None


def test_wake_is_off_with_its_reason_where_the_process_is_not_certain_or_nothing_can_type(team, claude, monkeypatch):
    assert wake.offer(view(), session()).why == wake.NOT_SURE  # no pid file names it
    monkeypatch.setattr(agy, "pid_for", lambda sid, **kw: None)
    assert wake.offer(view("ui", tool="agy"), session("ui", tool="agy")).why == wake.NOT_SURE
    monkeypatch.setattr(agy, "listening", lambda sid: True)
    assert wake.offer(view("ui", tool="agy"), session("ui", tool="agy")).why == wake.LISTENS
    monkeypatch.setattr(wake.sys, "platform", "linux")
    offered = wake.offer(view(), session())
    assert offered.why == offered.tip == wake.NOT_WINDOWS


def test_the_click_types_one_line_that_has_it_listen_again(team, claude, typed):
    claude["api"] = {"status": "idle"}
    teambus.send("shop", "lead", "api", "next")
    teambus.send("shop", "lead", "api", "and this")
    assert wake.wake(team, member(team, "api"), session()).words.startswith("Woke shop-api")
    [(pid, text)] = typed
    assert pid == 40 and "\n" not in text
    assert text.startswith("2 messages from your team wait") and "`tabmancer team listen shop api`" in text
    assert "and this" not in text and len(teambus.unread("shop", "api")) == 2  # its listen shows them, and marks them
    assert "a moment ago" in wake.wake(team, member(team, "api"), session()).words and len(typed) == 1


@pytest.mark.parametrize("now", [{"status": "busy"}, {"status": "waiting", "waitingFor": "input needed"},
                                 {"status": "waiting", "waitingFor": "permission prompt"}, None])
def test_nothing_is_typed_when_it_left_its_prompt_since_the_window_last_looked(team, claude, typed, now):
    if now is not None:
        claude["api"] = now
    teambus.send("shop", "lead", "api", "next")
    told = wake.wake(team, member(team, "api"), session(live="idle"))
    assert "nothing was typed" in told.words and told.severity == "warning" and not typed


def test_nothing_is_typed_when_it_listens_or_has_read_them_meanwhile(team, claude, typed):
    claude["api"] = {"status": "idle"}
    assert "has read" in wake.wake(team, member(team, "api"), session()).words
    teambus.send("shop", "lead", "api", "next")
    listens(team, "api")
    assert "listens again" in wake.wake(team, member(team, "api"), session()).words
    assert not typed


def test_a_tab_that_would_not_take_the_keys_is_said_and_can_be_tried_again(team, claude, monkeypatch):
    claude["api"] = {"status": "idle"}
    teambus.send("shop", "lead", "api", "next")
    monkeypatch.setattr(typein, "write_keys", lambda pid, text: False)
    for _ in range(2):
        assert "Could not type" in wake.wake(team, member(team, "api"), session()).words


# --- Antigravity ----------------------------------------------------------------------------------------------

@pytest.fixture
def ui(team, tmp_path, monkeypatch):
    """The agy member ui, open at its prompt: write(records) is its transcript, step what its newest step does."""
    monkeypatch.setattr(agy, "home", lambda: tmp_path / "agy")
    monkeypatch.setattr(agy, "_agy_processes", lambda: [(77, IDS["ui"])])
    monkeypatch.setattr(agy, "_started", lambda pid: agy._when("2026-12-24T09:00:00Z"))
    monkeypatch.setattr(agy, "_agys_holding", lambda sid, pids, fresh=False: {77})
    step: list = [None]
    monkeypatch.setattr(agy, "_step_info", lambda sid: (step[0], ""))
    teambus.save_binding("shop", "ui", IDS["ui"])
    import os

    teambus.write_presence("shop", "ui", cli="agy", session_id=IDS["ui"], pid=os.getpid())
    path: Path = agy.transcript_path(IDS["ui"])
    path.parent.mkdir(parents=True)

    def write(*records: tuple[str, str]) -> None:
        path.write_text("".join(json.dumps({"type": kind, "status": "DONE", "created_at": "2026-12-24T10:00:00Z",
                                            "content": text}) + "\n" for kind, text in records), encoding="utf-8")

    write(("PLANNER_RESPONSE", "Done."))
    return write, step


STARTED = ("GENERIC", "Tool is running as a background task with task id: x/task-3\nTask Description: python "
           + "teambus_cli.py listen shop ui\n")
ENDED = ("SYSTEM_MESSAGE", 'Task id "x/task-3" finished with result: ok')


def test_an_agy_member_is_woken_the_same_way_and_only_at_its_prompt(team, ui, typed):
    _write, step = ui
    teambus.send("shop", "lead", "ui", "next")
    assert "ui is idle and not listening" in wake.deaf(team, "lead", "ui")
    assert "SendMessage" not in wake.deaf(team, "lead", "ui")
    now = session("ui", tool="agy")
    for at_work in (agy.STEP_WAITING, agy.STEP_GENERATING):
        step[0] = at_work
        assert "nothing was typed" in wake.wake(team, member(team, "ui"), now).words and not typed
    step[0] = None
    assert wake.wake(team, member(team, "ui"), now).words.startswith("Woke shop-ui")
    [(pid, text)] = typed
    assert pid == 77 and "listen shop ui" in text and "WaitMsBeforeAsync: 500" in text


def test_a_listen_inside_agys_sandbox_counts_though_it_cannot_say_so(team, ui, typed):
    write, _step = ui
    teambus.send("shop", "lead", "ui", "next")
    write(STARTED)
    assert agy.listening(IDS["ui"]) and agy.background_work(IDS["ui"]) == []
    assert wake.deaf(team, "lead", "ui") == ""
    assert "nothing was typed" in wake.wake(team, member(team, "ui"), session("ui", tool="agy")).words and not typed
    write(STARTED, ENDED)
    assert not agy.listening(IDS["ui"]) and wake.deaf(team, "lead", "ui")
