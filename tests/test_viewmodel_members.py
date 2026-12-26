"""A team's members as the view carries them (G2): the CLI, the model and why, the quota, the
context, the bus, git and the last word, for the team monitor and any front end."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from tabmancer import agy, teambus, teams
from tabmancer import viewmodel as VM
from tabmancer.sessions import Exit, Session, Status
from tabmancer.store import settled

NEON, HYDROGEN = agy.DEFAULT_CHAIN
ARGON, FLASH = "gemini-4-argon-high", "gemini-3.8-flash-high"
SOON = datetime.now(timezone.utc) + timedelta(days=3)
ARGON_OUT = [["Gemini Models", "Weekly Limit Remaining", "80%", SOON.isoformat()],
             ["Gemini 4 Argon", "Gemini 4 Argon Weekly Limit", "0%", SOON.isoformat()]]


def session(sid: str, live: str = "busy", **more) -> Session:
    return Session(session_id=sid, path=None, cwd=f"C:/work/shop/{sid}", status=Status.RUNNING, exit=Exit.RUNNING,
                   live_state=live, **more)


def mixed_team(tmp_path) -> teams.Team:
    members = teams.parse_members("lead: plans @opus @high\napi: endpoints @sonnet\nui: screens @agy @opus\n"
                                  "qa: tests @agy @gemini-3.8-flash-high", lead_ok=True)
    team = teams.new_team("shop", str(tmp_path), "Build the shop", members, cap="200k")
    return team


@pytest.fixture
def quota(monkeypatch):
    """The saved agy quota a test sets: Argon out (not in the chain), the Gemini models at 80%, read just now."""
    monkeypatch.setattr(agy, "installed", lambda: True)
    data = {"read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "rows": ARGON_OUT, "out": {},
            "unreadable": ""}
    agy._save_quota(data)
    return data


def test_a_mixed_teams_members_carry_cli_model_quota_and_state(tmp_path, quota):
    team = mixed_team(tmp_path)
    warm = datetime.now() + timedelta(minutes=40)
    lead = session("lead-1", "busy", model="claude-opus-5-5", context=50_000)
    api = session("api-1", "idle", model="claude-sonnet-5-5", context=120_000, warm_until=warm, turn_over=True,
                  fell_back="opus 5.5 → sonnet 5.5")
    said = [teams.Message(datetime.now() - timedelta(minutes=5), "lead", "api", "make the endpoint"),
            teams.Message(datetime.now() - timedelta(minutes=1), "api", "lead", "long text", summary="endpoint done")]
    state = teams.TeamState(team, {"lead": lead, "api": api, "ui": None, "qa": None}, said)
    git = {"C:/work/shop/api-1": {"branch": "worktree-shop-api", "changed": 3, "ahead": 2}}
    view = VM.team_view(state, {"lead-1": SimpleNamespace(total=1_100_000)}, {}, git_of=git.get, bus=({}, {}))
    by = {m.name: m for m in view.members}

    assert view.clis == ["claude", "agy"] and view.uses_bus and view.lead == "lead" and not view.peers
    assert view.cap == 200_000 and view.folder == str(tmp_path)

    assert by["lead"].cli == "claude" and by["lead"].model == "claude-opus-5-5" and by["lead"].effort == "high"
    assert by["lead"].context == pytest.approx(0.25) and by["lead"].cap == 200_000
    assert by["lead"].tokens == 1_100_000 and by["lead"].quota is None and not by["lead"].needs_you

    assert by["api"].needs_you and by["api"].warm_until == warm and by["api"].fell_back == "opus 5.5 → sonnet 5.5"
    assert by["api"].git == {"branch": "worktree-shop-api", "changed": 3, "ahead": 2}
    assert by["api"].last is not None and by["api"].last.text == "endpoint done" and by["api"].last.receiver == "lead"
    assert by["lead"].last == by["api"].last  # the newest to or from it

    # agy, not started: the model it starts with, never Claude: Neon, with why.
    ui = by["ui"]
    assert ui.cli == "agy" and ui.model == NEON and not agy.barred(ui.model) and ui.effort == ""
    assert "opus never runs through Antigravity" in ui.model_note and ui.state == "not-started"
    assert ui.context is None and ui.quota is not None and ui.quota["left"] == 80.0 and ui.quota["span"] == "week"
    assert by["qa"].model == FLASH and by["qa"].model_note == ""  # a model written for it: kept, Flash too


def test_an_agy_member_out_of_quota_says_when_it_is_back(tmp_path, quota):
    members = teams.parse_members("lead: plans\nui: screens @agy @gemini-4-argon-high", lead_ok=True)
    team = teams.new_team("shop", str(tmp_path), "Build it", members)
    ui = session("ui-1", "busy", cli="agy", model=ARGON)  # it runs on Argon: Argon it says
    view = VM.team_view(teams.TeamState(team, {"lead": None, "ui": ui}, []), {}, {}, bus=({}, {}))
    standing = view.members[1].quota
    assert view.members[1].model == ARGON
    assert standing["left"] == 0.0 and standing["back"] is not None and standing["back"].tzinfo is None


def test_a_member_on_the_bus_shows_its_runner_listener_and_unread(tmp_path, monkeypatch):
    team = mixed_team(tmp_path)
    started = "2026-11-20T14:21:00+00:00"
    monkeypatch.setattr(teambus, "read_presence", lambda name: {
        "ui": {"member": "ui", "runner_alive": True, "listening": False, "started": started}})
    monkeypatch.setattr(teambus, "unread", lambda name, who, **_: [{"id": "1"}] if who.endswith("ui") else [])
    view = VM.team_view(teams.TeamState(team, {m.name: None for m in team.members}, []), {}, {})
    by = {m.name: m for m in view.members}
    assert by["ui"].bus == {"runner": True, "listening": False,
                            "since": datetime.fromisoformat(started).astimezone().replace(tzinfo=None)}
    assert by["ui"].unread == 1 and by["qa"].bus is None and by["qa"].unread == 0


def test_a_claude_only_team_reads_no_bus(tmp_path, monkeypatch):
    monkeypatch.setattr(teambus, "read_presence", lambda name: pytest.fail("a Claude team has no bus"))
    team = teams.new_team("shop", str(tmp_path), "Build it", teams.parse_members("api: endpoints; ui: screens"))
    view = VM.team_view(teams.TeamState(team, {m.name: None for m in team.members}, []), {}, {})
    assert not view.uses_bus and view.clis == ["claude"] and all(m.bus is None for m in view.members)


def test_the_view_carries_agys_quota_and_goes_out_as_json(tmp_path, quota):
    agy.note_out_of_quota(NEON, datetime.now(timezone.utc) + timedelta(hours=2))  # its own 429
    team = mixed_team(tmp_path)
    state = teams.TeamState(team, {m.name: None for m in team.members}, [])
    view = VM.build({}, hidden=set(), pinned=set(), git={}, team_states={}, tokens={}, limits=[], armed={},
                    queued={})
    assert [s["model"] for s in view.agy_quota["chain"]] == list(agy.DEFAULT_CHAIN)
    assert view.agy_quota["pick"] == HYDROGEN and view.agy_quota["chain"][0]["left"] == 0.0  # Neon noted out
    team_view = VM.team_view(state, {}, {}, bus=({}, {}))
    data = json.loads(json.dumps(VM.to_json(VM.View(datetime.now(), [], [], [team_view], [], {},
                                                    agy_quota=view.agy_quota))))
    assert data["teams"][0]["members"][2]["quota"]["left"] == 80.0
    assert data["agy_quota"]["chain"][0]["back"]  # a time, as text


def test_no_agy_no_quota(monkeypatch):
    monkeypatch.setattr(agy, "installed", lambda: False)
    assert agy.quota_view() == {}


def test_standing_from_nothing_known_says_nothing(monkeypatch):
    assert agy.standing(ARGON) == {"model": ARGON, "name": "Argon", "left": None, "span": "", "back": None}
    assert agy.standing("gemini-4-neon-high")["left"] is None  # no row of its own


# --- who an idle member waits for ---------------------------------------------------------------------------

def crew(tmp_path, peers: bool = False) -> teams.Team:
    text = "api: endpoints\nui: screens" if peers else "lead: plans\napi: endpoints\nui: screens"
    members = teams.parse_members(text, lead_ok=not peers)
    return teams.new_team("shop", str(tmp_path), "Build the shop", members, peers=peers)


def moods(team, **states: str) -> dict[str, Session]:
    return {name: session(f"{name}-1", live) for name, live in states.items()}


def spoke(sender: str, receiver: str) -> teams.Message:
    return teams.Message(datetime.now(), sender, receiver, "a word")


def test_a_member_idle_while_another_works_waits_for_the_others_not_for_you(tmp_path):
    team = crew(tmp_path)
    working = moods(team, lead="idle", api="busy", ui="idle")
    assert VM.team_rested(team, working, []) == {"lead": "teamwait", "ui": "teamwait"}  # the lead too
    assert VM.team_rested(team, moods(team, lead="idle", api="shell", ui="resting"), []) == {
        "lead": "teamwait", "ui": "teamwait"}  # a command left running is work, "resting" is no excuse
    lonely = moods(team, lead="busy", api="idle", ui="done")
    assert VM.team_rested(team, lonely, []) == {"api": "teamwait", "ui": "teamwait"}


def test_a_team_all_idle_has_its_lead_wait_for_you_and_the_others_rest(tmp_path):
    team = crew(tmp_path)
    assert VM.team_rested(team, moods(team, lead="idle", api="idle", ui="idle"), []) == {"api": "resting", "ui": "resting"}
    assert VM.team_rested(team, moods(team, lead="teamwait", api="teamwait", ui="busy"), []) == {}  # still at work
    over = moods(team, lead="teamwait", api="teamwait", ui="teamwait")
    assert VM.team_rested(team, over, []) == {"lead": "idle", "api": "resting", "ui": "resting"}
    peers = crew(tmp_path, peers=True)  # nobody leads: each waits for you
    assert VM.team_rested(peers, moods(peers, api="idle", ui="idle"), []) == {}
    assert VM.team_rested(peers, moods(peers, api="busy", ui="idle"), []) == {"ui": "teamwait"}


def test_the_ones_that_need_you_or_asked_you_or_are_at_a_limit_or_closed_are_as_they_were(tmp_path):
    team = crew(tmp_path)
    for raw in ("blocked", "waiting", "permission"):
        assert VM.team_rested(team, moods(team, lead="idle", api=raw, ui="busy"), []) == {"lead": "teamwait"}, raw
    asked = moods(team, lead="busy", api="resting", ui="idle")
    said = [spoke("api", "lead"), spoke("api", teams.YOU), spoke("ui", "api")]  # api's last word was to you
    assert VM.team_rested(team, asked, said) == {"api": "idle", "ui": "teamwait"}  # api waits for you, not for the team
    assert VM.team_rested(team, asked, [spoke("api", teams.YOU), spoke("api", "lead")]) == {"api": "teamwait", "ui": "teamwait"}
    limited = moods(team, lead="busy", api="idle", ui="idle")
    limited["api"].resets = datetime.now() + timedelta(hours=2)
    assert VM.team_rested(team, limited, []) == {"ui": "teamwait"}  # at its limit it waits for the limit
    done = moods(team, lead="done", api="done", ui="done")  # nobody works: the lead's 'done' is already what it says
    assert VM.team_rested(team, done, []) == {"api": "resting", "ui": "resting"}
    for raw in ("busy", "working", "shell", "aside"):  # at work, or on a command it left running
        assert VM.team_rested(team, moods(team, lead="idle", api=raw, ui="resting"), []) == {"lead": "teamwait", "ui": "teamwait"}, raw
    waiting = replace(session("x-1", "teamwait"), resets=datetime.now() + timedelta(hours=2))
    assert VM.at_limit(waiting)  # still at its limit, whatever it waited for before
    closed = moods(team, lead="busy", api="idle", ui="idle")
    closed["ui"].exit = Exit.CLEAN
    assert VM.team_rested(team, closed, []) == {"api": "teamwait"}
    assert VM.team_rested(team, {"lead": closed["lead"], "api": None, "ui": None}, []) == {}


def test_what_it_says_is_quiet_and_settling_twice_changes_nothing(tmp_path):
    team = crew(tmp_path)
    quiet = replace(session("lead-1", "teamwait"))
    assert VM.label_of(quiet) == ("waiting for team", "done") and VM.state_of(quiet)[2] == 3
    assert VM.state_id(quiet) == "idle"  # the team view's chip, the rail and the counts: idle, not yours
    assert VM.state_of(session("solo", "idle"))[:3] == ("waiting for you", "your-turn", 1)  # a lone session: yours
    members = moods(team, lead="idle", api="busy", ui="idle")
    once = {name: replace(s, live_state=VM.team_rested(team, members, [])[name]) if name in VM.team_rested(team, members, []) else s
            for name, s in members.items()}
    assert VM.team_rested(team, once, []) == {}


def test_the_window_sorts_and_counts_a_member_waiting_for_its_team_as_quiet(tmp_path):
    team = crew(tmp_path)
    state = teams.TeamState(team, moods(team, lead="idle", api="busy", ui="idle"), [])
    solo = session("solo-1", "idle")
    sessions = {s.session_id: s for s in (*[s for s in state.sessions.values() if s], solo)}
    got, states = settled(sessions, {"shop": state})
    assert [got[f"{n}-1"].live_state for n in ("lead", "api", "ui")] == ["teamwait", "busy", "teamwait"]
    assert got["solo-1"].live_state == "idle"  # a lone one waits for you
    assert sessions["lead-1"].live_state == "idle" and state.sessions["lead"].live_state == "idle"  # what was read stays
    assert states["shop"].sessions["lead"] is got["lead-1"]
    block = VM.by_state((states["shop"], [(n, got[f"{n}-1"]) for n in ("ui", "api", "lead")]))
    assert [name for name, _ in block[1]] == ["lead", "api", "ui"]  # the lead first, then the work
    assert VM.urgency(got["lead-1"]) == 3 and VM.urgency(got["solo-1"]) == 1


def test_a_lead_waits_for_you_since_its_team_came_to_rest(tmp_path):
    def since(minutes, live="idle", exit=Exit.RUNNING):
        at = datetime(2026, 12, 26, 12) - timedelta(minutes=minutes)
        return Session(f"s{minutes}", None, exit=exit, live_state=live, since=at if exit is Exit.RUNNING else None, last_active=at)

    team = crew(tmp_path)
    found = {"lead": since(30), "api": since(4), "ui": since(50)}
    told = VM.team_settled(team, found, [])
    assert told["lead"].since == found["api"].since and told["lead"].live_state == "idle"  # it waited for api until then
    assert {name: s.live_state for name, s in told.items()} == {"lead": "idle", "api": "resting", "ui": "resting"}
    assert found["lead"].since != told["lead"].since  # what was read stays as it was
    assert "lead" not in VM.team_settled(team, found, [spoke("lead", teams.YOU)])  # it asked you: since its own word
    assert VM.team_settled(team, {**found, "api": since(4, exit=Exit.CLEAN)}, [])["lead"].since == found["api"].since  # closed since
    assert VM.team_settled(team, {**found, "api": since(4, "busy")}, [])["lead"].live_state == "teamwait"
