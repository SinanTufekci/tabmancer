"""A panel's head in the window (desktop/dockhead.py), look 2: 52 px, the title and a count at the left, float and
close at the right, and Bit's room between them said on the panel (bitLeft, bitRight, in its coordinates); the
clicks it does not take go on to the panel, so a double click still floats it.
Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os
import time

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDockWidget, QLabel, QMainWindow

from tabmancer import demo, shutdowns
from tabmancer import viewmodel as VM
from tabmancer.desktop import dockhead, frame, look, main
from tabmancer.desktop.dockhead import DockHead
from tabmancer.sessions import Exit

look.fonts_for_offscreen()  # before the app: without fonts a head is wider

FEATURES = QDockWidget.DockWidgetFeature


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def panel(qapp):
    """A panel with a head, docked in a window of its own."""
    window = QMainWindow()
    window.setCentralWidget(QLabel("middle"))
    dock = QDockWidget("Sessions", window)
    dock.setFeatures(FEATURES.DockWidgetMovable | FEATURES.DockWidgetFloatable | FEATURES.DockWidgetClosable)
    head = DockHead(dock)
    dock.setTitleBarWidget(head)
    dock.setWidget(QLabel("inside"))
    window.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
    window.resize(900, 500)
    window.show()
    QTest.qWaitForWindowExposed(window, 3000)
    yield window, dock, head
    window.close()


def right_of(widget, dock) -> int:
    """A widget's right edge in the panel's coordinates."""
    return widget.mapTo(dock, QPoint(widget.width(), 0)).x()


def left_of(widget, dock) -> int:
    return widget.mapTo(dock, QPoint(0, 0)).x()


def test_the_head_is_52_px_and_the_panels_widget_sits_right_under_it(panel):
    _window, dock, head = panel
    assert head.height() == dockhead.HEIGHT == 52
    assert dock.widget().geometry().top() == 52  # Bit's floor: no room above the card


def test_the_title_follows_the_panels_and_the_count_shows_only_with_words(panel):
    _window, dock, head = panel
    assert head.title.text() == "Sessions" and head.count.isHidden()
    dock.setWindowTitle("Sessions (3)")
    assert head.title.text() == "Sessions (3)"
    head.set_count("7 open · 14")
    assert head.count.text() == "7 open · 14" and head.count.isVisible()
    head.set_count("")
    assert head.count.isHidden()


def test_the_fonts_words_in_the_ui_family_numbers_in_monospace(panel):
    _window, _dock, head = panel
    assert head.title.font().family() == look.ui_family() and head.title.font().weight() > 400
    assert head.count.font().family() == look.mono_family()


def test_bits_room_runs_from_past_the_words_to_before_the_first_button(panel):
    window, dock, head = panel
    marks = []
    head.marked.connect(lambda: marks.append((dock.property("bitLeft"), dock.property("bitRight"))))
    assert dock.property("bitLeft") == right_of(head.title, dock) + dockhead.ROOM
    assert dock.property("bitRight") == left_of(head.floater, dock) - dockhead.ROOM
    head.set_count("7 open · 14")
    assert dock.property("bitLeft") == right_of(head.count, dock) + dockhead.ROOM > right_of(head.title, dock)
    assert marks and marks[-1] == (dock.property("bitLeft"), dock.property("bitRight"))
    before = dock.property("bitRight")
    window.resizeDocks([dock], [dock.width() + 120], Qt.Orientation.Horizontal)
    QApplication.processEvents()
    assert dock.property("bitRight") == left_of(head.floater, dock) - dockhead.ROOM > before  # wider: it follows


def test_the_head_is_tight_so_bit_stands_on_a_narrow_panel_too(panel):
    """The gaps: title to count 8 px, float to close 4, and nothing more: the head takes its words, its buttons,
    its edges and those gaps, the rest is Bit's. In Segoe (Windows) the Projects panel at its first width
    (210 px, '14' beside its title) leaves Bit the 44 px it stands in; a wider family (DejaVu on Linux) takes
    more for the same words, so there the width is its words' and 44."""
    window, dock, head = panel
    dock.setWindowTitle("Projects")
    head.set_count("14")

    def room_at(width: int) -> int:
        window.resizeDocks([dock], [width], Qt.Orientation.Horizontal)
        QApplication.processEvents()
        assert dock.width() == width
        return dock.property("bitRight") - dock.property("bitLeft")

    room = room_at(210)
    assert left_of(head.count, dock) - right_of(head.title, dock) == dockhead.WORDS_GAP == 8
    assert left_of(head.closer, dock) - right_of(head.floater, dock) == dockhead.BUTTONS_GAP == 4
    words = head.title.sizeHint().width() + dockhead.WORDS_GAP + head.count.sizeHint().width()
    buttons = head.floater.width() + dockhead.BUTTONS_GAP + head.closer.width()
    edges = left_of(head.title, dock) + dock.width() - right_of(head.closer, dock)
    taken = 210 - room
    assert taken == words + buttons + edges + 2 * dockhead.ROOM  # no room lost between them
    if look.ui_family().startswith("Segoe"):
        assert room >= 44
    assert room_at(taken + 44) == 44  # the room grows with the panel, all of it Bit's


def test_the_buttons_follow_what_the_panel_allows(panel):
    _window, dock, head = panel
    dock.setFeatures(FEATURES.DockWidgetMovable | FEATURES.DockWidgetClosable)
    assert head.floater.isHidden() and not head.closer.isHidden()
    assert dock.property("bitRight") == left_of(head.closer, dock) - dockhead.ROOM  # the first one shown
    dock.setFeatures(FEATURES.DockWidgetMovable)
    assert head.floater.isHidden() and head.closer.isHidden()
    assert dock.property("bitRight") == head.width() - head.layout().contentsMargins().right() - dockhead.ROOM
    dock.setFeatures(FEATURES.DockWidgetMovable | FEATURES.DockWidgetFloatable)
    assert not head.floater.isHidden() and head.closer.isHidden()


def test_float_floats_the_panel_and_close_closes_it(panel):
    _window, dock, head = panel
    QTest.mouseClick(head.floater, Qt.MouseButton.LeftButton)
    assert dock.isFloating()
    QTest.mouseClick(head.floater, Qt.MouseButton.LeftButton)
    assert not dock.isFloating()
    QTest.mouseClick(head.closer, Qt.MouseButton.LeftButton)
    assert dock.isHidden()


def test_a_double_click_on_the_head_floats_the_panel_as_qts_own_title_did(panel):
    _window, dock, head = panel
    QTest.mouseDClick(head, Qt.MouseButton.LeftButton, pos=QPoint(head.width() // 2, 20))
    assert dock.isFloating()


def test_the_icons_are_drawn_for_100_and_200_percent(qapp):
    for kind in ("float", "close"):
        made = dockhead.head_icon(kind, look.QUIET)
        sizes = sorted(size.width() for size in made.availableSizes())
        assert sizes == [dockhead.ICON, dockhead.ICON * 2], kind
        image = made.pixmap(dockhead.ICON * 2, dockhead.ICON * 2).toImage().convertToFormat(QImage.Format.Format_ARGB32)
        assert any(image.pixelColor(x, y).alpha() for x in range(image.width()) for y in range(image.height())), kind


def test_the_head_is_a_card_with_its_top_corners_rounded_small(panel):
    _window, _dock, head = panel
    sheet = head.styleSheet()
    assert f"background: {look.CARD}" in sheet and f"border-top-left-radius: {look.RADIUS}px" in sheet


# --- in the window ------------------------------------------------------------------------------------------------

@pytest.fixture
def world(tmp_path, monkeypatch):
    """The demo's made-up world, put back after the test (as test_desktop_main's)."""
    for name in frame.DEMO_ENV:
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    for module, name, value in demo.stand_ins(tmp_path, live, lambda _said: None):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(shutdowns, "open_at_shutdown", lambda listed, times: set())


@pytest.fixture
def window(qapp, world):
    shown = main.MainWindow(start=False, view="table", workspace="classic")
    shown.resize(1500, 950)
    shown.show()
    QTest.qWaitForWindowExposed(shown, 3000)
    yield shown
    shown.settle()
    shown.close()


def read(window) -> None:
    window.poll()
    deadline = time.monotonic() + 30
    while window.waiting:
        assert time.monotonic() < deadline, "waited too long"
        QApplication.processEvents()
        time.sleep(0.02)
    QApplication.processEvents()


def test_every_panel_has_a_head_the_sessions_and_projects_heads_count(window):
    read(window)
    for name, dock in window.docks.items():
        head = dock.titleBarWidget()
        assert isinstance(head, DockHead) and head.title.text() == name, name
        assert dock.widget().objectName() == "card", name
    shown = window.shown()
    running = sum(1 for s in shown if s.exit is Exit.RUNNING)
    assert running and len(shown) > running  # the demo has both
    assert window.docks["Sessions"].titleBarWidget().count.text() == f"{running} open · {len(shown)}"
    projects = [row for row in window.rail.projects.rows if row.key != VM.ALL_PROJECTS]
    assert window.docks["Projects"].titleBarWidget().count.text() == str(len(projects))
    assert window.docks["Preview"].titleBarWidget().count.isHidden()


def test_the_sessions_count_follows_the_list_narrowed(window):
    read(window)
    window.filter_box.setText("zzz-nothing-says-this")
    QApplication.processEvents()
    assert window.shown() == []
    assert window.docks["Sessions"].titleBarWidget().count.isHidden()


def test_the_projects_heading_inside_the_panel_is_gone(window):
    read(window)
    words = [label.text() for label in window.rail.findChildren(QLabel)]
    assert "PROJECTS" not in words
