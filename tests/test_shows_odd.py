"""Every show (desktop/shows) with a story that is odd but can happen: sessions whose files are gone, one session, names
in any writing, and no two facts that need one another."""

from __future__ import annotations

import importlib
import os
from dataclasses import replace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from tabmancer.desktop.shows import demo, game, made, pictures
from tabmancer.wrapstory import SHOWS, Story


@pytest.fixture(scope="module", autouse=True)
def app() -> object:
    return QApplication.instance() or QApplication([])


def named(name: str) -> Story:
    one = demo.week()
    return replace(one, names=True, cast=tuple(replace(face, name=name) for face in one.cast),
                   crews=tuple(replace(crew, name=name) for crew in one.crews))


ODD = {
    "nobody left": replace(demo.week(), cast=(), crews=(), pair=None, longest_by=None),  # their files are gone, the days kept
    "nobody left of a month": replace(demo.month(), cast=(), crews=(), pair=None, longest_by=None),
    "nobody and nothing": replace(demo.poor(), cast=(), longest_by=None),
    "one": replace(demo.poor(), cast=demo.poor().cast[:1], sessions=1, longest_by=0),
    "no tokens": replace(demo.poor(), tokens=0, steps=tuple(replace(s, tokens=0, parts=()) for s in demo.poor().steps)),
    "emoji": named("\U0001f680\U0001f469\u200d\U0001f4bb"),
    "Japanese": named("日本語のプロジェクト"),
    "Arabic": named("مشروع"),
    "sixty letters": named("the-quick-brown-fox-jumps-over-the-lazy-dog-and-goes-home-ok"),
    "half a character": named("caf\udce9"),
}


@pytest.mark.parametrize("key", SHOWS)
@pytest.mark.parametrize("odd", ODD)
def test_it_is_drawn_all_the_same(key: str, odd: str) -> None:
    show = made(key)(ODD[odd])
    image = QImage(320, 180, QImage.Format.Format_RGB32)
    p = QPainter(image)
    p.scale(0.25, 0.25)
    for begun, stop in zip((0.0, *show.stops), show.stops):
        for at in ((begun + stop) / 2, stop):
            show.paint(p, at, at + 1)
    p.end()
    assert not pictures.picture(show).isNull() and not pictures.picture(show, pictures.STORY).isNull()


def test_the_games_letters_say_a_name_or_that_there_is_one() -> None:
    """They are Latin alone: of a name in another writing nothing was left, and the words stood round a gap."""
    for odd, words in (("Japanese", "between just these two"), ("emoji", "between just these two")):
        labels = [scene.label for scene in game.Game(ODD[odd]).scenes if hasattr(scene, "label")]
        assert words in labels
    labels = [scene.label for scene in game.Game(named("web-client")).scenes if hasattr(scene, "label")]
    assert "between web-client and web-client" in labels
