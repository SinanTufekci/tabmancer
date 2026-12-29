"""The dashboard's desktop window (`tabmancer desktop`), offscreen over the made-up sessions of
`tabmancer --demo`. Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import base64
import dataclasses
import gc
import importlib
import math
import os
import re
import subprocess
import sys
import threading
import time
import weakref
from datetime import date, datetime, timedelta

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

import shiboken6
from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSize, Qt
from PySide6.QtGui import QContextMenuEvent, QKeyEvent, QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDockWidget,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QWidget,
)
from qt_later import later  # noqa: F401  (a fixture)

from tabmancer import (
    accounts,
    actions,
    actor,
    agy,
    cli,
    commands,
    demo,
    diskclean,
    focus,
    history,
    launch,
    marks,
    palette,
    rowwords,
    sessions,
    shortcuts,
    shutdowns,
    teambus,
    teams,
    usage,
    wrapstory,
)
from tabmancer import viewmodel as VM
from tabmancer.config import Busy, config_dir, merge_json, read_json
from tabmancer.desktop import (
    bitpet,
    commandbar,
    drawer,
    frame,
    graphspace,
    keyslist,
    livedot,
    look,
    main,
    opening,
    peek,
    rail,
    teamgraph,
)
from tabmancer.desktop.cleanup import CleanupDialog
from tabmancer.desktop.history import HEADING as MESSAGES
from tabmancer.desktop.stats import StatsDialog
from tabmancer.desktop.table import COLUMN, PARTS
from tabmancer.desktop.teamkeysdialogs import AddMembersDialog
from tabmancer.desktop.unifiednew import UnifiedNewDialog
from tabmancer.desktop.wrapped import WrappedDialog
from tabmancer.keys import KEYS
from tabmancer.launch import Mode
from tabmancer.search import matches
from tabmancer.teamwords import colours
from tabmancer.tokens import Report, human

look.fonts_for_offscreen()

NBSP = chr(0xA0)
# Times change between two readings a second apart: "2h10m" to "2h09m".
TIMES = re.compile(r"\b\d+h\d{2}m\b|\b\d+[dm]\b")
CLOSE_TABS = actions.close_tabs  # the real one: the demo's world stands in for it (nothing closes there)
OPEN_AT_SHUTDOWN = shutdowns.open_at_shutdown  # the real one: the world below ticks none at the start


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def world(tmp_path, monkeypatch):
    """The demo's made-up world, put back after the test; what its stand-ins were asked to do."""
    for name in frame.DEMO_ENV:  # demo.prepare points these at its own home
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    told: list[str] = []
    for module, name, value in demo.stand_ins(tmp_path, live, told.append):
        monkeypatch.setattr(module, name, value)
    # None ticked at the start, as conftest's fake_home has the terminal dashboard's: the keys act on the
    # one picked. test_the_ones_open_at_the_last_shutdown_come_ticked turns the demo's own back on.
    monkeypatch.setattr(shutdowns, "open_at_shutdown", lambda listed, times: set())
    return told


@pytest.fixture
def window(qapp, world):
    made = []

    def make(width=1500, view="board", workspace="classic"):
        shown = main.MainWindow(start=False, workspace=workspace, **({} if view is None else {"view": view}))  # None: its own
        shown.resize(width, 950)
        shown.show()
        QTest.qWaitForWindowActive(shown, 3000)  # its keys are the active window's
        made.append(shown)
        return shown

    yield make
    for shown in made:
        shown.settle()  # no read left running once the world is put back
        shown.close()
        shown.deleteLater()
    qapp.processEvents()


def wait(qapp, ok, seconds=30.0):
    deadline = time.monotonic() + seconds
    while not ok():
        assert time.monotonic() < deadline, "waited too long"
        qapp.processEvents()
        time.sleep(0.02)


def read(qapp, shown):
    shown.poll()
    wait(qapp, lambda: not shown.waiting)
    if shown.loading is not None and shown.snap is not None:  # Bit still on its way down: on its floor now
        shown.loading.skip()
    qapp.processEvents()


def plain(html: str) -> str:
    made = QTextDocument()
    made.setHtml(html)
    return made.toPlainText().replace(NBSP, " ")


def test_it_opens_on_the_demo(qapp, window):
    shown = window()
    read(qapp, shown)
    assert shown.snap is not None and len(shown.snap.sessions) >= len(demo.SESSIONS)  # and the team's agy member
    listed = len(shown.snap.sessions)
    assert shown.info.text() == VM.info_words(listed, 0, 14)[0] == f"{listed} sessions, last 14 days"
    assert list(shown.docks) == ["Sessions", "Preview", "Projects", "Tokens", "Teams"]  # no Team panel: Teams focuses
    assert all(dock.isVisible() for dock in shown.docks.values())
    assert shown.windowTitle() == "tabmancer"
    assert [w for w in qapp.topLevelWidgets() if w.isVisible()] == [shown]  # no panel a window of its own
    assert qapp.activeWindow() is shown  # so nothing took its keys
    assert shown.engine.state.told_limit and " limit until " in shown.bit_line.text()  # the demo's stopped,
    shown.said_timer.timeout.emit()  # as the terminal says them; then who acts: none in its made-up world
    assert shown.bit_line.text() == main.NONE_ACTS
    shown.tick()
    assert re.fullmatch(r"\d\d:\d\d:\d\d", shown.clock.text()) and plain(shown.live.text()) == "● live"


def test_a_breath_of_the_live_dot_draws_its_own_few_pixels_and_nothing_else(qapp, window):
    """The top bar's live dot breathing: only its dot's pixels drawn again, never the bar, the window or a
    panel (a label given new words each tick drew them all, twice: 20 of the window's flushes a second)."""
    shown = window()
    shown.loading.hide()  # it draws over the window till the first reading is in
    painted: list[tuple[QWidget, QRect]] = []

    class Seen(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Type.Paint and isinstance(obj, QWidget) and obj.window() is shown:
                painted.append((obj, QRect(obj.mapTo(shown, event.rect().topLeft()), event.rect().size())))
            return False

    seen = Seen()
    qapp.installEventFilter(seen)
    try:
        for _ in range(30):  # first what the window still draws after showing: till 100 ms pass with nothing
            painted.clear()
            QTest.qWait(100)
            if not painted:
                break
        assert painted == []
        for k in range(2 * livedot.LEVELS + 1):  # down and up a whole breath, a step each tick
            shown.live.breathe(abs(1 - k / livedot.LEVELS))
            qapp.processEvents()
    finally:
        qapp.removeEventFilter(seen)
    dot = QRect(shown.live.mapTo(shown, QPoint(0, 0)), shown.live.dot_rect().size())
    assert sum(obj is shown.live for obj, _ in painted) >= 2 * livedot.LEVELS
    for at, level in ((1.5 * math.pi / 2.2, 0), (0.5 * math.pi / 2.2, livedot.LEVELS)):  # the tick's breath
        shown.started = time.monotonic() - at
        shown.tick()
        assert shown.live.level == level
    assert [(type(obj).__name__, rect) for obj, rect in painted if not dot.contains(rect)] == []


def test_with_nobody_seeing_it_the_windows_beat_does_nothing_and_goes_on_once_it_is_back(qapp, window, monkeypatch):
    shown = window()
    read(qapp, shown)
    shown.set_view("table")
    beats = []
    monkeypatch.setattr(shown.table, "tick", beats.append)
    shown.tick()
    assert len(beats) == 1
    shown.showMinimized()
    shown.clock.setText("then")
    shown.tick()
    assert len(beats) == 1 and shown.clock.text() == "then"
    shown.showNormal()
    shown.tick()
    assert len(beats) == 2 and shown.clock.text() != "then"
    shown.setVisible(False)  # in the tray
    shown.tick()
    assert len(beats) == 2
    shown.setVisible(True)


def test_every_dashboard_key_is_in_the_menus(qapp, window):
    shown = window()
    in_menus = {action.data() for menu in shown.menus.findChildren(QMenu) for action in menu.actions()}
    for _group, keys in main.WINDOW_KEYS:  # keys.py's, and the terminal team view's g, d and H
        for key, _action, words in keys:
            made = shown.actions_by_key[key]
            assert key in in_menus
            assert made.isEnabled() is (key in main.HERE)
            assert made.toolTip() == (words if key in main.HERE else f"{words}. {main.done_where(key)}")
            assert made.shortcuts()  # its key is named beside it, greyed or not
    assert {key for _group, keys in main.WINDOW_KEYS for key, _a, _w in keys} == set(shown.actions_by_key)
    assert ({key for _group, keys in KEYS for key, _a, _w in keys} | {"g", "d", "H", "Del", "y"}) - main.LEFT_OUT \
        == set(shown.actions_by_key)
    assert set(shown.keybar.keys) - {commandbar.KEY} <= set(shown.actions_by_key)  # the dashboard's keys, and the palette
    assert shown.actions_by_key["?"].shortcuts()[0].toString() == "?"


def test_short_of_room_the_plan_goes_then_the_email_is_cut(qapp, window):
    shown = window()
    read(qapp, shown)
    assert plain(shown.account.text()) == "you@example.com · Max 5x"
    shown.resize(860, 950)
    qapp.processEvents()
    # the window's own least width may leave room: the bar made as wide as the rest of it and 12 cells (the email
    # cut), measured in this font, not a set width taken off (Linux's font is wider: nothing was left)
    row, cell = shown.topbar.layout(), shown.account.fontMetrics().horizontalAdvance("0")
    taken = (sum(part.sizeHint().width() for part in (shown.brand, shown.pills, shown.usage, shown.live, shown.clock))
             + row.spacing() * 6 + row.contentsMargins().left() + row.contentsMargins().right())
    shown.topbar.setMaximumWidth(taken + cell * 12 + cell // 2)
    qapp.processEvents()
    shown.fit_accounts()
    narrow = plain(shown.account.text())
    assert narrow != "you@example.com · Max 5x" and "Max 5x" not in narrow and narrow  # Claude's stays


def test_the_layout_is_kept(qapp, window):
    shown = window()
    shown.docks["Preview"].close()
    shown.close()
    kept = read_json(frame.LAYOUT_FILE)
    assert set(kept["main"]) == {"geometry", "state", "docks"}
    assert kept["main"]["docks"] == sorted(dock.objectName() for dock in shown.docks.values())
    again = window()
    assert again.docks["Preview"].isHidden()
    again.reset_layout()
    assert not any(dock.isHidden() for dock in again.docks.values())


def test_a_panel_new_since_the_layout_was_kept_goes_where_it_starts(qapp, window):
    old = window()
    old.removeDockWidget(old.docks["Teams"])  # its layout as kept before the Teams panel
    old.close()
    kept = read_json(frame.LAYOUT_FILE)["main"]
    merge_json(frame.LAYOUT_FILE, main={"geometry": kept["geometry"], "state": kept["state"]})  # before it named them
    shown = window()
    space = shown.docks["Teams"]
    assert docked_under(shown, space, shown.docks["Preview"]) and not space.isHidden()  # not squeezed in elsewhere
    shown.show_teams()
    qapp.processEvents()
    assert not space.visibleRegion().isEmpty() and shown.teams_in_front()
    space.close()
    shown.close()
    again = window()
    assert again.docks["Teams"].isHidden()  # known now, and closed: it stays so


def docked_under(shown, upper, lower) -> bool:
    """lower sits right under upper, as wide, in the same side area."""
    one, other = upper.geometry(), lower.geometry()
    return (shown.dockWidgetArea(upper) == shown.dockWidgetArea(lower) and one.left() == other.left()
            and one.width() == other.width() and 0 <= other.top() - one.bottom() <= 12)


def test_the_teams_panel_is_over_preview_and_projects_and_tokens_take_the_left_column(qapp, window):
    """Sinan's pick C: Projects on the left, the Tokens panel under it at the column's foot (2026-12-02); on the right
    the Teams panel over Preview, about half each, at the window's size and at a bigger one."""
    shown = window()
    projects, teams, preview = shown.docks["Projects"], shown.docks["Teams"], shown.docks["Preview"]
    tokens = shown.docks["Tokens"]
    for width, height in ((1500, 950), (1936, 1048)):
        shown.resize(width, height)
        qapp.processEvents()
        assert docked_under(shown, teams, preview) and not teams.isHidden()
        assert shown.dockWidgetArea(teams) == Qt.DockWidgetArea.RightDockWidgetArea
        assert shown.dockWidgetArea(projects) == Qt.DockWidgetArea.LeftDockWidgetArea
        assert docked_under(shown, projects, tokens) and shown.dockWidgetArea(tokens) == shown.dockWidgetArea(projects)
        column, side = projects.geometry().united(tokens.geometry()), teams.geometry().united(preview.geometry())
        assert (column.top(), column.bottom()) == (side.top(), side.bottom())  # Tokens at the corner, nothing under
        listed = shown.docks["Sessions"].geometry()
        assert column.right() < listed.left() < listed.right() < side.left()  # the list between them
        assert 0.45 <= teams.height() / (teams.height() + preview.height()) <= 0.55
    assert [label.text() for label in shown.rail.findChildren(QLabel) if label.text() == "TEAMS"] == []  # moved out


def test_a_layout_kept_before_layout_5_starts_as_new_and_one_without_teams_gets_them_over_preview(qapp, window):
    shown = window()
    teams = shown.docks["Teams"]
    shown.splitDockWidget(shown.docks["Projects"], teams, Qt.Orientation.Vertical)  # where look 2 first had it
    shown.close()
    kept = read_json(frame.LAYOUT_FILE)["main"]
    for version in (3, 4):  # 3 had a Team tab, 4 the tokens inside Projects
        stale = base64.b64encode(bytes(shown.saveState(version).data())).decode("ascii")
        merge_json(frame.LAYOUT_FILE, main={**kept, "state": stale})
        assert frame.LAYOUT_VERSION == 5 and frame.restore_layout(QMainWindow(), "main") is None  # refused: as new
    again = window()
    assert docked_under(again, again.docks["Teams"], again.docks["Preview"])
    again.removeDockWidget(again.docks["Teams"])  # a layout 3 kept without the panel
    again.close()
    kept = read_json(frame.LAYOUT_FILE)["main"]
    merge_json(frame.LAYOUT_FILE, main={**kept, "docks": [n for n in kept["docks"] if n != teams.objectName()]})
    third = window()
    assert docked_under(third, third.docks["Teams"], third.docks["Preview"]) and not third.docks["Teams"].isHidden()
    third.docks["Preview"].close()  # Preview closed in a layout kept without Teams: Teams in its place
    third.removeDockWidget(third.docks["Teams"])
    third.close()
    kept = read_json(frame.LAYOUT_FILE)["main"]
    merge_json(frame.LAYOUT_FILE, main={**kept, "docks": [n for n in kept["docks"] if n != teams.objectName()]})
    fourth = window()
    assert fourth.docks["Preview"].isHidden() and not fourth.docks["Teams"].isHidden()
    assert fourth.dockWidgetArea(fourth.docks["Teams"]) == Qt.DockWidgetArea.RightDockWidgetArea
    fourth.docks["Preview"].show()  # and back: under Teams, not across the window's bottom
    qapp.processEvents()
    assert docked_under(fourth, fourth.docks["Teams"], fourth.docks["Preview"])


def test_the_teams_panel_counts_the_teams_and_says_when_there_are_none(qapp, window):
    shown = window()
    read(qapp, shown)
    head, panel = shown.docks["Teams"].titleBarWidget(), shown.teams
    teams_now = len(shown.snap.view.teams)
    lone = sum(1 for s in shown.snap.view.sessions if s.open and s.team is None and not s.hidden)
    assert teams_now and lone and panel.lone() == lone  # the demo's open lone sessions are in the space too
    assert head.count.text() == f"{teams_now} team{'s' if teams_now > 1 else ''} · {lone} lone" and panel.none.isHidden()
    shown.snap = dataclasses.replace(shown.snap, view=dataclasses.replace(shown.snap.view, teams=[]))
    shown.refilter()
    assert head.count.text() == f"{lone} lone" and not panel.none.isHidden() and panel.teams.cards == []
    shown.snap = dataclasses.replace(shown.snap, view=dataclasses.replace(shown.snap.view, sessions=[]))
    shown.refilter()
    assert head.count.isHidden()  # nothing at all: no count
    assert panel.none.text() == rail.NO_TEAMS


def test_t_puts_the_keys_on_the_teams_panel_and_enter_on_a_teams_card_eases_it_onto_that_team(qapp, window):
    shown = window()
    read(qapp, shown)
    space, listed = shown.teams.space, shown.docks["Sessions"]
    assert space.focused is None and not shown.teams_in_front()  # every team at first, the keys on the list
    shown.actions_by_key["T"].trigger()
    qapp.processEvents()
    assert shown.teams_in_front() and space.focused is None and not listed.visibleRegion().isEmpty()
    assert not [d for d in shown.findChildren(UnifiedNewDialog) if d.isVisible()]
    shown.table.setFocus()  # back on the list: Enter on a team's card eases the space onto that team
    last = shown.snap.view.teams[-1]
    assert shown.board.reveal(VM.TEAM_CARD + last.name)
    shown.actions_by_key["Enter"].trigger()
    qapp.processEvents()
    assert space.focused == last.name and shown.teams_in_front() and not listed.visibleRegion().isEmpty()
    QTest.keyClick(space, Qt.Key.Key_Escape)  # Esc: every team again
    assert space.focused is None
    assert "T" not in shown.keybar.dim  # the key bar and the menus in step
    assert shown.keybar.dim == {key for key in shown.keybar.keys
                                if key != commandbar.KEY and not shown.actions_by_key[key].isEnabled()}


def test_the_sessions_panel_is_the_board(qapp, window):
    shown = window()
    read(qapp, shown)
    snap, board = shown.snap, shown.board
    expected = VM.board(VM.visible(snap.sessions.values(), lambda s: s.session_id in snap.hidden),
                        snap.team_states, snap.pinned)
    assert [(lane.key, lane.items, lane.count) for lane in board.lanes] == \
        [(lane.key, lane.items, lane.count) for lane in expected]
    on_cards = {band.key for pane in board.panes.values() for band in pane.bands}
    assert on_cards == {key for lane in expected if not lane.folded for key in lane.items}
    assert any(key.startswith(VM.TEAM_CARD) for key in on_cards)  # the demo's team, one card
    assert shown.docks["Sessions"].isAncestorOf(board)
    first = board.pick
    assert first == board.keys()[0] and board.hasFocus()  # the arrows pick from the start
    QTest.keyClick(board, Qt.Key.Key_Down)
    assert board.pick == board.keys()[1]
    views = shown.view_actions
    assert [action.text() for action in views.values()] == ["Board", "Table", "Live"] and views["board"].isChecked()
    assert all(action.isEnabled() and action.toolTip() for action in views.values())


def test_the_window_opens_on_the_table_with_no_switch_over_it(qapp, window):
    """Sinan's call (2026-11-30): the window opens on the Table, and no switch under the top bar; the Board
    and the Live view are in the Views menu (at its top) and Ctrl+K, and l goes back to the view before."""
    shown = window(view=None)
    read(qapp, shown)
    table, board = shown.table, shown.board
    assert shown.view == "table" and shown.sessions_shown.currentWidget() is table and table.hasFocus()
    assert not table.live and shown.hint.text() == main.HINTS["table"] and table.keys
    assert not [button for button in shown.findChildren(QPushButton) if button.objectName() == "view"]
    assert set(shown.classic_view_btns) == {"table", "board", "live"} and shown.classic_space_btn.isVisible()
    menu = shown.menus_by_group["Views"].actions()
    assert [action.text() for action in menu[:3]] == ["Board", "Table", "Live"] and menu[3].isSeparator()
    assert menu[4] is shown.actions_by_key["l"]  # then its keys, as before
    views = shown.view_actions
    assert shown.view_group.isExclusive() and [name for name, action in views.items() if action.isChecked()] == \
        ["table"]
    views["board"].trigger()  # Views ▸ Board
    assert shown.view == "board" and shown.sessions_shown.currentWidget() is board and board.hasFocus()
    assert views["board"].isChecked() and not views["table"].isChecked() and shown.hint.text() == main.HINTS["board"]
    shown.open_commands()  # Ctrl+K: the views by name, the one shown saying so
    bar = shown.command_bar
    jumps = {entry.target: entry for entry in bar.entries if entry.kind == "view"}
    assert list(jumps) == ["board", "table", "live"] and jumps["board"].group == "shown now"
    assert all(jumps[name].said == main.VIEW_TIPS[name] for name in jumps)
    QTest.keyClicks(bar.line, "live")
    assert bar.picked() == jumps["live"]
    QTest.keyClick(bar.line, Qt.Key.Key_Return)
    assert shown.view == "live" and views["live"].isChecked() and shown.last_hour.hasFocus()
    QTest.keyClick(shown, Qt.Key.Key_L)  # l: back to the view the palette left
    assert shown.view == "board" and views["board"].isChecked()
    QTest.keyClick(shown, Qt.Key.Key_L)
    assert shown.view == "live"
    views["table"].trigger()
    QTest.keyClick(shown, Qt.Key.Key_L)
    assert shown.view == "live" and views["live"].isChecked()
    QTest.keyClick(shown, Qt.Key.Key_L)
    assert shown.view == "table"
    live = window(view="live")  # as `tabmancer live` asks for it
    assert live.view == "live" and live.sessions_shown.currentWidget() is live.last_hour
    assert live.view_actions["live"].isChecked() and live.hint.text() == main.HINTS["live"]
    QTest.keyClick(live, Qt.Key.Key_L)
    assert live.view == "table"
    assert window(view="cards").view == "table"  # a view it does not know: its own


def test_the_table_lists_as_the_terminal_does_live_has_the_open_ones_and_the_pick_goes_along(qapp, window):
    shown = window()
    read(qapp, shown)
    board, table, drawer = shown.board, shown.table, shown.drawer
    cards = board.keys()
    session = next(key for key in cards if not key.startswith(VM.TEAM_CARD))
    board.move(session)
    views = shown.view_actions
    views["table"].trigger()
    assert shown.view == "table" and shown.sessions_shown.currentWidget() is table and table.hasFocus()
    assert views["table"].isChecked() and shown.hint.text() == main.HINTS["table"]
    assert table.shown == shown.shown()
    assert table.keys == [key for key, _ in rowwords.keys(table.listing)]  # the terminal's rows (test_rowwords)
    assert table.pick == session and drawer.key == session  # the pick came along
    QTest.keyClick(table, Qt.Key.Key_Down)
    assert drawer.key == main.drawer_key(table.pick) != session
    team = shown.snap.view.teams[0].name
    shown.run_command(commands.Command("team", team, target=team))  # Ctrl+K's jump, in the table
    assert table.pick == rowwords.TEAM_ROW + team and drawer.key == VM.TEAM_CARD + team
    press(shown, "e")  # e unfolds it, as in the terminal (Enter: its Team panel tab)
    assert team in table.unfolded and table.keys.index(rowwords.TEAM_ROW + team) < len(table.keys) - 1
    QTest.keyClick(shown, Qt.Key.Key_1)  # 1 2 3 narrow the table too
    assert shown.card == "open" and table.shown == shown.shown()
    QTest.keyClick(shown, Qt.Key.Key_1)
    QTest.keyClick(shown, Qt.Key.Key_L)  # l: the live view
    live = shown.last_hour
    assert shown.view == "live" and views["live"].isChecked() and shown.sessions_shown.currentWidget() is live
    assert live.shown == shown.shown() == VM.visible(shown.snap.sessions.values(), lambda s: False, live=True)
    assert set(live.keys) == {s.session_id for s in live.shown}
    assert drawer.key == live.pick == shown.picked_now()
    shown.tick()  # what moves, moves
    QTest.keyClick(shown, Qt.Key.Key_L)  # l again: back where it was
    assert shown.view == "table" and drawer.key == live.pick
    picked = drawer.key
    views["board"].trigger()
    assert shown.sessions_shown.currentWidget() is board and board.hasFocus()
    assert board.pick == board.card_of(picked)  # a member's: its team's card


def test_a_layout_kept_with_the_cards_panel_opens_without_it(qapp, window):
    old = window()
    cards = QDockWidget("Cards", old)  # the panel the board's lane headings took over
    cards.setObjectName("dock-cards")
    old.splitDockWidget(old.docks["Projects"], cards, Qt.Orientation.Vertical)
    old.close()
    assert "dock-cards" in read_json(frame.LAYOUT_FILE)["main"]["docks"]
    shown = window()
    read(qapp, shown)
    listed = shown.docks["Sessions"]
    assert not listed.isHidden() and listed.width() > 400 and not listed.visibleRegion().isEmpty()
    assert not any(dock.isHidden() for dock in shown.docks.values())
    panels = next(a.menu() for a in shown.menus.actions() if a.text() == "&Panels")
    assert "Cards" not in [action.text() for action in panels.actions()]


def test_views_says_how_much_moves(qapp, window):
    shown = window()
    read(qapp, shown)
    views = shown.menus_by_group["Views"]
    assert "Reduce motion" in [action.text() for action in views.actions()]
    picks = {str(action.data()): action for action in shown.motion.group.actions()}
    assert list(picks) == list(teamgraph.MOTIONS) and picks["full"].isChecked()
    graph = shown.teams.space
    assert graph.mode == "full"
    picks["off"].trigger()
    assert read_json("config.json")["motion"] == "off" and graph.mode == "off"
    assert picks["off"].isChecked() and not picks["full"].isChecked() and shown.table.motion == "off"
    picks["full"].trigger()
    assert graph.mode == "full" and shown.table.motion == "full"


def test_free_disk_space_in_settings_opens_the_clean_up_and_what_moved_reads_the_sessions_again(
        qapp, window, monkeypatch):
    """tabmancer cleanup in the window: a Settings entry, not a key. Nothing reaches the Recycle Bin."""
    moved = []
    monkeypatch.setattr(diskclean, "_trash_one", lambda path: moved.append(path))
    monkeypatch.setattr(diskclean, "collect", list)  # no sessions on this disk
    shown = window()
    polled = []
    monkeypatch.setattr(shown, "poll", lambda: polled.append(True))
    (entry,) = [a for a in shown.menus_by_group["Settings and the rest"].actions() if a.text() == main.CLEAN_UP]
    assert entry.isEnabled() and entry.toolTip() == main.CLEAN_UP_TIP and diskclean.BIN in entry.toolTip()
    assert entry.data() is None  # no key of the dashboard's
    entry.trigger()
    (listed,) = [d for d in shown.findChildren(CleanupDialog) if d.isVisible()]
    assert listed.windowModality() == Qt.WindowModality.WindowModal
    listed.disk.settle()
    wait(qapp, lambda: not listed.busy)
    assert polled == []
    listed.changed.emit()  # some moved
    assert polled == [True] and moved == []
    listed.reject()
    demo_one = main.MainWindow(start=False, demo=True)
    try:
        (entry,) = [a for a in demo_one.menus_by_group["Settings and the rest"].actions()
                    if a.text() == main.CLEAN_UP]
        assert not entry.isEnabled() and entry.toolTip() == main.CLEAN_UP_DEMO
    finally:
        demo_one.settle()
        demo_one.close()
        demo_one.deleteLater()


def test_desktop_shortcut_in_settings_makes_it_on_a_thread_and_bit_says_what_came_of_it(
        qapp, window, monkeypatch, tmp_path):
    """tabmancer shortcut in the window (Windows): made, made again, or why not, said by Bit; never on the real
    desktop (TABMANCER_SHORTCUT_DIR), never in the demo, not off Windows."""
    monkeypatch.setattr(main, "shortcut_offered", lambda: True)
    monkeypatch.setenv("TABMANCER_SHORTCUT_DIR", str(tmp_path))
    asked, gate = [], threading.Event()

    def window_shortcut(folder):
        asked.append((folder, threading.current_thread() is threading.main_thread()))
        gate.wait(5)
        if len(asked) == 3:
            raise OSError("PowerShell said no")
        (folder / "tabmancer.lnk").write_bytes(b"")
        return folder / "tabmancer.lnk"

    monkeypatch.setattr(shortcuts, "window_shortcut", window_shortcut)
    shown = window()
    said = []
    monkeypatch.setattr(shown, "say_note", lambda words, seconds, severity: said.append((words, severity)))

    def entry_of(made):
        (entry,) = [a for a in made.menus_by_group["Settings and the rest"].actions() if a.text() == main.SHORTCUT]
        return entry

    entry = entry_of(shown)
    assert entry.isEnabled() and entry.toolTip() == main.SHORTCUT_TIP and entry.data() is None  # no key
    entry.trigger()
    entry.trigger()  # while the first is at work: no second
    gate.set()
    wait(qapp, lambda: said)
    assert said == [(main.SHORTCUT_MADE, "")] and asked == [(tmp_path, False)]  # off the window's thread
    shown.shortcutter.join(5)
    said.clear()
    asked.clear()
    for count, words, severity in ((1, main.SHORTCUT_AGAIN, ""), (2, main.SHORTCUT_AGAIN, ""),
                                   (3, main.SHORTCUT_FAILED.format(error="PowerShell said no"), "warning")):
        entry.trigger()
        wait(qapp, lambda count=count: len(said) == count)
        assert said[-1] == (words, severity)
        shown.shortcutter.join(5)
    assert asked == [(tmp_path, False)] * 3
    monkeypatch.setattr(main, "shortcut_offered", lambda: False)
    assert not entry_of(window()).isEnabled() and entry_of(window()).toolTip() == main.SHORTCUT_ELSEWHERE
    monkeypatch.setattr(main, "shortcut_offered", lambda: True)
    demo_one = main.MainWindow(start=False, demo=True)
    try:
        assert not entry_of(demo_one).isEnabled() and entry_of(demo_one).toolTip() == main.SHORTCUT_DEMO
    finally:
        demo_one.settle()
        demo_one.close()
        demo_one.deleteLater()


def every_key(keys) -> list[tuple[str, str]]:
    return [(key, words) for _group, entries in keys for key, _action, words in entries]


def test_the_menus_and_the_palette_name_a_key_by_words_that_stand_alone(qapp, window):
    """Cut at its first comma, a key's sentence came to "This list", "Find by project" or "Bit lively" (26 Dec)."""
    shown = window()
    keys = {key: words for _group, entries in main.WINDOW_KEYS for key, _action, words in entries}
    assert set(main.MENU_WORDS) <= set(keys)
    said = {key: action.text().replace("&&", "&") for key, action in shown.actions_by_key.items()}
    assert said["?"] == "All keys" and said["/"] == "Find by project, title or anything said"
    cut = {key for key, words in keys.items() if key not in main.MENU_WORDS
           and len(commands.short(words)) < len(words.split(" (")[0].split("; ")[0].split(": ")[0])}
    assert not cut  # a key whose sense goes on past the cut has words of its own
    views = [action.text() for action in shown.menus_by_group["Views"].actions() if action.text()]
    assert len(views) == len(set(views)) and not [words for words in views if "live view" in words.lower()]
    shown.open_commands()
    assert {c.key: c.words for c in shown.command_bar.shown if c.kind == "key"} == said


def test_a_key_held_down_is_one_press(qapp, window):
    """x, d and h on a team wait for a second press; held down a key comes again by itself, and that did it (26 Dec)."""
    assert not [key for key, action in window().actions_by_key.items() if action.autoRepeat()]


def test_ctrl_k_lists_every_key_and_runs_the_menus_own_action(qapp, window):
    shown = window()
    read(qapp, shown)
    QTest.keyClick(shown, Qt.Key.Key_K, Qt.KeyboardModifier.ControlModifier)
    bar = shown.command_bar
    assert bar.isVisible() and bar.line.text() == ""
    keys = [c for c in bar.shown if c.kind == "key"]
    assert [(c.key, c.said) for c in keys] == every_key(main.WINDOW_KEYS)  # in the menus' order and words
    assert {c.key for c in keys if c.enabled} == main.HERE and not bar.grab().isNull()
    ran = []
    shown.actions_by_key["T"].triggered.connect(lambda *_: ran.append(1))
    QTest.keyClicks(bar.line, "teams")
    assert bar.picked().key == "T" and bar.note.text() == bar.picked().said
    QTest.keyClick(bar.line, Qt.Key.Key_Return)
    assert len(ran) == 1 and not bar.isVisible()  # the menu's own action ran (T: the Teams panel)
    assert shown.teams_in_front()
    assert not [d for d in shown.findChildren(UnifiedNewDialog) if d.isVisible()]
    assert (commandbar.KEY, "commands") in main.KEY_BAR and commandbar.KEY not in shown.keybar.dim


def test_a_greyed_command_says_why_and_does_nothing(qapp, window):
    shown = window()
    read(qapp, shown)
    shown.open_commands()
    bar = shown.command_bar
    QTest.keyClicks(bar.line, "preview beside the list")
    assert bar.picked().key == "V" and not bar.picked().enabled  # the terminal's own: greyed here
    assert bar.note.text() == main.TERMINALS["V"]
    ran = []
    shown.actions_by_key["V"].triggered.connect(lambda *_: ran.append(1))
    QTest.keyClick(bar.line, Qt.Key.Key_Return)
    assert bar.isVisible() and ran == []
    QTest.keyClicks(bar.line, "zzqqx")
    assert bar.shown == [] and bar.note.text() == commandbar.NOTHING
    QTest.keyClick(bar.line, Qt.Key.Key_Return)  # nothing picked: nothing happens
    QTest.keyClick(bar.line, Qt.Key.Key_Escape)
    assert not bar.isVisible()


def test_u_and_w_open_the_stats_and_wrapped_over_the_counted_tokens(qapp, window, monkeypatch):
    asked = []

    def collect(days=None):  # the stats' period counted again: slow enough to be under way
        asked.append(days)
        time.sleep(0.5)
        return Report(date.today() - timedelta(days=(days or 60) - 1), days or 60)

    monkeypatch.setattr(history, "collect", collect)
    told = []
    monkeypatch.setattr(main.wraptell, "told", lambda last, period, **_: told.append((last, period)) or wrapstory.Story(period, ()))
    shown = window()
    read(qapp, shown)
    report = shown.snap.report
    assert report is not None and shown.actions_by_key["u"].isEnabled() and shown.actions_by_key["W"].isEnabled()
    shown.actions_by_key["u"].trigger()
    stats = [dialog for dialog in shown.findChildren(StatsDialog) if dialog.isVisible()]
    assert len(stats) == 1 and stats[0].report is report and stats[0].sessions == shown.snap.sessions
    assert stats[0].windowModality() == Qt.WindowModality.WindowModal
    wait(qapp, lambda: asked)  # what it was given shown, the period is counted again off the window's thread
    shown.settle()  # that count waited for too, as the window's own reads
    assert asked[0] == report.days and not any(thread.is_alive() for thread in stats[0].worker.workers)
    session = next(s for s in shown.snap.sessions.values() if not s.title.startswith("shop-"))
    shown.set_project(sessions.folder_key(next(s.cwd for s in shown.snap.sessions.values() if s.cwd != session.cwd)))
    stats[0].pick_session(session.session_id)  # picked there: closed, and shown in the list, the filter that hid it off
    assert not stats[0].isVisible() and not shown.narrowed() and shown.board.pick == session.session_id
    shown.actions_by_key["W"].trigger()
    cards = [dialog for dialog in shown.findChildren(WrappedDialog) if dialog.isVisible()]
    assert len(cards) == 1 and cards[0].last == wrapstory.finished(date.today())  # the week that ended on Thursday
    wait(qapp, lambda: told)  # told off the window's thread
    assert told == [(cards[0].last, "week")]
    cards[0].reject()
    shown.snap = dataclasses.replace(shown.snap, report=None)  # before the store's first count
    shown.actions_by_key["u"].trigger()
    assert shown.bit_line.text() == main.NOT_COUNTED.format(key="u")
    assert not [dialog for dialog in shown.findChildren(QDialog) if dialog.isVisible()]


def test_a_session_or_a_team_by_name_picks_its_card(qapp, window):
    shown = window()
    read(qapp, shown)
    board, bar = shown.board, shown.command_bar
    done = next(lane for lane in board.lanes if lane.key == "done")
    assert done.folded and done.items
    target = done.items[0]
    title = next(view.title for view in shown.snap.view.sessions if view.id == target)
    shown.open_commands()
    QTest.keyClicks(bar.line, title)
    assert bar.picked() == next(c for c in bar.shown if c.kind == "session" and c.target == target)
    QTest.keyClick(bar.line, Qt.Key.Key_Return)
    assert board.pick == target and board.over_with.isVisible()  # DONE opened to show it
    assert board.hasFocus()
    team = shown.snap.view.teams[0]
    shown.open_commands()
    QTest.keyClicks(bar.line, f"team {team.name}")
    QTest.keyClick(bar.line, Qt.Key.Key_Return)
    assert board.pick == VM.TEAM_CARD + team.name
    board.move(target)
    member = next(m.session for m in team.members if m.session)
    shown.run_command(commands.Command("session", "a member", target=member))
    assert board.pick == VM.TEAM_CARD + team.name  # a member's session is on its team's card


def lanes(board) -> list[tuple[str, list[str], int]]:
    return [(lane.key, list(lane.items), lane.count) for lane in board.lanes]


def lanes_over(snap, **filters) -> list[tuple[str, list[str], int]]:
    """The board over the terminal dashboard's list with these filters (its visible(): VM.visible)."""
    shown = VM.visible(snap.sessions.values(), lambda s: s.session_id in snap.hidden, **filters)
    return [(lane.key, list(lane.items), lane.count) for lane in VM.board(shown, snap.team_states, snap.pinned)]


def click_project(qapp, shown, key: str) -> None:
    projects = shown.rail.projects
    index = next(i for i, row in enumerate(projects.rows) if row.key == key)
    QTest.mouseClick(projects, Qt.MouseButton.LeftButton, pos=QPoint(30, int(projects.top_of(index) + rail.ROW / 2)))
    qapp.processEvents()


def test_the_rail_lists_the_projects_and_a_click_narrows_every_lane(qapp, window):
    shown = window()
    read(qapp, shown)
    snap, projects = shown.snap, shown.rail.projects
    in_sight = [s for s in snap.sessions.values() if s.session_id not in snap.hidden]
    assert projects.rows == VM.project_rows(in_sight, None, VM.project_signs(snap.view.projects))  # the sidebar's
    assert projects.rows[0] == VM.ProjectRow(VM.ALL_PROJECTS, "All projects", len(in_sight))
    names = [row.name for row in projects.rows[1:]]
    assert names == sorted(names, key=str.casefold)
    assert {row.mark for row in projects.rows[1:]} >= {"waiting", "open", "continue"}  # the demo has each
    assert any(row.git for row in projects.rows) and not projects.grab().isNull()
    shop = next(row for row in projects.rows if row.name == "shop")
    click_project(qapp, shown, shop.key)
    assert shown.project == projects.pick == shop.key
    assert lanes(shown.board) == lanes_over(snap, project=shop.key)  # the terminal dashboard's rows
    assert {s.project for s in shown.shown()} == {"shop"} and shown.pills.text() == "in shop"
    assert "a click shows every project again" in projects.tip(shop)
    click_project(qapp, shown, shop.key)  # the same again: every project
    assert shown.project == VM.ALL_PROJECTS and lanes(shown.board) == lanes_over(snap)
    assert shown.pills.text() == ""
    click_project(qapp, shown, shop.key)
    click_project(qapp, shown, VM.ALL_PROJECTS)
    assert shown.project == VM.ALL_PROJECTS


def heading(board, lane: str):
    return next(title for titles in board.heads.values() for title in titles.titles if title.lane.key == lane)


def click_heading(board, lane: str) -> None:
    widget = next(titles for titles in board.heads.values() if any(title.lane.key == lane for title in titles.titles))
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton, pos=QPoint(round(heading(board, lane).x) + 20, 18))


def test_1_2_3_and_a_lane_heading_narrow_the_board_as_the_cards_count(qapp, window):
    shown = window()
    read(qapp, shown)
    board = shown.board
    for key, card in (("1", "open"), ("2", "waiting"), ("3", "continue")):
        QTest.keyClick(shown, key)
        assert shown.card == card and board.on == card
        assert lanes(board) == lanes_over(shown.snap, card=card)
        assert shown.pills.text() == f"only {main.title_of(card)} · {key} shows all"
        assert heading(board, card).lit and "every lane again" in heading(board, card).tip
        if card == "open":  # the open ones: those that need you too
            counts = {lane[0]: lane[2] for lane in lanes(board)}
            assert counts["waiting"] and counts["open"] and not counts["continue"] and not counts["done"]
        QTest.keyClick(shown, key)  # again: everything
        assert shown.card is None and lanes(board) == lanes_over(shown.snap)
    click_heading(board, "waiting")
    assert shown.card == "waiting" and heading(board, "waiting").lit
    click_heading(board, "waiting")
    assert shown.card is None and not heading(board, "waiting").lit
    board.fold("done", False)  # DONE's heading still folds it: it is no card
    click_heading(board, "done")
    assert shown.card is None and next(lane for lane in board.lanes if lane.key == "done").folded


def test_slash_finds_by_words_and_by_what_was_said(qapp, window):
    shown = window()
    read(qapp, shown)
    snap, box = shown.snap, shown.filter_box
    QTest.keyClick(shown, Qt.Key.Key_Slash)
    assert box.hasFocus()
    QTest.keyClicks(box, "login 2")  # typed into the box, not the window's keys
    assert shown.words == "login 2" and shown.card is None
    box.clear()
    QTest.keyClicks(box, "login")
    assert lanes(shown.board) == lanes_over(snap, text="login", said_in=shown.said_in)
    assert "Fix the login redirect loop" in {s.title for s in shown.shown()}
    assert shown.pills.text() == "“login”"
    api = next(s.session_id for s in snap.sessions.values() if s.title == "Rate limiting for the public API")
    box.clear()
    QTest.keyClicks(box, "bucket")  # only in what it answered: "a token bucket per API key"
    wait(qapp, lambda: api in {s.session_id for s in shown.shown()})  # once the conversations are read
    assert not matches(snap.sessions[api], "bucket")  # not in its title or prompts
    assert lanes(shown.board) == lanes_over(snap, text="bucket", said_in=shown.said_in)
    QTest.keyClick(box, Qt.Key.Key_Escape)  # clears it, and the board has the keys again
    assert shown.words == "" and box.text() == "" and shown.board.hasFocus()
    assert lanes(shown.board) == lanes_over(snap)


def test_a_project_by_name_narrows_the_board_and_a_jump_brings_back_a_card_it_hid(qapp, window):
    shown = window()
    read(qapp, shown)
    bar = shown.command_bar
    shown.open_commands()
    QTest.keyClicks(bar.line, "project nightly")
    picked = bar.picked()
    assert picked.kind == "project" and picked.words == "nightly-reports"
    QTest.keyClick(bar.line, Qt.Key.Key_Return)
    assert shown.project == picked.target and {s.project for s in shown.shown()} == {"nightly-reports"}
    api = next(s.session_id for s in shown.snap.sessions.values() if s.title == "Rate limiting for the public API")
    shown.toggle_card("continue")
    shown.run_command(commands.Command("session", "Rate limiting", target=api))  # kept out: the filters go
    assert shown.board.pick == api and not shown.narrowed() and shown.pills.text() == ""


def test_the_teams_panel_is_a_space_of_every_team_and_a_click_on_a_member_picks_its_session(qapp, window):
    shown = window(view=None)  # the Table
    read(qapp, shown)
    panel, snap = shown.teams, shown.snap
    space = panel.space
    assert not panel.cards_shown() and space.isVisible() and panel.count() == len(snap.view.teams)
    told, _ = graphspace.members_of(snap)
    assert told and {n.key for n in space.space.alive()} == {m.key for m in told} | {graphspace.YOU}
    assert shown.docks["Teams"].titleBarWidget().count.text() == panel.count_words()
    wait(qapp, lambda: not space.frames.isActive())
    lone = next(m for m in told if not m.team)  # a lone session: its session picked, no team eased onto
    node = space.space.nodes[lone.key]
    QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=space.to_screen(node.x, node.y).toPoint())
    assert shown.drawer.key == lone.session and space.focused is None
    member = next(m for m in told if m.session and m.team and not m.lead)
    node = space.space.nodes[member.key]
    QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=space.to_screen(node.x, node.y).toPoint())
    assert shown.drawer.key == member.session and space.focused == member.team  # picked for d and H, its team lit
    assert shown.member_at_hand()[1].name == member.name
    space.grab()  # drawn: where each team's name is
    QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=space.labels[member.team].center().toPoint())
    assert shown.drawer.key == VM.TEAM_CARD + member.team
    shown.motion.pick(next(a for a in shown.motion.group.actions() if a.data() == "off"))
    assert space.mode == "off"  # View > Reduce motion: the space too


def test_a_team_row_picked_by_you_eases_the_teams_panel_onto_it_and_a_dot_right_clicked_has_its_menu(qapp, window,
                                                                                                      monkeypatch):
    shown = window(view=None)  # the Table
    read(qapp, shown)
    space, snap = shown.teams.space, shown.snap
    assert space.focused is None  # the Table picked its first row itself as it listed: no focus
    team = snap.view.teams[0].name
    assert shown.table.show_key(VM.TEAM_CARD + team)
    assert space.focused == team
    space.fit()
    listed = shown.table.set
    monkeypatch.setattr(shown.table, "set", lambda *given: (listed(*given),  # it picks the team's row as it lists
                                                            shown.table.picked.emit(VM.TEAM_CARD + team)))
    shown.refilter()  # listed again: its own pick moves nothing
    assert space.focused is None and shown.picked_team() == team
    menus = []
    monkeypatch.setattr(shown, "pick_menu", menus.append)
    member = next(s for s in snap.team_states[team].sessions.values() if s is not None)
    space.menu_asked.emit(team, member.session_id, QPoint(5, 6))
    assert shown.drawer.key == member.session_id and menus == [QPoint(5, 6)]


def test_the_teams_panel_draws_each_team_and_a_click_picks_its_card_and_eases_onto_it(qapp, window):
    shown = window()
    read(qapp, shown)
    shown.teams.narrow = QSize(10**4, 10**4)  # narrower than the space can be read at: the cards
    shown.teams.choose()
    assert shown.teams.cards_shown()
    snap, cards = shown.snap, shown.teams.teams.cards
    assert cards and [card.name for card in cards] == [view.name for view in snap.view.teams]
    view, card = snap.view.teams[0], cards[0]
    needing = sum(1 for member in view.members if member.needs_you)
    assert card.counts.text() == f"{view.open} open" + (f" · {needing} !" if needing else "")
    assert card.graph.compact and card.graph.view == view and not card.grab().isNull()
    graph = card.graph  # measured as the Preview's at the card's width, as high as that asks
    assert graph.panel and graph.height() == graph.heightForWidth(graph.width())
    assert card.graph.colours == colours(snap.team_states[view.name].team, shown.teams.space.tints[view.name])
    assert "a click: its card on the board" in card.toolTip()
    other = next(row for row in shown.rail.projects.rows[1:] if row.name != view.project)
    shown.set_project(other.key)  # the team's card is off the board now
    assert VM.TEAM_CARD + view.name not in {item for lane in shown.board.lanes for item in lane.items}
    QTest.mouseClick(card.graph, Qt.MouseButton.LeftButton, pos=QPoint(4, 4))  # the picture passes it on
    assert shown.board.pick == VM.TEAM_CARD + view.name and not shown.narrowed()
    assert shown.teams.space.focused == view.name
    shown.motion.pick(next(a for a in shown.motion.group.actions() if a.data() == "off"))
    assert card.graph.mode == "off"  # View > Reduce motion: the Teams panel's pictures too


def test_the_tokens_panels_week_is_the_terminals_chart_and_follows_the_project(qapp, window):
    shown = window()
    head = shown.docks["Tokens"].titleBarWidget().count
    assert head.text() == rail.COUNTING  # till the first count is in
    read(qapp, shown)
    snap, week = shown.snap, shown.token_panel.week
    report = snap.report
    assert report is not None and len(week.days) == rail.WEEK_DAYS
    assert [entry.total for entry in week.days] == [use.total for use in report.daily()[-rail.WEEK_DAYS:]]
    assert week.days[-1].day == report.last and week.where == ""
    today = human(report.total(last_days=1).total)  # the terminal's TOKENS TODAY card
    assert head.text() == f"today {today}" and head.isVisible()
    assert not [label for label in shown.rail.findChildren(QLabel) if "TOKENS" in label.text()]  # out of Projects
    shop = next(row for row in shown.rail.projects.rows if row.name == "shop")
    click_project(qapp, shown, shop.key)
    ids = VM.token_ids(report, snap.sessions, shop.key)
    assert ids and week.days == VM.week_tokens(report, ids) and week.where == "shop"
    assert head.text() == f"today {human(week.days[-1].total)} · shop"
    assert all(mine.total <= every.total for mine, every in zip(week.days, VM.week_tokens(report), strict=True))
    assert week.tip(len(week.days) - 1).endswith("tokens in shop") and not week.grab().isNull()
    shown.token_panel.set(dataclasses.replace(snap, report=None), VM.ALL_PROJECTS)  # a count gone: counting again
    assert shown.token_panel.count == rail.COUNTING and week.days == []


def test_the_tokens_panel_is_a_panel_of_its_own_at_the_bottom_left(qapp, window):
    """Sinan, 2026-12-02: the tokens a panel on their own, not part of Projects. In the Panels menu, under Projects
    at the corner; it keeps its height as the window grows; Projects closed, it stays and takes the column (its chart
    taller with it); closed itself, Projects takes the column back; and a kept layout has it as it was left."""
    shown = window()
    read(qapp, shown)
    projects, tokens = shown.docks["Projects"], shown.docks["Tokens"]
    panels = next(a.menu() for a in shown.menus.actions() if a.text() == "&Panels")
    assert "Tokens" in [action.text() for action in panels.actions()]
    assert tokens.objectName() == "dock-tokens" and tokens.features() == projects.features()
    high = tokens.height()
    assert tokens.widget().height() == main.TOKENS_ROOM and shown.token_panel.week.height() >= 64
    for size in (QSize(1500, 1200), QSize(1936, 1048), QSize(1500, 950)):
        shown.resize(size)
        QTest.qWait(30)  # the dock layout settles on posted events
        assert tokens.height() == high and docked_under(shown, projects, tokens), size  # Projects' room changes
    # The dock layout settles on posted events, 10 to 30 ms on Windows and longer under parallel lanes: a fixed
    # 30 ms wait failed about one run in three. A change to come is waited for until it comes.
    projects.close()
    wait(qapp, lambda: tokens.isVisible() and tokens.height() > 3 * high, seconds=5)  # the column's now
    assert shown.token_panel.week.height() > 3 * 64
    projects.show()
    wait(qapp, lambda: docked_under(shown, projects, tokens) and tokens.height() == high, seconds=5)  # as it was
    tokens.close()
    wait(qapp, lambda: projects.isVisible()
         and projects.geometry().bottom() >= shown.docks["Sessions"].geometry().bottom() - 1, seconds=5)
    tokens.show()
    tokens.setFloating(True)
    QTest.qWait(30)  # the dock layout settles on posted events
    assert tokens.widget().maximumHeight() > main.TOKENS_ROOM  # floating: any height
    tokens.setFloating(False)
    shown.tabifyDockWidget(projects, tokens)
    QTest.qWait(30)  # the dock layout settles on posted events
    assert tokens.widget().maximumHeight() > main.TOKENS_ROOM  # a tab with Projects: the column's height too
    QTest.qWait(30)  # the dock layout settles on posted events
    tokens.close()
    shown.close()
    again = window()
    assert again.docks["Tokens"].isHidden() and not again.docks["Projects"].isHidden()  # kept closed
    again.reset_layout()
    wait(qapp, lambda: docked_under(again, again.docks["Projects"], again.docks["Tokens"]), seconds=5)
    assert again.docks["Tokens"].widget().height() == main.TOKENS_ROOM


def gone(qapp, widget) -> bool:
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()
    return not shiboken6.isValid(widget)


def test_the_first_reading_is_told_step_by_step_and_the_window_is_yours_once_the_list_and_teams_are_in(qapp, window):
    """The list and its teams in, the window shows them, Bit still in the air or not; the tokens and the plan limits
    are read on the same thread right after (one read: nothing else begun meanwhile)."""
    shown = window()
    loading = shown.loading
    assert loading is not None and loading.isVisible() and loading.parentWidget() is shown
    assert shown.pet.isHidden() and shown.snap is None
    assert not shown.teams.space.read  # the Teams panel says it reads them (graphspace.READING), not 'no teams'
    told: list[tuple] = []
    early: list[tuple] = []
    shown.relay.progress.connect(lambda *step: told.append(step))
    shown.relay.early.connect(lambda store, snap: early.append((snap.report, shown.info.text(), shown.waiting)))
    top = shown.menuWidget().height()
    read(qapp, shown)
    assert shown.menuWidget().height() == top and shown.usage.text()  # the limits in: no panel pushed down
    of = told[0][2]
    assert of >= 3 and [step[:3] for step in told] == [("sessions", done, of) for done in range(of + 1)] + [
        ("teams", 0, 0)]
    whose = [step[3] for step in told if step[3] is not None]
    assert whose and all(shown.snap.sessions[one.session].project == one.project for one in whose)
    ((report, words, waiting),) = early
    assert report is None and "sessions, last 14 days" in words and waiting  # shown without the tokens, the read going on
    assert shown.snap.report is not None and shown.store.polls == 2 and not shown.waiting
    assert shown.loading is None and gone(qapp, loading) and not shown.pet.isHidden() and shown.teams.space.read
    shown.reading_told("sessions", 1, 2)  # a late word from the reading: nothing said
    assert "of 2" not in shown.info.text()


def test_the_top_bars_say_how_many_transcripts_are_read(qapp, window):
    shown = window()
    shown.reading_told("sessions", 3, 10)
    assert shown.info.text() == "Reading your sessions…  3 of 10 transcripts"
    assert shown.loading.words() == "Reading 3 of 10"
    shown.reading_told("teams", 0, 0)
    assert shown.info.text() == "Reading your sessions…" and shown.loading.words() == "Reading 3 of 10"


def test_a_failed_reading_says_the_systems_words_and_the_path_as_it_is(qapp, window, monkeypatch):
    """Not the error's repr ('[Errno 13] Permission denied: 'C:\\\\Users...'', the backslashes doubled): its words
    and the path as Explorer shows it, on the card and in the top bar."""
    folder = r"C:\Users\you\.claude\projects"
    assert main.failure_words(PermissionError(13, "Permission denied", folder)) == "Permission denied: " + folder
    assert main.failure_words(OSError(28, "No space left on device")) == "No space left on device"  # no path
    assert main.failure_words(OSError("the disk went away")) == "OSError: the disk went away"  # no system words
    assert main.failure_words(ValueError("bad line")) == "ValueError: bad line"
    shown = window()

    def refused():
        raise PermissionError(13, "Permission denied", folder)

    monkeypatch.setattr(shown.store, "poll", refused)
    read(qapp, shown)
    assert shown.loading.error == "Permission denied: " + folder
    assert shown.info.text() == "Could not read the sessions: Permission denied: " + folder
    assert "\\\\" not in shown.info.text() and "'" not in shown.info.text()


def test_a_first_reading_that_fails_says_why_with_try_again_and_bit_steps_out_meanwhile(qapp, window, monkeypatch):
    shown = window()
    loading, real = shown.loading, shown.store.poll
    broken = [True]

    def poll():
        if broken[0]:
            raise OSError("the disk went away")
        return real()

    monkeypatch.setattr(shown.store, "poll", poll)
    read(qapp, shown)
    failure = loading.failure
    assert shown.loading is loading and loading.error == "OSError: the disk went away" == failure.why.text()
    assert failure.isVisible() and failure.again.isEnabled() and shown.rect().contains(failure.geometry())
    wait(qapp, lambda: not shown.pet.isHidden())  # Bit down on a floor
    assert shown.info.text().startswith("Could not read the sessions") and look.AMBER in shown.info.styleSheet()
    read(qapp, shown)  # it tried again by itself, and failed again: the same panel, no flicker
    assert loading.failure is failure and failure.isVisible()
    broken[0] = False
    QTest.mouseClick(failure.again, Qt.MouseButton.LeftButton)
    assert shown.waiting and not failure.again.isEnabled()  # Try again: read now
    wait(qapp, lambda: not shown.waiting and shown.loading is None)
    assert shown.snap is not None and gone(qapp, loading) and gone(qapp, failure) and not shown.pet.isHidden()
    assert shown.snap.report is not None  # the quick part, then the rest, as at a first reading that went well


def test_the_drawer_shows_a_teams_card_and_its_buttons_wait_for_the_window(qapp, window):
    shown = window()
    read(qapp, shown)
    snap, side = shown.snap, shown.drawer
    view = snap.view.teams[0]
    assert shown.board.reveal(VM.TEAM_CARD + view.name)  # a pick on the board fills the drawer
    assert side.key == VM.TEAM_CARD + view.name  # no picture: the Teams panel shows it
    said = side.plain()
    assert f"TEAM {view.name}" in said and all(member.name in said for member in view.members)
    needing = [member.name for member in view.members if member.needs_you]
    assert needing and f"needs you: {', '.join(needing)}" in said
    assert {"Enter": drawer.TEAM_ENTER_BUTTON, "h": "Hand team over", "x": "Close team"}.items() \
        <= dict(side.offered).items()
    assert side.rows == ([], []) and not side.facts_heading.isVisible()
    told = snap.team_states[view.name].said
    assert told and side.history.isVisibleTo(side) and side.history.team == view.name
    assert said.index(f"{MESSAGES}  ·  {len(told)}") > said.index(view.members[-1].name)  # under them
    closed = next(s for s in snap.sessions.values() if s.title == "Fix the login redirect loop")
    assert shown.board.reveal(closed.session_id)
    assert side.key == closed.session_id and side.facts_heading.isVisible()
    assert not side.history.isVisibleTo(side) and MESSAGES not in side.plain()  # a team's card only
    buttons = [side.grid.itemAt(n).widget() for n in range(side.grid.count())]
    assert [b.property("key") for b in buttons] == [key for key, _ in side.offered]
    for b in buttons:  # the window's own keys work; the rest wait till it does them
        here = b.property("key") in main.HERE
        assert b.isEnabled() is here and b.toolTip() == ("" if here else main.ELSEWHERE)
    assert {b.property("key") for b in buttons if b.isEnabled()} == {"Enter", "s", "p", "h", "f", "x"}  # s: Summary
    pressed = []
    side.act.connect(pressed.append)
    side.set(shown.snap, closed.session_id, None, {key: None for key, _, _ in drawer.BUTTONS})  # all done here
    button = side.grid.itemAt(0).widget()
    assert button.isEnabled() and button.property("key") == "Enter" and button.toolTip() == ""
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert pressed == ["Enter"]
    shown.show_pick("")
    assert drawer.NOTHING in side.plain() and not side.buttons.isVisible() and side.rows == ([], [])
    member = view.members[0]  # done for now, a keep-warm sleep keeping its cache: said till when
    member.warm_until = datetime(2026, 11, 27, 14, 32)
    side.show_team(snap, view.name)
    assert f"{member.name}  ·  {member.label} · warm to 14:32" in side.plain()


def test_the_windows_words_are_in_the_ui_family_and_its_clock_in_mono(qapp, window):
    """Look 2: the top bar, the menus, the box that narrows the list, the panels and the Preview's buttons in
    the UI family; the clock (a time) in mono."""
    shown = window(1700)
    read(qapp, shown)
    ui = look.ui_family()
    assert shown.brand.font().family() == shown.info.font().family() == shown.pills.font().family() == ui
    assert shown.usage.font().family() == shown.live.font().family() == shown.hint.font().family() == ui
    assert shown.menus.font().family() == shown.filter_box.font().family() == ui
    assert {dock.font().family() for dock in shown.docks.values()} == {ui}
    assert shown.clock.font().family() == look.mono_family()
    assert shown.board.reveal(VM.TEAM_CARD + shown.snap.view.teams[0].name)
    qapp.processEvents()
    assert shown.drawer.made and {made.font().family() for made in shown.drawer.made} == {ui}


def test_the_drawers_buttons_wrap_where_the_panel_is_too_narrow_for_three(qapp, window):
    assert drawer.fitting([110, 92, 116, 74, 92, 116], 330, 6) == 3  # columns 110 + 92 + 116, and 2 spaces
    assert drawer.fitting([110, 92, 116, 74, 92, 116], 329, 6) == 2
    assert drawer.fitting([110, 92, 116, 74, 92, 116], 237, 6) == 1
    assert drawer.fitting([], 10, 6) == drawer.PER_ROW and drawer.fitting([50], 49, 6) == 1
    shown = window(1399)  # the README's: the Preview too narrow for a team's three a row, which ran past it
    read(qapp, shown)
    side = shown.drawer
    team = VM.TEAM_CARD + shown.snap.view.teams[0].name
    margins = side.widget().layout().contentsMargins()
    for width in (1399, 1100, 1700):  # 1100: a narrow Preview, its team picture the Rows
        shown.resize(width, 950)
        assert shown.board.reveal(team)
        qapp.processEvents()
        wait(qapp, lambda: side.widget().width() <= side.viewport().width(), 3)  # its scroll bar comes, then its words make room
        room = side.viewport().width()
        widths = [made.sizeHint().width() for made in side.made if not made.quiet]  # Delete team: under them
        most = drawer.fitting(widths, room - margins.left() - margins.right(), side.grid.horizontalSpacing())
        assert side.per_row == most and side.widget().width() <= room  # its lines wrap in the panel
        for made in side.made:
            assert 0 <= made.mapTo(side.viewport(), QPoint(made.width(), 0)).x() <= room, (width, made.text())
        assert [made.property("key") for made in side.made] == [key for key, _ in side.offered]
    assert side.per_row == 3  # 1700: three a row


def test_the_preview_shows_no_team_picture_and_starts_at_the_teams_words(qapp, window):
    """Sinan's call (2026-12-02): no team picture in the Preview (the Teams panel's space and the Team tab show
    the team); a team's card or a member's session starts at its words, its buttons in rows that fit the panel."""
    shown = window(view=None)  # the Table
    read(qapp, shown)
    side = shown.drawer
    column = side.widget().layout()
    margins = column.contentsMargins()
    assert side.findChildren(teamgraph.TeamGraph) == [] and not hasattr(side, "graph")
    name = shown.snap.view.teams[0].name
    assert shown.reveal(VM.TEAM_CARD + name)
    qapp.processEvents()
    assert side.key == VM.TEAM_CARD + name and column.itemAt(0).widget() is side.top
    listed = {s.session_id for s in shown.shown()}
    session = next(session for session in shown.snap.team_states[name].sessions.values()
                   if session is not None and session.session_id in listed)
    assert shown.reveal(session.session_id)  # one of its members: its session's words, as any other's
    qapp.processEvents()
    assert side.key == session.session_id and column.itemAt(0).widget() is side.top
    assert side.facts_heading.isVisible()
    dock = shown.docks["Preview"]
    dock.setFloating(True)
    widths = [made.sizeHint().width() for made in side.made if not made.quiet]  # the quiet one has its own line
    spacing = side.grid.horizontalSpacing()
    for wide in (180, 1000):  # its buttons in the panel at any width
        dock.resize(wide, 800)
        for _ in range(5):
            qapp.processEvents()
        assert not side.horizontalScrollBar().isVisible() and side.widget().width() <= side.viewport().width()
        across = side.viewport().width() - margins.left() - margins.right()
        assert side.room() <= across  # the scroll bar's room kept, there or not
        assert side.per_row == drawer.fitting(widths, side.room(), spacing), wide
        assert all(made.geometry().right() < side.buttons.width() for made in side.made), wide


def test_a_members_card_shows_its_own_messages_as_lanes(qapp, window):
    shown = window(view=None)  # the Table
    read(qapp, shown)
    side = shown.drawer
    name = shown.snap.view.teams[0].name
    state = shown.snap.team_states[name]
    assert shown.reveal(VM.TEAM_CARD + name)
    qapp.processEvents()
    assert side.history.me is None
    listed = {s.session_id for s in shown.shown()}
    who, session = next((who, s) for who, s in state.sessions.items() if s is not None and s.session_id in listed
                        and any(who in (m.sender, m.receiver) for m in state.said))
    assert shown.reveal(session.session_id)
    qapp.processEvents()
    assert side.key == session.session_id
    assert side.history.isVisibleTo(side) and side.history.me == who and side.history.team == name
    mine = [m for m in state.said if who in (m.sender, m.receiver) or (m.receiver in ("*", "all") and m.sender != who)]
    said = side.plain()
    assert f"{MESSAGES}  ·  {len(mine)}" in said and said.index(MESSAGES) < said.index("Last active")  # before FACTS
    assert who in side.history.lanes.layout_for(side.history.lanes.width()).lanes


def test_the_find_box_has_room_for_all_its_words(qapp, window):
    shown = window()
    shown.resize(shown.minimumWidth(), 700)
    qapp.processEvents()
    box = shown.filter_box
    assert box.width() >= box.fontMetrics().horizontalAdvance(box.placeholderText()) + 26  # its padding, edge and margins


def test_the_drawer_says_where_the_filters_words_were_said(qapp, window):
    shown = window()
    read(qapp, shown)
    api = next(s for s in shown.snap.sessions.values() if s.title == "Rate limiting for the public API")
    QTest.keyClicks(shown.filter_box, "bucket")  # only in what it answered: "a token bucket per API key"
    wait(qapp, lambda: api.session_id in {s.session_id for s in shown.shown()})
    shown.show_pick(api.session_id)
    found = dict(shown.drawer.rows[0])["Found"]
    assert [style.startswith("bold reverse") for _, style in found] == [False, True, False]
    assert found[1][0].casefold() == "bucket"
    shown.filter_box.clear()  # no words: nothing found
    assert "Found" not in dict(shown.drawer.rows[0])


def test_a_closed_window_goes_with_its_last_name(qapp, world):
    """Nothing in the window holds the window (a kept callback did): closed and let go, it goes at once,
    not whenever the cycle collector next comes by, mid-way through something else (a test run aborted)."""
    gc.disable()
    try:
        shown = main.MainWindow(start=False)
        shown.show()
        read(qapp, shown)
        shown.close()
        assert not gc.isenabled()  # off before it came: left off (frame.Collector)
        shown.settle()
        gone = weakref.ref(shown)
        del shown
        assert gone() is None
    finally:
        gc.enable()


def test_pythons_cycle_collector_runs_on_the_gui_thread_only_while_a_window_is_up(qapp, window):
    """Left automatic, the collector runs on whichever thread allocates past its threshold (the store's
    reader), and a cycle holding a Qt object freed there is an access violation (Windows CI). While a window
    is up it is off, and collects on the GUI thread (frame.Collector); the last window closed, it is on again."""
    shown = window()
    held = frame.collector()
    assert not gc.isenabled() and held.timer.isActive()
    freed = []

    class Cycle:
        def __del__(self):
            freed.append(threading.current_thread() is threading.main_thread())

    one = Cycle()
    one.me = one
    del one
    busy = [[] for _ in range(gc.get_threshold()[0] + 100)]  # past the youngest generation's threshold
    wait(qapp, lambda: freed, seconds=10)
    assert freed == [True] and busy
    shown.settle()
    shown.close()
    assert gc.isenabled() and not held.timer.isActive()  # the last window gone: as it was


def test_the_collector_keeps_gcs_own_schedule_counted_by_itself_on_any_python(qapp, monkeypatch):
    """Only the youngest generation's count and threshold are read (3.14's incremental collector counts no older
    one: (2000, 10, 0), its last count 0, so going by them would never collect all while a window is up): every
    MIDDLE_EVERY-th collection of it takes the middle one too, every FULL_EVERY-th all of it."""
    owner = QObject()  # never the application's: collector() finds that one
    held = frame.Collector(owner)
    collected = []
    counts = [(5, 0, 0)]
    monkeypatch.setattr(frame.gc, "collect", lambda generation=2: collected.append(generation) or 0)
    monkeypatch.setattr(frame.gc, "get_count", lambda: counts[0])
    monkeypatch.setattr(frame.gc, "get_threshold", lambda: (5, 10, 0))  # 3.14's shape
    held.check()
    assert collected == []  # not past the threshold yet
    counts[0] = (6, 0, 0)
    for _ in range(frame.FULL_EVERY):
        held.check()
    assert collected.count(0) == frame.FULL_EVERY
    assert collected.count(1) == frame.FULL_EVERY // frame.MIDDLE_EVERY - 1 and collected.count(2) == 1
    assert collected[:frame.MIDDLE_EVERY + 1] == [0] * frame.MIDDLE_EVERY + [1] and collected[-1] == 2


def test_the_readers_threads_hold_the_store_and_the_relay_never_the_window(qapp, window, monkeypatch):
    """A thread holding the window (its bound method) could drop the last reference to it there, off the GUI
    thread; the relay is the window's own, on its thread."""
    shown = window()
    started = []
    real = threading.Thread

    def kept(*args, **kwargs):
        if kwargs.get("name") in {"tabmancer-main", "tabmancer-search"}:  # its readers, not the pools they use
            started.append((kwargs.get("target"), kwargs.get("args", ())))
        return real(*args, **kwargs)

    monkeypatch.setattr(main.threading, "Thread", kept)
    read(qapp, shown)
    shown.index_words()
    wait(qapp, lambda: not shown.indexing)
    assert [target for target, _ in started] == [main.read_store, main.read_words]
    assert [one for _, args in started for one in args if isinstance(one, QObject)] == [shown.relay, shown.relay]
    assert shown.relay.parent() is shown


def test_a_broken_layout_file_is_left_alone(qapp, window):
    merge_json(frame.LAYOUT_FILE, main={"geometry": "not base64!", "state": 7}, monitor={"state": "kept"})
    shown = window()
    assert not any(dock.isHidden() for dock in shown.docks.values())
    shown.close()
    assert read_json(frame.LAYOUT_FILE)["monitor"] == {"state": "kept"}  # the monitor's is its own


def press(shown, key: str) -> None:
    """A key as the menus name it ('x', 'X', 'Space', 'Tab'), pressed in the window."""
    QTest.keySequence(shown, main.sequences(key)[0])
    QApplication.instance().processEvents()


def titled(snap, title: str):
    return next(s for s in snap.sessions.values() if s.title == title)


def saved_marks() -> dict:
    return read_json(marks.FILE) or {"hidden": [], "projects": [], "pinned": []}


def test_the_ones_open_at_the_last_shutdown_come_ticked_as_in_the_terminal(qapp, window, monkeypatch):
    monkeypatch.setattr(shutdowns, "open_at_shutdown", OPEN_AT_SHUTDOWN)  # the demo's made-up shutdown
    shown = window()
    read(qapp, shown)
    snap = shown.snap
    plane = titled(snap, "Route the power plane on the 4-layer board").session_id
    login = titled(snap, "Fix the login redirect loop").session_id
    assert snap.open_at_shutdown == {plane, login}
    assert shown.selected == shown.preselected == {plane, login} == shown.board.ticked == shown.drawer.ticked
    assert shown.bit_line.text() == "Hi! 2 were open when you shut down."
    assert "2 ticked · open at the last shutdown" in shown.pills.text()
    opened = dataclasses.replace(snap.sessions[plane], exit=sessions.Exit.RUNNING)  # in the background, say
    shown.take(shown.store, dataclasses.replace(snap, sessions={**snap.sessions, plane: opened}), False, "")
    assert shown.selected == shown.preselected == {login}  # open after all: not left open at the shutdown
    assert "1 ticked · open at the last shutdown" in shown.pills.text()
    read(qapp, shown)  # closed again: not ticked afresh, the start's ticks are the start's
    assert shown.selected == {login}


def test_a_row_whose_state_changed_since_the_last_reading_is_lit(qapp, window):
    shown = window()
    read(qapp, shown)
    assert not shown.table.flash  # the first reading lights none
    snap = shown.snap
    plane = titled(snap, "Route the power plane on the 4-layer board").session_id
    opened = dataclasses.replace(snap.sessions[plane], exit=sessions.Exit.RUNNING, status=sessions.Status.RUNNING,
                                 live_state="busy")
    new = dataclasses.replace(opened, session_id="made-up-new")  # new to the list: nothing seen changed
    shown.take(shown.store, dataclasses.replace(snap, sessions={**snap.sessions, plane: opened, new.session_id: new}),
               False, "")
    assert set(shown.table.flash) == {plane}
    shown.view_actions["table"].trigger()
    shown.tick()
    table = shown.table
    assert table.lit(plane) > 0.5 and table.lit(new.session_id) == 0  # lit behind its words (test_desktop_table)


def test_space_ticks_f_pins_and_x_hides_as_marks_json_keeps_them(qapp, window):
    shown = window()
    read(qapp, shown)
    login = titled(shown.snap, "Fix the login redirect loop").session_id  # closed: Space ticks it
    board = shown.board
    assert board.reveal(login)
    press(shown, "Space")
    assert shown.selected == {login} and board.cards[login].tick == "✓" and "1 ticked" in shown.pills.text()
    press(shown, "f")  # the ticked one, wherever the pick went
    assert saved_marks()["pinned"] == [login] and login in shown.snap.pinned and board.cards[login].pinned
    assert shown.bit_line.text() == "Pinned “Fix the login redirect loop” above the rest."
    press(shown, "x")
    assert saved_marks()["hidden"] == [login] and shown.selected == set()  # out of sight: unticked
    assert login not in board.cards and shown.info.text().endswith("· 1 hidden (X shows them)")
    assert shown.bit_line.text().startswith("Hid “Fix the login redirect loop”. Nothing is deleted")
    read(qapp, shown)
    assert shown.snap.hidden == {login} and "Hid “Fix" in shown.bit_line.text()  # a read keeps what Bit says
    press(shown, "X")
    assert board.cards[login].title == "hidden · Fix the login redirect loop"
    assert shown.info.text().endswith("showing 1 hidden (x brings one back)")
    assert board.reveal(login)
    press(shown, "x")
    assert saved_marks()["hidden"] == [] and shown.bit_line.text() == "Back in sight: “Fix the login redirect loop”."
    shown.said_timer.timeout.emit()
    assert shown.bit_line.text() == main.NONE_ACTS  # then who acts again
    open_one = next(s for s in shown.snap.sessions.values()  # its own card, not a team's
                    if s.exit is sessions.Exit.RUNNING and board.card_of(s.session_id) == s.session_id)
    assert board.reveal(open_one.session_id) and board.pick == open_one.session_id
    press(shown, "Space")
    assert shown.selected == set()  # open in a terminal: nothing to tick
    press(shown, "x")
    assert shown.bit_line.text() == marks.OPEN_ALWAYS_SHOW and saved_marks()["hidden"] == []


def test_a_mark_made_while_a_read_is_under_way_and_by_another_dashboard_stays(qapp, window, monkeypatch):
    shown = window()
    read(qapp, shown)
    login = titled(shown.snap, "Fix the login redirect loop").session_id
    docs = titled(shown.snap, "Rewrite the getting-started guide").session_id
    marks.Marks(pinned={docs}).save()  # the terminal dashboard pinned one since the window read them
    real, came, go = shown.store.poll, threading.Event(), threading.Event()

    def slow():
        snap = real()  # marks.json read now, before the window changes it
        came.set()
        go.wait(10)
        return snap

    monkeypatch.setattr(shown.store, "poll", slow)
    shown.poll()
    assert came.wait(10)
    assert shown.board.reveal(login)
    press(shown, "f")
    assert saved_marks()["pinned"] == sorted([docs, login])  # the other's pin kept
    go.set()
    wait(qapp, lambda: not shown.waiting)
    qapp.processEvents()
    assert shown.snap.pinned == {docs, login}  # the read that was under way shows it too


def test_f_and_x_leave_a_marks_json_they_cannot_read_as_it_is_and_say_so(qapp, window):
    shown = window()
    read(qapp, shown)
    login = titled(shown.snap, "Fix the login redirect loop").session_id
    marks.Marks(pinned={"theirs"}).save()
    path = config_dir() / marks.FILE
    half = path.read_bytes()[:-9]  # cut off: what another tool was writing in place
    path.write_bytes(half)
    assert shown.board.reveal(login)
    press(shown, "Space")
    press(shown, "f")
    assert shown.bit_line.text() == marks.UNREAD.words and path.read_bytes() == half  # not saved over: kept
    assert login not in shown.snap.pinned and shown.selected == {login}
    press(shown, "x")
    assert shown.bit_line.text() == marks.UNREAD.words and login in shown.board.cards
    assert path.read_bytes() == half
    press(shown, "Tab")
    projects = shown.rail.projects
    for _ in range(next(n for n, row in enumerate(projects.rows) if n and row.mark not in ("open", "waiting"))):
        QTest.keyClick(projects, Qt.Key.Key_Down)
    picked = shown.project
    press(shown, "x")  # a project, from the rail: nothing changed, so it stays picked
    assert shown.bit_line.text() == marks.UNREAD.words and shown.project == picked and path.read_bytes() == half


def test_a_pin_that_cannot_be_saved_changes_nothing_and_says_so(qapp, window, monkeypatch):
    shown = window()
    read(qapp, shown)
    login = titled(shown.snap, "Fix the login redirect loop").session_id

    def held(*args, **kwargs):  # another process holds marks.json all the while
        raise PermissionError(13, "The process cannot access the file", marks.FILE)

    monkeypatch.setattr(marks, "write_json", held)
    assert shown.board.reveal(login)
    press(shown, "f")
    assert shown.bit_line.text() == marks.UNSAVED.words and login not in shown.snap.pinned
    assert saved_marks()["pinned"] == [] and not shown.board.cards[login].pinned


def test_tab_puts_the_keys_on_the_rail_where_x_hides_a_project(qapp, window):
    shown = window()
    read(qapp, shown)
    projects = shown.rail.projects
    press(shown, "Tab")
    assert projects.hasFocus()
    press(shown, "x")
    assert shown.bit_line.text().startswith("Pick a project on the rail") and saved_marks()["projects"] == []
    at = next(n for n, row in enumerate(projects.rows) if n and row.mark not in ("open", "waiting"))
    for _ in range(at):  # down to a project with none open (an open one keeps it on the rail)
        QTest.keyClick(projects, Qt.Key.Key_Down)
    picked = projects.rows[at]
    assert shown.project == picked.key == projects.pick != VM.ALL_PROJECTS
    narrowed = shown.shown()
    assert narrowed and all(sessions.folder_key(s.cwd) == picked.key for s in narrowed)
    press(shown, "x")
    assert saved_marks()["projects"] == [picked.key] and shown.project == VM.ALL_PROJECTS
    assert picked.key not in [row.key for row in projects.rows]
    assert shown.bit_line.text().startswith(f"Hid the project {picked.name} (")
    press(shown, "X")
    assert picked.key in [row.key for row in projects.rows]  # the hidden ones listed: x brings it back
    QTest.keyClick(projects, Qt.Key.Key_End)
    QTest.keyClick(projects, Qt.Key.Key_Home)
    assert shown.project == VM.ALL_PROJECTS
    QTest.keyClick(projects, Qt.Key.Key_Return)
    assert shown.board.hasFocus()
    press(shown, "Tab")
    press(shown, "Tab")
    assert shown.board.hasFocus()


def test_the_table_ticks_with_space_and_its_box_and_e_and_shift_e_unfold_teams(qapp, window):
    shown = window()
    read(qapp, shown)
    login = titled(shown.snap, "Fix the login redirect loop").session_id
    data = titled(shown.snap, "Speed up the nightly CSV import").session_id
    team = shown.snap.view.teams[0].name
    press(shown, "E")
    assert shown.bit_line.text().startswith("The board shows each team as one card")
    shown.set_view("table")
    table = shown.table

    def box(key):
        return "".join(words for words, _ in table.grid.item(table.keys.index(key), COLUMN["sel"]).data(PARTS))

    assert table.show_key(login)
    press(shown, "Space")
    assert shown.selected == {login} and box(login) == "[x]" and table.pick != login
    spot = table.visualRect(table.grid.index(table.keys.index(data), COLUMN["sel"])).center()
    QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=spot)
    assert shown.selected == {login, data} and box(data) == "[x]" and table.pick == data
    press(shown, "a")  # every one shown, then none
    tickable = {s.session_id for s in shown.shown() if VM.tickable(s)}
    assert shown.selected == tickable and shown.pills.text().endswith(f"{len(tickable)} ticked")
    press(shown, "a")
    assert shown.selected == set()
    state = shown.snap.team_states[team]
    lead = state.sessions[state.team.lead.name].session_id
    press(shown, "E")
    assert table.unfolded == {team} and lead in table.keys
    assert table.show_key(lead)
    press(shown, "E")  # folded again: the pick on its team's row
    assert table.unfolded == set() and table.pick == rowwords.TEAM_ROW + team
    press(shown, "e")
    assert table.unfolded == {team}
    press(shown, "e")
    assert table.unfolded == set()
    press(shown, "a")  # on a team's row: its new members asked for (teamkeysdialogs.ask_add), none here
    (asked,) = [d for d in shown.findChildren(AddMembersDialog) if d.isVisible()]
    asked.reject()
    shown.activateWindow()  # its keys again
    assert QTest.qWaitForWindowActive(shown, 3000)
    press(shown, "x")  # an open team: x again closes its members' tabs (hidden: none)
    assert shown.bit_line.text().startswith("Press x again to close the") and saved_marks()["hidden"] == []
    shown.engine.state.team_presses.clear()  # x's first press forgotten
    assert table.show_key(login)
    press(shown, "e")
    assert shown.docks["Preview"].isVisible()  # how it ended: the drawer says it


def test_esc_clears_the_words_then_the_card_then_the_project_then_closes(qapp, window):
    shown = window()
    read(qapp, shown)
    key = shown.rail.projects.rows[1].key
    shown.toggle_card("continue")  # first: in that project alone, nothing to continue would keep the card off
    shown.set_project(key)
    press(shown, "/")
    QTest.keyClicks(shown.filter_box, "fix x a")  # typed: never the keys x and a
    assert shown.words == "fix x a" and shown.selected == set() and saved_marks()["hidden"] == []
    press(shown, "Esc")
    assert (shown.words, shown.card, shown.project) == ("", "continue", key) and shown.board.hasFocus()
    press(shown, "Esc")
    assert (shown.card, shown.project) == (None, key)
    press(shown, "Esc")
    assert shown.project == VM.ALL_PROJECTS and shown.isVisible()
    press(shown, "Esc")
    assert not shown.isVisible()


def recorded(monkeypatch, left=()):
    """What the window asks of the world, kept: the tabs to open (launch.open_tabs; left: the commands
    no terminal took) and the tabs to bring to the front (focus.focus_tab)."""
    asked = {"opened": [], "focused": []}

    def open_tabs(launches, window=None):
        asked["opened"].append(list(launches))
        return list(left)

    def focus_tab(title):
        asked["focused"].append(title)
        return True

    monkeypatch.setattr(launch, "open_tabs", open_tabs)
    monkeypatch.setattr(focus, "focus_tab", focus_tab)
    return asked


def settled(qapp, shown):
    shown.opener.settle()  # what Enter and j do runs on threads of its own
    qapp.processEvents()


def test_enter_opens_the_picked_one_once_as_m_says(qapp, window, monkeypatch):
    asked = recorded(monkeypatch)
    shown = window()
    read(qapp, shown)
    login = titled(shown.snap, "Fix the login redirect loop")
    data = titled(shown.snap, "Speed up the nightly CSV import")
    assert shown.board.reveal(login.session_id)
    assert "resumes it in a new tab · m changes how" in shown.drawer.enter.text()
    press(shown, "Enter")
    settled(qapp, shown)
    [launches] = asked["opened"]
    assert [(one.session_id, one.mode) for one in launches] == [(login.session_id, Mode.RESUME)]
    assert shown.bit_line.text() == f"Opened {launches[0].title} in a new tab." and shown.after_open.isActive()
    press(shown, "Enter")  # still starting up: not opened twice
    assert shown.bit_line.text() == opening.ALREADY.words and len(asked["opened"]) == 1
    assert shown.board.reveal(data.session_id)
    assert shown.opener.mode(data) is Mode.AUTO  # unanswered: it carries on by itself
    press(shown, "m")
    assert shown.opener.mode(data) is Mode.FORK
    assert "forks it: a new session in a new tab" in shown.drawer.enter.text()
    shown.set_view("table")
    table = shown.table
    assert table.pick == data.session_id
    mode = table.grid.item(table.keys.index(data.session_id), COLUMN["mode"]).data(PARTS)
    assert "".join(words for words, _ in mode) == "fork"  # the Open as column says it
    press(shown, "Enter")
    settled(qapp, shown)
    assert [(one.session_id, one.mode) for one in asked["opened"][-1]] == [(data.session_id, Mode.FORK)]
    open_one = next(s for s in shown.snap.sessions.values() if s.status is sessions.Status.RUNNING)
    assert table.show_key(open_one.session_id)
    press(shown, "m")
    assert shown.bit_line.text().startswith("m changes how a closed session opens")
    assert open_one.session_id not in shown.opener.modes


def test_the_ticked_ones_open_in_the_lists_order(qapp, window, monkeypatch):
    asked = recorded(monkeypatch)
    shown = window()
    read(qapp, shown)
    closed = [sid for sid, s in shown.snap.sessions.items() if s.exit is not sessions.Exit.RUNNING]
    assert len(closed) > 5
    shown.selected = set(closed)  # as after a restart: all that were open
    press(shown, "Enter")
    settled(qapp, shown)
    [launches] = asked["opened"]
    assert [one.session_id for one in launches] == closed


def test_enter_opens_the_ticked_ones_goes_to_an_open_ones_tab_and_shows_a_teams_panel(qapp, window, monkeypatch):
    asked = recorded(monkeypatch)
    shown = window()
    read(qapp, shown)
    board = shown.board
    login = titled(shown.snap, "Fix the login redirect loop").session_id
    docs = titled(shown.snap, "Rewrite the getting-started guide").session_id
    for one in (login, docs):
        assert board.reveal(one)
        press(shown, "Space")
    assert shown.selected == {login, docs} and "opens the 2 ticked sessions" in shown.drawer.enter.text()
    press(shown, "Enter")
    settled(qapp, shown)
    assert {one.session_id for one in asked["opened"][0]} == {login, docs} and shown.selected == set()
    assert shown.bit_line.text() == "Opened 2 sessions in new tabs." and "ticked" not in shown.pills.text()
    open_one = next(s for s in shown.snap.sessions.values()
                    if s.status is sessions.Status.RUNNING and board.card_of(s.session_id) == s.session_id)
    assert board.reveal(open_one.session_id)
    press(shown, "Enter")
    settled(qapp, shown)
    assert asked["focused"] == [open_one.title]
    assert shown.bit_line.text() == f"Switched to {open_one.project}. Type your prompt there."
    team = shown.snap.view.teams[0].name
    assert board.reveal(VM.TEAM_CARD + team)
    press(shown, "Enter")  # a team's card: the Teams panel eased onto it, as Enter on its row opens its view there
    assert shown.docks["Teams"].isVisible() and shown.teams.space.focused == team
    assert len(asked["opened"]) == 1 and len(asked["focused"]) == 1


def test_j_goes_to_the_next_one_waiting_and_with_no_terminal_the_commands_go_to_the_clipboard(qapp, window,
                                                                                           monkeypatch):
    asked = recorded(monkeypatch, left=["claude --resume made-up"])
    shown = window()
    read(qapp, shown)
    first = actions.next_waiting(shown.snap.sessions.values())
    second = actions.next_waiting(shown.snap.sessions.values(), first.group, first.been)
    assert first.group == "needs" and first.session is not None and second.session is not None
    press(shown, "j")
    settled(qapp, shown)
    assert asked["focused"] == [first.session.title]
    assert shown.board.pick == shown.board.card_of(first.session.session_id)  # picked: its card, or its team's
    press(shown, "j")
    settled(qapp, shown)
    assert asked["focused"] == [first.session.title, second.session.title]
    login = titled(shown.snap, "Fix the login redirect loop").session_id
    assert shown.board.reveal(login)
    press(shown, "Enter")
    settled(qapp, shown)
    assert len(asked["opened"]) == 1 and QApplication.clipboard().text() == "claude --resume made-up"
    assert shown.bit_line.text() == opening.NO_TERMINAL and not shown.after_open.isActive()


def test_x_twice_on_a_team_with_members_open_closes_their_tabs(qapp, window, monkeypatch):
    closed = []

    def close_tab(name):
        closed.append(name)
        return True

    monkeypatch.setattr(focus, "close_tab", close_tab)
    monkeypatch.setattr(actions, "close_tabs", CLOSE_TABS)  # as outside the demo: the tabs are looked for
    shown = window()
    read(qapp, shown)
    state = next(state for state in shown.snap.team_states.values()
                 if VM.members_open(state, shown.snap.sessions))
    team = state.team.name
    members = {name: shown.snap.sessions.get(s.session_id, s) if s is not None else None
               for name, s in state.sessions.items()}
    names = actions.open_names(state.team, members)
    assert names and shown.board.reveal(VM.TEAM_CARD + team)
    press(shown, "x")
    assert shown.bit_line.text() == actions.closing_note(state.team, members) and closed == []
    assert shown.front.team_keys().held("close") == team  # the terminal's x (TeamKeys.close), its press kept
    shown.engine.state.team_presses["close"] = (team, 0.0)  # too late: x again only says it again
    press(shown, "x")
    assert closed == [] and shown.bit_line.text().startswith(f"Press x again to close the {len(names)} open")
    press(shown, "x")
    settled(qapp, shown)
    assert closed == names and shown.front.team_keys().held("close") is None and saved_marks()["hidden"] == []
    assert shown.bit_line.text() == f"The team's members: closed {len(names)} tabs." and shown.after_open.isActive()


def test_x_twice_in_the_demo_says_which_tabs_would_have_closed_and_looks_for_none(qapp, window, monkeypatch):
    asked = []
    monkeypatch.setattr(focus, "close_tab", asked.append)
    shown = window()
    read(qapp, shown)
    state = next(state for state in shown.snap.team_states.values()
                 if VM.members_open(state, shown.snap.sessions))
    members = {name: shown.snap.sessions.get(s.session_id, s) if s is not None else None
               for name, s in state.sessions.items()}
    names = actions.open_names(state.team, members)
    assert len(names) > 1 and shown.board.reveal(VM.TEAM_CARD + state.team.name)
    press(shown, "x")
    press(shown, "x")
    settled(qapp, shown)
    tabs = f"{', '.join(names[:-1])} and {names[-1]}"
    assert shown.bit_line.text() == (f"Nothing closes in the demo. For real, the tabs of {tabs} would close, as on "
                                      "/exit; the sessions stay.") and asked == []


def menu_items(shown) -> list[tuple[str, bool, str]]:
    """The right-click menu shown: each item's words (its key after a tab), whether it can be picked, and a
    greyed key's tip (why not)."""
    return [(item.text(), item.isEnabled(), "" if item.isEnabled() or item.data() is None else item.toolTip())
            for item in shown.popup.actions() if not item.isSeparator()]


def right_click(widget, spot: QPoint) -> None:
    QApplication.sendEvent(widget, QContextMenuEvent(QContextMenuEvent.Reason.Mouse, spot, widget.mapToGlobal(spot)))


def menu_key(widget) -> None:
    corner = QPoint(0, 0)
    QApplication.sendEvent(widget, QContextMenuEvent(QContextMenuEvent.Reason.Keyboard, corner, widget.mapToGlobal(corner)))


def test_a_right_click_on_a_card_or_a_row_picks_it_and_offers_the_drawers_buttons(qapp, window):
    shown = window()
    read(qapp, shown)
    board, snap = shown.board, shown.snap
    login = titled(snap, "Fix the login redirect loop").session_id  # closed: its lane folds till revealed
    assert board.reveal(login) and board.reveal(next(key for key in board.cards if key != login))

    def card_spot(key: str):
        pane = next(pane for pane in board.panes.values() if pane.rect_of(key) is not None)
        pane.show_band(key)
        return pane.viewport(), pane.rect_of(key).center().toPoint()

    right_click(*card_spot(login))
    assert board.pick == login and shown.popup is not None and shown.popup.isVisible()
    items = menu_items(shown)
    assert items[0] == ("Fix the login redirect loop", False, "")  # the heading: what it is for
    assert items[1:] == [(f"{words}\t{key}", shown.why_not(key) is None, shown.why_not(key) or "")
                         for key, words in shown.drawer.offered]  # the drawer's buttons, greyed as there
    pin = next(item for item in shown.popup.actions() if item.data() == "f")
    assert pin.isEnabled()
    pin.trigger()
    assert saved_marks()["pinned"] == [login] and shown.bit_line.text().startswith("Pinned “Fix the login")
    shown.popup.close()
    assert shown.popup is None
    team = next(iter(snap.team_states))
    right_click(*card_spot(VM.TEAM_CARD + team))  # a team's card: its menu
    items = menu_items(shown)
    assert board.pick == VM.TEAM_CARD + team and items[0] == (f"Team {team}", False, "")
    assert ("Add members\ta", True, "") in items
    busy = [(words, tip) for words, enabled, tip in items if words.startswith("Hand team over") and not enabled]
    assert busy == [("Hand team over\t3 still busy", "lead, api, tests are working: hand the team over once they wait for you.")]  # not now, and why
    shown.set_view("table")
    table = shown.table
    open_one = next(key for key in table.keys if key in snap.sessions and snap.sessions[key].exit is sessions.Exit.RUNNING)

    def row_spot(key: str) -> QPoint:
        return table.visualRect(table.grid.index(table.keys.index(key), COLUMN["title"])).center()

    shown.popup.close()
    picked = table.pick
    right_click(table.viewport(), row_spot(table.keys[0]))  # the open ones' heading: nothing
    assert table.keys[0].startswith(rowwords.HEADING) and table.pick == picked and shown.popup is None
    right_click(table.viewport(), row_spot(open_one))
    items = menu_items(shown)
    assert table.pick == open_one and items[0][0] == actions.clip(snap.sessions[open_one].title, main.MENU_TITLE)
    assert all(enabled and tip == "" for _, enabled, tip in items[1:])  # p too: its tab comes to the front
    assert any(words.endswith("\tp") for words, _, _ in items[1:])
    first = shown.popup
    menu_key(table)  # the menu key: the picked row's
    assert shown.popup is not first and menu_items(shown)[0] == items[0] and not first.isVisible()
    shown.set_view("board")
    menu_key(board)  # on the board: the picked card's (the pick is one across the views)
    assert board.pick == open_one and menu_items(shown)[0] == items[0]
    shown.close()
    assert shown.popup is None


def test_the_menu_of_a_drop_in_space_is_forgotten_once_it_is_closed(qapp, window):
    """It was kept after it was gone: the next right click, or closing the window, ran into a deleted menu."""
    shown = window()
    read(qapp, shown)
    one, other = list(shown.snap.sessions)[:2]
    for _ in range(2):
        shown.canvas_drop_merge(one, "", other, QPoint(30, 30))
        assert shown.popup is not None
        shown.popup.close()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert shown.popup is None


def test_the_demo_window_says_what_would_have_opened(qapp, monkeypatch):
    for name in frame.DEMO_ENV:  # made_up_world points these at its own home, and puts them back
        monkeypatch.setenv(name, os.environ.get(name, ""))
    told = main.Told()
    with frame.made_up_world(True, told.said.emit):
        shown = main.MainWindow(start=False, demo=True, view="board", workspace="classic")  # on the board (the window's own view is the Table)
        told.said.connect(shown.demo_told)
        try:
            shown.show()
            QTest.qWaitForWindowActive(shown, 3000)
            read(qapp, shown)
            assert shown.board.reveal(titled(shown.snap, "Fix the login redirect loop").session_id)
            press(shown, "Enter")
            settled(qapp, shown)
            wait(qapp, lambda: "Nothing opens" in shown.bit_line.text())
            qapp.processEvents()
            assert shown.bit_line.text().startswith("Nothing opens in the demo. For real, a new tab would run: ")
            assert not shown.opener.update  # no claude update over made-up sessions
        finally:
            shown.settle()
            shown.close()


def test_it_never_acts(qapp, window, world, monkeypatch):
    """No actor lock claimed, no plan limit or account recorded, agy never run, nothing sent or closed,
    whatever key is pressed. What a key asks for past the window is done (Enter opens: the demo's
    stand-in says what would have), and nothing more."""
    done = []
    for name in ("claim", "first_to", "release"):
        monkeypatch.setattr(actor, name, lambda *a, _name=name, **k: done.append(_name))
    monkeypatch.setattr(agy, "_run_usage", lambda timeout: done.append("agy /usage"))
    for module, name in ((teams, "new_team"), (teams, "save"), (teambus, "send"), (usage, "record"),
                         (accounts, "remember")):
        monkeypatch.setattr(module, name, lambda *a, _name=name, **k: done.append(_name))
    shown = window()
    for _ in range(3):
        read(qapp, shown)
    for _group, keys in main.WINDOW_KEYS:
        for key, _action, _words in keys:
            if key in ("q", "?", "Esc"):
                continue
            for sequence in main.sequences(key):
                QTest.keySequence(shown, sequence)
    settled(qapp, shown)
    assert done == []
    # the demo's stand-ins were asked to start, type or rename nothing; Enter's tabs alone
    assert all(words.startswith("Nothing opens in the demo.") for words in world)
    assert shown.isVisible()


def test_question_mark_lists_the_keys_and_q_closes(qapp, window):
    shown = window()
    QTest.keyClick(shown, Qt.Key.Key_Question, Qt.KeyboardModifier.ShiftModifier)
    qapp.processEvents()
    dialogs = [w for w in qapp.topLevelWidgets() if isinstance(w, keyslist.KeysDialog) and w.isVisible()]
    assert dialogs
    for dialog in dialogs:
        dialog.close()
    shown.activateWindow()
    QTest.qWaitForWindowActive(shown, 3000)
    QTest.keyClick(shown, Qt.Key.Key_Q)
    qapp.processEvents()
    assert not shown.isVisible()


def keys_dialog(qapp, shown) -> keyslist.KeysDialog:
    """? pressed: the list it opens."""
    shown.actions_by_key["?"].trigger()
    qapp.processEvents()
    (dialog,) = [w for w in qapp.topLevelWidgets() if isinstance(w, keyslist.KeysDialog) and w.isVisible()]
    return dialog


def keys_list(qapp, shown) -> str:
    """What ? lists, as plain text (the dialog closed again)."""
    dialog = keys_dialog(qapp, shown)
    text = dialog.plain()
    dialog.close()
    return text


def pick_line(dialog: keyslist.KeysDialog, key: str) -> None:
    (at,) = [one[0] for one in dialog.every if one[1] == key]
    dialog.rows.go_to(at)
    dialog.rows.scrollTo(dialog.rows.currentIndex())  # in sight, for a click on it


def test_one_look_here_t_in_no_list_and_the_theme_picked_in_the_terminal_never_read(qapp, window):
    """Sinan's call (2026-11-26): no theme in the window. t is in no menu, nor in ?, nor in the palette, and the
    accent is the dashboard's own orange whatever config.json's theme (the terminal's t) is."""
    assert merge_json("config.json", theme="tabmancer-black-green")
    shown = window()
    orange = palette.THEMES[palette.DEFAULT_THEME][1]
    assert palette.saved_theme() == "tabmancer-black-green" and look.accent() == shown.accent == orange
    in_menus = {action.data() for menu in shown.menus.findChildren(QMenu) for action in menu.actions()}
    assert "t" not in shown.actions_by_key and "t" not in in_menus
    assert "colour theme" not in keys_list(qapp, shown)
    shown.open_commands()
    assert "t" not in {entry.key for entry in shown.command_bar.entries if entry.kind == "key"}
    shown.command_bar.hide()


def test_v_is_the_terminals_own_said_so_wherever_it_shows_and_j_has_its_place_on_the_key_bar(qapp, window):
    """V lays the terminal's list and preview out; here the panels drag, split and float (Sinan's call,
    2026-11-26). Greyed with those words in its menu, in ? and in the palette (never "yet"), and off the key
    bar, whose place is j's. b, the last key still to come, is the window's own since the pet (2026-11-27)."""
    shown = window()
    own = main.TERMINALS["V"]
    made = shown.actions_by_key["V"]
    assert not made.isEnabled() and made.toolTip().endswith(f". {own}")
    assert "V" not in dict(main.KEY_BAR) and dict(main.KEY_BAR)["j"] == "needs you" and "j" not in shown.keybar.dim
    lines = keys_list(qapp, shown).splitlines()
    (v_line,) = [line for line in lines if line.startswith("V ")]
    (b_line,) = [line for line in lines if line.startswith("b ")]
    assert v_line.endswith(f"({own})") and b_line == f"{'b':<6}{main.OWN_WORDS['b']}"
    shown.open_commands()
    by_key = {entry.key: entry for entry in shown.command_bar.entries if entry.kind == "key"}
    assert not by_key["V"].enabled and by_key["V"].why == own
    assert by_key["b"].enabled
    shown.command_bar.hide()


def test_enter_on_a_line_of_question_mark_runs_its_key_as_the_terminals_menu_does(qapp, window):
    """Sinan's call (2026-11-27): ? runs the picked key, as the terminal's ? menu. ↑↓ steps over the groups'
    headings and gaps; Enter on l's line: the list goes and the live view comes, l again (a double click) goes
    back; Enter on ?'s own line only closes it."""
    shown = window()
    before = shown.view
    assert before != "live"
    dialog = keys_dialog(qapp, shown)
    assert dialog.picked() == "Ctrl+K" and dialog.find.hasFocus()
    been = set()
    for _ in dialog.every:
        QTest.keyClick(dialog.find, Qt.Key.Key_Down)
        been.add(dialog.one())
    assert been == set(dialog.every) and dialog.picked() == "Ctrl+K"  # each once, and round
    pick_line(dialog, "l")
    assert dialog.now.text() == keyslist.RUNS
    held = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier, "\r", True)
    QApplication.sendEvent(dialog.find, held)
    assert dialog.isVisible()  # one held since before the list came runs nothing
    QTest.keyClick(dialog.find, Qt.Key.Key_Return)
    wait(qapp, lambda: shown.view == "live")  # run once the list has gone, on a later turn of the event loop (run_picked)
    assert not dialog.isVisible()
    dialog = keys_dialog(qapp, shown)
    pick_line(dialog, "l")
    rows = dialog.rows
    at = rows.visualRect(rows.currentIndex()).center()
    QTest.mouseClick(rows.viewport(), Qt.MouseButton.LeftButton, pos=at)  # picked (it was): nothing runs yet
    qapp.processEvents()
    assert dialog.isVisible() and shown.view == "live"
    QTest.mouseDClick(rows.viewport(), Qt.MouseButton.LeftButton, pos=at)
    wait(qapp, lambda: shown.view == before)
    assert not dialog.isVisible()
    dialog = keys_dialog(qapp, shown)
    pick_line(dialog, "?")
    assert dialog.now.text() == keyslist.ITSELF
    QTest.keyClick(dialog.find, Qt.Key.Key_Return)
    qapp.processEvents()
    assert not [w for w in qapp.topLevelWidgets() if isinstance(w, keyslist.KeysDialog) and w.isVisible()]


def test_a_greyed_line_of_question_mark_says_why_and_runs_nothing(qapp, window, monkeypatch):
    """V (the terminal's own): picked, the line under the list says where it is done; Enter says it louder and runs
    nothing, the list staying."""
    shown = window()
    ran = []
    monkeypatch.setattr(shown, "run_key", ran.append)
    dialog = keys_dialog(qapp, shown)
    pick_line(dialog, "V")
    assert dialog.now.text() == main.TERMINALS["V"] and look.AMBER not in dialog.now.styleSheet()
    assert not dialog.go.isEnabled() and dialog.rows.line().off
    QTest.keyClick(dialog.find, Qt.Key.Key_Return)
    qapp.processEvents()
    assert dialog.isVisible() and ran == [] and look.AMBER in dialog.now.styleSheet()
    pick_line(dialog, "↑ ↓")
    QTest.keyClick(dialog.find, Qt.Key.Key_Return)  # done by hand: said, and the list stays
    assert dialog.isVisible() and ran == [] and dialog.now.text() == keyslist.BY_HAND
    pick_line(dialog, "j")
    QTest.keyClick(dialog.find, Qt.Key.Key_Return)
    wait(qapp, lambda: ran)
    assert ran == ["j"]  # what is done here goes to the window's own run_key


def test_what_is_typed_finds_a_key_or_what_it_does(qapp, window):
    shown = window()
    dialog = keys_dialog(qapp, shown)
    high, every = dialog.height(), len(dialog.rows.lines())
    QTest.keyClicks(dialog.find, "hand over")
    found = dialog.found()
    assert 0 < len(found) < every and all("hand" in one[3].lower() and "over" in one[3].lower() for one in found)
    assert dialog.height() == high  # it does not jump about under the typing
    for typed in ("h", "H"):
        dialog.find.setText(typed)
        assert dialog.picked() == typed  # the key itself first, a capital another key
    dialog.find.setText("no such thing")
    assert dialog.rows.lines() == [] and dialog.now.text() == keyslist.NONE and not dialog.go.isEnabled()
    QTest.keyClick(dialog.find, Qt.Key.Key_Return)
    assert dialog.isVisible()
    dialog.find.setText("se")
    QTest.keyClicks(dialog.find, "q")  # typed among other letters it is a letter
    assert dialog.isVisible() and dialog.find.text() == "seq"
    dialog.find.clear()
    assert len(dialog.rows.lines()) == every
    for closes in ("q", "?"):
        dialog = keys_dialog(qapp, shown) if not dialog.isVisible() else dialog
        QTest.keyClicks(dialog.find, closes)
        qapp.processEvents()
        assert not dialog.isVisible()


def test_every_keys_words_are_whole_under_the_list(qapp, window):
    shown = window()
    dialog = keys_dialog(qapp, shown)
    for one in dialog.every:
        dialog.rows.go_to(one[0])
        assert dialog.more.heightForWidth(dialog.more.width()) <= dialog.more.height(), one[1]
    dialog.close()


def test_b_makes_bit_lively_calm_or_away_and_the_terminals_bit_too(qapp, window):
    """b in the window (Sinan's call, 2026-11-27: the pet): lively, calm, away and lively again, saved as the
    terminal's b saves it (config.json "mascot"), said in Bit's bubble. Calm makes the team views calm too
    (teamgraph.motion); away leaves no Bit on the window, its words staying in the bubble. The terminal's "blocks"
    reads lively here."""
    merge_json("config.json", mascot="blocks")
    shown = window()
    read(qapp, shown)
    pet = shown.pet
    assert pet.way == "pixels" and not pet.at.isNull()
    for way in ("calm", "away", "pixels"):
        shown.actions_by_key["b"].trigger()
        assert pet.way == way and read_json("config.json")["mascot"] == way
        assert shown.bit_line.text() == bitpet.SAID[way]
        assert pet.life.calm == (way == "calm") and (teamgraph.motion() == "calm") == (way == "calm")
        assert pet.at.isNull() == (way == "away") and pet.stage.bit.isVisible() == (way != "away")
        if way == "away":
            assert not any(timer.isActive() for timer in pet.timers) and pet.stage.speech.isVisible()


def test_bit_walks_the_panels_floors_and_the_windows_bottom_with_no_stage_to_pick_and_an_old_pick_ignored(
        qapp, window):
    """Sinan's pick (2026-11-30, b + the window's bottom): Bit stands on floors, each panel in sight in the
    window under its title strip (the top of its content) and the window's bottom over the key bar, all across;
    never on a panel's content. Views has no Bit menu; a config.json saved with the old "pet" pick still opens as
    it did, the pick ignored and left in the file."""
    merge_json("config.json", pet="floor")
    shown = window()
    read(qapp, shown)
    titles = [action.text() for action in shown.menus_by_group["Views"].actions()]
    assert "Tabmancer" not in titles and "Reduce motion" in titles
    assert not hasattr(shown, "bit_homes") and not hasattr(bitpet, "STAGES")
    pet, area = shown.pet, shown.bit_area()
    assert area.top() == shown.menuWidget().geometry().bottom() + 1
    assert area.bottom() + 1 == shown.statusBar().geometry().top() and area.width() == shown.width()
    bit = pet.stage.bit
    assert bit.parentWidget() is shown and bit.isVisible() and area.contains(pet.at)
    assert read_json("config.json")["pet"] == "floor"
    life = pet.life
    # a title strip says its room anew at the reading: Bit reads its floors again at the next turn
    wait(qapp, lambda: [ledge.name for ledge in life.ledges] == [ledge.name for ledge in pet.ledges()])
    floors = {ledge.name: ledge for ledge in life.ledges}
    def room_for_bit(dock) -> bool:  # a title strip that says its room (its dock head does): wide enough for the slim
        left, right = bitpet.number(dock.property(bitpet.ROOM_LEFT)), bitpet.number(dock.property(bitpet.ROOM_RIGHT))
        return left is None or right is None or right - left >= bitpet.SLIM_TO - bitpet.SLIM_FROM

    in_sight = {dock.objectName() for dock in shown.docks.values()
                if dock.isVisible() and not dock.isFloating() and not dock.visibleRegion().isEmpty()
                and room_for_bit(dock)}
    assert set(floors) == in_sight | {bitpet.WINDOW_FLOOR}
    for dock in shown.docks.values():
        if dock.objectName() in floors:
            top = dock.widget().mapTo(shown, QPoint(0, 0)).y()
            assert area.y() + floors[dock.objectName()].y * bitpet.OCTANT + bitpet.SPRITE_H == pytest.approx(top)
    bottom = floors[bitpet.WINDOW_FLOOR]
    assert area.y() + bottom.y * bitpet.OCTANT + bitpet.SPRITE_H == pytest.approx(area.bottom() + 1)
    assert bottom.left * bitpet.OCTANT == bitpet.EDGE and bottom.right * bitpet.OCTANT == pytest.approx(area.width() - bitpet.SPRITE_W - bitpet.EDGE)
    here = life.ledge()
    assert here is not None and here.name == bitpet.HOME[0] == "dock-sessions"  # never dropped: home, on Sessions
    assert bit.geometry().bottom() + 1 == shown.docks["Sessions"].widget().mapTo(shown, QPoint(0, 0)).y()
    assert "Bit" not in shown.docks and not hasattr(shown, "bit_dock")  # no panel of its own


def test_bit_stays_on_the_window_whatever_the_sessions_panel_shows_over_every_panel_and_goes_with_its_own_panel(
        qapp, window):
    """Board, Table, Live, the Sessions panel closed, floating or behind a tab: Bit where it is, on the window.
    A panel raised: Bit raised over it again. Bit away (b): none anywhere; back, Bit back where it was."""
    merge_json("config.json", bit_on=[bitpet.WINDOW_FLOOR, 0.3])  # on the window's bottom: no panel's head moves it
    shown = window()
    read(qapp, shown)
    pet, dock = shown.pet, shown.docks["Sessions"]
    bit = pet.stage.bit
    pet.pause()  # no stroll between the checks: they are about where Bit is drawn
    at = QRect(bit.geometry())
    shown.hours.close()  # with news of a while away Live has Bit in its line (test_desktop_list_does)
    for view in ("table", "live", "board"):
        shown.set_view(view)
        qapp.processEvents()
        assert bit.isVisible() and bit.geometry() == at, view
    for where, away, back in (("closed", dock.close, lambda: (dock.show(), dock.raise_())),
                              ("floating", lambda: dock.setFloating(True),
                               lambda: (dock.setFloating(False), dock.raise_())),
                              ("raised over", lambda: (shown.tabifyDockWidget(dock, shown.docks["Preview"]),
                                                       shown.docks["Preview"].raise_()), dock.raise_)):
        away()
        qapp.processEvents()
        assert bit.isVisible(), where
        back()
        qapp.processEvents()
        pet.pause()
        assert bit.isVisible(), where
    dock.raise_()  # a panel raised: Bit over it again, on a later turn of the event loop (Stage.later)
    want = [pet.stage.glow, pet.stage.picture, bit, pet.stage.card, pet.stage.speech]
    wait(qapp, lambda: [kid for kid in shown.children() if isinstance(kid, QWidget)][-5:] == want)
    at = QRect(bit.geometry())
    pet.set_way("away")
    qapp.processEvents()
    assert not bit.isVisible() and not pet.stage.card.isVisible() and not pet.lively()
    pet.set_way("pixels")
    qapp.processEvents()
    pet.pause()
    assert bit.isVisible() and bit.geometry() == at


def test_bit_dropped_somewhere_falls_to_a_floor_and_opens_there_in_the_next_window(qapp, window):
    """Let go over a panel, Bit falls to the floor below (or the window's bottom); where it landed is saved as
    that floor and how far along it (config.json "bit_on"), and the next window starts Bit there."""
    shown = window()
    read(qapp, shown)
    pet = shown.pet
    pet.pause()
    bit, area = pet.stage.bit, shown.bit_area()
    mask = bit.mask()
    own = next(QPoint(x, y) for y in range(bit.height()) for x in range(bit.width()) if mask.contains(QPoint(x, y)))
    taken = bit.mapToGlobal(own)
    to = shown.mapToGlobal(area.center())
    pet.press(taken)
    pet.drag(to)
    pet.release(to)
    life = pet.life
    for _ in range(2000):
        if life.action not in ("fall", "hop", "held"):
            break
        pet.step()
        pet.ticker.stop()
    pet.pause()
    landed = life.ledge()
    assert landed is not None and life.action not in ("fall", "hop", "held")
    dropped = QRect(bit.geometry())
    assert dropped.bottom() >= shown.mapFromGlobal(to).y() - own.y() + bit.height() - 1  # it fell, never rose
    name, along = read_json("config.json")["bit_on"]
    assert name == landed.name and along == pytest.approx(landed.along(life.x), abs=1e-4)
    again = window()
    read(qapp, again)
    again.pet.pause()
    assert again.bit_area() == area and again.pet.life.ledge().name == name
    moved = again.pet.stage.bit.geometry()
    assert moved.size() == dropped.size() and abs(moved.x() - dropped.x()) <= 1 and moved.y() == dropped.y()


def test_minimised_or_in_the_tray_bit_peeks_by_the_clock_told_what_bit_here_is_and_a_click_brings_the_window_back(
        qapp, window, monkeypatch):
    """Away (minimised, or in the tray), Bit by the clock (desktop.peek), told what Bit in the window is told; a
    click on it: the window back, and Bit by the clock gone. With b away: none. Closed for good, the window takes
    it with it."""
    monkeypatch.setattr(peek, "busy", lambda: False)
    shown = window()
    read(qapp, shown)
    assert shown.peek is None  # in sight: none made
    shown.showMinimized()
    qapp.processEvents()
    by_clock = shown.peek
    assert by_clock is not None and by_clock.isVisible() and shown.pet.peek is by_clock
    assert (by_clock.working, by_clock.waiting) == (shown.pet.life.working, shown.pet.life.waiting + shown.pet.life.asking)
    shown.pet.set_mood(0, shown.pet.life.waiting + 1)
    assert by_clock.waiting == shown.pet.life.waiting  # the news passed on
    by_clock.forward.emit()  # a click on it
    qapp.processEvents()
    assert not shown.isMinimized() and shown.isVisible()
    wait(qapp, lambda: not by_clock.isVisible(), 5)  # down behind the taskbar's edge
    shown.to_tray()
    assert not shown.isVisible() and by_clock.isVisible()
    shown.come_forward()
    assert shown.isVisible()
    wait(qapp, lambda: not by_clock.isVisible(), 5)
    shown.showNormal()
    shown.bit_key()
    shown.bit_key()
    assert shown.pet.way == "away"
    shown.showMinimized()
    qapp.processEvents()
    assert not by_clock.isVisible()
    shown.bit_key()  # lively again, still away: Bit by the clock
    assert by_clock.isVisible()
    shown.close()
    assert shown.peek is None and shown.pet.peek is None and not by_clock.isVisible()


@pytest.mark.parametrize("large", ["showMaximized", "showFullScreen", "showNormal"])
def test_the_window_comes_back_as_large_as_it_was_put_away(qapp, window, monkeypatch, large):
    monkeypatch.setattr(peek, "busy", lambda: False)
    shown = window()
    getattr(shown, large)()
    qapp.processEvents()
    was, size = (shown.isMaximized(), shown.isFullScreen()), shown.size()
    shown.setWindowState(shown.windowState() | Qt.WindowState.WindowMinimized)  # as its button on the taskbar does it
    qapp.processEvents()
    assert shown.isMinimized() and shown.peek is not None
    shown.peek.forward.emit()  # a click on Bit there
    qapp.processEvents()
    assert not shown.isMinimized() and (shown.isMaximized(), shown.isFullScreen()) == was and shown.size() == size
    shown.to_tray()
    shown.come_forward()
    qapp.processEvents()
    assert (shown.isMaximized(), shown.isFullScreen()) == was and shown.size() == size


def test_bit_by_the_clock_says_who_needs_you_with_names_on_and_opens_the_tab_or_wrapped(qapp, window, monkeypatch):
    """Settings ▸ Names at the taskbar, off unless turned on: who needs you, in the colours they have in Space. A click on
    one goes to its tab; one on the week's present to Wrapped, and Bit in the window brings no second one."""
    monkeypatch.setattr(peek, "busy", lambda: False)
    shown = window()
    read(qapp, shown)
    assert not shown.names_action.isChecked()
    shown.showMinimized()
    qapp.processEvents()
    by_clock = shown.peek
    assert by_clock.needs == () and not by_clock.names
    shown.names_action.trigger()
    needing = bitpet.wanting(shown.snap.sessions.values(), shown.snap.hidden)
    assert by_clock.names and [who.session for who in by_clock.needs] == needing and needing
    assert all(who.name and who.words for who in by_clock.needs)
    gone = []
    monkeypatch.setattr(shown.front, "go_to_tab", lambda session: gone.append(session.session_id))
    by_clock.opened.emit(needing[0])
    assert gone == needing[:1] and shown.isMinimized()
    opened = []
    monkeypatch.setattr(shown, "wrapped_key", lambda: opened.append(True))
    shown.pet.present()
    assert [part for part, _say, _since in by_clock.notes] == ["week"]
    by_clock.wrapped.emit()
    assert opened == [True] and not shown.isMinimized() and shown.pet.gift_due is None
    shown.names_action.trigger()
    assert not by_clock.names


def test_bit_knows_what_the_sessions_do_after_each_reading(qapp, window):
    """Each reading tells Bit how many sessions work and how many need you (the terminal's counts): it calls
    while one needs you."""
    shown = window()
    read(qapp, shown)
    snap = shown.snap
    working, waiting = bitpet.mood(snap.sessions.values(), snap.hidden)
    assert (shown.pet.life.working, shown.pet.life.waiting) == (working, waiting)
    shown.pet.set_mood(working, waiting + 1)
    assert shown.pet.life.waiting == waiting + 1 and (waiting or shown.pet.life.action == "call")


def test_q_and_question_mark_close_the_keys_list_and_never_quit(qapp, window):
    """In the list, q and ? close it, as the terminal's: typed there, never the window's own q (quit)."""
    shown = window()
    for key, held in ((Qt.Key.Key_Q, Qt.KeyboardModifier.NoModifier),
                      (Qt.Key.Key_Question, Qt.KeyboardModifier.ShiftModifier)):
        dialog = keys_dialog(qapp, shown)
        QTest.keyClick(dialog.find, key, held)
        qapp.processEvents()
        assert not dialog.isVisible() and shown.isVisible()


def test_a_second_open_brings_the_first_forward(qapp, window, monkeypatch):
    shown = window()
    came = []
    monkeypatch.setattr(shown, "come_forward", lambda: came.append(True))
    assert main.knock() is True
    wait(qapp, lambda: came, seconds=5)
    assert main.door() != frame.door("monitor", "main")  # never a team called main's monitor
    monkeypatch.setattr(main, "MainWindow", lambda *a, **kw: pytest.fail("a second window"))
    assert main.run() == 0
    shown.close()
    qapp.processEvents()
    assert main.knock() is False  # closed: its door with it


KNOCK = "import sys; from tabmancer.desktop import frame, main; sys.exit(not frame.knock(main.door(), *sys.argv[1:]))"


def knocking(*said: str) -> subprocess.Popen:
    """A knock from another process, as `tabmancer live` knocks (same tabmancer folder, so the same door): the
    window's events go on meanwhile. From this process it would wait on the window it knocks at, and a thread
    of it has no Qt events to send its word with."""
    return subprocess.Popen([sys.executable, "-c", KNOCK, *said], env=dict(os.environ))


def test_live_with_the_window_open_switches_it_to_live(qapp, window, monkeypatch):
    """`tabmancer live` while the window is open: the knock names the view, and the open window shows it; a
    plain knock (`tabmancer` again) and a word it does not know leave the view as it is."""
    shown = window()
    came = []
    monkeypatch.setattr(shown, "come_forward", lambda: came.append(True))
    shown.view_actions["table"].trigger()
    knocked = knocking("live")
    wait(qapp, lambda: knocked.poll() == 0 and shown.view == "live" and came, seconds=20)
    QTest.keyClick(shown, Qt.Key.Key_L)  # l: back to the view it showed before the knock
    assert shown.view == "table"
    for said in ((), ("nonsense board-ish",)):
        knocked = knocking(*said)
        wait(qapp, lambda knocked=knocked: knocked.poll() == 0, seconds=20)
    wait(qapp, lambda: len(came) == 3, seconds=5)
    for _ in range(20):
        qapp.processEvents()
    assert shown.view == "table"  # nothing named that it knows
    knocked = knocking("board")
    wait(qapp, lambda: knocked.poll() == 0 and shown.view == "board", seconds=20)


def test_run_with_a_view_and_the_window_open_names_it_at_the_door(monkeypatch):
    """run(view=) knocks with the view: an open window takes it, and no second one opens."""
    asked = []
    monkeypatch.setattr(main, "knock", lambda view="": asked.append(view) or True)
    monkeypatch.setattr(main, "MainWindow", lambda *a, **kw: pytest.fail("a second window"))
    assert main.run(view="live") == 0 and main.run() == 0
    assert asked == ["live", ""]


def test_cli_opens_the_window_till_it_closes(qapp, world, monkeypatch, later):  # noqa: F811
    """The seam: `tabmancer desktop` to a window that reads the sessions, then closes, and is deleted on the
    GUI thread (never left for the cycle collector to free on another one)."""
    seen, shown = [], []

    def look_then_quit():
        windows = [w for w in qapp.topLevelWidgets() if isinstance(w, main.MainWindow) and w.isVisible()]
        if windows and windows[0].snap is not None:
            seen.append(len(windows[0].snap.sessions))
            shown.append(windows[0])
            qapp.quit()
        else:
            later(100, look_then_quit)

    later(100, look_then_quit)
    later(30_000, qapp.quit)  # never hangs the suite
    with pytest.raises(SystemExit) as out:
        cli.main(["desktop"])
    assert out.value.code == 0
    assert seen and seen[0] >= len(demo.SESSIONS)
    assert "main" in read_json(frame.LAYOUT_FILE)  # closed as a window closes
    assert not shiboken6.isValid(shown[0]) and gc.isenabled()


def test_run_opens_on_the_view_asked_for(qapp, world, later):  # noqa: F811
    """`tabmancer live`, the window now: run(view="live") opens it on the live view, and l goes back to the
    Table (the window's own view). While it is up a thread at work lets the window in sooner."""
    seen, switched, before = [], [], sys.getswitchinterval()

    def look_then_quit():
        windows = [w for w in qapp.topLevelWidgets() if isinstance(w, main.MainWindow) and w.isVisible()]
        if not windows:
            later(100, look_then_quit)
            return
        shown = windows[0]
        seen.append((shown.view, shown.view_group.checkedAction().text(), type(shown.shown_now()).__name__))
        switched.append(sys.getswitchinterval())
        shown.toggle_live()
        seen.append((shown.view, shown.view_group.checkedAction().text(), type(shown.shown_now()).__name__))
        qapp.quit()

    later(100, look_then_quit)
    later(30_000, lambda: qapp.exit(1))  # never hangs the suite
    assert main.run(view="live") == 0
    assert seen == [("live", "Live", "LiveHour"), ("table", "Table", "Table")]
    assert switched == [pytest.approx(main.SWITCH_SECONDS)] and main.SWITCH_SECONDS < before
    assert sys.getswitchinterval() == pytest.approx(before)


def test_the_demo_puts_the_world_back(qapp, monkeypatch, later):  # noqa: F811
    """`tabmancer desktop --demo`: the made-up sessions, and afterwards nothing of them left; the days
    and --all given reach the window's store and its info line."""
    before = {name: os.environ.get(name) for name in frame.DEMO_ENV}
    agents = sessions._agents_json
    seen, kept = [], []

    def look_then_quit():
        windows = [w for w in qapp.topLevelWidgets() if isinstance(w, main.MainWindow) and w.isVisible()]
        if windows and windows[0].snap is not None:
            shown = windows[0]
            seen.append((shown.brand.text(), len(shown.snap.sessions), shown.store.days, shown.store.include_all,
                         shown.info.text()))
            kept.append(shown)
            qapp.quit()
        else:
            later(100, look_then_quit)

    later(100, look_then_quit)
    later(30_000, qapp.quit)
    assert main.run(demo=True, days=30, include_all=True) == 0
    assert len(seen) == 1 and seen[0][0] == "◆ tabmancer demo" and seen[0][1] >= len(demo.SESSIONS)
    assert seen[0][2:4] == (30, True) and "last 30 days" in seen[0][4]
    assert {name: os.environ.get(name) for name in frame.DEMO_ENV} == before
    assert sessions._agents_json is agents
    assert not shiboken6.isValid(kept[0])  # deleted on the GUI thread as run ends


def test_who_acts_is_in_bits_bubble_for_a_while_when_it_is_this_window_and_till_a_click_when_it_is_not(qapp, window):
    """No panel for Bit's line: this window acting is said for REST_S seconds when it starts; another's, or none,
    stays up through other words till it changes or a click on Bit puts it away (and the next change brings it)."""
    shown = window()
    read(qapp, shown)
    pet = shown.pet
    shown.engine.state.acts = True
    shown.show_bit()
    assert pet.speech and pet.speech[0] == main.ACTS_HERE
    assert pet.hush_timer.isActive() and pet.hush_timer.interval() == main.REST_S * 1000
    assert pet.stage.bit.toolTip() == main.ACTS_HERE
    pet.hush()
    shown.show_bit()  # unchanged: said once, not again
    assert pet.speech is None and shown.bit_line.text() == main.ACTS_HERE
    shown.engine.state.acts = False
    shown.snap = dataclasses.replace(shown.snap, acting={"pid": 4242, "started": "made-up", "command": "tabmancer"})
    shown.show_bit()
    assert pet.speech[0] == main.ACTS_THERE and not pet.hush_timer.isActive()  # no time limit
    shown.say("Pinned.", 2)  # a key's words come over it ...
    assert pet.speech[0] == "Pinned."
    shown.said_timer.timeout.emit()
    shown.show_bit()  # ... and it comes back after them
    assert pet.speech[0] == main.ACTS_THERE
    shown.bit_asked()  # a click puts it away till it changes
    assert pet.speech is None and shown.rest_put_away
    shown.show_bit()
    assert pet.speech is None
    shown.bit_asked()  # a click again: said again
    assert pet.speech[0] == main.ACTS_THERE and not shown.rest_put_away
    shown.snap = dataclasses.replace(shown.snap, acting=None)
    shown.bit_asked()
    shown.show_bit()
    assert pet.speech[0] in (main.NONE_ACTS, main.NAMELESS_REST) and not pet.hush_timer.isActive()


def test_a_layout_kept_with_the_old_bit_panel_is_not_taken_up_so_no_empty_strip_is_left(qapp, window):
    """The window that had the Bit dock kept a v1 layout naming it: Qt would take that up and leave an empty
    strip where the panel was, so the layout's version moved on (LAYOUT_VERSION 2, 4 since) and an older one comes back as
    the panels as they start."""
    assert frame.LAYOUT_VERSION >= 2
    fresh = window()
    start = {name: dock.geometry().getRect() for name, dock in fresh.docks.items()}
    fresh.close()
    old = QMainWindow()
    old.resize(fresh.size())
    for name in ("dock-sessions", "dock-bit", "dock-preview", "dock-teams", "dock-projects", "dock-team"):
        dock = QDockWidget(name, old)
        dock.setObjectName(name)
        dock.setWidget(QWidget())
        old.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
    old.setCentralWidget(QWidget())
    kept = read_json(frame.LAYOUT_FILE)["main"]
    stale = base64.b64encode(bytes(old.saveState(1).data())).decode("ascii")
    merge_json(frame.LAYOUT_FILE, main={**kept, "state": stale, "docks": [*kept["docks"], "dock-bit"]})
    probe = QMainWindow()
    assert frame.restore_layout(probe, "main") is None  # the old version is refused: the panels as they start
    again = window()
    assert "Bit" not in again.docks and not again.findChildren(QDockWidget, "dock-bit")
    assert {name: dock.geometry().getRect() for name, dock in again.docks.items()} == start  # no strip, nowhere
    assert all(dock.isVisible() for dock in again.docks.values())
    again.close()
    assert base64.b64decode(read_json(frame.LAYOUT_FILE)["main"]["state"])  # kept again, as this version's


def test_canvas_node_resume_ignores_hidden_preselect_and_summary_never_starts_team(qapp, window, monkeypatch):
    """P0 regression: clicking Resume on a node in Canvas Space opens that exact node (never hijacked
    by hidden List preselect), and clicking Summary summarizes only that session instead of starting the team."""
    shown = window()
    read(qapp, shown)
    shown.apply_workspace("canvas", save=False)
    shown.canvas.set_mode("space")
    snap = shown.snap
    closed = [s for s in snap.sessions.values() if s.status is not sessions.Status.RUNNING]
    assert len(closed) >= 2
    target, other = closed[0], closed[1]
    shown.selected = {other.session_id}  # hidden preselect in List

    opened_ids: list[list[str]] = []
    monkeypatch.setattr(shown.opener, "open", lambda items, _snap: opened_ids.append([s.session_id for s in items]))
    shown.canvas_node_action("resume", "", target.session_id)
    assert opened_ids == [[target.session_id]]

    team = next(iter(snap.team_states))
    member_sid = next(s.session_id for s in snap.team_states[team].sessions.values() if s is not None)
    started_teams: list[str] = []
    summarized: list[str] = []
    monkeypatch.setattr(shown.front, "start_team", lambda t, _m: started_teams.append(t.name))
    monkeypatch.setattr(shown.summarizer, "start", lambda s: (summarized.append(s.session_id), True)[1])
    shown.canvas_node_action("summary", team, member_sid)
    assert started_teams == []
    assert summarized == [member_sid]


def test_canvas_clear_filters_syncs_top_hud_search_and_keeps_space_focus(qapp, window):
    """P0 regression: clear_filters clears both filter_box and the canvas's search_input, and
    picking a team in Canvas Space does not steal focus to the hidden Table/Board."""
    shown = window()
    read(qapp, shown)
    shown.apply_workspace("canvas", save=False)
    shown.canvas.set_mode("space")
    shown.canvas.top_hud.open_search("login")
    shown.words_changed("login")
    assert shown.filter_box.text() == "login" and shown.canvas.top_hud.search_input.text() == "login"

    shown.clear_filters()
    assert shown.words == "" and shown.filter_box.text() == "" and shown.canvas.top_hud.search_input.text() == ""

    team = next(iter(shown.snap.team_states))
    shown.pick_team(team)
    qapp.processEvents()
    assert not shown.table.hasFocus() and not shown.board.hasFocus()


@pytest.mark.parametrize("view", ["table", "board"])
def test_a_click_on_the_bars_words_takes_the_filter_off_and_then_the_ticks(qapp, window, monkeypatch, view):
    monkeypatch.setattr(shutdowns, "open_at_shutdown", OPEN_AT_SHUTDOWN)
    shown = window()
    read(qapp, shown)
    shown.apply_workspace("canvas", save=False)
    shown.set_view(view)
    shown.canvas.set_mode("space")
    top, ticked = shown.canvas.top_hud, set(shown.selected)
    shown.words_changed("login")
    assert len(ticked) == 2 == top.dock.says("ticked") and "login" in top.left.says("narrowed")[0]
    top.left.click("narrowed")  # the filter alone: the ticks may have been chosen one by one
    assert shown.words == "" and shown.selected == ticked and top.left.says("narrowed") is None and top.dock.says("ticked") == 2
    shown.clear_pill()  # as a click on the classic window's words, which say both
    assert shown.selected == set() == set(shown.drawer.ticked) and top.dock.says("ticked") is None
    shown.flip(ticked)
    top.dock.click("untick")
    assert shown.selected == set() and top.dock.says("untick") is None
    shown.canvas.set_mode("list")
    assert set(shown.shown_now().ticked) == set()  # nor in the List


def test_the_ticked_open_from_the_lower_bar_in_space_too(qapp, window, monkeypatch):
    monkeypatch.setattr(shutdowns, "open_at_shutdown", OPEN_AT_SHUTDOWN)
    shown = window()
    read(qapp, shown)
    shown.apply_workspace("canvas", save=False)
    shown.canvas.set_mode("space")
    opened = []
    monkeypatch.setattr(shown.opener, "open", lambda chosen, snap: opened.append({s.session_id for s in chosen}))
    ticked, dock = set(shown.selected), shown.canvas.bottom_hud
    chip = next(part for part in dock.parts if part.key == "ticked")
    assert "Route the power plane" in chip.tip and "open at the last shutdown" in chip.tip
    dock.click("ticked")
    assert opened == [ticked] and len(ticked) == 2


def test_space_hears_where_the_minimap_stands(qapp, window):
    shown = window()
    read(qapp, shown)
    shown.apply_workspace("canvas", save=False)
    shown.canvas.set_mode("space")
    shown.resize(1660, 800)
    qapp.processEvents()
    small, graph = shown.canvas.minimap_hud, shown.teams.space
    _, bounds, view = graph.minimap_data()
    shown.canvas.update_minimap(([(float(n), 0.0, "#4db6a8", True) for n in range(20)], bounds, view))  # many: it is wanted
    assert small.isVisible() and graph.corner.toRect() == small.geometry()
    assert small.geometry().topLeft() == graph.mapFrom(shown.canvas, small.pos())  # the two count from the same corner


def test_esc_puts_an_empty_search_away_before_it_closes_the_window(qapp, window, monkeypatch):
    shown = window()
    read(qapp, shown)
    shown.apply_workspace("canvas", save=False)
    shown.canvas.set_mode("space")
    closed, field = [], shown.canvas.top_hud.search_input
    with monkeypatch.context() as only_here:  # the window has to close for real before it is let go
        only_here.setattr(shown, "close", lambda: closed.append(True))
        shown.find_words()
        qapp.processEvents()
        assert field.isVisible()
        shown.back()
        assert closed == [] and not field.isVisible()
        shown.activateWindow()
        assert QTest.qWaitForWindowActive(shown)  # only an active window's fields hear that the keys go
        shown.find_words()
        field.clearFocus()  # as a click on the ground does: it folds by itself
        assert not field.isVisible()
        shown.canvas.top_hud.open_search()
        field.setText("login")
        shown.back_to_board()
        shown.back()
        assert closed == [] and not field.isVisible() and shown.words == ""
        shown.back()
        assert closed == [True]


def test_a_view_picked_from_space_is_shown_also_when_it_is_the_one_behind_it(qapp, window):
    """The Views menu, the palette and l, with the Table (or Live) the last view before Space."""
    shown = window()
    read(qapp, shown)
    shown.apply_workspace("canvas", save=False)
    for name in ("table", "board", "live"):
        shown.pick_view(name)
        shown.canvas.set_mode("space")
        assert shown.in_canvas_space() and shown.view == name
        shown.pick_view(name)
        assert not shown.in_canvas_space() and shown.view == name and shown.canvas.mode == "list"
    shown.canvas.set_mode("space")
    shown.toggle_live()  # l: from Space to Live, not to the view before it
    assert shown.view == "live" and shown.canvas.mode == "list"
    shown.toggle_live()
    assert shown.view == "board"


def test_space_counts_every_session_after_live_which_counts_the_open_ones(qapp, window):
    shown = window()
    read(qapp, shown)
    shown.apply_workspace("canvas", save=False)
    shown.canvas.set_mode("space")
    top = shown.canvas.top_hud
    every, before = shown.shown(), top.counts
    running = [s for s in every if s.exit is sessions.Exit.RUNNING]
    assert before[2] == top.left.says("limit") > 0 and before[3] == len(every) > len(running)
    top.click("live")
    assert len(shown.shown()) == len(running) == top.counts[3] and shown.view == "live"
    top.click("space")
    assert top.counts == before and len(shown.shown()) == len(every)
    shown.refilter()  # and as the next reading has it
    assert top.counts == before
    top.click("live")  # again, with the open ones alone
    assert top.counts[3] == len(running) and set(shown.last_hour.keys) <= {s.session_id for s in running}



def test_bit_says_at_the_start_that_an_installed_cli_is_off_but_never_over_the_demo(qapp, window, monkeypatch):
    from tabmancer import clis

    asked = []
    monkeypatch.setattr(clis, "off_words", lambda: asked.append(1) or "Codex is installed but off here")
    for demo_on, times in ((False, 1), (True, 0)):
        asked.clear()
        shown = window()
        shown.demo, shown.engine.state.acts = demo_on, True
        said = []
        monkeypatch.setattr(shown.front, "put", lambda bit, kind="", said=said: said.append(bit.words))
        read(qapp, shown)
        assert len(asked) == times and ("Codex is installed but off here" in said) == bool(times)


@pytest.mark.parametrize("mode", ["session", "team"])
def test_what_was_typed_is_there_again_when_nothing_started(window, qapp, monkeypatch, tmp_path, mode):
    def busy(*_a, **_k):
        raise Busy("another tabmancer process is changing teams.json")

    monkeypatch.setattr(teams, "make", busy)
    monkeypatch.setattr(actions, "open_launches", lambda *_a: actions.Opened([], [], [], "Windows Terminal would not start"))
    shown = window()
    read(qapp, shown)
    shown.drafts.words[mode] = "A long wish, typed by hand"
    shown._open_unified(mode, set(), initial_folder=str(tmp_path))
    asked = shown.findChild(UnifiedNewDialog)
    asked.team_name.setText("tills")
    asked.submit(force=True)
    assert asked.answered and shown.drafts.words == {mode: "A long wish, typed by hand"}


def test_a_limit_cut_before_its_time_ends_without_a_dot(qapp):
    line = main.LimitsLine()
    parts = [("week ", "muted"), (" 61%", "bold low"), (" · 2d", "muted")]
    line.say(parts)
    line.show()
    whole = line.sizeHint()
    seen = []
    for width in range(whole.width(), 0, -1):
        line.resize(width, whole.height())
        seen.append(re.sub("<[^>]*>", "", QLabel.text(line)))
        assert line.sizeHint() == whole and line.text() == main.parts_html(parts)  # its room and its words stay
    assert seen[0] == "week  61% · 2d" and set(seen) == {seen[0], "week  61%"}
    line.resize(whole)
    assert QLabel.text(line) == main.parts_html(parts)
    line.say([])
    assert not line.text()
