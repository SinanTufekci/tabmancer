"""w and o, in the window (desktop/workspacelist.py, main.py): w saves the ticked sessions' folders as a
workspace, its name asked for; o lists the workspaces saved, Enter opens one's folders in new tabs (on a
thread), d twice deletes one. In workspacewords.py's words, the terminal dashboard's. Offscreen over the made-up
world of `tabmancer --demo`, with made-up folders. Skipped without the desktop extra
(pip install "tabmancer[desktop]")."""

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_desktop_front import read
from test_desktop_handover import until

from tabmancer import claudeupdate, config, demo, launch, shutdowns, workspaces, workspacewords
from tabmancer.config import config_dir
from tabmancer.desktop import frame, look
from tabmancer.desktop.house import Act
from tabmancer.desktop.naming import NameDialog, WorkspaceDialog
from tabmancer.desktop.workspacelist import WorkspacesDialog
from tabmancer.launch import Mode
from tabmancer.workspaces import Entry, Workspace


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def world(tmp_path, monkeypatch) -> list:
    """The demo's made-up world; the tabs it would open are kept here (the list), none opens."""
    for name in frame.DEMO_ENV:  # demo.prepare points these at its own home
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    for module, name, value in demo.stand_ins(tmp_path, live, print):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(shutdowns, "open_at_shutdown", lambda listed, times: set())
    monkeypatch.setattr(claudeupdate, "due", lambda today=None: False)
    opened: list = []
    monkeypatch.setattr(launch, "open_tabs", lambda launches, *rest: opened.extend(launches) or [])
    return opened


@pytest.fixture
def window(qapp, world):
    from tabmancer.desktop import main

    made = []

    def make():
        shown = main.MainWindow(start=False)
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


def shown_of(shown, kind):
    return [d for d in shown.findChildren(kind) if d.isVisible()]


def press(qapp, asked, *keys: Qt.Key) -> None:
    """Keys as they come to an open window: to what has its focus."""
    for key in keys:
        QTest.keyClick(asked.focusWidget() or asked, key)
        qapp.processEvents()


def said(shown) -> str:
    return shown.bit_line.text()


def names(asked: WorkspacesDialog) -> list[str]:
    return [line.key for line in asked.rows.lines()]


def saved_two(tmp_path) -> tuple[Workspace, Workspace]:
    pcb, web = tmp_path / "made-up pcb", tmp_path / "made-up web"
    pcb.mkdir()
    web.mkdir()
    one, two = Workspace("PCB work", [Entry(str(pcb))]), Workspace("Web", [Entry(str(web), workspaces.NEW)])
    assert workspaces.keep(one) and workspaces.keep(two)
    return one, two


def test_w_with_nothing_ticked_says_to_tick_first(qapp, window):
    shown = window()
    shown.selected = set()
    shown.actions_by_key["w"].trigger()
    qapp.processEvents()
    assert said(shown) == workspacewords.tick_first_note().words and look.AMBER in shown.bit_line.styleSheet()
    assert not shown_of(shown, NameDialog)


def test_w_saves_the_ticked_sessions_folders_as_m_set_them_under_the_name_given(qapp, window):
    shown = window()
    first, second = [s for s in shown.snap.sessions.values() if s.cwd][:2]
    shown.selected = {first.session_id, second.session_id}
    shown.opener.modes[second.session_id] = Mode.NEW  # m on its row: a fresh session there
    shown.actions_by_key["w"].trigger()
    (asked,) = shown_of(shown, NameDialog)
    assert asked.windowTitle() == workspacewords.name_heading(2) and asked.now.text() == "Still needed: a name."
    ticked = [s for s in shown.snap.sessions.values() if s.session_id in shown.selected]
    assert [tuple(cell.words for cell in line.cells) for line in asked.rows.lines()] == [
        (s.project, "a new session" if s is second else "goes on where it was") for s in ticked]
    assert asked.line.placeholderText() == workspacewords.PLACEHOLDER
    assert [(made.text(), made.key) for made in asked.findChildren(Act)] == [("Cancel", "Esc"), ("Save", "Enter")]
    QTest.keyClicks(asked.line, "Made-up work")
    assert asked.now.text() == "o opens Made-up work from now on: 2 tabs."
    QTest.keyClick(asked.line, Qt.Key.Key_Return)
    qapp.processEvents()
    kept = workspaces.load()["Made-up work"]
    listed = [s for s in shown.snap.sessions.values() if s.session_id in (first.session_id, second.session_id)]
    assert kept.entries == [Entry(s.cwd, workspaces.NEW if s is second else workspaces.CONTINUE) for s in listed]
    assert said(shown) == workspacewords.saved_note(kept).words and not shown.workspace_from


def test_w_says_when_a_name_takes_another_workspaces_place_and_what_a_name_cannot_hold(qapp, window, tmp_path):
    shown = window()
    one, _ = saved_two(tmp_path)
    picked = next(s for s in shown.snap.sessions.values() if s.cwd)
    shown.selected = {picked.session_id}
    shown.actions_by_key["w"].trigger()
    (asked,) = shown_of(shown, WorkspaceDialog)
    asked.line.setText(one.name)
    opens = f"{len(one.entries)} tab{'s' * (len(one.entries) != 1)}"
    assert asked.go.text() == "Replace" and look.AMBER in asked.now.styleSheet()
    assert asked.now.text() == f"Takes the place of the {one.name} you have, which opens {opens}."
    asked.line.setText("api: the rest?")
    assert asked.go.text() == "Save" and asked.now.text() == "o opens api- the rest- from now on: 1 tab."
    assert asked.field.about.text() == "Saved as api- the rest-: a few signs cannot be in a name."
    asked.line.setText(" . ")  # nothing of it can be a name
    assert not asked.go.isEnabled() and asked.now.text() == "Still needed: a name."
    before = workspaces.load()
    QTest.keyClick(asked.line, Qt.Key.Key_Return)
    assert asked.isVisible()
    asked.reject()
    assert workspaces.load() == before


def test_w_not_kept_is_said_in_red_and_an_unreadable_workspaces_json_left_as_it_is(qapp, window):
    shown = window()
    path = config_dir() / workspaces.FILE
    path.write_text('{"workspaces": [', encoding="utf-8")
    picked = next(s for s in shown.snap.sessions.values() if s.cwd)
    shown.selected = {picked.session_id}
    shown.actions_by_key["w"].trigger()
    (asked,) = shown_of(shown, NameDialog)
    assert asked.windowTitle() == workspacewords.name_heading(1)
    asked.line.setText("Made-up work")
    QTest.keyClick(asked.line, Qt.Key.Key_Return)
    qapp.processEvents()
    assert said(shown) == workspacewords.not_kept_note("Made-up work").words
    assert look.RED in shown.bit_line.styleSheet() and path.read_text(encoding="utf-8") == '{"workspaces": ['


def test_o_with_none_saved_says_so(qapp, window):
    shown = window()
    shown.actions_by_key["o"].trigger()
    qapp.processEvents()
    assert said(shown) == workspacewords.none_yet_note().words and not shown_of(shown, WorkspacesDialog)


def test_o_lists_them_and_d_twice_deletes_the_picked_one(qapp, window, tmp_path):
    shown = window()
    one, two = saved_two(tmp_path)
    shown.actions_by_key["o"].trigger()
    (asked,) = shown_of(shown, WorkspacesDialog)
    assert asked.windowTitle() == workspacewords.TITLE and names(asked) == ["PCB work", "Web"]
    assert [[cell if isinstance(cell, str) else cell.words for cell in line.cells] for line in asked.rows.lines()] == [
        ["PCB work", "made-up pcb", "", "1"], ["Web", "made-up web (new)", "", "1"]]
    assert asked.name() == "PCB work" and asked.open_btn.text() == "Open PCB work"
    assert asked.now.text() == "Opens 1 tab, going on where it was."
    press(qapp, asked, Qt.Key.Key_Down)
    assert asked.name() == "Web" and asked.now.text() == "Opens 1 tab, a new session."
    press(qapp, asked, Qt.Key.Key_Down)  # round the list
    assert asked.name() == "PCB work"
    press(qapp, asked, Qt.Key.Key_D)  # once: it asks whether really, and forgets it on another row
    assert asked.delete_btn.text() == "Really delete PCB work?" and asked.now.text() == workspacewords.delete_again_words()
    press(qapp, asked, Qt.Key.Key_Down)
    assert asked.delete_btn.text() == "Delete" and asked.now.text() == "Opens 1 tab, a new session."
    press(qapp, asked, Qt.Key.Key_D)
    assert workspaces.load() == {"PCB work": one, "Web": two}
    asked.twice.clock.timeout.emit()  # its seconds over: the next d is a first one again
    press(qapp, asked, Qt.Key.Key_D)
    assert workspaces.load() == {"PCB work": one, "Web": two}
    press(qapp, asked, Qt.Key.Key_D)
    assert workspaces.load() == {"PCB work": one} and said(shown) == workspacewords.deleted_note("Web").words
    assert names(asked) == ["PCB work"] and asked.name() == "PCB work"
    press(qapp, asked, Qt.Key.Key_Delete, Qt.Key.Key_Delete)  # the last one gone: closed
    assert workspaces.load() == {} and not asked.isVisible()


def test_d_held_down_deletes_nothing(qapp, window, tmp_path):
    """A held key comes again by itself: the first asked and the next, a moment later, did it (26 Dec)."""
    shown = window()
    one, two = saved_two(tmp_path)
    shown.actions_by_key["o"].trigger()
    (asked,) = shown_of(shown, WorkspacesDialog)
    press(qapp, asked, Qt.Key.Key_D)
    for _ in range(5):
        QApplication.sendEvent(asked.rows, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_D, Qt.KeyboardModifier.NoModifier, "d", True))
    assert workspaces.load() == {"PCB work": one, "Web": two} and asked.twice.armed
    press(qapp, asked, Qt.Key.Key_D)  # let go, and pressed again
    assert workspaces.load() == {"Web": two}


def test_what_opening_one_does_is_said_before_it_is_opened():
    def of(*modes: str) -> str:
        return workspacewords.opens_words(Workspace("W", [Entry(f"C:/work/f{at}", mode) for at, mode in enumerate(modes)]))

    kept, new = workspaces.CONTINUE, workspaces.NEW
    assert of(kept, kept, new) == "Opens 3 tabs: 2 go on where they were, 1 starts new."
    assert of(kept, new, new) == "Opens 3 tabs: 1 goes on where it was, 2 start new."
    assert of(kept, kept) == "Opens 2 tabs, each going on where it was." and of(new, new) == "Opens 2 tabs, each a new session."


def test_d_while_another_tabmancer_changes_workspaces_json_is_said_and_the_row_kept(qapp, window, tmp_path):
    shown = window()
    one, two = saved_two(tmp_path)
    shown.actions_by_key["o"].trigger()
    (asked,) = shown_of(shown, WorkspacesDialog)
    path = config_dir() / workspaces.FILE
    before = path.read_text(encoding="utf-8")
    with config.locked(workspaces.FILE):
        press(qapp, asked, Qt.Key.Key_D, Qt.Key.Key_D)
    assert said(shown) == workspacewords.not_kept_note("PCB work", deleting=True).words
    assert look.RED in shown.bit_line.styleSheet() and len(asked.rows.lines()) == 2 and path.read_text(encoding="utf-8") == before
    press(qapp, asked, Qt.Key.Key_Escape)
    assert not asked.isVisible() and workspaces.load() == {"PCB work": one, "Web": two}


def test_enter_opens_the_picked_workspaces_folders_in_new_tabs_once(qapp, window, world, tmp_path):
    shown = window()
    _, two = saved_two(tmp_path)
    shown.actions_by_key["o"].trigger()
    (asked,) = shown_of(shown, WorkspacesDialog)
    press(qapp, asked, Qt.Key.Key_Down, Qt.Key.Key_Return, Qt.Key.Key_Return)
    until(qapp, lambda: world)
    shown.opener.settle()
    qapp.processEvents()
    # Web: a fresh session in its folder (its row was set to new), and nothing else.
    assert [(tab.cwd, tab.mode) for tab in world] == [(two.entries[0].cwd, Mode.NEW)] and not asked.isVisible()
    kept = workspaces.load()
    assert workspacewords.opened_words(kept["Web"]) == "just now" and workspacewords.opened_words(kept["PCB work"]) == ""


def test_a_workspace_with_nothing_to_open_says_why_folder_by_folder(qapp, window, world, tmp_path):
    shown = window()
    gone = tmp_path / "made-up gone"
    assert workspaces.keep(Workspace("Gone", [Entry(str(gone))]))
    shown.actions_by_key["o"].trigger()
    (asked,) = shown_of(shown, WorkspacesDialog)
    place = asked.rows.visualRect(asked.rows.currentIndex()).center()
    QTest.mouseDClick(asked.rows.viewport(), Qt.MouseButton.LeftButton, pos=place)  # a double click opens it too
    until(qapp, lambda: "folder not found" in said(shown))
    assert said(shown) == f"made-up gone: folder not found ({gone})" and look.AMBER in shown.bit_line.styleSheet()
    assert not world
