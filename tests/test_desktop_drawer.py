"""The Preview's buttons (desktop/drawer.py), look 2: raised on the card with small corners and no border, a
shade lighter under the mouse, and the one Enter does in the accent.
Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import drawer, look

ACCENT = "#d97757"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def side(qapp):
    made = drawer.Drawer(ACCENT)
    made.resize(420, 600)
    made.show()
    yield made
    made.close()
    made.deleteLater()
    qapp.processEvents()


def test_the_button_enter_runs_is_the_accent_one(qapp, side):
    side.why = {"Enter": None, "s": None, "h": "not in the window yet"}  # the window does the first two
    side.offer([("Enter", "Open"), ("s", "Summary"), ("h", "Hand over")])
    assert [made.property("primary") for made in side.made] == [True, False, False]
    qapp.processEvents()

    def ground(made) -> str:
        picture = made.grab().toImage()
        return picture.pixelColor(4, picture.height() // 2).name()

    assert ground(side.made[0]) == QColor(ACCENT).name()  # filled with it
    assert ground(side.made[1]) == look.RAISED.lower()
    assert ground(side.made[2]) == look.HOVER.lower()  # one it cannot do: sunk back toward the card
    side.why = {"Enter": "not in the window yet"}
    side.offer(side.offered)
    qapp.processEvents()
    assert ground(side.made[0]) == look.HOVER.lower()  # an Enter it cannot do is not lit


def test_the_buttons_sheet_is_look_2s(side):
    sheet = side.widget().styleSheet()
    assert f"background: {look.RAISED}" in sheet and "border: none" in sheet
    assert f"border-radius: {look.RADIUS_SMALL}px" in sheet
    assert f"QPushButton#drawerbutton:hover {{ background: {look.LIFTED}; }}" in sheet
    assert f'QPushButton#drawerbutton[primary="true"] {{ background: {ACCENT}; color: {look.CARD}; }}' in sheet
