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

from PySide6.QtCore import QPoint, QSize
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import drawer, look

look.fonts_for_offscreen()  # before the app: the icon font is found only where the fonts are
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


@pytest.fixture
def font(qapp):
    """The icon font, or the test skipped: it asks Qt for the installed families, so only once an app is up."""
    if not drawer.icon_family():
        pytest.skip("no Segoe icon font here (Windows has one)")


PICTURE = QSize(drawer.GLYPH + drawer.AIR, drawer.GLYPH)


def glyph_colours(button, mode) -> set[str]:
    """The colours a button's picture is drawn in (its opaque pixels), for a mode (normal, disabled)."""
    picture = button.icon().pixmap(PICTURE, mode).toImage()
    return {picture.pixelColor(x, y).name() for x in range(picture.width()) for y in range(picture.height())
            if picture.pixelColor(x, y).alpha() == 255}


def test_every_button_has_a_picture():
    keys = [key for key, _action, _words in (*drawer.BUTTONS, *drawer.TEAM_BUTTONS)]
    assert all(drawer.ICONS.get(key) for key in keys)
    assert len(set(drawer.ICONS.values()) | {drawer.UNPIN}) == len(drawer.ICONS) + 1  # none shares another's


def test_a_button_is_its_picture_then_its_words(font, side):
    side.why = {"Enter": None, "s": None, "f": None}
    side.offer([("Enter", "Open"), ("s", "Summary"), ("f", "Pin")])
    assert [made.text() for made in side.made] == ["Open  Enter", "Summary  s", "Pin  f"]  # words kept
    assert all(not made.icon().isNull() for made in side.made)
    assert all(made.iconSize() == PICTURE for made in side.made)  # with air
    assert glyph_colours(side.made[0], QIcon.Mode.Normal) == {look.CARD}  # on the accent: dark, as its words
    assert glyph_colours(side.made[1], QIcon.Mode.Normal) == {look.TEXT}
    assert glyph_colours(side.made[1], QIcon.Mode.Disabled) == {look.DIM}  # a button that cannot: dim
    assert drawer.AIR >= 3  # some air at all
    inked = side.made[1].icon().pixmap(PICTURE).toImage()
    assert not any(inked.pixelColor(x, y).alpha() for x in range(drawer.GLYPH, PICTURE.width())
                   for y in range(inked.height()))  # clear after the glyph: the words do not touch it
    sheets = [made.icon().pixmap(PICTURE).toImage() for made in side.made]
    assert sheets[0] != sheets[1] != sheets[2]  # each its own glyph


def test_pin_turns_to_unpin_with_its_own_picture(font, side):
    side.why = {"f": None}
    side.offer([("f", "Pin")])
    pin = side.made[0].icon().pixmap(PICTURE).toImage()
    side.offer([("f", "Unpin")])
    assert side.made[0].text() == "Unpin  f"
    assert side.made[0].icon().pixmap(PICTURE).toImage() != pin


def test_a_button_shows_its_picture_on_screen(font, qapp, side):
    side.why = {"s": None}
    side.offer([("s", "Summary")])
    qapp.processEvents()
    button = side.made[0]
    shown = button.grab().toImage()
    button.setIcon(QIcon())
    qapp.processEvents()
    bare = button.grab().toImage()

    def first_ink(picture) -> int:
        ground = picture.pixelColor(4, picture.height() // 2)
        return next(x for x in range(picture.width()) for y in range(picture.height())
                    if picture.pixelColor(x, y) != ground)

    assert first_ink(shown) < first_ink(bare)  # the picture is painted left of where the words begin


def test_without_the_icon_font_a_button_is_its_words(side, monkeypatch):
    monkeypatch.setattr(drawer, "icon_family", lambda: "")
    side.why = {"Enter": None, "x": None}
    side.offer([("Enter", "Open"), ("x", "Hide")])
    assert [made.text() for made in side.made] == ["Open  Enter", "Hide  x"]
    assert all(made.icon().isNull() for made in side.made)


def test_a_panel_too_narrow_for_the_widest_button_shows_its_words_alone(font, qapp, side):
    side.why = {key: None for key in ("Enter", "s", "Del")}
    side.offer([("Enter", "Open"), ("s", "Summary"), ("Del", "Delete team")])
    side.resize(420, 600)
    qapp.processEvents()
    assert all(not made.icon().isNull() for made in side.made) and side.pictured
    margins = side.widget().layout().contentsMargins()
    # the widest with its picture wider than the panel (it ran past the edge), its words alone not
    narrow = max(made.sizeHint().width() for made in side.made) + margins.left() + margins.right() - PICTURE.width() // 2
    side.resize(narrow, 600)
    qapp.processEvents()
    room = side.viewport().width()
    assert not side.pictured and all(made.icon().isNull() for made in side.made)
    assert all(made.text() for made in side.made)  # the words stay
    assert all(made.mapTo(side.viewport(), QPoint(made.width(), 0)).x() <= room for made in side.made)
    assert side.widget().width() <= room
    side.resize(190, 600)  # one a row, but the widest fits beside its picture: they stay
    qapp.processEvents()
    assert side.per_row == 1 and side.pictured and all(not made.icon().isNull() for made in side.made)
    side.resize(420, 600)  # room again: the pictures come back
    qapp.processEvents()
    assert side.pictured and all(not made.icon().isNull() for made in side.made)
    side.resize(narrow, 600)
    side.offer([("Enter", "Open"), ("Del", "Delete team")])  # new buttons while narrow: they are measured again
    qapp.processEvents()
    assert not side.pictured and all(made.icon().isNull() for made in side.made)
