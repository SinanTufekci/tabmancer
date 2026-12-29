"""The space's messages past the plain ones (test_cross_team_messages): sessions called something else, Codex
members, who talked across teams, and mail not read yet."""

from __future__ import annotations

import importlib
import json
import os
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tabmancer import sessions as S
from tabmancer import teambus, teams
from tabmancer.desktop import spacemessages as SM
from tabmancer.desktop.graphspace import Member

T0 = datetime(2026, 1, 5, 10, 0)


def msg(sender: str, receiver: str, text: str = "hi", minutes: float = 0, delivered: bool = True) -> teams.Message:
    return teams.Message(T0 + timedelta(minutes=minutes), sender, receiver, text, delivered=delivered)


def world(shop=(), blog=(), titles=None, prompts=None):
    """Two teams and a lone session, 'notes'; titles: a session called something else than its member."""
    titles, prompts = titles or {}, prompts or {}
    names = {"shop": ["lead", "api"], "blog": ["lead", "post"]}
    members, sessions, states = [], {}, {}
    for (team, people), said in zip(names.items(), (shop, blog), strict=True):
        own = {}
        for name in people:
            sid = f"{team}-{name}-id"
            own[name] = sessions[sid] = SimpleNamespace(title=titles.get(sid, f"{team}-{name}"),
                                                        last_prompt=prompts.get(sid, ""))
            members.append(Member(team, name, name == "lead", session=sid,
                                  cli="codex" if name == "post" else "claude"))
        states[team] = SimpleNamespace(said=list(said), sessions=own, team=SimpleNamespace(
            members=[SimpleNamespace(name=n) for n in people]))
    sessions["n"] = SimpleNamespace(title="notes", last_prompt=prompts.get("n", ""))
    members.append(Member("", "notes", session="n"))
    return SimpleNamespace(team_states=states, sessions=sessions), members


def test_a_member_made_from_an_open_session_is_known_by_its_sessions_name():
    seen, titles = SM.Messages(), {"shop-api-id": "fix the cart"}
    assert seen.new(*world(titles=titles)) == []
    said = [msg("fix the cart", "lead")]  # in the team's own list, by the session's name
    assert seen.new(*world(shop=said, titles=titles)) == [("shop/api", "shop/lead")]
    said.append(msg("fix the cart", "blog-lead", "ours", 1))
    blog = [msg("fix the cart", "lead", "ours", 1)]
    assert seen.new(*world(shop=said, blog=blog, titles=titles)) == [("shop/api", "blog/lead")]


def test_a_star_is_everyone_and_a_new_dot_gets_no_old_messages():
    seen = SM.Messages()
    seen.new(*world())
    snap, members = world(shop=[msg("lead", "*"), msg("lead", "blog-post", "later", 1)])
    without = [m for m in members if m.key != "blog/post"]
    assert seen.new(snap, without) == [("shop/lead", "shop/api")]
    assert seen.new(snap, members) == []  # blog/post opens: what was said before does not fly to it


def test_a_message_a_known_team_sends_flies_though_the_other_team_is_seen_first_now():
    seen = SM.Messages()
    snap, members = world()
    del snap.team_states["blog"]
    seen.new(snap, members)
    assert seen.new(*world(shop=[msg("api", "blog-lead")], blog=[msg("shop-api", "lead"), msg("post", "lead")])) == [
        ("shop/api", "blog/lead")]


def test_two_lone_sessions_of_one_name_get_neither_ones_messages():
    seen = SM.Messages()
    seen.new(*world())
    snap, members = world(shop=[msg("notes", "api")])
    snap.sessions["n2"] = SimpleNamespace(title="notes", last_prompt="")
    assert seen.new(snap, [*members, Member("", "notes", session="n2")]) == []


def test_open_lone_session_beats_closed_one_of_same_name_and_broadcasts_are_per_team():
    # Open lone session 'notes' (/n) wins over a closed lone session (/n2) with the same title.
    seen = SM.Messages()
    snap0, members0 = world()
    snap0.sessions["n2"] = SimpleNamespace(title="notes", last_prompt="")
    all_members = [*members0, Member("", "notes", session="n2", live=False)]
    assert seen.new(snap0, all_members) == []
    snap1, _ = world(shop=[msg("api", "notes", "to live", 1)])
    snap1.sessions["n2"] = SimpleNamespace(title="notes", last_prompt="")
    assert seen.new(snap1, all_members) == [("shop/api", "/n")]

    # Identical broadcast from the same sender ('you') to 'all' in two different teams flies in both teams.
    snap2, _ = world(
        shop=[msg("api", "notes", "to live", 1), msg("you", "all", "sync", 2)],
        blog=[msg("you", "all", "sync", 2)],
    )
    snap2.sessions["n2"] = SimpleNamespace(title="notes", last_prompt="")
    emitted = seen.new(snap2, all_members)
    assert ("you", "shop/lead") in emitted and ("you", "shop/api") in emitted
    assert ("you", "blog/lead") in emitted and ("you", "blog/post") in emitted

    # Same-length said list whose last message changed is not skipped by the short-key cache.
    seen2 = SM.Messages()
    s0, m0 = world(shop=[msg("lead", "api", "first", 0)])
    assert seen2.new(s0, m0) == []
    s1, m1 = world(shop=[msg("lead", "api", "replaced", 1)])
    assert seen2.new(s1, m1) == [("shop/lead", "shop/api")]


def test_your_prompt_to_a_codex_member_flies_but_not_its_teams_mail():
    seen = SM.Messages()
    seen.new(*world(prompts={"blog-post-id": "start"}))
    mail = "Messages from your team (tabmancer team bus):\n[10:00:00 from lead]: hi"
    assert seen.new(*world(prompts={"blog-post-id": mail})) == []
    assert seen.new(*world(prompts={"blog-post-id": "and the tests"})) == [(SM.YOU, "blog/post")]
    assert seen.new(*world(prompts={"shop-api-id": "a Claude member's are in its team's list"})) == []


def test_who_talked_across_teams():
    shop = [msg("lead", "api"), msg("api", "blog-lead", "a", 1), msg("you", "api"), msg("notes", "lead", "c", 3)]
    blog = [msg("shop-api", "lead", "a", 1), msg("lead", "shop-api", "b", 2)]
    wires = SM.cross_wires(*world(shop=shop, blog=blog))
    at = (T0 + timedelta(minutes=2)).timestamp()
    assert wires == {("blog/lead", "shop/api"): SM.Wire("cross", 2, at, "blog/lead"),
                     ("/n", "shop/lead"): SM.Wire("cross", 1, at + 60, "/n")}


def test_mail_waits_until_it_is_read():
    now = T0.timestamp() + 600
    shop = [msg("lead", "api", "a", delivered=False), msg("lead", "api", "b"), msg("lead", "all", "c", delivered=False),
            msg("lead", "notes", "d", delivered=False), msg("lead", "blog-lead", "e", delivered=False)]
    assert SM.waiting_mail(*world(shop=shop), now=now) == {"shop/api": 1, "blog/lead": 1}
    assert SM.waiting_mail(*world(shop=shop, blog=[msg("shop-lead", "lead", "e")]), now=now) == {"shop/api": 1}
    assert SM.waiting_mail(*world(shop=shop), now=now + SM.WAITING_MOST) == {}


def test_words_typed_again_in_the_next_session_of_a_member_fly():
    seen = SM.Messages()
    typed = [msg(teams.YOU, "api", "continue", i) for i in range(3)]
    seen.new(*world(shop=typed))
    assert seen.new(*world(shop=[])) == []  # it goes on in a new session: its old one's words are not listed
    for n in (1, 2):
        again = [msg(teams.YOU, "api", "continue", 10 + i) for i in range(n)]
        assert seen.new(*world(shop=again)) == [(SM.YOU, "shop/api")]


def test_messages_back_after_a_moment_do_not_fly_again_but_the_new_one_with_them_does():
    seen, old = SM.Messages(), [msg("lead", "api", "go", i) for i in range(3)]
    seen.new(*world(shop=old))
    seen.new(*world(shop=[]))
    assert seen.new(*world(shop=[*old, msg("lead", "api", "go", 9)])) == [("shop/lead", "shop/api")]


def test_a_message_read_after_its_sender_went_on_in_a_new_session_flew_already():
    seen = SM.Messages()
    seen.new(*world())
    assert seen.new(*world(shop=[msg("api", "lead", "done", 1, delivered=False)])) == [("shop/api", "shop/lead")]
    seen.new(*world(shop=[]))  # sent by the session it left, so listed again only once it is read
    assert seen.new(*world(shop=[msg("api", "lead", "done", 5)])) == []
    assert seen.new(*world(shop=[msg("api", "lead", "done", 5), msg("api", "lead", "done", 6)])) == [
        ("shop/api", "shop/lead")]


def test_a_lone_session_that_joins_a_team_brings_no_old_messages():
    old = [msg("fix the cart", "lead", f"old {i}", i) for i in range(4)]
    seen = SM.Messages()
    snap, members = world(blog=old)
    snap.sessions["n"].title = "fix the cart"
    snap.team_states["shop"].sessions.pop("api")
    snap.team_states["shop"].team.members = [SimpleNamespace(name="lead")]
    assert seen.new(snap, [m for m in members if m.key != "shop/api"]) == []
    titles = {"shop-api-id": "fix the cart"}
    snap, members = world(shop=[msg(teams.YOU, "api", "long ago")], blog=[*old, msg("post", "lead", "new", 9)], titles=titles)
    snap.sessions["shop-api-id"].session_id = "n"  # its own talk comes into the team's list with it
    now = T0.timestamp() + 600
    assert seen.new(snap, [m for m in members if m.team], now) == [("blog/post", "blog/lead")]


def test_a_members_first_words_in_its_new_session_fly():
    seen = SM.Messages()
    snap, members = world()
    snap.sessions["shop-api-id"].session_id = "one"
    seen.new(snap, members)
    snap, members = world(shop=[msg(teams.YOU, "api", "go on from the note", 9)])
    snap.sessions["shop-api-id"].session_id = "two"
    assert seen.new(snap, members, T0.timestamp() + 9 * 60 + 3) == [(SM.YOU, "shop/api")]


@pytest.mark.parametrize("namesake", ["n", "shop-api-id"])
@pytest.mark.parametrize("called", ["post", "blog-post"])
def test_a_message_for_a_member_without_a_dot_goes_to_no_namesake(namesake, called):
    seen = SM.Messages()

    def look(**said):
        snap, members = world(titles={namesake: called}, **said)
        if namesake == "n":
            snap.sessions["n"].title = called
        return snap, [m for m in members if m.key != "blog/post"]
    seen.new(*look())
    snap, members = look(blog=[msg("lead", "post", "for the member")])
    assert seen.new(snap, members) == [] and SM.cross_wires(snap, members) == {}
    if namesake == "n":
        assert seen.new(*look(shop=[msg("lead", "blog-post", "for the member too", 1)])) == []


def test_mail_an_earlier_session_had_does_not_wait_but_a_resumed_ones_and_the_bus_do(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_BUS_DIR", str(tmp_path / "bus"))
    team = teams.new_team("shop", str(tmp_path), "Build it", teams.parse_members("api: endpoints"))
    start = datetime.now(timezone.utc) - timedelta(minutes=60)

    def record(minutes: float, **more) -> dict:
        at = (start + timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")
        return {"timestamp": at, "cwd": str(tmp_path), **more}

    def typed(minutes: float, text: str) -> dict:
        return record(minutes, type="user", message={"role": "user", "content": text})

    def waiting(lead: list[dict], api: list[dict], sid: str) -> dict[str, int]:
        found, members = {}, []
        for name, session_id, records in (("lead", "l1", lead), ("api", sid, api)):
            log = tmp_path / f"{session_id}.jsonl"
            log.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records), encoding="utf-8")
            found[name] = S.read_session(log)
            members.append(Member("shop", name, name == "lead", session=session_id))
        state = SimpleNamespace(team=team, sessions=found, said=teams.conversation(team, found, {}))
        return SM.waiting_mail(SimpleNamespace(team_states={"shop": state}, sessions={}), members)

    lead = [typed(0, "build it"), record(20, type="assistant", message={"role": "assistant", "content": [
        {"type": "tool_use", "id": "t1", "name": "SendMessage", "input": {"to": "shop-api", "message": "one"}}]})]
    first = [typed(1, "you are api")]
    assert waiting(lead, first, "a1") == {"shop/api": 1}
    assert waiting(lead, [*first, typed(40, "go on")], "a1") == {"shop/api": 1}  # closed and resumed: the same one
    assert waiting(lead, [typed(40, "go on from the note")], "a2") == {}  # after a handover or /clear
    teambus.send("shop", "lead", "api", "two")
    assert waiting(lead, [typed(61, "go on from the note")], "a3") == {"shop/api": 1}


def test_each_new_message_says_what_it_is_and_how_long():
    now = (T0 + timedelta(minutes=9)).timestamp()
    seen, asked = SM.Messages(), msg("lead", "api", "Which port is free?")
    assert seen.said(*world(shop=[asked]), now) == []  # said before the first look
    told = [asked, msg("api", "lead", "8080, since this morning.", 1), msg("api", "lead", "All fixed and green.", 2), msg("lead", "all", "x " * 2000, 3)]
    out = seen.said(*world(shop=told), now)
    assert [(s.a, s.b, s.kind) for s in out] == [("shop/api", "shop/lead", "answer"), ("shop/api", "shop/lead", "done"), ("shop/lead", "shop/api", "all")]
    assert out[0].weight == 0 and out[2].weight == 1 and (out[2].many, out[2].nth) == (1, 0)
    seen.said(*world(shop=told, prompts={"blog-post-id": "go"}), now)
    (mine,) = seen.said(*world(shop=told, prompts={"blog-post-id": "go on"}), now)
    assert (mine.a, mine.b, mine.kind) == (SM.YOU, "blog/post", "own")


def test_done_is_kept_when_its_work_is_in_git_and_an_answer_fits_a_question():
    """By the commit its session made just before, or the one its words name."""
    now = (T0 + timedelta(minutes=9)).timestamp()

    def last(*said, commit=None):
        seen = SM.Messages()
        seen.said(*world(), now)
        snap, members = world(shop=said)
        snap.sessions["shop-api-id"].committed = commit
        return seen.said(snap, members, now)[-1]

    done = msg("api", "lead", "The cart is done.", 5)
    assert last(done).kind == "done" and not last(done).kept
    assert last(done, commit=T0 + timedelta(minutes=4)).kept
    assert not last(done, commit=T0 - timedelta(minutes=30)).kept and not last(done, commit=T0 + timedelta(minutes=6)).kept
    assert last(msg("api", "lead", "The cart is done, commit 1a2b3c4.", 5)).kept
    fits = last(msg("lead", "api", "Which port is free?", 4), msg("api", "lead", "8080", 5))
    assert (fits.kind, fits.fits) == ("answer", True)
    assert not last(msg("api", "lead", "Yes, as you say.", 5)).fits


def test_an_answer_said_to_all_is_one_to_who_asked():
    """Its snail stayed, and said 'no answer yet'."""
    now, seen = (T0 + timedelta(minutes=9)).timestamp(), SM.Messages()
    seen.said(*world(), now)
    told = [msg("lead", "api", "Which port is free?", 1)]
    seen.said(*world(shop=told), now)
    assert set(SM.open_questions(seen)) == {("shop/lead", "shop/api")}
    told.append(msg("api", "all", "Port 8080 is free.", 2))
    seen.said(*world(shop=told), now)
    assert not SM.open_questions(seen)


def test_the_same_words_fly_again_after_the_first_were_read_and_went():
    """Read without another word coming, that was not noticed: the next like it was taken for the one still to be read."""
    now, seen, flies = (T0 + timedelta(minutes=9)).timestamp(), SM.Messages(), [("shop/lead", "shop/api")]
    seen.new(*world(), now)
    assert seen.new(*world(shop=[msg("lead", "api", "go on", 1, delivered=False)]), now) == flies
    assert seen.new(*world(shop=[msg("lead", "api", "go on", 1)]), now) == []
    assert seen.new(*world(), now) == []  # its sender goes on in a new session
    assert seen.new(*world(shop=[msg("lead", "api", "go on", 5)]), now) == flies


def test_yours_are_known_for_thanks_or_one_word_to_several():
    messages = SM.Messages()
    messages.said(*world(prompts={"n": "go"}))
    shop = [msg(teams.YOU, "lead", "Thank you!", 1), msg(teams.YOU, "all", "Stop here", 2)]
    said = messages.said(*world(shop=shop, prompts={"n": "Teşekkürler"}))
    assert {s.kind for s in said} == {"own"} and [(s.b, s.own, s.many, s.nth) for s in said] == [
        ("shop/lead", "thanks", 1, 0), ("shop/api", "many", 2, 0), ("shop/lead", "many", 2, 1), ("/n", "thanks", 1, 0)]
    said = messages.said(*world(shop=[*shop, msg(teams.YOU, "api", "Run the tests", 3)], blog=[msg(teams.YOU, "post", "Run the tests", 3)],
                                prompts={"n": "Run the tests"}))
    assert sorted((s.b, s.own, s.many, s.nth) for s in said) == [("/n", "many", 3, 2), ("blog/post", "many", 3, 1), ("shop/api", "many", 3, 0)]


def test_when_you_last_wrote_to_each_is_known_from_the_first_look():
    messages = SM.Messages()
    snap, members = world(shop=[msg(teams.YOU, "api", "Go", 1), msg("lead", "api", "And this", 9)], prompts={"n": "go"})
    snap.sessions["n"].prompt_at = datetime(2026, 5, 20, 12)
    assert messages.said(snap, members) == []
    assert messages.written == {"shop/api": msg("", "", minutes=1).at.timestamp(), "shop/lead": 0.0, "blog/lead": 0.0, "blog/post": 0.0,
                                "/n": datetime(2026, 5, 20, 12).timestamp()}
    messages = SM.Messages()
    messages.said(*world(prompts={"n": "go"}))
    assert "/n" not in messages.written  # its record says no time


def test_a_picture_and_the_true_length_of_yours_go_with_it():
    messages = SM.Messages()
    messages.said(*world(prompts={"n": "go"}))
    snap, members = world(shop=[replace(msg(teams.YOU, "api", "x" * 400, 1), letters=900)], prompts={"n": "[Image #2]"})
    snap.sessions["n"].prompt_picture = True
    assert [(s.b, s.own) for s in messages.said(snap, members)] == [("shop/api", "long"), ("/n", "picture")]
