"""A session's question answered from tabmancer (asking.py): what waits, what is sent, and the hook that carries it,
run as Claude Code runs it, beside a pid file that says what the session does."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tabmancer import askhook, asking, launch, teams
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
        self.env = {**os.environ, "CLAUDE_CONFIG_DIR": str(home)}
        self.ran: list[subprocess.Popen] = []

    def says(self, status: str) -> None:
        written = self.file.with_suffix(".new")
        written.write_text(json.dumps({"pid": os.getpid(), "sessionId": SID, "status": status,
                                       "statusUpdatedAt": round(time.time() * 1000)}), encoding="utf-8")
        os.replace(written, self.file)

    def asks(self, given: dict, tool: str = "AskUserQuestion") -> subprocess.Popen:
        [entry] = json.loads(asking.settings_file().read_text(encoding="utf-8"))["hooks"]["PermissionRequest"]
        [hook] = entry["hooks"]
        run = subprocess.Popen([hook["command"], *hook["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, env=self.env, cwd=self.file.parent)
        self.ran.append(run)
        event = {"session_id": SID, "hook_event_name": "PermissionRequest", "tool_name": tool, "tool_input": given}
        run.stdin.write(json.dumps(event, ensure_ascii=False).encode())
        run.stdin.close()
        run.stdin = None
        return run


@pytest.fixture
def tab(tmp_path, monkeypatch):
    home = tmp_path / "claude-home"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home))
    made = Tab(home)
    yield made
    for run in made.ran:
        run.kill()
        run.communicate()


def offered() -> asking.Asking:
    end = time.time() + 20
    while time.time() < end:
        if SID in (now := asking.waiting()):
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


def test_a_permission_is_never_offered(tab):
    tab.says("waiting")
    assert told(tab.asks({"command": "ls"}, "Bash")) is None
    [entry] = asking.hooks(config_dir())["PermissionRequest"]
    assert entry["matcher"] == "AskUserQuestion|ExitPlanMode"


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
    assert script.is_relative_to(config_dir()) and script.read_bytes() == Path(asking.__file__).read_bytes()
    script.write_text("an earlier version's", encoding="utf-8")
    asking.hooks(config_dir())
    assert script.read_bytes() == Path(asking.__file__).read_bytes()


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
    assert member["PermissionRequest"][0]["matcher"] == asking.TOOLS and "PreToolUse" in member

    def given(**more) -> tuple[str, ...]:
        return launch._answerable(Launch(**{"title": "t", "cwd": "", "mode": Mode.RESUME, "session_id": SID} | more)).options

    assert given() == ("--settings", str(asking.settings_file())) == given(mode=Mode.NEW, session_id="")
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
