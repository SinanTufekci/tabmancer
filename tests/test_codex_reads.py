"""What tabmancer reads of a Codex rollout beyond its status: the model and effort of each turn, the tokens of the
last request and the window of the model, the plan's limits one by one, a compressed rollout, the account's
token kept out of memory. All from synthetic lines in the shape of Codex's source (openai/codex, protocol.rs,
2026-12-02): no Codex, no account, no network."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from tabmancer import accounts, agy, codex, context, rowwords, sessions, sessionwords, usage, viewmodel
from tabmancer.accounts import Account

REAL_READ_CODEX = usage.read_codex  # captured before the autouse fixture swaps it out (as test_usage does)
NOW = datetime(2026, 12, 2, 12, 0)
LATER = datetime(2026, 12, 9, 12, 0)


def line(kind: str, payload: dict, stamp: str = "2026-12-02T10:00:05.123Z") -> dict:
    return {"timestamp": stamp, "type": kind, "payload": payload}


def meta(sid: str = "t1") -> dict:
    return line("session_meta", {"id": sid, "cwd": "C:\\proj", "timestamp": "2026-12-02T09:59:00Z", "originator": "codex-tui"})


def said(text: str = "hello") -> dict:
    return line("event_msg", {"type": "user_message", "message": text})


def turn(model: str, effort: str) -> dict:
    return line("turn_context", {"turn_id": "t1", "cwd": "C:\\proj", "approval_policy": "on-request",
                                 "model": model, "effort": effort})


def count(last: int, window: int | None, **limits) -> dict:
    """A token_count event: the last request's tokens, the model's window (None: no info, the limits alone)."""
    info = None if window is None else {
        "total_token_usage": {"input_tokens": 91000, "total_tokens": 93100},
        "last_token_usage": {"input_tokens": 30500, "output_tokens": 700, "total_tokens": last},
        "model_context_window": window}
    return line("event_msg", {"type": "token_count", "info": info, **({"rate_limits": limits} if limits else {})})


def rollout(home: Path, records: list[dict], sid: str = "t1", day: str = "02") -> Path:
    path = home / "sessions" / "2026" / "12" / day / f"rollout-2026-12-{day}T10-00-00-{sid}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return path


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    return tmp_path


# --- model, effort, context ------------------------------------------------------------------

def test_a_session_has_the_model_and_effort_of_its_last_turn_and_the_tokens_of_its_last_request(home):
    path = rollout(home, [meta(), said(), turn("gpt-x", "medium"), count(31200, 272000),
                          turn("gpt-x", "high"), count(52000, 272000)])
    session = codex.read(path)
    assert (session.model, session.effort) == ("gpt-x", "high")
    assert (session.context, session.context_size) == (52000, 272000)  # the last request, not a running total


def test_a_mid_turn_change_of_model_counts_and_an_empty_or_odd_value_leaves_what_was_read(home):
    changed = line("event_msg", {"type": "thread_settings_applied", "model": "gpt-y", "reasoning_effort": "low"})
    odd = line("turn_context", {"model": 5, "effort": ""})
    empty = line("turn_context", {"model": "", "effort": "", "reasoning_effort": ""})
    path = rollout(home, [meta(), said(), turn("gpt-x", "medium"), changed])
    assert (codex.read(path).model, codex.read(path).effort) == ("gpt-y", "low")
    path = rollout(home, [meta(), said(), turn("gpt-x", "medium"), odd])
    assert (codex.read(path).model, codex.read(path).effort) == ("gpt-x", "medium")
    path = rollout(home, [meta(), said(), turn("gpt-x", "medium"), empty])
    assert (codex.read(path).model, codex.read(path).effort) == ("gpt-x", "medium")  # nothing said: nothing lost


def test_a_token_count_with_no_info_or_nonsense_tokens_changes_nothing(home):
    path = rollout(home, [meta(), said(), count(31200, 272000), count(0, None),
                          count(-5, 0), line("event_msg", {"type": "token_count", "info": {"last_token_usage": {
                              "total_tokens": True}, "model_context_window": "big"}})])
    session = codex.read(path)
    assert (session.context, session.context_size) == (31200, 272000)
    bare = codex.read(rollout(home, [meta("t2"), said()], "t2"))
    assert (bare.model, bare.effort, bare.context, bare.context_size) == ("", "", 0, 0)


def test_the_window_codex_says_is_the_size_and_the_share_of_it_is_shown_where_claude_s_is(home):
    session = codex.read(rollout(home, [meta(), said(), turn("gpt-x", "medium"), count(136000, 272000)]))
    assert context.size(session) == 272000 and context.share(session) == pytest.approx(0.5)
    assert context.share(session, cap=200000) == pytest.approx(0.68)  # a cap still wins
    assert not context.crowded(session)  # the handover warning is Claude's: Codex has its own compaction
    assert context.warn_at(session) == int(272000 * context.WARN_SHARE)
    view = viewmodel.session_view(session, hidden=False, pinned=False, member=None, lead=False, git=None,
                                  tokens=None, armed=None, queued=None)
    assert view.context == pytest.approx(0.5) and not view.crowded
    assert "".join(text for text, _ in rowwords.context_bar(session, 0, 0)).endswith(" 50%")
    words = "".join(text for text, _ in sessionwords.fill_parts(session))
    assert words.startswith("136k of 272k") and "(50%)" in words
    session.context_size = 0  # no window said: nothing is guessed from the model (gpt ids are not Claude's)
    assert not rowwords.context_bar(session, 0, 0) and viewmodel.session_view(
        session, hidden=False, pinned=False, member=None, lead=False, git=None, tokens=None, armed=None,
        queued=None).context is None


# --- limits ------------------------------------------------------------------------------------

def window(percent: float, minutes: int, resets: datetime = LATER) -> dict:
    return {"used_percent": percent, "window_minutes": minutes, "resets_at": int(resets.timestamp())}


def test_each_limit_counts_by_its_newest_reading_named_by_the_length_of_its_windows(home):
    now_main = count(1000, None, limit_id="codex", primary=window(12.0, 300), secondary=window(40.5, 10080))
    other = count(1000, None, limit_id="codex_spark", primary=window(3.0, 300))
    newer_main = count(2000, None, limit_id="codex", primary=window(15.0, 300), secondary=window(41.0, 10080))
    old_main = count(1000, None, limit_id="codex", primary=window(1.0, 300))
    rollout(home, [meta(), said(), old_main, now_main, other, newer_main])
    found = REAL_READ_CODEX(NOW)
    assert [(lim.label, lim.percent) for lim in found] == [
        ("codex 5h", 15), ("codex week", 41), ("codex spark 5h", 3)]  # the plan's own limit first
    assert found[0].resets == LATER


def test_the_windows_are_named_by_minutes_not_by_primary_and_secondary(home):
    rollout(home, [meta(), said(), count(1000, None, primary=window(5.0, 10080), secondary=window(9.0, 300))])
    assert [lim.label for lim in REAL_READ_CODEX(NOW)] == ["codex week", "codex 5h"]  # no limit_id: "codex"


def test_a_limit_id_blank_or_with_a_prefix_is_named_by_what_follows_it(home):
    rollout(home, [meta(), said(), count(1000, None, limit_id="codex", primary=window(10.0, 300)),
                   count(1000, None, limit_id="  ", primary=window(20.0, 300))])
    assert [(lim.label, lim.percent) for lim in REAL_READ_CODEX(NOW)] == [("codex 5h", 20)]  # blank: the plan's own
    rollout(home, [meta(), said(), count(1000, None, limit_id="codex-spark", primary=window(3.0, 300)),
                   count(1000, None, limit_id="codex_", primary=window(7.0, 300))])
    assert sorted(lim.label for lim in REAL_READ_CODEX(NOW)) == ["codex 5h", "codex spark 5h"]  # no stray space


def test_a_limit_with_no_reading_in_the_newest_file_is_not_made_up(home):
    rollout(home, [meta(), said(), count(1000, None, limit_id="codex_spark", primary=window(3.0, 300))])
    assert [lim.label for lim in REAL_READ_CODEX(NOW)] == ["codex spark 5h"]


# --- a compressed rollout ----------------------------------------------------------------------

def packed(path: Path, records: list[dict]) -> Path:
    try:
        from compression import zstd

        pack = zstd.compress
    except ImportError:
        zstandard = pytest.importorskip("zstandard")
        pack = zstandard.ZstdCompressor().compress
    raw = "".join(json.dumps(r) + "\n" for r in records).encode("utf-8")
    out = path.with_name(path.name + ".zst")
    out.write_bytes(pack(raw))
    return out


def test_a_rollout_a_week_old_is_packed_by_codex_and_still_listed_and_read(home):
    path = rollout(home, [], "t9", "01")
    path.unlink()
    out = packed(path, [meta("t9"), said("old work"), turn("gpt-x", "low"), count(9000, 272000),
                        line("event_msg", {"type": "task_complete", "last_agent_message": "done"}, "2026-12-01T08:00:00Z")])
    found = codex.find(days=30)
    assert [s.session_id for s in found] == ["t9"] and found[0].path == out
    session = found[0]
    assert (session.first_prompt, session.model, session.context, session.last_reply) == ("old work", "gpt-x", 9000, "done")
    assert session.last_active == codex._stamp("2026-12-01T08:00:00Z")  # the last line's own time, not the file's (packed now)
    assert "old work" in codex.digest(session)


def test_a_rollout_that_cannot_be_unpacked_is_not_a_session(home):
    path = rollout(home, [], "t8", "01")
    path.unlink()
    path.with_name(path.name + ".zst").write_bytes(b"not zstd at all")
    assert codex.find(days=30) == []


# --- the account -------------------------------------------------------------------------------

def jwt(claims: dict) -> str:
    import base64

    part = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"h.{part}.s"


def test_codexs_tokens_are_never_kept_in_memory_only_the_account(home, monkeypatch):
    secret = "ACCESS-SECRET-TOKEN"
    auth = {"auth_mode": "chatgpt", "tokens": {"id_token": jwt({"email": "you@example.com", "https://api.openai.com/auth": {
        "chatgpt_plan_type": "plus"}}), "access_token": secret, "refresh_token": "REFRESH-SECRET"}}
    (home / "auth.json").write_text(json.dumps(auth), encoding="utf-8")
    assert accounts.codex_account() == Account("codex", "you@example.com", "plus")
    held = repr(accounts._read_before) + repr(accounts._codex_seen)
    assert secret not in held and "REFRESH-SECRET" not in held and "id_token" not in held
    reads = []
    real = accounts.json.loads
    monkeypatch.setattr(accounts.json, "loads", lambda text, *a, **kw: reads.append(text) or real(text, *a, **kw))
    assert accounts.codex_account() == Account("codex", "you@example.com", "plus")  # served from the saved account
    assert reads == []  # not read again while the file is as it was
    monkeypatch.setattr(accounts.json, "loads", real)
    auth["tokens"]["id_token"] = jwt({"email": "other@example.com"})
    (home / "auth.json").write_text(json.dumps(auth), encoding="utf-8")  # changed: read again
    assert accounts.codex_account() == Account("codex", "other@example.com", "")
    (home / "auth.json").unlink()
    assert accounts.codex_account() is None


# --- how old agy's /usage table is -------------------------------------------------------------

def test_an_old_usage_read_says_how_many_days_ago_not_a_time_that_looks_like_today():
    now = datetime(2026, 12, 2, 15, 0)
    assert agy.read_when(datetime(2026, 12, 2, 9, 12), now) == "09:12"
    assert agy.read_when(datetime(2026, 12, 1, 15, 30), now) == "15:30"  # not yet a day ago
    assert agy.read_when(datetime(2026, 12, 1, 14, 59), now) == "1d ago"
    assert agy.read_when(datetime(2026, 11, 23, 11, 59), now) == "9d ago"


# --- live state, tool actions, limits, open detection, and compressed zst subsystems -----------

def test_codex_live_state_tool_actions_and_approvals(home):
    from tabmancer.sessions import Exit, Status

    # Busy running a command
    p_run = rollout(home, [
        meta("c1"), said("run tests"),
        line("event_msg", {"type": "task_started"}),
        line("event_msg", {"type": "exec_command_begin", "command": ["pytest", "-q"]}),
    ], "c1")
    s = codex.read(p_run)
    assert s.live_state == "busy" and not s.turn_over and s.last_action == "Run pytest -q"

    # Keep-warm sleeps never overwrite last_action
    p_warm = rollout(home, [
        line("session_meta", {"id": "c2", "cwd": str(home), "timestamp": "2026-12-02T09:59:00Z"}),
        said("wait"),
        line("event_msg", {"type": "patch_apply_begin", "changes": {str(home / "src" / "router.py"): {"type": "update"}}}),
        line("event_msg", {"type": "exec_command_begin", "command": "sleep 3300"}),
    ], "c2")
    s2 = codex.read(p_warm)
    assert s2.live_state == "busy" and s2.last_action == "Edit router.py"
    assert any("router.py" in f for f in s2.files)

    # MCP team_send tool call formats cleanly as Msg -> target
    p_mcp = rollout(home, [
        meta("c3"), said("tell lead"),
        line("event_msg", {"type": "mcp_tool_call_begin",
                           "invocation": {"tool": "tabmancer__team_send", "arguments": {"to": "shop-lead"}}}),
    ], "c3")
    s3 = codex.read(p_mcp)
    assert s3.live_state == "busy" and s3.last_action == "Msg → lead"

    # Approval request -> permission (needs your OK); user input -> waiting
    p_perm = rollout(home, [
        meta("c4"), said("deploy"),
        line("event_msg", {"type": "exec_approval_request", "command": ["git", "push"]}),
    ], "c4")
    s4 = codex.read(p_perm)
    assert s4.live_state == "permission" and s4.last_action == "Run git push" and not s4.turn_over
    s4.exit = Exit.RUNNING
    assert viewmodel.needs_attention(s4)

    p_wait = rollout(home, [
        meta("c5"), said("pick one"),
        line("event_msg", {"type": "request_user_input", "prompt": "Which env?"}),
    ], "c5")
    assert codex.read(p_wait).live_state == "waiting"

    # task_complete clears last_action and sets idle + turn_over
    p_done = rollout(home, [
        meta("c6"), said("fix"),
        line("response_item", {"type": "function_call", "name": "read_file",
                               "arguments": json.dumps({"path": "/repo/app.py"})}),
        line("event_msg", {"type": "task_complete", "last_agent_message": "Fixed!"}),
    ], "c6")
    s6 = codex.read(p_done)
    assert s6.status is Status.DONE and s6.live_state == "idle" and s6.turn_over and s6.last_action == ""


def test_a_codex_call_with_no_result_yet_still_runs(home):
    call = line("response_item", {"type": "function_call", "name": "shell", "call_id": "c1", "arguments": "{}"})
    done = line("response_item", {"type": "function_call_output", "call_id": "c1", "output": "ok"})
    begun = line("event_msg", {"type": "exec_command_begin", "call_id": "c2", "command": ["make"]})
    ended = line("event_msg", {"type": "exec_command_end", "call_id": "c2"})
    over = line("event_msg", {"type": "turn_aborted"})
    for told, calling in (((), False), ((call,), True), ((call, done), False), ((begun,), True), ((begun, ended), False),
                          ((call, over), False), ((call, said("go on")), False)):
        assert codex.read(rollout(home, [meta("r1"), said("build it"), *told], "r1")).calling is calling, told


def test_codex_rate_limit_error_sets_status_limit_and_resets(home):
    from datetime import timedelta

    from tabmancer.sessions import Status

    future = (datetime.now() + timedelta(hours=3)).replace(microsecond=0)
    path = rollout(home, [
        meta("lim1"), said("big refactor"),
        count(15000, 272000, limit_id="codex", primary=window(100.0, 300, resets=future)),
        line("event_msg", {"type": "error", "message": "You have hit your usage limit (429)."}),
    ], "lim1")
    s = codex.read(path)
    assert s.status is Status.LIMIT
    assert s.live_state == "idle" and s.turn_over
    assert s.resets is not None and abs((s.resets - future).total_seconds()) < 2


def test_codex_find_marks_live_only_when_codex_process_is_running(home, monkeypatch):
    from tabmancer.sessions import Exit

    sid = "11111111-2222-3333-4444-555555555555"
    rollout(home, [
        meta(sid), said("working now"),
        line("event_msg", {"type": "task_started"}),
        line("event_msg", {"type": "exec_command_begin", "command": ["uv", "run", "pytest"]}),
    ], sid)

    # No codex process running -> never false-positive Exit.RUNNING
    monkeypatch.setattr(codex, "_live_codex_processes", lambda: (False, frozenset()))
    found_off = codex.find(days=7)
    assert len(found_off) == 1 and found_off[0].exit is Exit.UNKNOWN

    # Codex running with recent busy rollout -> Exit.RUNNING + live_state + last_action
    monkeypatch.setattr(codex, "_live_codex_processes", lambda: (True, frozenset()))
    found_on = codex.find(days=7)
    assert len(found_on) == 1 and found_on[0].exit is Exit.RUNNING
    assert found_on[0].live_state == "busy" and found_on[0].last_action == "Run uv run pytest"

    # Explicit resumed session id in codex cmdline marks even an idle session Exit.RUNNING
    sid2 = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    rollout(home, [
        meta(sid2), said("done earlier"),
        line("event_msg", {"type": "task_complete", "last_agent_message": "ok"}),
    ], sid2)
    monkeypatch.setattr(codex, "_live_codex_processes", lambda: (True, frozenset({sid2})))
    by_id = {s.session_id: s for s in codex.find(days=7)}
    assert by_id[sid2].exit is Exit.RUNNING and by_id[sid2].live_state == "idle"


def test_compressed_zst_codex_rollouts_work_in_tokens_usage_and_search(home, monkeypatch):
    from datetime import timedelta

    from tabmancer import clis, search, tokens

    sid = "99999999-8888-7777-6666-555555555555"
    today_stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    future = (datetime.now() + timedelta(hours=2)).replace(microsecond=0)
    raw_path = rollout(home, [], sid, "01")
    raw_path.unlink()
    zst_path = packed(raw_path, [
        meta(sid),
        line("event_msg", {"type": "user_message", "message": "investigate zstd cache token"}, today_stamp),
        turn("gpt-5-codex", "high"),
        line("event_msg", {
            "type": "token_count",
            "info": {
                "total_token_usage": {"input_tokens": 5000, "cached_input_tokens": 1000, "output_tokens": 400},
                "last_token_usage": {"input_tokens": 5000, "output_tokens": 400, "total_tokens": 5400},
                "model_context_window": 272000,
            },
            "rate_limits": {"limit_id": "codex", "primary": window(42.0, 300, resets=future)},
        }, today_stamp),
        line("event_msg", {"type": "agent_message", "message": "zstd works cleanly"}, today_stamp),
        line("event_msg", {"type": "task_complete", "last_agent_message": "zstd works cleanly"}, today_stamp),
    ])

    assert codex.rollout_id(zst_path) == sid

    # 1) usage.read_codex reads limits from .jsonl.zst
    lims = REAL_READ_CODEX(now=datetime.now())
    assert any(lim.label == "codex 5h" and lim.percent == 42 for lim in lims)

    # 2) tokens._collect counts usage from .jsonl.zst
    clis.set_enabled(["claude", "codex"])
    rep = tokens._collect(days=14)
    tot = rep.total()
    assert tot.output >= 400 and tot.cache_read >= 1000

    # 3) search.Index indexes .jsonl.zst and caches cleanly on subsequent polls
    monkeypatch.setattr(codex, "_live_codex_processes", lambda: (False, frozenset()))
    sessions_list = codex.find(days=30)
    idx = search.Index()
    assert idx.update(sessions_list) is True
    assert sid in idx.find("zstd cache", [sid])
    assert sid in idx.find("works cleanly", [sid])
    assert idx.update(sessions_list) is False  # cached: no redundant re-decompression!


# --- in the two-second poll --------------------------------------------------------------------------------

LIVE = "11111111-2222-3333-4444-555555555555"


@pytest.fixture
def poll(home, monkeypatch):
    """The live poll over a home of its own. Set: codexes, the pids of the Codex processes running; has,
    rollout name -> the pids that have it open (None: Windows does not say). asked: the rollouts asked about."""
    from datetime import timedelta
    from types import SimpleNamespace

    from tabmancer import clis, winprocs

    world = SimpleNamespace(codexes={7}, has={}, asked=[], known={}, reads=[])
    monkeypatch.setattr(clis, "enabled", lambda: ["claude", "codex"])
    monkeypatch.setattr(codex, "_live_codex_processes", lambda: (bool(world.codexes), frozenset()))
    monkeypatch.setattr(codex, "_windows_codexes", lambda: frozenset(world.codexes))
    monkeypatch.setattr(codex, "_oldest_start", lambda pids: datetime.now() - timedelta(hours=1) if pids else None)
    monkeypatch.setattr(codex, "_held", {})
    monkeypatch.setattr(codex, "_read_last", {})
    monkeypatch.setattr(winprocs, "may_wait", lambda: True)
    monkeypatch.setattr(winprocs, "holders", lambda path: world.asked.append(path.name) or world.has.get(path.name, set()))
    real = codex.read
    monkeypatch.setattr(codex, "read", lambda path: world.reads.append(path.name) or real(path))

    def again() -> dict:
        changed = codex.live_updates(world.known)
        world.known |= changed
        return changed

    world.again = again
    return world


def today(home: Path, sid: str, *records: dict, source: str = "cli") -> Path:
    day = home / "sessions" / f"{datetime.now():%Y}" / f"{datetime.now():%m}" / f"{datetime.now():%d}"
    day.mkdir(parents=True, exist_ok=True)
    path = day / f"rollout-{datetime.now():%Y-%m-%d}T10-00-00-{sid}.jsonl"
    first = meta(sid)
    first["payload"]["source"] = source
    path.write_text("".join(json.dumps(r) + "\n" for r in (first, *records)), encoding="utf-8")
    return path


DONE_TURN = (said("add tests"), line("event_msg", {"type": "task_complete", "last_agent_message": "ok"}))


def test_a_new_codex_session_shows_at_the_next_poll_and_stays_open_at_its_prompt(home, poll):
    from tabmancer.sessions import Exit

    path = today(home, LIVE, *DONE_TURN)
    poll.has[path.name] = {7}
    fresh = poll.again()[LIVE]
    assert (fresh.exit, fresh.live_state, fresh.first_prompt) == (Exit.RUNNING, "idle", "add tests")
    assert [poll.again() for _ in range(3)] == [{}, {}, {}]  # nothing new: nothing to draw
    assert len(poll.asked) == 1 and len(poll.reads) == 1  # nor asked or read again
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(line("event_msg", {"type": "exec_command_begin", "command": ["uv", "run", "pytest"]})) + "\n")
    assert poll.again()[LIVE].last_action == "Run uv run pytest"


def test_it_is_closed_when_its_codex_is_gone(home, poll):
    from tabmancer.sessions import Exit

    poll.has[today(home, LIVE, *DONE_TURN).name] = {7}
    poll.again()
    poll.codexes = set()
    assert poll.again()[LIVE].exit is Exit.UNKNOWN
    poll.reads.clear()
    assert poll.again() == {} and poll.reads == []  # no Codex and none open: nothing is read


def test_only_a_codex_that_has_it_open_makes_it_open(home, poll):
    from tabmancer.sessions import Exit

    poll.has[today(home, LIVE, *DONE_TURN).name] = {99}  # a backup, tabmancer itself
    assert poll.again()[LIVE].exit is Exit.UNKNOWN


def test_codex_exec_runs_are_not_put_in_the_list(home, poll):
    poll.has[today(home, LIVE, *DONE_TURN, source="exec").name] = {7}
    assert poll.again() == {}


def test_a_day_of_many_codex_exec_runs_is_read_once_and_let_go_with_the_day(home, poll, monkeypatch):
    for i in range(140):
        today(home, f"{i:08d}-2222-3333-4444-555555555555", *DONE_TURN, source="exec")
    assert poll.again() == {} and len(poll.reads) == 140
    assert poll.again() == {} and len(poll.reads) == 140  # not one of them again
    monkeypatch.setattr(codex, "_today", list)  # two days on
    poll.again()
    assert codex._read_last == {}


def test_a_team_members_rest_is_kept(home, poll):
    poll.has[today(home, LIVE, *DONE_TURN).name] = {7}
    poll.again()
    poll.known[LIVE].live_state = "resting"  # store.rest: it waits for its lead
    assert poll.again() == {}


def test_one_nobody_wrote_to_since_codex_began_is_not_asked_about(home, poll):
    import os
    from datetime import timedelta

    path = today(home, LIVE, *DONE_TURN)
    old = (datetime.now() - timedelta(hours=5)).timestamp()
    os.utime(path, (old, old))
    poll.known = {s.session_id: s for s in codex.find(days=7)}
    poll.asked.clear()
    assert poll.again() == {} and poll.asked == []


def test_with_codex_off_and_none_listed_no_process_is_looked_for(home, monkeypatch):
    from tabmancer import clis

    monkeypatch.setattr(clis, "enabled", lambda: ["claude"])
    monkeypatch.setattr(codex, "_live_codex_processes", lambda: pytest.fail("Codex is off"))
    assert codex.live_updates({}) == {}


def test_codex_held_cache_invalidates_on_pid_change_and_skips_drawing_main_thread(home, poll, monkeypatch):
    from tabmancer import winprocs

    path = today(home, LIVE, *DONE_TURN)
    poll.has[path.name] = {7}
    assert codex._held_open(path, frozenset({7})) is True
    assert len(poll.asked) == 1

    # Running codex pid set changes -> cache invalidates immediately before HELD_FOR.
    poll.has[path.name] = {8}
    assert codex._held_open(path, frozenset({8})) is True
    assert len(poll.asked) == 2

    # On a drawing main thread (may_wait() == False), uncached path returns None without calling holders().
    codex._held.clear()
    monkeypatch.setattr(winprocs, "may_wait", lambda: False)
    assert codex._held_open(path, frozenset({8})) is None
    assert len(poll.asked) == 2


def test_codex_oldest_start_picks_earliest_pid_and_handles_missing_process(monkeypatch):
    from datetime import timedelta

    from tabmancer import actor

    def filetime(dt: datetime) -> str:
        return str(int((dt.timestamp() + 11_644_473_600) * 10_000_000))

    now = datetime.now().replace(microsecond=0)
    older, newer = now - timedelta(hours=3), now - timedelta(minutes=10)
    starts = {10: (filetime(older), "codex"), 11: (filetime(newer), "codex")}
    monkeypatch.setattr(actor, "process", lambda pid: starts.get(pid))

    got = codex._oldest_start(frozenset({10, 11}))
    assert got is not None and abs((got - (older - timedelta(seconds=5))).total_seconds()) < 1.0
    assert codex._oldest_start(frozenset()) is None
    assert codex._oldest_start(frozenset({10, 99})) is None  # missing process start -> None


@pytest.mark.parametrize("last", ["agent_message", "task_complete"])
def test_a_long_replys_question_at_its_end_is_kept(home, last):
    """last_reply keeps a reply's start: what it asks you at its end is its closing."""
    long = "The tables are moved.\n\n```sql\nselect 1;\n```\n" + "One more line of what was done. " * 40 + "\n\n**Shall I drop the old ones?**"
    ends = {"agent_message": [line("event_msg", {"type": "agent_message", "message": long})],
            "task_complete": [line("event_msg", {"type": "agent_message", "message": "I look at it."}),
                              line("event_msg", {"type": "task_complete", "last_agent_message": long})]}[last]
    session = codex.read(rollout(home, [meta(), said("move the tables"), *ends]))
    assert session.closing == "Shall I drop the old ones?" and "drop" not in session.last_reply


def test_since_when_a_codex_session_waits_for_you_is_the_record_that_began_it(home):
    def at(second, kind, payload):
        return line(kind, payload, f"2026-12-02T10:00:{second:02}Z")

    you, begun = at(0, "event_msg", {"type": "user_message", "message": "build it"}), at(1, "event_msg", {"type": "task_started"})
    request = at(2, "event_msg", {"type": "exec_approval_request", "command": ["make"]})
    over = at(3, "event_msg", {"type": "task_complete"})
    asks = at(4, "response_item", {"type": "function_call", "name": "request_user_input", "call_id": "q", "arguments": json.dumps(
        {"questions": [{"question": "Which one?", "header": "Pick"}]})})
    counted = at(9, "event_msg", {"type": "token_count"})  # written after it: it stands as before
    for told, second in (((begun,), None), ((begun, request), 2), ((begun, request, counted), 2), ((begun, over, counted), 3),
                         ((begun, asks, counted), 4)):
        session = codex.read(rollout(home, [meta("r1"), you, *told], "r1"))
        assert session.since == (codex._stamp(f"2026-12-02T10:00:{second:02}Z") if second else None), told
    kept = sessions._from_cache(json.loads(json.dumps(sessions._to_cache(session))))
    assert kept.since == session.since


# --- Codex 0.166: tools called from a script, and no word of a wait for your OK (lines as tried on 2026-12-26) ---

def at(second: float, kind: str, payload: dict) -> dict:
    return line(kind, payload, f"2026-12-02T10:00:{second:06.3f}Z")


def script(second: float, text: str, call: str = "c1") -> dict:
    return at(second, "response_item", {"type": "custom_tool_call", "status": "completed", "call_id": call, "name": "exec",
                                        "input": text})


def back(second: float, text: str, call: str = "c1", kind: str = "custom_tool_call_output") -> dict:
    parts = [{"type": "input_text", "text": f"{text}\nWall time 0.0 seconds\nOutput:\n"}, {"type": "input_text", "text": "{}"}]
    return at(second, "response_item", {"type": kind, "call_id": call, "output": parts})


def item(second: float, what: str, **told) -> dict:
    return at(second, "event_msg", {"type": "item_completed", "turn_id": "t", "item": {"type": what, "id": "exec-1", **told}})


def due(session) -> float | None:
    """The second by which its call had to be back."""
    return None if session.due is None else (session.due - codex._stamp("2026-12-02T10:00:00Z")).total_seconds()


READS = 'const r = await tools.exec_command({cmd:"Get-Content -Raw \'C:\\\\work\\\\role.md\'",\"max_output_tokens\":2000}); text(r.output);\n'
PATCHES = ('const p = "*** Begin Patch\\n*** Add File: src\\\\note.txt\\n+tools.exec_command(\\n*** End Patch";\n'
           "text(await tools.apply_patch(p));\n")


@pytest.mark.parametrize("text, action, seconds", [
    (READS, "Run Get-Content -Raw 'C:\\work\\role.md'", (10.0, 1)),
    (PATCHES, "Edit note.txt", (0.0, 1)),
    ('const r = await tools.mcp__tabmancer__team_send({to:"shop-ada", message:"PONG"}); text(r);\n', "Msg → ada", (0.0, 1)),
    ("await tools.mcp__tabmancer__team_inbox({ack:true})", "team inbox", (0.0, 1)),
    ("await tools.mcp__tabmancer__team_wait({})", "team wait", None),  # may take an hour
    ("await tools.mcp__github__list_issues({})", "list issues", None),  # any time
    ("const r = await tools.exec_command({cmd:'pytest -q', yield_time_ms:30000})", "Run pytest -q", (30.0, 1)),
    ('await tools.exec_command({"cmd":"make","yield_time_ms":1000}); await tools.exec_command({cmd:`ruff check`})',
     "Run ruff check", (11.0, 2)),
    ('const cmd = "git push"; await tools.exec_command({cmd, yield_time_ms: 5000})', "Run git push", (5.0, 1)),
    ("await tools.exec_command({cmd: String.raw`type C:\\new\\a.txt`})", "Run type C:\\new\\a.txt", (10.0, 1)),
    ('await tools.exec_command({cmd:"make", yield_time_ms: long})', "Run make", None),
    ('for (const f of all) { await tools.exec_command({cmd:"make"}) }', "Run make", None),
    ("const r = await tools.write_stdin({session_id:60188,yield_time_ms:30000}); text(r.output);", "", None),
    ("text(ALL_TOOLS.filter(x => /team_(send|inbox)/.test(x.name)));", "", None),
    ("", "", None), ("await tools.exec_command(", "", (10.0, 1)), ('"it\'s', "", None),
])
def test_a_script_of_codexs_says_what_it_does_and_how_long_that_takes_by_itself(text, action, seconds):
    assert (codex._script_action(text), codex._script_seconds(text)) == (action, seconds)


def test_what_codex_did_and_the_files_it_changed_come_from_the_items_it_writes_when_a_call_is_over(home):
    turn_began = (said("write it"), at(0, "event_msg", {"type": "task_started"}))
    made = item(3, "FileChange", changes={"C:\\proj\\note.txt": {"type": "add", "content": "hello\n"}}, status="completed")
    refused = item(3, "FileChange", changes={"C:\\proj\\note.txt": {"type": "add"}}, status="declined")
    ran = item(4, "CommandExecution", command=["pwsh.exe", "-Command", "uv run pytest"], status="completed")
    sent = item(5, "McpToolCall", server="tabmancer", tool="team_send", arguments={"to": "ada"}, status="completed")
    for told, action, files in (((made,), "Edit note.txt", ["note.txt"]), ((refused,), "Edit note.txt", []),
                                ((made, ran), "Run uv run pytest", ["note.txt"]), ((made, ran, sent), "Msg → ada", ["note.txt"])):
        session = codex.read(rollout(home, [meta(), *turn_began, script(1, "text(1)"), *told]))
        assert (session.last_action, session.files, session.live_state) == (action, files, "busy")


def test_a_path_written_on_windows_is_read_as_one_on_any_system(monkeypatch):
    from pathlib import PurePosixPath

    for here in (sessions.Path, PurePosixPath):
        monkeypatch.setattr(sessions, "Path", here)
        assert sessions._relative(["C:\\proj\\a\\b.txt", "c:/proj/c.txt", "D:\\x.txt"], "C:\\proj") == ["a\\b.txt", "c.txt"]
        assert sessions._relative(["\\\\box\\share\\a.txt"], "\\\\box\\share") == ["a.txt"]
        assert sessions._relative(["/proj/a.txt", "/other/b.txt", "C:\\proj\\c.txt"], "/proj") == ["a.txt"]


def test_a_wait_for_a_script_leaves_what_it_does_as_it_was(home):
    waits = at(33, "response_item", {"type": "function_call", "name": "wait", "call_id": "w1", "arguments": '{"cell_id":"1"}'})
    told = [meta(), said(), script(1, READS), back(32, "Script running with cell ID 1"), waits]
    assert codex.read(rollout(home, told)).last_action.startswith("Run Get-Content")


def test_by_when_a_call_of_codexs_had_to_be_back(home):
    waits = at(33, "response_item", {"type": "function_call", "name": "wait", "call_id": "w1", "arguments": '{"cell_id":"1"}'})
    ran = item(20, "CommandExecution", command=["pwsh", "-Command", "x"], status="completed")
    two = script(1, 'await tools.exec_command({cmd:"a"}); await tools.exec_command({cmd:"b"})')
    never = at(0, "turn_context", {"approval_policy": "never", "model": "m"})
    model = at(0, "event_msg", {"type": "thread_settings_applied",
                                "thread_settings": {"approval_policy": "on-request", "approvals_reviewer": "auto_review"}})
    running = back(32, "Script running with cell ID 1")
    for told, second in (
            ((script(1, READS),), 16), ((script(1, PATCHES),), 6),
            ((script(1, READS), back(12, "Script completed")), None),
            ((script(1, READS), running), 16), ((script(1, READS), running, waits), 16),  # it asks still
            ((script(1, READS), running, waits, back(40, "Script running with cell ID 1", "w1", "function_call_output")), 16),
            ((script(1, READS), running, waits, back(40, "Script completed", "w1", "function_call_output")), None),
            ((script(1, READS), ran), None),  # it ran: the rest is the script's own
            ((two,), 26), ((two, ran), 45), ((two, ran, ran), None),
            ((script(1, READS), script(1, PATCHES, "c2")), 6), ((script(1, READS), script(1, PATCHES, "c2"), ran), None),
            ((script(1, READS), at(20, "event_msg", {"type": "turn_aborted"})), None),
            ((never, script(1, READS)), None), ((model, script(1, READS)), None)):  # nobody asks you
        assert due(codex.read(rollout(home, [meta(), said(), *told]))) == second, told


def test_a_mid_turn_change_of_effort_is_read_where_codex_0166_writes_it(home):
    change = line("event_msg", {"type": "thread_settings_applied", "thread_settings": {"model": "gpt-6-sol", "reasoning_effort": "high"}})
    session = codex.read(rollout(home, [meta(), said(), turn("gpt-6-luna", "low"), change]))
    assert (session.model, session.effort) == ("gpt-6-sol", "high")


def test_an_open_codex_whose_call_is_not_back_in_time_needs_your_ok(home, poll):
    from datetime import timedelta, timezone

    def ago(seconds: float) -> str:
        return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")

    asks = {**script(0, PATCHES), "timestamp": ago(3)}
    path = today(home, LIVE, said("write it"), asks)
    poll.has[path.name] = {7}
    assert poll.again()[LIVE].live_state == "busy"  # it may be back any moment
    codex._read_last.clear()
    path = today(home, LIVE, said("write it"), {**asks, "timestamp": ago(200)})
    session = poll.again()[LIVE]
    assert (session.live_state, session.last_action, session.since) == ("permission", "Edit note.txt", session.due)
    assert viewmodel.needs_attention(session) and poll.again() == {}
    kept = sessions._from_cache(json.loads(json.dumps(sessions._to_cache(session))))
    assert kept.due == session.due
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps({**back(0, "Script completed"), "timestamp": ago(0)}) + "\n")
    assert poll.again()[LIVE].live_state == "busy"
    poll.codexes = set()
    today(home, LIVE, said("write it"), {**asks, "timestamp": ago(200)})
    assert poll.again()[LIVE].live_state == "busy"  # closed: nobody waits (exit says it is not open)


@pytest.mark.parametrize("text", [
    "// don't stop\nconst r = await tools.exec_command({cmd:\"pytest -q\"});\n// it's done\ntext(r)",
    "/* what's new */ await tools.exec_command({cmd:\"pytest -q\"}); /* that's it */"])
def test_an_apostrophe_in_a_comment_hides_no_call(text):
    assert (codex._script_action(text), codex._script_seconds(text)) == ("Run pytest -q", (10.0, 1))


def test_an_address_in_a_command_is_no_comment():
    text = 'await tools.exec_command({cmd:"curl https://demo.dev/x"}); await tools.exec_command({cmd:"ls"})'
    assert codex._script_seconds(text) == (20.0, 2)


def test_a_sign_written_in_two_halves_is_whole_again():
    assert codex._script_action('await tools.exec_command({cmd:"echo \\ud83d\\ude00 ok"})') == "Run echo \U0001f600 ok"


# --- which Codex runs, off Windows (the others above are told it) ------------------------------------------

UUID1, UUID2 = "019a1111-2222-7333-8444-555555555555", "019A2222-2222-7333-8444-555555555555"
RUNS = [
    ([["/usr/local/bin/codex", "resume", UUID1]], True, {UUID1}),
    ([["node", "/opt/homebrew/bin/codex", "resume", UUID2]], True, {UUID2.lower()}),
    ([["/opt/codex/codex"], ["bash", "-lc", "ls"]], True, set()),
    ([["vim", "codex.md", UUID1], ["node", "server.js", "--name", "codex", UUID1], ["grep", "codex"]], False, set()),
    ([], False, set())]


@pytest.mark.parametrize("rows, runs, named", RUNS)
@pytest.mark.parametrize("system", ["linux", "darwin"])
def test_the_codexes_running_and_the_sessions_they_name(tmp_path, monkeypatch, system, rows, runs, named):
    proc = tmp_path / "proc"
    for pid, words in enumerate(rows, 100):
        (proc / str(pid)).mkdir(parents=True)
        (proc / str(pid) / "cmdline").write_bytes(b"\0".join(word.encode() for word in words) + b"\0")
    (proc / "self").mkdir(parents=True)
    (proc / "99").mkdir()  # gone while it is looked at
    table = "".join(" ".join(words) + "\n" for words in rows)
    monkeypatch.setattr(codex, "_proc_cache", (-1e9, (False, frozenset())))
    with monkeypatch.context() as there:
        there.setattr(codex.sys, "platform", system)
        there.setattr(codex, "Path", lambda path: proc if path == "/proc" else Path(path))
        there.setattr(codex.subprocess, "run", lambda *_args, **_kw: SimpleNamespace(stdout=table))
        found = codex._live_codex_processes()
    assert found == (runs, frozenset(named))


def test_no_list_of_processes_is_no_codex(monkeypatch):
    def none(*_args, **_kwargs):
        raise FileNotFoundError("ps")

    monkeypatch.setattr(codex, "_proc_cache", (-1e9, (True, frozenset())))
    with monkeypatch.context() as there:
        there.setattr(codex.sys, "platform", "darwin")
        there.setattr(codex.subprocess, "run", none)
        assert codex._live_codex_processes() == (False, frozenset())


def test_a_commit_of_a_codex_session_is_known_by_its_exit_code(home):
    start = [meta(), at(0, "event_msg", {"type": "user_message", "message": "go"})]

    def shell(command: str, output: str) -> datetime | None:
        path = rollout(home, [*start,
                              at(3, "response_item", {"type": "function_call", "name": "shell_command", "call_id": "c1",
                                                      "arguments": json.dumps({"command": command})}),
                              at(9, "response_item", {"type": "function_call_output", "call_id": "c1", "output": output})])
        return codex.read(path).committed

    def ran(code: int, *command: str) -> datetime | None:
        path = rollout(home, [*start, script(1, "await tools.exec_command({})"),
                              item(8, "CommandExecution", command=list(command), exit_code=code, status="completed",
                                   duration={"secs": 2, "nanos": 500_000_000})])
        return codex.read(path).committed

    begun = datetime.fromisoformat("2026-12-02T10:00:03+00:00").astimezone().replace(tzinfo=None)
    assert shell("git commit -m 'Mend'", "Exit code: 0\nWall time: 1 seconds\nOutput:\n[main 1a2b3c4] Mend\n") == begun
    assert shell("git commit -m 'Mend'", "Exit code: 1\nWall time: 1 seconds\nOutput:\nExit code: 0\n") is None  # it only prints one
    assert shell("git commit -m 'Mend'", "Output:\nExit code: 0\n") is None and shell("git status", "Exit code: 0\nOutput:\n") is None
    assert ran(0, "pwsh.exe", "-Command", "git add -A; git commit -m 'Mend'") == begun + timedelta(seconds=2.5)
    assert ran(1, "pwsh.exe", "-Command", "git commit -m 'Mend'") is None and ran(0, "bash", "-lc", "git log") is None


@pytest.mark.parametrize("message, has", [
    ({"type": "user_message", "message": "like this", "images": [], "local_images": ["C:/shots/a.png"]}, True),
    ({"type": "user_message", "message": "like this", "images": ["data:image/png;base64,xx"]}, True),
    ({"type": "item_completed", "item": {"type": "UserMessage", "content": [
        {"type": "text", "text": "like this"}, {"type": "local_image", "path": "C:/shots/a.png"}]}}, True),
    ({"type": "user_message", "message": "like this", "images": None, "local_images": []}, False),
    ({"type": "item_completed", "item": {"type": "UserMessage", "content": [{"type": "text", "text": "like this"}]}}, False)])
def test_whether_your_last_words_to_codex_came_with_a_picture(home, message, has):
    kept = codex.read(rollout(home, [meta(), at(0, "event_msg", {"type": "user_message", "message": "go"}), at(3, "event_msg", message)]))
    assert (kept.last_prompt, kept.prompt_picture) == ("like this", has) and "a.png" not in repr(kept)
    when = datetime.fromisoformat("2026-12-02T10:00:03+00:00").astimezone().replace(tzinfo=None)
    assert (kept.prompt_letters, kept.prompt_at) == (9, when)
    after = at(5, "event_msg", {"type": "user_message", "message": "go on"})
    assert not codex.read(rollout(home, [meta(), at(3, "event_msg", message), after])).prompt_picture
