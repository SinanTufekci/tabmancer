"""n and T in the window (main.py): n's dialog (desktop/newsession.py) opens with the folders the sessions are
in and the rail's project picked, and what it asks for opens: a fresh session in each folder for each line, or
the lines linked as a team of peers; T brings the Team panel and T again makes a new team (desktop/newteam.py),
saved, started and its tab picked once it shows. Nothing is saved while another tabmancer changes the teams:
said, and nothing opens. Offscreen over the made-up world of `tabmancer --demo`, with made-up folders. Skipped
without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os
import time
from dataclasses import replace
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_desktop_front import read, taking
from test_desktop_handover import until

from tabmancer import claudeupdate, config, demo, facemarks, launch, shutdowns, teams, workspaces
from tabmancer.desktop import frame, look, unifiednew
from tabmancer.desktop.unifiednew import UnifiedNewDialog
from tabmancer.sessions import Exit, folder_key
from tabmancer.teamforms import JoinTeam, TellTeam
from tabmancer.workspaces import Entry, Workspace

CTRL = Qt.KeyboardModifier.ControlModifier


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def world(tmp_path, monkeypatch) -> SimpleNamespace:
    """The demo's made-up world; the tabs it would open, and the background sessions it would start, are kept
    here, none opens."""
    for name in frame.DEMO_ENV:  # demo.prepare points these at its own home
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    for module, name, value in demo.stand_ins(tmp_path, live, print):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(shutdowns, "open_at_shutdown", lambda listed, times: set())
    monkeypatch.setattr(claudeupdate, "due", lambda today=None: False)
    kept = SimpleNamespace(tabs=[], quiet=[])
    monkeypatch.setattr(launch, "open_tabs", lambda launches, *rest: kept.tabs.extend(launches) or [])
    monkeypatch.setattr(launch, "run_in_background", lambda one: kept.quiet.append(one) or "")
    return kept


@pytest.fixture
def window(qapp, world):
    from tabmancer.desktop import main

    made = []

    def make():
        shown = main.MainWindow(start=False, view="board", workspace="classic")  # on the board (the window's own view is the Table)
        shown.resize(1500, 950)
        shown.show()
        QTest.qWaitForWindowActive(shown, 3000)
        made.append(shown)
        read(qapp, shown)
        return shown

    yield make
    for shown in made:
        shown.settle()
        shown.close()
        shown.deleteLater()
    qapp.processEvents()


def made_up_lab(tmp_path):
    """A made-up project folder, listed by n as a workspace's folder (it has no sessions)."""
    here = tmp_path / "made-up lab"
    here.mkdir()
    assert workspaces.keep(Workspace("Lab", [Entry(str(here))]))
    return here


def by_key(qapp, shown, key, kind):
    """key pressed from the event loop, as a key press comes: its dialog is then the active window, so its
    shortcuts work offscreen too."""
    QTimer.singleShot(0, shown.actions_by_key[key].trigger)
    until(qapp, lambda: isinstance(QApplication.activeWindow(), kind))
    (asked,) = open_of(shown, kind)
    return asked


def open_of(shown, kind) -> list:
    return [d for d in shown.findChildren(kind) if d.isVisible()]


def said(shown) -> str:
    return shown.bit_line.text()


def on_team(shown, name: str) -> bool:
    """The Teams panel in sight, eased onto that team."""
    return not shown.docks["Teams"].visibleRegion().isEmpty() and shown.teams.space.focused == name


def test_n_starts_a_fresh_session_keeping_multiline_prompt_whole(qapp, window, world, tmp_path):
    here = made_up_lab(tmp_path)
    shown = window()
    before = set(teams.load())
    shown.set_project(folder_key(str(here)))
    asked = by_key(qapp, shown, "n", UnifiedNewDialog)
    assert asked.mode == unifiednew.SESSION_MODE
    assert folder_key(asked.primary_folder()) == folder_key(str(here)) and asked.session_form.cli == "claude"
    assert asked.asker is shown.asker  # one for the window, settled with it
    asked.prompt.setPlainText("Fix the made-up login\nWrite the made-up docs")
    QTest.keyClick(asked.folders, Qt.Key.Key_S, CTRL)
    until(qapp, lambda: len(world.tabs) >= 1)
    assert [(folder_key(t.cwd), t.cli, t.prompt) for t in world.tabs] == [
        (folder_key(str(here)), "claude", "Fix the made-up login\nWrite the made-up docs")]
    assert not open_of(shown, UnifiedNewDialog) and set(teams.load()) == before and shown.new_team_shown is None


def test_n_switched_to_team_mode_creates_a_team_and_eases_onto_it(qapp, window, world, tmp_path):
    here = made_up_lab(tmp_path)
    shown = window()
    before = set(teams.load())
    shown.set_project(folder_key(str(here)))
    asked = by_key(qapp, shown, "n", UnifiedNewDialog)
    QTest.keyClick(asked.folders, Qt.Key.Key_M, CTRL)
    assert asked.mode == unifiednew.TEAM_MODE
    asked.set_team_name("made-up-peers", auto=False)
    asked.prompt.setPlainText("Build the made-up endpoints and screens")
    asked.members.setPlainText("api: the made-up endpoints\nui: the made-up screens")
    QTest.keyClick(asked.team_name, Qt.Key.Key_S, CTRL)
    until(qapp, lambda: len(world.tabs) >= 2)
    (name,) = set(teams.load()) - before
    team = teams.load()[name]
    assert name == "made-up-peers" and folder_key(team.cwd) == folder_key(str(here))
    assert sorted(m.name for m in team.members) == ["api", "ui"]
    assert sorted(t.title for t in world.tabs) == [f"{name}: api", f"{name}: ui"]  # peers: no lead
    assert on_team(shown, name) and shown.new_team_shown is not None and shown.new_team_shown[0] == name


def test_n_in_team_mode_while_another_tabmancer_changes_the_teams_starts_nothing_and_says_so(qapp, window, world, tmp_path):
    here = made_up_lab(tmp_path)
    shown = window()
    before = teams.load()
    shown.set_project(folder_key(str(here)))
    asked = by_key(qapp, shown, "n", UnifiedNewDialog)
    QTest.keyClick(asked.folders, Qt.Key.Key_M, CTRL)
    asked.set_team_name("made-up-peers", auto=False)
    asked.prompt.setPlainText("Build the made-up endpoints and screens")
    asked.members.setPlainText("api: the made-up endpoints\nui: the made-up screens")
    with config.locked(teams.FILE):
        QTest.keyClick(asked.team_name, Qt.Key.Key_S, CTRL)
    qapp.processEvents()
    assert said(shown) == f"{teams.not_saved_words('made-up-peers was not made', config.Busy(teams.FILE))} What you typed is kept: T has it again."
    assert look.AMBER in shown.bit_line.styleSheet() and not world.tabs and teams.load() == before


def test_t_brings_the_teams_panel_and_t_again_makes_a_new_team_started_members_first(qapp, window, world, tmp_path):
    from tabmancer.desktop import main

    here = made_up_lab(tmp_path)
    shown = window()
    shop = shown.snap.team_states["shop"]
    running = {name for name, s in shop.sessions.items() if s is not None and s.exit is Exit.RUNNING}
    gone = min(running)
    taking(shown, replace(shop.sessions[gone], exit=Exit.CLEAN))  # one of shop's members closed since
    snap = shown.snap
    shown.table.setFocus()
    qapp.processEvents()
    assert not shown.teams_in_front()
    shown.actions_by_key["T"].trigger()
    qapp.processEvents()
    assert shown.teams_in_front() and said(shown) == main.TEAMS_SAID
    assert not open_of(shown, UnifiedNewDialog)
    picked = next(s for s in snap.sessions.values() if s.cwd and s.title == "Fix the login redirect loop")
    shown.board.reveal(picked.session_id)
    asked = by_key(qapp, shown, "T", UnifiedNewDialog)
    assert asked.mode == unifiednew.TEAM_MODE
    assert folder_key(asked.primary_folder()) == folder_key(picked.cwd) and asked.team_form.taken == set(teams.load())
    assert [(team.name, names) for team, names in asked.team_form.working] == [("shop", running - {gone})]  # at work
    asked.filter.setText(str(here))
    asked._enter_filter()
    asked.set_team_name("made-up-team", auto=False)
    asked.prompt.setPlainText("Add a made-up checkout with tests")
    asked.members.setPlainText("lead: hands out the work\napi: the made-up endpoints")
    QTest.keyClick(asked.team_name, Qt.Key.Key_S, CTRL)
    until(qapp, lambda: len(world.tabs) >= 2)
    team = teams.load()["made-up-team"]
    assert folder_key(team.cwd) == folder_key(str(here)) and not world.quiet
    assert [t.title for t in world.tabs] == ["made-up-team: api", "made-up-team: lead"]  # the lead last
    assert team.members[0].lead and on_team(shown, "made-up-team") and shown.new_team_shown[0] == "made-up-team"


def test_the_teams_panels_new_team_button_opens_the_dialog(qapp, window):
    """New team, in the Teams panel's head left of float: the unified dialog in Team mode, as T again does
    with the panel in front."""
    from tabmancer.desktop import main

    shown = window()
    shown.show_teams()
    qapp.processEvents()
    head = shown.docks["Teams"].titleBarWidget()
    button = next(b for b in head.extras if b.text() == main.NEW_TEAM)  # the settings gear sits right of it
    assert button.isVisible() and button.text() == main.NEW_TEAM and button.toolTip() == main.NEW_TEAM_TIP
    assert button.geometry().right() < head.floater.geometry().left()  # left of float
    dock = shown.docks["Teams"]
    assert dock.property("bitRight") < head.mapTo(dock, button.geometry().topLeft()).x()  # Bit's room ends before it
    QTimer.singleShot(0, button.click)
    until(qapp, lambda: isinstance(QApplication.activeWindow(), UnifiedNewDialog))
    (asked,) = open_of(shown, UnifiedNewDialog)
    assert asked.mode == unifiednew.TEAM_MODE
    asked.reject()
    qapp.processEvents()
    assert not shown.docks["Teams"].visibleRegion().isEmpty() and not open_of(shown, UnifiedNewDialog)


def test_a_new_teams_heads_go_from_its_cards_to_their_places_in_space(qapp, window, world, tmp_path, monkeypatch):
    from tabmancer.desktop import graphspace

    monkeypatch.setattr(graphspace.GraphSpace, "lively", lambda self: True)
    here = made_up_lab(tmp_path)
    shown = window()
    shown.show_teams()
    qapp.processEvents()
    space = shown.teams.space
    asked = by_key(qapp, shown, "T", UnifiedNewDialog)
    assert asked.crew.tint == space.next_tint()  # the cards have the colour the team will have
    asked.filter.setText(str(here))
    asked._enter_filter()
    asked.set_team_name("made-up-team", auto=False)
    asked.prompt.setPlainText("Add a made-up checkout with tests")
    asked.members.setPlainText("lead: plans it\napi: the made-up endpoints\nui: the made-up screens")
    qapp.processEvents()
    marks, stood = dict(asked.crew.owns), {head.name: head.at for head in asked.crew.heads()}
    came: list = []
    arrive = space.arrive
    monkeypatch.setattr(space, "arrive", lambda team, heads, tint: (came.append((team, heads, tint)), arrive(team, heads, tint)))
    QTest.keyClick(asked.team_name, Qt.Key.Key_S, CTRL)
    [(team, heads, tint)] = came
    assert not asked.isVisible() and team.name == "made-up-team" and tint == space.tint("made-up-team")
    assert {name: at for name, at, _ in heads} == stood and set(stood) == {"lead", "api", "ui"}
    assert set(space.arrivals.coming) == {f"made-up-team/{name}" for name in stood}
    for name, coming in ((key.rpartition("/")[2], one) for key, one in space.arrivals.coming.items()):
        assert (coming.at - space.mapFromGlobal(stood[name])).manhattanLength() < 1  # from the very pixels they stood on
    read(qapp, shown)
    assert {name: facemarks.of(f"made-up-team/{name}") for name in stood} == marks  # and the same faces


def test_a_new_team_while_another_tabmancer_changes_the_teams_is_not_made_and_said(qapp, window, world, tmp_path):
    here = made_up_lab(tmp_path)
    shown = window()
    before = teams.load()
    shown.show_teams()
    qapp.processEvents()
    asked = by_key(qapp, shown, "T", UnifiedNewDialog)
    asked.filter.setText(str(here))
    asked._enter_filter()
    asked.set_team_name("made-up-team", auto=False)
    asked.prompt.setPlainText("Add a made-up checkout with tests")
    with config.locked(teams.FILE):
        QTest.keyClick(asked.team_name, Qt.Key.Key_S, CTRL)
    qapp.processEvents()
    assert said(shown) == f"{teams.not_saved_words('made-up-team was not made', config.Busy(teams.FILE))} What you typed is kept: T has it again."
    assert look.AMBER in shown.bit_line.styleSheet() and teams.load() == before and not world.tabs
    assert shown.new_team_shown is None


def test_with_typing_off_a_goal_a_team_at_work_has_or_adds_to_is_said_and_put_on_the_clipboard(qapp, window, world,
                                                                                               monkeypatch):
    from tabmancer.desktop import front, main

    monkeypatch.setattr(front, "TYPES_INTO_TABS", False)  # on, Tell and Join are the terminal's (test_desktop_continue)
    shown = window()
    before = teams.load()
    shown.team_made(TellTeam("shop", "shop-lead", "A made-up request from the user"))
    assert QApplication.clipboard().text() == "A made-up request from the user"
    assert said(shown) == main.TELL_ELSEWHERE.format(team="shop", to="shop-lead")
    shown.team_made(JoinTeam("shop", "docs: the made-up docs", "shop-lead", "Docs joins", "the made-up docs"))
    assert QApplication.clipboard().text() == "the made-up docs"
    assert said(shown) == main.JOIN_ELSEWHERE.format(team="shop") and look.AMBER in shown.bit_line.styleSheet()
    assert teams.load() == before and not world.tabs and shown.new_team_shown is None


def test_a_team_just_made_is_picked_once_a_reading_shows_it_for_a_while(qapp, window, monkeypatch):
    shown = window()
    picked = []
    pick = shown.pick_team
    monkeypatch.setattr(shown, "pick_team", lambda name: (picked.append(name), pick(name)))
    assert [view.name for view in shown.snap.view.teams] == ["shop"]
    shown.show_new_team("made-up later")  # no member has run yet: not listed
    read(qapp, shown)
    assert shown.new_team_shown[0] == "made-up later" and not picked and on_team(shown, "made-up later")  # waited for
    shown.new_team_shown = ("shop", time.monotonic() + 30)  # as if made a moment ago: the next reading picks it
    read(qapp, shown)
    assert picked == ["shop"] and shown.new_team_shown is None and shown.picked_team() == "shop"
    assert shown.teams.space.focused == "shop"
    shown.new_team_shown = ("shop", time.monotonic() - 1)  # too late: forgotten, nothing picked
    read(qapp, shown)
    assert picked == ["shop"] and shown.new_team_shown is None
    shown.show_new_team("shop")  # shown now: picked at once, and forgotten
    assert picked == ["shop", "shop"] and shown.new_team_shown is None


def test_esc_keeps_the_words_for_the_next_n_and_bit_says_so(qapp, window, world, tmp_path):
    made_up_lab(tmp_path)
    shown = window()
    asked = by_key(qapp, shown, "n", UnifiedNewDialog)
    asked.prompt.setPlainText("Fix the made-up login")
    QTest.keyClick(asked.prompt, Qt.Key.Key_Escape)
    qapp.processEvents()
    assert shown.bit_line.text() == unifiednew.KEPT.words and not world.tabs
    asked = by_key(qapp, shown, "n", UnifiedNewDialog)
    assert asked.prompt.toPlainText() == "Fix the made-up login"
    asked.reject()
