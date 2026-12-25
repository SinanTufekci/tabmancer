"""The terminal dashboard's part of test_desktop_main.py: it needs the terminal extra (skipped without it)."""

import dataclasses
import importlib
import os
from datetime import datetime, timedelta

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from functools import partial

import test_desktop_main
from qt_later import later  # noqa: F401  (a fixture)
from test_desktop_main import NBSP, TIMES, plain, read

from tabmancer import (
    agy,
    demo,
    sessions,
    store,
    usage,
)
from tabmancer import sessionwords as preview_words
from tabmancer import viewmodel as VM
from tabmancer.desktop import (
    look,
    main,
)
from tabmancer.teamwords import colours, team_detail
from tabmancer.widgets import bar_text

qapp = test_desktop_main.qapp  # test_desktop_main.py's fixture
window = test_desktop_main.window  # test_desktop_main.py's fixture
world = test_desktop_main.world  # test_desktop_main.py's fixture


def test_agy_and_the_limits_as_the_terminals_top_bar(qapp, window):
    """The agy chain after the plan limits, or first with agy the main CLI; a model out in bold red."""
    shown = window()
    read(qapp, shown)
    soon = datetime.now() + timedelta(days=3, hours=1)
    limits = [usage.Limit("session", 91, soon, ""), usage.Limit("week Fable", 20, None, ""),
              usage.Limit("week Opus", 70, soon, "")]
    bar = {"parts": [("Neon out till 23:59", "out"), ("Hydrogen 31% left", "ok")], "all_out": None, "said": ""}
    for first in (False, True):
        shown.take(shown.store, dataclasses.replace(shown.snap, limits=limits, agy_bar=bar), first, "")
        parts = VM.usage_parts(limits, bar["parts"], first)
        assert plain(shown.usage.text()) == bar_text(parts).plain  # the terminal's words
        words = plain(shown.usage.text())
        assert "week Fable" not in words  # a model's weekly limit only once it fills up
        assert words.startswith("Antigravity Neon") is first
        assert "session ▰▰▰▰▰▰▰▱ 91% · 3d" in words and "week Opus ▰▰▰▰▰▰▱▱ 70% · 3d" in words
    html = shown.usage.text()
    assert f'color:{look.RED};font-weight:600;">Neon' in html and f'color:{look.AMBER};font-weight:600;"> 70%' in html


def bar_words(widget) -> str:
    return str(widget.render()).strip()


async def test_the_top_bar_says_what_the_dashboards_says(qapp, world, monkeypatch):
    """The seam: the terminal dashboard on the demo, then this window on the same world. The same
    accounts, plan limits and agy chain, from the same words (viewmodel.usage_parts, account_parts)."""
    # agy in use (the demo has no agy session), with a made-up saved quota: both read it through these.
    bar = {"parts": [("Neon out till 23:59", "out"), ("Hydrogen 31% left", "ok")], "all_out": None, "said": ""}
    monkeypatch.setattr(store, "uses_agy", lambda listed, team_states: True)
    monkeypatch.setattr(agy, "bar_view", lambda usage=None, now=None: dict(bar))
    tui = demo.picker()
    async with tui.run_test(size=(250, 40)) as pilot:  # room for the account's plan beside Antigravity's chain
        counted, steady = -1, 0
        for _ in range(400):  # the bar filled in, and the list read whole (the same count a while)
            await pilot.pause(0.05)
            steady = steady + 1 if len(tui.sessions) == counted else 0
            counted = len(tui.sessions)
            if (bar_words(tui.query_one("#usage")) and bar_words(tui.query_one("#account"))
                    and counted >= len(demo.SESSIONS) and steady >= 10):
                break
        said = {part: bar_words(tui.query_one(f"#{part}")) for part in ("info", "account", "usage")}
    assert "session" in said["usage"] and "you@example.com" in said["account"]
    assert said["usage"].endswith("Antigravity Neon out till 23:59 · Hydrogen 31% left")
    shown = main.MainWindow(start=False)
    try:
        shown.resize(1800, 950)
        shown.show()
        read(qapp, shown)
        seen = {"info": shown.info.text(), "account": plain(shown.account.text()), "usage": plain(shown.usage.text())}
    finally:
        shown.settle()
        shown.close()
        shown.deleteLater()
    assert {part: TIMES.sub("<t>", words) for part, words in seen.items()} == \
        {part: TIMES.sub("<t>", words) for part, words in said.items()}


def flat(rows) -> list:
    """Preview rows as (label, [(words, style)]), a time read a moment later the same ('2m' or '3m')."""
    return [(label, [(TIMES.sub("<t>", words), style) for words, style in ([(cell, "")] if isinstance(cell, str)
                                                                          else cell)]) for label, cell in rows]


def kinds_of(listed: dict, team_states: dict) -> dict[str, str]:
    """The demo's sessions the preview is read for: open, closed, at a limit, in the background, a member."""
    by_title = {s.title: s.session_id for s in listed.values()}
    members = {s.session_id for state in team_states.values() for s in state.sessions.values() if s is not None}
    return {
        "open": by_title["Add --json output to the list command"],
        "closed": by_title["Fix the login redirect loop"],
        "limit": next(sid for sid, s in listed.items() if VM.at_limit(s) and sid not in members),
        "background": next(sid for sid, s in listed.items() if s.status is sessions.Status.BACKGROUND),
        "member": next(sid for sid in sorted(members) if VM.counted_by(listed[sid], "waiting")),
    }


async def test_the_drawer_says_what_the_terminals_preview_says(qapp, world, monkeypatch):
    """The seam: the terminal dashboard's preview on the demo of an open, a closed, an at-limit and a
    background session, a member and a team; then this window's drawer on the same world. The same
    facts, what was said asked for with the same inputs, the same member's messages, what Enter does,
    and the team's first line and goal."""
    asked: dict[str, tuple[dict, object]] = {}  # session id -> said_rows' inputs but its room, and messages
    real_said, real_facts = preview_words.said_rows, preview_words.fact_rows
    facts: dict[str, list] = {}

    def said_rows(session, **inputs):
        room = {name: value for name, value in inputs.items() if name not in ("room", "more", "messages")}
        asked[session.session_id] = (room, inputs.get("messages"))
        return real_said(session, **inputs)

    def fact_rows(session, **inputs):
        facts[session.session_id] = real_facts(session, **inputs)
        return facts[session.session_id]

    monkeypatch.setattr(preview_words, "said_rows", said_rows)
    monkeypatch.setattr(preview_words, "fact_rows", fact_rows)
    terminal: dict[str, tuple] = {}
    tui = demo.picker()
    async with tui.run_test(size=(240, 50)) as pilot:
        read_so_far, steady = None, 0
        for _ in range(400):  # the list, its teams, tokens and git read whole (the same a while)
            await pilot.pause(0.05)
            now = (len(tui.sessions), len(tui.team_states), len(tui.session_tokens), len(tui.git))
            steady = steady + 1 if now == read_so_far else 0
            read_so_far = now
            if now[0] >= len(demo.SESSIONS) and all(now) and steady >= 10:
                break
        kinds = kinds_of(tui.sessions, tui.team_states)
        tui.action_fold_teams()  # the members' rows under their team's
        await pilot.pause(0.1)
        for kind, sid in kinds.items():
            tui.table.move_cursor(row=tui.table.get_row_index(sid))
            await pilot.pause(0.05)
            tui.update_detail()
            session = tui.sessions[sid]
            messages = None
            if kind == "member":  # its line, from the terminal's own team states
                team, who = tui.member_rows[sid]
                state = tui.team_states[team]
                messages = preview_words.messages(state.said, who, colours(state.team, tui.accent()))
            enter = preview_words.enter_words(session, partial(tui.launch_for, session), set())  # none ticked
            terminal[kind] = (flat(facts[sid]), asked[sid], enter, messages)
        name, state = next(iter(tui.team_states.items()))
        team_words = team_detail(state, state.tokens(tui.session_tokens), tui.accent(), tui.members_open(name))
        team_head, team_goal = ("".join(words for words, _ in parts) for parts in team_words[:2])
    assert all(terminal[kind][1][1] is None for kind in terminal if kind != "member")  # a member's messages
    asked.clear()
    shown = main.MainWindow(start=False)
    try:
        shown.resize(1800, 950)
        shown.show()
        read(qapp, shown)
        side = shown.drawer
        assert kinds_of(shown.snap.sessions, shown.snap.team_states) == kinds
        for kind, sid in kinds.items():
            shown.show_pick(sid)
            said = side.plain().replace(NBSP, " ")
            facts_seen, (inputs, messages), enter, member_line = terminal[kind]
            assert flat(side.rows[1]) == facts_seen, kind
            assert asked[sid][0] == inputs, kind  # the summary, found, the model, the accent: all but the room
            assert enter in said and preview_words.status_row(shown.snap.sessions[sid])[1] in said, kind
            if kind == "member":
                assert flat([("", asked[sid][1])]) == flat([("", member_line)])
                assert side.rows[0][0][0] == "Messages"
            assert ("c" in dict(side.offered)) == (kind == "limit"), kind  # Continue: what a limit stopped
        shown.show_pick(kinds["open"])
        assert dict(side.offered)["Enter"] == "Its tab" and "goes to its tab" in side.plain()
        shown.show_pick(kinds["background"])
        assert "attaches to it" in side.plain()
        shown.show_pick(VM.TEAM_CARD + name)
        said = side.plain().replace(NBSP, " ")
        # How many are open, as both lists have them: the list and the team reader both see the demo's four
        # open (its pid files and `claude agents` list the same, on any machine), and the preview, the rail
        # and the board go by the list.
        view = next(team for team in shown.snap.view.teams if team.name == name)
        assert view.open == len(view.members) == state.open_count() and not team_words.closed
        assert f"  ·  {view.open} of {len(view.members)} open  ·  " in team_head
        assert team_head in said and "Closed. Enter starts it" not in said
        goal = team_goal.removeprefix("Goal").strip()  # the panel has it under the name, without the word
        assert goal == state.team.goal and goal in said
    finally:
        shown.settle()
        shown.close()
        shown.deleteLater()
