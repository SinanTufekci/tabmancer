"""An error while a kept picture is drawn (a pixmap painted once and laid down at every frame): it is told like any other,
and the window goes on. Left with its painter open, the picture took the whole program with it when it was let go.
And what a kept picture takes of the memory: its pixels, not what it was drawn with.
Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import ctypes
import gc
import importlib
import os
import sys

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


def held() -> int:
    """This process's own memory, in bytes (PROCESS_MEMORY_COUNTERS' PagefileUsage)."""
    kernel, counters = ctypes.WinDLL("kernel32"), (ctypes.c_size_t * 9)()  # two of 32 bits, then eight of 64
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    ask = kernel.K32GetProcessMemoryInfo
    ask.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    assert ask(kernel.GetCurrentProcess(), counters, ctypes.sizeof(counters))
    return counters[7]


@pytest.mark.skipif(sys.platform != "win32" or sys.maxsize < 2**32, reason="asks 64-bit Windows how much memory there is")
@pytest.mark.parametrize("what", ["a name", "a head"])
def test_a_kept_picture_holds_its_pixels_and_no_more(what):
    """Qt keeps with a picture what it was drawn with: a name of 9 KB took 235, Space after many zooms half a gigabyte."""
    QApplication.instance() or QApplication(["tabmancer-tests"])

    def make(k: int):
        if what == "a head":
            return faces.stamp("claude", "#4db6ac", "working", 104, None)
        return graphspace.sprite.__wrapped__(((f"member-{k} works", 12, True, False, "#ffffff"),), 1.0)

    make(0)
    gc.collect()
    before = held()
    kept = [make(k) for k in range(1, 301)]
    pixels = sum(4 * one.width() * one.height() for one in kept)
    assert held() - before < 2 * pixels + 6e6
