"""The inbox's notes read off the sessions (Session.for_you, inbox.take): made-up transcripts of Claude Code, and records in
the shape of Antigravity's and Codex's (neither was tried live)."""

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from tabmancer import agy, asks, codex, inbox, launch, teams
from tabmancer import sessions as S
from tabmancer.launch import Launch, Mode
from tabmancer.sessions import Exit, Session

NOW = time.time()
ASK = "All green. Shall I open a pull request?"
LEFT = "[inbox needs] Which colour for the cart?"


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    monkeypatch.setattr(inbox, "_done", set())
    began(NOW - 3600)


def began(at):
    inbox.folder().mkdir(parents=True, exist_ok=True)
    (inbox.folder() / inbox.SINCE).write_text(str(at), encoding="utf-8")


def stamp(at):
    return datetime.fromtimestamp(at, timezone.utc).isoformat().replace("+00:00", "Z")


def you(words, at, **more):
    return {"type": "user", "uuid": f"u{at}", "timestamp": stamp(at), "message": {"role": "user", "content": words}} | more


def reply(words, at, uuid="", tool=False, **more):
    blocks = [{"type": "text", "text": words}] * bool(words) + [{"type": "tool_use", "id": f"t{at}", "name": "Read", "input": {}}] * tool
    return {"type": "assistant", "uuid": uuid or f"r{at}", "timestamp": stamp(at), "message": {
        "role": "assistant", "content": blocks, "stop_reason": "tool_use" if tool else "end_turn"}} | more


def result(at):
    return you([{"type": "tool_result", "tool_use_id": f"t{at}", "content": "ok"}], at)


def claude(tmp_path, *records, sid="s1", exit=Exit.RUNNING):
    path = tmp_path / "claude" / "projects" / "-demo-shop" / f"{sid}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps({"cwd": "/demo/shop", "entrypoint": "cli"} | r, separators=(",", ":")) + "\n" for r in records), encoding="utf-8")
    session = S.read_session(path)
    session.exit = exit
    return session


def whose(session, ends_for_you=True):
    return "cart", "", ends_for_you


def take(*sessions, whose=whose):
    inbox.take(sessions, whose)
    return [(n.words, n.kind, n.left, n.away) for n in inbox.notes()]


ASKED = ("Shall I open a pull request?", "needs", False, False)


def test_what_a_turn_ends_with(tmp_path):
    session = claude(tmp_path, you("go", NOW - 60), reply(ASK, NOW - 50))
    assert take(session) == [ASKED] == take(session)
    note = inbox.notes()[0]
    assert (note.session_id, note.who, note.cli, note.cwd) == ("s1", "cart", "claude", "/demo/shop") and abs(note.at - (NOW - 50)) < 1
    inbox.put_away([note.id])
    inbox._done.clear()  # the next start
    assert take(session) == [(*ASKED[:3], True)]


def test_a_later_prompt_of_yours_deals_with_what_was_read_not_with_what_was_left(tmp_path):
    first = [you("go", NOW - 60), reply(f"{LEFT}\n\nOn it.", NOW - 55, tool=True), result(NOW - 55), reply(ASK, NOW - 50)]
    assert take(claude(tmp_path, *first)) == [ASKED, ("Which colour for the cart?", "needs", True, False)]
    assert take(claude(tmp_path, *first, you("yes", NOW - 40))) == [(*ASKED[:3], True), ("Which colour for the cart?", "needs", True, False)]


def test_a_note_left_while_it_works_comes_at_once(tmp_path):
    session = claude(tmp_path, you("go", NOW - 60), reply(LEFT, NOW - 55, tool=True))
    assert take(session, whose=lambda s: ("api", "shop", False)) == [("Which colour for the cart?", "needs", True, False)]
    assert inbox.notes()[0].team == "shop"


@pytest.mark.parametrize("records", [
    [reply(ASK, NOW - 50, tool=True)],  # at work still
    [reply(ASK, NOW - 50), you("[Request interrupted by user]", NOW - 45)],
    [reply(ASK, NOW - 50, isApiErrorMessage=True)],
    [reply(ASK, NOW - 50, isSidechain=True)],  # a helper's
    [reply(ASK, NOW - 50, tool=True), result(NOW - 50), reply("", NOW - 45, tool=True), result(NOW - 45), reply("Done, it is in.", NOW - 40)],
    [reply(ASK, NOW - 5000)],  # from before there was an inbox
])
def test_no_note(tmp_path, records):
    assert take(claude(tmp_path, you("go", NOW - 6000), *records)) == []


def test_not_of_a_closed_one_nor_of_one_whose_turn_ends_for_its_lead(tmp_path):
    records = [you("go", NOW - 60), reply(ASK, NOW - 50)]
    assert take(claude(tmp_path, *records, exit=Exit.CLEAN)) == []
    inbox._done.clear()
    assert take(claude(tmp_path, *records), whose=lambda s: ("api", "shop", False)) == []


def test_nothing_older_than_two_weeks_and_nothing_at_the_first_start(tmp_path):
    began(0)
    assert take(claude(tmp_path, you("go", 1), reply(ASK, NOW - inbox.KEEP - 60))) == []
    (inbox.folder() / inbox.SINCE).unlink()
    session = claude(tmp_path, you("go", NOW - 60), reply(f"{LEFT}\n\n{ASK}", NOW - 50))
    assert take(session) == []
    inbox._done.clear()
    assert take(session) == [] and float((inbox.folder() / inbox.SINCE).read_text(encoding="utf-8")) >= NOW


def test_a_session_has_one_open_ask_the_newest(tmp_path):
    """A lead that its team wakes ends each turn with what it still waits for."""
    turns = [you("go", NOW - 90), reply(ASK, NOW - 80)]
    take(claude(tmp_path, *turns))
    inbox.mark_read([inbox.notes()[0].id])
    woken = {"origin": {"kind": "peer"}, "isMeta": True}
    turns += [you("From api: done", NOW - 70, **woken), reply("Api is through. Shall I open a pull request?", NOW - 60)]
    assert take(claude(tmp_path, *turns)) == [ASKED] and inbox.notes()[0].read  # the same words: nothing new
    turns += [you("From ui: done", NOW - 50, **woken), reply("Ui too. Which of the two names do you want?", NOW - 40)]
    assert take(claude(tmp_path, *turns)) == [("Which of the two names do you want?", "needs", False, False), (*ASKED[:3], True)]


def test_a_fork_has_the_same_replies(tmp_path):
    records = [you("go", NOW - 60), reply(ASK, NOW - 50)]
    assert len(take(claude(tmp_path, *records), claude(tmp_path, *records, sid="s2"))) == 1


def test_the_taking_is_no_look_of_yours(tmp_path):
    inbox.notes()
    shown = inbox._shown
    records = [you("go", NOW - 60), reply(ASK, NOW - 50)]
    inbox.take([claude(tmp_path, *records)], whose)
    inbox.take([claude(tmp_path, *records, you("yes", NOW - 40))], whose)
    assert inbox._shown is shown and inbox.notes()[0].away


def test_it_is_kept_with_the_session(tmp_path):
    session = claude(tmp_path, you("go", NOW - 60), reply(ASK, NOW - 50))
    assert S._from_cache(json.loads(json.dumps(S._to_cache(session)))).for_you == session.for_you != []


def test_a_failure_is_tried_again(tmp_path, monkeypatch):
    session = claude(tmp_path, you("go", NOW - 60), reply(ASK, NOW - 50))
    with monkeypatch.context() as full:
        full.setattr(inbox.config, "write_json", lambda *a, **k: (_ for _ in ()).throw(OSError("the disk is full")))
        with pytest.raises(OSError):
            take(session)
    assert take(session) == [ASKED]


# --- the other CLIs, by made-up records ---------------------------------------------------------------------------

def test_agy(tmp_path):
    path = tmp_path / "transcript.jsonl"
    call = [{"name": "view_file", "args": {}}]
    rows = [("USER_INPUT", "go", 60, {"source": "USER_EXPLICIT"}), ("PLANNER_RESPONSE", f"{LEFT}\n\nOn it.", 55, {"tool_calls": call}),
            ("VIEW_FILE", "ok", 54, {}), ("PLANNER_RESPONSE", ASK, 50, {})]
    path.write_text("".join(json.dumps({"type": kind, "status": "DONE", "content": words, "created_at": stamp(NOW - ago)} | more) + "\n"
                            for kind, words, ago, more in rows), encoding="utf-8")
    session = Session("a1", path, cli="agy", exit=Exit.RUNNING, for_you=agy._for_you("a1", agy._read_transcript(path)))
    assert take(session) == [ASKED, ("Which colour for the cart?", "needs", True, False)]
    assert all(row[0].startswith("a1:") for row in session.for_you)
    path.write_text("".join(path.read_text(encoding="utf-8").splitlines(keepends=True)[:2]), encoding="utf-8")
    meta = agy._read_transcript(path)
    assert (meta["last_reply"], meta["closing"]) == ("On it.", "On it.")


def test_codex(tmp_path):
    path = tmp_path / "codex" / "sessions" / "2026" / "12" / "28" / "rollout-2026-12-28T10-00-00-c1.jsonl"
    path.parent.mkdir(parents=True)
    rows = [("session_meta", {"id": "c1", "cwd": "/demo/shop", "originator": "codex-tui"}, 61), ("event_msg", {"type": "user_message", "message": "go"}, 60),
            ("event_msg", {"type": "agent_message", "message": LEFT}, 55), ("event_msg", {"type": "agent_message", "message": ASK}, 50),
            ("event_msg", {"type": "task_complete", "last_agent_message": ASK}, 49)]
    path.write_text("".join(json.dumps({"timestamp": stamp(NOW - ago), "type": kind, "payload": what}) + "\n" for kind, what, ago in rows), encoding="utf-8")
    session = codex.read(path)
    assert (session.last_reply, session.closing) == (ASK, "Shall I open a pull request?")
    session.exit = Exit.RUNNING
    assert take(session) == [ASKED, ("Which colour for the cart?", "needs", True, False)]


# --- how a session is told ----------------------------------------------------------------------------------------

def test_a_session_you_open_is_told_and_one_with_its_own_words_is_left_as_it_is():
    def given(*options, **more):
        return launch._answerable(Launch(**{"title": "t", "cwd": "", "mode": Mode.NEW, "session_id": "", "options": options} | more)).options

    assert given()[-2:] == ("--append-system-prompt-file", str(inbox.told_file()))
    assert inbox.told_file().read_text(encoding="utf-8") == asks.TOLD
    for others in (given("--append-system-prompt", "mine"), given(cli="agy"), given(mode=Mode.ATTACH)):
        assert str(inbox.told_file()) not in others


@pytest.mark.parametrize("cli", ["claude", "agy"])
def test_a_member_has_it_in_its_role(tmp_path, cli):
    members = [teams.Member("lead", lead=True), teams.Member("api", "endpoints", cli=cli)]
    team = teams.Team("shop", str(tmp_path), "Sell more.", members)
    lead, api = (teams.role(team, member) for member in members)
    assert lead.count(asks.TOLD) == 1 and api.count("goes to shop-lead, who asks them") == 1 and asks.TOLD not in api
    peers = teams.Team("duo", str(tmp_path), "Sell more.", [teams.Member("one", cli=cli), teams.Member("two", cli=cli)])
    assert all(teams.role(peers, member).count(asks.TOLD) == 1 for member in peers.members)


def test_whose_turns_end_for_you(monkeypatch):
    from tabmancer import store

    lone, back, lead, api, peer, sdk = (Session(sid, None, entrypoint=e) for sid, e in (
        ("lone", "cli"), ("back", "cli"), ("lead", "cli"), ("api", "cli"), ("peer", "cli"), ("sdk", "sdk-cli")))
    back.status = S.Status.BACKGROUND
    led = SimpleNamespace(name="shop", lead=SimpleNamespace(name="lead"))
    dash = store.DashboardStore()
    dash.sessions = {s.session_id: s for s in (lone, back, lead, api, peer, sdk)}
    dash.team_states = {"shop": SimpleNamespace(team=led, sessions={"lead": lead, "api": api, "gone": None}),
                        "duo": SimpleNamespace(team=SimpleNamespace(name="duo", lead=None), sessions={"peer": peer})}
    told = {}
    monkeypatch.setattr(inbox, "take", lambda sessions, whose, states: told.update({s.session_id: whose(s) for s in sessions}))
    dash.take_notes()
    assert told.pop("sdk") is None
    assert {sid for sid, (_, _, for_you) in told.items() if for_you} == {"lone", "lead", "peer"}
    assert told["api"][:2] == ("api", "shop") and told["lone"][1] == ""


def used(tmp_path, *prompts, ago=60, sid="s1"):
    """A closed session last used so long ago, with what its system prompts were (Claude Code keeps them so)."""
    kept = [{"type": "attachment", "attachment": {"type": "prompt_snapshot", "systemPrompt": ["You are Claude Code.", words]}} for words in prompts]
    session = claude(tmp_path, *kept, you(f"about {asks.TOLD}", NOW - 7200), reply("Done.", NOW - 7100), sid=sid, exit=Exit.CLEAN)
    session.cwd = str(tmp_path)
    os.utime(session.path, (time.time() - ago,) * 2)
    return session


COLD = inbox.CACHE_WARM + 60


@pytest.mark.parametrize(("prompts", "ago", "told"), [
    ((), 60, False), (("Be brief.",), 60, False), ((asks.TOLD,), 60, True), ((f"Your role. {asks.TOLD}",), 60, True),
    ((asks.TOLD, "Be brief."), 60, False),  # opened by hand since, without
    ((), COLD, True), (("Be brief.",), COLD, True),
])
@pytest.mark.parametrize("mode", [Mode.RESUME, Mode.AUTO, Mode.FORK])
def test_opening_a_session_again_never_costs_it_its_warm_cache(tmp_path, prompts, ago, told, mode):
    session = used(tmp_path, *prompts, ago=ago)
    given = launch._answerable(Launch("t", session.cwd, mode, session.session_id)).options
    assert ("--append-system-prompt-file" in given) is told and "--settings" in given


@pytest.mark.parametrize("ago", [60, COLD])
def test_one_told_in_the_former_words_hears_them_again_while_its_cache_is_warm(tmp_path, ago):
    """He opens whole teams again within the hour: other words would have all they said written into the cache anew."""
    session = used(tmp_path, f"Your role. {asks.TOLD_BEFORE}", ago=ago)
    lead, api = teams.Member("lead", lead=True), teams.Member("api", "endpoints")
    team = teams.Team("shop", str(tmp_path), "Sell more.", [lead, api])

    def given(launched):
        return Path(launched.options[launched.options.index("--append-system-prompt-file") + 1]).read_text(encoding="utf-8")

    alone = given(launch._answerable(Launch("t", session.cwd, Mode.RESUME, session.session_id)))
    member = given(teams.launch(team, api, resume=session))
    warm = ago == 60
    assert alone == (asks.TOLD_BEFORE if warm else asks.TOLD)
    assert member == teams.role(team, api, asks.TOLD_BEFORE if warm else None)
    assert inbox.told_file().read_text(encoding="utf-8") == asks.TOLD  # a new one opened at the same time has the new ones


@pytest.mark.parametrize(("prompts", "ago", "told"), [(("Your role.",), 60, False), ((f"Your role. {asks.TOLD}",), 60, True), (("Your role.",), COLD, True)])
def test_nor_a_member_whose_role_would_change(tmp_path, monkeypatch, prompts, ago, told):
    session = used(tmp_path, *prompts, ago=ago)
    lead, api = teams.Member("lead", lead=True), teams.Member("api", "endpoints")
    team = teams.Team("shop", str(tmp_path), "Sell more.", [lead, api])

    def role_given(launched):
        return Path(launched.options[launched.options.index("--append-system-prompt-file") + 1]).read_text(encoding="utf-8")

    said = role_given(teams.launch(team, api, resume=session))
    words = teams.note_words(team, api)
    assert (words in said) is told and said == teams.role(team, api, None if told else "")
    monkeypatch.setattr(teams, "member_of", lambda *a: (team, api))
    listed = teams.as_member(session, Launch("t", session.cwd, Mode.RESUME, session.session_id), {})
    assert role_given(launch._answerable(listed)) == said  # from the list, and not told a second way
    assert words in role_given(teams.launch(team, api))  # a fresh one is


def test_a_transcript_that_cannot_be_read_tells_nothing(tmp_path, monkeypatch):
    session = used(tmp_path, asks.TOLD)
    assert inbox.may_tell(session.session_id)
    monkeypatch.setattr(S, "_rfind_record", lambda *a: (_ for _ in ()).throw(OSError("held")))
    assert not inbox.may_tell(session.session_id)
    assert inbox.may_tell("") and inbox.may_tell("nobody")


def test_what_it_left_while_it_worked_is_not_noted_once_more_at_the_end(tmp_path):
    turns = [you("go", NOW - 90), reply("[inbox needs] Which city is the office in?", NOW - 80, tool=True), result(NOW - 80),
             reply("It runs. I don't have the city of your office.", NOW - 70)]
    left = ("Which city is the office in?", "needs", True, False)
    assert take(claude(tmp_path, *turns)) == [left]
    turns += [you("later, go on", NOW - 60), reply("Done. I still don't have the city of your office.", NOW - 50)]
    assert take(claude(tmp_path, *turns)) == [("I still don't have the city of your office.", "needs", False, False), left]


def test_a_note_is_no_part_of_the_reply_shown_elsewhere(tmp_path):
    session = claude(tmp_path, you("go", NOW - 60), reply(f"The cart is in.\n\n{LEFT}", NOW - 50))
    assert (session.last_reply, session.closing) == ("The cart is in.", "The cart is in.") and len(session.for_you) == 1
    path = tmp_path / "codex" / "sessions" / "2026" / "12" / "28" / "rollout-2026-12-28T10-00-00-c2.jsonl"
    path.parent.mkdir(parents=True)
    rows = [("session_meta", {"id": "c2", "cwd": "/demo/shop", "originator": "codex-tui"}), ("event_msg", {"type": "user_message", "message": "go"}),
            ("event_msg", {"type": "agent_message", "message": f"The cart is in.\n\n{LEFT}"}), ("event_msg", {"type": "task_complete", "last_agent_message": f"The cart is in.\n\n{LEFT}"})]
    path.write_text("".join(json.dumps({"timestamp": stamp(NOW - 9 + n), "type": kind, "payload": what}) + "\n" for n, (kind, what) in enumerate(rows)), encoding="utf-8")
    found = codex.read(path)
    assert (found.last_reply, found.closing) == ("The cart is in.", "The cart is in.") and len(found.for_you) == 1


@pytest.mark.parametrize("first, then", [
    ("I need the contract text for the start page.", "I need the content text for the start page."),
    ("Which internal address should the mail server use?", "Which international address should the mail server use?"),
    ("Shall the price be shown with tax?", "Shall the price be shown without tax?"),
    ("The key for the shop is missing. Where is the test one?", "The key for the shop is missing. Where is the live one?"),
])
def test_two_needs_much_alike_both_stand(tmp_path, first, then):
    """Told once more in other words, or another need: nothing says which surely, and a lost need is worse than two notes."""
    turns = [you("go", NOW - 90), reply(f"[inbox needs] {first}", NOW - 80, tool=True), result(NOW - 80), reply(f"[inbox needs] {then}", NOW - 70)]
    assert take(claude(tmp_path, *turns)) == [(then, "needs", True, False), (first, "needs", True, False)]
    turns += [reply(f"[inbox needs] {then}", NOW - 60)]
    assert len(take(claude(tmp_path, *turns))) == 2  # the same words are one


def test_what_you_put_away_holds_nothing_back(tmp_path):
    turns = [you("go", NOW - 90), reply("[inbox needs] Which city is the office in?", NOW - 80, tool=True), result(NOW - 80)]
    take(claude(tmp_path, *turns))
    inbox.put_away([inbox.notes()[0].id])
    assert take(claude(tmp_path, *turns, reply("It runs. I don't have the city of your office.", NOW - 70)))[0][3] is False
