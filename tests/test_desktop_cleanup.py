"""`tabmancer cleanup` in the window (desktop/cleanup.py): the sessions on disk measured off the window's
thread, ticked with Space, o and a as the terminal's screen picks them, Enter asking first, Enter again moving
them on a thread, what it came to said. Made-up sessions in a made-up Claude folder;
diskclean._trash_one faked: nothing reaches the Recycle Bin. Offscreen. Skipped without the desktop extra."""

import importlib
import json
import os
import threading
import time

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import cleanupwords, diskclean
from tabmancer.desktop import cleanup, look
from tabmancer.desktop.cleanup import CleanupDialog

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A made-up Claude folder (as test_cleanup's, without the terminal's screen): add(sid) writes a session,
    days_old back, with file snapshots of history_bytes."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    project = tmp_path / "projects" / "-work-demo"
    project.mkdir(parents=True)

    def add(sid, days_old=0, history_bytes=0):
        records = [{"type": "user", "cwd": "/work/demo", "entrypoint": "cli", "message": {"content": sid}},
                   {"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}],
                                                     "stop_reason": "end_turn"}}]
        path = project / f"{sid}.jsonl"
        path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
        if history_bytes:
            (tmp_path / "file-history" / sid).mkdir(parents=True)
            (tmp_path / "file-history" / sid / "snap").write_bytes(b"x" * history_bytes)
        stamp = time.time() - days_old * 86400
        os.utime(path, (stamp, stamp))

    return tmp_path, add


@pytest.fixture
def trashed(monkeypatch):
    moved: list[str] = []
    monkeypatch.setattr(diskclean, "_trash_one", lambda path: moved.append(path.name))
    return moved


def settled(qapp, dialog: CleanupDialog) -> None:
    dialog.disk.settle(5)
    for _ in range(20):
        qapp.processEvents()


def opened(qapp) -> CleanupDialog:
    dialog = CleanupDialog(None, "#d97757")
    settled(qapp, dialog)
    return dialog


def press(qapp, dialog: CleanupDialog, *keys) -> None:
    for key in keys:
        if isinstance(key, str):
            QTest.keyClicks(dialog.rows, key)
        else:
            QTest.keyClick(dialog.rows, key)
        settled(qapp, dialog)


def marks(dialog: CleanupDialog) -> list[bool]:
    return [line.on for line in dialog.rows.lines()]


def order(dialog: CleanupDialog) -> list[str]:
    return [line.key for line in dialog.rows.lines()]


def test_it_lists_them_biggest_first_with_the_line_and_the_detail(qapp, home, trashed):
    _, add = home
    add("small")
    add("big", history_bytes=500)
    dialog = opened(qapp)
    assert order(dialog) == ["big", "small"] and dialog.now.text() == "Nothing ticked yet." and not dialog.go.isEnabled()
    assert dialog.sum.text().startswith("2 use ") and "by itself" in dialog.sum.text()
    assert "On disk:" in dialog.detail.text() and "file-history" in dialog.detail.toolTip()
    assert "Began with: big" in dialog.detail.text() and "last active" in dialog.detail.text()
    assert dialog.windowTitle() == "Free disk space" and dialog.disk.workers[0].name == "tabmancer-cleanup"
    dialog.close()


def test_space_o_and_a_pick_as_the_terminal_does(qapp, home, trashed):
    _, add = home
    add("old", days_old=20, history_bytes=100)
    add("new")
    dialog = opened(qapp)
    press(qapp, dialog, "o")
    assert dialog.selected == {"old"} and marks(dialog) == [True, False]
    press(qapp, dialog, "a")
    assert dialog.selected == {"old", "new"}
    press(qapp, dialog, "a")
    assert dialog.selected == set()
    press(qapp, dialog, Qt.Key.Key_Space)  # the first row, then on to the next
    assert dialog.selected == {"old"} and dialog.rows.currentIndex().row() == 1
    assert dialog.now.text().startswith("Moves 1 session, ") and dialog.go.text() == "Move 1 to the bin" and trashed == []
    dialog.close()


def test_enter_asks_first_and_esc_or_another_tick_moves_nothing(qapp, home, trashed):
    _, add = home
    add("old", days_old=20)
    dialog = opened(qapp)
    dialog.show()
    press(qapp, dialog, Qt.Key.Key_Return)
    assert dialog.now.text() == "Nothing ticked yet." and not dialog.asks.armed
    press(qapp, dialog, "o", Qt.Key.Key_Return)
    assert dialog.go.text() == "Really move 1?" and dialog.now.text() == cleanup.LOSES and dialog.asks.armed
    press(qapp, dialog, Qt.Key.Key_Escape)
    assert not dialog.asks.armed and trashed == [] and dialog.selected == {"old"} and dialog.isVisible()  # not asked, kept
    press(qapp, dialog, Qt.Key.Key_Return, "a")  # other ticks: the question is not of these
    assert not dialog.asks.armed and trashed == [] and dialog.go.text() == "Move to the bin"
    press(qapp, dialog, "o", Qt.Key.Key_Return)
    held = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier, "", True)
    QApplication.sendEvent(dialog.rows, held)  # Enter held down repeats: still one press
    settled(qapp, dialog)
    assert dialog.asks.armed and trashed == []
    press(qapp, dialog, Qt.Key.Key_Escape, Qt.Key.Key_Escape)
    assert not dialog.isVisible() and trashed == []


def test_y_and_n_answer_too_while_it_asks_and_only_then(qapp, home, trashed):
    _, add = home
    add("old", days_old=20)
    dialog = opened(qapp)
    dialog.show()
    press(qapp, dialog, "o", "y", "n")
    assert not dialog.asks.armed and trashed == [] and dialog.selected == {"old"}
    press(qapp, dialog, Qt.Key.Key_Return, "n")
    assert not dialog.asks.armed and trashed == [] and dialog.selected == {"old"} and dialog.isVisible()
    press(qapp, dialog, Qt.Key.Key_Return, "y")
    settled(qapp, dialog)
    assert trashed == ["old.jsonl"]
    dialog.close()


def test_enter_again_moves_them_on_a_thread_and_says_what_it_came_to(qapp, home, trashed):
    _, add = home
    add("old", days_old=20, history_bytes=100)
    add("new")
    dialog = opened(qapp)
    changed: list = []
    dialog.changed.connect(lambda: changed.append(True))
    press(qapp, dialog, "o", Qt.Key.Key_Return, Qt.Key.Key_Return)
    assert sorted(trashed) == ["old", "old.jsonl"]
    assert order(dialog) == ["new"]
    assert dialog.selected == set() and changed == [True]
    assert dialog.now.text().startswith("Moved 1 session, ") and diskclean.BIN in dialog.now.text()
    dialog.close()


def test_a_problem_is_said_as_plain_words(qapp, home, monkeypatch):
    _, add = home
    add("old", days_old=20)

    def refuse(path):
        raise OSError("denied <b>[/b]</b>")

    monkeypatch.setattr(diskclean, "_trash_one", refuse)
    dialog = opened(qapp)
    press(qapp, dialog, "o", Qt.Key.Key_Return, Qt.Key.Key_Return)
    assert dialog.now.text().startswith("Nothing was moved.") and look.RED in dialog.now.styleSheet()
    assert "denied <b>[/b]</b>" in dialog.now.text() and dialog.now.textFormat() == Qt.TextFormat.PlainText  # never HTML
    assert dialog.selected == {"old"} and order(dialog) == ["old"]  # not moved: still there, still picked
    dialog.close()


def test_an_open_session_is_never_picked(qapp, home, trashed, monkeypatch):
    _, add = home
    add("busy", days_old=20)
    monkeypatch.setattr(diskclean, "live_sessions", lambda: {"busy": {"pid": 1}})
    monkeypatch.setattr(diskclean, "mark_live", lambda session, live: setattr(session, "exit", diskclean.Exit.RUNNING)
                        if live else None)
    dialog = opened(qapp)
    press(qapp, dialog, "o", "a", Qt.Key.Key_Space)
    assert dialog.selected == set() and [line.off for line in dialog.rows.lines()] == [True]
    assert cleanupwords.OPEN_NOW in dialog.detail.text()
    dialog.close()


def test_a_measure_that_fails_is_said_and_never_left_measuring(qapp, home, monkeypatch):
    """diskclean.collect raising (logged, said in red): no "Measuring…" left, nor "No sessions on disk", which
    the dialog does not know."""
    def broken():
        raise PermissionError("projects folder locked")

    monkeypatch.setattr(diskclean, "collect", broken)
    dialog = opened(qapp)
    assert not dialog.busy and "projects folder locked" in dialog.now.text()
    assert dialog.detail.text() == "" and cleanupwords.NONE_ON_DISK not in dialog.now.text() and not dialog.rows.lines()
    dialog.close()


def test_a_move_that_fails_is_said_and_the_list_still_works(qapp, home, monkeypatch):
    """diskclean.trash raising, not a problem it answers itself: said in red, the list drawn as it stands and its
    keys working again."""
    _, add = home
    add("old", days_old=20)
    dialog = opened(qapp)
    monkeypatch.setattr(diskclean, "trash", lambda items: 1 / 0)
    press(qapp, dialog, "o", Qt.Key.Key_Return, Qt.Key.Key_Return)
    assert not dialog.busy and "(trash): division by zero" in dialog.now.text()
    assert order(dialog) == ["old"] and "On disk:" in dialog.detail.text()
    press(qapp, dialog, "a")
    assert dialog.selected == set()  # the keys work again
    dialog.close()


def test_while_it_moves_it_says_so_and_shows_only_the_key_that_works(qapp, home, monkeypatch):
    _, add = home
    add("old", days_old=20)
    gate = threading.Event()
    monkeypatch.setattr(diskclean, "_trash_one", lambda path: gate.wait(10))
    dialog = opened(qapp)
    rest = dialog.keys.text()
    press(qapp, dialog, "o", Qt.Key.Key_Return)
    QTest.keyClick(dialog.rows, Qt.Key.Key_Return)
    assert "Moving 1 session (" in dialog.now.text() and diskclean.BIN in dialog.now.text()
    assert not dialog.keys.isVisible() and not any(made.isEnabled() for made in (dialog.go, dialog.older, dialog.every))
    QTest.keyClicks(dialog.rows, "a")
    assert dialog.selected == {"old"}
    gate.set()
    settled(qapp, dialog)
    assert dialog.now.text().startswith("Moved 1 session, ") and rest == cleanup.KEYS and dialog.go.kind == "start"
    dialog.close()


def test_the_blocks_share_the_room_as_the_sessions_do_and_the_ticked_ones_are_lit(qapp):
    blocks = cleanup.Blocks()
    blocks.resize(2 * blocks.INSET + 100 * blocks.STEP, 20)
    blocks.set([(600, True, False), (300, False, False), (100, False, True), (0, True, False)])
    assert [blocks.cells().count(kind) for kind in ((True, False), (False, False), (False, True))] == [60, 30, 10]
    blocks.set([])
    assert blocks.cells() == []


def test_with_a_long_list_it_stays_on_its_screen_and_a_tick_costs_little(qapp, home, trashed):
    _, add = home
    for n in range(300):
        add(f"s{n:03}", days_old=n % 40)
    dialog = opened(qapp)
    dialog.show()
    assert dialog.height() <= dialog.screen().availableGeometry().height() and dialog.rect().contains(dialog.go.geometry())
    began = time.perf_counter()
    for _ in range(10):
        QTest.keyClick(dialog.rows, Qt.Key.Key_Space)
    assert len(dialog.selected) == 10 and time.perf_counter() - began < 3
    dialog.close()
