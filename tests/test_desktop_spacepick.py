"""Whom the keys in Space are for when what was picked changes under them: its head goes, it is handed over, its team is
deleted, one never started, the List picked in meanwhile. Skipped without the desktop extra."""

import importlib
import os
from dataclasses import replace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog
from test_desktop_dayuse import click, in_space
from test_desktop_main import qapp, read, window, world  # noqa: F401 (fixtures)

from tabmancer import viewmodel as VM
from tabmancer.desktop import look, main

look.fonts_for_offscreen()


@pytest.fixture
def sky(qapp, window):  # noqa: F811
    """The window in Space with every head in it, the closed ones too."""
    shown, space = in_space(qapp, window)
    shown.canvas.top_hud.set_scope(True)
    shown.canvas_scope_changed(True)
    qapp.processEvents()
    return shown, space


def members(space, **told) -> list:
    return [n for n in space.space.alive() if n.team and not n.lead and all(getattr(n, k) == v for k, v in told.items())]


def without(space, *keys, **new) -> None:
    """The next reading's members: these gone, those told in new (key: what is new of it) changed."""
    given, links, known, rosters = space.last_set
    space.set_members([replace(m, **new.get(m.key, {})) for m in given if m.key not in keys], links, known, rosters)


def test_a_head_out_of_space_is_still_what_the_open_preview_and_the_keys_are_for(sky):
    shown, space = sky
    head = next(n for n in space.space.alive() if n.session and not n.live)
    click(space, head)
    shown.canvas_scope_changed(False)  # the closed ones out of Space
    assert not space.chosen and shown.picked_now() == head.session == shown.drawer.key
    shown.canvas.close_preview()
    assert shown.picked_now() == ""


def test_a_head_that_goes_while_its_team_stays_in_focus(sky):
    shown, space = sky
    head = members(space, live=True)[0]
    click(space, head)
    without(space, head.key)
    assert not space.chosen and space.focused == head.team
    assert shown.picked_now() == head.session and not shown.keys_on_team()
    shown.pick_team(head.team)
    assert shown.picked_now() == VM.TEAM_CARD + head.team and shown.keys_on_team()


def test_a_member_handed_over_keeps_the_ring_and_the_keys_are_for_the_new_session(sky):
    shown, space = sky
    head = members(space, live=True)[0]
    click(space, head)
    without(space, **{head.key: {"session": "the-new-one"}})
    assert space.chosen == head.key and shown.picked_now() == "the-new-one"


def test_a_lone_one_that_joins_a_team_takes_the_ring_along(sky):
    shown, space = sky
    lone = next(n for n in space.space.alive() if n.session and not n.team and n.live)
    empty = members(space)[0]
    click(space, lone)
    without(space, lone.key, **{empty.key: {"session": lone.session, "live": True}})
    assert space.chosen == empty.key and shown.picked_now() == lone.session


def test_a_deleted_team_in_focus_is_not_what_the_keys_are_for(sky):
    shown, space = sky
    team = members(space)[0].team
    shown.pick_team(team)
    shown.canvas.close_preview()
    states = {name: state for name, state in shown.snap.team_states.items() if name != team}
    shown.snap = replace(shown.snap, team_states=states)
    assert shown.picked_now() == ""


def test_one_never_started_is_its_team_not_what_the_preview_said_before(sky):
    shown, space = sky
    mate = members(space, live=True)[0]
    without(space, **{mate.key: {"session": "", "live": False}})
    other = next(n for n in space.space.alive() if n.session and not n.team)
    click(space, other)
    assert shown.canvas.preview_open and shown.picked_now() == other.session
    space.focus(None)
    space.toward = lambda dx, dy: mate
    QTest.keyClick(space, Qt.Key.Key_Right)
    assert space.chosen == mate.key
    assert shown.picked_now() == VM.TEAM_CARD + mate.team == shown.drawer.key


def test_a_click_on_one_never_started_leaves_the_ring_on_it(sky):
    shown, space = sky
    mate = members(space, live=True)[0]
    without(space, **{mate.key: {"session": "", "live": False}})
    click(space, mate)
    assert space.chosen == mate.key and shown.picked_now() == VM.TEAM_CARD + mate.team


def test_a_teams_row_picked_in_the_list_comes_after_a_head_that_went(sky):
    shown, space = sky
    head = members(space, live=True)[0]
    click(space, head)
    without(space, head.key)
    assert space.left == head.session
    shown.canvas.set_mode("list")
    assert shown.reveal(VM.TEAM_CARD + head.team)
    shown.canvas.set_mode("space")
    assert shown.picked_now() == VM.TEAM_CARD + head.team


def test_the_question_opened_in_space_is_what_the_preview_shows(sky, monkeypatch):
    shown, space = sky
    first, second = [n for n in space.space.alive() if n.session and not n.team][:2]
    click(space, first)
    monkeypatch.setattr(main.asking, "waiting", lambda: {second.session: object()})
    monkeypatch.setattr(shown, "canvas_answer_spot", lambda _sid: ())
    monkeypatch.setattr(shown.answer_card, "show_for", lambda *_, **__: None)
    space.chosen = second.key  # as the click on its bubble does
    space.answer_asked.emit(second.team, second.session)
    assert shown.picked_now() == second.session == shown.drawer.key


def test_a_head_that_comes_again_has_its_ring_again(sky):
    shown, space = sky
    head = members(space, live=True)[0]
    before = space.last_set
    click(space, head)
    without(space, head.key)
    space.set_members(*before)
    assert space.chosen == head.key and shown.picked_now() == head.session


def test_a_menu_open_while_its_head_goes_is_still_for_that_session(sky, monkeypatch):
    shown, space = sky
    head = members(space, live=True)[0]
    shown.member_menu(head.team, head.session, QPoint(200, 200))
    space.focus(head.team)
    monkeypatch.setattr(shown.front, "team_keys", lambda: pytest.fail("the whole team's x"))
    hidden = []
    monkeypatch.setattr(shown, "remarked", lambda _done: hidden.append(shown.chosen()[0].session_id))
    without(space, head.key)
    shown.run_key("x")
    assert hidden == [head.session]


def test_a_new_team_does_not_take_the_keys_from_a_head_picked_meanwhile(sky):
    shown, space = sky
    head = next(n for n in space.space.alive() if n.session and not n.team)
    team = members(space)[0].team
    shown.new_team_shown = (team, float("inf"))
    click(space, head)
    shown.pick_new_team()
    assert shown.picked_now() == head.session


def test_the_bar_over_another_head_is_for_that_one(qapp, sky, monkeypatch):  # noqa: F811
    shown, space = sky
    mate = members(space, live=True)[0]
    other = next(n for n in space.space.alive() if n.session and not n.team)
    click(space, mate)
    done = []
    monkeypatch.setattr(shown, "remarked", lambda _done: done.append([s.session_id for s in shown.chosen()]))
    monkeypatch.setattr(shown.front, "team_keys", lambda: pytest.fail("the whole team's x"))
    shown.canvas_node_action("close", other.team, other.session)
    assert done == [[other.session]] and space.chosen == other.key
    shown.canvas_node_action("close", mate.team, mate.session)
    assert done[1:] == [[mate.session]] and shown.picked_now() == mate.session


def test_a_menu_where_one_is_dropped_moves_no_pick(sky):
    shown, space = sky
    first, second, third = [n for n in space.space.alive() if n.session and not n.team][:3]
    click(space, first)
    shown.canvas_drop_merge(second.session, "", third.session, QPoint(200, 200))
    assert shown.popup is not None and shown.picked_now() == first.session
    shown.popup.close()


def test_a_dialog_over_space_and_back_leaves_the_pick(qapp, sky):  # noqa: F811
    shown, space = sky
    head = members(space, live=True)[0]
    click(space, head)
    dialog = QDialog(shown)
    dialog.setModal(True)
    dialog.show()
    QTest.qWaitForWindowActive(dialog, 3000)
    dialog.close()
    shown.activateWindow()  # the hidden platform does not give the window its keys back by itself
    QTest.qWaitForWindowActive(shown, 3000)
    qapp.processEvents()
    assert shown.picked_now() == head.session and not shown.keys_on_team() and space.hasFocus()


def test_in_classic_panels_the_keys_in_teams_are_the_teams_as_before(qapp, window):  # noqa: F811
    shown = window(workspace="classic", view="table")
    read(qapp, shown)
    shown.show_teams()
    space = shown.teams.space
    qapp.processEvents()
    mate = members(space, live=True)[0]
    click(space, mate)
    space.setFocus()
    assert shown.keys_on_team() and shown.team_at_hand().team.name == mate.team
    assert shown.member_at_hand()[1].name == mate.name
    row = shown.table.pick
    shown.table.picked.emit(row)
    assert shown.picked_now() == main.drawer_key(row)
