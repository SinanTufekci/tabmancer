"""A day at the window, key by key: what it says and does where nobody looked before. Skipped without the desktop
extra."""

import importlib
import os
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from test_desktop_main import qapp, read, window, world  # noqa: F401 (fixtures)

from tabmancer import commands, launch, marks, sessions, sessionwords
from tabmancer import viewmodel as VM
from tabmancer.desktop import look, main

look.fonts_for_offscreen()


def heard(shown, monkeypatch) -> list[str]:
    """What the window says from here on, in order."""
    words: list[str] = []
    monkeypatch.setattr(shown, "say", lambda said, *_, **__: words.append(said))
    return words


@pytest.mark.parametrize("workspace", ["canvas", "classic"])
def test_a_key_names_the_place_to_go_to_that_this_window_has(qapp, window, monkeypatch, workspace):  # noqa: F811
    shown = window(workspace=workspace, view="table")
    read(qapp, shown)
    if workspace == "canvas":
        shown.canvas.set_mode("list")
    lone = next(s.session_id for s in shown.snap.sessions.values() if not shown.table.listing.grouped.members.get(s.session_id))
    assert shown.reveal(lone)
    words = heard(shown, monkeypatch)
    for key in "gdHT":
        shown.actions_by_key[key].trigger()
    assert len(words) == 4
    for said in words:
        assert ("Teams panel" in said) == (workspace == "classic") and ("Space" in said) == (workspace == "canvas"), said
    assert set(words) == set(main.IN_SPACE.values() if workspace == "canvas" else main.IN_SPACE)


def test_up_next_says_till_when_a_limit_holds_and_that_it_lifted(qapp, window):  # noqa: F811
    shown = window(workspace="canvas", view="table")
    read(qapp, shown)
    one = next(s for s in shown.snap.sessions.values() if s.status is sessions.Status.LIMIT and VM.at_limit(s))

    def said(resets) -> str:
        snap = replace(shown.snap, sessions={one.session_id: replace(one, resets=resets)}, team_states={})
        shown.take(shown.store, snap, False, "")
        qapp.processEvents()
        [item] = [i for i in shown.canvas.activity_hud._items if i.key == one.session_id]
        return item.said()[0]

    now = datetime.now()
    assert said(now + timedelta(hours=1))== f"limit until {VM.lifts(now + timedelta(hours=1))}"
    assert said(now - timedelta(minutes=5)) == "limit lifted"


# --- in Space the keys are for the head with the ring ------------------------------------------------------


def in_space(qapp, window, view="table"):  # noqa: F811
    shown = window(workspace="canvas", view=view)
    read(qapp, shown)
    shown.canvas.set_mode("space")
    shown.teams.space.fit()
    shown.teams.space.setFocus()
    qapp.processEvents()
    return shown, shown.teams.space


def click(space, head) -> None:
    QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=space.to_screen(head.x, head.y).toPoint())


@pytest.mark.parametrize("view", ["table", "board"])
@pytest.mark.parametrize("of_a_team", [True, False])
def test_no_key_moves_the_pick_off_the_head_it_is_on(qapp, window, view, of_a_team):  # noqa: F811
    shown, space = in_space(qapp, window, view)
    head = next(n for n in space.space.alive() if n.session and bool(n.team) == of_a_team and not n.lead)
    click(space, head)
    assert shown.picked_now() == head.session == shown.drawer.key
    for key in ("E", "1", "1", "2", "2", "3", "3", "Space", "Space", "X", "X"):
        shown.actions_by_key[key].trigger()  # each does its thing to the List, which is not in sight
        qapp.processEvents()
        assert shown.picked_now() == head.session == shown.drawer.key and space.chosen == head.key, key
    assert not shown.keys_on_team()  # x would be the member's, not its whole team's
    shown.canvas.set_mode("list")
    if view == "table":
        assert shown.picked_now() == head.session  # and it is the row picked there


def test_with_no_head_picked_no_key_falls_on_the_lists_own_row(qapp, window, monkeypatch):  # noqa: F811
    shown, space = in_space(qapp, window)
    assert shown.picked_in_list() and not space.chosen and not shown.canvas.preview_open
    done, words = [], heard(shown, monkeypatch)
    monkeypatch.setattr(marks, "change", lambda act: done.append("marks"))
    monkeypatch.setattr(shown.opener, "open", lambda *_: done.append("open"))
    monkeypatch.setattr(shown.opener, "go_to", lambda *_: done.append("go to"))
    ticked = set(shown.selected)
    for key in ("f", "x", "Enter", "r", "p", "m", "h", "s", "e", "Space"):
        shown.actions_by_key[key].trigger()
    assert not done and shown.selected == ticked and all("ick" in said for said in words) and len(words) == 9  # all but Space


def test_j_in_space_goes_to_the_head(qapp, window, monkeypatch):  # noqa: F811
    shown, space = in_space(qapp, window)
    went: list[str] = []
    monkeypatch.setattr(shown.opener, "go_to", lambda session: went.append(session.session_id))
    other = next(n for n in space.space.alive() if n.session and not n.live)
    click(space, other)
    shown.actions_by_key["j"].trigger()
    assert went and shown.picked_now() == went[0] and space.space.nodes[space.chosen].session == went[0]


def test_a_click_on_a_teams_name_after_a_head_is_for_the_team(qapp, window):  # noqa: F811
    shown, space = in_space(qapp, window)
    click(space, next(n for n in space.space.alive() if n.session and not n.team))
    team = next(iter(shown.snap.team_states))
    shown.pick_team(team)
    assert shown.picked_now() == VM.TEAM_CARD + team and shown.keys_on_team()


def test_in_live_a_key_is_not_for_closed_ones_ticked_out_of_sight(qapp, window, monkeypatch):  # noqa: F811
    shown = window(workspace="canvas", view="table")
    read(qapp, shown)
    shown.canvas.set_mode("list")
    closed = {s.session_id for s in shown.snap.sessions.values() if s.exit is not sessions.Exit.RUNNING}
    shown.selected, shown.ticked_by_you = set(closed), True
    shown.set_view("live")
    one = next(s for s in shown.snap.sessions.values() if s.status is sessions.Status.RUNNING)
    assert shown.reveal(one.session_id) and shown.last_hour.keys and not closed & set(shown.last_hour.keys)
    did: list = []
    monkeypatch.setattr(shown.opener, "go_to", lambda session: did.append(session.session_id))
    monkeypatch.setattr(shown.opener, "open", lambda chosen, _snap: did.append([s.session_id for s in chosen]))
    monkeypatch.setattr(marks, "pin", lambda chosen: did.append([s.session_id for s in chosen]))
    monkeypatch.setattr(marks, "change", lambda act: act())
    monkeypatch.setattr(shown, "remarked", lambda _done: None)
    for key in ("Enter", "f"):
        shown.actions_by_key[key].trigger()
    assert did == [one.session_id, [one.session_id]]
    shown.set_view("table")  # there they are seen, and still ticked
    shown.actions_by_key["Enter"].trigger()
    assert set(did[-1]) == closed


def test_x_in_space_goes_on_to_no_other_and_again_brings_it_back(qapp, window):  # noqa: F811
    shown, space = in_space(qapp, window)
    head = next(n for n in space.space.alive() if n.session and not n.team and not n.live)
    click(space, head)
    shown.actions_by_key["x"].trigger()
    qapp.processEvents()
    assert shown.snap.hidden == {head.session} and shown.picked_now() == head.session == shown.drawer.key
    shown.actions_by_key["x"].trigger()
    qapp.processEvents()
    assert not shown.snap.hidden


def test_ctrl_k_in_space_goes_to_the_head(qapp, window):  # noqa: F811
    shown, space = in_space(qapp, window)
    team = next(iter(shown.snap.team_states))
    head = next(n for n in space.space.alive() if n.session and not n.team)
    shown.palette_chose(commands.Command("session", "one", target=head.session))
    assert space.chosen == head.key and shown.canvas.preview_open and shown.drawer.key == head.session
    shown.palette_chose(commands.Command("team", team, target=team))
    assert space.focused == team and not space.chosen and shown.drawer.key == VM.TEAM_CARD + team


# --- after a restart: what tabmancer ticked is there for Enter ----------------------------------------------


def restarted(qapp, window, view="table"):  # noqa: F811
    """The window with two sessions ticked for the shutdown; the row picked is of a third, closed too."""
    shown = window(workspace="canvas", view=view)
    read(qapp, shown)
    shown.canvas.set_mode("list")
    closed = [s.session_id for s in shown.snap.sessions.values() if s.exit is not sessions.Exit.RUNNING]
    members = {s.session_id for team in shown.snap.team_states.values() for s in team.sessions.values() if s}
    first, second, third = [sid for sid in closed if sid not in members][:3]
    shown.selected, shown.preselected, shown.ticked_by_you = {first, second}, {first, second}, False
    assert shown.reveal(third)
    shown.show_ticked()
    return shown, {first, second}, third


@pytest.mark.parametrize("view", ["table", "board"])
def test_ticks_made_after_a_restart_are_for_enter_and_w_alone(qapp, window, monkeypatch, view):  # noqa: F811
    shown, ticked, row = restarted(qapp, window, view)
    assert "Enter opens them" in shown.pills.text() and shown.drawer.ticked == ticked and not shown.drawer.marked
    opened: list = []
    monkeypatch.setattr(shown.opener, "open", lambda chosen, _snap: opened.append({s.session_id for s in chosen}))
    shown.actions_by_key["f"].trigger()
    assert set(shown.snap.pinned) == {row} and shown.selected == ticked
    assert shown.reveal(row)
    shown.actions_by_key["x"].trigger()
    assert shown.snap.hidden == {row} and shown.selected == ticked
    shown.actions_by_key["Enter"].trigger()
    assert opened == [ticked]
    shown.actions_by_key["w"].trigger()
    assert {s.session_id for s in shown.workspace_from} == ticked


def test_a_tick_by_hand_makes_them_yours_unticking_one_does_not(qapp, window):  # noqa: F811
    shown, ticked, row = restarted(qapp, window)
    one = min(ticked)
    shown.tick_key(one)  # unticked
    assert shown.selected == ticked - {one} and not shown.ticks() and "Enter opens them" in shown.pills.text()
    shown.tick_key(row)
    assert shown.ticks() == shown.selected == ticked - {one} | {row}
    assert "Enter opens them" not in shown.pills.text()


def test_the_pill_says_where_enter_opens_them(qapp, window):  # noqa: F811
    shown, _, _ = restarted(qapp, window)
    shown.canvas.set_mode("space")
    assert "Enter in the Table opens them" in shown.pills.text()
    shown.canvas.set_mode("list")
    assert "· Enter opens them" in shown.pills.text()
    shown.set_view("live")
    assert "Enter in the Table opens them" in shown.pills.text()


@pytest.mark.parametrize("mode", ["list", "space"])
def test_g_on_a_member_is_for_its_team_whatever_team_space_is_on(qapp, window, monkeypatch, mode):  # noqa: F811
    shown = window(workspace="canvas", view="table")
    read(qapp, shown)
    shown.canvas.set_mode(mode)
    name, state = next(iter(shown.snap.team_states.items()))
    member = next(s.session_id for key, s in state.sessions.items() if s is not None and key != state.team.ordered[0].name)
    other = replace(state, team=replace(state.team, name="another"), sessions={})
    shown.snap.team_states["another"] = other
    asked: list = []
    monkeypatch.setattr(main.teamkeysdialogs, "ask_goal", lambda _w, _a, _k, team, *_: asked.append(team.name))
    if mode == "list":
        shown.actions_by_key["E"].trigger()
        assert shown.reveal(member) and shown.picked_now() == member
        monkeypatch.setattr(shown.teams.space, "focus_on", lambda: "another")
    else:
        shown.pick_in_space(member)
        assert shown.picked_now() == member
    shown.actions_by_key["g"].trigger()
    assert asked == [name]


# --- from the List to Space ---------------------------------------------------------------------------------


@pytest.mark.parametrize("key", ["v", "T"])
def test_the_row_picked_in_the_list_has_the_ring_in_space_and_the_view_stays(qapp, window, key):  # noqa: F811
    shown, space = in_space(qapp, window)
    space.snap_still()
    shown.canvas.set_mode("list")
    head = next(n for n in space.space.alive() if n.session and not n.team)
    assert shown.reveal(head.session) and space.in_view([head]) and space.chosen != head.key
    aim = (space.aim.x, space.aim.y, space.aim.s)
    shown.toggle_canvas_mode() if key == "v" else shown.actions_by_key["T"].trigger()
    assert shown.canvas.mode == "space" and space.chosen == head.key and shown.picked_now() == head.session
    assert shown.drawer.key == head.session and (space.aim.x, space.aim.y, space.aim.s) == aim


def test_a_teams_row_is_its_team_in_space(qapp, window):  # noqa: F811
    shown, space = in_space(qapp, window)
    shown.canvas.set_mode("list")
    team = next(iter(shown.snap.team_states))
    assert shown.reveal(VM.TEAM_CARD + team)
    shown.toggle_canvas_mode()
    assert space.focused == team and shown.picked_now() == VM.TEAM_CARD + team == shown.drawer.key


def test_a_head_out_of_sight_comes_into_it(qapp, window):  # noqa: F811
    shown, space = in_space(qapp, window)
    space.snap_still()
    head = next(n for n in space.space.alive() if n.session and not n.team)
    space.fitting = False
    space.aim.x += 4000
    space.snap_still()
    shown.canvas.set_mode("list")
    assert shown.reveal(head.session) and not space.in_view([head])
    shown.toggle_canvas_mode()
    space.snap_still()
    assert space.chosen == head.key and space.in_view([head])


def test_a_in_space_ticks_nothing_unseen_and_says_where_it_does(qapp, window, monkeypatch):  # noqa: F811
    shown, _ = in_space(qapp, window)
    words, before = heard(shown, monkeypatch), set(shown.selected)
    shown.actions_by_key["a"].trigger()
    assert words == [main.ALL_BEHIND.format("the Table")] and shown.selected == before
    shown.canvas.set_mode("list")
    shown.actions_by_key["a"].trigger()
    assert shown.selected > before


def test_in_the_minute_after_the_reset_it_says_it_goes_on_in_a_minute(qapp, window):  # noqa: F811
    shown = window(workspace="canvas", view="table")
    read(qapp, shown)
    one = next(s for s in shown.snap.sessions.values() if s.status is sessions.Status.LIMIT and VM.at_limit(s))

    def said(resets) -> tuple[str, str]:
        snap = replace(shown.snap, sessions={one.session_id: replace(one, resets=resets)}, team_states={},
                       armed={one.session_id: resets})
        shown.take(shown.store, snap, False, "")
        qapp.processEvents()
        [item] = [i for i in shown.canvas.activity_hud._items if i.key == one.session_id]
        opens = sessionwords.open_as(one, launch.Mode.RESUME, armed=resets, queued=False, accent="red")
        return item.said()[0], opens[0][0]

    now = datetime.now()
    ahead, late = now + timedelta(hours=1), now - timedelta(minutes=30)
    assert said(ahead) == (f"limit until {VM.lifts(ahead)}", f"▶ at {VM.lifts(ahead)}")
    assert said(now - timedelta(seconds=20)) == ("goes on in a minute", "▶ in a minute")
    assert said(late) == ("limit lifted", f"▶ at {VM.lifts(late)}")  # nothing took it up: no promise
