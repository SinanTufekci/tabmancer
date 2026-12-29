"""Other looks for Bit, to choose from (a trial: nothing in the window uses them). The same Bit each time, its measures, its
poses and its moves (bitfine.Drawing): only the outline of its parts, its eyes and its paint are others."""

from __future__ import annotations

import contextlib
import functools
import math
from collections.abc import Iterator

from PySide6.QtCore import QPointF
from PySide6.QtGui import QPainter, QPainterPath

from .. import bitart
from ..bitart import Colour, _mix
from . import bitfine
from .bitfine import (
    EDGE,
    Drawing,
    Eye,
    Jet,
    Round,
    _beside,
    _box,
    _disc,
    _fill,
    _line,
    _path,
    _q,
    _shape,
    _tenth,
)

CAPE, CAPE_DARK, CAPE_LIT = (104, 88, 190), (70, 58, 140), (140, 124, 224)
WHITES = ("HELMET", "HELMET_MID", "HELMET_SHADE", "RIM", "BODY", "BODY_SHADE", "PANEL", "LIMB", "LIMB_SHADE")
MINT = (206, 238, 224)
FROST = (190, 214, 240)
LILAC = (220, 214, 246)


@contextlib.contextmanager
def painted(tint: Colour | None) -> Iterator[None]:
    """Its white parts in another tint while this lasts."""
    was = {name: getattr(bitart, name) for name in WHITES}
    try:
        for name, colour in was.items() if tint else ():
            setattr(bitart, name, tuple(min(255, round(a * b / 240)) for a, b in zip(colour, tint, strict=True)))
        yield
    finally:
        for name, colour in was.items():
            setattr(bitart, name, colour)


# --- A: a tab for a head, cursors for eyes ---

TAB, TAB_HALF, TAB_TOP = -15.5, 11.5, 14.0
NEXT, NEXT_HALF, NEXT_TOP = 7.0, 9.5, 18.6  # the tab behind it, not the open one


@functools.lru_cache(maxsize=256)
def _tabbed(wide: float, tab: float, half: float) -> tuple[QPainterPath, ...]:
    """A window's outline with its tab standing up from it, and the shade and light on it as _helmet has them."""
    left, right, foot = 55 + tab - half, 55 + tab + half, 23.4
    up = QPainterPath(QPointF(left - 3.6, foot))
    up.quadTo(left, foot, left, foot - 3.6)
    up.lineTo(left, TAB_TOP + 3.4)
    up.quadTo(left, TAB_TOP, left + 3.4, TAB_TOP)
    up.lineTo(right - 3.4, TAB_TOP)
    up.quadTo(right, TAB_TOP, right, TAB_TOP + 3.4)
    up.lineTo(right, foot - 3.6)
    up.quadTo(right, foot, right + 3.6, foot)
    up.lineTo(right, foot + 6)
    up.lineTo(left, foot + 6)
    up.closeSubpath()
    made = _box(wide, 18.4, 6.4, 55, 41.6).united(up).simplified()
    return made, _beside(made, -1.8, -4.6), _beside(made, -0.8, -2.2), _beside(made, 0.5, 1.5)


@functools.lru_cache(maxsize=512)
def _pane(turn: float) -> tuple[QPainterPath, ...]:
    front = Round(35, bitart.HEAD_DEPTH, turn)
    glass = front.laid(_box(26, 12.7, 3.8, 55, 42.2))

    def slant(x: float, wide: float) -> QPainterPath:
        return front.laid(_shape(((x, 28), (x + wide, 28), (x + wide - 10, 39), (x - 10, 39)))).intersected(glass)

    return glass, _beside(glass, 0, 1.1), _beside(glass, 0, -0.9), slant(38.2, 3.0), slant(42.6, 1.1)


@functools.lru_cache(maxsize=1024)
def _cursor(e: Eye, side: int) -> QPainterPath:
    """An eye as a terminal writes it: a block, ^ when glad, _ when shut."""
    if e.thick > 1:
        if e.bow > 0:
            return _shape(((-5.0, 1.6), (0, -4.2), (5.0, 1.6), (3.3, 3.4), (0, -0.4), (-3.3, 3.4)))
        return _box(4.8, 1.25, 0.2, 0, 4.4)
    flat = e.tilt if abs(e.tilt) > 0.2 else 0.0
    return bitfine._lidded(Eye(e.w * 0.86, e.h * 1.3, e.top * 1.3, flat, 0.0, e.low * 1.3, 0.0, e.y, 0.5, e.thick), side)


class TabHead(Drawing):
    tint: Colour | None = MINT
    glass, eye = staticmethod(_pane), staticmethod(_cursor)

    def helmet(self, wide: float) -> tuple[QPainterPath, ...]:
        c, s = self.head_way
        return _tabbed(wide, round(TAB * c, 1), round(TAB_HALF * math.hypot(c, 0.9 * s), 1))

    def second(self, p: QPainter) -> None:
        """The tab behind: lower, and in the shade."""
        c, s = self.head_way
        at, half = 55 + NEXT * c, NEXT_HALF * math.hypot(c, 0.9 * s)
        self.on(p, self.head)
        box = _box(_tenth(half), 5.0, 2.8, _tenth(at), NEXT_TOP + 5)
        _line(p, box, 2.0, EDGE)
        _fill(p, box, _q(bitart.HELMET_SHADE))
        _fill(p, _beside(box, 0, 1.2), _q(bitart.HELMET_MID))

    def eyes(self, front: Round) -> list:
        return [(path, place, colour, False) for path, place, colour, _ in super().eyes(front)]

    def tip(self) -> tuple[float, float]:
        a = math.radians(self.f.antenna + self.f.bend)
        return 55 + self.turned(TAB + math.sin(a) * 9.6, head=True)[0], 14.5 - math.cos(a) * 9

    def stem(self, p: QPainter) -> tuple[float, float]:
        self.second(p)
        (x, y), foot = self.tip(), 55 + self.turned(TAB, head=True)[0]
        self.on(p, self.head)
        stem = QPainterPath(QPointF(foot, 16))
        stem.quadTo(QPointF(foot + (x - foot) * 0.18, 16 - (16 - y) * 0.55), QPointF(x, y + 1))
        _line(p, stem, 4.4, EDGE)
        _line(p, stem, 2.6, _q(bitart.HELMET_SHADE))
        return x, y

    def antenna(self, p: QPainter) -> None:
        x, y = self.stem(p)
        _disc(p, x, y, 5.3, EDGE)
        _disc(p, x, y, 4.5, _q(self.lit[bitart.BEACON_RIM]))
        _disc(p, x, y, 3.7, _q(self.lit[bitart.BEACON_LIGHT]))
        _disc(p, x - 1.3, y - 1.4, 1.25, _q(self.lit[bitart.BEACON_SHINE]), 1.05)


# --- B: of pixels ---

UNIT = 3.0


@functools.lru_cache(maxsize=1024)
def _steps(hx: float, hy: float, x: float = 0.0, y: float = 0.0, cuts: tuple[int, ...] = (2, 1), u: float = UNIT) -> QPainterPath:
    """A box whose corners are steps of squares: how many each row leaves out."""
    n, corner = len(cuts), []
    for row, cut in enumerate(cuts):  # from the top edge down its left corner
        corner += [(cut * u, row * u), (cut * u, (row + 1) * u)]
    corner.append((0.0, n * u))
    left, right, top, foot = x - hx, x + hx, y - hy, y + hy
    return _shape([(left + a, top + b) for a, b in reversed(corner)] + [(right - a, top + b) for a, b in corner]
                  + [(right - a, foot - b) for a, b in reversed(corner)] + [(left + a, foot - b) for a, b in corner])


@functools.lru_cache(maxsize=256)
def _stepped(wide: float) -> tuple[QPainterPath, ...]:
    made = _steps(wide, 20, 55, 40)
    return made, _beside(made, -1.8, -4.6), _beside(made, -0.8, -2.2), _beside(made, 0.5, 1.5)


@functools.lru_cache(maxsize=256)
def _block(wide: float) -> tuple[QPainterPath, ...]:
    made = _steps(wide, 6.5, 55, 66, (1,), 3.0)
    return made, _beside(made, 0, -4.2), made.intersected(_box(30, 1.6, 0.2, 55, 59.4))


@functools.lru_cache(maxsize=512)
def _screen(turn: float) -> tuple[QPainterPath, ...]:
    glass = Round(35, bitart.HEAD_DEPTH, turn).laid(_steps(26, 13, 55, 41.5, (1,)))
    shine = Round(35, bitart.HEAD_DEPTH, turn).laid(_box(2, 2, 0.01, 39, 34.5))
    return glass, _beside(glass, 0, 1.1), _beside(glass, 0, -0.9), shine, Round(35, bitart.HEAD_DEPTH, turn).laid(_box(2, 2, 0.01, 35, 38.5))


@functools.lru_cache(maxsize=128)
def _boot(wide: float) -> tuple[QPainterPath, ...]:
    made = _shape(((-wide, 3.2), (-wide, 0), (-wide + 2.8, 0), (-wide + 2.8, -2), (wide - 2.8, -2), (wide - 2.8, 0), (wide, 0), (wide, 3.2)))
    return made, _beside(made, 0, -1.5), made.intersected(_box(wide * 0.5, 0.8, 0.01, 0, -1.2))


@functools.lru_cache(maxsize=1024)
def _squares(e: Eye, side: int) -> QPainterPath:
    """An eye of squares: glad and shut ones in three steps, the open one with its corners left out."""
    if e.thick > 1:
        rise = -2.8 if e.bow > 0 else 2.8
        made = QPainterPath()
        for x, y in ((-3.9, 0.0), (0.0, rise), (3.9, 0.0)):
            made.addPath(_box(2.1, 1.7, 0.01, x, y + (0.5 if e.bow > 0 else 1.5)))
        return made
    flat = e.tilt if abs(e.tilt) > 0.2 else 0.0
    whole = bitfine._lidded(Eye(e.w, e.h * 1.1, e.top * 1.1, flat, 0.0, e.low * 1.1, 0.0, e.y, 0.05, e.thick), side)
    return whole.intersected(_steps(e.w, e.h * 1.1, 0, e.y, (1,), 1.6)) if e.h > 3 else whole


class Pixels(Drawing):
    tint: Colour | None = FROST
    helmet, torso, glass, shoe_shape, eye = map(staticmethod, (_stepped, _block, _screen, _boot, _squares))

    @staticmethod
    def small(part: str) -> tuple[QPainterPath, ...]:
        made = _box(3.5, 3.5, 0.01) if part == "hand" else _steps(4.6, 6.0, 0, 0, (1,), 2.0)
        return made, made.intersected(made.translated(-0.9, -1.1)) if part == "hand" else _beside(made, -0.7, -1.6)

    def antenna(self, p: QPainter) -> None:
        x, y = self.tip()
        self.on(p, self.head)
        for wide, colour in ((4.6, EDGE), (2.8, _q(bitart.HELMET_SHADE))):
            _line(p, _path((55, 21), (55, 16.5), (x, 16.5), (x, y)), wide, colour)
        for half, colour in ((5.2, EDGE), (4.4, _q(self.lit[bitart.BEACON_RIM])), (3.5, _q(self.lit[bitart.BEACON_LIGHT]))):
            _fill(p, _box(half, half, 0.01, x, y), colour)
        _fill(p, _box(1.1, 1.1, 0.01, x - 1.6, y - 1.6), _q(self.lit[bitart.BEACON_SHINE]))

    def head_and_face(self, p: QPainter) -> None:
        super().head_and_face(p)
        self.on(p, self.head)
        for x, y, half in ((33.5, 19.0, 2.0), (39.5, 13.0, 1.6)):  # two that came loose from its corner
            at = 55 + self.turned(x, head=True)[0]
            _line(p, _box(half, half, 0.01, at, y), 1.4, EDGE)
            _fill(p, _box(half, half, 0.01, at, y), _q(bitart.HELMET))


# --- C: the little mancer ---

class Mancer(TabHead):
    """The tab for a head, a short cape, and its antenna a wand."""
    tint = LILAC
    wind = 0.0  # how hard its cape is blown back, 0 to 1
    wave = 0.0

    def cape(self, p: QPainter) -> None:
        c, s = self.body_way
        top, foot = 55 + self.turned(0, -7)[0], 55 + self.turned(0, -11 - 15 * self.wind)[0]
        above, below = 15.5 * abs(c) + 5 * abs(s), (33 + 2 * self.wind) * abs(c) + 9 * abs(s)
        low = 74.0 + 5 * self.wind * abs(c) - 5 * self.wind * abs(s)
        made = QPainterPath(QPointF(top - above, 59.5))
        made.cubicTo(top - above - 4, 65, foot - below, 67, foot - below, low)
        n = 4
        for i in range(n):  # its hem in folds
            a, b = foot - below + 2 * below * i / n, foot - below + 2 * below * (i + 1) / n
            deep = (3.0 if i % 2 == 0 else -1.4) + 2.4 * self.wind * math.sin(self.wave + i * 1.7)
            made.quadTo((a + b) / 2, low + deep, b, low + (1.2 * math.sin(self.wave + i) * self.wind if i < n - 1 else 0))
        made.cubicTo(foot + below, 67, top + above + 4, 65, top + above, 59.5)
        made.closeSubpath()
        self.on(p, self.body)
        _line(p, made, 2.2, EDGE)
        _fill(p, made, _q(CAPE if c < 0 or abs(s) > 0.6 else _mix(CAPE, CAPE_DARK, 0.45)))
        for i in (1, 3):
            a = foot - below + 2 * below * i / n
            _line(p, _path((top + (a - foot) * 0.55, 63.5), (a, low - 0.6)), 1.3, _q(CAPE_DARK))
        _fill(p, _beside(made, 0, -1.7).intersected(_box(60, 4.5, 0.01, 55, low + 1.5)), _q(CAPE_LIT))

    def under(self, p: QPainter, k: float = 1.0, jet: Jet | None = None, shadow: bool = True) -> None:
        super().under(p, k, None, shadow)
        self.begin(p, k)
        if self.body_way[0] >= 0:
            self.cape(p)
        if jet is not None:
            self.jetpack(p, jet, near=False)
        p.restore()

    def trunk(self, p: QPainter) -> None:
        super().trunk(p)
        if self.body_way[0] < 0:
            self.cape(p)
        self.on(p, self.body)
        across = Round(17.5, bitart.BODY_DEPTH, self.turn_body).across
        _line(p, _box(15 * across, 1.7, 1.2, 55, 61.4), 1.4, EDGE)
        _fill(p, _box(15 * across, 1.7, 1.2, 55, 61.4), _q(CAPE))
        _fill(p, _box(15 * across, 0.6, 0.4, 55, 60.5), _q(CAPE_LIT))

    def antenna(self, p: QPainter) -> None:
        x, y = self.stem(p)

        def star(far: float, near: float) -> QPainterPath:
            return _shape((x + (far, near)[i % 2] * math.sin(i * math.pi / 4), y - (far, near)[i % 2] * math.cos(i * math.pi / 4)) for i in range(8))

        _line(p, star(7.4, 3.5), 2.0, EDGE)
        _fill(p, star(7.4, 3.5), _q(self.lit[bitart.BEACON_LIGHT]))
        _fill(p, star(3.4, 1.7), _q(self.lit[bitart.BEACON_SHINE]))


LOOKS: dict[str, type[Drawing]] = {"now": Drawing, "A": TabHead, "B": Pixels, "C": Mancer}


def paint(p: QPainter, look: str, frame: bitart.Frame, k: float = 1.0, *, jet: Jet | None = None, shadow: bool = True,
          wind: float = 0.0, wave: float = 0.0) -> None:
    kind = LOOKS[look]
    with painted(getattr(kind, "tint", None)):
        drawing = kind(frame.pose)
        if isinstance(drawing, Mancer):
            drawing.wind, drawing.wave = wind, wave
        drawing.under(p, k, jet, shadow)
        drawing.figure(p, k)
        drawing.over(p, k, jet, frame.effects)


