"""Sessions stopped at a usage limit: told apart from other errors, shown with the time the
limit lifts, and continued with c: now (after signing in with another account) or when the limit lifts;
a closed one in a new tab, an open one with the prompt typed into its own, which is never closed."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from tabmancer import sessions, teamwords, viewmodel
from tabmancer.config import write_json
from tabmancer.launch import CONTINUE_BECAUSE, Mode, continue_prompt, default_mode
from tabmancer.sessions import Status, _from_cache, _limit_resets, _to_cache, read_session

CWD = "C:/work/demo"


def utc(moment: datetime) -> str:
    """A local clock time as a transcript writes it."""
    return moment.astimezone().astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def stopped_at(text: str, error: str = "rate_limit", at: datetime | None = None) -> dict:
    return {"type": "assistant", "cwd": CWD, "timestamp": utc(at or datetime.now()), "error": error,
            "isApiErrorMessage": True, "message": {"content": [{"type": "text", "text": text}]}}


def write(home, sid: str, last: dict) -> None:
    folder = home / "projects" / "C--work-demo"
    folder.mkdir(parents=True, exist_ok=True)
    records = [{"type": "user", "cwd": CWD, "entrypoint": "cli", "message": {"content": f"do {sid}"}},
               last, {"type": "ai-title", "aiTitle": f"Task {sid}"}]
    (folder / f"{sid}.jsonl").write_text("\n".join(json.dumps(r, separators=(",", ":")) for r in records) + "\n",
                                         encoding="utf-8")


def test_the_reset_time_is_read_from_the_reply():
    afternoon = datetime(2026, 10, 20, 14, 30)
    assert _limit_resets(stopped_at("You've hit your session limit · resets 4pm", at=afternoon)) == \
        datetime(2026, 10, 20, 16, 0)
    assert _limit_resets(stopped_at("You've hit your session limit · resets 4:10pm", at=afternoon)) == \
        datetime(2026, 10, 20, 16, 10)
    late = datetime(2026, 10, 20, 23, 30)  # a time already past today is tomorrow's
    assert _limit_resets(stopped_at("You've hit your session limit · resets 2am", at=late)) == \
        datetime(2026, 10, 21, 2, 0)
    weekly = stopped_at("You've hit your weekly limit · resets Oct 6, 6am", at=datetime(2026, 10, 3, 9, 0))
    assert _limit_resets(weekly) == datetime(2026, 10, 6, 6, 0)
    for said in ("Jan 2, 2027, 7pm", "Jan 2, 7pm"):  # in the next year: with the year, as Claude Code says it now, and without
        weekly = stopped_at(f"You've hit your weekly limit · resets {said}", at=datetime(2026, 12, 28, 9, 0))
        assert _limit_resets(weekly) == datetime(2027, 1, 2, 19, 0)
    unknown = stopped_at("Claude AI usage limit reached", at=afternoon)  # an older wording: five hours on
    assert _limit_resets(unknown) == afternoon + timedelta(hours=5)


def test_a_limit_and_a_dropped_connection_are_told_apart_from_other_errors(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    write(tmp_path, "lim", stopped_at("You've hit your session limit · resets 11:59pm"))
    write(tmp_path, "net", stopped_at("API Error: Connection dropped (ECONNRESET)", "server_error"))
    write(tmp_path, "err", stopped_at("API Error: 400 bad request", "invalid_request"))
    found = {sid: read_session(tmp_path / "projects" / "C--work-demo" / f"{sid}.jsonl") for sid in ("lim", "net", "err")}
    assert found["lim"].status is Status.LIMIT and found["lim"].resets > datetime.now()
    assert found["net"].status is Status.DROPPED and found["net"].resets is None
    assert found["err"].status is Status.ERROR
    assert _from_cache(json.loads(json.dumps(_to_cache(found["lim"])))) == found["lim"]  # the cache keeps it


def test_each_reason_continues_with_its_own_words(fake_home):
    assert default_mode(Status.LIMIT) is Mode.AUTO and default_mode(Status.DROPPED) is Mode.AUTO
    assert continue_prompt(Status.LIMIT) == CONTINUE_BECAUSE[Status.LIMIT]
    assert "shut down" not in continue_prompt(Status.LIMIT)
    write_json("config.json", {"continue_prompt": "Go on."})  # a prompt of your own wins
    assert continue_prompt(Status.LIMIT) == "Go on."


def test_a_team_member_at_the_limit_is_at_the_limit_not_idle():
    member = sessions.Session(session_id="api", path=None, exit=sessions.Exit.RUNNING, live_state="resting",
                              resets=datetime.now() + timedelta(hours=2))
    assert viewmodel.state_of(member)[0] == "at the limit" and viewmodel.state_id(member) == "limit"
    assert teamwords.member_status(member)[0] == "at the limit"  # its card in the team view says so too
    member.resets = None  # done for now, nothing stopped it: idle, waiting for its lead
    assert viewmodel.state_of(member)[0] == "idle" and teamwords.member_status(member)[0] == "idle"
    lead = sessions.Session(session_id="lead", path=None, exit=sessions.Exit.RUNNING, live_state="idle",
                            resets=datetime.now() + timedelta(hours=2))
    assert teamwords.member_status(lead)[0] == "at the limit"  # not "waiting", which is red for you


def local(command: str, output: str) -> list[dict]:
    """A command typed in Claude Code itself (/login, /usage), as its transcript keeps it."""
    return [{"type": "user", "cwd": CWD, "isMeta": True, "message": {"content": "<local-command-caveat>…</local-command-caveat>"}},
            {"type": "user", "cwd": CWD, "message": {"content": f"<command-name>/{command}</command-name>"}},
            {"type": "user", "cwd": CWD, "message": {"content": f"<local-command-stdout>{output}</local-command-stdout>"}}]


def write_records(home, sid: str, records: list[dict]) -> None:
    folder = home / "projects" / "C--work-demo"
    folder.mkdir(parents=True, exist_ok=True)
    records = [{"type": "user", "cwd": CWD, "entrypoint": "cli", "message": {"content": f"do {sid}"}}, *records]
    (folder / f"{sid}.jsonl").write_text("\n".join(json.dumps(r, separators=(",", ":")) for r in records) + "\n",
                                         encoding="utf-8")


def test_a_login_after_a_limit_lets_it_go_on_now_and_other_commands_hide_nothing(fake_home):
    limit = stopped_at("You've hit your 5-hour limit · resets 11:59pm")
    write_records(fake_home, "relogged", [limit, *local("login", "Login successful")])
    write_records(fake_home, "looked", [limit, *local("usage", "Current session: 100% used")])
    reply = {"type": "assistant", "cwd": CWD, "message": {"content": [{"type": "text", "text": "Done."}],
                                                         "stop_reason": "end_turn"}}
    write_records(fake_home, "went-on", [limit, {"type": "user", "cwd": CWD, "message": {"content": "go on"}}, reply,
                                         *local("login", "Login successful")])
    folder = fake_home / "projects" / "C--work-demo"
    relogged, looked, went_on = (read_session(folder / f"{sid}.jsonl") for sid in ("relogged", "looked", "went-on"))
    # A /login in it used to be taken for how it ended (done): the limit was gone, and c had nothing to continue.
    assert relogged.status is Status.LIMIT and relogged.signed_in_again
    assert viewmodel.limit_words(relogged) == ("◐ signed in again", "to-continue!")
    assert "c continues it now" in viewmodel.limit_help(relogged) and viewmodel.free_at(relogged) <= datetime.now()
    assert looked.status is Status.LIMIT and not looked.signed_in_again  # still the limit, till it lifts
    assert viewmodel.free_at(looked) == looked.resets
    assert went_on.status is Status.DONE and not went_on.signed_in_again  # gone on past it before the login
    cached = _from_cache(_to_cache(relogged))
    assert cached.signed_in_again and cached.status is Status.LIMIT
