"""The space's messages past the plain ones (test_cross_team_messages): sessions called something else, Codex
members, who talked across teams, and mail not read yet."""

from __future__ import annotations

import importlib
import os
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tabmancer import teams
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
    sessions["n"] = SimpleNamespace(title="notes", last_prompt="")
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
