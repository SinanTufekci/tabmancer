"""The top bar's live dot (desktop.livedot): '● live', its dot breathing in LEVELS steps, drawn again alone."""

import importlib

import pytest

try:
    importlib.import_module("PySide6")
except ImportError:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")

from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage, QTextDocument
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import livedot, look
from tabmancer.palette import mix


@pytest.fixture(scope="module")
def qapp():
    look.fonts_for_offscreen()
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def near(colour: str, colours: set[str], within: int = 12) -> bool:
    """A pixel of about this colour among them (a font's antialiasing may leave no pixel exactly it: Linux's)."""
    aim = QColor(colour)
    return any(max(abs(aim.red() - c.red()), abs(aim.green() - c.green()), abs(aim.blue() - c.blue())) <= within
               for c in map(QColor, colours))


def plain(html: str) -> str:
    made = QTextDocument()
    made.setHtml(html)
    return made.toPlainText().replace("\xa0", " ")


def test_it_says_live_in_the_window_font_at_a_fixed_size(qapp):
    dot = livedot.LiveDot()
    assert plain(dot.text()) == "● live" and dot.font().family() == look.ui_family()
    assert dot.minimumSize() == dot.maximumSize() == dot.sizeHint()  # never laid out again as it breathes
    assert dot.dot_rect() == QRect(0, 0, dot.dot_width, dot.height()) and dot.dot_width < dot.width() / 2


def test_a_breath_asks_for_the_dot_alone_and_only_when_its_colour_moved(qapp):
    dot = livedot.LiveDot()
    asked = []
    dot.update = lambda *rect: asked.append(rect)
    dot.breathe(0.0)
    assert asked == [] and dot.colour() == livedot.DIM  # at the bottom of its breath: as it began
    dot.breathe(0.04)
    assert asked == []  # under half a step: the same colour, nothing drawn
    dot.breathe(0.5)
    assert asked == [(dot.dot_rect(),)] and dot.colour() == mix(livedot.DIM, look.GREEN, 0.5)
    dot.breathe(0.52)
    assert len(asked) == 1
    dot.breathe(1.0)
    assert len(asked) == 2 and dot.colour() == mix(livedot.DIM, look.GREEN, 1.0)
    levels = set()
    for k in range(1000):  # over a whole breath: LEVELS + 1 colours, each a step from the one before
        dot.breathe(k / 999)
        levels.add(dot.level)
    assert levels == set(range(livedot.LEVELS + 1))
    assert livedot.LEVELS == 10  # a step at most each 100 ms tick: as smooth as the label it was


def test_the_dot_is_drawn_in_its_colour_and_the_word_muted(qapp):
    dot = livedot.LiveDot()
    dot.resize(dot.sizeHint())
    for phase in (0.0, 1.0):
        dot.breathe(phase)
        image = QImage(dot.size(), QImage.Format.Format_RGB32)
        image.fill(QColor(look.GROUND))
        dot.render(image)
        dot_colours = {image.pixelColor(x, y).name() for x in range(dot.dot_width) for y in range(dot.height())}
        word_colours = {image.pixelColor(x, y).name() for x in range(dot.dot_width + 2, dot.width())
                        for y in range(dot.height())}
        assert near(dot.colour(), dot_colours) and near(look.MUTED, word_colours), phase
        assert not near(dot.colour(), word_colours, 4)
