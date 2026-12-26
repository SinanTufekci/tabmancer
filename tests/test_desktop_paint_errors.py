"""An error while a kept picture is drawn (a pixmap painted once and laid down at every frame): it is told like any other,
and the window goes on. Left with its painter open, the picture took the whole program with it when it was let go.
Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import bitfine, faces, graphspace, look, peek, table, teamgraph

look.fonts_for_offscreen()


@pytest.fixture
def painters(monkeypatch):
    """Every painter begun on a picture, as (the module, the painter); at the end none of them is still at work."""
    QApplication.instance() or QApplication(["tabmancer-tests"])
    begun = []

    def noted(*on):
        begun.append(QPainter(*on))
        return begun[-1]

    noted.RenderHint = QPainter.RenderHint
    noted.CompositionMode = QPainter.CompositionMode
    for module in (bitfine, faces, graphspace, peek, table, teamgraph):
        monkeypatch.setattr(module, "QPainter", noted)
    yield begun
    left = [p for p in begun if p.isActive()]
    for p in left:
        p.end()
    assert begun and not left


def broken(*_, **__):
    raise KeyError("a drawing with a fault in it")


def test_a_head(painters, monkeypatch):
    monkeypatch.setattr(faces, "draw_head", broken)
    with pytest.raises(KeyError):
        faces.stamp("claude", "#4db6ac", "working", 64, None)


def test_the_spaces_still_picture(painters):
    space = graphspace.GraphSpace()
    space.resize(300, 200)
    with pytest.raises(KeyError):
        space.layer(broken, 0.0)


def test_bit(painters):
    with pytest.raises(KeyError):
        bitfine.on_image(bitfine.blank(1.0), 1.0, broken)


def test_bit_by_the_clock(painters, monkeypatch):
    shown = peek.Peek(look.ACCENT)
    monkeypatch.setattr(shown, "draw", broken)
    with pytest.raises(KeyError):
        shown.drawn()


def test_a_teams_still_picture(painters, monkeypatch):
    graph = teamgraph.TeamGraph()
    graph.resize(300, 200)
    monkeypatch.setattr(graph, "draw_scene", broken)
    with pytest.raises(KeyError):
        graph.still_picture({}, None, {}, set(), 0.0)


def test_the_list(painters, monkeypatch):
    rows = table.Table(look.ACCENT)
    rows.resize(300, 200)
    monkeypatch.setattr(rows, "in_sight", broken)
    with pytest.raises(KeyError):
        rows.keep_still()
