"""The question a session has on its screen for you (Session.asks). Claude Code's pid file says that it asks, its
transcript or the hook in a team member's settings (askhook) what; the other CLIs' own files say both. And as the
views hand it on."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tabmancer import agy, askhook, codex, teams
from tabmancer import sessions as S
from tabmancer import viewmodel as VM

WAITING = {"kind": "interactive", "status": "waiting", "waitingFor": "input needed"}
AT_WORK = {"kind": "interactive", "status": "busy"}
SID = "11111111-0000-4000-8000-000000000001"


PERMISSION = {"kind": "interactive", "status": "waiting", "waitingFor": "permission prompt"}


def line(kind: str, content: object, reply: str = "", **more) -> dict:
    message = {"role": kind, "content": content} | ({"id": reply} if reply else {})
    return {"type": kind, "timestamp": "2026-12-24T09:00:00Z", "cwd": "C:/demo", "message": message, **more}


def questions(*headers: str) -> dict:
    return {"questions": [{"header": h, "question": f"Which {h or 'way of signing in'} do you want?", "options": [],
                           "multiSelect": False} for h in headers]}


def call(name: str = "AskUserQuestion", given: dict | None = None, use: str = "q1", reply: str = "r1", **more) -> dict:
    given = questions("Auth method") if given is None else given
    return line("assistant", [{"type": "tool_use", "id": use, "name": name, "input": given}], reply, **more)


def result(use: str = "q1", **more) -> dict:
    return line("user", [{"type": "tool_result", "tool_use_id": use, "content": "Your questions have been answered"}], **more)


PROMPT = line("user", "add the login page")


@pytest.fixture
def read(tmp_path):
    """The session of a transcript of these records, as a running process says it stands (None: not open)."""
    path = tmp_path / f"{SID}.jsonl"

    def session(*records: dict, live: dict | None = WAITING, follow: bool = False) -> S.Session:
        path.write_text("".join(json.dumps(r) + "\n" for r in (PROMPT, *records)), encoding="utf-8")
        found = S.read_session(path, strict=True, follow=follow)
        S.mark_live(found, live)
        return found
    return session


def test_a_question_with_no_answer_is_asked_by_its_header(read):
    assert read(call()).asks == "Auth method"


def test_more_questions_are_counted_in_one_call_or_two(read):
    assert read(call(given=questions("Auth method", "Colour", "Size"))).asks == "Auth method +2"
    assert read(call(), call(given=questions("Colour"), use="q2")).asks == "Auth method +1"
    assert read(call(), call(given=questions("Colour"), use="q2"), result("q1")).asks == "Colour"


def test_one_without_a_header_is_asked_by_its_text_cut_short(read):
    assert read(call(given=questions(""))).asks == "Which way of signing in do you want?"
    long = {"questions": [{"question": "Which one? " * 30}]}
    asks = read(call(given=long)).asks
    assert len(asks) == S.ASK_CHARS and asks.endswith("…")


@pytest.mark.parametrize("given", [{}, {"questions": "?"}, {"questions": []}, {"questions": [None]}, {"questions": [{}]}])
def test_a_shape_not_known_is_still_a_question(read, given):
    assert read(call(given=given)).asks == "question"


def test_a_plan_waits_to_be_approved(read):
    assert read(call("ExitPlanMode", {"plan": "1. Do it"})).asks == S.PLAN_READY
    assert read(call("ExitPlanMode", {"plan": "1. Do it"}), live=PERMISSION).asks == S.PLAN_READY
    assert read(call("ExitPlanMode", {"plan": "1. Do it"}), result()).asked == ""


def test_a_question_whose_words_are_not_on_disk_yet_is_still_a_question(read):
    """As Claude Code has it: the question is written down with its answer."""
    assert read().asks == S.NO_WORDS == "asks you"
    assert read(live=AT_WORK).asks == ""
    assert read(live=PERMISSION).asks == ""
    assert read(live={"kind": "interactive", "status": "waiting", "waitingFor": "dialog open"}).asks == ""


def test_any_answer_ends_it(read):
    assert read(call(), result()).asked == ""
    turned_down = line("user", [{"type": "tool_result", "tool_use_id": "q1", "is_error": True, "content": "The user doesn't want"}])
    assert read(call(), turned_down).asked == ""


def test_it_waits_on_whatever_is_written_meanwhile(read):
    beside = line("assistant", [{"type": "tool_use", "id": "b1", "name": "Bash", "input": {"command": "ls"}}], "r1")
    meanwhile = [beside, result("b1"), {"type": "queue-operation", "operation": "enqueue", "content": "later"},
                 {"type": "custom-title", "customTitle": "login"}, {"type": "mode", "mode": "default"},
                 line("assistant", [{"type": "text", "text": "looking"}], "r9", isSidechain=True)]
    assert read(call(), *meanwhile).asks == "Auth method"


def test_a_session_that_went_on_without_an_answer_asks_no_more(read):
    assert read(call(), line("assistant", [{"type": "text", "text": "Then I choose."}], "r2")).asked == ""
    assert read(call(), line("user", "never mind, use a password")).asked == ""


def test_a_subagents_question_is_not_the_sessions(read):
    assert read(call(isSidechain=True)).asked == ""


def test_other_tools_ask_nothing(read):
    assert read(call("Bash", {"command": "ls"})).asked == ""


@pytest.mark.parametrize(("live", "asks"), [
    (None, ""),  # closed with the question on its screen
    ({"kind": "interactive", "status": "idle"}, ""),  # opened again since: at its prompt
    (PERMISSION, ""),
    ({"kind": "background", "state": "blocked", "waitingFor": "input needed"}, "Auth method"),
])
def test_only_an_open_session_that_waits_asks(read, live, asks):
    assert read(call(), live=live).asks == asks


def test_it_is_followed_as_the_transcript_grows(tmp_path):
    path = tmp_path / f"{SID}.jsonl"
    path.write_text(json.dumps(PROMPT) + "\n", encoding="utf-8")
    seen = []
    whole = json.dumps(call()) + "\n"
    for piece in ("", whole[:40], whole[40:], json.dumps({"type": "mode", "mode": "default"}) + "\n", json.dumps(result()) + "\n"):
        with path.open("a", encoding="utf-8") as file:
            file.write(piece)
        session = S.read_session(path, strict=True, follow=True)
        S.mark_live(session, WAITING)
        seen.append(session.asked)
    assert seen == ["", "", "Auth method", "Auth method", ""]


def test_a_look_at_a_closed_moment_does_not_lose_it(read):
    from dataclasses import replace

    session = read(call(), live=None)
    assert session.asks == ""
    again = replace(session)  # the poll's copy of an unchanged transcript
    S.mark_live(again, WAITING)
    assert again.asks == "Auth method"
    assert S._from_cache(json.loads(json.dumps(S._to_cache(session)))).asked == "Auth method"


# --- its words, noted as it asks, by the hook in a team member's settings ----------------------------------------

def asks_now(tool: str = "AskUserQuestion", given: dict | None = None, session: str = SID) -> dict:
    """What Claude Code hands a PreToolUse hook."""
    return {"session_id": session, "hook_event_name": "PreToolUse", "tool_name": tool, "cwd": "C:/demo",
            "tool_input": questions("Yöntem", "Colour") if given is None else given}


def since(ago: float = 0.0) -> dict:
    return {"statusUpdatedAt": round((time.time() - ago) * 1000)}


@pytest.fixture
def asked_folder() -> Path:
    from tabmancer.config import config_dir

    return config_dir() / askhook.FOLDER


def test_a_members_settings_carry_the_hook_and_running_it_gives_the_words(read, tmp_path, asked_folder):
    given = json.loads(teams.settings_file().read_text(encoding="utf-8"))
    assert given["crossSessionInbound"] == "accept" and "PreToolUse" in given["hooks"]
    [entry] = given["hooks"]["PreToolUse"]
    assert entry["matcher"] == "AskUserQuestion|ExitPlanMode"  # no other tool runs anything
    [hook] = entry["hooks"]
    assert hook["async"] is True
    project = tmp_path / "project"  # a project with files named as Python's own: none of them is run
    project.mkdir()
    for name in ("json.py", "re.py", "tabmancer.py"):
        (project / name).write_text("raise SystemExit('the project was imported')", encoding="utf-8")
    done = subprocess.run([hook["command"], *hook["args"]], input=json.dumps(asks_now(), ensure_ascii=False).encode(),
                          capture_output=True, cwd=project, timeout=60, check=False)
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")  # says nothing to Claude Code
    assert read(live=WAITING | since()).asks == "Yöntem +1"
    assert [p.name for p in asked_folder.iterdir()] == [f"{SID}.json"]


def test_the_hook_runs_where_isolated_python_does_not_find_tabmancer(tmp_path, asked_folder):
    """As after `pip install --user`: -I leaves that folder out. Here a copy of the package, run by the Python this
    environment was made from, which has no tabmancer."""
    base = getattr(sys, "_base_executable", "") or sys.executable
    found = "import importlib.util as u, sys; sys.exit(u.find_spec('tabmancer') is not None)"
    if subprocess.run([base, "-I", "-c", found], timeout=60, check=False).returncode:
        pytest.skip("this Python has tabmancer in its own folders")
    package = Path(askhook.__file__).parent
    copy = tmp_path / "user-site" / "tabmancer"
    shutil.copytree(package, copy, ignore=shutil.ignore_patterns("__pycache__", "desktop"))
    done = subprocess.run([base, "-I", str(copy / "askhook.py"), str(asked_folder)], input=json.dumps(asks_now()).encode(),
                          capture_output=True, timeout=60, check=False)
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")
    assert askhook.noted(asked_folder, SID, time.time()) == "Yöntem +1"


def test_a_plan_noted_is_told_from_a_permission(read, asked_folder):
    askhook.note(asked_folder, asks_now("ExitPlanMode", {"plan": "1. Do it"}))
    assert read(live=PERMISSION | since()).asks == S.PLAN_READY
    askhook.note(asked_folder, asks_now())
    session = read(live=PERMISSION | since())
    assert (session.asks, session.asked) == ("", "")


def test_the_words_of_an_earlier_question_are_not_this_ones(read, asked_folder):
    askhook.note(asked_folder, asks_now())
    assert read(live=WAITING | since(ago=300)).asks == "Yöntem +1"  # it has waited for five minutes on it
    assert read(live=WAITING | since(ago=-60)).asks == S.NO_WORDS  # a minute after it, another one
    assert read(live=AT_WORK | since()).asks == ""


def test_since_when_it_waits_is_in_its_pid_file_where_the_agents_list_does_not_say(read, asked_folder, monkeypatch):
    askhook.note(asked_folder, asks_now())
    monkeypatch.setattr(S, "_registry_sessions", lambda: [{"sessionId": "other"}, {"sessionId": SID, **since()}])
    assert read(live=WAITING).asks == "Yöntem +1"
    monkeypatch.setattr(S, "_registry_sessions", list)
    assert read(live=WAITING).asks == S.NO_WORDS


@pytest.mark.parametrize("text", ["", "{", "[]", "{}", '{"at": "now", "asked": "x"}', '{"at": null, "asked": "x"}'])
def test_a_note_that_cannot_be_read_is_none(asked_folder, text):
    asked_folder.mkdir(parents=True)
    (asked_folder / f"{SID}.json").write_text(text, encoding="utf-8")
    assert askhook.noted(asked_folder, SID, 0.0) == ""


def test_only_a_question_of_a_real_session_id_is_noted_and_old_notes_go(asked_folder):
    import os

    askhook.note(asked_folder, asks_now())
    old = asked_folder / f"{SID}.json"
    os.utime(old, (time.time() - 3 * 86400,) * 2)
    for event in (asks_now(session="../../elsewhere"), asks_now(session=""), asks_now("Bash", {"command": "ls"}), {}):
        askhook.note(asked_folder, event)
    assert [p.name for p in asked_folder.iterdir()] == [old.name]
    askhook.note(asked_folder, asks_now(session="22222222-0000-4000-8000-000000000002"))
    assert [p.name for p in asked_folder.iterdir()] == ["22222222-0000-4000-8000-000000000002.json"]


def test_the_settings_an_earlier_version_wrote_get_the_hook_and_are_then_left_alone():
    from tabmancer.config import write_json

    write_json(teams.SETTINGS_FILE, {"crossSessionInbound": "accept"})
    path = teams.settings_file()
    assert "hooks" in json.loads(path.read_text(encoding="utf-8"))
    before = path.stat().st_mtime_ns
    assert teams.settings_file().stat().st_mtime_ns == before


# --- as the views hand it on ------------------------------------------------------------------------------

def test_the_views_say_it_of_a_session_and_of_a_team_member(read, tmp_path):
    session = read(call())
    session.cwd = str(tmp_path)
    team = teams.new_team("shop", str(tmp_path), "Build it", teams.parse_members("api: endpoints"))
    state = teams.TeamState(team, {"lead": None, "api": session}, [])
    view = VM.build({SID: session}, hidden=set(), pinned=set(), git={}, team_states={"shop": state}, tokens={},
                    limits=[], armed={}, queued={})
    [row] = view.sessions
    assert row.asks == "Auth method"
    assert {m.name: m.asks for m in view.teams[0].members} == {"lead": "", "api": "Auth method"}


# --- the other CLIs -----------------------------------------------------------------------------------------

def agy_record(kind: str, **more) -> dict:
    return {"type": kind, "status": "DONE", "created_at": "2026-12-24T09:00:00Z", "source": "MODEL", **more}


@pytest.mark.parametrize(("packed", "results"), [
    (False, ("GENERIC", "GENERIC")), (True, ("GENERIC", "GENERIC")),
    (False, ("VIEW_FILE", "ASK_QUESTION"))])  # an older agy's names for the same two
def test_agys_question_waits_until_its_result(tmp_path, packed, results):
    path = tmp_path / "transcript.jsonl"
    asked = [{"question": "Which way of signing in?", "options": ["a", "b"], "is_multi_select": False}, {"question": "And then?"}]
    records = [agy_record("USER_INPUT", source="USER_EXPLICIT", content="<USER_REQUEST>add a login</USER_REQUEST>"),
               agy_record("PLANNER_RESPONSE", tool_calls=[
                   {"name": "read_file", "args": {}},
                   {"name": "ask_question", "args": {"questions": json.dumps(asked) if packed else asked}}])]
    said = []
    for more in ([], [agy_record(results[0], content="the file")], [agy_record(results[1], content="A1: a")]):
        records += more
        path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
        said.append(agy._read_transcript(path)["asked"])
    assert said == ["", "Which way of signing in? +1", ""]


def test_agys_plan_is_not_a_question_as_it_goes_on_by_itself(tmp_path):
    path = tmp_path / "transcript.jsonl"
    path.write_text(json.dumps(agy_record("PLANNER_RESPONSE", tool_calls=[{"name": "exit_plan_mode", "args": {"plan": "x"}}])) + "\n",
                    encoding="utf-8")
    assert agy._read_transcript(path)["asked"] == ""


def test_an_open_agys_question_reaches_the_session_at_a_poll(tmp_path, monkeypatch):
    path = tmp_path / "transcript.jsonl"
    path.write_text(json.dumps(agy_record("PLANNER_RESPONSE", tool_calls=[
        {"name": "ask_question", "args": {"questions": [{"question": "Which one?"}]}}])) + "\n", encoding="utf-8")
    monkeypatch.setattr(agy, "transcript_path", lambda sid: path)
    monkeypatch.setattr(agy, "_step_detail", lambda sid: (2, "", None, ""))
    before = S.Session(session_id=SID, path=path, cli="agy", exit=S.Exit.RUNNING, status=S.Status.RUNNING, live_state="busy")
    assert agy.with_live_state(before, opened={SID}).asks == "Which one?"


def codex_record(kind: str, **payload) -> dict:
    return {"timestamp": "2026-12-24T09:00:00Z", "type": kind, "payload": payload}


@pytest.mark.parametrize(("then", "asked"), [
    ([], "Auth method +1"),
    ([codex_record("response_item", type="function_call_output", call_id="other", output="{}")], "Auth method +1"),
    ([codex_record("response_item", type="function_call_output", call_id="c1", output="{}")], ""),
    ([codex_record("event_msg", type="turn_aborted")], ""),
])
def test_codexs_question_is_the_call_with_no_output(then, asked):
    ask = codex_record("response_item", type="function_call", name="request_user_input", call_id="c1",
                       arguments=json.dumps(questions("Auth method", "Colour")))
    session = S.Session(session_id=SID, path=Path("x"), cli="codex", last_active=datetime.now() - timedelta(minutes=1))
    codex._read_tail([ask, *then], session)
    session.exit = S.Exit.RUNNING
    assert session.asks == asked
