"""Other looks for Bit, to choose from (a trial: nothing in the window uses them). The same Bit each time, its measures, its
poses and its moves (bitfine.Drawing): only the outline of its parts, its eyes and its paint are others."""

from __future__ import annotations

import contextlib
import functools
import math
from collections.abc import Iterator
from dataclasses import dataclass, replace

from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QTransform

from .. import bitart
from ..bitart import Arm, Colour, Pose, _mix
from . import bitfine
from .bitfine import (
    EDGE,
    EYES,
    Drawing,
    Eye,
    Fine,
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
    fine,
)

CAPE, CAPE_DARK, CAPE_LIT = (104, 88, 190), (70, 58, 140), (140, 124, 224)
WHITES = ("HELMET", "HELMET_MID", "HELMET_SHADE", "RIM", "BODY", "BODY_SHADE", "PANEL", "LIMB", "LIMB_SHADE")
MINT = (206, 238, 224)
FROST = (190, 214, 240)
LILAC = (220, 214, 246)


@dataclass(frozen=True)
class Suit:
    """The colours of a necromancer: its body's tint, its cape (its ground, its folds, its hem), the spirit's light, its
    staff, the line round every part, and its eyes."""
    body: Colour | None = LILAC
    cape: tuple[Colour, Colour, Colour] = (CAPE, CAPE_DARK, CAPE_LIT)
    spirit: Colour = (150, 250, 205)  # paler than the green of a turn that is over
    bone: tuple[Colour, Colour] = ((226, 218, 200), (164, 152, 140))
    edge: tuple[int, int, int, int] | None = None
    eye: Colour | None = None


GREEN, VIOLET = (150, 250, 205), (200, 160, 255)
SUITS = {
    "R1": Suit(),
    "R2": Suit(None, ((92, 76, 176), (60, 48, 124), (132, 114, 216))),
    "R3": Suit((246, 234, 210), ((122, 62, 112), (82, 38, 78), (166, 96, 152))),
    "R4": Suit((92, 98, 112), edge=(176, 184, 204, 235)),
    "R5": Suit(None, ((24, 104, 108), (14, 66, 72), (64, 156, 156)), VIOLET),
    "R6": Suit((244, 243, 236), ((66, 72, 128), (42, 46, 88), (128, 220, 190))),
    "R6+": Suit((244, 243, 236), ((86, 90, 164), (50, 53, 108), (134, 232, 196))),  # its cape seen on Space's ground too
}


@contextlib.contextmanager
def painted(tint: Colour | Suit | None) -> Iterator[None]:
    """Its white parts in another tint while this lasts, or all of it in a suit."""
    suit = tint if isinstance(tint, Suit) else None
    white = suit.body if suit else tint
    was = {name: getattr(bitart, name) for name in (*WHITES, "EYE")}
    own = {name: globals()[name] for name in ("CAPE", "CAPE_DARK", "CAPE_LIT", "SPIRIT", "BONE", "BONE_SHADE", "EDGE")}
    try:
        for name in WHITES if white else ():
            setattr(bitart, name, tuple(min(255, round(a * b / 240)) for a, b in zip(was[name], white, strict=True)))
        if suit:
            globals().update(zip(own, (*suit.cape, suit.spirit, *suit.bone, own["EDGE"]), strict=True))
            bitart.EYE = suit.eye or was["EYE"]
            if suit.edge:
                globals()["EDGE"] = bitfine.EDGE = QColor(*suit.edge)
        yield
    finally:
        for name, colour in was.items():
            setattr(bitart, name, colour)
        globals().update(own)
        bitfine.EDGE = own["EDGE"]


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
    tint: Colour | Suit | None = MINT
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
    hem, low, collar = 33.0, 74.0, False  # half its cape's width and how far down it goes; whether its collar stands up
    wind = 0.0  # how hard its cape is blown back, 0 to 1
    wave = 0.0

    def cape(self, p: QPainter) -> None:
        c, s = self.body_way
        top, foot = 55 + self.turned(0, -7)[0], 55 + self.turned(0, -11 - 15 * self.wind)[0]
        above, below = 15.5 * abs(c) + 5 * abs(s), (self.hem + 2 * self.wind) * abs(c) + 9 * abs(s)
        low = self.low + 5 * self.wind * abs(c) - 5 * self.wind * abs(s)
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
        if self.collar:  # it stands up behind the head and out past it, under the ears
            up = 45 * abs(c) + 24 * abs(s)
            stands = _shape(((top - above, 68), (top - up + 5, 60), (top - up, 46), (top - up + 14, 51), (top + up - 14, 51), (top + up, 46), (top + up - 5, 60), (top + above, 68)))
            _line(p, stands, 2.2, EDGE)
            _fill(p, stands, _q(CAPE))
            _fill(p, _beside(stands, 0, 1.5), _q(CAPE_LIT))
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
        self.antenna_star(p)

    def antenna_star(self, p: QPainter) -> None:
        x, y = self.stem(p)

        def star(far: float, near: float) -> QPainterPath:
            return _shape((x + (far, near)[i % 2] * math.sin(i * math.pi / 4), y - (far, near)[i % 2] * math.cos(i * math.pi / 4)) for i in range(8))

        _line(p, star(7.4, 3.5), 2.0, ROUND_LIGHT)
        _fill(p, star(7.4, 3.5), _q(self.lit[bitart.BEACON_LIGHT]))
        _fill(p, star(3.4, 1.7), _q(self.lit[bitart.BEACON_SHINE]))


# --- the necromancer, in three doses ---

SPIRIT: Colour = Suit.spirit
ROUND_LIGHT = QColor(14, 17, 23, 185)  # round what burns: dark in every suit
BONE, BONE_SHADE = (226, 218, 200), (164, 152, 140)
HELD = Arm("bent", to=(99.0, 66.0), elbow=(87.0, 70.5))  # the arm with the staff, down
RAISED = Arm("bent", to=(97.0, 25.0), elbow=(99.0, 52.0))  # and up
BELOW, ABOVE = 10.5, 33.0  # how far its staff goes below the hand and above it
FLAME = ("..#..", ".##..", ".###.", ".#o#.", "..o..")  # its spirit, in squares
SQUARE = 2.7


def holding(pose: Pose) -> Fine:
    """The pose with the staff in its right hand where that arm only hangs: to be asked for (bitbody.Body.step), not drawn over."""
    pose = fine(pose)
    return replace(pose, right=HELD) if pose.right.kind == "hang" and pose.prop is None else pose


def raising(k: float, t: float = 0.0) -> Fine:
    """The staff going up (k from 0, down, to 1, up) and held there, t seconds in: it looks up at it and leans into it."""
    k = max(0.0, min(1.0, k))
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = HELD.elbow, RAISED.elbow, HELD.to, RAISED.to
    arm = Arm("bent", to=(cx + (dx - cx) * k + 5 * math.sin(math.pi * k), cy + (dy - cy) * k), elbow=(ax + (bx - ax) * k, ay + (by - ay) * k))
    return Fine(right=arm, left=Arm(angle=8 + 44 * k + 3 * k * math.sin(t * 5)), tilt=-5 * k, lean=-3 * k, head_y=-1.5 * k,
                look=(2.5 * k, -2.4 * k), lids=(EYES["open"].to(EYES["focused"], 0.52 * k),) * 2,
                beacon=0.6 + 0.4 * k, chest=0.6 + 0.4 * k)


class Spirit(Mancer):
    """N1: the light of its lamps a spirit's, not orange; a red one stays red."""
    staff = False

    def __init__(self, pose: Pose) -> None:
        pose = fine(pose)
        super().__init__(replace(pose, beacon_colour=SPIRIT if pose.beacon_colour == bitart.ACCENT else pose.beacon_colour,
                                 chest_colour=SPIRIT if pose.chest_colour == bitart.ACCENT else pose.chest_colour))

    def wand(self) -> tuple[QPointF, QTransform]:
        """Where its magic comes from, in the design coordinates of a part, and that part: its antenna's star."""
        return QPointF(*self.tip()), self.head


class Staffed(Spirit):
    """N2: a staff in its hand, a larger cape with its collar up."""
    hem, low, collar, staff = 39.0, 76.0, True, True

    def ahead(self, side: int, arm: Arm) -> float:
        return 20.0 if side > 0 and self.f.prop is None and arm.kind != "hang" else super().ahead(side, arm)

    def wand(self) -> tuple[QPointF, QTransform]:
        """The middle of the flame on its staff; its antenna's star while its hands are full."""
        if self.f.prop is not None or self.f.right.kind == "hang":
            return super().wand()
        (x, y), a = self.hand(), self.slant()
        far = ABOVE + 6.5
        return QPointF(x + math.sin(a) * far, y - math.cos(a) * far), self.body

    def hand(self) -> tuple[float, float]:
        _, (x, y) = bitfine.limb(1, self.f.right, self.f)
        return 55 + self.turned(x - 55, 20.0)[0], y

    def slant(self) -> float:
        """The higher the hand the more it leans out."""
        return math.radians(max(0.0, min(14.0, (66.0 - self.hand()[1]) * 0.34))) * (1 if self.body_way[0] >= 0 else -1)

    def staff_shape(self, p: QPainter) -> None:
        """The staff, its hand at the origin."""
        for wide, colour in ((5.4, EDGE), (3.2, _q(BONE_SHADE)), (1.6, _q(BONE))):
            _line(p, _path((0, BELOW), (0, -ABOVE + 2)), wide, colour)
            _line(p, _path((-3.2, -ABOVE + 0.2), (0, -ABOVE + 2.6), (3.2, -ABOVE + 0.2)), wide * 0.86, colour)
        squares = [(at, row, mark) for row, line in enumerate(FLAME) for at, mark in enumerate(line) if mark != "."]
        for grown, dark in ((1.1, True), (0.0, False)):
            for at, row, mark in squares:
                box = _box(SQUARE / 2 + grown, SQUARE / 2 + grown, 0.01, (at - 2) * SQUARE, -ABOVE - 1.6 + (row - 4) * SQUARE)
                _fill(p, box, ROUND_LIGHT if dark else _q(_mix(SPIRIT, (255, 255, 255), 0.8) if mark == "o" else SPIRIT))

    def arm(self, p: QPainter, side: int) -> None:
        if side > 0 and self.f.prop is None and self.f.right.kind != "hang":
            (x, y), a = self.hand(), self.slant()
            self.on(p, QTransform().translate(x, y).rotate(math.degrees(a)) * self.body)
            self.staff_shape(p)
        super().arm(p, side)

    def light(self, p: QPainter) -> None:
        super().light(p)
        at, part = self.wand()
        if part is self.body:
            self.on(p, part)
            bitfine._glow(p, at.x(), at.y(), 12.0, SPIRIT, 90)


@functools.lru_cache(maxsize=4)
def _socket(grown: float) -> QPainterPath:
    """The head of the staff: a small tab, open inside, about its middle."""
    return _box(6.4 + grown, 6.6 + grown, 1.4 + grown, 0, 1.2).united(_box(3.4 + grown, 2.4 + grown, 1.2 + grown, -3.0, -6.4)).simplified()


class Tidy(Staffed):
    """N2, tidied: its cape from the shoulders to the knees, its collar round the neck, a small tab for the head
    of its staff and the flame, a cursor, in it."""
    hem, low = 35.0, 73.5

    def hem_line(self, a: float, b: float, low: float) -> list[tuple[float, float]]:
        """The cape's lower edge from a to b in soft folds."""
        n = 32
        return [(a + (b - a) * i / n, low + (1.5 + 1.5 * self.wind) * math.sin(self.wave + i / n * 11)) for i in range(n + 1)]

    def cape(self, p: QPainter) -> None:
        c, s = self.body_way
        top, foot = 55 + self.turned(0, -5)[0], 55 + self.turned(0, -8 - 19 * self.wind)[0]
        above, below = 21 * abs(c) + 8 * abs(s), (self.hem + 2 * self.wind) * abs(c) + 11 * abs(s)
        low = self.low + 3 * self.wind * abs(c) - 5 * self.wind * abs(s)
        made = QPainterPath(QPointF(top - above, 60))
        made.cubicTo(top - above - 6, 62, foot - below, 66, foot - below, low)
        for at in self.hem_line(foot - below, foot + below, low):
            made.lineTo(*at)
        made.lineTo(foot + below, low)
        made.cubicTo(foot + below, 66, top + above + 6, 62, top + above, 60)
        made.closeSubpath()
        self.on(p, self.body)
        _line(p, made, 2.2, EDGE)
        _fill(p, made, _q(CAPE if c < 0 or abs(s) > 0.6 else _mix(CAPE, CAPE_DARK, 0.35)))
        for share in (-0.62, 0.62):
            _line(p, _path((top + above * share, 63.5), (foot + below * share, low - 1.5)), 1.4, _q(CAPE_DARK))
        _fill(p, _beside(made, 0, -1.8).intersected(_box(70, 6, 0.01, 55, low + 1)), _q(CAPE_LIT))

    def trunk(self, p: QPainter) -> None:
        Drawing.trunk(self, p)
        if self.body_way[0] < 0:
            self.cape(p)

    def neck(self, p: QPainter) -> None:
        """The collar lying round the neck, its ends curled up. Its lamp under it is the clasp: another there was not seen at its own size."""
        self.on(p, self.body)
        w = 25.5 * math.hypot(self.body_way[0], 0.62 * self.body_way[1])
        made = QPainterPath(QPointF(55 - w - 2.5, 56.5))
        made.cubicTo(55 - w, 61, 55 - w * 0.6, 63.2, 55, 64.6)
        made.cubicTo(55 + w * 0.6, 63.2, 55 + w, 61, 55 + w + 2.5, 56.5)
        made.lineTo(55 + w * 0.8, 55)
        made.lineTo(55 - w * 0.8, 55)
        made.closeSubpath()
        _line(p, made, 1.8, EDGE)
        _fill(p, made, _q(CAPE))
        _fill(p, _beside(made, 0, -1.3), _q(CAPE_LIT))

    def head_and_face(self, p: QPainter) -> None:
        self.neck(p)
        super().head_and_face(p)

    def staff_shape(self, p: QPainter) -> None:
        middle = -ABOVE - 6.5
        for wide, colour in ((5.4, EDGE), (3.2, _q(BONE_SHADE)), (1.6, _q(BONE))):
            _line(p, _path((0, BELOW), (0, -ABOVE + 3)), wide, colour)
        p.translate(0, middle)
        _fill(p, _socket(1.2), EDGE)
        _fill(p, _socket(0.0), _q(BONE))
        _fill(p, _box(4.3, 4.6, 0.4, 0, 1.2), _q(bitart.VISOR))
        _fill(p, _box(3.2, 4.0, 0.2, 0, 1.4), _q(SPIRIT))
        _fill(p, _box(1.3, 1.8, 0.1, 0, 2.6), _q(_mix(SPIRIT, (255, 255, 255), 0.8)))


class Worn(Tidy):
    """The same, old: its hem in steps and something of the spirit in its eyes (squares cut in its staff only
    made a dashed line of it at its own size)."""
    STEPS = (0, 1, 1, 0, 2, 1, 0, 1, 2, 1, 0, 0, 1, 2, 0, 1)

    def hem_line(self, a: float, b: float, low: float) -> list[tuple[float, float]]:
        made, n = [], max(4, round((b - a) / 4.4))
        for i in range(n):
            y = low + 2.6 * self.STEPS[i % len(self.STEPS)] - 1.5 + 1.4 * self.wind * math.sin(self.wave + i * 0.9)
            made += [(a + (b - a) * i / n, y), (a + (b - a) * (i + 1) / n, y)]
        return made

    def eyes(self, front: Round) -> list:
        soft = _q(_mix(bitart.EYE, SPIRIT, 0.45))
        return [(path, place, soft if colour == _q(bitart.EYE) else colour, dot) for path, place, colour, dot in super().eyes(front)]


GHOST = (21.0, 24.0)  # design pixels: 11 or so of the window's
FLARE = ("..#..", "..#..", ".#o#.", "##o##", "#oOo#", ".oOo.")  # its flame: # its edge, o its light, O its heart


class Sly(Staffed):
    """K1: the staff grown, not turned, its flame open in two horns; the collar a collar, the cape with its inside seen."""
    tint = SUITS["R6+"]
    hem = 38.0
    border = 2.7  # how much of its hem is in the spirit's light

    def __init__(self, pose: Pose) -> None:
        super().__init__(pose)
        self.up = max(0.0, min(1.0, (60.0 - self.f.right.to[1]) / 35)) if self.f.right.kind == "bent" else 0.0  # its staff raised

    def hem_line(self, a: float, b: float, low: float) -> list[tuple[float, float]]:
        n = 36
        return [(a + (b - a) * i / n, low + (1.8 + 1.4 * self.wind) * math.sin(self.wave + 0.6 + i / n * 12.5)) for i in range(n + 1)]

    def cape(self, p: QPainter) -> None:
        c, s = self.body_way
        wind, lining = self.wind, _mix(CAPE_DARK, SPIRIT, 0.07)
        top, foot = 55 + self.turned(0, -5)[0], 55 + self.turned(0, -10 - 17 * wind)[0]
        above, below = 19 * abs(c) + 7 * abs(s), (self.hem + 2 * wind) * abs(c) + 11 * abs(s)
        low = 74.5 + 4 * wind * abs(c) - 5 * wind * abs(s)
        self.on(p, self.body)
        self.upright(p, top, c, s, lining)
        edge = self.hem_line(foot - below, foot + below, low)
        made = QPainterPath(QPointF(top - above, 59.5))
        made.cubicTo(top - above - 7, 62.5, foot - below, 66, foot - below, low)
        for at in edge:
            made.lineTo(*at)
        made.lineTo(foot + below, low)
        made.cubicTo(foot + below, 66, top + above + 7, 62.5, top + above, 59.5)
        made.closeSubpath()
        inside = c >= 0 and abs(s) < 0.6  # facing you: its inside is behind the body, its outside folded over at both edges
        _line(p, made, 2.2, EDGE)
        _fill(p, made, _q(lining if inside else CAPE))
        if inside:
            for side in (-1, 1):
                fold = QPainterPath(QPointF(top + side * above * 0.7, 59.5))
                fold.quadTo(foot + side * below * 0.72, 64, foot + side * below * 0.66, low + 6)
                fold.lineTo(foot + side * (below + 8), low + 6)
                fold.lineTo(foot + side * (below + 8), 59.5)
                fold.closeSubpath()
                _fill(p, made.intersected(fold), _q(CAPE))
        else:
            for share in (-0.35, 0.3):
                _line(p, _path((top + above * share, 63), (foot + below * share, low - 1)), 1.6, _q(CAPE_DARK))
        _fill(p, _beside(made, 0, -self.border).intersected(_box(80, 8, 0.01, 55, low + 1.5)), _q(CAPE_LIT))

    def upright(self, p: QPainter, top: float, c: float, s: float, lining: Colour) -> None:
        """The collar: up from the neck in a curve on either side, round the head's lower corners; its inside to you."""
        far, turned = 44.5 * abs(c) + 27 * abs(s), 1 if c >= 0 else -1
        for side in (-1, 1):
            half = QPainterPath(QPointF(top, 66))
            half.cubicTo(top + side * far * 0.8, 67, top + side * far * 1.04, 61, top + side * far, 43)
            half.cubicTo(top + side * far * 0.94, 46.5, top + side * far * 0.86, 48, top + side * far * 0.6, 48)
            half.lineTo(top, 52)
            half.closeSubpath()
            _line(p, half, 2.2, EDGE)
            _fill(p, half, _q(lining if turned > 0 else CAPE))
            _fill(p, _beside(half, -side * 2.6, -1.6), _q(CAPE))
            _fill(p, _beside(half, 0, 1.5).intersected(_box(20, 12, 0.01, top + side * (far - 6), 48)), _q(CAPE_LIT))

    def staff_shape(self, p: QPainter) -> None:
        stick = QPainterPath(QPointF(0.6, BELOW))
        stick.cubicTo(-2.6, -4, 3.4, -18, 0, -ABOVE + 2.5)
        horns = QPainterPath(QPointF(-3.6, -ABOVE - 5.5))
        horns.cubicTo(-7.6, -ABOVE - 1.0, -4.6, -ABOVE + 3.2, 0, -ABOVE + 3.0)
        horns.cubicTo(4.6, -ABOVE + 3.2, 7.6, -ABOVE - 1.0, 3.6, -ABOVE - 5.5)
        for wide, colour in ((5.4, EDGE), (3.2, _q(BONE_SHADE)), (1.6, _q(BONE))):
            _line(p, stick, wide, colour)
            _line(p, horns, wide * 0.8, colour)
        _line(p, _path((-1.6, -ABOVE + 6.2), (1.8, -ABOVE + 6.2)), 2.0, _q(CAPE_LIT))  # a turn of thread under it
        p.translate(0, -ABOVE - 6.5)
        size = 2.35 * (1 + 0.4 * self.up)
        tones = {"#": _mix(SPIRIT, (30, 150, 120), 0.35), "o": SPIRIT, "O": _mix(SPIRIT, (255, 255, 255), 0.8)}
        squares = [((at - 2) * size, (row - 2.9) * size, mark) for row, line in enumerate(FLARE) for at, mark in enumerate(line) if mark != "."]
        for grown in (1.0, 0.0):
            for x, y, mark in squares:
                _fill(p, _box(size / 2 + 0.05 + grown, size / 2 + 0.05 + grown, 0.01, x, y), ROUND_LIGHT if grown else _q(tones[mark]))


class Haunted(Sly):
    """K2: sweetly frightening: a torn hem, something of the spirit in its eyes, one small tooth when it smiles.
    (Two eyes in its flame were not seen at its own size.)"""
    border = 1.9
    RAGS = ((0.15, 4.6), (0.12, 0.2), (0.16, 3.4), (0.14, 1.0), (0.17, 4.2), (0.11, 0.0), (0.15, 5.0))  # each strip of its hem: how wide a share, how far down

    def hem_line(self, a: float, b: float, low: float) -> list[tuple[float, float]]:
        rags = self.RAGS if b - a > 40 else self.RAGS[:4]
        made, whole = [], sum(share for share, _ in rags)
        for i, (share, down) in enumerate(rags):
            wide, y = (b - a) * share / whole, low + down - 1.5 + 1.4 * self.wind * math.sin(self.wave + i * 1.3)
            made += [(a + (1.4 if i else 0), y - 1.6), (a + wide * 0.6, y + 1.4), (a + wide - 1.4, y - 0.4)]
            a += wide
            if i < len(rags) - 1:
                made.append((a, low - 7.5))  # a slit up to the next
        return made

    def eyes(self, front: Round) -> list:
        soft = _q(_mix(bitart.EYE, SPIRIT, 0.45))
        return [(path, place, soft if colour == _q(bitart.EYE) else colour, dot) for path, place, colour, dot in super().eyes(front)]

    def face(self, p: QPainter, front: Round) -> None:
        super().face(p, front)
        lids = self.f.lids or ((EYES["happy"],) * 2 if self.f.eyes == "happy" else ())
        if lids and all(e.thick > 1 and e.bow > 0 for e in lids):
            p.save()
            self.on(p, self.head)
            p.setClipPath(self.glass(round(self.f.turn * 2) / 2 % 360)[0])
            self.on(p, front.put(55, 48.6) * self.head)
            smile = QPainterPath(QPointF(-4.6, -0.6))
            smile.quadTo(0, 2.4, 4.6, -0.6)
            colour = _q(_mix(bitart.EYE, SPIRIT, 0.45))
            _line(p, smile, 1.5, colour)
            _fill(p, _shape(((0.9, 0.6), (4.1, -0.2), (2.7, 4.2))), _q((255, 255, 255)))
            p.restore()


class Attended(Haunted):
    """K3: with a small ghost about it: a closed tab's."""
    ghost = True

    def under(self, p: QPainter, k: float = 1.0, jet: Jet | None = None, shadow: bool = True) -> None:
        super().under(p, k, jet, shadow)
        self.begin(p, k)
        behind = -1 if self.f.turn >= 0 else 1
        self.on(p, QTransform.fromTranslate(0, -self.f.lift))
        shut = bool(self.f.lids) and self.f.lids[0].thick > 1 and self.f.lids[0].bow < 0
        ghost(p, 55 + behind * (57 + 5 * self.wind), (38 if shut else 27) + 2.2 * math.sin(self.wave), self.wave, shut, behind * 7)
        p.restore()


def ghost(p: QPainter, x: float, y: float, wave: float = 0.0, shut: bool = False, lean: float = 0.0) -> None:
    """The ghost of a closed tab, its middle there, in design pixels: a tab with its corner up, a hem that waves, two eyes."""
    wide, high = GHOST[0] / 2, GHOST[1] / 2
    p.save()
    p.translate(x, y)
    p.rotate(lean)
    made = QPainterPath(QPointF(-wide, high - 3))
    made.lineTo(-wide, -high + 2.5)
    made.quadTo(-wide, -high, -wide + 2.5, -high)
    made.lineTo(-0.5, -high)
    made.quadTo(1.6, -high, 1.6, -high + 4)
    made.lineTo(wide - 3, -high + 4)
    made.quadTo(wide, -high + 4, wide, -high + 7)
    made.lineTo(wide, high - 3)
    for i in range(3):  # three waves
        a = wide - 2 * wide * i / 3
        b = a - 2 * wide / 3
        made.quadTo((a + b) / 2, high + 5.0 + 0.8 * math.sin(wave * 2 + i), b, high - 3)
    made.closeSubpath()
    _line(p, made, 2.2, ROUND_LIGHT)
    _fill(p, made, _q(_mix(SPIRIT, (255, 255, 255), 0.68), 240))
    _fill(p, _beside(made, -1.6, -2.4), _q(_mix(SPIRIT, (90, 200, 170), 0.35), 240))
    for side in (-1, 1):
        _fill(p, _box(1.9, 0.8, 0.1, side * 3.9, 0.6) if shut else _box(1.35, 2.0, 1.0, side * 3.9, -0.4), _q(bitart.VISOR))
    p.restore()


@functools.lru_cache(maxsize=256)
def _hood(wide: float, peak: float) -> QPainterPath:
    """A hood round a head this wide, drawn up to a point over its tab."""
    w = wide + 5.4
    made = QPainterPath(QPointF(55 - w, 61))
    made.lineTo(55 - w, 37)
    made.cubicTo(55 - w, 20, peak - 13, 18, peak - 3.0, 6.5)
    made.quadTo(peak, 4.0, peak + 3.4, 6.5)
    made.cubicTo(peak + 12, 16.5, 55 + w, 12, 55 + w, 37)
    made.lineTo(55 + w, 61)
    made.quadTo(55, 61.5, 55 - w, 61)
    made.closeSubpath()
    return made


@functools.lru_cache(maxsize=512)
def _opening(turn: float) -> QPainterPath:
    made = QPainterPath(QPointF(22.6, 70))
    made.lineTo(22.6, 36)
    made.cubicTo(22.6, 20, 30, 12.0, 39.5, 12.0)
    made.cubicTo(60, 12.0, 87.4, 17, 87.4, 36)
    made.lineTo(87.4, 70)
    made.closeSubpath()
    return Round(35, bitart.HEAD_DEPTH, turn).laid(made)


class Hooded(Staffed):
    """N3: a hood over its tabs, its screen lit inside."""
    collar = False

    def ear(self, p: QPainter, x: float, edge: QColor) -> None:
        """Under the hood."""

    def stem(self, p: QPainter) -> tuple[float, float]:
        x, y = self.tip()
        self.on(p, self.head)
        return x, y

    def tip(self) -> tuple[float, float]:
        a = math.radians(self.f.antenna + self.f.bend)
        return 55 + self.turned(TAB + math.sin(a) * 8, head=True)[0], 7.5 - math.cos(a) * 7

    def antenna(self, p: QPainter) -> None:
        """The inside of the hood, and the tab behind; its star comes last (head_and_face)."""
        self.on(p, self.head)
        hood = self.hood()
        _line(p, hood, 2.2, EDGE)
        _fill(p, hood, _q(_mix(CAPE_DARK, (0, 0, 0), 0.55)))
        self.second(p)

    def hood(self) -> QPainterPath:
        c, s = self.head_way
        return _hood(_tenth(35 * math.hypot(c, bitart.HEAD_DEPTH * s)), _tenth(55 + TAB * c - 5 * s))

    def head_and_face(self, p: QPainter) -> None:
        super().head_and_face(p)
        self.on(p, self.head)
        turn = round(self.f.turn * 2) / 2 % 360
        cloth = self.hood()
        if Round(35, bitart.HEAD_DEPTH, turn).seen:
            cloth = cloth.subtracted(_opening(turn))
        _line(p, cloth, 1.4, EDGE)
        _fill(p, cloth, _q(CAPE))
        _fill(p, _beside(cloth, -2.6, -1.0), _q(_mix(CAPE, CAPE_DARK, 0.7)))
        _fill(p, _beside(cloth, 0.7, 1.5), _q(CAPE_LIT))
        self.antenna_star(p)


LOOKS: dict[str, type[Drawing]] = {"now": Drawing, "A": TabHead, "B": Pixels, "C": Mancer, "N1": Spirit, "N2": Staffed, "N2b": Tidy, "N2c": Worn, "N3": Hooded,
                                  "K1": Sly, "K2": Haunted, "K3": Attended}


NOW = "K1"  # the look asked for where none is named


def wand_tip(pose: Pose, look: str = "") -> QPointF:
    """Where its magic comes from in this pose, in Bit's own box (as bitfine.nozzles): its staff's flame, else its star."""
    kind = LOOKS[look or NOW]
    if not issubclass(kind, Spirit):
        raise TypeError(f"no magic in the look {look or NOW}")
    at, part = kind(pose).wand()
    at = part.map(at)
    return QPointF(bitfine.BOX[0] / 2 + (at.x() - 55) * bitfine.SX, bitfine.BOX[1] - 1 + (at.y() - bitart.GROUND) * bitfine.SY)


def paint(p: QPainter, look: str, frame: bitart.Frame, k: float = 1.0, *, jet: Jet | None = None, shadow: bool = True,
          wind: float = 0.0, wave: float = 0.0, suit: Suit | None = None) -> None:
    kind = LOOKS[look]
    with painted(suit or getattr(kind, "tint", None)):
        drawing = kind(frame.pose)
        if isinstance(drawing, Mancer):
            drawing.wind, drawing.wave = wind, wave
        drawing.under(p, k, jet, shadow)
        drawing.figure(p, k)
        drawing.over(p, k, jet, frame.effects)


