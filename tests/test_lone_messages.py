"""What sessions of no team say to others: seen as it is sent, once, and to the right head (teams.lone_said, spacemessages)."""

from __future__ import annotations

import importlib
import json
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tabmancer import store, teams
from tabmancer.desktop import spacemessages as SM
from tabmancer.desktop.graphspace import Member
from tabmancer.sessions import Exit, Session

NOW = datetime.now(timezone.utc)


def at(ago: float) -> str:
    return (NOW - timedelta(seconds=ago)).isoformat()


def sends(to: str, words: str, ago: float = 5) -> dict:
    return {"type": "assistant", "timestamp": at(ago), "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": f"t{words}", "name": "SendMessage", "input": {"to": to, "message": words}}]}}


def hears(name: str, words: str, ago: float = 4, pipe: str = "") -> dict:
    return {"type": "user", "timestamp": at(ago), "message": {"role": "user", "content": words},
            "origin": {"kind": "peer", "from": pipe or f"uds:{name}-pipe", "name": name, "body": words, "msg_id": f"m-{name}-{words}"}}


class World:
    """A team, shop (lead, api), and lone sessions, each with a transcript of its own."""

    def __init__(self, folder, *lone: tuple[str, str]) -> None:
        self.folder, self.live = folder, {}
        self.team = teams.new_team("shop", str(folder), "Sell", teams.parse_members("api: endpoints"))
        self.members = {name: self.session(f"shop-{name}", f"shop-{name}-id") for name in ("lead", "api")}
        self.lone = [self.session(title, sid) for sid, title in lone]
        self.messages = SM.Messages()

    def session(self, title: str, sid: str) -> Session:
        path = self.folder / f"{sid}.jsonl"
        path.touch()
        return Session(session_id=sid, path=path, cwd=str(self.folder), title=title, exit=Exit.RUNNING)

    def say(self, sid: str, record: dict) -> None:
        with (self.folder / f"{sid}.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, separators=(",", ":")) + "\n")

    def snap(self) -> tuple[SimpleNamespace, list[Member]]:
        said = teams.conversation(self.team, self.members, self.live)
        dots = [Member("shop", name, session=s.session_id) for name, s in self.members.items() if s is not None]
        dots += [Member("", s.title, session=s.session_id) for s in self.lone]
        every = [*[s for s in self.members.values() if s is not None], *self.lone]
        return SimpleNamespace(
            team_states={"shop": teams.TeamState(self.team, self.members, said)}, sessions={s.session_id: s for s in every},
            lone_said=teams.lone_said(self.lone, {"shop-lead", "shop-api"}, self.live)), dots

    def fly(self) -> list[tuple[str, str]]:
        return self.messages.new(*self.snap())


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setenv("TABMANCER_BUS_DIR", str(tmp_path / "bus"))

    def make(*lone: tuple[str, str]) -> World:
        made = World(tmp_path, *lone)
        assert made.fly() == []
        return made

    return make


def test_from_one_lone_session_to_another_it_flies_as_it_is_sent_and_only_then(world):
    w = world(("n", "notes"), ("m", "mail"))
    w.say("n", sends("mail", "here is the list"))
    assert w.fly() == [("/n", "/m")]
    w.say("m", hears("notes", "here is the list"))
    assert w.fly() == []
    w.say("n", sends("mail", "here is the list", 2))  # the same words again: another message
    assert w.fly() == [("/n", "/m")]
    snap, dots = w.snap()
    assert SM.cross_wires(snap, dots)[("/m", "/n")].count == 2  # they stay linked


def test_from_a_lone_session_to_a_member_it_does_not_wait_for_the_member_to_read_it(world):
    w = world(("n", "notes"))
    w.say("n", sends("shop-lead", "the tests are red"))
    assert w.fly() == [("/n", "shop/lead")]
    w.say("shop-lead-id", hears("notes", "the tests are red", 0))
    assert w.fly() == []  # in the team's list now, too
    w.say("shop-lead-id", sends("notes", "thanks", 0))
    assert w.fly() == [("shop/lead", "/n")]
    w.say("n", hears("shop-lead", "thanks", 0))
    assert w.fly() == []
    snap, dots = w.snap()
    assert SM.cross_wires(snap, dots)[("/n", "shop/lead")].count == 2


def test_an_answer_to_an_address_goes_to_whoever_wrote_from_it_though_its_session_is_closed(world):
    w = world(("n", "notes"), ("m", "mail"))
    w.say("shop-api-id", hears("shop-lead", "start", pipe="uds:one"))
    w.say("m", hears("notes", "hello", pipe="uds:two"))
    w.fly()
    w.say("shop-api-id", sends("uds:one", "done", 1))
    w.say("m", sends("uds:two", "hello to you", 1))
    assert sorted(w.fly()) == [("/m", "/n"), ("shop/api", "shop/lead")]
    w.live = {"shop-lead": {"messagingSocketPath": "three"}}  # open again, at another address
    w.say("shop-api-id", sends("uds:three", "and this", 0))
    assert w.fly() == [("shop/api", "shop/lead")]


def test_lone_sessions_of_one_name_or_of_a_members_are_known_by_their_ids(world):
    w = world(("a", "notes"), ("b", "notes"), ("c", "shop-lead"))
    w.say("a", sends("shop-api", "from the first"))
    w.say("c", sends("shop-api", "from an earlier lead"))
    assert w.fly() == [("/a", "shop/api"), ("/c", "shop/api")]
    w.say("b", sends("notes", "to whom?"))
    assert w.fly() == []  # two are called so


def test_a_lone_session_opened_again_brings_no_old_messages(world):
    w = world(("n", "notes"))
    late = w.session("mail", "m")
    w.say("m", sends("notes", "long ago", 4000))
    w.lone.append(late)
    assert w.fly() == []
    w.say("m", sends("notes", "just now", 1))
    assert w.fly() == [("/m", "/n")]


def test_of_a_long_transcript_only_the_end_is_read_and_a_team_reads_all_of_it(world, monkeypatch):
    w = world(("m", "mail"))
    late = w.session("notes", "n")
    for k in range(40):
        w.say("n", sends("mail", f"word {k}", 400 - k))
    monkeypatch.setattr(teams, "LONE_BYTES", 1000)
    few = teams.lone_said([late], live={})
    assert 0 < len(few) < 10 and few[-1].text == "word 39"
    w.members["api"] = late
    assert sum(m.text.startswith("word") for m in teams.conversation(w.team, w.members, {})) == 40


def test_the_store_reads_the_open_sessions_of_no_team(world, monkeypatch):
    w = world(("n", "notes"), ("m", "mail"))
    w.say("n", sends("mail", "a word"))
    w.say("shop-lead-id", sends("shop-api", "a team's word"))
    snap, _ = w.snap()
    monkeypatch.setattr(store, "read_team_states", lambda *a, **k: (snap.team_states, {}))
    monkeypatch.setattr(teams, "live_names", dict)
    read = store.DashboardStore()
    read.sessions = dict(snap.sessions) | {"x": Session(session_id="x", path=w.folder / "gone.jsonl", cwd="", exit=Exit.CLEAN)}
    read.read_teams()
    assert [(m.sender, m.receiver, m.text) for m in read.lone_said] == [("notes", "mail", "a word")]


def test_a_team_whose_words_are_still_being_read_shows_nothing_and_its_old_words_do_not_fly_in(world):
    w = world(("n", "notes"))
    w.say("n", sends("shop-lead", "the tests are red"))
    w.say("shop-api-id", sends("shop-lead", "done", 1))
    fresh, (snap, dots) = SM.Messages(), w.snap()
    state = snap.team_states["shop"]
    snap.team_states = {"shop": teams.TeamState(state.team, state.sessions, [], heard=False, lately=state.said)}
    assert fresh.new(snap, dots) == [] and not SM.waiting_mail(snap, dots) and not SM.fresh_teams(snap)
    snap, dots = w.snap()  # read now
    assert fresh.new(snap, dots) == [] and SM.waiting_mail(snap, dots) == {"shop/lead": 1}
    w.say("shop-api-id", sends("shop-lead", "and more", 0))
    assert fresh.new(*w.snap()) == [("shop/api", "shop/lead")]
