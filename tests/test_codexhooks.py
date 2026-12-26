"""Codex's two hooks (codexhooks): a member's messages while it works, the note of a question for your OK, and what
install and remove leave in Codex's hooks.json. No Codex runs: events in the shape of its published schemas."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import tabmancer
from tabmancer import codex, codexbus, codexhooks, teambus, teams

SID = "019a1111-2222-7333-8444-555555555555"
MEMBER = {"TABMANCER_TEAM": "shop", "TABMANCER_MEMBER": "rev"}


@pytest.fixture
def home(tmp_path, monkeypatch) -> Path:
    folder = tmp_path / "codex"
    folder.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(folder))
    return folder


@pytest.fixture
def shop(tmp_path, home):
    (tmp_path / "shop").mkdir()
    team = teams.new_team("shop", str(tmp_path / "shop"), "Build checkout",
                          teams.parse_members("lead: orchestrate @opus\nrev: reviews diffs @codex", lead_ok=True))
    teams.save({"shop": team})
    teambus.install("shop", team.created, ["lead", "rev"])
    teambus.write_presence("shop", "rev", cli="codex", pid=os.getpid())
    teambus.save_binding("shop", "rev", SID, cli="codex", created=team.created)


def event(kind: str = "PostToolUse", tool: str = "Bash", given: object = None, **more) -> dict:
    return {"session_id": SID, "turn_id": "t1", "transcript_path": None, "cwd": "C:\\demo\\shop", "hook_event_name": kind,
            "model": "gpt-6-luna", "permission_mode": "default", "tool_name": tool,
            "tool_input": {"command": "git push"} if given is None else given, **more}


def run(told: dict | str, environ: dict | None = None) -> str:
    out = io.StringIO()
    text = told if isinstance(told, str) else json.dumps(told)
    assert codexhooks.hook(io.StringIO(text), out, MEMBER if environ is None else environ) == 0
    return out.getvalue()


def unread() -> list[str]:
    return [m["text"] for m in teambus.unread("shop", "rev")]


# --- messages while it works ------------------------------------------------------------------------

def test_a_member_at_work_gets_its_messages_after_a_tool_and_once(shop):
    teambus.send("shop", "lead", "rev", "stop, d\u00fczelt: the API \u201cchanged\u201d")
    said = run(event())
    assert said.isascii()
    given = json.loads(said)["hookSpecificOutput"]
    assert given["hookEventName"] == "PostToolUse" and "d\u00fczelt: the API \u201cchanged\u201d" in given["additionalContext"]
    assert "from lead" in given["additionalContext"] and set(json.loads(said)) == {"hookSpecificOutput"}
    assert unread() == [] and run(event()) == ""


@pytest.mark.parametrize("told, environ", [
    (event(agent_id="a1", agent_type="worker"), MEMBER),  # a subagent of the member
    (event(session_id="019a9999-2222-7333-8444-555555555555"), MEMBER),  # another Codex, started from its shell
    (event(tool="mcp__tabmancer__team_inbox", given={}), MEMBER),  # it has just shown them
    (event(), {}), (event(), {"TABMANCER_TEAM": "shop"}), (event("Stop"), MEMBER), (event(session_id="../x"), MEMBER),
    ("", MEMBER), ("[1]", MEMBER), ("{", MEMBER),
])
def test_nobody_else_takes_them(shop, told, environ):
    teambus.send("shop", "lead", "rev", "hello")
    assert run(told, environ) == "" and unread() == ["hello"]


def test_a_member_whose_thread_is_not_known_yet_is_told_nothing(shop):
    teambus._bindings_path("shop").unlink()
    teambus.send("shop", "lead", "rev", "hello")
    assert run(event()) == "" and unread() == ["hello"]


def test_many_long_messages_go_in_parts_and_a_very_long_one_alone(shop):
    for text in ("a" * 5000, "b" * 5000, "c" * 20000, "d"):
        teambus.send("shop", "lead", "rev", text)
    left = []
    for _ in range(4):
        assert run(event())
        left.append([text[0] for text in unread()])
    assert left == [["b", "c", "d"], ["c", "d"], ["d"], []]


def test_what_cannot_be_said_stays_unread(shop):
    class Gone(io.StringIO):
        def write(self, text: str) -> int:
            raise OSError("the pipe is closed")

    teambus.send("shop", "lead", "rev", "hello")
    assert codexhooks.hook(io.StringIO(json.dumps(event())), Gone(), MEMBER) == 0 and unread() == ["hello"]


# --- who hands over what: the hook, or codex queue ----------------------------------------------------

def turn(home: Path, *records: tuple[str, dict]) -> Path:
    path = home / "sessions" / "2026" / "12" / "26" / f"rollout-2026-12-26T10-00-00-{SID}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [("session_meta", {"id": SID, "cwd": "C:\\demo\\shop", "source": "cli"}),
            ("event_msg", {"type": "user_message", "message": "review it"}), ("event_msg", {"type": "task_started"}), *records]
    path.write_text("".join(json.dumps({"timestamp": "2026-12-26T10:00:00Z", "type": kind, "payload": payload}) + "\n"
                            for kind, payload in rows), encoding="utf-8")
    return path


OVER = ("event_msg", {"type": "task_complete", "last_agent_message": "ok"})


@pytest.mark.parametrize("hooked, over, queued", [(True, False, 0), (True, True, 1), (False, False, 1)])
def test_a_running_turn_is_left_to_the_hook_where_it_runs(shop, home, monkeypatch, hooked, over, queued):
    turn(home, *[OVER] * over)
    if hooked:
        run(event())
    teambus.send("shop", "lead", "rev", "hello")
    monkeypatch.setattr(codexbus.shutil, "which", lambda name: "C:\\npm\\codex.exe")
    calls: list = []

    class Rounds(threading.Event):
        left = 3

        def wait(self, timeout=None):
            self.left -= 1
            return self.left < 0

    def queue(command, **_):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    codexbus.watch("shop", "rev", Rounds(), queue, 0.01)
    assert len(calls) == queued and unread() == ([] if queued else ["hello"])


def test_whether_a_turn_runs(home):
    assert codex.at_work(SID) is False and codex.at_work("") is False
    turn(home)
    assert codex.at_work(SID) is True
    turn(home, OVER)
    assert codex.at_work(SID) is False


# --- it asks for your OK ------------------------------------------------------------------------------

@pytest.mark.parametrize("tool, given, what", [
    ("Bash", {"command": "git push", "description": "publish it"}, "Run git push"),
    ("apply_patch", {"command": "*** Begin Patch\n*** Update File: src/cart.py\n@@\n*** End Patch"}, "Edit cart.py"),
    ("mcp__github__create_issue", {"title": "x"}, "create issue"), ("Bash", None, "Run git push"), ("Bash", [1], ""),
])
def test_a_question_for_your_ok_is_noted_and_never_answered(home, tool, given, what):
    assert run(event("PermissionRequest", tool, given, agent_id="a1"), {}) == ""
    noted = codexhooks.asked(SID)
    assert noted.what == what and abs((datetime.now() - noted.at).total_seconds()) < 60
    assert [path.name for path in codexhooks._notes().iterdir()] == [f"{SID}.json"]
    run(event(), {})  # it ran: you said yes
    assert codexhooks.asked(SID) is None


def test_old_notes_go_and_odd_ones_say_nothing(home):
    run(event("PermissionRequest"), {})
    old = codexhooks._notes() / "019a0000-old-note.json"
    old.write_text("{}", encoding="utf-8")
    os.utime(old, (0, 0))
    run(event("PermissionRequest"), {})
    assert not old.exists()
    for text in ("", "[]", "{}", '{"at": 5}', '{"at": "soon"}'):
        (codexhooks._notes() / f"{SID}.json").write_text(text, encoding="utf-8")
        assert codexhooks.asked(SID) is None
    assert codexhooks.asked("..\\config") is None


def test_a_noted_question_shows_at_once_and_only_until_it_is_answered(home):
    def ago(seconds: float) -> str:
        return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat()

    def state(*records: dict) -> tuple[str, str]:
        path = turn(home)
        rows = [json.loads(row) for row in path.read_text(encoding="utf-8").splitlines()]
        path.write_text("".join(json.dumps({**row, "timestamp": ago(9)} if "timestamp" not in row else row) + "\n"
                                for row in [*({k: v for k, v in r.items() if k != "timestamp"} for r in rows), *records]),
                        encoding="utf-8")
        session = codex.read(path)
        codex._mark_open(session, frozenset({SID}), frozenset(), datetime.now())
        return session.live_state, session.last_action

    script = {"timestamp": ago(8), "type": "response_item", "payload": {
        "type": "custom_tool_call", "name": "exec", "call_id": "c1", "input": "await tools.mcp__github__create_issue(it)"}}
    done = {"timestamp": ago(-5), "type": "event_msg", "payload": {"type": "item_completed", "item": {
        "type": "McpToolCall", "server": "github", "tool": "create_issue", "arguments": {}, "status": "completed"}}}
    assert state(script) == ("busy", "create issue")  # it may take any time: nothing to go by
    run(event("PermissionRequest", "Bash"), {})
    assert state(script) == ("permission", "Run git push")
    assert state(script, done)[0] == "busy"  # answered, whatever became of the note
    assert state(script, {**done, "payload": {"type": "turn_aborted"}})[0] == "idle"


# --- install and remove -------------------------------------------------------------------------------

THEIRS = {"description": "mine", "hooks": {"PostToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "lint"}]}],
                                           "Stop": [{"hooks": [{"type": "command", "command": "bell"}]}]}}


def test_install_adds_two_entries_and_remove_leaves_the_folder_as_it_was(home):
    assert codexhooks.status() == "missing" and list(home.iterdir()) == []
    done, said = codexhooks.install()
    assert done and "/hooks" in said and codexhooks.status() == "installed"
    hooks = json.loads((home / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    assert set(hooks) == {"PostToolUse", "PermissionRequest"}
    [asks], [works] = hooks["PermissionRequest"][0]["hooks"], hooks["PostToolUse"][0]["hooks"]
    assert asks["async"] is True and "async" not in works  # a question is not held up, messages must arrive
    before = (home / "hooks.json").read_bytes()
    assert codexhooks.install()[0] and (home / "hooks.json").read_bytes() == before  # else Codex asks you again
    assert codexhooks.remove()[0] and list(home.iterdir()) == []
    assert codexhooks.remove() == (True, "Codex has none of tabmancer's hooks.")


def test_your_own_hooks_stay_and_are_kept_as_they_were(home):
    (home / "hooks.json").write_text(json.dumps(THEIRS), encoding="utf-8")
    assert codexhooks.install()[0]
    now = json.loads((home / "hooks.json").read_text(encoding="utf-8"))
    assert now["hooks"]["PostToolUse"][0] == THEIRS["hooks"]["PostToolUse"][0] and len(now["hooks"]["PostToolUse"]) == 2
    assert now["hooks"]["Stop"] == THEIRS["hooks"]["Stop"] and now["description"] == "mine"
    assert json.loads((home / "hooks.json.before-tabmancer").read_text(encoding="utf-8")) == THEIRS
    assert codexhooks.remove()[0]
    assert json.loads((home / "hooks.json").read_text(encoding="utf-8")) == THEIRS
    assert [path.name for path in home.iterdir()] == ["hooks.json"]


def test_an_older_ones_entries_are_replaced(home, monkeypatch):
    codexhooks.install()
    monkeypatch.setattr(codexhooks, "TIMEOUT", 20)
    assert codexhooks.status() == "outdated" and codexhooks.install()[0] and codexhooks.status() == "installed"
    assert all(len(groups) == 1 for groups in json.loads((home / "hooks.json").read_text(encoding="utf-8"))["hooks"].values())


@pytest.mark.parametrize("text", ["{", "[]", '{"hooks": []}', '{"hooks": {"Stop": {}}}'])
def test_a_file_that_cannot_be_read_is_left_alone(home, text, capsys):
    (home / "hooks.json").write_text(text, encoding="utf-8")
    assert codexhooks.status() == "unreadable"
    assert codexhooks.main(["install"]) == 1 and codexhooks.main(["remove"]) == 1
    assert (home / "hooks.json").read_text(encoding="utf-8") == text and len(list(home.iterdir())) == 1
    assert "Nothing installed" in capsys.readouterr().err


def test_without_a_codex_folder_none_is_made(home):
    home.rmdir()
    assert codexhooks.install()[0] is False and not home.exists()


def test_a_hook_of_yours_beside_one_of_ours_stays(home):
    codexhooks.install()
    whole = json.loads((home / "hooks.json").read_text(encoding="utf-8"))
    bell = {"type": "command", "command": "bell"}
    whole["hooks"]["PostToolUse"][0]["hooks"].append(bell)  # put into our entry by hand
    (home / "hooks.json").write_text(json.dumps(whole), encoding="utf-8")
    assert codexhooks.status() == "outdated" and codexhooks.remove()[0]
    assert json.loads((home / "hooks.json").read_text(encoding="utf-8")) == {"hooks": {"PostToolUse": [{"hooks": [bell]}]}}


@pytest.mark.parametrize("fails", ["_write", "copy2"])
def test_a_folder_that_cannot_be_written_is_said(home, monkeypatch, capsys, fails):
    def no(*_args, **_kwargs):
        raise PermissionError(13, "Access is denied")

    (home / "hooks.json").write_text(json.dumps(THEIRS), encoding="utf-8")
    monkeypatch.setattr(codexhooks if fails == "_write" else codexhooks.shutil, fails, no)
    assert codexhooks.main(["install"]) == 1
    assert "Nothing installed" in (said := capsys.readouterr().err) and "Access is denied" in said
    assert json.loads((home / "hooks.json").read_text(encoding="utf-8")) == THEIRS


def test_the_command_says_how_it_stands(home, capsys):
    def says(*args: str) -> tuple[int, str]:
        code = codexhooks.main(list(args))
        out = capsys.readouterr()
        return code, out.out + out.err

    assert says("status") == (0, codexhooks.SAYS["missing"] + "\n")
    assert says("install")[0] == 0 and says("status") == (0, codexhooks.SAYS["installed"] + "\n")
    assert says("remove")[0] == 0 and says("status") == (0, codexhooks.SAYS["missing"] + "\n")
    (home / "hooks.json").write_text("{", encoding="utf-8")
    assert says("status") == (0, codexhooks.SAYS["unreadable"] + "\n")
    code, said = says("instal")
    assert code == 2 and "usage" in said


def test_a_question_that_cannot_be_put_into_words_is_noted_all_the_same(home, monkeypatch):
    monkeypatch.setattr(codexhooks, "_what", lambda *_: 1 / 0)
    assert run(event("PermissionRequest")) == ""
    assert codexhooks.asked(SID).what == ""


@pytest.mark.skipif(sys.platform != "win32", reason="cmd.exe's quoting")
def test_a_python_in_a_folder_with_a_space_is_quoted(monkeypatch):
    monkeypatch.setattr(teambus, "console_python", lambda python="": "C:\\Program Files\\Python\\python.exe")
    [run_it] = codexhooks.entries()["PostToolUse"]["hooks"]
    assert run_it["command"].startswith('"C:\\Program Files\\Python\\python.exe" -I ')


def test_the_command_as_written_hands_the_messages_over(shop):
    [run_it] = codexhooks.entries()["PostToolUse"]["hooks"]
    whose = subprocess.run([sys.executable, "-I", "-c", "import tabmancer; print(tabmancer.__file__)"], capture_output=True,
                           text=True, check=False).stdout.strip()
    if Path(whose or ".") != Path(tabmancer.__file__):
        pytest.skip("this Python runs another tabmancer than the one under test")
    teambus.send("shop", "lead", "rev", "hello")
    done = subprocess.run(run_it["command"], shell=True, input=json.dumps(event()), capture_output=True, text=True,
                          env={**os.environ, **MEMBER}, check=False, timeout=60)
    assert "hello" in json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"] and unread() == []
