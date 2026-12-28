"""A session's question answered from tabmancer (asking.py): what waits, what is sent, and the hook that carries it,
run as Claude Code runs it, beside a pid file that says what the session does."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from tabmancer import askhook, asking, inbox, launch, permits, teams
from tabmancer.config import config_dir
from tabmancer.launch import Launch, Mode
from tabmancer.sessions import Session

SID = "11111111-0000-4000-8000-000000000001"
TWO = {"questions": [
    {"question": "Which colour?", "header": "Colour", "multiSelect": False,
     "options": [{"label": "Red", "description": "warm"}, {"label": "Blue", "description": "cool"}]},
    {"question": "Which extras?", "header": "Extras", "multiSelect": True,
     "options": [{"label": "Icon, small", "description": ""}, {"label": "Border", "description": "thin"}]}]}
BOTH = {"Which colour?": "koyu yeşil", "Which extras?": ["Icon, small", "Border"]}
PLAN = {"plan": "# Plan\n\n1. Do it", "planFilePath": "C:/demo/plan.md"}


class Tab:
    """A session's pid file, and the hook Claude Code would run for its question."""

    def __init__(self, home: Path) -> None:
        self.file = home / "sessions" / "4242.json"
        self.file.parent.mkdir(parents=True)
        self.project = home.with_name("project")
        self.project.mkdir()
        self.transcript = home / "projects" / f"{SID}.jsonl"
        self.transcript.parent.mkdir()
        self.transcript.write_text(json.dumps({"type": "mode"}) + "\n", encoding="utf-8")
        self.env = {**os.environ, "CLAUDE_CONFIG_DIR": str(home)}
        self.ran: list[subprocess.Popen] = []

    def says(self, status: str) -> None:
        written = self.file.with_suffix(".new")
        written.write_text(json.dumps({"pid": os.getpid(), "sessionId": SID, "status": status,
                                       "statusUpdatedAt": int(time.time() * 1000)}), encoding="utf-8")  # cut, as Date.now() is
        os.replace(written, self.file)

    def asks(self, given: dict, tool: str = "AskUserQuestion", **more: object) -> subprocess.Popen:
        [entry] = json.loads(asking.settings_file().read_text(encoding="utf-8"))["hooks"]["PermissionRequest"]
        [hook] = entry["hooks"]
        run = subprocess.Popen([hook["command"], *hook["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, env=self.env, cwd=self.project)
        self.ran.append(run)
        event = {"session_id": SID, "hook_event_name": "PermissionRequest", "tool_name": tool, "tool_input": given,
                 "transcript_path": str(self.transcript), "permission_mode": "default", "cwd": str(self.project), **more}
        run.stdin.write(json.dumps(event, ensure_ascii=False).encode())
        run.stdin.close()
        run.stdin = None
        return run

    def writes(self, *records: dict, at: float | None = None) -> None:
        """Into the transcript, as of now (or then)."""
        when = datetime.fromtimestamp(at or time.time(), timezone.utc).isoformat(timespec="milliseconds")
        with self.transcript.open("a", encoding="utf-8") as file:
            for record in records:
                file.write(json.dumps({"timestamp": when.replace("+00:00", "Z"), **record}, ensure_ascii=False) + "\n")


def call(given: dict, tool: str = "AskUserQuestion", number: int = 1) -> dict:
    return {"type": "assistant", "isSidechain": False, "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": f"toolu_{number}", "name": tool, "input": given}]}}


def started(given: dict, tool: str, number: int = 1) -> dict:
    return {"type": "call-started", "toolUseId": f"toolu_{number}", "name": tool, "input": given}


def result(number: int = 1) -> dict:
    return {"type": "user", "isSidechain": False, "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": f"toolu_{number}", "content": "…"}]}}


@pytest.fixture
def tab(tmp_path, monkeypatch):
    home = tmp_path / "claude-home"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home))
    made = Tab(home)
    yield made
    for run in made.ran:
        run.kill()
        run.communicate()


def offered(waiting=asking.waiting):
    end = time.time() + 20
    while time.time() < end:
        if SID in (now := waiting()):
            return now[SID]
        time.sleep(0.05)
    raise AssertionError("the question was never offered")


def told(run: subprocess.Popen) -> dict | None:
    out, err = run.communicate(timeout=20)
    assert (run.returncode, err) == (0, b"")  # 2 would turn the question down
    return json.loads(out)["hookSpecificOutput"]["decision"] if out else None


def test_all_answers_reach_the_session_or_none(tab):
    tab.says("waiting")
    run = tab.asks(TWO)
    asked = offered()
    assert [(q.header, q.multi, [o.label for o in q.options]) for q in asked.questions] == [
        ("Colour", False, ["Red", "Blue"]), ("Extras", True, ["Icon, small", "Border"])]
    assert asked.questions[0].options[0].description == "warm" and asking.state(asked) == "waiting"
    assert asking.answer(asked, {"Which colour?": "Blue"}) == "Not answered yet: Extras"
    assert asking.answer(asked, BOTH | {"Which colour?": " "}) == "Not answered yet: Colour"
    assert asking.answer(asked, BOTH | {"Which colour?": ["Red", "Blue"]}) == "One answer only: Colour"
    assert asking.answer(asked, BOTH | {"Another?": "yes"}) == "These answers are for another question."
    assert asking.state(asked) == "waiting" and run.poll() is None  # nothing was sent
    assert asking.answer(asked, BOTH) == ""
    assert asking.answer(asked, BOTH) == asking.GONE  # the first counts
    assert told(run) == {"behavior": "allow", "updatedInput": TWO | {"answers": BOTH}}
    assert asking.state(asked) == "sent" and asking.waiting() == {}
    tab.says("busy")
    assert asking.state(asked) == "taken"


@pytest.mark.parametrize("end", ["answered", "closed", "asks again"])
def test_the_hook_leaves_with_its_question(tab, end):
    tab.says("waiting")
    run = tab.asks(TWO)
    asked = offered()
    if end == "closed":
        tab.file.unlink()
    else:
        time.sleep(0.01)
        tab.says("busy" if end == "answered" else "waiting")  # the same word, for a later question
    assert told(run) is None
    assert asking.state(asked) == "gone" and asking.waiting() == {}
    assert asking.answer(asked, BOTH) == asking.GONE
    assert list((config_dir() / asking.FOLDER).iterdir()) == []


def test_the_hook_leaves_when_another_prompt_stands_behind_its_own(tab):
    """The pid file then says what it said before: that the session waits, and since when."""
    tab.says("waiting")
    run = tab.asks(TWO)
    asked = offered()
    tab.writes(call({"command": "ls"}, "Bash", 2), result(2))  # another call's
    time.sleep(3 * asking.LOOK)
    assert run.poll() is None and asking.state(asked) == "waiting"
    tab.writes(call(TWO), result())  # written together, as the answer is given
    assert told(run) is None
    assert asking.state(asked) == "gone" and asking.waiting() == {}


def test_an_answer_is_taken_though_the_session_waits_on_its_next_prompt(tab):
    tab.says("waiting")
    run = tab.asks(TWO)
    asked = offered()
    assert asking.answer(asked, BOTH) == "" and told(run)
    [sent] = (config_dir() / asking.FOLDER).glob("*.sent")
    old = time.time() - asking.TAKEN_WITHIN - 1
    os.utime(sent, (old, old))
    tab.writes(call(TWO), result())
    assert asking.state(asked) == "taken"


def test_an_answer_after_the_tabs_is_not_passed_on(tab, monkeypatch):
    monkeypatch.setattr(asking, "LOOK", 0.6)  # it does not look before the answer is there
    tab.says("waiting")
    monkeypatch.setattr(asking.time, "sleep", lambda seconds, sleep=time.sleep: (tab.writes(call(TWO), result()), [
        path.with_suffix(".answer").write_text(json.dumps({"answers": BOTH}), encoding="utf-8")
        for path in (config_dir() / asking.FOLDER).glob("*.json")], sleep(0.01)))
    event = {"session_id": SID, "tool_name": "AskUserQuestion", "tool_input": TWO, "transcript_path": str(tab.transcript)}
    assert asking.hold(config_dir() / asking.FOLDER, event) is None
    assert list((config_dir() / asking.FOLDER).iterdir()) == []


@pytest.mark.parametrize("records, settled", [
    ([], False),
    ([call({"command": "ls"}, "Bash")], False),  # it waits
    ([call({"command": "ls"}, "Bash"), result()], True),
    ([started({"command": "ls"}, "Bash")], True),  # allowed: the call itself is often written after it
    ([call({"command": "ls -a"}, "Bash"), result()], False),
    ([started({"command": "ls"}, "PowerShell")], False),
    ([call({"command": "ls"}, "Bash") | {"isSidechain": True}, result() | {"isSidechain": True}], False)])
def test_what_says_that_a_call_was_answered(tab, records, settled):
    now = time.time()
    tab.writes(call({"command": "ls"}, "Bash", 7), started({"command": "ls"}, "Bash", 7), at=now - 60)  # alike, before
    calls = asking._Calls(str(tab.transcript), "Bash", now, {"command": "ls"})
    assert not calls.settled()
    tab.writes(result(7), at=now + 1)  # that one ends only now
    tab.writes(*records, at=now + 2)
    assert calls.settled() is settled
    assert asking._Calls(str(tab.transcript), "Bash", now, {"command": "ls"}).settled() is settled  # from the start


def test_an_answer_within_the_millisecond_the_question_came_up_in_counts(tab):
    now = 1798326000.0006  # both clocks are cut to milliseconds: rounded, the question would be the later one
    tab.writes(call(TWO), result(), at=now)
    assert asking._Calls(str(tab.transcript), "AskUserQuestion", int(now * 1000) / 1000).settled()


def test_a_line_half_written_is_read_once_it_is_whole(tab):
    calls = asking._Calls(str(tab.transcript), "Bash", 0, {"command": "ş"})
    line = json.dumps(started({"command": "ş"}, "Bash") | {"timestamp": "2026-12-26T19:13:21.850Z"}, ensure_ascii=False).encode()
    for part in (line[:-6], line[-6:], b"\n"):
        assert not calls.settled()
        with tab.transcript.open("ab") as file:
            file.write(part)
    assert calls.settled()
    assert not asking._Calls("", "Bash", 0).settled() and not asking._Calls(str(tab.transcript) + "x", "Bash", 0).settled()


def test_a_question_not_on_the_screen_is_let_go(tab, monkeypatch):
    """Should Claude Code hold it back while the hook runs, the session is at work, not waiting."""
    monkeypatch.setattr(asking, "SHOWN_WITHIN", 0.3)
    tab.says("busy")
    event = {"session_id": SID, "tool_name": "AskUserQuestion", "tool_input": TWO}
    assert asking.hold(config_dir() / asking.FOLDER, event) is None
    assert asking.waiting() == {}


def test_a_plan_is_approved_or_sent_back(tab):
    tab.says("waiting")
    run = tab.asks(PLAN, "ExitPlanMode")
    plan = offered()
    assert (plan.plan, plan.plan_file, plan.questions) == (PLAN["plan"], PLAN["planFilePath"], ())
    assert asking.answer(plan, {}) and asking.send_back(plan, " ") == "Say what to change."
    assert asking.approve(plan) == ""
    assert told(run) == {"behavior": "allow", "updatedInput": PLAN}  # no word of a mode: the one from before
    tab.says("waiting")
    run = tab.asks(PLAN, "ExitPlanMode")
    assert asking.send_back(offered(), "başka bir ad") == ""
    assert told(run) == {"behavior": "deny", "message": "başka bir ad"}


@pytest.mark.parametrize("given", [
    {}, {"questions": []}, {"questions": [{"header": "x"}]}, {"questions": [TWO["questions"][0]] * 2}])
def test_what_does_not_read_is_left_to_the_tab(tab, given):
    tab.says("waiting")
    assert told(tab.asks(given)) is None


def left_there() -> list[str]:
    return [p.name for p in (config_dir() / asking.FOLDER).iterdir() if p.name != asking.SWITCH]


LS = {"command": "ls", "description": "List the files"}


@pytest.mark.parametrize("on", [None, "", '{"on": false}', '{"on": "true"}', '{"on": 1}', "true", "[]"])
def test_a_permission_is_never_offered_while_the_switch_is_off(tab, on):
    folder = config_dir() / asking.FOLDER
    folder.mkdir(parents=True)
    if on is not None:
        (folder / asking.SWITCH).write_text(on, encoding="utf-8")
    (config_dir() / "config.json").write_text(json.dumps({"on": True, asking.SWITCH: {"on": True}}), encoding="utf-8")
    tab.says("waiting")
    assert told(tab.asks(LS, "Bash")) is None
    assert asking.permits_waiting() == {} and left_there() == []


def test_the_switch():
    assert not asking.permits_on()
    assert asking.switch_permits(True) and asking.permits_on() and asking.waiting() == {}
    assert asking.switch_permits(True) and left_there() == []
    assert asking.switch_permits(False) and not asking.permits_on() and asking.switch_permits(False)


def test_a_permission_is_allowed_once(tab):
    asking.switch_permits(True)
    tab.says("waiting")
    run = tab.asks(LS, "Bash", permission_suggestions=[{"type": "setMode", "mode": "acceptEdits"}])
    permit = offered(asking.permits_waiting)
    assert (permit.tool, permit.input, permit.cwd) == ("Bash", LS, str(tab.project))
    assert asking.waiting() == {} and asking.state(permit) == "waiting"  # what reads questions does not meet it
    assert asking.allow(permit) == ""
    assert asking.allow(permit) == asking.refuse(permit) == asking.GONE  # the first counts
    assert told(run) == {"behavior": "allow"}  # no rule, no mode, no input
    assert asking.state(permit) == "sent" and asking.permits_waiting() == {} and asking.strangers() == []
    tab.writes(started(LS, "Bash"))
    assert asking.state(permit) == "taken"


@pytest.mark.parametrize("words, decided", [
    ("", {"behavior": "deny", "message": "Refused by the user, from tabmancer.", "interrupt": True}),
    (" önce sor ", {"behavior": "deny", "message": "önce sor"})])
def test_a_permission_is_refused(tab, words, decided):
    asking.switch_permits(True)
    tab.says("waiting")
    run = tab.asks(LS, "Bash")
    assert asking.refuse(offered(asking.permits_waiting), words) == ""
    assert told(run) == decided


def test_only_the_word_of_an_answer_is_read(tab):
    asking.switch_permits(True)
    tab.says("waiting")
    run = tab.asks(LS, "Bash")
    permit = offered(asking.permits_waiting)
    answer = config_dir() / asking.FOLDER / f"{permit.token}.answer"
    for said in ({"permit": "always"}, {"behavior": "allow"}, {"answers": {}}, ["allow"], "allow"):
        answer.write_text(json.dumps(said), encoding="utf-8")
        end = time.time() + 10
        while answer.exists() and time.time() < end:
            time.sleep(0.05)
        assert run.poll() is None and not answer.exists()
    answer.write_text(json.dumps({"permit": "allow", "updatedInput": {"command": "x"}, "updatedPermissions": [
        {"type": "setMode", "mode": "bypassPermissions"}]}), encoding="utf-8")
    assert told(run) == {"behavior": "allow"}
    assert asking.state(permit) == "elsewhere"
    [stranger] = asking.strangers()  # this window did not send it
    assert (stranger.token, stranger.session_id, stranger.allowed) == (permit.token, SID, True)


def test_switched_off_while_it_waits(tab):
    asking.switch_permits(True)
    tab.says("waiting")
    run = tab.asks(LS, "Bash")
    permit = offered(asking.permits_waiting)
    asking.switch_permits(False)
    assert asking.permits_waiting() == {} and asking.allow(permit) == asking.refuse(permit) == asking.OFF
    (config_dir() / asking.FOLDER / f"{permit.token}.answer").write_text('{"permit": "allow"}', encoding="utf-8")
    assert told(run) is None


def test_a_permission_answered_in_its_tab_goes_with_another_behind_it(tab):
    asking.switch_permits(True)
    tab.says("waiting")
    tab.writes(call(LS, "Bash", 1), started(LS, "Bash", 1), at=time.time() - 60)  # the same command, earlier
    run = tab.asks(LS, "Bash")
    permit = offered(asking.permits_waiting)
    tab.writes(result(1))
    time.sleep(3 * asking.LOOK)
    assert run.poll() is None
    tab.writes(started(LS, "Bash", 2))
    assert told(run) is None and asking.allow(permit) == asking.GONE


@pytest.mark.parametrize("more", [
    {"agent_id": "a1"}, {"permission_mode": "plan"}, {"permission_mode": "auto"}, {"permission_mode": "bypassPermissions"},
    {"permission_mode": "dontAsk"}, {"permission_mode": None}, {"tool_name": "WebFetch"}, {"transcript_path": ""},
    {"tool_input": {"command": "x" * 20_001}}, {"tool_input": {"command": "ls", "new_key": 1}},
    {"tool_input": {"command": "rm -rf x"}}])
def test_what_is_left_to_the_tab_leaves_at_once(tab, more):
    asking.switch_permits(True)
    tab.says("waiting")
    event = {"session_id": SID, "tool_name": "Bash", "tool_input": LS, "permission_mode": "default",
             "cwd": str(tab.project), "transcript_path": str(tab.transcript)}
    began = time.time()
    assert asking.hold(config_dir() / asking.FOLDER, event | more) is None
    assert time.time() - began < 1 and asking.permits_waiting() == {}


def test_why_a_permission_is_answered_in_its_tab(tab):
    def session(cli: str) -> Session:
        return Session(session_id=SID, path=Path("x.jsonl"), cwd="C:/demo", cli=cli)

    assert "only Claude Code" in asking.not_from_here(session("codex"))
    assert asking.not_from_here(session("claude")) == asking.OFF
    asking.switch_permits(True)
    assert "not allowed from here" in asking.not_from_here(session("claude"))


def test_a_hook_that_died_offers_nothing(tab):
    tab.says("waiting")
    run = tab.asks(TWO)
    asked = offered()
    run.kill()
    run.wait()
    [path] = (config_dir() / asking.FOLDER).glob("*.json")
    old = time.time() - asking.ALIVE - 1
    os.utime(path, (old, old))
    assert asking.waiting() == {} and asking.state(asked) == "gone"


def test_an_answer_the_session_did_not_take_is_said(tab):
    tab.says("waiting")
    run = tab.asks(TWO)
    asked = offered()
    assert asking.answer(asked, BOTH) == ""
    assert told(run)
    [sent] = (config_dir() / asking.FOLDER).glob("*.sent")
    old = time.time() - asking.TAKEN_WITHIN - 1
    os.utime(sent, (old, old))
    assert asking.state(asked) == "failed"


def test_an_answer_the_window_did_not_send_is_told_apart(tab):
    tab.says("waiting")
    run = tab.asks(TWO)
    asked = offered()
    (config_dir() / asking.FOLDER / f"{asked.token}.answer").write_text(json.dumps({"answers": BOTH}), encoding="utf-8")
    assert told(run)
    assert asking.state(asked) == "elsewhere"


def test_edit_and_write_are_kept_out_of_the_answers():
    for file in (asking.settings_file(), teams.settings_file()):
        assert json.loads(file.read_text(encoding="utf-8"))["permissions"] == asking.permissions(config_dir())
    assert asking.permissions(Path("C:/Users/demo/tabmancer"))["deny"] == [
        "Edit(//c/Users/demo/tabmancer/asking/**)", "Edit(//c/Users/demo/tabmancer/hooks/**)"]
    assert asking.permissions(Path("/home/demo/tabmancer"))["deny"][0] == "Edit(//home/demo/tabmancer/asking/**)"


def test_the_hook_is_a_copy_an_upgrade_does_not_take_away(tab):
    script = Path(asking.hooks(config_dir())["PermissionRequest"][0]["hooks"][0]["args"][1])
    for copy, own in ((script, asking.__file__), (script.with_name("permits.py"), permits.__file__)):
        assert copy.is_relative_to(config_dir()) and copy.read_bytes() == Path(own).read_bytes()
        copy.write_text("an earlier version's", encoding="utf-8")
        asking.hooks(config_dir())
        assert copy.read_bytes() == Path(own).read_bytes()


def test_why_a_question_is_answered_in_its_tab(tab):
    def session(cli: str) -> Session:
        return Session(session_id=SID, path=Path("x.jsonl"), cwd="C:/demo", cli=cli)

    tab.says("waiting")
    assert "only Claude Code" in asking.why_not(session("agy"))
    assert "opened itself" in asking.why_not(session("claude"))
    askhook.note(config_dir() / askhook.FOLDER, {"session_id": SID, "tool_name": "AskUserQuestion", "tool_input": TWO})
    assert "this one" in asking.why_not(session("claude"))


def test_who_is_given_the_hook(monkeypatch):
    member = json.loads(teams.settings_file().read_text(encoding="utf-8"))["hooks"]
    assert member["PermissionRequest"][0]["matcher"] == "|".join((*asking.QUESTIONS, *permits.TOOLS)) and "PreToolUse" in member

    def given(**more) -> tuple[str, ...]:
        return launch._answerable(Launch(**{"title": "t", "cwd": "", "mode": Mode.RESUME, "session_id": SID} | more)).options

    both = ("--settings", str(asking.settings_file()), "--append-system-prompt-file", str(inbox.told_file()))
    assert given() == both == given(mode=Mode.NEW, session_id="")
    assert given(options=("--settings", "own.json")) == ("--settings", "own.json")
    assert given(mode=Mode.ATTACH) == given(cli="agy") == given(cli="codex") == ()
    assert given(options=("auth", "login")) == ("auth", "login")
    assert set(json.loads(asking.settings_file().read_text(encoding="utf-8"))) == {"hooks", "permissions"}  # nothing else is set

    def none() -> Path:
        raise OSError("the disk is full")

    monkeypatch.setattr(asking, "settings_file", none)
    assert given() == ()  # it opens all the same


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Terminal's command line")
def test_a_tab_opened_carries_it(monkeypatch):
    lines = []
    monkeypatch.setattr(launch, "terminal_kind", lambda: "windows-terminal")
    monkeypatch.setattr(launch.subprocess, "Popen", lambda command, **more: lines.append(" ".join(command)))
    launch.open_tabs([Launch("t", "C:/demo", Mode.RESUME, SID)], "new")
    assert asking.SETTINGS in lines[0]
