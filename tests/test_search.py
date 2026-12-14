"""The filter finds a session by anything said in it, not only by its title and prompts."""

from __future__ import annotations

import json

from tabmancer import search
from tabmancer.sessions import read_session

CWD = "C:/work/demo"


def line(record: dict) -> str:
    return json.dumps(record, separators=(",", ":")) + "\n"


def prompt(text: str) -> dict:
    return {"type": "user", "cwd": CWD, "entrypoint": "cli", "message": {"content": text}}


def reply(text: str) -> dict:
    return {"type": "assistant", "cwd": CWD, "message": {"content": [{"type": "text", "text": text}],
                                                         "stop_reason": "end_turn"}}


def tool_output(text: str) -> dict:
    return {"type": "user", "cwd": CWD, "message": {"content": [{"type": "tool_result", "content": text}]}}


def test_only_what_was_said_is_kept_and_only_what_is_new_is_read(tmp_path):
    path = tmp_path / "s1.jsonl"
    path.write_text(line(prompt("set up the rate limiter")) + line(tool_output("SECRET_FILE_CONTENT"))
                    + line(prompt("<local-command-stdout>LOCAL_OUTPUT</local-command-stdout>"))
                    + line(reply("Done with a token bucket per key.")), encoding="utf-8")
    index = search.Index()
    index.update([read_session(path)])
    assert index.find("token bucket", ["s1"]) == {"s1"}
    assert index.find("secret_file", ["s1"]) == set()  # tool output is not what was said
    assert index.find("local_output", ["s1"]) == set()  # nor what a local command printed
    assert index.find("ra", ["s1"]) == set()  # too short to mean anything
    read = index.entries["s1"]["read"]
    with path.open("a", encoding="utf-8") as f:
        f.write(line(prompt("now add retries")) + '{"type":"assistant","message":{"content":[{"type":"te')
    index.update([read_session(path)])
    assert index.find("retries", ["s1"]) == {"s1"}
    assert index.entries["s1"]["read"] > read  # it went on from where it was...
    assert "token bucket" in index.text("s1") and index.text("s1").count("rate limiter") == 1  # ...not again
    assert index.entries["s1"]["read"] < path.stat().st_size  # a half-written line waits for its end


def test_the_index_is_kept_and_forgets_deleted_sessions(fake_home, tmp_path):
    path = tmp_path / "s2.jsonl"
    path.write_text(line(prompt("hello there")), encoding="utf-8")
    search.Index().update([read_session(path)])
    assert search.Index.load().find("hello", ["s2"]) == {"s2"}  # from search.json
    path.unlink()
    index = search.Index.load()
    index.update([])
    assert "s2" not in index.entries and "s2" not in search.Index.load().entries


def test_a_turkish_capital_i_is_found_and_placed_right():
    assert search.fold("İstanbul") == "istanbul"
    index = search.Index({"s": {"path": "", "read": 0, "text": "İİİ toplantı İstanbul'da yapıldı"}})
    assert index.find("istanbul", ["s"]) == {"s"} and index.find("İSTANBUL", ["s"]) == {"s"}
    piece, start, end = index.snippet("s", "istanbul", width=40)
    assert piece[start:end] == "İstanbul"


def test_multi_cli_spaced_json_and_finder_invalidation(tmp_path):
    from tabmancer.sessions import Exit, Session, Status

    claude_p = tmp_path / "c1.jsonl"
    claude_p.write_text(
        '{"type": "user", "entrypoint": "cli", "message": {"content": "fix oauth token"}}\n'
        '{"type": "assistant", "message": {"content": [{"type": "text", "text": "Refactored oauth refresh."}]}}\n',
        encoding="utf-8",
    )
    codex_p = tmp_path / "codex1.jsonl"
    codex_p.write_text(
        json.dumps({"type": "event_msg", "payload": {"type": "user_message", "message": "audit grpc retries"}}) + "\n"
        + json.dumps({"type": "event_msg", "payload": {"type": "agent_message", "message": "Added backoff jitter."}}) + "\n",
        encoding="utf-8",
    )
    agy_p = tmp_path / "agy1.jsonl"
    agy_p.write_text(
        json.dumps({"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "profile memory leak"}) + "\n"
        + json.dumps({"type": "PLANNER_RESPONSE", "content": "Patched cache eviction."}) + "\n",
        encoding="utf-8",
    )
    sessions = [
        Session(session_id="c1", path=claude_p, cwd=CWD, cli="claude", status=Status.DONE, exit=Exit.CLEAN,
                size=claude_p.stat().st_size),
        Session(session_id="x1", path=codex_p, cwd=CWD, cli="codex", status=Status.DONE, exit=Exit.CLEAN,
                size=codex_p.stat().st_size),
        Session(session_id="a1", path=agy_p, cwd=CWD, cli="agy", status=Status.DONE, exit=Exit.CLEAN,
                size=agy_p.stat().st_size),
    ]
    index = search.Index()
    index.update(sessions)
    assert index.find("oauth refresh", ["c1", "x1", "a1"]) == {"c1"}
    assert index.find("backoff jitter", ["c1", "x1", "a1"]) == {"x1"}
    assert index.find("cache eviction", ["c1", "x1", "a1"]) == {"a1"}

    finder = search.Finder(index)
    assert finder.said_in("backoff jitter", ["c1"]) == set()
    assert finder.said_in("backoff jitter", ["c1", "x1"]) == {"x1"}  # invalidates cleanly when session_ids change
