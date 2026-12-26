"""Screens of 125 and 150 %: what is painted in parts lands where a whole painting puts it, what is kept is drawn anew on
a screen of another scale, squares side by side show no seam, and the window fits a small screen. The scale is given to
the widgets by hand. Skipped without the desktop extra."""

import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPointF, QSize
from PySide6.QtGui import QColor, QImage, QPainter
from test_desktop_graphspace import made as space_of
from test_desktop_main import window, world  # noqa: F401
from test_desktop_statsspace import app, four, page  # noqa: F401
from test_desktop_table import qapp  # noqa: F401

from tabmancer.desktop import main, wrapped
from tabmancer.desktop.shows import game, pixels

SOFT = QPainter.RenderHint.Antialiasing


BEATS = """
import test_desktop_table as T
from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication, QWidget
app, snap = QApplication([]), T.world()
top = QWidget()
top.resize(460, 380)
shown = T.table.Table(T.ACCENT)
shown.setParent(top)
shown.setGeometry(3, 5, 440, 360)  # not on a whole pixel of the screen
shown.set_motion("off")
top.show()
shown.set(snap, T.shown_of(snap))
app.processEvents()
port = shown.viewport()
port.update()
app.processEvents()
pixels = lambda: top.screen().grabWindow(top.winId()).toImage()
before = pixels()
for x in range(3, port.width() - 41, 61):
    for y in range(5, port.height() - 40, 53):
        port.update(QRect(x, y, 41, 37))
        app.processEvents()
assert top.devicePixelRatioF() == %s and len({before.pixel(x, 60) for x in range(before.width())}) > 1
print("same" if pixels() == before else "shifted")
"""


@pytest.mark.parametrize("ratio", [1.25, 1.5])
def test_a_beat_of_the_list_leaves_the_letters_round_a_face_where_they_are(ratio):
    """In a process of its own: a screen's scale is given before the first window."""
    here = Path(__file__).parent
    env = {**os.environ, "QT_SCALE_FACTOR": str(ratio), "PYTHONPATH": os.pathsep.join([str(here), *sys.path])}
    told = subprocess.run([sys.executable, "-c", BEATS % ratio], env=env, cwd=here, capture_output=True, text=True,
                          timeout=60, check=False)
    assert told.stdout.strip() == "same", told.stderr


def test_space_is_drawn_anew_on_a_screen_of_another_scale(qapp):  # noqa: F811
    shown, _clock = space_of(qapp)
    shown.settle()
    shown.snap_still()
    shown.full = False
    shown.grab()
    assert shown.cache[0].devicePixelRatio() == 1.0
    shown.devicePixelRatioF = lambda: 1.5
    shown.grab()
    assert {layer.devicePixelRatio() for layer in shown.cache} == {1.5}
    assert shown.cache[0].width() == round(shown.width() * 1.5)


def test_the_stats_ground_and_bars_are_drawn_anew_too(page):  # noqa: F811
    shown = page()
    assert shown.ground_of().devicePixelRatio() == shown.bars_of(True).devicePixelRatio() == 1.0
    kept = shown.ground_of()
    assert shown.ground_of() is kept
    shown.devicePixelRatioF = lambda: 1.25
    assert shown.ground_of().devicePixelRatio() == shown.bars_of(True).devicePixelRatio() == 1.25


@pytest.mark.parametrize("scale", [3.16, 4.2, 5.0])
def test_what_is_put_together_from_squares_shows_no_seam(qapp, scale):  # noqa: F811
    picture = QImage(round(80 * scale), round(80 * scale), QImage.Format.Format_RGB32)

    def middle(draw, x: float, top: float, down: float) -> set[str]:
        """The colours down a line through it."""
        picture.fill(QColor("#ff00ff"))
        p = QPainter(picture)
        p.setRenderHint(SOFT)
        p.translate(0.3, 0.3)
        p.scale(scale, scale)
        draw(p)
        assert p.renderHints() & SOFT  # as it was, for what is drawn after it
        p.end()
        return {picture.pixelColor(round(x * scale), y).name() for y in range(round(top * scale), round(down * scale))}

    assert middle(lambda p: pixels.moon(p, 40, 40, 13), 30, 36, 44) == {"#f3efdc"}
    assert middle(lambda p: game.Quiet.tree(p, 40, 70, 0.0), 30, 40, 44) == {"#3f8f6b"}
    assert middle(lambda p: pixels.tent(p, 40, 70), 43, 60, 69) <= {"#c9785a", "#1b2038", "#7fe0a8"}


def test_a_show_begins_on_a_whole_pixel_of_the_screen(qapp):  # noqa: F811
    stage = wrapped.Stage(True)
    stage.devicePixelRatioF = lambda: 1.25
    at = stage.on_a_pixel(QPointF(0, 1)) * 1.25
    assert (at.x(), at.y()) == (0, 1)
    stage.deleteLater()


def test_the_first_window_is_no_larger_than_the_screen_has_room_for(monkeypatch, window, qapp):  # noqa: F811
    monkeypatch.setattr(main, "screen_room", lambda _window: QSize(1264, 632))  # 1920 x 1080 at 150 %, over the taskbar
    shown = main.MainWindow(start=False)
    assert shown.width() <= 1264 and shown.height() <= 632
    shown.settle()
    shown.close()
    shown.deleteLater()
