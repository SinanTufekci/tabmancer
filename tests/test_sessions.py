"""Parser and status tests on small synthetic transcripts."""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tabmancer import sessions as S
from tabmancer.sessions import Exit, Status
from tabmancer.shutdowns import open_at_shutdown

CWD = str(Path("/work/demo"))


def user(text, **extra):
    return {"type": "user", "cwd": CWD, "entrypoint": "cli", "gitBranch": "main",
            "timestamp": "2026-10-01T09:00:00Z", "message": {"role": "user", "content": text}, **extra}


def assistant(blocks, stop="end_turn", **extra):
    return {"type": "assistant", "cwd": CWD, "entrypoint": "cli",
            "message": {"role": "assistant", "content": blocks, "stop_reason": stop}, **extra}


def text(t):
    return {"type": "text", "text": t}


def tool_use(name="Edit", path=None):
    return {"type": "tool_use", "id": "t1", "name": name,
            "input": {"file_path": path or str(Path(CWD) / "app.py")}}


def tool_result():
    return user([{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}])


COST = {"type": "cost-state", "totalLinesAdded": 12, "totalLinesRemoved": 3, "totalCostUSD": 0.5}


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    (tmp_path / "projects" / "-work-demo").mkdir(parents=True)
    return tmp_path


def write(home, records, name="s1"):
    path = home / "projects" / "-work-demo" / f"{name}.jsonl"
    path.write_text("\n".join(json.dumps(r, separators=(",", ":")) for r in records) + "\n", encoding="utf-8")
    return path


def read(home, records, name="s1"):
    return S.read_session(write(home, records, name))


def test_finished_reply_closed_cleanly(home):
    s = read(home, [{"type": "mode"}, user("fix the login bug"), assistant([text("Fixed it.")]),
                    {"type": "ai-title", "aiTitle": "Login bug"}, COST])
    assert (s.status, s.exit) == (Status.DONE, Exit.CLEAN)
    assert s.title == "Login bug"
    assert s.first_prompt == "fix the login bug"
    assert s.last_reply == "Fixed it."
    assert (s.lines_added, s.lines_removed) == (12, 3)
    assert s.git_branch == "main" and s.cwd == CWD


def test_killed_while_tool_was_running(home):
    s = read(home, [user("refactor"), assistant([tool_use()], stop="tool_use")])
    assert (s.status, s.exit) == (Status.CUT_OFF, Exit.KILLED)
    assert s.files == ["app.py"]


def test_tool_finished_but_claude_never_continued(home):
    s = read(home, [user("refactor"), assistant([tool_use()], stop="tool_use"), tool_result(), COST])
    assert (s.status, s.exit) == (Status.CUT_OFF, Exit.CLEAN)


def test_user_pressed_escape(home):
    s = read(home, [user("long task"), assistant([tool_use()], stop="tool_use"),
                    user([text("[Request interrupted by user for tool use]")]), COST])
    assert s.status is Status.STOPPED


def test_message_without_reply(home):
    s = read(home, [user("first"), assistant([text("ok")]), user("and now this?"), COST])
    assert s.status is Status.UNANSWERED
    assert s.last_prompt == "and now this?"


def test_local_command_counts_as_idle(home):
    s = read(home, [user("hi"), assistant([text("hello")]),
                    user("<command-name>/context</command-name>"), COST])
    assert s.status is Status.DONE


def test_api_error(home):
    s = read(home, [user("hi"), assistant([text("API Error: overloaded")], stop="stop_sequence",
                                          isApiErrorMessage=True), COST])
    assert s.status is Status.ERROR


def test_resumed_then_killed_is_not_clean(home):
    # An old cost-state from an earlier exit must not make a later crash look clean.
    s = read(home, [user("hi"), assistant([text("hello")]), COST, {"type": "mode"},
                    user("continue"), assistant([text("sure")])])
    assert s.exit is Exit.KILLED


def test_custom_title_wins_and_sidechains_are_ignored(home):
    s = read(home, [user("hi"), user("subagent prompt", isSidechain=True),
                    {"type": "ai-title", "aiTitle": "AI title"},
                    {"type": "custom-title", "customTitle": "My name"}, assistant([text("x")]), COST])
    assert s.title == "My name"
    assert s.first_prompt == "hi"


def test_session_without_real_prompt_is_skipped(home):
    assert read(home, [user("<command-name>/clear</command-name>"), COST]) is None
    assert S.read_session(write(home, [], name="empty")) is None


def test_tail_window_and_backward_search(home, monkeypatch):
    monkeypatch.setattr(S, "TAIL_BYTES", 300)
    filler = [assistant([text("x" * 200)]) for _ in range(20)]
    s = read(home, [user("start"), {"type": "ai-title", "aiTitle": "Far back"}, *filler, COST])
    assert s.title == "Far back"
    assert s.status is Status.DONE and s.exit is Exit.CLEAN


def test_find_sessions_filters_non_terminal_and_old(home):
    write(home, [user("terminal"), assistant([text("a")]), COST], "cli")
    write(home, [user("headless", entrypoint="sdk-cli"), assistant([text("b")]), COST], "sdk")
    old = write(home, [user("old"), assistant([text("c")]), COST], "old")
    stamp = (datetime.now() - timedelta(days=30)).timestamp()
    os.utime(old, (stamp, stamp))
    assert [s.session_id for s in S.find_sessions(days=14)] == ["cli"]
    assert {s.session_id for s in S.find_sessions(days=60, include_all=True)} == {"cli", "sdk", "old"}


def test_open_at_shutdown_matches_window(home):
    now = datetime.now()
    shutdown = now - timedelta(hours=10)

    def session(name, ended, exit=Exit.CLEAN):
        s = S.Session(session_id=name, path=Path(name), last_active=ended)
        s.exit = exit
        return s

    sessions = [
        session("at-shutdown", shutdown - timedelta(seconds=40)),
        session("also", shutdown - timedelta(seconds=5)),
        session("closed-earlier", shutdown - timedelta(hours=2)),
        session("running", now, Exit.RUNNING),
    ]
    assert open_at_shutdown(sessions, [shutdown]) == {"at-shutdown", "also"}
    # Without shutdown records: sessions that ended together.
    assert open_at_shutdown(sessions, []) == {"at-shutdown", "also"}


def test_a_killed_session_is_ticked_only_when_the_machine_went_down_after_it(home):
    now = datetime.now()

    def killed(name, ended):
        s = S.Session(session_id=name, path=Path(name), last_active=ended)
        s.exit = Exit.KILLED
        return s

    shutdown = now - timedelta(hours=10)
    by_shutdown = killed("by-shutdown", shutdown + timedelta(seconds=20))  # written to while it went down
    by_hand = killed("by-hand", now - timedelta(hours=1))  # Task Manager, with the machine running on
    long_ago = killed("long-ago", now - timedelta(days=3))
    sessions = [by_shutdown, by_hand, long_ago]
    assert open_at_shutdown(sessions, [shutdown]) == {"by-shutdown"}
    # A crash or a power cut since: the boot after it (Kernel-Power 41, EventLog 6008) stands for it.
    crash_boot = now - timedelta(minutes=30)
    assert open_at_shutdown(sessions, [crash_boot, shutdown]) == {"by-shutdown", "by-hand"}
    # No shutdown can be read at all: every session killed lately.
    assert open_at_shutdown(sessions, []) == {"by-shutdown", "by-hand"}


def test_files_outside_the_project_are_left_out(home):
    s = read(home, [user("edit"), assistant([tool_use(path=str(Path(CWD) / "src" / "a.py")),
                                             tool_use(path=str(Path("/tmp/scratch/notes.txt")))],
                                            stop="tool_use"), tool_result(), COST])
    assert s.files == [str(Path("src") / "a.py")]


def test_live_sessions_from_claude_agents(home, monkeypatch):
    write(home, [user("terminal"), assistant([text("a")]), COST], "open-here")
    write(home, [user("bg"), assistant([text("b")]), COST], "in-background")
    write(home, [user("closed"), assistant([text("c")]), COST], "closed")
    monkeypatch.setattr(S, "_agents_json", lambda: [
        {"sessionId": "open-here", "kind": "interactive", "status": "busy", "pid": 1},
        {"sessionId": "in-background", "kind": "background", "state": "blocked"},
    ])
    found = {s.session_id: s for s in S.find_sessions()}
    assert (found["open-here"].status, found["open-here"].live_state) == (Status.RUNNING, "busy")
    assert (found["in-background"].status, found["in-background"].exit) == (Status.BACKGROUND, Exit.RUNNING)
    assert found["closed"].status is Status.DONE


def test_falls_back_to_pid_files_without_the_cli(home, monkeypatch):
    monkeypatch.setattr(S, "_agents_json", lambda: None)
    monkeypatch.setattr(S, "_alive", lambda info: info["pid"] == 1)
    (home / "sessions").mkdir()
    for pid, sid in [(1, "alive"), (2, "stale")]:
        (home / "sessions" / f"{pid}.json").write_text(
            json.dumps({"pid": pid, "sessionId": sid, "kind": "interactive"}), encoding="utf-8")
    assert set(S.live_sessions()) == {"alive"}


def test_agents_json_handles_missing_cli_and_bad_output(monkeypatch):
    monkeypatch.undo()  # drop the autouse stub; exercise the real function
    monkeypatch.setattr(S.shutil, "which", lambda name: None)
    assert S._agents_json() is None

    class Result:
        returncode, stdout = 0, "not json"

    monkeypatch.setattr(S.shutil, "which", lambda name: "claude")
    monkeypatch.setattr(S.subprocess, "run", lambda *a, **k: Result())
    assert S._agents_json() is None
    Result.stdout = '[{"sessionId": "a"}, {"no": "id"}, 3]'
    assert S._agents_json() == [{"sessionId": "a"}]


def test_a_background_jobs_turn_says_whether_it_works_and_a_permission_prompt_is_named():
    def live(info):
        session = S.Session(session_id="x", path=S.Path("x.jsonl"))
        S.mark_live(session, dict(info, sessionId="x"))
        return session.live_state

    assert live({"kind": "background", "state": "working", "status": "busy"}) == "busy"
    assert live({"kind": "background", "state": "working", "status": "idle"}) == "idle"  # its turn is over
    assert live({"kind": "background", "state": "blocked", "status": "waiting",
                 "waitingFor": "permission prompt"}) == "permission"
    assert live({"kind": "background", "state": "blocked"}) == "blocked"  # whatever it waits for
    assert live({"kind": "interactive", "status": "idle"}) == "idle"


def test_whole_lines_leaves_the_one_still_being_written_and_never_reads_a_transcript_whole(tmp_path):
    import io

    class Watched(io.BytesIO):
        def read(self, size=-1):
            raise AssertionError("read whole: a transcript can be hundreds of megabytes")

    lines = Watched(b'{"a":1}\n\n{"b":2}\n{"c":')
    assert list(S.whole_lines(lines)) == [b'{"a":1}\n', b"\n", b'{"b":2}\n']
    assert list(S.whole_lines(io.BytesIO(b""))) == []


@pytest.mark.parametrize(("command", "sentence", "words"), [
    ("pytest -q", "", "Run pytest -q"),
    ("cd C:/work/shop && npm test", "Test the checkout", "Test the checkout"),
    ("cd C:/work/shop; S=C:/temp/x\nuv run pytest tests -q", "", "Run uv run pytest tests -q"),
    ('cd "C:/my work" && FOO=1 BAR="two words" make all', "", "Run make all"),
    ("# first look\nexport A=1\ngit status", "", "Run git status"),
    ("$env:TABMANCER_CONFIG_DIR = 'C:/x'; $S = 'y'; Get-ChildItem", "", "Run Get-ChildItem"),
    ("A=$(date +%s); echo $A", "", "Run echo $A"),
    ("cd C:/work/shop", "", "Run cd C:/work/shop"),  # that is all it does
    ("cdrecord --help", "", "Run cdrecord --help"),
    ("sleep 3300", "Keep the cache warm", ""),
    ("tabmancer team listen shop api", "Listen for messages", ""),
    ("", "", ""),
])
def test_a_command_in_words(command, sentence, words):
    """Its own sentence, else the command from where its work begins: 'Run cd C:/Users/…' said nothing."""
    assert S.command_words(command, sentence) == words


def test_a_long_command_in_words_is_cut_and_soon_told():
    assert len(S.command_words("python run.py " + "x" * 5000)) == S.ACTION_MOST
    for heavy in ("A=" * 50_000, "cd " + "a " * 50_000, "cd '" + "a" * 50_000, "$(" * 50_000):
        begun = time.perf_counter()
        S.command_words(heavy)
        assert time.perf_counter() - begun < 0.5


def test_what_it_does_is_told_only_while_its_turn_lasts(home):
    """A message sent was still told as its doing an hour after its turn was over (36 of 78 sessions, 2026-12-25)."""
    def call(name, given):
        return {"type": "tool_use", "id": "t1", "name": name, "input": given}

    begun = [user("go"), assistant([call("Bash", {"command": "cd /w && make", "description": "Build the app"})], stop="tool_use")]
    assert read(home, begun, "a").last_action == "Build the app"
    sent = [*begun, tool_result(), assistant([call("SendMessage", {"to": "shop-api"})], stop="tool_use")]
    assert read(home, sent, "b").last_action == "Msg → api"
    assert read(home, [*sent, tool_result(), assistant([text("Done.")])], "c").last_action == ""


def test_a_call_with_no_result_yet_still_runs(home, monkeypatch):
    def calls(*ids, reply):
        record = assistant([{"type": "tool_use", "id": i, "name": "Bash", "input": {"command": "make"}} for i in ids], stop="tool_use")
        record["message"]["id"] = reply
        return record

    def result(i):
        return user([{"type": "tool_result", "tool_use_id": i, "content": "ok"}])

    told = [user("go"), calls("a", reply="m1"), calls("b", reply="m1")]  # one reply, a record a call
    path = write(home, told)
    assert S.read_session(path).calling
    for record, calling in ((result("a"), True), (result("b"), False), (calls("c", reply="m2"), True),
                            (user("stop that"), False), (calls("d", reply="m3"), True),
                            (calls("e", reply="m4"), True), (result("e"), False)):  # d's result never came
        told.append(record)
        write(home, told)
        assert S.read_session(path).calling is calling, record
        assert S.read_session(write(home, told, "whole")).calling is calling, record  # read afresh


LONG_REPLY = """Done. The endpoint answers in 40 ms now.

## What changed
| file | lines |
|---|---|
| api.py | 12 |

```python
if ready?:  # not a question
```
- **Cache**: kept for a minute
- see [the notes](docs/plan.md)

Everything is green. Shall I open a pull request for `main`?"""


@pytest.mark.parametrize(("reply", "words"), [
    (LONG_REPLY, "Shall I open a pull request for main?"),
    ("The fix is in and tested. It took a while.", "The fix is in and tested."),
    ("Done. All 14 tests pass. Nothing else moved.", "Done. All 14 tests pass."),
    ("**Hazır.** Değişiklik ana dalda. Şimdi yayınlayayım mı?", "Şimdi yayınlayayım mı?"),
    ("Two things are open:\n1. Keep the old rows?\n2. Drop the index?", "Drop the index?"),
    ("Want me to push it? (It is only on your disk.)", "Want me to push it?"),
    ("Why did it fail? The port was taken. I freed it. Then I ran it again. It passed. It is in.", "Why did it fail?"),
    ("I looked at it.\n\nWhy did it fail? The port was taken. I freed it. Then I ran it again. It passed. It is in.", "I looked at it."),
    ("- one\n- two", "one"),
    ("What changed:\n- the cache is kept for a minute\n- the log is shorter", "What changed: the cache is kept for a minute"),
    ("snake_case_name and 2 * 3 * 4 stay. Fine.", "snake_case_name and 2 * 3 * 4 stay."),
    ("Version 0.4.0 is out, e.g. for you. Good.", "Version 0.4.0 is out, e.g. for you."),
    ("```\nonly code?\n```", ""),
    ("", ""),
])
def test_a_reply_in_its_closing_sentence(reply, words):
    """What it asks stands at a reply's end, and only its start was kept."""
    assert S.closing_words(reply) == words


def test_a_long_closing_question_keeps_its_end_and_a_long_reply_is_soon_told():
    asked = S.closing_words("Since " + "this and that " * 30 + "is so, shall I go on?")
    assert len(asked) <= S.CLOSING_MOST and asked.startswith("…") and asked.endswith("shall I go on?")
    for heavy in ("a. " * 200_000, "*" * 400_000, "[" * 400_000, "- " * 200_000, "a\n" * 200_000, "_a" * 200_000):
        begun = time.perf_counter()
        S.closing_words(heavy)
        assert time.perf_counter() - begun < 0.5


def test_a_session_keeps_its_last_replys_closing_words(home):
    records = [user("go"), assistant([text("I look at it. Is it the cache?")]), user("yes"), assistant([text(LONG_REPLY)])]
    found = read(home, records)
    assert found.closing == "Shall I open a pull request for main?" and found.last_reply.startswith("Done.")
    assert S._from_cache(json.loads(json.dumps(S._to_cache(found)))).closing == found.closing


def test_the_command_stands_beside_its_sentence_only_while_that_is_what_it_does(home):
    def call(name, **given):
        return assistant([{"type": "tool_use", "id": "t1", "name": name, "input": given}], stop="tool_use")

    told = [user("go"), call("Bash", command="cd /w && pytest e2e -k offline", description="Try the maps without a network")]
    one = read(home, told, "a")
    assert (one.last_action, one.last_command) == ("Try the maps without a network", "pytest e2e -k offline")
    kept = S._from_cache(json.loads(json.dumps(S._to_cache(one))))
    assert kept.last_command == one.last_command
    for name, after in (("b", call("Bash", command="make all")), ("c", call("Read", file_path="/w/a.py")),
                        ("d", assistant([text("Done.")]))):
        assert read(home, [*told, tool_result(), after], name).last_command == "", name


def test_since_when_a_session_stands_as_it_does_is_what_its_pid_file_says(home, monkeypatch):
    monkeypatch.setattr(S, "_agents_json", lambda: [{"sessionId": "a", "status": "idle"}, {"sessionId": "b", "status": "busy"}])
    monkeypatch.setattr(S, "_registry_sessions", lambda: [
        {"sessionId": "a", "status": "idle", "statusUpdatedAt": 1_798_000_000_000}, {"sessionId": "b"}, {"sessionId": "c"}])
    live = S.live_sessions()  # `claude agents --json` does not say it
    assert set(live) == {"a", "b"}
    session = S.Session("a", None)
    S.mark_live(session, live["a"])
    assert session.since == datetime.fromtimestamp(1_798_000_000)
    for info in (live["b"], {"status": "idle", "statusUpdatedAt": "soon"}, None):  # not said, or gone: not known
        S.mark_live(session, info)
        assert session.since is None


@pytest.mark.parametrize("command, makes", [
    ("git commit -m 'Mend the cart'", True), ('cd /w && git add -A && git -C "C:/a b" commit -qm "Mend"', True),
    ("git -c user.name=x commit -F - <<'E'\nMend\nE", True), ("git commit -m @'\nMend it\n'@", True),
    ("git status", False), ("git log --grep=commit", False), ("git commit --dry-run", False), ("echo 'git commit'", False),
    ("cat > note <<'E'\nthen\ngit commit -m x\nE\nls", False)])
def test_what_makes_a_commit(command, makes):
    assert S.commits(command) is makes


def test_a_commit_that_did_not_fail_is_known_with_its_time(home):
    def run(command, failed):
        made = assistant([{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": command}}], stop="tool_use")
        made["timestamp"] = "2026-01-05T10:00:00Z"
        result = user([{"type": "tool_result", "tool_use_id": "t1", "content": "x", "is_error": failed}])
        return read(home, [user("go"), made, result, COST])

    kept = run("git commit -m 'Mend'", False)
    assert kept.committed == datetime.fromisoformat("2026-01-05T10:00:00+00:00").astimezone().replace(tzinfo=None)
    assert S._from_cache(S._to_cache(kept)).committed == kept.committed
    assert run("git commit -m 'Mend'", True).committed is None and run("git status", False).committed is None
