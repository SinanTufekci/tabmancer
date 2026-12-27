"""What Wrapped's window shows while there is no show (desktop/shows/waiting.py), and that the window draws it."""

from __future__ import annotations

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import look, wrapped
from tabmancer.desktop.shows import STAGE, demo, game, pixels, waiting


@pytest.fixture(scope="module", autouse=True)
def app() -> object:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    look.fonts_for_offscreen()
    return QApplication.instance() or QApplication([])


def drawn(now: float, words: str = "Reading your week…", more: str = "", mood: str = waiting.READING) -> QImage:
    out = QImage(*STAGE, QImage.Format.Format_RGB32)
    p = QPainter(out)
    waiting.paint(p, now, words, more, mood)
    p.end()
    return out


@pytest.mark.parametrize("mood", [waiting.READING, waiting.EMPTY, waiting.FAILED, waiting.WATCHED])
def test_it_lives_and_is_the_same_for_the_same_clock(mood: str) -> None:
    one = drawn(3.0, mood=mood)
    assert drawn(3.4, mood=mood) != one
    drawn(70.0, mood=mood)
    assert drawn(3.0, mood=mood) == one


def test_all_words_fit(monkeypatch: pytest.MonkeyPatch) -> None:
    out, seen = [], []

    def write(p: QPainter, x: float, y: float, words: str, s: int = 1, *_: object, **__: object) -> None:
        seen.append(words)
        if x < 0 or x + pixels.wide(words, s) > 320 or y + 8 * s > 180:
            out.append(words)
    monkeypatch.setattr(pixels, "write", write)
    for words in (*wrapped.READING.values(), *wrapped.EMPTY.values(), wrapped.FAILED):
        for more in ("", wrapped.FIRST_TIME, "PermissionError: " + "a-long-path/" * 30):
            drawn(1.0, words, more, waiting.EMPTY)
    for day in ("today", "on Wednesday, 23 September"):
        drawn(1.0, "No new Wrapped", f"You watched your week {day}. The next one comes on Wednesday, 30 September.", waiting.WATCHED)
    assert not out and "Nothing ran that week" in seen


def test_the_stage_moves_while_it_waits() -> None:
    clock = [0.0]
    stage = wrapped.Stage(now=lambda: clock[0])
    stage.resize(640, 360)
    stage.set(None, "Reading your week…")
    stage.show()
    assert stage.timer.isActive()
    first = stage.grab().toImage()
    for _ in range(20):
        clock[0] += 0.04
        stage.tick()
    assert stage.grab().toImage() != first
    stage.set(game.Game(demo.poor()))
    assert stage.now == 0.0
    stage.hide()
    assert not stage.timer.isActive()
    stage.deleteLater()


def test_with_motion_off_it_is_one_whole_picture() -> None:
    stage = wrapped.Stage(still=True)
    stage.resize(640, 360)
    stage.set(None, "Reading your week…")
    stage.show()
    assert not stage.timer.isActive()
    first = stage.grab().toImage()
    assert first == stage.grab().toImage() and first.pixelColor(320, 300).lightness() > 40  # not the dark it comes out of
    stage.deleteLater()


def test_what_the_next_scene_needs_is_drawn_ahead() -> None:
    show = game.Game(demo.week())
    before = drawn_at(show)
    for scene in range(len(show.scenes) + 1):  # the window may ask for one past the end
        show.ahead(scene)
    assert "image" in vars(show.world) and show.charts
    assert drawn_at(show) == before


def drawn_at(show: game.Game) -> QImage:
    out = QImage(*STAGE, QImage.Format.Format_RGB32)
    p = QPainter(out)
    show.paint(p, show.stops[-1], 40.0)
    p.end()
    return out
