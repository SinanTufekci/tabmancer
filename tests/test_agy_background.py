"""A command an agy leaves running in the background: a start line in its transcript with no end line after it,
for an agy that is running now. The row says "background command", as a Claude session's does for its shells.
Transcript lines are in the shape agy writes them (ids and paths made up); no agy runs, no real process is read."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

import pytest

from tabmancer import agy, viewmodel
from tabmancer.sessions import Exit, Session, Status

SID = "11111111-0000-4000-8000-000000000001"
OTHER = "22222222-0000-4000-8000-000000000002"
UP = "2026-12-02T09:00:00Z"  # the agy started
LATER = "2026-12-02T10:00:00Z"
STARTED = agy._when(UP)


def start(task: int, command: str = "python -m pytest tests", at: str = LATER, rtype: str = "GENERIC", sid: str = SID) -> dict:
    return {"step_index": task, "source": "MODEL", "type": rtype, "status": "RUNNING", "created_at": at,
            "content": f"Created At: {at}\nTool is running as a background task with task id: {sid}/task-{task}\n"
                       f"Task Description: {command}\nTask logs are available at: file:///C:/agy/brain/{sid}/tasks/task-{task}.log\n"}


def ended(task: int, how: str = "finished with", at: str = LATER, sid: str = SID) -> dict:
    result = "Command exited with code 0." if how == "finished with" else "Tool execution was canceled"
    return {"step_index": task + 5, "source": "SYSTEM", "type": "SYSTEM_MESSAGE", "status": "DONE", "created_at": at,
            "content": "The following is a <SYSTEM_MESSAGE> not actually sent by the user.\n\n<SYSTEM_MESSAGE>\n"
                       f"[Message] timestamp={at} sender={sid}/task-{task} priority=MESSAGE_PRIORITY_HIGH "
                       f'content=Task id "{sid}/task-{task}" {how} result:\n{result}\n</SYSTEM_MESSAGE>'}


def cancelled(task: int, at: str = LATER, sid: str = SID) -> dict:
    return {"step_index": task + 6, "source": "MODEL", "type": "GENERIC", "status": "DONE", "created_at": at,
            "content": f'Created At: {at}\nCompleted At: {at}\nTask "{sid}/task-{task}" cancelled.'}


def polled(task: int, at: str = LATER, sid: str = SID) -> dict:
    """A look at a task, not its start: 'Status: RUNNING' beside its id."""
    return {"step_index": task + 7, "source": "MODEL", "type": "GENERIC", "status": "DONE", "created_at": at,
            "content": f"Created At: {at}\nTask: {sid}/task-{task}\nStatus: RUNNING\nLog: file:///C:/agy/tasks/task-{task}.log\n"}


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "agy"
    (home / "conversations").mkdir(parents=True)
    monkeypatch.setattr(agy, "home", lambda: home)
    monkeypatch.setattr(agy, "_rows", list)
    return home


def write(home: Path, *records: dict, sid: str = SID) -> None:
    path = agy.transcript_path(sid)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")


def steps(home: Path, newest: int, sid: str = SID) -> None:
    con = sqlite3.connect(home / "conversations" / f"{sid}.db")
    con.execute("CREATE TABLE IF NOT EXISTS steps (idx integer PRIMARY KEY, step_type integer, status integer)")
    con.executemany("INSERT INTO steps VALUES (?, 132, ?)", [(0, 3), (1, newest)])
    con.commit()
    con.close()


def listed(monkeypatch, *processes: tuple[int, str], up: datetime | None = STARTED) -> None:
    """The agys running (pid, the conversation each resumed), all started at `up`."""
    monkeypatch.setattr(agy, "_agy_processes", lambda: list(processes))
    monkeypatch.setattr(agy, "_started", lambda pid: up)


def open_session(live: str = "idle", aside: list[str] | None = None) -> Session:
    return Session(session_id=SID, path=None, cwd="", cli="agy", exit=Exit.RUNNING, status=Status.RUNNING,
                   live_state=live, aside=aside or [])


def poll(session: Session | None = None) -> Session:
    return agy.with_live_state(session or open_session(), opened={SID})


# --- what the transcript says ------------------------------------------------------------------

def test_a_command_begun_and_never_ended_is_running(home, monkeypatch):
    write(home, start(3, "python -m pytest tests"), start(9, "npm run dev", rtype="RUN_COMMAND"))
    listed(monkeypatch, (10, SID))
    assert agy.background_work(SID) == ["python -m pytest tests", "npm run dev"]


@pytest.mark.parametrize("ending", [ended(3), ended(3, "was canceled"), cancelled(3)], ids=["finished", "canceled", "cancelled"])
def test_a_command_that_ended_in_any_way_is_not(home, monkeypatch, ending):
    write(home, start(3), ending)
    listed(monkeypatch, (10, SID))
    assert agy.background_work(SID) == []


def test_only_the_command_that_ended_goes_and_another_task_id_ends_nothing(home, monkeypatch):
    write(home, start(3, "one"), start(9, "two"), ended(3), ended(4), cancelled(12, sid=OTHER))
    listed(monkeypatch, (10, SID))
    assert agy.background_work(SID) == ["two"]


def test_a_look_at_a_task_is_not_its_start(home, monkeypatch):
    write(home, polled(3), polled(4))
    listed(monkeypatch, (10, SID))
    assert agy.background_work(SID) == []


def test_the_command_is_given_in_a_few_words(home, monkeypatch):
    write(home, start(3, "python " + "-x " * 60))
    listed(monkeypatch, (10, SID))
    [words] = agy.background_work(SID)
    assert len(words) <= 60 and words.endswith("…") and words.startswith("python -x")


def test_a_user_or_model_line_that_says_the_same_words_starts_nothing(home, monkeypatch):
    said = start(3)
    said["type"] = "PLANNER_RESPONSE"
    prompt = start(4)
    prompt["type"] = "USER_INPUT"
    write(home, said, prompt)
    listed(monkeypatch, (10, SID))
    assert agy.background_work(SID) == []


# --- of an agy that runs now ----------------------------------------------------------------------

def test_a_command_from_before_this_agy_started_is_gone_with_the_agy_that_ran_it(home, monkeypatch):
    write(home, start(3, "old", at="2026-12-02T08:00:00Z"), start(4, "new", at="2026-12-02T09:00:03Z"),
          start(5, "newer", at=LATER))
    listed(monkeypatch, (10, SID))
    assert agy.background_work(SID) == ["new", "newer"]  # three seconds after it came up counts: the clocks differ a little
    write(home, start(3, "old", at="2026-12-02T08:59:54Z"))
    assert agy.background_work(SID) == []
    write(home, start(3, "just before", at="2026-12-02T08:59:57Z"))
    assert agy.background_work(SID) == ["just before"]  # up to five seconds before: the clocks differ a little


def test_a_start_that_says_no_time_is_not_taken_for_this_agy_s(home, monkeypatch):
    undated = start(3)
    del undated["created_at"]
    write(home, undated)
    listed(monkeypatch, (10, SID))
    assert agy.background_work(SID) == []


def test_without_a_certain_agy_or_its_start_nothing_is_said_to_run(home, monkeypatch):
    write(home, start(3))
    listed(monkeypatch, (10, SID), up=None)  # its start cannot be read
    assert agy.background_work(SID) == []
    listed(monkeypatch, (10, ""), (11, ""))  # two agys started fresh: which is this one's is not known
    assert agy.background_work(SID) == []
    monkeypatch.setattr(agy, "_agy_processes", lambda: None)  # processes not listed here
    assert agy.background_work(SID) == []
    listed(monkeypatch)  # none runs
    assert agy.background_work(SID) == []


def test_a_poll_asks_windows_once_who_has_it_open_and_again_once_it_was_written_to(home, monkeypatch):
    from tabmancer import winprocs

    asked, holding = [], {SID: {10}, OTHER: {11}}
    write(home, start(3, "npm run dev"))
    for sid in (SID, OTHER):
        steps(home, 3, sid)
    listed(monkeypatch, (10, SID), (11, OTHER))
    monkeypatch.setattr(agy, "_rows", lambda: [{"conversation_id": sid, "not_fully_idle": 1} for sid in (SID, OTHER)])
    monkeypatch.setattr(agy, "_held", {})
    monkeypatch.setattr(winprocs, "may_wait", lambda: True)
    monkeypatch.setattr(winprocs, "holders", lambda path: asked.append(path.stem) or holding[path.stem])
    long_ago = datetime.now().timestamp() - 600
    for sid in (SID, OTHER):
        os.utime(home / "conversations" / f"{sid}.db", (long_ago, long_ago))
    assert [agy.background_work(SID) for _ in range(4)] == [["npm run dev"]] * 4
    assert sorted(asked) == sorted([SID, OTHER])
    assert agy.pid_for(SID) == 10 and len(asked) == 4  # to type into it, asked now
    holding[SID] = set()
    later = datetime.now().timestamp() + 5
    os.utime(home / "conversations" / f"{SID}.db", (later, later))
    assert agy.background_work(SID) == []


def test_a_conversation_with_no_transcript_runs_nothing(home, monkeypatch):
    listed(monkeypatch, (10, SID))
    assert agy.background_work(SID) == []


def test_teambus_listener_background_task_is_not_counted_as_aside_work(home, monkeypatch):
    """Team members keep teambus_cli.py listen running in the background while resting; it must not
    turn resting nodes into cyan 'bg: C:\\Users\\...\\python.exe' cards."""
    listener = (r"C:\Users\USER\AppData\Roaming\uv\python\cpython-3.12-windows-x86_64-none\python.exe "
                r"-X utf8 -I C:\Temp\tabmancer-bus\demo\teambus_cli.py listen demo worker")
    write(home, start(1, listener), start(2, "npm run dev"))
    listed(monkeypatch, (10, SID))
    assert agy.background_work(SID) == ["npm run dev"]


def test_the_start_of_a_process_is_its_filetime_in_local_time(monkeypatch):
    from tabmancer import actor

    monkeypatch.setattr(agy.sys, "platform", "win32")
    ticks = (1_764_666_000 + 11_644_473_600) * 10_000_000  # 2025-12-02 09:00:00 UTC
    monkeypatch.setattr(actor, "process", lambda pid: (str(ticks), "agy") if pid == 7 else None)
    assert agy._started(7) == datetime.fromtimestamp(1_764_666_000)
    assert agy._started(8) is None
    monkeypatch.setattr(actor, "process", lambda pid: ("not ticks", "agy"))
    assert agy._started(7) is None
    monkeypatch.setattr(actor, "process", lambda pid: ("99999999999999999999", "agy"))  # a time past what a date holds
    assert agy._started(7) is None
    monkeypatch.setattr(actor, "process", lambda pid: ("9" * 40, "agy"))  # ...or past what the clock's call takes
    assert agy._started(7) is None
    monkeypatch.setattr(agy.sys, "platform", "linux")  # processes are listed on Windows only
    monkeypatch.setattr(actor, "process", lambda pid: (str(ticks), "agy"))
    assert agy._started(7) is None


# --- the row ------------------------------------------------------------------------------------------

def test_an_open_agy_at_its_prompt_with_a_command_running_is_aside(home, monkeypatch):
    write(home, start(3, "npm run dev"))
    steps(home, 3)
    listed(monkeypatch, (10, SID))
    session = poll()
    assert (session.exit, session.status, session.live_state, session.aside) == (
        Exit.RUNNING, Status.RUNNING, "aside", ["npm run dev"])
    assert viewmodel.label_of(session)[0] == "background command"  # the words Claude's shells have


def test_it_is_waiting_again_once_the_command_ends_and_the_same_object_while_nothing_changes(home, monkeypatch):
    write(home, start(3, "npm run dev"))
    steps(home, 3)
    listed(monkeypatch, (10, SID))
    aside = poll()
    assert poll(aside) is aside  # nothing new: the same object, so a poll can tell
    write(home, start(3, "npm run dev"), ended(3))
    waiting = poll(aside)
    assert (waiting.live_state, waiting.aside) == ("idle", [])
    assert poll(waiting) is waiting


def test_a_changed_command_list_is_a_change(home, monkeypatch):
    write(home, start(3, "one"))
    steps(home, 3)
    listed(monkeypatch, (10, SID))
    one = poll()
    write(home, start(3, "one"), start(9, "two"))
    assert poll(one).aside == ["one", "two"]


@pytest.mark.parametrize(("newest", "state"), [(2, "busy"), (8, "busy"), (9, "permission")])
def test_at_work_or_held_it_is_that_and_the_transcript_is_not_read(home, monkeypatch, newest, state):
    write(home, start(3))
    steps(home, newest)
    listed(monkeypatch, (10, SID))
    monkeypatch.setattr(agy, "background_work", lambda sid: pytest.fail("its turn is not over"))
    assert poll().live_state == state


def test_a_resting_member_with_a_command_is_aside_and_one_without_stays_resting(home, monkeypatch):
    steps(home, 3)
    listed(monkeypatch, (10, SID))
    resting = open_session("resting")
    assert poll(resting) is resting  # nothing running: store.rest's word is kept
    write(home, start(3))
    assert poll(resting).live_state == "aside"


def test_the_transcript_is_read_once_while_it_is_unchanged(home, monkeypatch):
    write(home, start(3))
    steps(home, 3)
    listed(monkeypatch, (10, SID))
    poll()
    first = agy._transcript_cache[str(agy.transcript_path(SID))][1]
    poll()
    poll()
    assert agy._transcript_cache[str(agy.transcript_path(SID))][1] is first  # cached by size and time: no second pass


def test_a_session_not_known_open_is_not_made_aside(home, monkeypatch):
    write(home, start(3))
    steps(home, 3)
    listed(monkeypatch, (10, SID))
    assert agy.with_live_state(open_session(), opened=None).live_state != "aside"
    assert agy.with_live_state(open_session(), opened=set()).live_state != "aside"


def test_a_team_member_s_aside_counts_as_at_work_where_the_team_counts_them(home, monkeypatch):
    write(home, start(3))
    steps(home, 3)
    listed(monkeypatch, (10, SID))
    session = poll()
    assert session.live_state in viewmodel.BUSY_STATES
