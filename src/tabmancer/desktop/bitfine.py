"""Bit as the window draws it: bitart's poses, measures and colours, in curves with smooth edges at the size it is
shown, by Qt's painter. The terminal draws the same poses pixel by pixel (bitart), and stays as it is.

It is the same Bit, drawn finer, with what the pixels had no room for: legs and shoes it stands on (UP), arms with
a soft elbow and white hands above the floor, lids over its two eyes (Eye), and the light of its lamps, its eyes and
its jetpack. Every pose of bitart's can be drawn; a Fine one says more (a foot turned, an eye half shut).

A picture (Sprite) is larger than Bit's own box (BOX, what the floors, the bubble and a carried card go by): flames,
light, a tall antenna and hanging legs reach out of it, by OVER (around gives the picture's place for a box). Which
of its pixels are Bit's own (a click is only for those) comes with it.

Painting is in three layers, so that a flame's flicker does not draw Bit again: what lies under it (its shadow, a jetpack
on its back), Bit itself, and what lies over it (light, a jetpack turned to you, Z's and sparks)."""

from __future__ import annotations

import functools
import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, fields

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import (
    QBitmap,
    QBrush,
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
    QRegion,
    QTransform,
)

from .. import bitart
from ..bitart import GROUND, Arm, Colour, Effect, Frame, Pose, _mix

CELL = (6, 12)  # the cell whose figure is as large as the window's Bit
BOX = bitart.size(CELL)  # 66 x 48: Bit's own box, its feet on the box's bottom
SX, SY = (side * bitart.SCALE for side in bitart.scale(CELL))  # pixels a design pixel, across and down
OVER = (16, 16, 16, 24)  # how far a picture reaches out of the box: left, top, right, bottom
UP = 4.4  # design pixels the body stands higher than bitart's, for its legs

EDGE = QColor(14, 17, 23, 185)  # the thin dark line round every part: it holds on a light ground too
PRESENT, RIBBON = (149, 117, 205), (255, 213, 79)  # the week's present
SOLID, NO_PEN, NO_BRUSH = Qt.PenStyle.SolidLine, Qt.PenStyle.NoPen, Qt.BrushStyle.NoBrush
ROUND, JOIN = Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin
PLUS = QPainter.CompositionMode.CompositionMode_Plus

Jet = tuple[float, int, int]  # how hard it burns, the frame (its flicker), the way it flies


# --- a pose, and what this drawing knows besides --------------------------------------------------

@dataclass(frozen=True)
class Eye:
    """One eye: half its width and height, how far its upper lid is down and its lower one up (from its middle; far
    off: open), each lid's slant (out from the nose) and bow, and how thick it stays when they meet."""
    w: float = 4.0
    h: float = 4.8
    top: float = -9.0
    tilt: float = 0.0
    bow: float = 0.0
    low: float = 9.0
    lbow: float = 0.0
    y: float = 0.0
    r: float = 2.2
    thick: float = 0.0

    def to(self, other: Eye, t: float) -> Eye:
        """On the way to another, t of it gone."""
        return Eye(*(a + (b - a) * t for a, b in zip(self.numbers(), other.numbers(), strict=True)))

    def numbers(self) -> tuple[float, ...]:
        return tuple(getattr(self, f.name) for f in fields(self))


EYES = {
    "open": Eye(),
    "wide": Eye(4.7, 6.1, r=2.9),
    "half": Eye(top=-0.6, tilt=0.10),
    "sleepy": Eye(4.3, top=0.4, tilt=0.09, bow=0.4),
    "blink": Eye(5.0, 1.0, y=1.9, r=1.0),
    "closed": Eye(4.6, 6.0, top=3.4, bow=-2.0, low=3.4, lbow=-2.0, r=0.8, thick=2.0),
    "happy": Eye(4.9, 6.0, top=-3.2, bow=4.6, low=0.2, lbow=4.6, r=1.0, thick=3.3),
    "squint": Eye(4.5, 4.8, top=-1.9, tilt=-0.06, low=2.3, lbow=0.2, r=1.7),
    "focused": Eye(4.3, 4.8, top=-2.2, tilt=-0.42, low=3.4),
    "worried": Eye(4.3, 5.2, top=-2.6, tilt=0.55, bow=0.3),
    "proud": Eye(4.6, 4.8, top=-1.3, tilt=0.05, bow=0.3, low=2.9, lbow=0.8, r=1.8),
    "small": Eye(3.4, 3.7, r=1.9),
    "big": Eye(4.6, 5.9, y=-0.5, r=2.6),
    "soft": Eye(4.3, 4.6, top=-1.5, tilt=0.05, bow=0.5, r=2.1),
}
SIGNS = ("heart", "star", "x", "dizzy", "surprised")  # eyes that are a sign: no lids
LOOKS = {"left": (-3.0, 0.0), "right": (3.0, 0.0), "up": (0.0, -3.0), "down": (0.0, 4.0)}  # eyes that are open, elsewhere


@dataclass(frozen=True)
class Fine(Pose):
    """A pose with what the window's Bit can do besides."""
    wide: float = 0.0  # how many times as wide (0: as its squash has it)
    hip: tuple[float, float] = (0.0, 0.0)  # the body off its place over the feet
    steps: tuple[float, float] = (0.0, 0.0)  # each foot ahead (+) or behind
    pitch: tuple[float, float] = (0.0, 0.0)  # each foot turned: toes up or heel up, degrees
    knees: float = 0.0  # legs pulled up in the air, 0 to 1
    lids: tuple[Eye, Eye] | None = None  # its two eyes (none: as eyes says)
    bend: float = 0.0  # the antenna's tip further than its foot, degrees
    dangle: bool = False  # sitting on an edge, its legs hanging over it...
    swing: tuple[float, float] = (0.0, 0.0)  # ...and swinging, degrees
    body: float | None = None  # the body's own turn, behind the head's (none: with it)
    lid: float = 0.0  # a present on the floor: how far its lid is off, 0 to 1


_POSE = tuple(f.name for f in fields(Pose))


def fine(pose: Pose) -> Fine:
    return pose if isinstance(pose, Fine) else Fine(**{name: getattr(pose, name) for name in _POSE})


# --- strokes and shapes ---------------------------------------------------------------------------

def _q(colour: Colour, alpha: float = 255) -> QColor:
    return QColor(*colour, max(0, min(255, round(alpha))))


def _path(*points: tuple[float, float]) -> QPainterPath:
    made = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        made.lineTo(*point)
    return made


def _shape(points: Iterable[tuple[float, float]]) -> QPainterPath:
    made = QPainterPath()
    made.addPolygon(QPolygonF([QPointF(*point) for point in points]))
    made.closeSubpath()
    return made


@functools.lru_cache(maxsize=512)
def _box(hx: float, hy: float, r: float, x: float = 0.0, y: float = 0.0) -> QPainterPath:
    """A rounded box, by half its sides."""
    made = QPainterPath()
    made.addRoundedRect(QRectF(x - hx, y - hy, 2 * hx, 2 * hy), r, r)
    return made


def _fill(p: QPainter, path: QPainterPath, colour: QColor | QLinearGradient | QBrush) -> None:
    p.setPen(NO_PEN)
    p.setBrush(colour)
    p.drawPath(path)


def _disc(p: QPainter, x: float, y: float, r: float, colour: QColor, ry: float | None = None) -> None:
    p.setPen(NO_PEN)
    p.setBrush(colour)
    p.drawEllipse(QPointF(x, y), r, r if ry is None else ry)


def _line(p: QPainter, path: QPainterPath, wide: float, colour: QColor) -> None:
    p.setPen(QPen(colour, wide, SOLID, ROUND, JOIN))
    p.setBrush(NO_BRUSH)
    p.drawPath(path)


def _tube(p: QPainter, path: QPainterPath, wide: float) -> None:
    """A limb: its dark line, its shaded side and the light along it."""
    _line(p, path, wide + 2.5, EDGE)
    _line(p, path, wide, _q(bitart.LIMB_SHADE))
    _line(p, path, wide * 0.54, _q(bitart.LIMB))


def _beside(path: QPainterPath, dx: float, dy: float) -> QPainterPath:
    """What of a shape is left beside itself moved so far: a rim of light, a shaded edge."""
    return path.subtracted(path.translated(dx, dy))


def _glow(p: QPainter, x: float, y: float, r: float, colour: Colour, alpha: float, ry: float | None = None) -> None:
    """Light round a lamp: strong at it, gone at r."""
    if alpha < 2:
        return
    soft = QRadialGradient(QPointF(0, 0), r)
    for at, part in ((0.0, 1.0), (0.22, 0.62), (0.5, 0.2), (0.78, 0.05), (1.0, 0.0)):
        soft.setColorAt(at, _q(colour, alpha * part))
    p.save()
    p.translate(x, y)
    if ry is not None:
        p.scale(1.0, ry / r)
    p.setPen(NO_PEN)
    p.setBrush(soft)
    p.drawEllipse(QPointF(0, 0), r, r)
    p.restore()


class Round:
    """What lies on the front (or the back) of a part as it turns: the head and the body are as deep as they are
    (bitart), and what is on them goes round with them, narrower the further it has gone."""

    def __init__(self, half: float, depth: float, turn: float, back: bool = False) -> None:
        a = math.radians(turn)
        self.half = half
        self.across = math.hypot(math.cos(a), depth * math.sin(a))  # as wide as this many times itself
        gone = math.atan2(depth * math.sin(a), math.cos(a)) if turn % 360 else 0.0
        if back:
            gone = math.atan2(math.sin(gone + math.pi), math.cos(gone + math.pi))
        self.gone = gone
        self.seen = abs(gone) < math.radians(134)

    def x(self, x: float) -> float:
        if not self.gone:
            return x
        at = math.asin(max(-1.0, min(1.0, (x - 55) / self.half))) + self.gone
        return 55 + self.half * self.across * math.sin(max(-math.pi / 2, min(math.pi / 2, at)))

    def put(self, x: float, y: float) -> QTransform:
        """For something small whose middle is at (x, y): moved there and as narrow as it is there."""
        if not self.gone:
            return QTransform.fromTranslate(x, y)
        narrow = max(0.0, (self.x(x + 2) - self.x(x - 2)) / 4)
        return QTransform(narrow, 0, 0, 1, self.x(x), y)

    def laid(self, path: QPainterPath) -> QPainterPath:
        """A large shape laid round it, point by point."""
        if not self.gone:
            return path
        made = QPainterPath()
        for part in path.toSubpathPolygons(QTransform.fromScale(4, 4)):
            made.addPolygon(QPolygonF([QPointF(self.x(at.x() / 4), at.y() / 4) for at in part]))
            made.closeSubpath()
        return made


@functools.lru_cache(maxsize=256)
def _helmet(wide: float) -> tuple[QPainterPath, ...]:
    """The helmet this wide, its shade in two steps and the light along its top."""
    made = _box(wide, 20, 9.6, 55, 40)
    return made, _beside(made, -1.8, -4.6), _beside(made, -0.8, -2.2), _beside(made, 0.5, 1.5)


@functools.lru_cache(maxsize=256)
def _trunk(wide: float) -> tuple[QPainterPath, ...]:
    made = _box(wide, 6.5, 4.6, 55, 66)
    return made, _beside(made, 0, -4.2), made.intersected(_box(30, 1.6, 0.2, 55, 59.4))


@functools.lru_cache(maxsize=512)
def _visor(turn: float) -> tuple[QPainterPath, ...]:
    """The glass on a head turned so far, its dark upper edge, its light lower one, and the shine across it."""
    front = Round(35, bitart.HEAD_DEPTH, turn)
    glass = front.laid(_box(25, 12.5, 6.8, 55, 41.5))

    def slant(x: float, wide: float) -> QPainterPath:
        return front.laid(_shape(((x, 28), (x + wide, 28), (x + wide - 10, 39), (x - 10, 39)))).intersected(glass)

    return glass, _beside(glass, 0, 1.1), _beside(glass, 0, -0.9), slant(38.2, 3.0), slant(42.6, 1.1)


@functools.lru_cache(maxsize=128)
def _shoe(wide: float) -> tuple[QPainterPath, ...]:
    made = QPainterPath(QPointF(-wide, 3.1))
    made.cubicTo(-wide, -2.6, wide, -2.6, wide, 3.1)
    made.quadTo(0, 3.5, -wide, 3.1)
    made.closeSubpath()
    return made, _beside(made, 0, -1.5), made.intersected(_box(wide * 0.62, 1.0, 0.9, 0, -0.4))


@functools.lru_cache(maxsize=1)
def _small() -> dict[str, tuple[QPainterPath, ...]]:
    """The small round parts, each about its own middle: a hand and an ear, with the light and shade on them."""
    hand, ear = QPainterPath(), QPainterPath()
    hand.addEllipse(QPointF(0, 0), 3.8, 3.8)
    lit = QPainterPath()
    lit.addEllipse(QPointF(-0.9, -1.1), 3.7, 3.7)
    ear.addEllipse(QPointF(0, 0), 4.7, 4.7)
    return {"hand": (hand, hand.intersected(lit)), "ear": (ear, _beside(ear, -0.7, -1.6))}


@functools.lru_cache(maxsize=1024)
def _lidded(e: Eye, side: int) -> QPainterPath:
    """An eye about its middle: a rounded box, and as much of it as its two lids leave."""
    top, low, n = [], [], 18
    for i in range(n + 1):
        u = -1 + 2 * i / n
        u = math.copysign(1 - (1 - abs(u)) ** 1.35, u)  # more points where it is round
        x = u * e.w
        inn = max(0.0, abs(x) - (e.w - e.r))
        half = (e.h - e.r + math.sqrt(max(0.0, e.r * e.r - inn * inn)) if e.h > e.r
                else e.h * math.sqrt(max(0.0, 1 - (inn / max(e.r, 0.01)) ** 2)))
        a = max(-half, e.top + e.tilt * x * side + e.bow * u * u)
        b = min(half, e.low + e.lbow * u * u)
        if e.thick and b - a < e.thick:  # shut: a line, thinner at its ends
            middle = (e.top + e.low) / 2 + e.bow * u * u
            t = e.thick / 2 * math.sqrt(max(0.0, 1 - max(0.0, (abs(u) - 0.72) / 0.28) ** 2))
            a, b = middle - t, middle + t
        elif b < a:
            a = b = (a + b) / 2
        top.append((x, e.y + a))
        low.append((x, e.y + b))
    return _shape(top + low[::-1])


@functools.lru_cache(maxsize=16)
def _sign(kind: str) -> QPainterPath:
    """An eye that is a sign, about its middle."""
    made = QPainterPath()
    if kind == "heart":
        made.moveTo(0, 5.4)
        made.cubicTo(-8.6, -0.6, -4.6, -7.4, 0, -2.6)
        made.cubicTo(4.6, -7.4, 8.6, -0.6, 0, 5.4)
        return made
    if kind == "star":
        return _shape(((6.2, 2.9)[i % 2] * math.sin(i * math.pi / 5), -(6.2, 2.9)[i % 2] * math.cos(i * math.pi / 5))
                      for i in range(10))
    if kind == "x":
        pen = QPainterPathStroker()
        pen.setWidth(2.4)
        pen.setCapStyle(ROUND)
        return pen.createStroke(_path((-3.5, -3.5), (3.5, 3.5))).united(
            pen.createStroke(_path((-3.5, 3.5), (3.5, -3.5))))
    ring, hole, dot = QPainterPath(), QPainterPath(), QPainterPath()
    ring.addEllipse(QPointF(0, 0), 4.8, 4.8)
    hole.addEllipse(QPointF(0, 0), 2.5, 2.5)
    dot.addEllipse(QPointF(0, 0), 1.1, 1.1)
    ring = ring.subtracted(hole)
    return ring.united(dot) if kind == "dizzy" else ring


def _tenth(value: float) -> float:
    return round(value, 1)


# --- Bit --------------------------------------------------------------------------------------------

def shoulder(side: int) -> tuple[float, float]:
    return 55 + side * 18.6, 63.6


def limb(side: int, arm: Arm, pose: Pose) -> tuple[tuple[float, float], tuple[float, float]]:
    """An arm's elbow and hand, as this Bit has them (its hands off the floor), before it turns."""
    if arm.kind == "hang":
        sx, sy = shoulder(side)
        a = math.radians(arm.angle)
        long, out = 5.4 if pose.sitting else 10.4, side * (1.6 + 2.2 * abs(math.sin(a)))
        hx, hy = sx + side * (math.sin(a) * long + 1.2), sy + math.cos(a) * long
        return ((sx + hx) / 2 + out * math.cos(a), (sy + hy) / 2 - abs(out) * math.sin(a) * 0.4), (hx, hy)
    _, elbow, hand = bitart._arm_points(side, arm)
    if pose.prop == "laptop" and arm.kind != "bent":  # its keys are on the floor
        return (elbow[0], elbow[1] + UP), (hand[0], hand[1] + UP)
    return elbow, hand


class Drawing:
    """One pose, laid out: where its legs, body and head are, for the layers to be painted from. The painter's
    origin is where its feet's middle stands, k pixels of the painter a pixel of the window's."""

    def __init__(self, pose: Pose) -> None:
        self.f = f = fine(pose)
        self.turn_body = f.turn if f.body is None else f.body
        self.head_way, self.body_way = _way(f.turn), _way(self.turn_body)
        wide = f.wide or 1 + (1 - f.squash) * 0.4
        # design coordinates, each part's own to the ground's
        squash = QTransform().translate(55, GROUND - f.lift).scale(wide, f.squash).translate(-55, -GROUND)
        drop = 3.0 + UP if f.sitting else 0.0
        self.legs = QTransform.fromTranslate(0, -f.lift)
        self.body = (QTransform().translate(55, 70).rotate(f.lean).translate(-55, -70)
                     * QTransform.fromTranslate(f.hip[0], f.hip[1] + drop - UP) * squash)
        self.head = QTransform().translate(55, 52 + f.head_y).rotate(f.tilt).translate(-55, -52) * self.body
        self.lit = bitart.lights(bitart.replace(f, beacon=0.35 + 0.65 * f.beacon, chest=0.35 + 0.65 * f.chest))
        # an arm in front of the body: reaching there, or on the side turned to you
        near = 0.0 if f.prop is not None else -7.5
        self.front = {side: self.turned(side * 20.5, 6.0 if arm.front else 0.0)[1] > near
                      for side, arm in ((-1, f.left), (1, f.right))}
        self.top = QTransform()

    def turned(self, x: float, z: float = 0.0, head: bool = False) -> tuple[float, float]:
        """A point this far across and ahead of the middle, as it turns: how far across, how near."""
        c, s = self.head_way if head else self.body_way
        return x * c + z * s, z * c - x * s

    def begin(self, p: QPainter, k: float) -> None:
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(SX * k, SY * k)
        p.translate(-55, -GROUND)
        self.top = p.transform()

    def on(self, p: QPainter, part: QTransform) -> None:
        p.setTransform(part * self.top)

    def where(self, part: str, k: float = 1.0) -> QPainterPath:
        """Where a part of it is seen from the front (PIECES), from its feet's middle, k times the window's size."""
        shape, on = _AREAS[part]
        return (getattr(self, on) * QTransform.fromTranslate(-55, -GROUND) * QTransform.fromScale(SX * k, SY * k)).map(shape())

    # --- the shapes another look has otherwise (bitlooks) ---

    helmet, torso, glass, shoe_shape, eye = map(staticmethod, (_helmet, _trunk, _visor, _shoe, _lidded))

    @staticmethod
    def small(part: str) -> tuple[QPainterPath, ...]:
        return _small()[part]

    # --- the layers ---

    def under(self, p: QPainter, k: float = 1.0, jet: Jet | None = None, shadow: bool = True) -> None:
        self.begin(p, k)
        f = self.f
        if shadow and not f.dangle:
            near = max(0.35, 1 - f.lift / 14)
            self.on(p, QTransform())
            _disc(p, 55 + f.hip[0] * 0.5, GROUND - 0.2, 23 * near, QColor(4, 6, 10, round(120 * near)), 1.7)
        if jet is not None:
            self.jetpack(p, jet, near=False)
        p.restore()

    def figure(self, p: QPainter, k: float = 1.0) -> None:
        self.begin(p, k)
        f = self.f
        for side in (-1, 1):
            if not self.front[side]:
                self.arm(p, side)
        if not f.sitting:
            for i, side in sorted(enumerate((-1, 1)), key=lambda leg: self.turned(leg[1] * 9)[1]):
                self.leg(p, i, side)
        self.trunk(p)
        if f.sitting:
            for i, side in enumerate((-1, 1)):
                self.hanging(p, i, side) if f.dangle else self.sitting(p, i, side)
        self.head_and_face(p)
        carried = f.prop in ("box", "present", "opened")  # its hands round what it carries, else what it holds before them
        if carried:
            self.prop(p)
        for side in (-1, 1):
            if self.front[side]:
                self.arm(p, side)
        if not carried:
            self.prop(p)
        p.restore()

    def over(self, p: QPainter, k: float = 1.0, jet: Jet | None = None, effects: Iterable[Effect] = (),
             light: bool = True) -> None:
        self.begin(p, k)
        if jet is not None:
            self.jetpack(p, jet, near=True)
        if light:
            p.setCompositionMode(PLUS)
            self.light(p)
        p.restore()
        paint_effects(p, effects, k)

    # --- its parts ---

    def ahead(self, side: int, arm: Arm) -> float:
        """How far before its body an arm is."""
        return 6.0 if arm.front else 0.0

    def arm(self, p: QPainter, side: int) -> None:
        f = self.f
        arm: Arm = f.left if side < 0 else f.right
        (sx, sy), ((ex, ey), (hx, hy)) = shoulder(side), limb(side, arm, f)
        ahead = self.ahead(side, arm)
        sx, ex, hx = (55 + self.turned(x - 55, ahead)[0] for x in (sx, ex, hx))
        fx, fy = ex + (hx - ex) * 0.45, ey + (hy - ey) * 0.45  # one soft bend through the elbow
        path = QPainterPath(QPointF(sx, sy))
        path.lineTo(sx + (ex - sx) * 0.55, sy + (ey - sy) * 0.55)
        path.quadTo(QPointF(ex, ey), QPointF(fx, fy))
        path.lineTo(hx, hy)
        self.on(p, self.body)
        _line(p, path, 7.3, EDGE)
        _disc(p, hx, hy, 5.1, EDGE)
        _line(p, path, 4.7, _q(bitart.LIMB_SHADE))
        _line(p, path, 2.6, _q(bitart.LIMB))
        if arm.kind != "hang" and f.prop is None and hy < 55:  # a hand held up: its thumb
            far = math.hypot(hx - fx, hy - fy) or 1.0
            ux, uy = (hx - fx) / far, (hy - fy) / far
            tx, ty = hx + uy * side * 3.4 + ux * 0.6, hy - ux * side * 3.4 + uy * 0.6
            _disc(p, tx, ty, 2.8, EDGE)
            _disc(p, tx, ty, 1.7, _q(bitart.HELMET_MID))
        hand, lit = self.small("hand")
        p.translate(hx, hy)
        _fill(p, hand, _q(bitart.HELMET_MID))
        _fill(p, lit, _q(bitart.RIM))

    def leg(self, p: QPainter, i: int, side: int) -> None:
        """From the hip to a shoe on the floor: the hip goes with the body, the shoe stays where it stands."""
        f = self.f
        _, sn = self.body_way
        flat = abs(sn)
        raised, knees = (f.left_foot, f.right_foot)[i], max(f.knees, 1.0) if f.tucked else f.knees
        across = 55 + self.turned(side * 8.6)[0]
        hip = self.body.map(QPointF(across, 70.0))
        toe = 55 + self.turned(side * 10.4, 1.5)[0] + f.steps[i] + (hip.x() - across) * knees
        y = 74.3 - raised - f.lift - knees * 1.6
        heel = QPointF(toe - self.turned(side * 1.6)[0] * 0.6, y)
        path = QPainterPath(hip)
        path.quadTo(QPointF((hip.x() + heel.x()) / 2 + side * 0.6 * (1 - flat) + 1.2 * sn, (hip.y() + y) / 2), heel)
        self.on(p, QTransform())
        _tube(p, path, 5.4)
        self.shoe(p, QTransform(), toe + 1.6 * sn, y, f.pitch[i] + knees * 10 * side * (1 - flat),
                  6.8 * abs(self.body_way[0]) + 6.2 * flat)

    def shoe(self, p: QPainter, part: QTransform, x: float, y: float, turn: float, wide: float) -> None:
        self.on(p, QTransform().translate(x, y + 3.2).rotate(turn).translate(0, -3.2) * part)
        shoe, sole, lit = self.shoe_shape(_tenth(wide))
        _line(p, shoe, 2.2, EDGE)
        _fill(p, shoe, _q(bitart.HELMET_MID))
        _fill(p, sole, _q(bitart.SOLE))
        _fill(p, lit, _q(bitart.RIM, 150))

    def hanging(self, p: QPainter, i: int, side: int) -> None:
        """Sitting on an edge: a leg over it, swinging from the knee."""
        a = math.radians(self.f.swing[i])
        hip = QPointF(55 + side * 8.6 + self.f.hip[0], 74.8)
        kx, ky = hip.x() + side * 0.6, 78.2
        x, y = kx + math.sin(a) * 9.5, ky + math.cos(a) * 9.5
        path = QPainterPath(hip)
        path.quadTo(QPointF(kx, ky), QPointF(x, y))
        self.on(p, self.legs)
        _tube(p, path, 5.4)
        self.shoe(p, self.legs, x + 2.8 * math.sin(a), y, -self.f.swing[i] * 0.8, 6.4)

    def sitting(self, p: QPainter, i: int, side: int) -> None:
        """Sitting on the floor: its legs out in front, their soles to you."""
        up = (self.f.left_foot, self.f.right_foot)[i]
        self.on(p, self.legs)
        _tube(p, _path((55 + side * 7, 74.6), (55 + side * 13.5, 75.2 - up * 0.4)), 5.0)
        p.translate(55 + side * 15.2, 73.4 - up)
        _line(p, _box(3.9, 4.0, 3.4), 2.0, EDGE)
        _fill(p, _box(3.9, 4.0, 3.4), _q(bitart.HELMET_MID))
        _fill(p, _box(2.6, 2.7, 2.2), _q(bitart.SOLE))

    def trunk(self, p: QPainter) -> None:
        f, front = self.f, Round(17.5, bitart.BODY_DEPTH, self.turn_body)
        self.on(p, self.body)
        _fill(p, _box(_tenth(8 * front.across), 2.6, 1.5, 55, 60.5), _q(bitart.NECK))
        body, shade, under_head = self.torso(_tenth(17.5 * front.across))
        tone = QLinearGradient(0, 59.5, 0, 72.5)
        tone.setColorAt(0, _q(_mix(bitart.BODY, bitart.HELMET_MID, 0.5)))
        tone.setColorAt(0.5, _q(bitart.BODY))
        tone.setColorAt(1, _q(_mix(bitart.BODY, bitart.BODY_SHADE, 0.55)))
        _line(p, body, 2.0, EDGE)
        _fill(p, body, tone)
        _fill(p, shade, _q(bitart.BODY_SHADE))
        _fill(p, under_head, QColor(20, 26, 36, 70))
        if front.seen:
            for side in (-1, 1):
                x = front.x(55 + side * 12.5)
                _line(p, _path((x, 63.6), (x, 68.4)), 1.1, _q(bitart.BODY_SHADE))
            self.on(p, front.put(55, 66) * self.body)
            _fill(p, _box(7.5, 4.3, 2.0), _q(_mix(bitart.PANEL, bitart.NECK, 0.45)))
            _fill(p, _box(7.5, 3.85, 1.9, 0, 0.45), _q(bitart.PANEL))
            _disc(p, 0, 0, 3.1, _q(self.lit[bitart.CHEST_LIGHT]))
            _disc(p, -0.8, -1.2, 1.05, _q(self.lit[bitart.CHEST_SHINE]), 0.8)
        back = Round(17.5, bitart.BODY_DEPTH, self.turn_body, back=True)
        if f.turn % 360 and back.seen and abs(back.gone) < 1.4:
            self.on(p, back.put(55, 66) * self.body)
            _fill(p, _box(6, 3.6, 1.6), _q(bitart.PANEL))

    def head_and_face(self, p: QPainter) -> None:
        f, front = self.f, Round(35, bitart.HEAD_DEPTH, self.f.turn)
        self.antenna(p)
        ears = [(55 + x, z) for x, z in (self.turned(side * 35.5, head=True) for side in (-1, 1))]
        wide = _tenth(35 * front.across)
        for x, z in ears:
            if z <= 0.5:
                self.ear(p, x, EDGE)
        self.on(p, self.head)
        helmet, soft, shade, rim = self.helmet(wide)
        tone = QLinearGradient(30, 20, 62, 62)
        tone.setColorAt(0, _q(bitart.HELMET))
        tone.setColorAt(0.45, _q(_mix(bitart.HELMET, bitart.HELMET_MID, 0.35)))
        tone.setColorAt(1, _q(bitart.HELMET_MID))
        _line(p, helmet, 2.0, EDGE)
        _fill(p, helmet, tone)
        _fill(p, soft, _q(_mix(bitart.HELMET_MID, bitart.HELMET_SHADE, 0.45)))
        _fill(p, shade, _q(bitart.HELMET_SHADE))
        _fill(p, rim, _q(bitart.RIM))
        for x, z in ears:
            if z > 0.5:
                self.ear(p, x, EDGE if abs(x - 55) > wide - 3 else _q(bitart.HELMET_SHADE))
        self.on(p, self.head)
        back = Round(35, bitart.HEAD_DEPTH, f.turn, back=True)
        if f.turn % 360 and back.seen:
            for y in (37, 42, 47):
                _fill(p, back.laid(_box(9, 1.1, 1.1, 55, y)), _q(bitart.HELMET_SHADE))
        if front.seen:
            self.face(p, front)

    def antenna(self, p: QPainter) -> None:
        x, y = self.tip()
        self.on(p, self.head)
        stem = QPainterPath(QPointF(55, 22))
        stem.quadTo(QPointF(55 + (x - 55) * 0.18, 22 - (22 - y) * 0.55), QPointF(x, y + 1))
        _line(p, stem, 4.4, EDGE)
        _line(p, stem, 2.6, _q(bitart.HELMET_SHADE))
        _fill(p, _box(4.2, 1.5, 1.0, 55, 20.2), _q(bitart.HELMET_SHADE))
        _disc(p, x, y, 5.3, EDGE)
        _disc(p, x, y, 4.5, _q(self.lit[bitart.BEACON_RIM]))
        _disc(p, x, y, 3.7, _q(self.lit[bitart.BEACON_LIGHT]))
        _disc(p, x - 1.3, y - 1.4, 1.25, _q(self.lit[bitart.BEACON_SHINE]), 1.05)

    def tip(self) -> tuple[float, float]:
        a = math.radians(self.f.antenna + self.f.bend)
        return 55 + self.turned(math.sin(a) * 10.6, head=True)[0], 20.5 - math.cos(a) * 10

    def ear(self, p: QPainter, x: float, edge: QColor) -> None:
        self.on(p, QTransform.fromTranslate(x, 41) * self.head)
        ear, shade = self.small("ear")
        _line(p, ear, 1.8, edge)
        _fill(p, ear, _q(bitart.HELMET_MID))
        _fill(p, shade, _q(bitart.HELMET_SHADE))
        _disc(p, 0, 0, 1.8, _q(bitart.HELMET_SHADE))

    def face(self, p: QPainter, front: Round) -> None:
        f = self.f
        glass, upper, lower, shine, thin = self.glass(round(f.turn * 2) / 2 % 360)
        _fill(p, glass, _q(bitart.VISOR))
        _fill(p, upper, _q(bitart.VISOR_EDGE))
        _fill(p, lower, _q((36, 44, 56)))
        _fill(p, shine, _q(bitart.GLINT))
        _fill(p, thin, _q(bitart.GLINT, 150))
        p.save()
        p.setClipPath(glass, Qt.ClipOperation.IntersectClip)
        if f.prop == "laptop":  # its screen on the glass
            _fill(p, front.laid(_box(17.5, 1.3, 0.8, 55, 52.6)), _q(bitart.VISOR_GLOW))
        for path, place, colour, dot in self.eyes(front):
            self.on(p, place)
            _fill(p, path, colour)
            if dot:
                _disc(p, -1.4, -2.1, 1.15, _q(bitart.EYE_SHINE))
        if f.blush:
            for side in (-1, 1):
                self.on(p, front.put(55 + side * 11, 49.8) * self.head)
                _fill(p, _box(2.8, 0.95, 0.9), _q(bitart.BLUSH))
        p.restore()

    def eyes(self, front: Round) -> list[tuple[QPainterPath, QTransform, QColor, bool]]:
        """Each eye: its shape, where it goes, its colour, and whether it is open enough for a catch light."""
        f, found = self.f, []
        dx, dy = LOOKS.get(f.eyes, (0.0, 0.0))
        for i, side in enumerate((-1, 1)):
            own = "open" if f.eyes in LOOKS else f.eyes
            if own == "wink":
                own = "happy" if side < 0 else "open"
            if f.lids is None and own in SIGNS:
                path, dot = _sign(own), False
            else:
                eye = f.lids[i] if f.lids is not None else EYES.get(own, EYES["open"])
                path = self.eye(_rounded_eye(eye), side)
                dot = eye.low > 0 and max(-eye.h, eye.top) + abs(eye.tilt) * 2 < -3.2
            colour = bitart.PINK if own == "heart" else bitart.YELLOW if own == "star" else bitart.EYE
            place = front.put(55 + side * 10 + f.look[0] + dx, 41 + f.look[1] + dy) * self.head
            found.append((path, place, _q(colour), dot))
        return found

    # --- what it holds ---

    def prop(self, p: QPainter) -> None:
        f = self.f
        (x, y), a = f.prop_at, math.radians(f.prop_turn)
        if f.prop is None:
            return
        self.on(p, self.legs if f.prop in ("laptop", "opened") else self.head if f.prop in ("bulb", "gear", "dots") else self.body)
        if f.prop == "laptop":
            _line(p, _box(13, 5.6, 1.8, 55, 70), 2.0, EDGE)
            _fill(p, _box(13, 5.6, 1.8, 55, 70), _q(bitart.LID_EDGE))
            _fill(p, _box(12.1, 4.9, 1.3, 55, 70.4), _q(bitart.LID))
            _disc(p, 55, 70.2, 1.5, _q(bitart.SKY))
            _line(p, _box(16, 1.3, 1.0, 55, 76.1), 1.6, EDGE)
            _fill(p, _box(16, 1.3, 1.0, 55, 76.1), _q(bitart.LID_EDGE))
            return
        p.translate(x, y)
        if f.prop == "mug":
            p.rotate(f.prop_turn)
            handle = QPainterPath()
            handle.addEllipse(QPointF(3.6, 0), 2.2, 2.2)
            _line(p, handle, 1.5, _q(bitart.ACCENT))
            _line(p, _box(3.4, 4.0, 1.2), 1.8, EDGE)
            _fill(p, _box(3.4, 4.0, 1.2), _q(bitart.ACCENT))
            _fill(p, _box(3.4, 0.8, 0.7, 0, -3.2), _q(bitart.RIM))
        elif f.prop == "clipboard":
            _line(p, _box(7.5, 9.5, 1.4), 1.8, EDGE)
            _fill(p, _box(7.5, 9.5, 1.4), _q(bitart.CARD_SHADE))
            _fill(p, _box(6.2, 8.0, 0.8, 0, 0.3), _q(bitart.PAPER))
            for i, end in enumerate((3.6, 2.0, 3.8, 0.6)):
                _line(p, _path((-4, i * 3.2 - 4), (end, i * 3.2 - 4)), 0.95, _q((150, 156, 168)))
            _fill(p, _box(3.0, 1.5, 0.9, 0, -9.4), _q(bitart.STEEL))
        elif f.prop == "wrench":
            p.rotate(math.degrees(a))
            _line(p, _path((0, 0), (0, -12)), 4.8, EDGE)
            _line(p, _path((0, 0), (0, -12)), 3.0, _q(bitart.STEEL))
            jaw, gap = QPainterPath(), QPainterPath()
            jaw.addEllipse(QPointF(0, -12), 3.8, 3.8)
            gap.addEllipse(QPointF(0, -14.8), 1.9, 1.9)
            _fill(p, jaw.subtracted(gap), _q(bitart.STEEL))
        elif f.prop == "box":
            _line(p, _box(12, 8.5, 1.2), 2.0, EDGE)
            _fill(p, _box(12, 8.5, 1.2), _q(bitart.CARD_SHADE))
            _fill(p, _box(12, 6.8, 1.2, 0, -1.7), _q(bitart.CARD))
            _fill(p, _box(12, 1.1, 0.9, 0, -7.4), _q(_mix(bitart.CARD, (255, 236, 200), 0.35)))
            _fill(p, _box(1.7, 5.1, 0.2, 0, -3.4), _q((222, 196, 150)))
        elif f.prop in ("present", "opened"):  # in its hands; and on the floor before it, its lid coming off
            p.rotate(f.prop_turn)
            _line(p, _box(11, 7.5, 0.8, 0, 1.2), 2.0, EDGE)
            _fill(p, _box(11, 7.5, 0.8, 0, 1.2), _q(PRESENT))
            _fill(p, _box(11, 1.6, 0.8, 0, 7.1), _q(_mix(PRESENT, (0, 0, 0), 0.22)))
            _fill(p, _box(2.0, 7.5, 0.1, 0, 1.2), _q(RIBBON))
            if f.lid > 0:
                _fill(p, _box(9.6, 1.5, 0.3, 0, -5.0), _q(bitart.VISOR))  # open: dark inside
            if f.lid < 1:
                p.setOpacity(p.opacity() * min(1.0, 3 * (1 - f.lid)))
                p.translate(46 * f.lid, -40 * f.lid + 26 * f.lid * f.lid)
                p.rotate(110 * f.lid)
                _line(p, _box(12.4, 2.2, 0.8, 0, -6.6), 2.0, EDGE)
                _fill(p, _box(12.4, 2.2, 0.8, 0, -6.6), _q(_mix(PRESENT, (255, 255, 255), 0.22)))
                _fill(p, _box(2.0, 2.2, 0.1, 0, -6.6), _q(RIBBON))
                for side in (-1, 1):  # its bow: two squares and a knot, pixels as everything of the Wrapped's
                    _line(p, _box(2.0, 1.7, 0.4, side * 3.2, -10.4), 1.4, EDGE)
                    _fill(p, _box(2.0, 1.7, 0.4, side * 3.2, -10.4), _q(RIBBON))
                _fill(p, _box(1.4, 1.2, 0.2, 0, -9.7), _q(_mix(RIBBON, (0, 0, 0), 0.18)))
        elif f.prop == "bulb":
            _fill(p, _box(2.4, 1.9, 0.7, 0, 5), _q(bitart.STEEL))
            _disc(p, 0, -1.5, 5.0, _q(bitart.YELLOW))
            _disc(p, -1.6, -3.2, 1.4, _q((255, 244, 190)))
        elif f.prop == "gear":
            teeth = _shape(((6.1 if i % 4 in (0, 1) else 4.6) * math.cos(a + i * math.pi / 16),
                            (6.1 if i % 4 in (0, 1) else 4.6) * math.sin(a + i * math.pi / 16)) for i in range(32))
            hole = QPainterPath()
            hole.addEllipse(QPointF(0, 0), 1.7, 1.7)
            _fill(p, teeth.subtracted(hole), _q(bitart.STEEL))
        elif f.prop == "dots":
            for i in range(int(f.prop_turn) % 4):
                _disc(p, i * 6 - 6, 0, 1.7, _q(bitart.EYE))

    # --- its light and its jetpack ---

    def light(self, p: QPainter) -> None:
        """What its lamps, its eyes and a screen before it light up round them (added to what is there)."""
        f = self.f
        x, y = self.tip()
        if f.beacon > 0.15:
            self.on(p, self.head)
            _glow(p, x, y, 13.5 * (0.65 + 0.5 * f.beacon), f.beacon_colour, 150 * f.beacon)
        chest = Round(17.5, bitart.BODY_DEPTH, self.turn_body)
        if f.chest > 0.2 and chest.seen and abs(chest.gone) < 1.3:
            self.on(p, self.body)
            _glow(p, chest.x(55), 66, 9.5 * (0.6 + 0.45 * f.chest), f.chest_colour, 100 * f.chest)
        front = Round(35, bitart.HEAD_DEPTH, f.turn)
        if front.seen and abs(front.gone) < 1.45:
            self.on(p, self.head)
            p.save()
            p.setClipPath(self.glass(round(f.turn * 2) / 2 % 360)[0], Qt.ClipOperation.IntersectClip)
            if f.prop == "laptop":
                self.on(p, self.head)
                _glow(p, front.x(55), 53.5, 19.0, bitart.SKY, 90 * (0.72 + 0.28 * f.chest), 9.5)
            for path, place, colour, _ in self.eyes(front):
                box = path.boundingRect()
                if box.height() > 3:
                    self.on(p, place)
                    tone = (110, 210, 255) if colour == _q(bitart.EYE) else (colour.red(), colour.green(), colour.blue())
                    _glow(p, box.center().x(), box.center().y(), box.width() / 2 + 4.5, tone, 58, box.height() / 2 + 4.5)
            p.restore()
        if f.prop == "bulb":
            self.on(p, self.head)
            _glow(p, f.prop_at[0], f.prop_at[1] - 1.5, 15.0, bitart.YELLOW, 95)

    def jetpack(self, p: QPainter, jet: Jet, near: bool) -> None:
        """Its two rockets: on its back, so behind it; turned round, the ones nearer to you (near) before it."""
        for n, across in enumerate((-17.5, 17.5)):
            x, z = self.turned(across, -12)
            if (z > 2.5) != near:
                continue
            self.on(p, QTransform.fromTranslate(55 + x, 64.5) * self.body)
            if jet[0] > 0.05:
                self.flame(p, jet[0], jet[1], n)
            bell = _shape(((-2.6, 7.1), (2.6, 7.1), (4.2, 10.6), (-4.2, 10.6)))
            _line(p, bell, 1.6, EDGE)
            _fill(p, bell, _q((64, 72, 86)))
            _fill(p, _box(4.2, 0.7, 0.4, 0, 10.2), _q(_mix((64, 72, 86), (255, 190, 120), min(0.8, jet[0] * 0.6))))
            steel = QLinearGradient(-5, 0, 5, 0)
            for at, tone in ((0.0, (112, 122, 138)), (0.28, (226, 234, 243)), (0.5, (170, 180, 194)),
                             (1.0, (108, 118, 133))):
                steel.setColorAt(at, _q(tone))
            _line(p, _box(5, 7.6, 3.6), 2.0, EDGE)
            _fill(p, _box(5, 7.6, 3.6), steel)
            _fill(p, _box(5, 1.6, 0.2, 0, -0.1), _q(self.f.chest_colour))
            _fill(p, _box(1.0, 1.6, 0.2, -2.2, -0.1), QColor(255, 255, 255, 70))

    @staticmethod
    def flame(p: QPainter, thrust: float, beat: int, n: int) -> None:
        """A flame out of a bell (at 0, 10.6): blue and short while it floats, long and hot under way, with the
        bright knots a rocket's has."""
        hover = thrust <= 0.82
        waver = 0.6 * math.sin(beat * 1.9 + n * 2.1) + 0.4 * math.sin(beat * 3.3 + n)
        long = (9.5 + 15.0 * thrust) * (1 + 0.11 * waver)
        wide = (3.3 + 1.0 * thrust) * (1 + 0.05 * math.sin(beat * 2.7 + n))
        sway = 1.3 * math.sin(beat * 1.3 + n * 1.7)
        base, whole = (110, 205, 255) if hover else (255, 140, 62), min(1.0, thrust)
        p.save()
        p.translate(0, 10.4)
        mode = p.compositionMode()
        p.setCompositionMode(PLUS)
        _glow(p, sway * 0.3, long * 0.42, 11.0 + 10.0 * thrust, base, 125 * whole, 13.0 + 12.0 * thrust)
        p.setCompositionMode(mode)
        layers: tuple[tuple[float, float, tuple[tuple[float, Colour, int], ...]], ...] = (
            ((1.0, 1.0, ((0.0, (120, 212, 255), 235), (0.45, (82, 170, 255), 200), (0.75, (255, 176, 96), 120),
                         (1.0, (255, 150, 70), 0))),
             (0.62, 0.72, ((0.0, (222, 246, 255), 255), (0.6, (150, 226, 255), 230), (1.0, (120, 205, 255), 0))),
             (0.36, 0.46, ((0.0, (255, 255, 255), 255), (1.0, (226, 248, 255), 60)))) if hover else
            ((1.0, 1.0, ((0.0, (255, 176, 78), 250), (0.4, (255, 122, 48), 240), (0.75, (236, 78, 40), 150),
                         (1.0, (214, 52, 40), 0))),
             (0.66, 0.78, ((0.0, (255, 246, 190), 255), (0.5, (255, 214, 96), 245), (1.0, (255, 160, 62), 0))),
             (0.36, 0.5, ((0.0, (255, 255, 255), 255), (1.0, (255, 250, 214), 70)))))
        for w, reach, stops in layers:
            tone = QLinearGradient(0, 0, 0, long * reach)
            for at, colour, alpha in stops:
                tone.setColorAt(at, _q(colour, alpha))
            _fill(p, _plume(wide * w, long * reach, sway * reach), tone)
        if not hover:
            for i, at in enumerate((0.24, 0.42, 0.58)):  # knots, wandering a little up and down
                y, size = long * (at + 0.02 * math.sin(beat * 2.2 + i)), wide * (0.34 - 0.07 * i)
                _fill(p, _shape(((sway * at * at, y - size * 1.5), (sway * at * at + size, y), (sway * at * at, y + size * 1.5),
                                 (sway * at * at - size, y))), QColor(255, 255, 250, 225 - 50 * i))
        p.restore()


def _plume(wide: float, long: float, sway: float) -> QPainterPath:
    made = QPainterPath(QPointF(-wide, 0))
    made.cubicTo(-wide * 1.18, long * 0.42, sway - wide * 0.34, long * 0.74, sway, long)
    made.cubicTo(sway + wide * 0.34, long * 0.74, wide * 1.18, long * 0.42, wide, 0)
    made.closeSubpath()
    return made


def _way(turn: float) -> tuple[float, float]:
    a = math.radians(turn)
    return math.cos(a), math.sin(a)


def _rounded_eye(eye: Eye) -> Eye:
    """Near enough to be one of the shapes kept (a hundredth of a pixel or so off)."""
    return Eye(*(round(value * 20) / 20 if n != 3 else round(value, 2) for n, value in enumerate(eye.numbers())))


@dataclass
class Mark(Effect):
    """An effect turned, in degrees: a Z that sways, a note that swings."""
    turn: float = 0.0


SIGN_HIGH = {"z": 8.6, "note": 11.5, "bang": 11.0, "ask": 9.5, "sweat": 9.0, "heart": 9.5, "star": 10.0}  # design pixels, at size 1


@functools.lru_cache(maxsize=16)
def _mark(kind: str) -> tuple[QPainterPath, ...]:
    """A sign beside Bit, ten high about its middle, and the light on it."""
    pen = QPainterPathStroker()
    pen.setCapStyle(ROUND)
    pen.setJoinStyle(JOIN)

    def stroked(path: QPainterPath, wide: float) -> QPainterPath:
        pen.setWidth(wide)
        return pen.createStroke(path).simplified()

    def ball(x: float, y: float, size: float) -> QPainterPath:
        made = QPainterPath()
        made.addEllipse(QPointF(x, y), size, size)
        return made

    if kind == "z":
        return (stroked(_path((-2.9, -3.9), (2.9, -3.9), (-2.9, 3.9), (2.9, 3.9)), 2.1),)
    if kind == "bang":
        long = _shape(((-1.45, -4.6), (1.45, -4.6), (0.85, 1.5), (-0.85, 1.5)))
        return (stroked(long, 0.9).united(long).united(ball(0, 4.0, 1.3)),)
    if kind == "ask":
        hook = QPainterPath(QPointF(-2.5, -2.3))
        hook.cubicTo(-2.5, -6.0, 3.0, -5.8, 2.9, -2.4)
        hook.cubicTo(2.8, -0.4, 0.1, -0.5, 0.1, 1.5)
        return (stroked(hook, 1.9).united(ball(0.1, 4.2, 1.2)),)
    if kind == "note":
        head = QTransform().translate(-1.6, 3.4).rotate(-20).map(_box(2.3, 1.7, 1.6))
        flag = QPainterPath(QPointF(0.4, -4.6))
        flag.cubicTo(1.0, -2.6, 3.8, -2.8, 2.9, 0.4)
        return (head.united(stroked(_path((0.4, 3.0), (0.4, -4.6)), 1.1)).united(stroked(flag, 1.3)),)
    if kind == "sweat":
        drop = QPainterPath(QPointF(0, -5))
        drop.cubicTo(1.0, -2.2, 3.3, -0.4, 3.3, 1.8)
        drop.cubicTo(3.3, 6.0, -3.3, 6.0, -3.3, 1.8)
        drop.cubicTo(-3.3, -0.4, -1.0, -2.2, 0, -5)
        return drop, ball(-1.1, 2.2, 0.9)
    if kind == "heart":
        return QTransform().translate(0, 0.6).scale(0.85, 0.85).map(_sign("heart")), ball(-2.3, -1.9, 1.0)
    star = QTransform.fromScale(0.85, 0.85).map(_sign("star"))
    return (stroked(star, 1.0).united(star),)


def paint_effects(p: QPainter, effects: Iterable[Effect], k: float = 1.0) -> None:
    """What goes with Bit (Z's, a question mark, hearts, notes, dust, sparks), drawn as finely as it is."""
    for e in effects:
        clear = max(0.0, min(1.0, e.alpha))
        if clear <= 0.02 or e.size <= 0:
            continue
        tone = e.colour or bitart.EFFECT_COLOUR.get(e.kind, bitart.EYE)
        colour = _q(tone, 255 * clear)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(SX * k, SY * k)
        p.translate(e.x - 55, e.y - GROUND)
        if e.kind in SIGN_HIGH:
            high = SIGN_HIGH[e.kind] * (0.55 + 0.45 * e.size)
            p.translate(high * 0.4, high * 0.5)  # x and y: its upper left corner
            p.rotate(getattr(e, "turn", 0.0))
            p.scale(high / 10, high / 10)
            shape, *shine = _mark(e.kind)
            _line(p, shape, 1.7, QColor(EDGE.red(), EDGE.green(), EDGE.blue(), round(EDGE.alpha() * clear)))
            _fill(p, shape, colour)
            for light in shine:
                _fill(p, light, QColor(255, 255, 255, round(150 * clear)))
        elif e.kind in ("dust", "steam"):  # soft: thick in its middle
            size = max(1.5, e.size * 2.6)
            soft = QRadialGradient(QPointF(0, 0), size)
            soft.setColorAt(0.0, colour)
            soft.setColorAt(0.45, _q(tone, 170 * clear))
            soft.setColorAt(1.0, _q(tone, 0))
            p.setPen(NO_PEN)
            p.setBrush(soft)
            p.drawEllipse(QPointF(0, 0), size, size)
        elif e.kind == "pixel":
            _fill(p, _box(2.6 * e.size, 2.6 * e.size, 0.1), colour)
        elif e.kind == "spark":  # four thin points
            far = 4.4 * e.size
            near = far * 0.24
            _fill(p, _shape(((0, -far), (near, -near), (far, 0), (near, near), (0, far), (-near, near), (-far, 0),
                             (-near, -near))), colour)
        else:
            p.rotate(getattr(e, "turn", 0.0))
            _fill(p, _box(1.7 * e.size, 1.1 * e.size, 0.4), colour)
        p.restore()


# --- pictures ---------------------------------------------------------------------------------------

def paint(p: QPainter, frame: Frame, k: float = 1.0, *, jet: Jet | None = None, shadow: bool = True,
          light: bool = True) -> None:
    """All of Bit at once, its feet's middle at the painter's origin, k times the window's size."""
    drawing = Drawing(frame.pose)
    drawing.under(p, k, jet, shadow)
    drawing.figure(p, k)
    drawing.over(p, k, jet, frame.effects, light)


PIECES = {"chest": (55.0, 66.0), "screen": (55.0, 41.5), "antenna": (55.0, 14.5), "left ear": (17.0, 41.0),
          "right ear": (93.0, 41.0)}  # the parts that come off (the update's workshop), and their middles
_AREAS = {"chest": (lambda: _box(8.4, 5.2, 2.6, 55, 66), "body"), "screen": (lambda: _box(25.4, 12.9, 7.1, 55, 41.5), "head"),
          "antenna": (lambda: _box(30, 17.3, 0.1, 55, 2.0), "head"),
          "left ear": (lambda: _box(6.6, 9, 0.1, 12.4, 41), "head"), "right ear": (lambda: _box(6.6, 9, 0.1, 97.6, 41), "head")}


def piece(p: QPainter, name: str, k: float = 1.0, lamp: Colour = bitart.ACCENT) -> None:
    """One of the parts that come off (PIECES) by itself, its middle at the painter's origin."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(SX * k, SY * k)
    shine = _mix(lamp, (255, 255, 255), 0.6)
    if name == "chest":
        _line(p, _box(7.5, 4.3, 2.0), 2.0, EDGE)
        _fill(p, _box(7.5, 4.3, 2.0), _q(_mix(bitart.PANEL, bitart.NECK, 0.45)))
        _fill(p, _box(7.5, 3.85, 1.9, 0, 0.45), _q(bitart.PANEL))
        _disc(p, 0, 0, 3.1, _q(lamp))
        _disc(p, -0.8, -1.2, 1.05, _q(shine), 0.8)
    elif name == "screen":
        glass, upper, lower, shine_, thin = _visor(0.0)
        _line(p, _box(25, 12.5, 6.8), 3.6, _q((93, 103, 117)))  # by itself it has a rim: dark on dark is not seen
        p.translate(-55, -41.5)
        for path, colour in ((glass, _q(bitart.VISOR)), (upper, _q(bitart.VISOR_EDGE)), (lower, _q((36, 44, 56))),
                             (shine_, _q(bitart.GLINT)), (thin, _q(bitart.GLINT, 150))):
            _fill(p, path, colour)
        for side in (-1, 1):
            _fill(p, _lidded(_rounded_eye(EYES["open"]), side).translated(55 + side * 10, 41), _q(bitart.EYE))
    elif name == "antenna":
        _line(p, _path((0, 7), (0, -3)), 4.4, EDGE)
        _line(p, _path((0, 7), (0, -3)), 2.6, _q(bitart.HELMET_SHADE))
        _fill(p, _box(4.2, 1.5, 1.0, 0, 6.4), _q(bitart.HELMET_SHADE))
        _disc(p, 0, -4, 5.3, EDGE)
        _disc(p, 0, -4, 4.5, _q(_mix(lamp, bitart.NECK, 0.3)))
        _disc(p, 0, -4, 3.7, _q(lamp))
        _disc(p, -1.3, -5.4, 1.25, _q(shine), 1.05)
    else:
        ear, shade = _small()["ear"]
        _line(p, ear, 1.8, EDGE)
        _fill(p, ear, _q(bitart.HELMET_MID))
        _fill(p, shade, _q(bitart.HELMET_SHADE))
        _disc(p, 0, 0, 1.8, _q(bitart.HELMET_SHADE))
    p.restore()


TURNED = 2 * math.ceil(math.hypot(BOX[0] / 2 + max(OVER[0], OVER[2]), BOX[1] / 2 + max(OVER[1], OVER[3])))  # a side of its picture, flying any way up


class Turned:
    """Bit flying with its head any way up (degrees over to the right): drawn turned about the middle of its box, not a picture
    turned after, which would blur it."""

    def __init__(self, pose: Pose, ratio: float, roll: float, effects: Iterable[Effect] = (), jet: Jet | None = None) -> None:
        drawing = Drawing(pose)
        side = math.ceil(TURNED * ratio)

        def on(image: QImage, painted: Callable[[QPainter], None]) -> None:
            p = QPainter(image)
            p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
            p.scale(ratio, ratio)
            p.translate(TURNED / 2, TURNED / 2)
            p.rotate(roll)
            p.translate(0, BOX[1] / 2 - 1)
            painted(p)
            p.end()
        figure = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
        figure.fill(Qt.GlobalColor.transparent)
        made = figure.copy()
        on(figure, drawing.figure)
        self.own = own_pixels(figure, ratio)
        on(made, lambda p: drawing.under(p, 1.0, jet, False))
        p = QPainter(made)
        p.drawImage(0, 0, figure)
        p.end()
        on(made, lambda p: drawing.over(p, 1.0, jet, effects))
        self.pixmap = QPixmap.fromImage(made)
        self.pixmap.setDevicePixelRatio(ratio)


def turned(box: QRect) -> QRect:
    """Where such a picture goes for Bit's own box there."""
    return QRect(box.x() + BOX[0] // 2 - TURNED // 2, box.y() + BOX[1] // 2 - TURNED // 2, TURNED, TURNED)


def around(box: QRect, k: float = 1.0) -> QRect:
    """Where a picture goes for Bit's own box there (the box k times BOX)."""
    left, top, right, bottom = (round(side * k) for side in OVER)
    return box.adjusted(-left, -top, right, bottom)


def within(across: float, down: float) -> QPointF:
    """A design point of its body (a hand, what it holds), in Bit's own box."""
    return QPointF(BOX[0] / 2 + (across - 55) * SX, BOX[1] - 1 + (down - UP - GROUND) * SY)


def nozzles(pose: Pose) -> list[QPointF]:
    """Where its two flames come out, in Bit's own box: its trail and its smoke start there."""
    drawing = Drawing(pose)
    found = []
    for across in (-17.5, 17.5):
        at = drawing.body.map(QPointF(55 + drawing.turned(across, -12)[0], 75.1))
        found.append(QPointF(BOX[0] / 2 + (at.x() - 55) * SX, BOX[1] - 1 + (at.y() - GROUND) * SY))
    return found


def blank(ratio: float) -> QImage:
    left, top, right, bottom = OVER
    image = QImage(math.ceil((left + BOX[0] + right) * ratio), math.ceil((top + BOX[1] + bottom) * ratio),
                   QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    return image


def on_image(image: QImage, ratio: float, painted: Callable[[QPainter], None]) -> None:
    """Paint with the origin where Bit's feet stand in a picture."""
    p = QPainter(image)
    try:
        p.scale(ratio, ratio)
        p.translate(OVER[0] + BOX[0] / 2, OVER[1] + BOX[1] - 1)
        painted(p)
    finally:  # left open, it would end the program with the picture
        p.end()


def own_pixels(figure: QImage, ratio: float) -> QRegion:
    """Bit's own pixels in a picture of it alone, in the window's pixels, and one round them: easier to catch as it
    flies."""
    image = figure
    if ratio != 1.0:
        image = figure.scaled(round(figure.width() / ratio), round(figure.height() / ratio),
                              Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    own = QRegion(QBitmap.fromImage(image.createAlphaMask(Qt.ImageConversionFlag.ThresholdDither)))
    return own.united(own.translated(1, 0)).united(own.translated(-1, 0)).united(own.translated(0, 1)).united(
        own.translated(0, -1))


class Sprite:
    """Bit in a pose, alone (its figure and its own pixels), to lay flames and light round."""

    def __init__(self, pose: Pose, ratio: float) -> None:
        self.drawing, self.ratio = Drawing(pose), ratio
        self.image = blank(ratio)
        on_image(self.image, ratio, self.drawing.figure)
        self.own = own_pixels(self.image, ratio)

    def picture(self, effects: Iterable[Effect] = (), jet: Jet | None = None, shadow: bool = True) -> QPixmap:
        made = blank(self.ratio)
        on_image(made, self.ratio, lambda p: self.drawing.under(p, 1.0, jet, shadow))
        p = QPainter(made)
        p.drawImage(0, 0, self.image)
        p.end()
        on_image(made, self.ratio, lambda p: self.drawing.over(p, 1.0, jet, effects))
        pixmap = QPixmap.fromImage(made)
        pixmap.setDevicePixelRatio(self.ratio)
        return pixmap
