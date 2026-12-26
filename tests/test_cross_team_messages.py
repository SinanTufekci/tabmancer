"""Cross-team, lone-to-team, duplicate-text, broadcast, bus and closed-receiver message detection
for Space flights (graphspace.Messages) and teams.conversation()."""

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

from tabmancer import teambus, teams
from tabmancer import viewmodel as VM
from tabmancer.desktop import graphspace as G
from tabmancer.desktop import look
from tabmancer.sessions import Exit, Session

look.fonts_for_offscreen()
T0 = datetime(2026, 1, 5, 10, 0)


def member_view(name: str, tone: str = "done", state: str = "idle", cli: str = "claude",
                team: str = "shop", **more) -> VM.MemberView:
    model = more.pop("model", "claude-sonnet-5-5")
    return VM.MemberView(name, name == "lead", "", f"{team}-{name}-id", state, state, tone,
                         cli=cli, model=model, **more)


def team_view(name: str, *people: VM.MemberView, wires=(), peers: bool = False) -> VM.TeamView:
    return VM.TeamView(name, "C:/work", "", len(people), 0, list(people), list(wires), [],
                       peers=peers, lead=None if peers else "lead")


def lone_row(sid: str, title: str = "helper", tone: str = "working", *, open: bool = True,
             cli: str = "claude", model: str = "claude-sonnet-5-5", project: str = "web-app",
             last_prompt: str = ""):
    row = SimpleNamespace(id=sid, open=open, team=None, hidden=False, title=title, project=project,
                          cli=cli, state=tone, label=tone, tone=tone)
    session = SimpleNamespace(session_id=sid, title=title, model=model, fell_back="", effort="high",
                              last_prompt=last_prompt, last_action="", live_state="",
                              exit=Exit.RUNNING if open else Exit.CLEAN)
    return row, session


def snapshot(*views: VM.TeamView, said: dict[str, list[teams.Message]] | None = None,
             lone: list[tuple] = ()) -> SimpleNamespace:
    def state(view: VM.TeamView):
        people = [teams.Member(m.name, "", lead=m.lead, cli=m.cli) for m in view.members]
        return SimpleNamespace(
            said=list((said or {}).get(view.name, [])),
            team=teams.new_team(view.name, view.project, "", people, peers=view.peers),
        )

    sessions = {row.id: sess for row, sess in lone}
    for view in views:
        for m in view.members:
            if m.session and m.session not in sessions:
                sessions[m.session] = SimpleNamespace(
                    session_id=m.session,
                    title=f"{view.name}-{m.name}",
                    model=m.model,
                    fell_back="",
                    effort="high",
                    last_prompt="",
                    last_action="",
                    live_state="",
                    exit=Exit.CLEAN if m.state == "ended" else Exit.RUNNING,
                )
    return SimpleNamespace(
        view=SimpleNamespace(teams=list(views), sessions=[row for row, _ in lone]),
        team_states={v.name: state(v) for v in views},
        sessions=sessions,
    )


def _stamp(minutes_ago: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")


def _write_jsonl(path, records: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records), encoding="utf-8")


def _send_rec(to: str, text: str, minutes_ago: int) -> dict:
    return {
        "type": "assistant",
        "timestamp": _stamp(minutes_ago),
        "message": {"content": [{
            "type": "tool_use",
            "id": f"tool-{minutes_ago}",
            "name": "SendMessage",
            "input": {"to": to, "message": text, "summary": f"about {text}"},
        }]},
    }


def _peer_rec(sender: str, text: str, minutes_ago: int) -> dict:
    return {
        "type": "user",
        "isMeta": True,
        "timestamp": _stamp(minutes_ago),
        "origin": {"kind": "peer", "from": "uds:x", "name": sender, "body": text},
        "message": {"content": f"Another Claude session sent a message: {text}"},
    }


def test_cross_team_message_gives_one_flight_and_nothing_on_first_reading():
    """A message between members of two different teams gives nothing on the first reading, then
    exactly one flight between the two dots even when both teams' conversations record it."""
    shop = team_view("shop", member_view("lead", team="shop"), member_view("api", team="shop"))
    docs = team_view("docs", member_view("lead", team="docs"), member_view("site", team="docs"))
    seen = G.Messages()

    # First reading already contains an earlier cross-team exchange in both teams: nothing flies.
    shop_said = [teams.Message(T0, "lead", "docs-site", "earlier note", delivered=False)]
    docs_said = [teams.Message(T0, "shop-lead", "site", "earlier note", delivered=True)]
    snap0 = snapshot(shop, docs, said={"shop": shop_said, "docs": docs_said})
    told, _ = G.members_of(snap0)
    assert seen.new(snap0, told) == []

    # New message recorded on both sides in the same poll: exactly one flight shop/lead -> docs/site.
    t1 = T0 + timedelta(minutes=1)
    shop_said.append(teams.Message(t1, "lead", "docs-site", "sync schema", delivered=False))
    docs_said.append(teams.Message(t1, "shop-lead", "site", "sync schema", delivered=True))
    snap1 = snapshot(shop, docs, said={"shop": shop_said, "docs": docs_said})
    assert seen.new(snap1, told) == [("shop/lead", "docs/site")]
    assert seen.new(snap1, told) == []

    # Reply sent first (pending in docs), then received on the next poll (recorded in shop): still one flight.
    t2 = T0 + timedelta(minutes=2)
    docs_said.append(teams.Message(t2, "site", "shop-lead", "schema updated", delivered=False))
    snap2 = snapshot(shop, docs, said={"shop": shop_said, "docs": docs_said})
    assert seen.new(snap2, told) == [("docs/site", "shop/lead")]

    shop_said.append(teams.Message(t2 + timedelta(seconds=2), "docs-site", "lead", "schema updated", delivered=True))
    snap3 = snapshot(shop, docs, said={"shop": shop_said, "docs": docs_said})
    assert seen.new(snap3, told) == []


def test_cross_team_message_via_real_transcripts_and_conversation(tmp_path):
    """Cross-team SendMessage + peer receipt read through teams.conversation() yields one flight."""
    shop_dir = tmp_path / "shop"
    docs_dir = tmp_path / "docs"
    shop_dir.mkdir()
    docs_dir.mkdir()
    shop_team = teams.new_team("shop", str(shop_dir), "Build shop", teams.parse_members("api: endpoints"))
    docs_team = teams.new_team("docs", str(docs_dir), "Write docs", teams.parse_members("site: pages"))

    shop_lead_log = tmp_path / "shop-lead.jsonl"
    docs_site_log = tmp_path / "docs-site.jsonl"
    _write_jsonl(shop_lead_log, [_send_rec("docs-site", "old note", 10)])
    _write_jsonl(docs_site_log, [_peer_rec("shop-lead", "old note", 9)])

    shop_sessions = {"lead": Session(session_id="shop-lead-id", path=shop_lead_log, cwd=str(shop_dir)), "api": None}
    docs_sessions = {"lead": None, "site": Session(session_id="docs-site-id", path=docs_site_log, cwd=str(docs_dir))}

    shop_v = team_view("shop", member_view("lead", team="shop"), member_view("api", team="shop"))
    docs_v = team_view("docs", member_view("lead", team="docs"), member_view("site", team="docs"))
    seen = G.Messages()

    snap0 = snapshot(
        shop_v,
        docs_v,
        said={
            "shop": teams.conversation(shop_team, shop_sessions, {}),
            "docs": teams.conversation(docs_team, docs_sessions, {}),
        },
    )
    told, _ = G.members_of(snap0)
    assert seen.new(snap0, told) == []

    with shop_lead_log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(_send_rec("docs-site", "check checkout docs", 2), separators=(",", ":")) + "\n")
    with docs_site_log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(_peer_rec("shop-lead", "check checkout docs", 1), separators=(",", ":")) + "\n")

    snap1 = snapshot(
        shop_v,
        docs_v,
        said={
            "shop": teams.conversation(shop_team, shop_sessions, {}),
            "docs": teams.conversation(docs_team, docs_sessions, {}),
        },
    )
    assert seen.new(snap1, told) == [("shop/lead", "docs/site")]


def test_lone_session_to_team_member_and_back():
    """Messages between an open lone session and a team member fly in both directions, nothing on first reading."""
    shop = team_view("shop", member_view("lead", team="shop"), member_view("api", team="shop"))
    helper = lone_row("lone-helper", "helper", "working")
    seen = G.Messages()

    said = [teams.Message(T0, "helper", "lead", "initial context")]
    snap0 = snapshot(shop, said={"shop": said}, lone=[helper])
    told, _ = G.members_of(snap0)
    assert seen.new(snap0, told) == []

    said.append(teams.Message(T0 + timedelta(minutes=1), "lead", "helper", "check auth middleware"))
    snap1 = snapshot(shop, said={"shop": said}, lone=[helper])
    assert seen.new(snap1, told) == [("shop/lead", "/lone-helper")]

    said.append(teams.Message(T0 + timedelta(minutes=2), "helper", "lead", "auth middleware looks good"))
    snap2 = snapshot(shop, said={"shop": said}, lone=[helper])
    assert seen.new(snap2, told) == [("/lone-helper", "shop/lead")]

    assert seen.new(snap2, told) == []


def test_same_text_sent_twice_flies_each_time():
    """Sending the exact same text again produces a new flight for every new message."""
    shop = team_view("shop", member_view("lead", team="shop"), member_view("api", team="shop"))
    seen = G.Messages()

    said = [teams.Message(T0, "lead", "api", "ping")]
    snap0 = snapshot(shop, said={"shop": said})
    told, _ = G.members_of(snap0)
    assert seen.new(snap0, told) == []

    # Same text sent a second time on the next poll: one new flight.
    said.append(teams.Message(T0 + timedelta(minutes=1), "lead", "api", "ping"))
    snap1 = snapshot(shop, said={"shop": said})
    assert seen.new(snap1, told) == [("shop/lead", "shop/api")]

    # Two identical messages arriving in the same poll: two flights.
    said.append(teams.Message(T0 + timedelta(minutes=2), "lead", "api", "ping"))
    said.append(teams.Message(T0 + timedelta(minutes=3), "lead", "api", "ping"))
    snap2 = snapshot(shop, said={"shop": said})
    assert seen.new(snap2, told) == [("shop/lead", "shop/api"), ("shop/lead", "shop/api")]
    assert seen.new(snap2, told) == []


def test_conversation_preserves_same_text_sent_twice(tmp_path, monkeypatch):
    """teams.conversation() keeps a second identical message both in Claude transcripts and on teambus."""
    monkeypatch.setenv("TABMANCER_BUS_DIR", str(tmp_path / "bus"))
    folder = tmp_path / "shop"
    folder.mkdir()

    # 1) Claude transcripts: first "ping" delivered, second "ping" still pending.
    claude_team = teams.new_team("shop", str(folder), "Build shop", teams.parse_members("api: endpoints"))
    lead_log = tmp_path / "lead.jsonl"
    api_log = tmp_path / "api.jsonl"
    _write_jsonl(lead_log, [_send_rec("shop-api", "ping", 5), _send_rec("shop-api", "ping", 1)])
    _write_jsonl(api_log, [_peer_rec("shop-lead", "ping", 4)])
    claude_sessions = {
        "lead": Session(session_id="l1", path=lead_log, cwd=str(folder)),
        "api": Session(session_id="a1", path=api_log, cwd=str(folder)),
    }
    pings = [m for m in teams.conversation(claude_team, claude_sessions, {}) if m.text == "ping"]
    assert len(pings) == 2

    # 2) Teambus: sending the same text twice keeps both messages.
    bus_team = teams.new_team("mixed", str(folder), "Mixed team", teams.parse_members("ui: screens @agy"))
    teambus.send("mixed", "lead", "ui", "ping")
    teambus.send("mixed", "lead", "ui", "ping")
    bus_pings = [m for m in teams.conversation(bus_team, {"lead": None, "ui": None}, {}) if m.text == "ping"]
    assert len(bus_pings) == 2


def test_message_to_all_fans_out_only_to_open_teammates():
    """A broadcast to 'all' fans out once to every other open member of that team, never to self,
    never to another team, and nothing on the first reading."""
    shop = team_view(
        "shop",
        member_view("lead", team="shop"),
        member_view("api", team="shop"),
        member_view("ui", team="shop"),
        member_view("tests", team="shop"),
        member_view("old", state="ended", team="shop"),
    )
    docs = team_view("docs", member_view("lead", team="docs"), member_view("site", team="docs"))
    seen = G.Messages()

    said = [teams.Message(T0, "lead", "all", "kickoff")]
    snap0 = snapshot(shop, docs, said={"shop": said, "docs": []})
    told, _ = G.members_of(snap0)
    assert seen.new(snap0, told) == []

    said.append(teams.Message(T0 + timedelta(minutes=1), "lead", "all", "sync up"))
    snap1 = snapshot(shop, docs, said={"shop": said, "docs": []})
    emitted = seen.new(snap1, told)
    assert emitted == [
        ("shop/lead", "shop/api"),
        ("shop/lead", "shop/tests"),
        ("shop/lead", "shop/ui"),
    ]
    assert seen.new(snap1, told) == []


def test_bus_message_flies_once_and_delivery_ack_does_not_refire(tmp_path, monkeypatch):
    """A teambus message read through teams.conversation() flies once on arrival, never on the first
    reading, and does not re-fire when the receiver acknowledges delivery."""
    monkeypatch.setenv("TABMANCER_BUS_DIR", str(tmp_path / "bus"))
    folder = tmp_path / "shop"
    folder.mkdir()
    bus_team = teams.new_team("shop", str(folder), "Mixed team", teams.parse_members("ui: screens @agy"))
    view = team_view("shop", member_view("lead", team="shop"), member_view("ui", cli="agy", team="shop"))
    sessions = {"lead": None, "ui": None}
    seen = G.Messages()

    teambus.send("shop", "lead", "ui", "initial setup")
    snap0 = snapshot(view, said={"shop": teams.conversation(bus_team, sessions, {})})
    told, _ = G.members_of(snap0)
    assert seen.new(snap0, told) == []

    sent = teambus.send("shop", "lead", "ui", "build header", summary="header task")
    snap1 = snapshot(view, said={"shop": teams.conversation(bus_team, sessions, {})})
    assert seen.new(snap1, told) == [("shop/lead", "shop/ui")]

    # Marking the bus message delivered must not produce a second flight.
    teambus.ack("shop", "ui", [sent["id"]])
    snap2 = snapshot(view, said={"shop": teams.conversation(bus_team, sessions, {})})
    assert seen.new(snap2, told) == []

    # Reply addressed with full session names resolves cleanly too.
    teambus.send("shop", "shop-ui", "shop-lead", "header ready")
    snap3 = snapshot(view, said={"shop": teams.conversation(bus_team, sessions, {})})
    assert seen.new(snap3, told) == [("shop/ui", "shop/lead")]


def test_closed_receiver_without_dot_emits_no_flight():
    """Messages to closed receivers that have no dot in the space (live-only mode) emit no flight."""
    shop = team_view(
        "shop",
        member_view("lead", team="shop"),
        member_view("api", team="shop"),
        member_view("old", state="ended", team="shop"),
    )
    docs = team_view(
        "docs",
        member_view("lead", team="docs"),
        member_view("gone", state="ended", team="docs"),
    )
    closed_lone = lone_row("lone-closed", "stale", "done", open=False)
    seen = G.Messages()

    said: list[teams.Message] = []
    snap0 = snapshot(shop, docs, said={"shop": said, "docs": []}, lone=[closed_lone])
    told, _ = G.members_of(snap0, include_recent=False)
    assert seen.new(snap0, told) == []

    said.extend([
        teams.Message(T0 + timedelta(minutes=1), "lead", "old", "intra-team to closed"),
        teams.Message(T0 + timedelta(minutes=2), "lead", "docs-gone", "cross-team to closed"),
        teams.Message(T0 + timedelta(minutes=3), "lead", "stale", "to closed lone"),
    ])
    snap1 = snapshot(shop, docs, said={"shop": said, "docs": []}, lone=[closed_lone])
    assert seen.new(snap1, told) == []


def test_closed_receiver_with_shown_dot_flies_once():
    """When include_recent=True shows closed nodes as dormant dots, messages to those closed
    receivers (direct, lone, or via 'all') fly once to their shown dots too."""
    shop = team_view(
        "shop",
        member_view("lead", team="shop"),
        member_view("api", team="shop"),
        member_view("old", state="ended", team="shop"),
    )
    closed_lone = lone_row("lone-closed", "stale", "done", open=False)
    seen = G.Messages()

    said: list[teams.Message] = []
    snap0 = snapshot(shop, said={"shop": said}, lone=[closed_lone])
    told, _ = G.members_of(snap0, include_recent=True)
    assert any(m.key == "shop/old" and not m.live for m in told)
    assert any(m.key == "/lone-closed" and not m.live for m in told)
    assert seen.new(snap0, told) == []

    said.append(teams.Message(T0 + timedelta(minutes=1), "lead", "old", "to dormant teammate"))
    said.append(teams.Message(T0 + timedelta(minutes=2), "lead", "stale", "to dormant lone"))
    snap1 = snapshot(shop, said={"shop": said}, lone=[closed_lone])
    assert seen.new(snap1, told) == [("shop/lead", "shop/old"), ("shop/lead", "/lone-closed")]
    assert seen.new(snap1, told) == []

    said.append(teams.Message(T0 + timedelta(minutes=3), "lead", "all", "broadcast"))
    snap2 = snapshot(shop, said={"shop": said}, lone=[closed_lone])
    assert seen.new(snap2, told) == [("shop/lead", "shop/api"), ("shop/lead", "shop/old")]
    assert seen.new(snap2, told) == []
