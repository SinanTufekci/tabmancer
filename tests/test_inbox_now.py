"""Who answers for a note today (inbox.now_at), after its session or its team was handed over: made-up sessions and teams."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from tabmancer import handover, inbox, teams
from tabmancer.sessions import Exit, Session

NOW = datetime.now().astimezone()


def ago(minutes):
    return NOW - timedelta(minutes=minutes)


def session(sid, minutes, first="", title="cart", exit=Exit.CLEAN, cli="claude"):
    at = ago(minutes).replace(tzinfo=None)
    return Session(sid, None, cwd="/demo/shop", title=title, first_prompt=first, exit=exit, cli=cli, last_active=at, started=at)


def note(sid, minutes, team="", who="cart"):
    return inbox.Note("n", ago(minutes).timestamp(), sid, who, team, "claude", "/demo/shop", "Which colour?", inbox.NEEDS, True)


def taking_over(old, sid, minutes, monkeypatch=None, cli="", **more):
    launched = handover.fresh(old, "## Goal\nShip it.", {}, target_cli=cli)
    return session(sid, minutes, first=" ".join((launched.prompt or "").split())[:300], cli=launched.cli, **more)


def now(one, *sessions, **states):
    found = inbox.now_at(one, {s.session_id: s for s in sessions}, states)
    return found.session_id if found is not None else None


def test_a_session_handed_over_twice():
    old = session("s-1", 90)
    second = taking_over(old, "s-2", 60)
    third = taking_over(second, "s-3", 30, exit=Exit.RUNNING)
    assert handover.before(third) == "s-2" and handover.before(old) == ""
    assert now(note("s-1", 95), old) == "s-1"
    assert now(note("s-1", 95), old, second) == "s-2"
    assert now(note("s-1", 95), third, old, second) == "s-3" == now(note("s-2", 50), old, second, third)
    second.exit, third.exit = Exit.RUNNING, Exit.CLEAN  # the last one is closed, the one before is open again
    assert now(note("s-1", 95), old, second, third) == "s-2"


def test_a_long_title_a_fork_and_a_ring():
    old = session("s-1", 90, title="Rate limiting for the public API, and a longer “title” than any list has room for (really)")
    second = taking_over(old, "s-2", 60)
    fork = replace(second, session_id="s-f", last_active=second.last_active + timedelta(minutes=5))
    assert now(note("s-1", 95), old, second, fork) == "s-f"
    second.exit = Exit.RUNNING
    assert now(note("s-1", 95), old, second, fork) == "s-2"
    ring = session("s-1", 90, first=taking_over(second, "x", 1).first_prompt)
    assert now(note("s-1", 95), ring, second) == "s-2"


def test_one_handed_over_to_another_cli(monkeypatch):
    from tabmancer import agy

    monkeypatch.setattr(agy, "installed", lambda: True)
    monkeypatch.setattr(agy, "resolve", lambda model: ("gemini-4-neon-high", ""))
    old = session("s-1", 90)
    assert now(note("s-1", 95), old, taking_over(old, "a-1", 60, cli="agy")) == "a-1"


@pytest.fixture
def generations():
    """The team shop, handed over twice: each generation with its sessions, api left out of the last."""
    api = teams.Member("api", "endpoints")
    team = teams.new_team("shop", "/demo/shop", "Sell more.", [api])
    team.created = ago(100).isoformat(timespec="seconds")
    out = [team]
    for lines, minutes in (("api: endpoints\nui: pages", 60), ("ui: pages", 30)):
        fresh = handover.next_team(out[-1], lines)
        fresh.created = ago(minutes).isoformat(timespec="seconds")
        out.append(fresh)
    teams.save({"shop": out[-1]})
    assert teams.load()["shop"].first == out[0].created == out[1].first and out[0].first == ""
    return out


def state(team, *sessions):
    names = {s.title: s for s in sessions}
    return teams.TeamState(team, {m.name: names.get(f"shop-{m.name}") for m in team.members}, [])


def test_a_team_handed_over_twice(generations):
    one, two, three = generations
    leads = [session(f"lead-{n}", minutes, title="shop-lead") for n, minutes in ((1, 99), (2, 59), (3, 29))]
    apis = [session(f"api-{n}", minutes, title="shop-api") for n, minutes in ((1, 99), (2, 59))]
    everyone = [*leads, *apis]
    first, second = note("lead-1", 80, "shop", "lead"), note("api-1", 80, "shop", "api")
    assert now(first, *everyone, shop=state(one, leads[0], apis[0])) == "lead-1"
    assert now(first, *everyone, shop=state(two, leads[1], apis[1])) == "lead-2"
    assert now(second, *everyone, shop=state(two, leads[1], apis[1])) == "api-2"
    last = state(three, leads[2])
    assert now(first, *everyone, shop=last) == "lead-3" == now(note("lead-2", 50, "shop", "lead"), *everyone, shop=last)
    assert now(second, *everyone, shop=last) is None  # nobody does that part any more
    assert now(note("ui-3", 20, "shop", "ui"), *everyone, session("ui-3", 25, title="ui"), shop=last) == "ui-3"
    assert now(first, *everyone, shop=state(three)) is None  # the fresh lead has not started
    assert now(first, *everyone) == "lead-1"  # the team is gone: the session is still there


def test_a_new_team_of_the_same_name_does_not_answer_for_the_old_one():
    team = teams.new_team("shop", "/demo/shop", "Another goal.", [teams.Member("api")])
    old, new = session("lead-1", 200, title="shop-lead"), session("lead-9", 0, title="shop-lead")
    assert now(note("lead-1", 180, "shop", "lead"), old, new, shop=state(team, new)) == "lead-1"


def test_a_saved_team_from_before_this_was_kept(generations):
    raw = teams._team_dict(generations[0])
    assert "first" not in raw
    old = teams._teams({"teams": [raw]})["shop"]
    assert old.first == "" and now(note("lead-1", 80, "shop", "lead"), session("lead-1", 99, title="shop-lead"),
                                   shop=state(old, session("lead-1", 99, title="shop-lead"))) == "lead-1"


def test_a_handover_from_before_its_id_was_said():
    one = session("s-2", 60, first="You are taking over from an earlier session in this folder (28 Dec 10:00, “cart”), which had grown too long.")
    assert handover.before(one) == "" and now(note("s-1", 95), session("s-1", 90), one) == "s-1"
