"""What stands on a member's head by its work: a helmet, goggles, a magnifier, a beret, a pencil, a hat, wings. In the
lighter shade its marks are in, in a head's own space (its middle at (0, 0), its radius 1), within a kept picture."""

from __future__ import annotations

import functools
from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPainterPathStroker, QTransform

from .. import facemarks

GEAR = facemarks.GEAR
EARS = {"claude": 1.0, "agy": 0.88, "codex": 0.97}
TOP = {"claude": 0.0, "agy": 0.07, "codex": -0.06}  # how much lower its top is than a disc's


def big(path: QPainterPath) -> QPainterPath:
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


def turned(path: QPainterPath, degrees: float, x: float, y: float) -> QPainterPath:
    return QTransform().translate(x, y).rotate(degrees).map(path)


def both(a: QPainterPath, b: QPainterPath) -> QPainterPath:
    return small(big(a).united(big(b)).simplified())


def cut(a: QPainterPath, b: QPainterPath) -> QPainterPath:
    return small(big(a).intersected(big(b)))


def without(a: QPainterPath, b: QPainterPath) -> QPainterPath:
    return small(big(a).subtracted(big(b)))


def tube(path: QPainterPath, width: float) -> QPainterPath:
    pen = QPainterPathStroker()
    pen.setWidth(100 * width)
    return small(pen.createStroke(big(path)))


Part = tuple[QPainterPath, str]  # a shape, and its shade: "cloth", "light", "shade", "deep", "glass", "shine"


@functools.cache
def parts(gear: str, cli: str) -> tuple[Part, ...]:
    """From the back to the front. The first ones that are cloth get the dark line round them."""
    down = TOP[cli]
    if gear == "helmet":
        dome = cut(disc(0, -0.60 + down, 0.93, 0.66), box(-2, -2, 2, -0.60 + down))
        brim = box(-1.10, -0.665 + down, 1.10, -0.545 + down, 0.06)
        ridge = cut(both(box(-0.15, -1.33 + down, 0.15, -0.66 + down, 0.09), box(-0.1, -1, 0.1, -0.7)), box(-2, -2, 2, -0.665 + down))
        return ((both(both(dome, brim), ridge), "line"), (dome, "cloth"),
                (without(dome, dome.translated(-0.13, -0.05)), "shade"), (ridge, "light"),
                (without(ridge, ridge.translated(-0.05, 0)), "shade"), (brim, "light"), (box(-1.02, -0.59 + down, 1.02, -0.555 + down, 0.02), "shade"))
    if gear == "goggles":
        strap = cut(disc(0, 0, 1.03), box(-2, -0.86 + down, 2, -0.68 + down))
        left, right = disc(-0.29, -0.80 + down, 0.27, 0.24), disc(0.29, -0.80 + down, 0.27, 0.24)
        rims = both(both(left, right), box(-0.1, -0.86 + down, 0.1, -0.76 + down))
        glass = [disc(x, -0.80 + down, 0.18, 0.155) for x in (-0.29, 0.29)]
        return ((strap, "deep"), (rims, "line"), (rims, "cloth"), (without(rims, rims.translated(-0.03, -0.05)), "shade"),
                *((one, "glass") for one in glass),
                *((turned(box(-0.03, -0.10, 0.03, 0.10, 0.03), 32, x - 0.05, -0.81 + down), "shine") for x in (-0.29, 0.29)))
    if gear == "lens":
        at = QPointF(0.31, 0.0)
        ring = tube(disc(at.x(), at.y(), 0.36), 0.105)
        stem = turned(box(-0.075, 0.0, 0.075, 0.50, 0.07), -42, at.x() + 0.265, at.y() + 0.30)
        return ((both(ring, stem), "line"), (stem, "shade"), (turned(box(-0.075, 0.13, 0.03, 0.50, 0.05), -42, at.x() + 0.265, at.y() + 0.30), "cloth"),
                (ring, "cloth"), (without(ring, ring.translated(-0.025, -0.035)), "shade"))
    if gear == "beret":
        cloth = turned(disc(0, 0, 0.92, 0.33), -9, -0.10, -0.90 + down)
        slack = turned(disc(0, 0, 0.40, 0.25), 24, -0.76, -0.74 + down)
        whole = both(cloth, slack)
        band = cut(turned(box(-0.86, -0.06, 0.86, 0.06, 0.05), -6, 0.02, -0.64 + down), disc(0, 0, 1.02))
        stalk = turned(box(-0.045, -0.15, 0.045, 0.04, 0.04), 14, -0.02, -1.20 + down)
        return ((both(both(whole, band), stalk), "line"), (stalk, "shade"), (band, "deep"), (whole, "cloth"),
                (without(whole, whole.translated(0.05, -0.10)), "shade"), (turned(disc(0, 0, 0.34, 0.06), -14, -0.02, -1.08 + down), "light"))
    if gear == "pencil":
        x, y = -EARS[cli] - 0.03, -0.42
        body = [turned(shape, -17, x, y) for shape in (box(-0.10, -0.62, 0.10, 0.52, 0.02), box(-0.10, -0.80, 0.10, -0.64, 0.05))]
        tip = QPainterPath(QPointF(-0.10, 0.52))
        for spot in ((0.10, 0.52), (0.0, 0.76)):
            tip.lineTo(*spot)
        tip.closeSubpath()
        lead = QPainterPath(QPointF(-0.035, 0.675))
        for spot in ((0.035, 0.675), (0.0, 0.76)):
            lead.lineTo(*spot)
        lead.closeSubpath()
        tip, lead = turned(tip, -17, x, y), turned(lead, -17, x, y)
        return ((both(both(body[0], body[1]), tip), "line"), (body[0], "cloth"), (turned(box(0.03, -0.62, 0.10, 0.52, 0.0), -17, x, y), "shade"),
                (body[1], "deep"), (tip, "light"), (lead, "deep"))
    if gear == "hat":
        crown = QPainterPath(QPointF(-0.60, -0.66 + down))
        crown.cubicTo(QPointF(-0.60, -1.05 + down), QPointF(-0.50, -1.30 + down), QPointF(-0.24, -1.27 + down))
        crown.quadTo(QPointF(0.0, -1.14 + down), QPointF(0.24, -1.27 + down))
        crown.cubicTo(QPointF(0.50, -1.30 + down), QPointF(0.60, -1.05 + down), QPointF(0.60, -0.66 + down))
        crown.closeSubpath()
        brim = QPainterPath(QPointF(-1.22, -0.74 + down))
        brim.quadTo(QPointF(0.0, -0.60 + down), QPointF(1.22, -0.74 + down))
        brim.quadTo(QPointF(0.95, -0.46 + down), QPointF(0.0, -0.475 + down))
        brim.quadTo(QPointF(-0.95, -0.46 + down), QPointF(-1.22, -0.74 + down))
        band = cut(crown, box(-1, -0.84 + down, 1, -0.60 + down))
        return ((both(crown, brim), "line"), (crown, "cloth"), (without(crown, crown.translated(-0.12, -0.02)), "shade"), (band, "deep"),
                (brim, "light"), (without(brim, brim.translated(0.0, -0.055)), "shade"))
    if gear == "wings":
        out: list[Part] = []
        for side in (-1, 1):
            feathers = []
            for far, high, angle, low in ((0.62, 0.135, -58, -0.10), (0.50, 0.12, -34, 0.05), (0.37, 0.10, -10, 0.18)):
                one = turned(box(0.0, -high, far, high, high), angle, EARS[cli] - 0.06, low)
                feathers.append(one if side > 0 else QTransform.fromScale(-1, 1).map(one))
            whole = both(both(feathers[0], feathers[1]), feathers[2])
            out.append((whole, "line"))
            out += [(feathers[2], "shade"), (feathers[1], "cloth"), (feathers[0], "light")]
        return tuple(out)
    return ()


BEHIND = ("wings",)  # drawn before the head
EDGE = QColor(14, 17, 23, 215)


def draw(p: QPainter, gear: str, cli: str, second: str, base: str, edged: bool, fill: Callable, trace: Callable, mixed: Callable) -> None:
    """edged: large enough for the dark line round it."""
    shade = {"cloth": second, "light": mixed(second, "#ffffff", 0.45), "shade": mixed(second, "#101218", 0.26),
             "deep": mixed(base, "#0c0e13", 0.62), "glass": mixed(base, "#0c0e13", 0.72), "shine": mixed(second, "#ffffff", 0.5)}
    for path, what in parts(gear, cli):
        if what == "line":
            trace(p, path, EDGE, 0.10 if edged else 0.16)
        else:
            fill(p, path, shade[what])
