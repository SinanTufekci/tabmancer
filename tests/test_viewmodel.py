"""The view model: the dashboard as plain data, the same the list draws."""

from __future__ import annotations

import dataclasses
import subprocess
import sys
from datetime import datetime, timedelta

import pytest

from tabmancer import picks, sessions
from tabmancer import viewmodel as VM
from tabmancer.sessions import Exit, Session, Status


def session(status=Status.DONE, exit=Exit.CLEAN, live="", resets=None, **more):
    return Session(session_id="s", path=None, cwd="C:/work/demo", status=status, exit=exit, live_state=live,
                   resets=resets, **more)


def test_every_state_has_an_id_words_and_a_tone():
    for status, (label, tone) in VM.STATUS.items():
        closed = session(status)
        assert VM.state_id(closed) == status.value and VM.label_of(closed) == (label, tone) and tone in VM.TONES
    assert VM.state_id(session(Status.RUNNING, Exit.RUNNING, "idle")) == "waiting"
    assert VM.state_id(session(Status.RUNNING, Exit.RUNNING, "blocked")) == "needs-you"
    assert VM.state_id(session(Status.RUNNING, Exit.RUNNING, "busy")) == "working"
    assert VM.state_id(session(Status.BACKGROUND, Exit.RUNNING, "shell")) == "shell"
    assert VM.state_id(session(Status.RUNNING, Exit.RUNNING, "something new")) == "open"
    assert VM.label_of(session(Status.RUNNING, Exit.RUNNING, "busy")) == ("working", "working")
    soon = datetime.now() + timedelta(hours=2)
    stopped = session(Status.RUNNING, Exit.RUNNING, "idle", resets=soon)  # open, idle at a limit
    assert VM.state_id(stopped) == "limit" and VM.label_of(stopped) == (f"◐ limit · {soon:%H:%M}", "to-continue")
    assert VM.label_of(session(Status.LIMIT, resets=datetime.now() - timedelta(minutes=5))) == \
        ("◐ limit lifted", "to-continue!")
    assert all(tone in VM.TONES for _, tone, _, _ in VM.LIVE.values())


def test_the_view_model_needs_no_textual():
    code = ("import sys, tabmancer.viewmodel; "
            "sys.exit(any(m == 'textual' or m.startswith('textual.') for m in sys.modules))")
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_a_project_hash_is_the_same_on_every_os_and_says_nothing_of_the_path():
    # The colony places galleries by it and shares may compare it: one folder, one id, wherever it
    # is computed (a pinned value, so a Linux run and a Windows run must agree).
    for written in ("C:/Users/someone/clients/secret", "C:\\Users\\Someone\\clients\\secret\\",
                    "c:/users/./someone/clients/secret"):
        assert VM.project_hash(written) == "d7658feb1d", written
    assert VM.project_hash("/home/someone/clients/secret") == "42839c0c06"
    assert VM.project_hash("C:/Users/someone/other") != "d7658feb1d"


def test_the_info_line_says_what_the_list_holds():
    assert VM.info_words(2, 0, 14) == ("2 sessions, last 14 days",) * 2  # no "0 selected", no "0 hidden"
    bar, info = VM.info_words(5, 2, 7.5, card=("3", "TO CONTINUE"), selected=1, preselected=2)
    assert bar == "3 sessions, last 7.5 days · 2 hidden (X shows them)"  # the top bar leaves the rest out
    assert info == (bar + " · only TO CONTINUE (3 or Esc shows all) · 1 selected (Enter opens them)"
                    " · 2 looked open at the last shutdown")
    assert VM.info_words(5, 2, 14, show_hidden=True)[1] == "5 sessions, last 14 days · showing 2 hidden (x brings one back)"
    busy = [session(Status.RUNNING, Exit.RUNNING, live) for live in ("busy", "idle", "blocked")] + [session()]
    assert VM.live_words(busy, 2) == "Live · 3 open · 2 waiting for you · refreshes every 2s · l returns to the list"


def test_the_ones_open_at_the_last_shutdown_come_ticked_till_they_show_open():
    one, two, three, four = (dataclasses.replace(session(), session_id=sid) for sid in ("one", "two", "three", "four"))
    listed = {s.session_id: s for s in (one, two, three, four)}
    ticked = VM.preselect(listed, {"one", "two", "three", "gone"}, lambda s: s.session_id == "three")
    assert ticked == {"one", "two"}  # three hidden, gone no longer listed
    assert VM.ticked_words(ticked, ticked) == "2 ticked · open at the last shutdown"
    assert VM.ticked_words(ticked | {"four"}, ticked) == "3 ticked"  # four ticked by hand
    assert VM.shutdown_hello(2) == "Hi! 2 were open when you shut down."
    background = dataclasses.replace(one, exit=Exit.RUNNING)  # open after all: not left open at the shutdown
    terminal = dataclasses.replace(four, status=Status.RUNNING, exit=Exit.RUNNING)  # open in a terminal: never
    assert VM.untick_open(ticked | {"four"}, ticked, [background, two, terminal]) == ({"two"}, {"two"})
    by_hand = dataclasses.replace(two, exit=Exit.RUNNING)  # ticked by hand, open in the background: to attach
    assert VM.untick_open({"two", "four"}, set(), [by_hand]) == ({"two", "four"}, set())


def test_a_note_names_a_member_by_its_team_and_any_other_session_by_its_project():
    one = dataclasses.replace(session(), session_id="one")  # in C:/work/demo: its project is demo
    assert VM.who(one, {"one": ("shop", "api")}) == "shop: api"
    assert VM.who(one, {"other": ("shop", "ui")}) == one.project == "demo"


def test_open_now_by_state_teams_as_blocks_the_terminals_order_without_it():
    """group(by_state_too): OPEN NOW by what is going on, a team one block at its most urgent open member's rank
    (its lead first, then its members by state, a closed one last), a lone session at its own; between equals by
    project, then title. Without it the order shown keeps (the terminal's: rows stay put under the mouse); the
    pinned and the rest as they were either way."""
    from tabmancer import teams

    def one(sid, live="", project="demo", title="", exit=Exit.RUNNING, status=Status.RUNNING):
        return Session(session_id=sid, path=None, cwd=f"C:/work/{project}", status=status, exit=exit,
                       live_state=live, title=title or sid)

    lone = [one("b-busy", "busy", "beta"), one("a-busy", "busy", "alpha", "Zed"), one("a-busy2", "busy", "alpha", "Abe"),
            one("idle", "idle", "zeta"), one("asks", "permission", "omega"), one("rests", "resting", "alpha")]
    lead, api, ui = one("lead", "busy", "shop"), one("api", "resting", "shop"), one("ui", "blocked", "shop")
    gone = one("qa", project="shop", exit=Exit.CLEAN, status=Status.DONE)
    shop = teams.new_team("shop", "C:/work/shop", "Ship it", teams.parse_members("api: a; ui: b; qa: c"))
    states = {"shop": teams.TeamState(shop, {"lead": lead, "api": api, "ui": ui, "qa": gone}, [])}
    old = one("old", exit=Exit.CLEAN, status=Status.DONE)
    shown = VM.visible([*lone, lead, api, ui, gone, old], lambda s: False)

    def ids(grouped, name="open"):
        return [s.session_id for s in dict(grouped.groups)[name]]

    sorted_now = VM.group(shown, set(), states, by_state_too=True)
    # the team needs you (ui): with asks at 0, shop after omega; then idle; then at work by project and title
    assert ids(sorted_now) == ["asks", "lead", "ui", "api", "qa", "idle", "a-busy2", "a-busy", "b-busy", "rests"]
    assert [name for name, _ in {s.team.name: m for s, m in sorted_now.blocks}["shop"]] == \
        ["lead", "ui", "api", "qa"]
    assert ids(sorted_now, "rest") == ["old"]
    kept = VM.group(shown, set(), states)  # off: the teams first, then the order shown
    assert ids(kept) == ["lead", "api", "ui", "qa", "a-busy", "a-busy2", "rests", "b-busy", "asks", "idle"]
    assert [name for name, _ in kept.blocks[0][1]] == ["lead", "api", "ui", "qa"]
    calm = {"shop": teams.TeamState(shop, {"lead": lead, "api": api, "ui": one("ui", "busy", "shop"), "qa": gone}, [])}
    shown = VM.visible([*lone, lead, api, calm["shop"].sessions["ui"], gone, old], lambda s: False)
    assert ids(VM.group(shown, set(), calm, by_state_too=True)) == [
        "asks", "idle", "a-busy2", "a-busy", "b-busy", "lead", "ui", "api", "qa", "rests"]  # at work: shop after beta
    assert VM.urgency(gone) == 4 and VM.urgency(ui) == 0


def test_quiet_is_one_at_work_that_wrote_nothing_and_has_no_call_running():
    now = datetime(2026, 12, 26, 12)
    at_work = session(Status.RUNNING, Exit.RUNNING, "busy", last_active=now - timedelta(minutes=6))
    assert VM.gone_quiet(at_work, now) and not VM.gone_quiet(at_work, now - timedelta(minutes=2))
    for more in ({"calling": True}, {"live_state": "aside"}, {"live_state": "shell"}, {"live_state": "permission"},
                 {"live_state": "idle"}, {"exit": Exit.CLEAN}, {"cli": "codex", "asked": "Auth method"}):
        assert not VM.gone_quiet(dataclasses.replace(at_work, **more), now), more


def test_needs_attention_matches_only_rank_zero_open_non_limited_sessions():
    soon = datetime.now() + timedelta(hours=2)
    for raw in ("blocked", "waiting", "permission"):
        assert VM.needs_attention(session(Status.RUNNING, Exit.RUNNING, raw)) is True
    for raw in ("idle", "done", "resting", "teamwait", "busy", "working", "shell", "aside"):
        assert VM.needs_attention(session(Status.RUNNING, Exit.RUNNING, raw)) is False
    # Blocked/waiting at limit or closed should not report as needing attention
    assert VM.needs_attention(session(Status.RUNNING, Exit.RUNNING, "idle", resets=soon)) is False
    assert VM.needs_attention(session(Status.LIMIT, Exit.CLEAN, "blocked", resets=soon)) is False
    assert VM.needs_attention(session(Status.DONE, Exit.CLEAN, "blocked")) is False


@pytest.mark.parametrize("cli", ["codex", "agy"])
def test_another_clis_session_that_asks_needs_you_though_it_says_it_works(cli):
    """Codex and Antigravity keep 'busy' while a question of theirs stands: every count goes by the question."""
    def one(live="busy", exit=Exit.RUNNING, **more):
        return session(Status.RUNNING, exit, live, cli=cli, asked="Auth method", **more)

    asks, works = one(), session(Status.RUNNING, Exit.RUNNING, "busy", cli=cli)
    assert VM.needs_attention(asks) and VM.urgency(asks) == 0 and VM.counted_by(asks, "waiting")
    assert VM.state_of(asks) == VM.state_of(works) == ("working", "working", 2)  # its own state stays as told
    assert not VM.needs_attention(works) and VM.urgency(works) == 2 and not VM.counted_by(works, "waiting")
    for over in (one("idle"), one("busy", Exit.CLEAN), one("idle", resets=datetime.now() + timedelta(hours=2))):
        assert not VM.needs_attention(over) and VM.urgency(over) != 0


@pytest.mark.parametrize("state", ["", "working", "blocked"])
@pytest.mark.parametrize("turn", ["busy", "idle", "waiting", "shell"])
@pytest.mark.parametrize("waits", ["", "input needed", "permission prompt"])
@pytest.mark.parametrize("asked", ["", "Auth method", "plan ready"])
def test_a_claude_session_that_asks_says_so_by_its_state_too(state, turn, waits, asked):
    """Counted by its question or by its state alone, a Claude session comes to the same."""
    claude = session(asked=asked)
    sessions.mark_live(claude, {"pid": 0, "state": state, "status": turn, "waitingFor": waits})
    assert VM.needs_attention(claude) == (VM.state_of(claude)[2] == 0)
    assert not claude.asks or VM.state_of(claude)[2] == 0


def waits(sid, live, minutes=None, wrote=0, **more):
    """One that has stood so for so many minutes (None: not known), and last wrote so many minutes ago."""
    now = datetime.now()
    return Session(session_id=sid, path=None, cwd=f"C:/work/{sid}", title=sid, status=Status.RUNNING, exit=Exit.RUNNING, live_state=live,
                   last_active=now - timedelta(minutes=wrote), since=None if minutes is None else now - timedelta(minutes=minutes, seconds=2),
                   **more)


@pytest.mark.parametrize("live, minutes, words", [
    ("permission", 12, "12m"), ("idle", 22, "22m"), ("waiting", 190, "3h"), ("idle", 3000, "2d"), ("idle", 0, ""), ("idle", -5, ""),
    ("idle", None, ""), ("busy", 12, ""), ("resting", 12, ""), ("teamwait", 12, ""), ("aside", 12, "")])
def test_how_long_one_has_wanted_something_of_you_is_said_from_a_minute_on(live, minutes, words):
    assert VM.waited(waits("s", live, minutes)) == words


def test_of_those_that_want_you_as_much_the_one_that_has_waited_longest_comes_first():
    shown = [waits("a-new", "idle", 2), waits("b-old", "idle", 30), waits("c-ok", "permission", 1), waits("d-ok", "permission", 40),
             waits("e-busy", "busy", 99), waits("f-busy", "busy", 1), waits("g-unknown", "idle", None, wrote=10)]
    order = ["d-ok", "c-ok", "b-old", "g-unknown", "a-new", "e-busy", "f-busy"]
    assert [s.session_id for s in VM.by_urgency([], shown)] == order
    assert [s.session_id for s in VM.visible(shown, lambda s: False, live=True)] == order
    for s in shown[:6]:  # they write on, and nobody's state changed: nobody moves
        s.last_active = datetime.now() + timedelta(minutes=len(s.title))
    assert [s.session_id for s in VM.by_urgency([], shown)] == order


def test_a_view_of_many_sessions_looks_at_the_picks_once(monkeypatch):
    looks, real = [], picks._stamp
    monkeypatch.setattr(picks, "_stamp", lambda: looks.append(1) or real())
    many = {f"s{n}": dataclasses.replace(session(), session_id=f"s{n}", last_active=datetime.now()) for n in range(20)}
    view = VM.build(many, hidden=set(), pinned=set(), git={}, team_states={}, tokens={}, limits=[], armed={}, queued={})
    assert len(view.sessions) == 20 and len(looks) <= 2
