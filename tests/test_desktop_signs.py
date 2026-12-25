"""The window's painted signs (desktop/signs.py) and the rail's marks and legend drawn with them (look 2: never a
font's glyph). Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter
from PySide6.QtWidgets import QApplication

from tabmancer import rowwords
from tabmancer import viewmodel as VM
from tabmancer.desktop import look, rail, signs

look.fonts_for_offscreen()
INK = "#3fb950"
SIDE = 40


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def painted(draw) -> QImage:
    picture = QImage(SIDE, SIDE, QImage.Format.Format_ARGB32)
    picture.fill(QColor(look.CARD))
    p = QPainter(picture)
    draw(p)
    p.end()
    return picture


def inked(picture: QImage, colour: str = INK) -> set[tuple[int, int]]:
    """The pixels in (about) that colour."""
    want = QColor(colour)
    return {(x, y) for x in range(picture.width()) for y in range(picture.height())
            if abs(picture.pixelColor(x, y).red() - want.red()) < 24
            and abs(picture.pixelColor(x, y).green() - want.green()) < 24
            and abs(picture.pixelColor(x, y).blue() - want.blue()) < 24}


def test_pieces_reads_a_parts_words_as_what_is_drawn():
    assert signs.pieces("● waiting for you") == [("sign", "●"), ("text", "waiting for you")]
    assert signs.pieces(f"{signs.WORKING} ") == [("sign", signs.WORKING)]
    assert signs.pieces("!") == [("sign", "!")]
    assert signs.pieces("  +2") == [("gap", "  "), ("counter", "+2")]
    assert signs.pieces("[x]") == [("box", "[x]")] and signs.pieces("[ ]") == [("box", "[ ]")]
    assert signs.pieces("▰▰▱") == [("bar", "▰▰▱")]
    assert signs.pieces("▰ full") == [("text", "▰ full")] and signs.pieces("v+2 api") == [("text", "v+2 api")]
    assert signs.pieces("└ ") == [("tree", "└")]
    assert signs.pieces("·xhigh") == [("text", "·xhigh")]  # a sign only before a space or alone
    assert signs.pieces("●idle") == [("text", "●idle")]
    assert signs.pieces("? unknown") == [("text", "? unknown")]  # not a sign: written
    assert signs.pieces("") == [] and signs.pieces("  ") == [("gap", "  ")]


def test_every_sign_the_words_have_is_painted_in_its_colour_in_its_cell(qapp):
    """Each sign rowwords and the rail use is painted (none falls through to nothing), inside its room, and two
    signs never look alike."""
    used = {label.split()[0] for label, _ in rowwords.STATUS_LABEL.values()} | {glyph for glyph, _ in
                                                                              rowwords.TEAM_GLYPHS.values()}
    used |= {glyph for glyph, *_ in rail.MARKS.values()} | {"!", "★", "▸", "▾", "▶", rowwords.STILL_STAR}
    assert used - {"?"} <= signs.SIGNS
    shapes = {}
    for sign in sorted(signs.SIGNS):
        picture = painted(lambda p, sign=sign: signs.draw(p, sign, SIDE / 2, SIDE / 2, 24, INK))
        ink = inked(picture)
        assert len(ink) > 12, sign
        assert all(8 <= x < SIDE - 8 and 8 <= y < SIDE - 8 for x, y in ink), sign  # within its size
        shapes[sign] = frozenset(ink)
    assert len(set(shapes.values())) == len(shapes)


def test_the_working_arc_goes_round_and_holds_still_at_its_still_place(qapp):
    def at(phase: float) -> frozenset:
        return frozenset(inked(painted(lambda p: signs.draw(p, signs.WORKING, SIDE / 2, SIDE / 2, 24, INK, phase))))

    assert at(signs.STILL) == at(signs.STILL) == frozenset(inked(painted(
        lambda p: signs.draw(p, signs.WORKING, SIDE / 2, SIDE / 2, 24, INK))))
    assert at(0.0) != at(90.0) != at(180.0)
    assert signs.phase_at(0.0) == 0.0 and signs.phase_at(1.0) == signs.TURN % 360
    assert 0.0 <= signs.phase_at(1234.5) < 360.0
    ring = QColor(INK)
    ring.setAlphaF(signs.TRACK)
    whole = painted(lambda p: signs.draw(p, signs.WORKING, SIDE / 2, SIDE / 2, 24, INK, 0.0))
    top, bottom = whole.pixelColor(SIDE // 2, SIDE // 2 - 8), whole.pixelColor(SIDE // 2, SIDE // 2 + 8)
    assert top.green() > bottom.green() > QColor(look.CARD).green()  # the arc at the top, the faint ring below


def test_a_box_a_tick_and_a_dash(qapp):
    empty = painted(lambda p: signs.draw_box(p, "[ ]", SIDE / 2, SIDE / 2, 24, INK, look.CARD))
    ticked = painted(lambda p: signs.draw_box(p, "[x]", SIDE / 2, SIDE / 2, 24, INK, look.CARD))
    some = painted(lambda p: signs.draw_box(p, "[-]", SIDE / 2, SIDE / 2, 24, INK, look.CARD))
    assert empty.pixelColor(SIDE // 2, SIDE // 2).name() == QColor(look.CARD).name()  # an outline
    assert len(inked(ticked)) > len(inked(empty)) and inked(ticked) != inked(some)
    assert inked(some, look.CARD) & {(x, SIDE // 2) for x in range(SIDE)}  # its dash across the middle


def test_a_teams_tree_joins_its_rows(qapp):
    row = QRectF(0, 0, SIDE, SIDE)
    middle = painted(lambda p: signs.draw_tree(p, "├", 4, row, 16))
    last = painted(lambda p: signs.draw_tree(p, "└", 4, row, 16))
    tree = signs.TREE_INK
    assert (12, SIDE - 1) in inked(middle, tree) and (12, SIDE - 1) not in inked(last, tree)  # on to the next row
    assert (12, 0) in inked(last, tree)  # from the row above


def test_the_rail_paints_its_marks_and_its_picked_line_is_a_band_with_the_accent_bar(qapp):
    projects = rail.ProjectList(look.ACCENT)
    projects.in_space = True
    rows = [VM.ProjectRow(VM.ALL_PROJECTS, "All projects", 3), VM.ProjectRow("a", "api", 2, mark="waiting"),
            VM.ProjectRow("b", "web", 1, mark="continue", git="±")]
    projects.resize(220, 200)
    projects.set(rows, "a")
    picture = projects.grab().toImage()
    top = int(projects.top_of(1))
    assert picture.pixelColor(1, top + rail.ROW // 2).name() == QColor(look.ACCENT).name()  # the bar, at its edge
    picked_px = picture.pixelColor(30, top + 3)
    s = signs.size_for(QFontMetricsF(look.ui_font(9)))
    centre = (int(12 + s / 2), top + rail.ROW // 2)
    assert picture.pixelColor(*centre).name() == QColor(look.GREEN).name()  # its mark, painted where it goes
    under = int(projects.top_of(2))
    assert picture.pixelColor(int(12 + s / 2), under + rail.ROW // 2).name() == QColor(look.AMBER).name()
    unpicked_px = picture.pixelColor(30, under + 3)
    assert picked_px.name() != unpicked_px.name()  # picked row has a distinct accent-tinted band


def test_the_legend_says_the_marks_in_the_same_signs(qapp):
    legend = rail.Legend()
    legend.set_in_space(True)
    legend.resize(220, legend.height())
    picture = QImage(legend.size() * 4, QImage.Format.Format_RGB32)  # four times as large: a thin ring between two
    picture.setDevicePixelRatio(4)  # pixels, as some fonts' widths place it, has its whole colour in neither
    legend.render(picture)
    colours = {picture.pixelColor(x, y).name() for x in range(picture.width()) for y in range(picture.height())}
    for _glyph, colour, _ in rail.MARKS.values():
        assert QColor(colour).name() in colours
    assert [words for line in rail.LEGEND for _mark, words in line] == [
        "needs you", "your turn", "at work", "to continue"]
    assert [words for line in rail.TABLE_LEGEND for _mark, words in line] == ["your turn", "open", "to continue"]
    assert isinstance(rail.Rail(look.ACCENT).legend, rail.Legend)  # the rail's own, painted
