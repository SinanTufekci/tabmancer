""", in the window (desktop/clisettings.py): which CLIs are listed and the main one, picked as the terminal
dashboard's , dialog picks them, in clis.py's words; nothing saved till Enter; once other CLIs are listed,
the window lists its sessions again with them (a made-up Codex session joins the list, and goes when Codex
is turned off). Offscreen over the made-up world of `tabmancer --demo`. Skipped without the desktop extra
(pip install "tabmancer[desktop]")."""

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_clis import event, meta, rollout
from test_desktop_front import read
from test_desktop_handover import until

from tabmancer import claudeupdate, clis, demo, launch, shutdowns
from tabmancer.config import NOT_SAVED, config_dir
from tabmancer.desktop import frame, look
from tabmancer.desktop.clisettings import ROOM, CliSettingsDialog, Row, option_html, parts_html
from tabmancer.desktop.formparts import keys_html

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def world(tmp_path, monkeypatch) -> Path:
    """The demo's made-up world, with a made-up Codex session in its Codex folder (listed once Codex is on)."""
    for name in frame.DEMO_ENV:  # demo.prepare points these at its own home
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    for module, name, value in demo.stand_ins(tmp_path, live, print):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(shutdowns, "open_at_shutdown", lambda listed, times: set())
    monkeypatch.setattr(launch, "open_tabs", lambda launches, *rest: [])
    monkeypatch.setattr(claudeupdate, "due", lambda today=None: False)
    rollout(Path(os.environ["CODEX_HOME"]), [meta("codex-1"), event("user_message", message="Port the parser"),
                                             event("task_complete")], sid="codex-1")
    return tmp_path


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
        return shown

    yield make
    for shown in made:
        shown.settle()
        shown.close()
        shown.deleteLater()
    qapp.processEvents()


def shown_dialogs(shown) -> list[CliSettingsDialog]:
    return [d for d in shown.findChildren(CliSettingsDialog) if d.isVisible()]


def press_comma(qapp, shown) -> CliSettingsDialog:
    shown.actions_by_key[","].trigger()
    qapp.processEvents()
    (asked,) = shown_dialogs(shown)
    return asked


def press(qapp, asked: CliSettingsDialog, *keys: Qt.Key) -> None:
    for key in keys:
        QTest.keyClick(asked, key)
        qapp.processEvents()


def lit(asked: CliSettingsDialog) -> list[int]:
    return [at for at, row in enumerate(asked.rows) if asked.accent in row.styleSheet()]


def test_comma_shows_each_cli_as_the_terminals_dialog_words_it(qapp, window):
    shown = window()
    read(qapp, shown)
    asked = press_comma(qapp, shown)
    texts = [widget.text() for widget in asked.findChildren(type(asked.main))]
    assert look.span(clis.SETTINGS_TITLE, f"bold {look.TEXT}") in texts
    assert look.span(clis.SETTINGS_ABOUT, look.MUTED) in texts
    assert [row.text() for row in asked.rows] == [option_html(clis.option_parts(name, name == "claude"))
                                                   for name in clis.CLIS]
    assert lit(asked) == [0]
    assert asked.main.text() == parts_html(clis.main_parts("claude"))
    assert asked.keys.text() == keys_html(clis.SETTINGS_KEYS) and asked.isModal()


def squeezed(qapp, dialog) -> None:
    """The dialog at its smallest: the room its rows get then is all they are sure of (at 200% a dialog
    opened at its minimum and its rows' second lines were cut)."""
    dialog.resize(1, 1)
    qapp.processEvents()


def whole(row: Row, lines: int = 0) -> bool:
    """Its words not cut: as high inside its margins as its lines ask (given, else its line breaks'; a style
    sheet's padding is not counted in a label's size, so a row padded by one was cut at its foot)."""
    lines = lines or row.text().count("<br>") + 1
    room = row.contentsMargins() == ROOM  # its own margins round its words, no style sheet's padding
    return row.isVisible() and room and row.contentsRect().height() >= lines * row.fontMetrics().lineSpacing()


def columns(row: Row) -> tuple[float, float, float]:
    """Where its name, 'installed' and what it reads start, laid out as the row lays them out."""
    from PySide6.QtGui import QTextDocument

    doc = QTextDocument()
    doc.setDefaultFont(row.font())
    doc.setHtml(row.text())
    doc.setTextWidth(row.contentsRect().width())
    plain = doc.toPlainText()
    layout = doc.documentLayout()

    def x(words: str) -> float:
        cursor = doc.find(words)
        assert not cursor.isNull(), (words, plain)
        block = cursor.block()
        line = block.layout().lineForTextPosition(cursor.selectionStart() - block.position())
        return layout.blockBoundingRect(block).x() + line.cursorToX(cursor.selectionStart() - block.position())[0]

    name, found, reads = (words for words, _ in clis.option_parts(row_name(row), True)[1:])
    return x(name.strip()), x(found.strip()), x(reads.strip().split(",")[0].split(":")[0])


def row_name(row: Row) -> str:
    return list(clis.CLIS)[row.at]


def test_each_cli_in_columns_its_second_line_whole_at_the_dialogs_width(qapp, window):
    shown = window()
    read(qapp, shown)
    asked = press_comma(qapp, shown)
    squeezed(qapp, asked)
    assert all(whole(row, 2) for row in asked.rows)  # what it reads under its name, not cut off
    assert asked.height() == asked.layout().totalHeightForWidth(asked.width())  # as high as they ask, no more
    assert ROOM.top() == 5  # room round its words
    assert all(row.hasHeightForWidth() for row in asked.rows)  # its columns laid out at its own width
    assert all(row.height() >= row.heightForWidth(row.width()) for row in asked.rows)
    names, founds, reads = zip(*(columns(row) for row in asked.rows), strict=True)
    assert len(set(names)) == 1 and len(set(founds)) == 1 and set(reads) == set(names)  # lined up
    assert founds[0] > names[0] + max(row.fontMetrics().horizontalAdvance(name) for row, name in
                                      ((r, clis.option_parts(row_name(r), True)[1][0].strip()) for r in asked.rows))
    assert look.mono_family() in option_html(clis.option_parts("claude", True)).split("</td>")[0]  # [x] in mono
    press(qapp, asked, Qt.Key.Key_Escape)


def test_space_m_and_esc_change_nothing_saved(qapp, window):
    shown = window()
    read(qapp, shown)
    asked = press_comma(qapp, shown)
    press(qapp, asked, Qt.Key.Key_Down)
    assert lit(asked) == [1]
    press(qapp, asked, Qt.Key.Key_Space)  # Codex on
    assert asked.rows[1].text() == option_html(clis.option_parts("codex", True))
    QTest.keyClick(asked, Qt.Key.Key_M, Qt.KeyboardModifier.ShiftModifier)  # M is not m
    assert asked.main.text() == parts_html(clis.main_parts("claude"))
    press(qapp, asked, Qt.Key.Key_M)  # agy main, and on
    assert asked.main.text() == parts_html(clis.main_parts("agy"))
    assert asked.rows[2].text() == option_html(clis.option_parts("agy", True))
    press(qapp, asked, Qt.Key.Key_Up, Qt.Key.Key_Up)  # round to the last
    assert lit(asked) == [2]
    press(qapp, asked, Qt.Key.Key_Escape)
    assert shown_dialogs(shown) == [] and clis.enabled() == ["claude"] and clis.main_cli() == "claude"
    assert "Listing" not in shown.bit_line.text()


def test_enter_saves_and_the_list_is_read_again_with_the_clis_listed_now(qapp, window):
    shown = window()
    read(qapp, shown)
    assert "codex-1" not in shown.snap.sessions
    asked = press_comma(qapp, shown)
    saved: list = []
    asked.saved.connect(saved.append)
    press(qapp, asked, Qt.Key.Key_Down, Qt.Key.Key_Space)
    QTest.keyClick(asked, Qt.Key.Key_Return)
    QTest.keyClick(asked, Qt.Key.Key_Return)  # once is enough
    qapp.processEvents()
    assert shown_dialogs(shown) == [] and clis.enabled() == ["claude", "codex"] and len(saved) == 1
    assert shown.bit_line.text() == "Listing sessions from Claude Code, Codex."
    until(qapp, lambda: "codex-1" in shown.snap.sessions)  # read again by the window itself: no poll asked here
    assert shown.snap.sessions["codex-1"].cli == "codex" and shown.board.reveal("codex-1")
    asked = press_comma(qapp, shown)
    asked.rows[1].clicked.emit(1)  # a click: Codex off again
    assert lit(asked) == [1] and asked.rows[1].text() == option_html(clis.option_parts("codex", False))
    press(qapp, asked, Qt.Key.Key_Return)
    read(qapp, shown)
    assert clis.enabled() == ["claude"] and "codex-1" not in shown.snap.sessions


def test_m_saves_agy_as_the_main_cli_and_a_config_json_it_cannot_read_is_said_and_left(qapp, window):
    shown = window()
    read(qapp, shown)
    asked = press_comma(qapp, shown)
    press(qapp, asked, Qt.Key.Key_M, Qt.Key.Key_Return)
    assert clis.main_cli() == "agy" and clis.enabled() == ["claude", "agy"]
    assert shown.bit_line.text() == "Listing sessions from Claude Code, Antigravity."
    read(qapp, shown)
    held = config_dir() / "config.json"
    held.write_text("{cut short", encoding="utf-8")
    polls = shown.store.polls
    asked = press_comma(qapp, shown)
    assert asked.main.text() == parts_html(clis.main_parts("claude"))  # as config.json reads now
    press(qapp, asked, Qt.Key.Key_Down, Qt.Key.Key_Space, Qt.Key.Key_Return)
    assert shown.bit_line.text() == NOT_SAVED and look.AMBER in shown.bit_line.styleSheet()
    assert held.read_text(encoding="utf-8") == "{cut short" and not shown.store.relisting
    shown.settle()
    assert shown.store.polls == polls  # nothing listed otherwise: not read again


def test_save_and_cancel_buttons_work_without_stealing_focus(qapp, window):
    shown = window()
    read(qapp, shown)
    asked = press_comma(qapp, shown)
    assert asked.save_btn.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert asked.cancel_btn.focusPolicy() == Qt.FocusPolicy.NoFocus
    asked.rows[1].clicked.emit(1)  # toggle Codex on
    asked.cancel_btn.click()
    qapp.processEvents()
    assert shown_dialogs(shown) == [] and clis.enabled() == ["claude"]

    asked = press_comma(qapp, shown)
    asked.rows[1].clicked.emit(1)
    asked.save_btn.click()
    qapp.processEvents()
    assert shown_dialogs(shown) == [] and clis.enabled() == ["claude", "codex"]
    until(qapp, lambda: "codex-1" in shown.snap.sessions)
