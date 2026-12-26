"""What a head wears by its work, and how it moves when the work begins and ends: a helmet whose lamp goes on, goggles
that come down over its eyes, a magnifier it lifts to one of them. In a head's own space (its middle at (0, 0), its
radius 1), in the lighter shade its marks are in. At work it is worn one way, at rest another, so that a still picture
tells it too; faces.py puts them together."""

from __future__ import annotations

import functools
import math
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPainterPathStroker, QPen, QPixmap, QTransform

from .paint import clamp, mixed, tinted

EDGE = QColor(14, 17, 23, 215)
SIDE = {"claude": 1.0, "agy": 0.90, "codex": 0.97}  # how far a head's side is
TOP = {"claude": 0.0, "agy": 0.08, "codex": -0.05}  # how much lower its top is than a disc's
LONG = 1.0  # seconds from one way of wearing it to the other (poses.TURN: the frames are quick so long)
exp, sin, cos, pi = math.exp, math.sin, math.cos, math.pi


# --- shapes -------------------------------------------------------------------------------------------------


def big(path: QPainterPath) -> QPainterPath:
    """To put shapes together: large, their curves stay curves."""
    return QTransform.fromScale(100, 100).map(path)


def small(path: QPainterPath) -> QPainterPath:
    return QTransform.fromScale(0.01, 0.01).map(path)


def box(x0: float, y0: float, x1: float, y1: float, round_: float = 0.0) -> QPainterPath:
    out = QPainterPath()
    out.addRoundedRect(QRectF(x0, y0, x1 - x0, y1 - y0), round_, round_)
    return out


def disc(x: float, y: float, rx: float, ry: float | None = None) -> QPainterPath:
    out = QPainterPath()
    out.addEllipse(QPointF(x, y), rx, rx if ry is None else ry)
    return out


def lines(*spots: tuple[float, float]) -> QPainterPath:
    out = QPainterPath(QPointF(*spots[0]))
    for spot in spots[1:]:
        out.lineTo(*spot)
    out.closeSubpath()
    return out


def turned(path: QPainterPath, degrees: float, x: float = 0.0, y: float = 0.0) -> QPainterPath:
    return QTransform().translate(x, y).rotate(degrees).map(path)


def both(*paths: QPainterPath) -> QPainterPath:
    out = big(paths[0])
    for one in paths[1:]:
        out = out.united(big(one))
    return small(out.simplified())


def cut(a: QPainterPath, b: QPainterPath) -> QPainterPath:
    return small(big(a).intersected(big(b)))


def without(a: QPainterPath, b: QPainterPath) -> QPainterPath:
    return small(big(a).subtracted(big(b)))


def shaded(a: QPainterPath, dx: float, dy: float) -> QPainterPath:
    """What is left of a shape beside itself moved so far: its edge away from the light."""
    return without(a, a.translated(dx, dy))


def tube(path: QPainterPath, width: float) -> QPainterPath:
    pen = QPainterPathStroker()
    pen.setWidth(100 * width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return small(pen.createStroke(big(path)).simplified())


def star(x: float, y: float, r: float, points: int = 5, deep: float = 0.45) -> QPainterPath:
    return lines(*((x + r * (deep if k % 2 else 1) * sin(pi * k / points), y - r * (deep if k % 2 else 1) * cos(pi * k / points))
                   for k in range(2 * points)))


Part = tuple[QPainterPath, str]  # a shape and its shade (SHADES); "line": the dark line round what follows


@functools.cache
def piece(name: str) -> tuple[Part, ...]:
    """One thing, from the back to the front, round the spot it turns about."""
    if name == "helmet":  # its brim's middle
        dome = cut(disc(0, 0, 0.94, 0.70), box(-2, -2, 2, 0.0))
        brim = box(-1.10, -0.06, 1.10, 0.065, 0.062)
        ridge = cut(box(-0.17, -0.80, 0.17, 0.1, 0.10), box(-2, -2, 2, 0))
        ribs = [cut(turned(box(-0.035, -0.80, 0.035, 0.0), side * 27, side * 0.33, 0.02), dome) for side in (-1, 1)]
        return ((both(dome, brim, ridge), "line"), (dome, "cloth"), (shaded(dome, -0.15, -0.05), "shade"),
                (turned(disc(0, 0, 0.15, 0.05), -34, -0.52, -0.44), "light"), *((rib, "shade") for rib in ribs), (ridge, "light"),
                (shaded(ridge, -0.07, 0), "cloth"), (brim, "light"), (box(-1.04, 0.012, 1.04, 0.05, 0.02), "shade"))
    if name == "lamp":  # its strap is the ridge
        return ((disc(0, 0, 0.185), "line"), (disc(0, 0, 0.185), "deep"), (disc(0, 0, 0.125), "off"))
    if name == "lamp on":
        return ((disc(0, 0, 0.185), "line"), (disc(0, 0, 0.185), "deep"), (disc(0, 0, 0.135), "lamp"), (disc(-0.035, -0.04, 0.05), "white"))
    if name == "goggles":  # between its glasses
        rims = both(disc(-0.32, 0, 0.335, 0.315), disc(0.32, 0, 0.335, 0.315), box(-0.1, -0.10, 0.1, 0.04))
        glass = [disc(x, 0, 0.255, 0.235) for x in (-0.32, 0.32)]
        return ((rims, "line"), (without(rims, both(*glass)), "cloth"), (without(shaded(rims, -0.03, -0.055), both(*glass)), "shade"),
                *((one, "glass") for one in glass), *((shaded(one, 0.0, 0.035), "dark") for one in glass),
                *((cut(turned(box(-0.035, -0.5, 0.035, 0.5), 32, x - 0.10, 0), disc(x, 0, 0.235, 0.215)), "shine") for x in (-0.32, 0.32)),
                *((disc(x, 0.0, 0.03), "deep") for x in (-0.60, 0.60)))
    if name == "lens":  # its glass's middle
        ring = without(disc(0, 0, 0.405), disc(0, 0, 0.305))
        neck, stem = turned(box(-0.055, 0.36, 0.055, 0.50), -42), turned(box(-0.09, 0.46, 0.09, 0.98, 0.08), -42)
        return ((both(ring, neck, stem), "line"), (disc(0, 0, 0.31), "glass"), (neck, "shade"), (stem, "deep"),
                (turned(box(-0.055, 0.50, 0.0, 0.93, 0.03), -42), "dim"), (ring, "cloth"), (cut(shaded(disc(0, 0, 0.405), -0.03, -0.045), ring), "shade"),
                (cut(shaded(disc(0, 0, 0.405), 0.035, 0.035), ring), "light"))
    if name == "beret":  # where it sits
        cloth, slack = turned(disc(0, 0, 0.96, 0.37), -5, 0.0, -0.31), turned(disc(0, 0, 0.42, 0.29), 24, -0.70, -0.15)
        whole = both(cloth, slack)
        band = turned(box(-0.80, -0.075, 0.80, 0.075, 0.07), 2, 0.05, -0.03)
        stalk = turned(box(-0.05, -0.17, 0.05, 0.06, 0.05), 16, 0.06, -0.64)
        fold = tube(_curve((-0.62, -0.12), (-0.2, -0.05), (0.42, -0.10)), 0.035)
        return ((both(whole, band, stalk), "line"), (stalk, "shade"), (band, "deep"), (whole, "cloth"), (shaded(whole, 0.05, -0.12), "shade"),
                (fold, "dim"), (turned(disc(0, 0, 0.40, 0.075), -11, 0.02, -0.52), "light"))
    if name == "pencil":  # its tip
        wood = lines((-0.10, -0.26), (0.10, -0.26), (0.0, 0.0))
        lead = lines((-0.040, -0.10), (0.040, -0.10), (0.0, 0.0))
        body, ring, end = box(-0.10, -1.10, 0.10, -0.25), box(-0.105, -1.20, 0.105, -1.08), box(-0.10, -1.36, 0.10, -1.19, 0.06)
        return ((both(wood, body, ring, end), "line"), (body, "cloth"), (box(-0.10, -1.09, -0.035, -0.25), "light"), (box(0.04, -1.09, 0.10, -0.25), "shade"),
                (wood, "wood"), (lead, "deep"), (ring, "steel"), (box(-0.105, -1.155, 0.105, -1.125), "deep"), (end, "deep"), (box(-0.10, -1.36, -0.03, -1.19, 0.04), "dim"))
    if name == "pad":  # its middle
        sheet = box(-0.50, -0.20, 0.50, 0.27, 0.035)
        return ((both(sheet, box(-0.50, -0.27, 0.50, -0.15, 0.03)), "line"), (sheet, "paper"), (box(-0.50, -0.27, 0.50, -0.15, 0.03), "deep"),
                *((box(x, -0.31, x + 0.05, -0.18, 0.025), "steel") for x in (-0.34, -0.12, 0.09, 0.30)),
                (box(-0.38, -0.05, 0.36, -0.01), "faint"), (box(-0.38, 0.07, 0.36, 0.11), "faint"), (box(-0.38, 0.19, 0.10, 0.23), "faint"))
    if name == "hat":  # its brim's middle
        crown = QPainterPath(QPointF(-0.61, 0.0))
        crown.cubicTo(QPointF(-0.61, -0.40), QPointF(-0.52, -0.68), QPointF(-0.25, -0.65))
        crown.quadTo(QPointF(0.0, -0.50), QPointF(0.25, -0.65))
        crown.cubicTo(QPointF(0.52, -0.68), QPointF(0.61, -0.40), QPointF(0.61, 0.0))
        crown.closeSubpath()
        brim = QPainterPath(QPointF(-1.20, -0.10))
        brim.quadTo(QPointF(0.0, 0.05), QPointF(1.20, -0.10))
        brim.quadTo(QPointF(0.92, 0.18), QPointF(0.0, 0.17))
        brim.quadTo(QPointF(-0.92, 0.18), QPointF(-1.20, -0.10))
        dent = tube(_curve((-0.20, -0.56), (0.0, -0.36), (0.20, -0.56)), 0.04)
        return ((both(crown, brim), "line"), (crown, "cloth"), (shaded(crown, -0.13, -0.02), "shade"), (dent, "shade"),
                (cut(crown, box(-1, -0.21, 1, 0.1)), "deep"), (cut(crown, box(-1, -0.21, -0.30, 0.1)), "dim"), (box(0.30, -0.23, 0.42, 0.02, 0.02), "dim"),
                (brim, "light"), (shaded(brim, 0.0, -0.06), "shade"))
    if name == "feather":  # its root; it points up
        whole = QPainterPath(QPointF(0, 0))
        whole.cubicTo(QPointF(-0.20, -0.20), QPointF(-0.14, -0.66), QPointF(0.05, -0.74))
        whole.cubicTo(QPointF(0.19, -0.60), QPointF(0.17, -0.18), QPointF(0, 0))
        return ((whole, "line"), (whole, "cloth"), (shaded(whole, -0.05, 0.02), "shade"), (tube(_curve((0.0, -0.06), (-0.01, -0.36), (0.045, -0.62)), 0.026), "light"))
    if name == "headset":  # the head's middle: over it, from ear to ear
        arc = QPainterPath()
        arc.arcMoveTo(QRectF(-1.05, -1.10, 2.10, 2.10), 12)
        arc.arcTo(QRectF(-1.05, -1.10, 2.10, 2.10), 12, 156)
        band = tube(arc, 0.13)
        cups = [box(side * 1.02 - 0.16, -0.32, side * 1.02 + 0.16, 0.32, 0.13) for side in (-1, 1)]
        pads = [box(side * 0.93 - 0.05, -0.24, side * 0.93 + 0.05, 0.24, 0.05) for side in (-1, 1)]
        return ((both(band, *cups), "line"), (band, "cloth"), (cut(band, box(-0.2, -2, 0.2, 0)), "light"), *((one, "cloth") for one in cups),
                *((shaded(one, -0.05, -0.05), "shade") for one in cups), *((one, "deep") for one in pads))
    if name == "mic":  # where it turns on the ear
        arm = tube(_curve((0, 0), (0.02, 0.62), (0.52, 0.66)), 0.075)
        tip = turned(box(-0.15, -0.09, 0.15, 0.09, 0.085), -6, 0.60, 0.655)
        return ((both(arm, tip), "line"), (arm, "cloth"), (tip, "deep"), (box(0.52, 0.60, 0.68, 0.63, 0.015), "dim"), (disc(0, 0, 0.09), "light"))
    if name == "beanie":  # where it sits
        dome = cut(disc(0, 0.02, 0.80, 0.52), box(-2, -2, 2, 0.02))
        rim = box(-0.86, -0.09, 0.86, 0.06, 0.07)
        gores = [cut(dome, one) for one in (box(-0.32, -1, 0.32, 1), )]
        return ((both(dome, rim, box(-0.05, -0.64, 0.05, -0.4)), "line"), (box(-0.05, -0.64, 0.05, -0.4), "steel"), (dome, "deep"),
                *((one, "cloth") for one in gores), (shaded(dome, -0.12, -0.03), "veil"), (rim, "light"), (box(-0.80, 0.0, 0.80, 0.045, 0.02), "shade"))
    if name == "blade":  # from the hub to the right
        one = QPainterPath(QPointF(0, -0.02))
        one.cubicTo(QPointF(0.14, -0.17), QPointF(0.48, -0.15), QPointF(0.56, -0.03))
        one.cubicTo(QPointF(0.48, 0.09), QPointF(0.16, 0.06), QPointF(0, 0.02))
        return ((one, "line"), (one, "light"), (shaded(one, 0.0, -0.045), "cloth"))
    if name == "hub":
        return ((disc(0, 0, 0.075), "line"), (disc(0, 0, 0.075), "steel"))
    if name == "shield":  # its middle
        whole = QPainterPath(QPointF(0, -0.47))
        whole.quadTo(QPointF(0.20, -0.36), QPointF(0.42, -0.36))
        whole.cubicTo(QPointF(0.44, 0.08), QPointF(0.26, 0.36), QPointF(0, 0.50))
        whole.cubicTo(QPointF(-0.26, 0.36), QPointF(-0.44, 0.08), QPointF(-0.42, -0.36))
        whole.quadTo(QPointF(-0.20, -0.36), QPointF(0, -0.47))
        inner = QTransform().translate(0, 0.0).scale(0.76, 0.76).map(whole)
        tick = tube(_bent((-0.16, 0.0), (-0.03, 0.14), (0.19, -0.15)), 0.10)
        return ((whole, "line"), (whole, "light"), (shaded(whole, -0.05, -0.05), "shade"), (inner, "deep"), (cut(inner, box(-1, -1, 0, 1)), "dim"), (tick, "light"))
    if name == "cap":  # a captain's: where it sits
        crown = QPainterPath(QPointF(-0.80, -0.12))
        crown.cubicTo(QPointF(-1.10, -0.30), QPointF(-1.12, -0.56), QPointF(-0.80, -0.60))
        crown.cubicTo(QPointF(-0.40, -0.72), QPointF(0.40, -0.72), QPointF(0.80, -0.60))
        crown.cubicTo(QPointF(1.12, -0.56), QPointF(1.10, -0.30), QPointF(0.80, -0.12))
        crown.closeSubpath()
        band = box(-0.86, -0.22, 0.86, 0.04, 0.05)
        peak = QPainterPath(QPointF(-0.82, 0.0))
        peak.quadTo(QPointF(0, 0.08), QPointF(0.82, 0.0))
        peak.quadTo(QPointF(0.66, 0.26), QPointF(0, 0.27))
        peak.quadTo(QPointF(-0.66, 0.26), QPointF(-0.82, 0.0))
        cord = tube(_curve((-0.74, 0.0), (0.0, 0.10), (0.74, 0.0)), 0.05)
        return ((both(crown, band, peak), "line"), (crown, "bright"), (shaded(crown, -0.10, -0.06), "cloth"), (cut(crown, box(-2, -0.30, 2, 0)), "cloth"),
                (band, "deep"), (peak, "deep"), (cut(shaded(peak, 0.0, 0.07), box(-0.6, -1, 0.6, 1)), "dim"), (cord, "bright"),
                (star(0, -0.36, 0.235), "line"), (star(0, -0.36, 0.235), "white"), (cut(star(0, -0.36, 0.235), box(0, -1, 1, 1)), "light"))
    if name == "crown":  # where it sits
        whole = lines((-0.66, 0.02), (-0.80, -0.56), (-0.40, -0.26), (0.0, -0.70), (0.40, -0.26), (0.80, -0.56), (0.66, 0.02))
        balls = [disc(x, y, 0.085) for x, y in ((-0.80, -0.58), (0.0, -0.73), (0.80, -0.58))]
        band = box(-0.69, -0.12, 0.69, 0.07, 0.03)
        gems = [turned(box(-0.055, -0.055, 0.055, 0.055, 0.01), 45, x, -0.025) for x in (-0.42, 0.42)]
        return ((both(whole, *balls, band), "line"), (whole, "cloth"), (cut(shaded(whole, -0.16, 0.0), whole), "shade"), (cut(whole, lines((-0.80, -0.56), (-0.40, -0.26), (-0.46, 0.0), (-0.66, 0.0))), "light"),
                (cut(whole, lines((0.0, -0.70), (0.0, 0.0), (-0.22, 0.0), (-0.40, -0.26))), "light"), *((one, "bright") for one in balls), (band, "light"),
                (box(-0.69, 0.015, 0.69, 0.07, 0.03), "shade"), *((one, "deep") for one in gems), (disc(0, -0.025, 0.075), "deep"), (disc(-0.02, -0.045, 0.028), "white"))
    if name == "crest":  # a lead's with its antenna: over its crown, where it sits
        whole = cut(disc(0, 0.60, 1.0), box(-0.80, -0.45, 0.80, 0.0))
        rim = cut(disc(0, 0.60, 1.0), box(-2, -0.09, 2, 0.02))
        return ((both(whole, rim), "line"), (whole, "bright"), (cut(shaded(disc(0, 0.60, 1.0), -0.16, -0.03), whole), "cloth"), (rim, "deep"), (star(0, -0.205, 0.165), "deep"), (star(0, -0.215, 0.10), "white"))
    if name == "glint":  # a flash
        return ((star(0, 0, 0.26, 4, 0.22), "white"),)
    if name == "drop":  # of paint
        return ((box(-0.075, -0.075, 0.075, 0.075), "bright"),)
    if name == "call":  # what goes out from an ear
        arc = QPainterPath()
        arc.arcMoveTo(QRectF(-0.3, -0.3, 0.6, 0.6), -42)
        arc.arcTo(QRectF(-0.3, -0.3, 0.6, 0.6), -42, 84)
        return ((tube(arc, 0.07), "bright"),)
    raise KeyError(name)


def _curve(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> QPainterPath:
    out = QPainterPath(QPointF(*a))
    out.quadTo(QPointF(*b), QPointF(*c))
    return out


def _bent(*spots: tuple[float, float]) -> QPainterPath:
    out = QPainterPath(QPointF(*spots[0]))
    for spot in spots[1:]:
        out.lineTo(*spot)
    return out


@functools.cache
def straps(cli: str, y: int) -> tuple[Part, ...]:
    """The goggles' strap, from their glasses round its sides, so high (hundredths)."""
    head = {"claude": disc(0, 0, 1.04), "agy": box(-0.94, -0.94, 0.94, 0.94, 0.5), "codex": lines(*((1.14 * sin(pi * k / 3), -1.14 * cos(pi * k / 3)) for k in range(6)))}[cli]
    band = without(cut(head, box(-2, y / 100 - 0.085, 2, y / 100 + 0.085)), box(-0.50, -2, 0.50, 2))
    return ((band, "line"), (band, "deep"), (cut(band, box(-2, y / 100 - 0.085, 2, y / 100 - 0.03)), "dim"))


# --- how it is worn ------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Put:
    """A piece where it is now."""

    name: str
    x: float = 0.0
    y: float = 0.0
    turn: float = 0.0
    wide: float = 1.0
    tall: float = 1.0
    alpha: float = 1.0
    behind: bool = False


def smooth(x: float) -> float:
    x = clamp(x)
    return x * x * (3 - 2 * x)


def part_of(t: float, a: float, b: float) -> float:
    """How far t has come from a to b."""
    return smooth((t - a) / (b - a))


def lands(t: float) -> float:
    """1 at its landing, and swinging out."""
    return exp(-7 * t) * cos(17 * t) if t > 0 else 0.0


def go(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


# Each: (cli, work, t, starts, look_x, look_y, now) -> its pieces. work: 0 at rest, 1 at work; t: seconds since one became the
# other (starts: which), LONG and more when nothing moves.
Wear = Callable[[str, float, float, bool, float, float, float], list[Put]]


def helmet(cli: str, work: float, t: float, starts: bool, lx: float, ly: float, now: float) -> list[Put]:
    down = -0.60 + TOP[cli]
    x, y, turn, tall, lit = -0.05 * (1 - work), -0.09 * (1 - work), -11 * (1 - work), 1.0, work > 0.5
    if t < LONG and starts:  # up, and down onto its head; then its lamp
        up = smooth(t / 0.16) * (1 - part_of(t, 0.20, 0.34) ** 2)
        x, turn = -0.05 * (1 - part_of(t, 0.05, 0.3)), -11 * (1 - part_of(t, 0.0, 0.2)) + 3 * lands(t - 0.34)
        y, tall = -0.09 * (1 - part_of(t, 0.2, 0.34)) - 0.36 * up, 1 - 0.13 * max(0.0, lands(t - 0.34))
        lit = 0.52 < t < 0.58 or t > 0.68
    elif t < LONG:  # the lamp out, and pushed back
        u = part_of(t, 0.22, 0.5)
        x, y, turn, lit = -0.05 * u, -0.09 * u - 0.05 * sin(pi * u), -11 * u - 7 * lands(t - 0.5) * (t > 0.5), t < 0.12
    lift = QTransform().translate(x, down + y).rotate(turn).map(QPointF(0, -0.36))
    return [Put("helmet", x, down + y, turn, 1.0, tall), Put("lamp on" if lit else "lamp", lift.x(), lift.y() + 0.36 * (1 - tall), turn)]


def goggles(cli: str, work: float, t: float, starts: bool, lx: float, ly: float, now: float) -> list[Put]:
    top, wide = -0.80 + TOP[cli], 0.80
    u, flash = work, 0.0
    if t < LONG and starts:  # down over its eyes, past them a little, and a flash over the glass
        u = part_of(t, 0.10, 0.34) + 0.10 * lands(t - 0.34) * (t > 0.34) - 0.12 * smooth(t / 0.08) * (1 - part_of(t, 0.08, 0.16))
        flash = part_of(t, 0.42, 0.5) * (1 - part_of(t, 0.62, 0.8))
    elif t < LONG:
        u = 1 - part_of(t, 0.08, 0.32) - 0.10 * lands(t - 0.32) * (t > 0.32)
    y, size, near = go(top, -0.03, u), go(wide, 1.0, clamp(u)), clamp(u)
    out = [Put(f"strap {round(100 * y)}"), Put("goggles", 0.10 * lx * near, y + 0.07 * ly * near, 0.0, size, size)]
    if flash > 0:
        out.append(Put("glint", 0.52, y - 0.20, 45 * t, 1.1 * flash, 1.1 * flash))
    return out


def lens(cli: str, work: float, t: float, starts: bool, lx: float, ly: float, now: float) -> list[Put]:
    u = work
    if t < LONG and starts:
        u = part_of(t, 0.05, 0.42)
    elif t < LONG:
        u = 1 - part_of(t, 0.10, 0.45)
    x, y = go(0.80, 0.31, u) + 0.34 * sin(pi * u), go(0.70, -0.02, u) + 0.03 * lands(t - 0.42) * (t > 0.42)
    size, out = go(0.72, 1.0, u), []
    out.append(Put("lens", x + 0.115 * lx * u, y + 0.08 * ly * u, go(24, 0, u) - 26 * sin(pi * u), size, size))
    if t < LONG and starts and t > 0.45:
        much = part_of(t, 0.45, 0.55) * (1 - part_of(t, 0.66, 0.86))
        if much > 0:
            out.append(Put("glint", x - 0.24, y - 0.24, 60 * t, 1.15 * much, 1.15 * much))
    return out


def beret(cli: str, work: float, t: float, starts: bool, lx: float, ly: float, now: float) -> list[Put]:
    down = -0.60 + TOP[cli]
    x, y, turn, tall, out = go(0.10, -0.05, work), go(0.06, -0.02, work), go(9, -9, work), go(0.80, 1.0, work), []
    if t < LONG and starts:  # thrown up, once round, and down askew; paint flies
        u = clamp((t - 0.06) / 0.46)
        high, land = 4 * u * (1 - u), t - 0.52
        x, y = go(0.10, -0.05, u), go(0.06, -0.02, u) - 0.60 * high
        turn = go(9, 351, smooth(u)) - (360 if u >= 1 else 0)
        tall = 1 - 0.30 * max(0.0, lands(land)) if land > 0 else go(0.80, 1.05, smooth(u * 3))
        for k, (dx, dy) in enumerate(((-0.95, -0.55), (0.10, -0.95), (0.98, -0.42), (0.62, -0.80))):
            if 0 < land < 0.42:
                far = 0.55 + 0.50 * smooth(land / 0.36)
                size = (1.35 if k % 2 else 1.0) * (1 - part_of(land, 0.24, 0.42))
                out.append(Put("drop", 1.12 * dx * far, 1.12 * dy * far - 0.20 + 0.7 * land * land, 0.0, size, size))
    elif t < LONG:
        u = part_of(t, 0.06, 0.55)
        x, y, turn, tall = go(-0.05, 0.10, u), go(-0.02, 0.06, u), go(-9, 9, u) + 4 * lands(t - 0.5) * (t > 0.5), go(1.0, 0.80, u)
    return [*out, Put("beret", x, down + y, turn, 1.0, tall)]


def pencil(cli: str, work: float, t: float, starts: bool, lx: float, ly: float, now: float) -> list[Put]:
    ear, chin = (-SIDE[cli] + 0.12, 0.18, -17.0, 0.92), (0.02 + 0.26 * lx, 0.79 + 0.045 * ly, 62.0, 0.66)
    u, up = work, work
    if t < LONG and starts:  # the pad comes up, the pencil from behind its ear, once over
        up, u = part_of(t, 0.0, 0.26) + 0.08 * lands(t - 0.26) * (t > 0.26), part_of(t, 0.12, 0.55)
    elif t < LONG:
        up, u = 1 - part_of(t, 0.42, 0.68), 1 - part_of(t, 0.06, 0.46)
    x, y, turn, size = (go(a, b, u) for a, b in zip(ear, chin))
    round_ = -360 * u if t < LONG and 0 < u < 1 else 0.0
    out = [] if up <= 0.02 else [Put("pad", 0.0, go(1.25, 0.76, up), 0.0, go(0.7, 1.0, clamp(up)), clamp(up), clamp(2 * up))]
    middle = QTransform().rotate(turn).map(QPointF(0, -0.68 * size))  # it turns about its middle on its way
    spin = QTransform().rotate(turn + round_).map(QPointF(0, -0.68 * size))
    high = 0.55 * sin(pi * u) if t < LONG else 0.0
    out.append(Put("pencil", x + middle.x() - spin.x(), y + middle.y() - spin.y() - high, turn + round_, size, size))
    return out


def hat(cli: str, work: float, t: float, starts: bool, lx: float, ly: float, now: float) -> list[Put]:
    down = -0.60 + TOP[cli]
    x, y, turn = go(0.05, -0.02, work), go(-0.12, 0.035, work), go(9, -5, work)
    if t < LONG and starts:  # pulled down over its eyes, and up so that they look out from under it
        low = part_of(t, 0.06, 0.26) - part_of(t, 0.46, 0.66)
        u = part_of(t, 0.06, 0.26)
        x, y, turn = go(0.05, -0.02, u), go(-0.12, 0.035, u) + 0.24 * low, go(9, -5, u) - 3 * low
    elif t < LONG:  # lifted, as one greets
        lift, u = part_of(t, 0.05, 0.27) - part_of(t, 0.52, 0.72), part_of(t, 0.4, 0.7)
        x, y, turn = go(-0.02, 0.05, u) + 0.22 * lift, go(0.035, -0.12, u) - 0.40 * lift, go(-5, 9, u) + 14 * lift
    return [Put("hat", x, down + y, turn)]


def wings(cli: str, work: float, t: float, starts: bool, lx: float, ly: float, now: float) -> list[Put]:
    u, flap = work, 0.0
    if t < LONG and starts:  # open, and two beats
        u, flap = part_of(t, 0.0, 0.18), 34 * sin(2 * pi * (t - 0.18) / 0.27) * (1 - part_of(t, 0.5, 0.8)) * (t > 0.18)
    elif t < LONG:
        flap, u = 22 * sin(2 * pi * t / 0.26) * (1 - part_of(t, 0.16, 0.26)), 1 - part_of(t, 0.24, 0.55)
    out = []
    for side in (-1, 1):
        for k, (spread, fold, size) in enumerate(((104, 150, 0.66), (72, 136, 0.84), (40, 122, 1.0))):
            big_ = size * go(0.78, 1.0, u)
            out.append(Put("feather", side * (SIDE[cli] - 0.10), go(-0.06, 0.06, u) + 0.05 * (1 - k), side * (go(fold, spread, u) + flap * (0.5 + 0.25 * k)), side * big_, big_, 1.0, True))
    return out


def headset(cli: str, work: float, t: float, starts: bool, lx: float, ly: float, now: float) -> list[Put]:
    u, calls = work, []
    if t < LONG and starts:  # its microphone comes down, and it calls
        u = part_of(t, 0.04, 0.30) + 0.12 * lands(t - 0.30) * (t > 0.30)
        for k in range(2):
            s = (t - 0.36 - 0.18 * k) / 0.42
            if 0 < s < 1:
                calls.append(Put("call", SIDE[cli] + 0.10, 0.0, 0.0, 0.7 + 0.75 * s, 0.7 + 0.75 * s, (1 - s) * min(1.0, 5 * s)))
    elif t < LONG:
        u = 1 - part_of(t, 0.10, 0.42) + 0.06 * lands(t - 0.42) * (t > 0.42)
    squeeze = SIDE[cli]
    return [*calls, Put("headset", 0, 0, 0, squeeze, 1.0), Put("mic", -1.02 * squeeze, 0.05, go(-152, -8, u), go(0.80, 0.92, u), go(0.80, 0.92, u))]


def beanie(cli: str, work: float, t: float, starts: bool, lx: float, ly: float, now: float) -> list[Put]:
    down = -0.60 + TOP[cli]
    speed = work
    if t < LONG:
        speed = part_of(t, 0.0, 0.5) if starts else 1 - part_of(t, 0.0, 0.8)
    if t < LONG:  # how far it has turned: quicker and quicker, or slower and slower
        turn = 9 * (t * t if starts else 1.6 * t - 0.8 * t * t)
    else:
        turn = 9 + 7 * now if work and now else 0.35
    lift = -0.10 * sin(pi * clamp(t / 0.5)) * starts if t < LONG else 0.0
    blade, hub = cos(turn), down - 0.63 + lift
    out = [Put("beanie", 0, down + lift, 3 * (1 - speed))]
    out += [Put("blade", 0, hub, 0, side * blade * 0.95, 0.9 + 0.25 * abs(sin(turn))) for side in (-1, 1)]
    return [*out, Put("hub", 0, hub)]


def shield(cli: str, work: float, t: float, starts: bool, lx: float, ly: float, now: float) -> list[Put]:
    u, shake, out = work, 0.0, []
    if t < LONG and starts:  # up before it, and it rings
        u, shake = part_of(t, 0.05, 0.32) ** 2, 7 * lands(t - 0.32) * (t > 0.32)
        much = part_of(t, 0.32, 0.38) * (1 - part_of(t, 0.5, 0.7))
        if much > 0:
            out.append(Put("glint", -0.84, 0.28, 40 * t, much, much))
    elif t < LONG:
        u = 1 - part_of(t, 0.08, 0.42)
    size = go(0.74, 1.0, u)
    return [Put("shield", go(-0.94, -0.52, u), go(0.66, 0.66, u) - 0.12 * sin(pi * u), go(-16, -4, u) + shake, size, size), *out]


def cap(cli: str, work: float, t: float, starts: bool, lx: float, ly: float, now: float) -> list[Put]:
    down = -0.63 + TOP[cli]
    x, y, turn, out = go(0.05, 0.0, work), go(-0.09, 0.0, work), go(8, 0, work), []
    if t < LONG and starts:  # taken by its peak, set straight; its star flashes
        u, lift = part_of(t, 0.12, 0.36), sin(pi * clamp(t / 0.36))
        x, y, turn = go(0.05, 0.0, u), go(-0.09, 0.0, u) - 0.13 * lift, go(8, 0, u) - 5 * lands(t - 0.36) * (t > 0.36)
        much = part_of(t, 0.42, 0.52) * (1 - part_of(t, 0.68, 0.92))
        if much > 0:
            out.append(Put("glint", 0.09, down - 0.45, 90 * t, 1.6 * much, 1.6 * much))
    elif t < LONG:  # lifted once: thank you all
        lift, u = part_of(t, 0.05, 0.28) - part_of(t, 0.50, 0.72), part_of(t, 0.4, 0.7)
        x, y, turn = 0.05 * u + 0.12 * lift, -0.09 * u - 0.34 * lift, 8 * u + 11 * lift
    return [Put("cap", x, down + y, turn), *out]


def crown(cli: str, work: float, t: float, starts: bool, lx: float, ly: float, now: float) -> list[Put]:
    down = -0.66 + TOP[cli]
    x, y, turn, tall, out = go(0.12, 0.0, work), go(0.0, 0.0, work), go(13, 0, work), 1.0, []
    if t < LONG and starts:
        u = clamp(t / 0.42)
        y, x, turn = -0.42 * 4 * u * (1 - u), go(0.12, 0.0, u), go(13, 0, u)
        tall = 1 - 0.18 * max(0.0, lands(t - 0.42)) if t > 0.42 else 1.0
        for k, at in enumerate((-0.80, 0.0, 0.80)):
            much = part_of(t, 0.46 + 0.1 * k, 0.54 + 0.1 * k) * (1 - part_of(t, 0.60 + 0.1 * k, 0.76 + 0.1 * k))
            if much > 0:
                out.append(Put("glint", at, down - (0.75 if k == 1 else 0.60), 60 * t, much, much))
    elif t < LONG:
        u = part_of(t, 0.1, 0.4)
        x, turn = 0.12 * u, 13 * u + 5 * lands(t - 0.4) * (t > 0.4)
    return [Put("crown", x, down + y, turn, 1.0, tall), *out]


def beacon(cli: str, work: float, t: float, starts: bool, lx: float, ly: float, now: float) -> list[Put]:
    out = [Put("crest", 0, -0.60 + TOP[cli])]
    if t < LONG and starts:  # it calls its team
        for k in range(3):
            s = (t - 0.08 - 0.2 * k) / 0.45
            if 0 < s < 1:
                out += [Put("call", -0.30, -1.36, turn, 0.55 + 0.75 * s, 0.55 + 0.75 * s, (1 - s) * min(1.0, 5 * s)) for turn in (0, 180)]
    return out


WEAR: dict[str, Wear] = {"helmet": helmet, "goggles": goggles, "lens": lens, "beret": beret, "pencil": pencil, "hat": hat, "wings": wings,
                         "headset": headset, "beanie": beanie, "shield": shield, "captain": cap, "crown": crown, "beacon": beacon}
LEAD = "captain"  # what a lead wears
LOOPS = ("pencil", "beanie")  # they go on while it works, so they are in no kept picture then
AT_WORK = ("working", "aside", "needs", "asks")  # in the middle of a turn, also where it waits for your OK


def eye_in(gear: str, state: str, before: str, since: float) -> float:
    """How large the eye behind the magnifier is."""
    if gear != "lens":
        return 1.0
    u, was = float(state in AT_WORK), before and (before in AT_WORK)
    if before and was != bool(u) and since < LONG:
        u = part_of(since, 0.3, 0.5) if u else 1 - part_of(since, 0.05, 0.25)
    return 1 + 0.24 * u


@functools.lru_cache(maxsize=512)
def shades(base: str, second: str) -> dict[str, str]:
    dark = mixed(base, "#0c0e13", 0.66).name()
    return {"cloth": second, "light": mixed(second, "#ffffff", 0.48).name(), "bright": mixed(second, "#ffffff", 0.72).name(), "white": "#ffffff",
            "shade": mixed(second, "#101218", 0.27).name(), "dim": mixed(dark, second, 0.28).name(), "deep": dark, "dark": "#0c0e13",
            "glass": mixed(base, "#0c0e13", 0.80).name(), "shine": mixed(dark, "#ffffff", 0.30).name(), "off": mixed(dark, "#ffffff", 0.22).name(),
            "lamp": "#fff3c9", "wood": mixed(second, "#fff1d6", 0.72).name(), "steel": mixed(second, "#dfe4ee", 0.65).name(),
            "paper": mixed(second, "#ffffff", 0.84).name(), "faint": mixed(second, "#5a6070", 0.55).name(), "veil": mixed(dark, second, 0.45).name()}


def parts_of(name: str, cli: str) -> tuple[Part, ...]:
    return straps(cli, int(name.split()[1])) if name.startswith("strap") else piece(name)


def draw_piece(p: QPainter, name: str, cli: str, base: str, second: str, bold: bool) -> None:
    told = shades(base, second)
    for path, shade in parts_of(name, cli):
        if shade == "line":
            pen = QPen(EDGE, 0.15 if bold else 0.10)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(tinted(told[shade], 150 if shade == "shine" else 255))
        p.drawPath(path)


@functools.lru_cache(maxsize=256)
def reach_of(name: str, cli: str) -> QRectF:
    """As far as a piece goes, with its line."""
    out = QRectF()
    for path, _ in parts_of(name, cli):
        out = out.united(path.boundingRect())
    return out.adjusted(-0.10, -0.10, 0.10, 0.10)


@functools.lru_cache(maxsize=600)
def kept(name: str, cli: str, base: str, second: str, size: int, bold: bool) -> QPixmap:
    """A piece as a picture, size pixels to a head's radius: while it moves only its place is new."""
    room = reach_of(name, cli)
    out = QPixmap(math.ceil(room.width() * size), math.ceil(room.height() * size))
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(size, size)
        p.translate(-room.topLeft())
        draw_piece(p, name, cli, base, second, bold)
    finally:  # left open, it would end the program with the picture
        p.end()
    return out.copy()  # without what it was drawn with


LARGE = 90.0  # a head from this size on (the screen's pixels) has its pieces drawn, not kept


def draw(p: QPainter, puts: list[Put], cli: str, base: str, second: str, seen: float, behind: bool, moving: bool = False) -> None:
    """The pieces before (behind) or after the head. seen: its radius on the screen: a small one has a bolder line.
    moving: they are drawn again and again, so each is a kept picture."""
    whole, clear, bold = p.worldTransform(), p.opacity(), seen < 16
    t = p.combinedTransform()
    size = 2 * math.ceil(math.hypot(t.m21(), t.m22()) / 2 + 0.01)
    p.save()
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    for put in puts:
        if put.behind != behind or put.alpha <= 0.01:
            continue
        p.setWorldTransform(QTransform().translate(put.x, put.y).rotate(put.turn).scale(put.wide or 0.01, put.tall or 0.01) * whole)
        p.setOpacity(clear * put.alpha)
        if moving and size < LARGE:
            picture, room = kept(put.name, cli, base, second, size, bold), reach_of(put.name, cli)
            p.drawPixmap(QRectF(room.x(), room.y(), picture.width() / size, picture.height() / size), picture, QRectF(picture.rect()))
        else:
            draw_piece(p, put.name, cli, base, second, bold)
    p.restore()
