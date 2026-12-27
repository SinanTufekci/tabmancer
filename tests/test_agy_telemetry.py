"""Antigravity live telemetry: protobuf tool-action decoding from conversations/<id>.db,
agy.live_action(), and fast 2s transcript + agystatus refresh inside agy.with_live_state()."""

from __future__ import annotations

import json
import os
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tabmancer import agy, agystatus
from tabmancer.sessions import Exit, Session, Status

SID = "11223344-5566-4777-8888-99aabbccddee"


def _varint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _pb_field(num: int, text: str) -> bytes:
    raw = text.encode("utf-8")
    return _varint((num << 3) | 2) + _varint(len(raw)) + raw


def _tool_blob(name: str, args: dict | str = "", *, prefix: bytes = b"") -> bytes:
    args_str = json.dumps(args) if isinstance(args, dict) else args
    parts = [prefix, _pb_field(2, name)]
    if args_str:
        parts.append(_pb_field(3, args_str))
    return b"".join(parts)


def _make_db(home: Path, rows: list[tuple[int, int, int, bytes | None]], *, sid: str = SID,
             minutes_ago: float = 0) -> Path:
    (home / "conversations").mkdir(parents=True, exist_ok=True)
    path = home / "conversations" / f"{sid}.db"
    con = sqlite3.connect(path)
    con.execute("DROP TABLE IF EXISTS steps")
    con.execute(
        "CREATE TABLE steps (idx integer, step_type integer NOT NULL DEFAULT 0, "
        "status integer NOT NULL DEFAULT 0, metadata blob, PRIMARY KEY (idx))"
    )
    con.executemany("INSERT INTO steps (idx, step_type, status, metadata) VALUES (?, ?, ?, ?)", rows)
    con.commit()
    con.close()
    if minutes_ago:
        then = time.time() - minutes_ago * 60
        os.utime(path, (then, then))
    return path


def _session(sid: str = SID, **changes) -> Session:
    base = Session(
        session_id=sid,
        path=None,
        cwd="C:/work/demo",
        cli="agy",
        status=Status.RUNNING,
        exit=Exit.RUNNING,
        live_state="idle",
        last_active=datetime.now() - timedelta(minutes=5),
    )
    for k, v in changes.items():
        setattr(base, k, v)
    return base


# --- protobuf decoding & _step_action ---------------------------------------------------------------

def test_pb_strings_handles_varints_long_payloads_and_corrupt_blobs():
    # Leading varint field 1 + field 2 tool name + >128-byte JSON args in field 3
    long_args = json.dumps({"Path": "C:/work/demo/" + "a" * 160 + "/app.py"})
    blob = _varint((1 << 3) | 0) + _varint(42) + _pb_field(2, "edit_file") + _pb_field(3, long_args)
    parsed = agy._pb_strings(blob)
    assert parsed == {2: "edit_file", 3: long_args}
    # Corrupt / truncated / empty blobs never raise
    for bad in (b"", b"\x80\x80", b"\x12\x7fshort", b"\xff\xff\xff\xff\xff", b"\x00\x00"):
        assert isinstance(agy._pb_strings(bad), dict)


def test_step_action_decodes_nested_field4_step_metadata():
    """Real agy conversations/<id>.db stores ToolCall nested inside StepMetadata field 4."""
    inner = _pb_field(1, "call_12345") + _pb_field(2, "edit_file") + _pb_field(
        3, json.dumps({"Path": "C:/work/demo/src/app.py"})
    )
    nested_blob = (
        _varint((1 << 3) | 2) + _varint(4) + b"\x08\x01\x10\x02"  # field 1: timestamp
        + _varint((3 << 3) | 0) + _varint(2)                      # field 3: source varint
        + _varint((4 << 3) | 2) + _varint(len(inner)) + inner     # field 4: ToolCall submessage
    )
    assert agy._step_action(agy.STEP_TOOL_CALL, 2, nested_blob) == "Edit app.py"


@pytest.mark.parametrize(("tool", "args", "expected"), [
    ("edit_file", {"Path": "C:/work/demo/src/auth.py"}, "Edit auth.py"),
    ("replace_file_content", {"TargetFile": "C:/work/demo/main.py"}, "Edit main.py"),
    ("multi_replace_file_content", {"TargetFile": "C:/work/demo/router.py"}, "Edit router.py"),
    ("write_file", {"Path": "C:/work/demo/notes.md"}, "Write notes.md"),
    ("write_to_file", {"TargetFile": "C:/work/demo/schema.sql"}, "Write schema.sql"),
    ("read_file", {"Path": "C:/work/demo/config.json"}, "Read config.json"),
    ("view_file", {"AbsolutePath": "C:/work/demo/README.md"}, "Read README.md"),
    ("run_command", {"CommandLine": "uv run pytest", "toolSummary": "Run unit tests"}, "Run unit tests"),
    ("run_command", {"CommandLine": "git status --short"}, "Run git status --short"),
    ("run_command", {"CommandLine": "python -I C:/tmp/teambus_cli.py listen demo worker"}, ""),
    ("run_command", {"CommandLine": "sleep 60"}, ""),
    ("call_mcp_tool", {"ToolName": "team_send", "Arguments": {"to": "demo-lead", "message": "done"}}, "Msg → lead"),
    ("call_mcp_tool", {"ToolName": "team_inbox", "Arguments": {"ack": True}}, "team inbox"),
    ("search_web", {"query": "sqlite wal shm"}, "Web sqlite wal shm"),
    ("grep_search", {"Query": "with_live_state"}, "Search with_live_state"),
    ("find_by_name", {"Pattern": "*.py"}, "Search *.py"),
    ("invoke_subagent", {"Role": "Codebase Researcher"}, "Agent Codebase Researcher"),
])
def test_step_action_formats_all_tool_types_concisely(tool, args, expected):
    label = agy._step_action(agy.STEP_TOOL_CALL, 2, _tool_blob(tool, args))
    assert label == expected
    assert len(label) <= agy.ACTION_MOST


def test_step_action_replying_when_generating_without_tool():
    assert agy._step_action(50, agy.STEP_GENERATING, None) == "Replying"
    assert agy._step_action(50, 3, None) == ""


# --- live_action & _newest_step_info ----------------------------------------------------------------

def test_live_action_reads_active_tool_skips_bus_listen_and_clears_when_done(tmp_path, monkeypatch):
    monkeypatch.setattr(agy, "_experimental_telemetry", lambda: True)
    monkeypatch.setattr(agy, "home", lambda: tmp_path)
    _make_db(tmp_path, [
        (0, agy.STEP_TOOL_CALL, 3, _tool_blob("read_file", {"Path": "C:/work/demo/old.py"})),
        (1, agy.STEP_TOOL_CALL, 2, _tool_blob("edit_file", {"Path": "C:/work/demo/app.py"})),
        (2, agy.STEP_TOOL_CALL, 2, _tool_blob("run_command", {"CommandLine": "python teambus_cli.py listen demo a"})),
    ])
    # Skips the teambus listen command on idx 2 and reports active edit_file on idx 1
    assert agy.live_action(SID) == "Edit app.py"

    # Done newest step -> no active action
    _make_db(tmp_path, [
        (0, agy.STEP_TOOL_CALL, 3, _tool_blob("edit_file", {"Path": "C:/work/demo/app.py"})),
    ])
    assert agy.live_action(SID) == ""

    # Stale DB outside LIVE_WITHIN -> no active action
    _make_db(tmp_path, [
        (0, agy.STEP_TOOL_CALL, 2, _tool_blob("edit_file", {"Path": "C:/work/demo/app.py"})),
    ], minutes_ago=30)
    assert agy.live_action(SID) == ""


# --- with_live_state fast 2s transcript + agystatus refresh -----------------------------------------

def test_with_live_state_refreshes_transcript_action_and_statusline_quickly(tmp_path, monkeypatch):
    monkeypatch.setattr(agy, "_experimental_telemetry", lambda: True)
    monkeypatch.setattr(agy, "home", lambda: tmp_path)
    _make_db(tmp_path, [
        (0, agy.STEP_TOOL_CALL, 2, _tool_blob("edit_file", {"Path": "C:/work/demo/panel.py"})),
    ])
    tpath = agy.transcript_path(SID)
    tpath.parent.mkdir(parents=True, exist_ok=True)
    records = [
        {"type": "USER_INPUT", "source": "USER_EXPLICIT", "created_at": "2026-12-10T12:00:00Z",
         "content": "<USER_REQUEST>Fix the panel layout</USER_REQUEST>"},
        {"type": "PLANNER_RESPONSE", "status": "DONE", "model": "gemini-4-neon-high",
         "input_tokens": 12000, "cache_read_tokens": 3000, "content": "Updating panel.py now."},
    ]
    tpath.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

    agystatus.save({
        "conversationId": SID,
        "model": {"id": "gemini-4-neon-high", "displayName": "Gemini 4 Neon (High)", "effort": "high"},
        "contextWindow": {"contextWindowSize": 1_000_000, "usedPercentage": 15.0},
    }, now=1000.0)

    old = _session(path=tmp_path / "conversations" / f"{SID}.db", size=0)
    fresh = agy.with_live_state(old, opened={SID})
    assert fresh is not old
    assert fresh.live_state == "busy"
    assert fresh.last_action == "Edit panel.py"
    assert fresh.path == tpath
    assert fresh.size == tpath.stat().st_size
    assert fresh.last_prompt == "Fix the panel layout"
    assert fresh.last_reply == "Updating panel.py now."
    assert fresh.model == "gemini-4-neon-high"
    assert fresh.context == 15000
    assert fresh.context_size == 1_000_000
    assert fresh.effort == "high"

    # Polling again with nothing changed returns the exact same Session object
    assert agy.with_live_state(fresh, opened={SID}) is fresh

    # New user message appended to transcript -> picked up immediately on next 2s poll
    with tpath.open("a", encoding="utf-8") as f:
        f.write(json.dumps({
            "type": "USER_INPUT", "source": "USER_EXPLICIT", "created_at": "2026-12-10T12:01:00Z",
            "content": "<USER_REQUEST>Now add unit tests</USER_REQUEST>",
        }) + "\n")
    updated = agy.with_live_state(fresh, opened={SID})
    assert updated is not fresh
    assert updated.last_prompt == "Now add unit tests"
    assert updated.size == tpath.stat().st_size

    # When conversation finishes (step status = 3) and stays open -> idle with empty last_action
    _make_db(tmp_path, [(0, agy.STEP_TOOL_CALL, 3, _tool_blob("edit_file", {"Path": "C:/work/demo/panel.py"}))])
    idle = agy.with_live_state(updated, opened={SID})
    assert idle.live_state == "idle" and idle.last_action == ""

    # When closed -> DONE with empty last_action
    closed = agy.with_live_state(updated, opened=set(), now=datetime.now() + timedelta(hours=1))
    assert closed.status is Status.DONE and closed.live_state == "" and closed.last_action == ""


def test_live_updates_discovers_newly_opened_lone_agy_session(tmp_path, monkeypatch):
    """A brand-new lone agy session opened after poll0 appears in live_updates() immediately (2s, not 60s)."""
    monkeypatch.setattr(agy, "_experimental_telemetry", lambda: True)
    monkeypatch.setattr(agy, "home", lambda: tmp_path)
    _make_db(tmp_path, [(0, agy.STEP_TOOL_CALL, 2, _tool_blob("read_file", {"Path": "C:/work/demo/app.py"}))])
    monkeypatch.setattr(agy, "open_conversations", lambda rows=None, processes=None: {SID})
    monkeypatch.setattr(agy, "_rows", lambda: [{
        "conversation_id": SID,
        "title": "Fresh agy session",
        "preview": "Fresh agy session",
        "workspace_uris": ["file:///C:/work/demo"],
        "last_modified_time": datetime.now().isoformat(),
        "status": "RUNNING",
        "step_count": 1,
    }])
    from tabmancer import clis

    monkeypatch.setattr(clis, "enabled", lambda: {"claude", "agy"})
    changed = agy.live_updates({})
    assert SID in changed
    assert changed[SID].live_state == "busy"
    assert changed[SID].last_action == "Read app.py"


def test_step_type_17_quota_exhausted_sets_limit_reset_and_notes_quota(tmp_path, monkeypatch):
    """Real agy 429 quota error (step_type=17, status=3, step_payload JSON) triggers viewmodel.at_limit()
    for both open and closed sessions, records the individual model in agy_quota.json, and clears once resumed."""
    from tabmancer import viewmodel

    monkeypatch.setattr(agy, "_experimental_telemetry", lambda: True)
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(agy, "home", lambda: tmp_path)
    agy._step_info_cache.clear()
    agy._noted_limits.clear()

    future_utc = (datetime.now().astimezone() + timedelta(hours=4)).astimezone(
        __import__("datetime").timezone.utc
    ).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = (
        b'\x12RESOURCE_EXHAUSTED (code 429): Individual quota reached. Resets in 4h0m0s. '
        + json.dumps({
            "error": {
                "code": 429,
                "status": "RESOURCE_EXHAUSTED",
                "details": [{
                    "reason": "QUOTA_EXHAUSTED",
                    "metadata": {"model": "gemini-4-neon-high", "quotaResetTimeStamp": future_utc},
                }],
            }
        }).encode("utf-8")
    )
    (tmp_path / "conversations").mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "conversations" / f"{SID}.db"
    con = sqlite3.connect(db_path)
    con.execute(
        "CREATE TABLE steps (idx integer PRIMARY KEY, step_type integer, status integer, metadata blob, step_payload blob)"
    )
    con.execute("INSERT INTO steps VALUES (0, 17, 3, NULL, ?)", (payload,))
    con.commit()
    con.close()

    # Open session stopped at quota limit -> viewmodel.at_limit() is True with exact reset time
    open_sess = agy.with_live_state(_session(), opened={SID})
    assert open_sess.resets is not None
    assert viewmodel.at_limit(open_sess) is True
    assert "gemini-4-neon-high" in agy.load_quota()["out"]

    # Closed session stopped at quota limit -> Status.LIMIT + resets
    closed_sess = agy.with_live_state(_session(exit=Exit.UNKNOWN, status=Status.DONE, live_state=""), opened=set())
    assert closed_sess.status is Status.LIMIT and closed_sess.resets is not None
    assert viewmodel.at_limit(closed_sess) is True

    # Once a newer non-error step runs, resets clears cleanly
    con = sqlite3.connect(db_path)
    con.execute("INSERT INTO steps VALUES (1, 132, 2, ?, NULL)", (_tool_blob("edit_file", {"Path": "C:/work/demo/a.py"}),))
    con.commit()
    con.close()
    agy._step_info_cache.clear()
    resumed = agy.with_live_state(open_sess, opened={SID})
    assert resumed.resets is None and resumed.live_state == "busy" and resumed.last_action == "Edit a.py"


def test_default_safe_mode_disables_protobuf_and_step17_probes(tmp_path, monkeypatch):
    """By default (agy_experimental_telemetry=False), tabmancer only reads the integer step status
    and never decodes undocumented protobuf metadata or scrapes step_type=17 quota payloads."""
    from tabmancer import clis

    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(agy, "home", lambda: tmp_path)
    agy._step_info_cache.clear()
    assert clis.agy_experimental() is False

    _make_db(tmp_path, [(0, agy.STEP_TOOL_CALL, 2, _tool_blob("edit_file", {"Path": "C:/work/demo/app.py"}))])
    fresh = agy.with_live_state(_session(), opened={SID})
    assert fresh.live_state == "busy"
    assert fresh.last_action == ""  # protobuf metadata not decoded in safe mode

    # Opting in persists via config.json and enables protobuf tool labels
    assert clis.set_agy_experimental(True) is True
    assert clis.agy_experimental() is True
    exp = agy.with_live_state(_session(), opened={SID})
    assert exp.last_action == "Edit app.py"



# --- the live action by the transcript, with nothing switched on ----------------------------------------

def _call(name: str, **args: str) -> dict:
    """A tool call as agy writes it down: each argument is JSON itself."""
    return {"name": name, "args": {key: json.dumps(value) for key, value in args.items()}}


def _reply(*calls: dict, **more) -> dict:
    return {"type": "PLANNER_RESPONSE", "status": "DONE", "tool_calls": list(calls), **more}


RESULT = {"type": "GENERIC", "status": "DONE", "content": "ok"}


@pytest.fixture
def written(tmp_path, monkeypatch):
    """Adds records to SID's transcript, in a home of its own."""
    monkeypatch.setattr(agy, "home", lambda: tmp_path)
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    path = agy.transcript_path(SID)
    path.parent.mkdir(parents=True)

    def write(*records: dict) -> Path:
        with path.open("a", encoding="utf-8") as file:
            file.writelines(json.dumps(record, ensure_ascii=False) + "\n" for record in records)
        return path

    return write


def _now_doing(tmp_path, status: int) -> str:
    _make_db(tmp_path, [(0, agy.STEP_TOOL_CALL, status, None)])
    agy._step_info_cache.clear()
    return agy.with_live_state(_session(), opened={SID}).last_action


def test_the_call_at_work_is_the_first_one_with_no_result_yet(tmp_path, written):
    written(_reply(_call("read_file", Path="C:/work/demo/app.py"), _call("edit_file", Path="C:/work/demo/panel.py"),
                   _call("run_command", CommandLine="uv run pytest -q")))
    assert _now_doing(tmp_path, 2) == "Read app.py"
    written(RESULT)
    assert _now_doing(tmp_path, 2) == "Edit panel.py"
    assert agy.live_action(SID) == "Edit panel.py"  # a team member's, by the same words
    written(RESULT)
    assert _now_doing(tmp_path, agy.STEP_WAITING) == "Run uv run pytest -q"  # held for your OK: that is what it asks
    written(RESULT)
    assert _now_doing(tmp_path, 2) == ""


def test_writing_its_reply_and_at_rest(tmp_path, written):
    written(_reply(_call("read_file", Path="C:/work/demo/app.py")))
    assert _now_doing(tmp_path, agy.STEP_GENERATING) == "Replying"
    assert _now_doing(tmp_path, 3) == ""


def test_a_call_cut_off_by_your_next_message_is_not_at_work(tmp_path, written):
    written(_reply(_call("run_command", CommandLine="sleep 100")),
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>stop</USER_REQUEST>"})
    assert _now_doing(tmp_path, 2) == ""


@pytest.mark.parametrize(("call", "words"), [
    ({"name": "call_mcp_tool", "args": {"ServerName": '"tabmancer"', "ToolName": '"team_send"',
                                        "Arguments": '{"to": "shop-lead", "message": "done"}'}}, "Msg → lead"),
    ({"name": "call_mcp_tool", "args": {"ToolName": '"team_send"', "Arguments": '{"to": "shop-le'}}, "Messaging"),
    (_call("run_command", CommandLine="tabmancer team listen shop ui"), ""),
    ({"name": "", "args": None}, ""),
    ("odd", ""),
])
def test_what_a_call_is_called(tmp_path, written, call, words):
    written(_reply(call))
    assert _now_doing(tmp_path, 2) == words


# --- a transcript is read on from where it was read to --------------------------------------------------

def test_only_what_was_added_is_read(written, monkeypatch):
    taken = []
    real = agy._Transcript.take
    monkeypatch.setattr(agy._Transcript, "take", lambda self, record: taken.append(record["type"]) or real(self, record))
    path = written(_reply(content="one"), RESULT)
    first = agy._read_transcript(path)
    written(_reply(content="two", model="gemini-4-neon-high", input_tokens=5))
    second = agy._read_transcript(path)
    assert taken == ["PLANNER_RESPONSE", "GENERIC", "PLANNER_RESPONSE"]
    assert (first["last_reply"], second["last_reply"], second["context"]) == ("one", "two", 5)


def test_a_record_half_written_is_taken_when_it_is_whole(written):
    path = written(_reply(content="one"))
    line = json.dumps(_reply(content="şöyle"), ensure_ascii=False).encode() + b"\n"
    cut = line.index("ş".encode()) + 1  # inside the letter
    with path.open("ab") as file:
        file.write(line[:cut])
    assert agy._read_transcript(path)["last_reply"] == "one"
    with path.open("ab") as file:
        file.write(line[cut:])
    assert agy._read_transcript(path)["last_reply"] == "şöyle"


@pytest.mark.parametrize("anew", ["short", "a longer one than what was there before, by far"])
def test_one_written_anew_is_read_from_its_start(written, anew):
    path = written({"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "first"}, RESULT)
    assert [event["text"] for event in agy.user_events(path)] == ["first"]
    path.write_text("", encoding="utf-8")
    written({"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": anew}, RESULT, RESULT)
    assert [event["text"] for event in agy.user_events(path)] == [anew]
    assert agy._read_transcript(path)["first_prompt"] == anew


def test_a_long_replys_question_at_its_end_is_kept_by_the_quick_poll(tmp_path, monkeypatch):
    """last_reply keeps a reply's start: what it asks you at its end is its closing."""
    monkeypatch.setattr(agy, "home", lambda: tmp_path)
    long = "The tables are moved.\n\n```sql\nselect 1;\n```\n" + "One more line of what was done. " * 40 + "\n\n**Shall I drop the old ones?**"
    path = agy.transcript_path(SID)
    path.parent.mkdir(parents=True, exist_ok=True)

    def written(*replies):
        records = [{"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "<USER_REQUEST>Move the tables</USER_REQUEST>"},
                   *({"type": "PLANNER_RESPONSE", "status": "DONE", "content": reply} for reply in replies)]
        path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")

    written(long)
    fresh = agy.with_live_state(_session(size=0), opened={SID})
    assert fresh.closing == "Shall I drop the old ones?" and "drop" not in fresh.last_reply
    written(long, "They are gone. All green.")
    assert agy.with_live_state(fresh, opened={SID}).closing == "They are gone."


def test_a_command_stands_beside_its_sentence_while_it_is_at_work(tmp_path, monkeypatch):
    monkeypatch.setattr(agy, "home", lambda: tmp_path)
    _make_db(tmp_path, [(0, agy.STEP_TOOL_CALL, 2, b"")])
    path = agy.transcript_path(SID)
    path.parent.mkdir(parents=True, exist_ok=True)
    calls = [{"name": "run_command", "args": {"CommandLine": '"cd C:/w; npm test"', "toolSummary": '"Test the checkout"'}},
             {"name": "edit_file", "args": {"Path": '"C:/w/a.ts"'}}]
    path.write_text(json.dumps({"type": "PLANNER_RESPONSE", "status": "DONE", "tool_calls": calls}) + "\n", encoding="utf-8")
    at_work = agy.with_live_state(_session(size=0), opened={SID})
    assert (at_work.last_action, at_work.last_command) == ("Test the checkout", "npm test")
    assert agy.with_live_state(at_work, opened={SID}) is at_work
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps({"type": "RUN_COMMAND", "status": "DONE"}) + "\n")
    after = agy.with_live_state(at_work, opened={SID})
    assert (after.last_action, after.last_command) == ("Edit a.ts", "")


def test_since_when_an_agy_session_waits_for_you_is_told_only_where_its_records_say_it():
    def at(second, **more):
        return {"created_at": f"2026-12-02T10:00:{second:02}Z", "status": "DONE", **more}

    asks = {"name": "ask_question", "args": {"questions": [{"question": "Which one?"}]}}
    you, ends = at(1, type="USER_INPUT", source="USER_EXPLICIT", content="go"), at(5, type="PLANNER_RESPONSE", content="Done.")
    runs, question = at(2, type="PLANNER_RESPONSE", tool_calls=[{"name": "run_command"}]), at(3, type="PLANNER_RESPONSE", tool_calls=[asks])
    for told, known in (([you], False), ([you, runs], False), ([you, question], True), ([you, runs, ends], True),
                        ([you, ends, you], False)):  # one that runs may need your OK: nothing says since when
        reader = agy._Transcript()
        for record in told:
            reader.take(record)
        assert reader.since() == (agy._when(told[-1]["created_at"]) if known else None), told


@pytest.mark.parametrize("said, kept", [
    ("Command exited with code 0.\nCommand output\n[main 1a2b3c4] Mend", True), ("\t\tThe command completed successfully.\nOutput:\nx", True),
    ("Command exited with code 1.\nCommand output\nCommand exited with code 0.", False), ("The command failed with exit code: 1\nOutput:", False),
    ("Tool is running as a background task with task id: a/task-1", False), ("", False)])
def test_a_commit_of_an_agy_session_is_known_by_its_exit_code(written, said, kept):
    written(_reply(_call("view_file", AbsolutePath="C:/w/a.py"), _call("run_command", CommandLine="git add -A && git commit -m 'Mend'"),
                   created_at="2026-11-20T10:00:00Z"), {"type": "GENERIC", "status": "DONE", "content": "x"},
            {"type": "GENERIC", "status": "DONE", "created_at": "2026-11-20T10:00:05Z", "content": f"Created At: x\nCompleted At: y\n{said}"})
    found = agy._read_transcript(agy.transcript_path(SID))["committed"]
    assert found == (datetime.fromisoformat("2026-11-20T10:00:00+00:00").astimezone().replace(tzinfo=None) if kept else None)
    updates = agy._refresh_live_fields(_session())
    assert updates.get("committed") == found


@pytest.mark.parametrize("media, has", [([{"mime_type": "image/png", "uri": "file:///a.png"}], True), ([], False), (None, False),
                                         ([{"mime_type": "application/pdf", "uri": "file:///a.pdf"}], False)])
def test_whether_your_last_words_to_agy_came_with_a_picture(written, media, has):
    said = {"type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "DONE", "content": "like this", "created_at": "2026-11-20T10:00:00Z"}
    written({**said, "media": media} if media is not None else said)
    path = agy.transcript_path(SID)
    assert [event["picture"] for event in agy.user_events(path)] == [has]
    fresh = agy._refresh_live_fields(_session())
    when = datetime.fromisoformat("2026-11-20T10:00:00+00:00").astimezone().replace(tzinfo=None)
    assert (fresh.get("prompt_picture", False), fresh["prompt_letters"], fresh["prompt_at"]) == (has, 9, when)
    written({**said, "media": [{"mime_type": "image/png", "uri": "x"}]}, {**said, "content": "go on"})
    assert agy._read_transcript(path)["picture"] is False
