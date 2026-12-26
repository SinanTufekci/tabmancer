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

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_clis import event, meta, rollout
from test_desktop_front import read
from test_desktop_handover import until

from tabmancer import claudeupdate, clis, demo, launch, shutdowns
from tabmancer.config import NOT_SAVED, config_dir
from tabmancer.desktop import frame, look
from tabmancer.desktop.clisettings import DEEPER, ROOM, CliSettingsDialog, Row

look.fonts_for_offscreen()
TICK = QPoint(20, 14)  # in a row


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
        QTest.keyClick(asked.focusWidget() or asked, key)
        qapp.processEvents()


def squeezed(qapp, dialog) -> None:
    """The dialog at its smallest: the room its rows get then is all they are sure of (at 200% a dialog
    opened at its minimum and its rows' second lines were cut). For the windows still made of Row (limit, workspaces)."""
    dialog.resize(1, 1)
    qapp.processEvents()


def whole(row: Row, lines: int = 0) -> bool:
    """Its words not cut: as high inside its margins as its lines ask (given, else its line breaks'; a style
    sheet's padding is not counted in a label's size, so a row padded by one was cut at its foot)."""
    lines = lines or row.text().count("<br>") + 1
    room = row.contentsMargins() == ROOM  # its own margins round its words, no style sheet's padding
    return row.isVisible() and room and row.contentsRect().height() >= lines * row.fontMetrics().lineSpacing()


def lit(asked: CliSettingsDialog) -> str:
    """The row the keys are on."""
    return (asked.more if asked.more.hasFocus() else asked.rows).line().key


def ticks(asked: CliSettingsDialog) -> list[str]:
    return [line.key for line in asked.rows.lines() if line.on]


def click(qapp, asked: CliSettingsDialog, name: str) -> None:
    """On its tick."""
    at = next(i for i, line in enumerate(asked.rows.lines()) if line.key == name)
    spot = asked.rows.visualRect(asked.rows.model().index(at, 0))
    QTest.mouseClick(asked.rows.viewport(), Qt.MouseButton.LeftButton, pos=spot.topLeft() + TICK)
    qapp.processEvents()


def test_comma_shows_each_cli_as_the_terminals_dialog_words_it(qapp, window):
    shown = window()
    read(qapp, shown)
    asked = press_comma(qapp, shown)
    assert asked.title.text() == clis.SETTINGS_TITLE and asked.about.text() == clis.SETTINGS_ABOUT
    for line, (name, cli) in zip(asked.rows.lines(), clis.CLIS.items(), strict=True):
        words = " ".join(part for part, _ in clis.option_parts(name, False)).replace("[ ]", "")
        assert (line.key, line.cells[0].words, line.sub) == (name, cli.label, cli.reads)
        assert line.cells[2].words in words
    assert ticks(asked) == ["claude"] and lit(asked) == "claude" and asked.isModal()
    assert asked.main.value == "claude" and clis.MAIN_COST["claude"] in asked.cost.about.text()
    assert "Codex can't be the main one" in asked.cost.about.text()
    assert asked.now.text() == "Lists sessions from Claude Code." and not asked.for_agy.isVisible()
    press(qapp, asked, Qt.Key.Key_Space)
    assert ticks(asked) == [] and asked.now.text() == "One has to stay: with none ticked, Claude Code stays on."
    press(qapp, asked, Qt.Key.Key_Escape)


def test_space_m_and_esc_change_nothing_saved(qapp, window):
    shown = window()
    read(qapp, shown)
    asked = press_comma(qapp, shown)
    press(qapp, asked, Qt.Key.Key_Down)
    assert lit(asked) == "codex"
    press(qapp, asked, Qt.Key.Key_Space)  # Codex on
    assert ticks(asked) == ["claude", "codex"] and asked.now.text() == "Lists sessions from Claude Code and Codex."
    QTest.keyClick(asked.rows, Qt.Key.Key_M, Qt.KeyboardModifier.ShiftModifier)  # M is not m
    assert asked.main.value == "claude"
    press(qapp, asked, Qt.Key.Key_M)  # agy main, and on
    assert asked.main.value == "agy" and clis.MAIN_COST["agy"] in asked.cost.about.text()
    assert ticks(asked) == ["claude", "codex", "agy"] and asked.for_agy.isVisible()
    press(qapp, asked, Qt.Key.Key_Up, Qt.Key.Key_Up)  # round to the last
    assert lit(asked) == DEEPER
    press(qapp, asked, Qt.Key.Key_Up)
    assert lit(asked) == "agy"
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
    QTest.keyClick(asked.rows, Qt.Key.Key_Return)
    asked.save()  # once is enough
    qapp.processEvents()
    assert shown_dialogs(shown) == [] and clis.enabled() == ["claude", "codex"] and len(saved) == 1
    assert shown.bit_line.text() == "Listing sessions from Claude Code, Codex."
    until(qapp, lambda: "codex-1" in shown.snap.sessions)  # read again by the window itself: no poll asked here
    assert shown.snap.sessions["codex-1"].cli == "codex" and shown.board.reveal("codex-1")
    asked = press_comma(qapp, shown)
    click(qapp, asked, "codex")  # off again
    assert lit(asked) == "codex" and ticks(asked) == ["claude"]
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
    assert asked.main.value == "claude"  # as config.json reads now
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
    click(qapp, asked, "codex")
    asked.cancel_btn.click()
    qapp.processEvents()
    assert shown_dialogs(shown) == [] and clis.enabled() == ["claude"]

    asked = press_comma(qapp, shown)
    click(qapp, asked, "codex")
    asked.save_btn.click()
    qapp.processEvents()
    assert shown_dialogs(shown) == [] and clis.enabled() == ["claude", "codex"]
    until(qapp, lambda: "codex-1" in shown.snap.sessions)


def test_the_deeper_look_into_antigravity_is_saved_with_the_rest(qapp, window):
    shown = window()
    read(qapp, shown)
    asked = press_comma(qapp, shown)
    press(qapp, asked, Qt.Key.Key_Up, Qt.Key.Key_Space, Qt.Key.Key_Down, Qt.Key.Key_Space)
    assert asked.deeper and not clis.agy_experimental()  # not till Enter
    press(qapp, asked, Qt.Key.Key_Return)
    assert clis.agy_experimental() and clis.enabled() == ["claude", "agy"]
    asked = press_comma(qapp, shown)
    assert asked.more.lines()[0].on
    press(qapp, asked, Qt.Key.Key_Escape)


def test_a_main_one_picked_by_a_click_is_listed_too(qapp, window):
    shown = window()
    read(qapp, shown)
    asked = press_comma(qapp, shown)
    spot = next(r for key, _, r in asked.main.places() if key == "agy")
    QTest.mouseClick(asked.main, Qt.MouseButton.LeftButton, pos=spot.center().toPoint())
    assert asked.picked.main == "agy" and ticks(asked) == ["claude", "agy"]
    press(qapp, asked, Qt.Key.Key_Escape)
