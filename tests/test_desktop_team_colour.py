"""A team's colour, chosen: in the right-click menu, in the New team window, and in every view."""

from __future__ import annotations

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_desktop_main import qapp, read, window, world  # noqa: F401 (fixtures)

from tabmancer import teams, teamtints
from tabmancer import viewmodel as VM
from tabmancer.desktop import graphspace, statshues, tintmenu, unifiednew
from tabmancer.desktop.drawer import member_ids
from tabmancer.desktop.graphspace import PICKED_TINTS, TINTS, GraphSpace, Member
from tabmancer.sessions import folder_key

LEMON, STEEL, TEAL = (teamtints.COLOURS[name] for name in ("Lemon", "Steel", "Teal"))


@pytest.fixture(autouse=True)
def chosen(monkeypatch):
    made = teamtints.Tints()
    monkeypatch.setattr(teamtints, "CHOSEN", made)
    return made


@pytest.fixture
def shown(qapp, window):  # noqa: F811
    made = window(1500, view="table", workspace="canvas")
    read(qapp, made)
    return made


def colours(shown, name: str) -> tintmenu.Colours:
    shown.team_menu(name, QPoint(60, 60))
    menu = next(item.menu() for item in shown.popup.actions() if item.text() == "Colour")
    menu.popup(QPoint(300, 60))
    return menu


def item(menu, words: str):
    return next(one for one in menu.actions() if one.text().partition("\t")[0] == words)


def test_a_colour_looked_at_is_on_the_team_till_it_is_left_and_enter_keeps_it(shown):
    name = next(iter(shown.snap.team_states))
    space, team = shown.teams.space, shown.snap.team_states[name].team
    was = space.tint(name)
    menu = colours(shown, name)
    menu.setActiveAction(item(menu, "Lemon"))
    assert space.tint(name) == shown.table.team_tint(name) == shown.popup.top.heading.tint == LEMON
    assert teamtints.CHOSEN.kept == {} and shown.teams.space.canvas_homes[f"team:{name}"].tint == was
    QApplication.sendEvent(menu, QEvent(QEvent.Type.Leave))  # the pointer off it
    assert space.tint(name) == was
    menu.setActiveAction(item(menu, "Teal"))
    menu.setActiveAction(item(menu, "Lemon"))
    QTest.keyClick(menu, Qt.Key.Key_Escape)
    assert space.tint(name) == shown.popup.top.heading.tint == was and not menu.isVisible()
    menu.popup(QPoint(300, 60))
    menu.setActiveAction(item(menu, "Lemon"))
    QTest.keyClick(menu, Qt.Key.Key_Return)
    assert space.tint(name) == teamtints.CHOSEN.of(name, team.created) == LEMON and space.trying is None
    again = teamtints.Tints()
    again.load()
    assert again.of(name, team.created) == LEMON

    menu = colours(shown, name)
    assert [one.text() for one, dress in menu.dress.items() if dress.on] == ["Lemon"]
    item(menu, tintmenu.BY_ITSELF).trigger()
    assert teamtints.CHOSEN.kept == {} and space.tint(name) != LEMON


def test_a_members_own_menu_has_its_teams_colour_and_a_lone_sessions_has_none(shown):
    mates = member_ids(shown.snap.team_states)
    member, (name, _) = next(iter(mates.items()))
    shown.pick_member(name, member)
    shown.pick_menu(QPoint(60, 60))
    menu = next(one.menu() for one in shown.popup.actions() if one.text() == "Team's colour")
    menu.popup(QPoint(300, 60))
    menu.setActiveAction(item(menu, "Lemon"))
    assert shown.teams.space.tint(name) == LEMON and teamtints.CHOSEN.kept == {}
    QTest.keyClick(menu, Qt.Key.Key_Return)
    assert teamtints.CHOSEN.of(name, shown.snap.team_states[name].team.created) == LEMON

    lone = next(one for one in shown.snap.sessions if one not in mates)
    shown.pick_member("", lone)
    shown.pick_menu(QPoint(60, 60))
    assert not [one for one in shown.popup.actions() if "olour" in one.text()]


def test_every_view_and_panel_has_the_colour_looked_at(shown):
    name = next(iter(shown.snap.team_states))
    menu = colours(shown, name)
    menu.setActiveAction(item(menu, "Orchid"))
    orchid = teamtints.COLOURS["Orchid"]
    assert {face.tint for face in shown.teams.faces() if face.team == name} == {orchid}
    menu.close()
    shown.set_view("board")
    shown.canvas.set_mode("list")
    shown.keep_tint(shown.snap.team_states[name].team, orchid)
    shown.recolour()
    assert {band.tint for band in shown.board.cards.values() if band.key == VM.TEAM_CARD + name} == {orchid}


def test_the_menu_names_every_colour_and_who_has_it(shown):
    (name, *others) = shown.snap.team_states
    menu = colours(shown, name)
    said = dict(one.text().partition("\t")[::2] for one in menu.dress)
    assert list(said) == [tintmenu.BY_ITSELF, *teamtints.COLOURS]
    for other in others:
        assert other in said[tintmenu.name_of(shown.teams.space.tint(other))]
    assert [one.text() for one, dress in menu.dress.items() if dress.on] == [tintmenu.BY_ITSELF]


def member(team: str, name: str = "lead") -> Member:
    return Member(team, name, lead=name == "lead", state="working")


def space_of(*names: str) -> GraphSpace:
    space = GraphSpace()
    space.resize(600, 400)
    space.set_members([member(name) for name in names])
    return space


def test_a_team_that_has_the_colour_by_itself_gives_way_and_a_chosen_one_never_does(qapp):  # noqa: F811
    space = space_of("a", "b", "c")
    first = {name: space.tint(name) for name in "abc"}
    space.pick_tints({"a": first["b"]})
    assert space.tint("a") == first["b"] and space.tint("c") == first["c"]
    assert space.tint("b") not in (first["b"], first["c"])
    space.pick_tints({"a": first["c"], "c": first["c"]})  # you may give two the same
    assert space.tint("a") == space.tint("c") == first["c"]
    space.set_members([member("a")])
    space.set_members([member(name) for name in "abc"])  # closed, and back again
    assert space.tint("a") == space.tint("c") == first["c"] != space.tint("b")


def test_no_team_gets_a_colour_you_gave_a_closed_one_and_twelve_have_one_each(qapp):  # noqa: F811
    space = space_of()
    space.pick_tints({"away": TEAL})
    space.set_members([member(f"t{n}") for n in range(11)])
    assert {space.tint(f"t{n}") for n in range(11)} == set(PICKED_TINTS) - {TEAL}


def test_a_reading_while_you_look_at_a_colour_leaves_it_there(qapp):  # noqa: F811
    space = space_of("a", "b")
    was = space.tint("a")
    space.try_tint("a", LEMON)
    space.pick_tints({"b": STEEL})
    assert space.tint("a") == LEMON and space.tint("b") == STEEL
    space.try_tint()
    assert space.tint("a") == was


def test_the_charts_have_a_fill_for_each_and_colour_no_more_projects_than_before():
    assert set(statshues.FILLS) == set(teamtints.COLOURS.values()) and statshues.SHOWN == len(TINTS) == 6
    assert len(set(statshues.FILLS.values())) == 12


def test_a_projects_bars_go_along_with_its_teams_new_colour(shown):
    had = shown.token_panel.had
    key = next(iter(had))  # the team's project now, coloured before the team was there
    (view, *_) = shown.snap.view.teams
    team, others = shown.snap.team_states[view.name].team, dict(list(had.items())[1:])
    view.folder = team.cwd = next(s.cwd for s in shown.snap.sessions.values() if folder_key(s.cwd) == key)
    shown.give_tint(team, LEMON)
    assert had == {key: LEMON, **others}


def test_the_new_team_window_shows_the_colour_and_the_team_is_made_with_it(qapp, shown, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(graphspace.GraphSpace, "lively", lambda self: False)
    shown._open_unified(unifiednew.TEAM_MODE, {str(tmp_path)})
    asked = next(one for one in QApplication.topLevelWidgets() if isinstance(one, unifiednew.UnifiedNewDialog) and one.isVisible())
    own = asked.crew.tint

    def menu():
        QTest.keyClick(asked.stage.colour, Qt.Key.Key_Down)
        return next(one for one in QApplication.topLevelWidgets() if isinstance(one, tintmenu.Colours) and one.isVisible())

    listed = menu()
    listed.setActiveAction(item(listed, "Blush"))
    blush = teamtints.COLOURS["Blush"]
    assert asked.crew.tint == asked.stage.tint == asked.stage.colour.tint == blush
    listed.close()
    assert asked.crew.tint == own and asked.picked_tint == ""
    listed = menu()
    item(listed, "Blush").trigger()
    listed.close()
    asked.reject()
    shown._open_unified(unifiednew.TEAM_MODE, {str(tmp_path)})  # as it was left
    asked = next(one for one in QApplication.topLevelWidgets() if isinstance(one, unifiednew.UnifiedNewDialog) and one.isVisible())
    assert asked.picked_tint == asked.crew.tint == blush and "Blush" in asked.stage.colour.accessibleName()
    asked.set_team_name("made-up", auto=False)
    asked.prompt.setPlainText("A made-up goal")
    asked.members.setPlainText("lead: plans it\napi: the made-up endpoints")
    asked.filter.setText(str(tmp_path))
    asked._enter_filter()
    asked.submit(force=True)
    team = teams.load()["made-up"]
    assert teamtints.CHOSEN.of("made-up", team.created) == shown.teams.space.tint("made-up") == blush
