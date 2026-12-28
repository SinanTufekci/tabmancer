"""Other CLIs: which are on, how their sessions are read, how they open."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

import pytest

from tabmancer import agy, clis, codex, sessions
from tabmancer.config import NOT_SAVED, config_dir
from tabmancer.launch import Launch, Mode
from tabmancer.sessions import Exit, Status

REAL_OFF_WORDS = clis.off_words  # before conftest stands in for it

def test_only_claude_is_on_until_you_choose():
    assert clis.enabled() == ["claude"]
    assert clis.set_enabled(["agy", "codex"]) == ["codex", "agy"]  # kept in a fixed order
    assert clis.enabled() == ["codex", "agy"]
    assert clis.set_enabled([]) == ["claude"]  # never none at all


def test_turning_clis_on_keeps_the_rest_of_config_json_and_never_writes_over_one_it_cannot_read():
    path = config_dir() / "config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"theme": "dark"}), encoding="utf-8")
    assert clis.set_enabled(["codex"]) == ["codex"]
    assert json.loads(path.read_text(encoding="utf-8")) == {"theme": "dark", "clis": ["codex"]}
    path.write_text('{"theme": "dark", "clis": ["co', encoding="utf-8")  # cut short by another writer
    assert clis.set_enabled(["agy"]) == ["claude"]  # what reads as on: nothing was saved
    assert path.read_text(encoding="utf-8") == '{"theme": "dark", "clis": ["co'


def test_the_comma_dialogs_picks_are_saved_on_enter_only():
    picked = clis.Picked.saved()
    assert picked == clis.Picked({"claude"}, "claude")
    assert picked.toggle("codex") and not picked.toggle("vim") and picked.on == {"claude", "codex"}
    picked.turn_main()  # agy as main is turned on too
    assert picked == clis.Picked({"claude", "codex", "agy"}, "agy")
    assert clis.enabled() == ["claude"] and clis.main_cli() == "claude"  # nothing saved yet
    saved = picked.save()
    assert saved == clis.Saved(["claude"], ["claude", "codex", "agy"], kept=True) and saved.changed
    assert saved.words == "Listing sessions from Claude Code, Codex, Antigravity."
    assert clis.main_cli() == "agy" and clis.Picked.saved() == picked
    picked.turn_main()
    again = picked.save()
    assert not again.changed and again.kept and again.words == "" and clis.main_cli() == "claude"
    picked.on = set()
    none = picked.save()
    assert none.after == ["claude"] and none.kept and none.words == "Listing sessions from Claude Code."  # never none


def test_a_save_config_json_refused_says_so_and_changes_nothing():
    path = config_dir() / "config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json", encoding="utf-8")
    saved = clis.Picked({"claude", "codex"}, "agy").save()
    assert saved == clis.Saved(["claude"], ["claude"], kept=False) and saved.words == NOT_SAVED
    assert path.read_text(encoding="utf-8") == "{not json"


NEON = agy.DEFAULT_CHAIN[0]  # agy never runs on its own default: the chain's first (Neon), quota unread


@pytest.mark.parametrize(("cli", "mode", "prompt", "argv"), [
    ("codex", Mode.RESUME, None, ["codex", "resume", "id1"]),
    ("codex", Mode.RESUME, "go on", ["codex", "resume", "id1", "go on"]),
    ("codex", Mode.FORK, None, ["codex", "fork", "id1"]),
    ("codex", Mode.NEW, "start here", ["codex", "start here"]),
    ("codex", Mode.CONTINUE, None, ["codex", "resume", "--last"]),
    ("agy", Mode.RESUME, None, ["agy", "--conversation", "id1", "--model", NEON]),  # no transcript: the chain
    ("agy", Mode.RESUME, "go on", ["agy", "--conversation", "id1", "--model", NEON, "-i", "go on"]),
    ("agy", Mode.NEW, None, ["agy", "--model", NEON]),  # agy.model_flags
    ("agy", Mode.NEW, "start here", ["agy", "--model", NEON, "-i", "start here"]),
    ("claude", Mode.NEW, "start here", ["claude", "start here"]),
])
def test_each_cli_gets_its_own_command(cli, mode, prompt, argv):
    assert Launch("t", "", mode, "id1", prompt=prompt, cli=cli).argv == argv


def test_auto_continue_sends_the_continue_prompt_to_any_cli(monkeypatch):
    monkeypatch.setenv("TABMANCER_CONTINUE_PROMPT", "devam et")
    assert Launch("t", "", Mode.AUTO, "id1", cli="codex").argv == ["codex", "resume", "id1", "devam et"]
    assert Launch("t", "", Mode.AUTO, "id1", cli="agy").argv == ["agy", "--conversation", "id1", "--model", NEON,
                                                                        "-i", "devam et"]


# --- Codex ------------------------------------------------------------------------

def event(kind, **payload):
    return {"timestamp": "2026-10-16T09:00:00Z", "type": "event_msg", "payload": {"type": kind, **payload}}


def meta(sid="c1", source="cli", cwd="C:/work/api"):
    return {"timestamp": "2026-10-16T08:59:00Z", "type": "session_meta",
            "payload": {"id": sid, "cwd": cwd, "source": source,
                        "originator": "codex-tui" if source == "cli" else "codex_exec",
                        "git": {"branch": "main"}}}


@pytest.fixture
def codex_home(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    return tmp_path / "codex"


def rollout(home, records, sid="c1", padding=0):
    folder = home / "sessions" / "2026" / "10" / "16"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"rollout-2026-10-16T09-00-00-{sid}.jsonl"
    lines = [json.dumps(records[0])]
    if padding:  # a big reasoning blob between the start and the end
        lines.append(json.dumps({"type": "response_item", "payload": {"type": "reasoning", "x": "y" * padding}}))
    lines += [json.dumps(r) for r in records[1:]]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_a_finished_codex_session(codex_home):
    path = rollout(codex_home, [
        meta(), event("task_started"), event("user_message", message="add rate limiting"),
        event("agent_message", message="Working on it."),
        {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "apply_patch",
                                               "input": "*** Begin Patch\n*** Update File: src/limit.py\n"}},
        event("task_complete", last_agent_message="Done: 60 requests a minute per key.")])
    session = codex.read(path)
    assert (session.cli, session.session_id, session.cwd) == ("codex", "c1", "C:/work/api")
    assert session.title == "add rate limiting" and session.entrypoint == "cli"
    assert session.status is Status.DONE and session.exit is Exit.UNKNOWN
    assert session.last_reply == "Done: 60 requests a minute per key."
    assert session.git_branch == "main" and session.files == ["src\\limit.py"]  # as its folder is written, on any system


@pytest.mark.parametrize(("tail", "status"), [
    ([event("task_started"), event("user_message", message="next")], Status.UNANSWERED),
    ([event("task_started"), event("user_message", message="next"), event("agent_message", message="hm")],
     Status.CUT_OFF),
    ([event("task_started"), event("user_message", message="next"), event("turn_aborted")], Status.STOPPED),
    ([event("task_started"), event("user_message", message="next"), event("error", message="x")], Status.ERROR),
])
def test_how_a_codex_session_ended(codex_home, tail, status):
    path = rollout(codex_home, [meta(), event("user_message", message="first"), event("task_complete"), *tail])
    assert codex.read(path).status is status


def item(kind, text, **extra):
    """The newer layout (Codex 0.153 on): messages arrive as completed items."""
    return event("item_completed", item={"type": kind, "id": "i", "content": [{"type": "text", "text": text}],
                                         **extra})


def test_newer_codex_writes_messages_as_completed_items(codex_home):
    path = rollout(codex_home, [meta(), event("task_started"), item("UserMessage", "add tests"),
                                event("item_completed", item={"type": "Reasoning", "id": "r"}),
                                item("AgentMessage", "Added four tests.", phase="final_answer"),
                                event("task_complete", last_agent_message="Added four tests.")])
    session = codex.read(path)
    assert session.title == "add tests" and session.status is Status.DONE
    assert session.last_reply == "Added four tests."
    assert "add tests" in codex.digest(session) and "Added four tests." in codex.digest(session)
    cut = rollout(codex_home, [meta("c3"), event("task_started"), item("UserMessage", "refactor"),
                               event("item_completed", item={"type": "Reasoning", "id": "r"})], sid="c3")
    assert codex.read(cut).status is Status.CUT_OFF


def test_the_end_of_a_big_codex_session_is_read(codex_home):
    # A file larger than the head but smaller than the tail window once read as its head only.
    path = rollout(codex_home, [meta(), event("user_message", message="first"), event("task_complete")],
                   padding=codex.HEAD_BYTES + 1000)
    assert codex.read(path).status is Status.DONE


def test_codex_sessions_join_the_list_only_when_codex_is_on(codex_home, tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    rollout(codex_home, [meta(), event("user_message", message="by hand"), event("task_complete")])
    rollout(codex_home, [meta("c2", source="exec"), event("user_message", message="from a script")], sid="c2")
    assert sessions.find_sessions(14) == []
    clis.set_enabled(["claude", "codex"])
    assert [s.session_id for s in sessions.find_sessions(14)] == ["c1"]  # codex exec is like claude -p
    assert {s.session_id for s in sessions.find_sessions(14, include_all=True)} == {"c1", "c2"}


def test_codex_digest_for_a_summary(codex_home):
    path = rollout(codex_home, [meta(), event("user_message", message="add limits"),
                                event("agent_message", message="Added.")])
    text = codex.digest(codex.read(path))
    assert "add limits" in text and "Added." in text


# --- Antigravity --------------------------------------------------------------------

def agy_index(home, rows):
    home.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(home / agy.INDEX)
    con.execute("CREATE TABLE conversation_summaries (conversation_id text, title text, preview text, "
                "step_count integer, last_modified_time datetime, workspace_uris text, status text, "
                "nesting_depth integer, not_fully_idle numeric, killed numeric)")
    con.executemany("INSERT INTO conversation_summaries VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    con.commit()
    con.close()


def test_agy_conversations_come_from_its_index(tmp_path, monkeypatch):
    monkeypatch.setattr(agy, "home", lambda: tmp_path / "agy")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.1234567+00:00")
    agy_index(tmp_path / "agy", [
        ("a1", "Bolt analysis", "Bolt analysis", 4, now, '["file:///C:/work/parts"]', "CASCADE_RUN_STATUS_IDLE",
         0, 0, 0),
        ("a2", "", "Half done", 9, now, "", "", 0, 1, 0),
        ("a3", "Subagent", "", 2, now, "", "", 1, 0, 0),
        ("a4", "Never dated", "", 1, "0001-01-01 00:00:00+00:00", "", "", 0, 0, 0),
    ])
    found = {s.session_id: s for s in agy.find(14)}
    assert set(found) == {"a1", "a2"}  # no subagents, nothing without a date
    assert found["a1"].cwd == str(__import__("pathlib").Path("C:/work/parts")) and found["a1"].status is Status.DONE
    assert found["a2"].title == "Half done" and found["a2"].status is Status.CUT_OFF
    assert found["a1"].cli == "agy" and found["a1"].exit is Exit.UNKNOWN


def test_agy_without_an_index_lists_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(agy, "home", lambda: tmp_path / "missing")
    assert agy.find(14) == []


# --- the dashboard and the command line --------------------------------------------

def test_clis_command(capsys):
    from tabmancer.cli import main

    main(["clis", "enable", "codex"])
    out = capsys.readouterr().out
    assert "on   Codex" in out and "on   Claude Code" in out and "off  Antigravity" in out
    main(["clis", "disable", "codex"])
    assert clis.enabled() == ["claude"]
    with pytest.raises(SystemExit):
        main(["clis", "enable", "nope"])


# --- installed but off ------------------------------------------------------------------------------

def test_it_is_said_once_that_an_installed_cli_is_off(monkeypatch):
    here = {"claude", "codex", "agy"}
    monkeypatch.setattr(clis, "installed", lambda name: name if name in here else None)
    clis.set_enabled(["claude", "agy"])
    assert REAL_OFF_WORDS() == "Codex is installed but off here: press , to list its sessions"
    assert REAL_OFF_WORDS() == ""
    clis.set_enabled(["claude"])  # agy turned off since: a choice of yours, but said once too
    assert REAL_OFF_WORDS() == "Antigravity is installed but off here: press , to list its sessions"
    assert json.loads((config_dir() / "config.json").read_text(encoding="utf-8"))["clis"] == ["claude"]


def test_both_off_are_said_together_and_nothing_where_none_is_installed(monkeypatch):
    monkeypatch.setattr(clis, "installed", lambda name: None)
    assert REAL_OFF_WORDS() == "" and not (config_dir() / "config.json").exists()
    monkeypatch.setattr(clis, "installed", lambda name: name)
    assert REAL_OFF_WORDS() == "Codex and Antigravity are installed but off here: press , to list their sessions"


def test_where_it_cannot_be_noted_it_is_not_said_at_every_start(monkeypatch):
    monkeypatch.setattr(clis, "installed", lambda name: name)
    path = config_dir() / "config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"theme": "da', encoding="utf-8")
    assert REAL_OFF_WORDS() == "" and path.read_text(encoding="utf-8") == '{"theme": "da'
