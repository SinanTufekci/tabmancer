"""Bit as moving vectors in an SVG: the window's own Bit (desktop/bitfine.py), frame after frame, turned into shapes that
move by SMIL. A frame is painted onto Pen, which writes down what a QPainter would be told; film() then finds each
shape in all the frames and gives it only the keys its way needs (keys), the parts that move as one (the body, the
head) in groups of their own. No script, no picture, sharp at any size.

    film([Seen(pose, effects, jet, shadow), ...], fps) -> (defs, svg), the feet's middle at (0, 0), in the window's pixels"""

from __future__ import annotations

import itertools
import math
import re
import sys
from collections.abc import Callable, Iterable, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainterPath, QPen, QPolygonF, QRadialGradient, QTransform

from tabmancer.bitart import GROUND
from tabmancer.desktop import bitfine
from tabmancer.desktop.bitfine import SX, SY, Drawing, Fine

Numbers = tuple[float, ...]
NEAR = 0.17  # design pixels a shape may be off its way: a third of a pixel at four times the window's size
ALIKE = 0.7  # design pixels a corner may be off where a shape is only made narrower as it turns
HOT, COOL = 1.1, 0.7  # the two flames that are drawn: under way, and floating
FLICKER = {True: ("1 1;.94 1.1;1.03 .93;.97 1.06;1 1", 0.31), False: ("1 1;1.04 .92;.97 1.07;1 1", 0.53)}
KEPT = ("_glow", "_helmet", "_trunk", "_visor", "_shoe", "_tab", "_collar", "_staff", "_flame", "RAGS", "EYE")
LOOSE = {"cape": 0.5, "head": 0.3}  # as NEAR, for parts of many points that go on changing: its cape waves all the time
FLARES = 0.64  # seconds its staff's flame takes to go through its four pictures


@dataclass
class Seen:
    """A frame of Bit. jet: how hard its rockets push (None: none on its back); shown: whether it is there at all."""

    pose: Fine
    effects: Sequence = ()
    jet: float | None = None
    shadow: bool = True
    shown: bool = True


def num(value: float, places: int = 2) -> str:
    out = f"{value:.{places}f}"
    if "." in out:
        out = out.rstrip("0").rstrip(".")
    return "0" if out in ("-0", "") else out.replace("0.", ".", 1) if out.startswith(("0.", "-0.")) else out


def row(values: Iterable[float], places: int = 2) -> str:
    out = ""
    for value in values:
        one = num(value, places)
        out += one if not out or one.startswith("-") else " " + one
    return out


# --- a way, in as few keys as it takes ----------------------------------------------------------------------------

def keys(values: Sequence[Numbers], near: float, slack: Sequence[float] = ()) -> list[int]:
    """Which frames a way needs: straight between them, it is nowhere further off than near (slack: times that, a frame)."""
    kept, at, last = [0], 0, len(values) - 1

    def fits(a: int, b: int) -> bool:
        first, end = values[a], values[b]
        for i in range(a + 1, b):
            u = (i - a) / (b - a)
            most = near * slack[i] if slack else near
            if any(abs(p + (q - p) * u - v) > most for p, q, v in zip(first, end, values[i], strict=True)):
                return False
        return True

    while at < last:
        step = 1
        while at + step * 2 <= last and fits(at, at + step * 2):
            step *= 2
        low, high = at + step, min(last, at + step * 2)
        while low < high:
            middle = (low + high + 1) // 2
            low, high = (middle, high) if fits(at, middle) else (low, middle - 1)
        at = low
        kept.append(at)
    return kept


def held(values: Sequence[Numbers | None]) -> list[Numbers]:
    """A way with no gaps: while it is not seen, a shape waits where it was, or where it will be."""
    first = next(v for v in values if v is not None)
    out, now = [], first
    for value in values:
        now = now if value is None else value
        out.append(now)
    return out


class Clock:
    """The film's own: how many frames, how long it all takes; slack: how much further off a frame may be (keys)."""

    def __init__(self, frames: int, fps: float, slack: Sequence[float] = ()) -> None:
        self.frames, self.seconds, self.slack = frames, frames / fps, slack

    def times(self, kept: Sequence[int]) -> str:
        return ";".join([num(i / self.frames, 4) for i in kept] + ["1"])

    def tail(self) -> str:
        return f'dur="{num(self.seconds, 3)}s" repeatCount="indefinite"'

    def animate(self, name: str, values: Sequence[Numbers], near: float, words: Callable[[Numbers], str], kind: str = "") -> str:
        """The element for a way; kind: a transform's."""
        kept = keys(values, near, self.slack)
        listed = [words(values[i]) for i in kept]
        what = f'<animateTransform attributeName="transform" type="{kind}"' if kind else f'<animate attributeName="{name}"'
        return f'{what} values="{";".join([*listed, listed[-1]])}" keyTimes="{self.times(kept)}" {self.tail()}/>'

    def steps(self, name: str, values: Sequence[str]) -> str:
        """The element for what changes at once."""
        kept = [i for i, value in enumerate(values) if i == 0 or value != values[i - 1]]
        return (f'<animate attributeName="{name}" calcMode="discrete" values="{";".join(values[i] for i in kept)}" '
                f'keyTimes="{";".join(num(i / self.frames, 4) for i in kept)}" {self.tail()}/>')


def moved(clock: Clock, inner: str, kind: str, values: Sequence[Numbers], near: float, about: str = "") -> str:
    """A group that goes this way; one that does not move is only put there."""
    still = {"translate": (0.0, 0.0), "scale": (1.0, 1.0), "rotate": (0.0,)}[kind]
    places = 3 if kind == "scale" else 1

    def words(value: Numbers) -> str:
        if kind == "scale" and abs(value[0] - value[1]) < 0.0005:
            value = value[:1]
        return row(value, places) + about

    if all(abs(a - b) <= near / 2 for value in values for a, b in zip(value, values[0], strict=True)):
        if all(abs(a - b) < 0.0005 for a, b in zip(values[0], still, strict=True)):
            return inner
        return f'<g transform="{kind}({words(values[0])})">{inner}</g>'
    return f'<g transform="{kind}({words(values[0])})">{clock.animate("", values, near, words, kind)}{inner}</g>'


# --- a frame, written down --------------------------------------------------------------------------------------

@dataclass
class Shape:
    """One shape in one frame, in its part's own space."""

    key: tuple
    part: str
    matrix: Numbers
    verbs: str  # M, L, C a point (or three) each; "o": a circle of radius 1
    points: Numbers
    paint: str  # a colour's place is taken by "tone"; else a gradient's id
    tone: Numbers
    alpha: float
    wide: float = 0.0  # a line's; 0: filled
    cap: str = "round"
    flame: float | None = None  # how long a flame is, times its picture
    odd: bool = False  # filled where an odd number of its lines go round: it has holes


def verbs_of(path: QPainterPath) -> tuple[str, Numbers]:
    verbs, points = "", []
    i, count = 0, path.elementCount()
    while i < count:
        e = path.elementAt(i)
        if e.type == QPainterPath.ElementType.CurveToElement:
            verbs += "C"
            for n in range(3):
                points += [path.elementAt(i + n).x, path.elementAt(i + n).y]
            i += 3
            continue
        verbs += "M" if e.type == QPainterPath.ElementType.MoveToElement else "L"
        points += [e.x, e.y]
        i += 1
    return verbs, tuple(points)


def words_of(verbs: str, points: Numbers, closed: bool, places: int = 2) -> str:
    out, at, was = "", 0, ""
    for verb in verbs:
        n = 6 if verb == "C" else 2
        if verb == "M" and out and closed:
            out += "Z"
        said = row(points[at:at + n], places)
        out += said if verb == was and said.startswith("-") else " " + said if verb == was else verb + said
        was, at = verb, at + n
    return out + ("Z" if closed else "")


class Pen:
    """In a QPainter's place: it keeps the shapes it is told to draw."""

    def __init__(self, gradients: dict[str, str], prefix: str = "b") -> None:
        self.shapes: list[Shape] = []
        self.gradients, self.prefix = gradients, prefix
        self.t, self.pen, self.brush, self.stack = QTransform(), None, None, []
        self.clear = 1.0
        self.tag: tuple = ()
        self.part = "root"
        self.parts = {"root": QTransform()}  # each part's own space, on the paper
        self.seen: dict[tuple, int] = {}

    # what a painter is asked
    def save(self) -> None:
        self.stack.append((QTransform(self.t), self.pen, self.brush, self.clear))

    def restore(self) -> None:
        self.t, self.pen, self.brush, self.clear = self.stack.pop()

    def transform(self) -> QTransform:
        return QTransform(self.t)

    def setTransform(self, t: QTransform) -> None:
        self.t = QTransform(t)

    worldTransform = combinedTransform = transform  # the paper has no window round it
    setWorldTransform = setTransform

    def translate(self, x, y=None) -> None:
        self.t.translate(x.x(), x.y()) if y is None else self.t.translate(x, y)

    def scale(self, x: float, y: float) -> None:
        self.t.scale(x, y)

    def rotate(self, a: float) -> None:
        self.t.rotate(a)

    def setPen(self, pen) -> None:
        self.pen = None if pen == Qt.PenStyle.NoPen else pen if isinstance(pen, QPen) else QPen(pen)

    def setBrush(self, brush) -> None:
        self.brush = None if brush == Qt.BrushStyle.NoBrush else brush

    def setOpacity(self, clear: float) -> None:
        self.clear = clear

    def opacity(self) -> float:
        return self.clear

    def nothing(self, *_what) -> None:
        """What a flat picture has no use for."""

    setRenderHint = setClipPath = setCompositionMode = compositionMode = nothing

    def drawPath(self, path: QPainterPath) -> None:
        if isinstance(path, Burning):
            self.put("s", (), QColor("#000000"), 0.0, flame=1.0)
        elif isinstance(path, Lined):
            was, self.pen, self.brush = (self.pen, self.brush), QPen(self.brush, path.wide), None
            self.drawPath(QPainterPath(path))
            self.pen, self.brush = was
        elif self.brush is None and self.tag == ("cape",):  # its line: each piece by itself, for most of them keep still
            verbs, points = verbs_of(path)
            for one in re.findall("M[LC]*", verbs):
                long = sum(6 if verb == "C" else 2 for verb in one)
                self.add(one, points[:long])
                points = points[long:]
        elif not path.isEmpty():
            self.add(*verbs_of(path), odd=path.fillRule() == Qt.FillRule.OddEvenFill)

    def fillPath(self, path: QPainterPath, brush) -> None:
        was, self.pen, self.brush = (self.pen, self.brush), None, brush
        self.drawPath(path)
        self.pen, self.brush = was

    def drawEllipse(self, middle: QPointF, rx: float, ry: float) -> None:
        kept = QTransform(self.t)
        self.t.translate(middle.x(), middle.y())
        if self.pen is not None:  # a line keeps its width
            path = QPainterPath()
            path.addEllipse(QPointF(0, 0), rx, ry)
            self.drawPath(path)
        elif rx > 0 and ry > 0:
            self.t.scale(rx, ry)
            self.add("o", ())
        self.t = kept

    def drawRoundedRect(self, box: QRectF, rx: float, ry: float) -> None:
        path = QPainterPath()
        path.addRoundedRect(box, rx, ry)
        self.drawPath(path)

    def drawLine(self, *ends) -> None:
        line = ends[0] if isinstance(ends[0], QLineF) else QLineF(*ends)
        path = QPainterPath(line.p1())
        path.lineTo(line.p2())
        self.drawPath(path)

    def drawArc(self, box: QRectF, start: int, long: int) -> None:
        path = QPainterPath()
        path.arcMoveTo(box, start / 16)
        path.arcTo(box, start / 16, long / 16)
        brush, self.brush = self.brush, None
        self.drawPath(path)
        self.brush = brush

    def drawPolygon(self, points: QPolygonF) -> None:
        path = QPainterPath()
        path.addPolygon(points)
        path.closeSubpath()
        self.drawPath(path)

    # what it writes down
    def add(self, verbs: str, points: Numbers, odd: bool = False) -> None:
        if self.brush is not None:
            self.put(verbs, points, self.brush, 0.0, odd=odd and verbs.count("M") > 1)
        if self.pen is not None:
            self.put(verbs, points, self.pen.color(), self.pen.widthF(),
                     "butt" if self.pen.capStyle() == Qt.PenCapStyle.FlatCap else "round")

    def put(self, verbs: str, points: Numbers, brush, wide: float, cap: str = "round", flame: float | None = None, odd: bool = False) -> None:
        paint, tone, alpha = self.paint_of(brush)
        spot = (*self.tag, *self.called(), verbs, paint, wide > 0)
        self.seen[spot] = nth = self.seen.get(spot, -1) + 1
        m = self.t * self.parts[self.part].inverted()[0]
        self.shapes.append(Shape((*spot, nth), self.part, (m.m11(), m.m12(), m.m21(), m.m22(), m.dx(), m.dy()), verbs, points,
                                 paint, tone, alpha * self.clear, wide, cap, flame, odd))

    @staticmethod
    def called() -> tuple[int, ...]:
        """From where in bitfine: the same shape in every frame is drawn by the same lines."""
        frame, lines = sys._getframe(2), []
        while frame is not None:
            if frame.f_code.co_filename != __file__:
                if not frame.f_code.co_filename.endswith(("bitfine.py", "faces.py")):
                    break
                lines.append(frame.f_lineno)
            frame = frame.f_back
        return tuple(lines[::-1])

    def paint_of(self, brush) -> tuple[str, Numbers, float]:
        if isinstance(brush, QBrush):
            brush = brush.gradient() or brush.color()
        if isinstance(brush, QColor):
            return "tone", (brush.red(), brush.green(), brush.blue()), brush.alphaF()
        stops = [(at, colour) for at, colour in brush.stops()]
        most = max(colour.alphaF() for _, colour in stops) or 1.0
        said = "".join(f'<stop offset="{num(at)}" stop-color="{colour.name()}"'
                       + (f' stop-opacity="{num(colour.alphaF() / most)}"' if colour.alphaF() < most else "") + "/>"
                       for at, colour in stops)
        if isinstance(brush, QRadialGradient):
            kind, where = "radialGradient", ""
        else:
            a, b = brush.start(), brush.finalStop()
            kind = "linearGradient"
            where = (f' gradientUnits="userSpaceOnUse" x1="{num(a.x())}" y1="{num(a.y())}" x2="{num(b.x())}" '
                     f'y2="{num(b.y())}"')
        name = self.gradients.setdefault(f"<{kind}{where}>{said}</{kind}>", f"{self.prefix}{len(self.gradients)}")
        return name, (), most


# --- bitfine, for shapes that stay the same shapes ---------------------------------------------------------------

class Burning(QPainterPath):
    """In the place of its staff's flame: that is drawn once (flames)."""


class Lined(QPainterPath):
    """In the place of a line made into a shape (bitfine._stroked): the line."""

    def __init__(self, path: QPainterPath, wide: float) -> None:
        super().__init__(path)
        self.wide = wide


def lit(colour: tuple[int, int, int], light: tuple[int, int, int], share: float) -> tuple[int, int, int]:
    """A lamp in its own light: the window adds that to what is there, which a picture's groups do not let through."""
    return tuple(min(255, round(a + b * share)) for a, b in zip(colour, light, strict=True))


class Whole(tuple):
    """All of it, whatever part is asked for."""

    def __getitem__(self, _at):
        return self


def _put(paths: Iterable[QPainterPath], to: Callable[[float, float], tuple[float, float]]) -> tuple[QPainterPath, ...]:
    """Paths with every point put elsewhere: the same lines and curves, whatever way it is turned."""
    made = []
    for path in paths:
        verbs, points = verbs_of(path)
        out, at = QPainterPath(), 0
        for verb in verbs:
            n = 3 if verb == "C" else 1
            spots = [QPointF(*to(points[at + 2 * i], points[at + 2 * i + 1])) for i in range(n)]
            at += 2 * n
            {"M": out.moveTo, "L": out.lineTo, "C": out.cubicTo}[verb](*spots)
        made.append(Lined(out, path.wide) if isinstance(path, Lined) else out)
    return tuple(made)


def _squeezed(paths: Iterable[QPainterPath], across: Callable[[float], float]) -> tuple[QPainterPath, ...]:
    return _put(paths, lambda x, y: (across(x), y))


@contextmanager
def steady():
    """In here a part of Bit has the same points at every turn, so that one can go over into the next, and a glow is a
    round thing that grows (bitfine cuts and flattens its shapes anew for each turn)."""
    was = {name: getattr(bitfine, name) for name in KEPT}
    laid, lidded = bitfine.Round.laid, bitfine._lidded
    trunk, visor, shoe = was["_trunk"](17.5), was["_visor"](0.0), was["_shoe"](6.8)
    behind, collar = was["_tab"](bitfine.NEXT_HALF, 55 + bitfine.NEXT), was["_collar"](1.0, 0.0)
    stroked, bitfine._stroked = bitfine._stroked, Lined
    helmet, staff = was["_helmet"].__wrapped__(35.0), was["_staff"].__wrapped__(bitfine.BELOW)
    bitfine._stroked = stroked

    def glow(p, x, y, r, colour, alpha, ry=None) -> None:
        if not isinstance(p, Pen):
            was["_glow"](p, x, y, r, colour, alpha, ry)
        elif alpha >= 2:
            soft = QRadialGradient(QPointF(0, 0), 1)
            for at, part in ((0.0, 1.0), (0.22, 0.62), (0.5, 0.2), (0.78, 0.05), (1.0, 0.0)):
                soft.setColorAt(at, QColor(*colour, round(255 * part)))
            p.save()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(soft)
            p.setOpacity(alpha / 255)
            p.drawEllipse(QPointF(x, y), r, r if ry is None else ry)
            p.restore()

    def across_glass(turn: float) -> Callable[[float], float]:
        """Where the glass is on a head turned so far: its two sides, and all that lies on it between them."""
        front = bitfine.Round(35, bitfine.bitart.HEAD_DEPTH, turn)
        left, right = front.x(29.0), front.x(81.0)
        return lambda x: left + (x - 29.0) / 52.0 * (right - left)

    def fewer(e, side: int) -> QPainterPath:
        """An eye, every other point of it."""
        whole = lidded(e, side)
        spots = [whole.elementAt(i) for i in range(whole.elementCount() - 1)]
        return bitfine._shape([(s.x, s.y) for n, s in enumerate(spots) if n % 2 == 0 or n in (18, 19, 37)])

    bitfine._glow = glow
    def turned_helmet(wide: float, tab: float = bitfine.TAB, half: float = bitfine.TAB_HALF) -> tuple[QPainterPath, ...]:
        """The tab on it goes its own way as it turns."""
        return _put(helmet, lambda x, y: (55 + (x - 55) * wide / 35 if y > 23.1 else 55 + tab + (x - 55 - bitfine.TAB) * half / bitfine.TAB_HALF, y))

    bitfine._helmet = turned_helmet
    bitfine._tab = lambda half, at: _squeezed(behind, lambda x: at + (x - 55 - bitfine.NEXT) * half / bitfine.NEXT_HALF)
    bitfine._collar = lambda c, s: _squeezed(collar, lambda x: x * (44.5 * abs(c) + 27 * abs(s)) / 44.5)
    bitfine._staff = lambda below: _put(staff, lambda x, y: (x, y * below / bitfine.BELOW if y > 0 else y))
    bitfine._flame = lambda _flicker: (Burning(), *(QPainterPath() for _ in range(3)))
    bitfine.RAGS = Whole(was["RAGS"])
    bitfine.EYE = lit(was["EYE"], (110, 210, 255), 0.12)
    bitfine._trunk = lambda wide: _squeezed(trunk, lambda x: 55 + (x - 55) * wide / 17.5)
    bitfine._shoe = lambda wide: _squeezed(shoe, lambda x: x * wide / 6.8)
    bitfine._visor = lambda turn: _squeezed(visor, across_glass(turn))
    bitfine.Round.laid = lambda self, path: _squeezed((path,), self.x)[0]
    bitfine._lidded = fewer
    try:
        yield
    finally:
        for name, kept in was.items():
            setattr(bitfine, name, kept)
        bitfine.Round.laid, bitfine._lidded = laid, lidded


class Parts(Drawing):
    """A pose that says, as it is painted, which part is which."""

    def __init__(self, pose: Fine) -> None:
        super().__init__(pose)
        f, b = self.f, bitfine.bitart
        for names, colour, share in (((b.BEACON_LIGHT, b.BEACON_SHINE), f.beacon_colour, 0.35 * f.beacon),
                                     ((b.CHEST_LIGHT, b.CHEST_SHINE), f.chest_colour, 0.28 * f.chest)):
            self.lit |= {name: lit(self.lit[name], colour, share) for name in names}

    def paint(self, pen: Pen, seen: Seen) -> None:
        self.legs_drawn = 0
        jet = None if seen.jet is None else (seen.jet, 0, 1)
        pen.save()
        pen.scale(SX, SY)
        pen.translate(-55, -GROUND)
        top = pen.transform()
        pen.parts |= {"floor": top, "body": self.body * top, "head": self.head * top}
        pen.restore()
        pen.part = "floor"
        self.under(pen, 1.0, jet, seen.shadow)
        self.figure(pen)
        pen.part = "floor"
        self.over(pen, 1.0, jet)
        pen.part, pen.tag = "root", ("fx",)
        for n, effect in enumerate(seen.effects):
            pen.tag = ("fx", n)
            bitfine.paint_effects(pen, [effect])

    def within(self, pen: Pen, part: str, tag: tuple, painted: Callable[[], None]) -> None:
        was = pen.part, pen.tag
        pen.part, pen.tag = part, tag
        painted()
        pen.part, pen.tag = was

    def arm(self, p: Pen, side: int) -> None:
        self.within(p, "body", ("arm", side), lambda: super(Parts, self).arm(p, side))

    def leg(self, p: Pen, i: int, side: int) -> None:
        self.legs_drawn += 1
        self.within(p, "floor", ("leg", self.legs_drawn, side), lambda: super(Parts, self).leg(p, i, side))

    def trunk(self, p: Pen) -> None:
        self.within(p, "body", ("trunk",), lambda: super(Parts, self).trunk(p))

    def head_and_face(self, p: Pen) -> None:
        self.within(p, "head", ("head",), lambda: super(Parts, self).head_and_face(p))

    def ear(self, p: Pen, x: float, edge: QColor) -> None:
        side = min((-1, 1), key=lambda s: abs(55 + self.turned(s * 35.5, head=True)[0] - x))
        self.within(p, "head", ("ear", side), lambda: super(Parts, self).ear(p, x, edge))

    def light(self, p: Pen) -> None:
        self.within(p, "head", ("light",), lambda: super(Parts, self).light(p))

    def cape(self, p: Pen) -> None:
        self.within(p, "body", ("cape",), lambda: super(Parts, self).cape(p))

    def wand(self, p: Pen) -> None:
        self.within(p, "body", ("wand",), lambda: super(Parts, self).wand(p))

    def prop(self, p: Pen) -> None:
        part = "head" if self.f.prop in ("bulb", "gear", "dots") else "floor" if self.f.prop == "laptop" else "body"
        self.within(p, part, ("prop", self.f.prop), lambda: super(Parts, self).prop(p))

    def jetpack(self, p: Pen, jet, near: bool) -> None:
        self.within(p, "body", ("jet",), lambda: super(Parts, self).jetpack(p, jet, near))

    @staticmethod
    def flame(p: Pen, thrust: float, beat: int, n: int) -> None:
        """Only how long it is: its picture is drawn once (flames)."""
        hot = thrust > 0.82
        p.save()
        p.translate(0, 10.4)
        p.put("f" if hot else "g", (), QColor("#000000"), 0.0, flame=(9.5 + 15 * thrust) / (9.5 + 15 * (HOT if hot else COOL)))
        p.restore()


# --- all of them together ------------------------------------------------------------------------------------------

@dataclass
class Track:
    """A shape through the film: what it is in each frame (None: not there)."""

    first: Shape
    frames: list[Shape | None]


def ordered(frames: Sequence[Sequence[tuple]]) -> list[tuple]:
    """The shapes of every frame in one order, each frame's own order kept."""
    after: dict[tuple, dict[tuple, None]] = {}
    before: dict[tuple, int] = {}
    known: set[tuple[tuple, tuple]] = set()
    for one in frames:
        for key in one:
            after.setdefault(key, {})
            before.setdefault(key, 0)
        for a, b in itertools.pairwise(one):
            if (a, b) not in known:
                known.add((a, b))
                after[a][b] = None
                before[b] += 1
    out, ready = [], [key for key, n in before.items() if not n]
    while len(out) < len(before):
        if not ready:  # two frames have it two ways: the one seen first
            ready = [min((key for key in before if before[key] > 0), key=lambda k: before[k])]
            before[ready[0]] = 0
        key = ready.pop()
        out.append(key)
        before[key] = -1
        for later in reversed(after[key]):
            if before[later] > 0:
                before[later] -= 1
                if not before[later]:
                    ready.append(later)
    return out


def flames(gradients: dict[str, str], prefix: str) -> dict[str, str]:
    """The flames of its jetpack, two pictures, and its staff's, drawn once each, that flicker by themselves."""
    made = {}
    for verb, hot in (("f", True), ("g", False)):
        pen = Pen(gradients, prefix)
        with steady():
            Drawing.flame(pen, HOT if hot else COOL, 0, 0)
        inner = "".join(still(s) for s in pen.shapes)
        values, long = FLICKER[hot]
        made[verb] = (f'<g><animateTransform attributeName="transform" type="scale" values="{values}" dur="{long}s" '
                      f'repeatCount="indefinite"/><g transform="translate(0-10.4)">{inner}</g></g>')
    made["s"] = ""
    lamp, white, light = bitfine.SPIRIT, (255, 255, 255), 0.14
    for n in range(4):
        pen = Pen(gradients, prefix)
        for path, colour in zip(bitfine._flame(n), (bitfine.EDGE, *(QColor(*tone) for tone in (
                lit(bitfine._mix(lamp, bitfine.FLAME_DARK, 0.35), lamp, light), lit(lamp, lamp, light), bitfine._mix(lamp, white, 0.8)))), strict=True):
            bitfine._fill(pen, path, colour)
        shown = ";".join("visible" if i == n else "hidden" for i in range(4))
        made["s"] += (f'<g visibility="{"hidden" if n else "visible"}"><animate attributeName="visibility" calcMode="discrete" values="{shown}" '
                      f'dur="{FLARES}s" repeatCount="indefinite"/>{"".join(still(s) for s in pen.shapes)}</g>')
    return made


def look_of(shape: Shape) -> str:
    """How a shape is filled or lined, as attributes."""
    tone = "#" + "".join(f"{round(v):02x}" for v in shape.tone) if shape.paint == "tone" else f"url(#{shape.paint})"
    if not shape.wide:
        return f' fill="{tone}"' + (' fill-rule="evenodd"' if shape.odd else "")
    return (f' fill="none" stroke="{tone}" stroke-width="{num(shape.wide)}" stroke-linejoin="round"'
            + (' stroke-linecap="round"' if shape.cap == "round" else ""))


def still(shape: Shape) -> str:
    """A shape where it stands."""
    clear = f' opacity="{num(shape.alpha)}"' if shape.alpha < 0.995 else ""
    m = shape.matrix
    if shape.verbs == "o" and abs(m[1]) + abs(m[2]) < 1e-6:
        return (f'<ellipse cx="{num(m[4])}" cy="{num(m[5])}" rx="{num(abs(m[0]))}" ry="{num(abs(m[3]))}"{look_of(shape)}{clear}/>')
    put = "" if m == (1, 0, 0, 1, 0, 0) else f' transform="matrix({row(m, 3)})"'
    if shape.verbs == "o":
        return f'<circle r="1"{put}{look_of(shape)}{clear}/>'
    if abs(m[0] - 1) + abs(m[1]) + abs(m[2]) + abs(m[3] - 1) < 1e-6:  # only put there: its points are
        shifted = tuple(v + m[4 + i % 2] for i, v in enumerate(shape.points))
        if not shape.paint.startswith("b"):
            return f'<path d="{words_of(shape.verbs, shifted, not shape.wide)}"{look_of(shape)}{clear}/>'
    return f'<path{put} d="{words_of(shape.verbs, shape.points, not shape.wide or shape.verbs[-1] == "C")}"{look_of(shape)}{clear}/>'


def narrowed(shapes: Sequence[Shape | None]) -> list[Shape | None]:
    """A shape that only gets narrower and goes to a side, as what lies on a turning head does: the same points in every
    frame, and that in its matrix. Any other as it is."""
    base = max((s for s in shapes if s is not None), key=lambda s: max(s.points[::2]) - min(s.points[::2]))
    xs = base.points[::2]
    left, wide = min(xs), max(xs) - min(xs)
    if wide < 1e-3:
        return list(shapes)
    made: list[Shape | None] = []
    for s in shapes:
        if s is None or s.points == base.points:
            made.append(s)
            continue
        if any(abs(a - b) > 0.02 for a, b in zip(s.points[1::2], base.points[1::2], strict=True)):
            return list(shapes)
        own = s.points[::2]
        by = (max(own) - min(own)) / wide  # by its two ends: what lies on it keeps to it
        put = min(own) - by * left
        if by <= 0 or any(abs(by * x + put - y) > ALIKE for x, y in zip(xs, own, strict=True)):
            return list(shapes)
        a, b, c, d, x, y = s.matrix
        made.append(replace(s, points=base.points, matrix=(a * by, b * by, c, d, x + a * put, y + b * put)))
    return made


def piece_of(track: Track, clock: Clock, burning: dict[str, str]) -> tuple[str, list[tuple], list[bool]]:
    """A shape with what of itself changes; its ways as a whole; and when it is there."""
    shapes, first = track.frames, track.first
    if first.points and any(s is not None and s.points != first.points for s in shapes):
        shapes = narrowed(shapes)
    there = [s is not None and s.alpha > 0.012 for s in shapes]
    if first.verbs in burning:
        inner = burning[first.verbs]
        inner = moved(clock, inner, "scale", held([None if s is None else (1.0, s.flame) for s in shapes]), 0.03)
    else:
        parts, closed = "", not first.wide or first.verbs.endswith("C") and first.points[:2] == first.points[-2:]
        points = held([None if s is None else s.points for s in shapes])
        near = LOOSE.get(first.key[0], NEAR)
        if any(abs(a - b) > near / 2 for value in points for a, b in zip(value, points[0], strict=True)):
            parts += clock.animate("d", points, near, lambda value: words_of(first.verbs, value, closed, 1))
        if first.tone:
            tones = held([None if s is None else s.tone for s in shapes])
            if any(abs(a - b) > 5 for value in tones for a, b in zip(value, tones[0], strict=True)):
                parts += clock.animate("stroke" if first.wide else "fill", tones, 9,
                                       lambda value: "#" + "".join(f"{round(v):02x}" for v in value))
        alphas = held([None if s is None else (s.alpha,) for s in shapes])
        changes = any(abs(value[0] - alphas[0][0]) > 0.02 for value in alphas)
        if changes:
            parts += clock.animate("opacity", alphas, 0.04, lambda value: num(value[0]))
        clear = f' opacity="{num(alphas[0][0])}"' if alphas[0][0] < 0.995 else ""
        name = "circle" if first.verbs == "o" else "use" if first.verbs[0] == "u" else "path"
        what = ('r="1"' if name == "circle" else f'href="#{first.verbs[1:]}"' if name == "use" else
                f'd="{words_of(first.verbs, points[0], closed)}"')
        inner = f"<{name} {what}{look_of(first)}{clear}" + (f">{parts}</{name}>" if parts else "/>")
    ways = []
    for s in shapes:
        if s is None:
            ways.append(None)
            continue
        a, b, c, d, x, y = s.matrix
        wide = math.hypot(a, b) or 1e-6
        ways.append((x, y, math.degrees(math.atan2(b, a)), wide, (a * d - b * c) / wide))
    ways = held(ways)
    turned, unwound = 0.0, []
    for i, (x, y, a, wide, tall) in enumerate(ways):  # the short way round, over a half turn too
        if i:
            a = turned + (a - turned + 180) % 360 - 180
        turned = a
        unwound.append((x, y, a, wide, tall))
    return inner, unwound, there


def film(frames: Sequence[Seen], fps: float, prefix: str = "b", slack: Sequence[float] = ()) -> tuple[str, str]:
    """Bit's frames as one moving drawing. (The gradients it needs, itself.) slack: where it is seen small, a frame may
    be that many times further off."""
    clock, gradients = Clock(len(frames), fps, slack), {}
    burning = flames(gradients, prefix)
    drawn: list[dict[tuple, Shape]] = []
    with steady():
        for seen in frames:
            pen = Pen(gradients, prefix)
            if seen.shown:
                Parts(seen.pose).paint(pen, seen)
            drawn.append({s.key: s for s in pen.shapes})
    tracks: list[Track] = []
    for key in ordered([list(one) for one in drawn]):
        found = [one.get(key) for one in drawn]
        first = next(s for s in found if s is not None)
        if any(s is not None and s.alpha > 0.012 for s in found):
            tracks.append(Track(first, found))
    tracks, bent = limbs(tracks, clock, prefix)
    gradients |= bent
    pieces: list[tuple[str, str, tuple, tuple]] = []  # (part, inner, its way, when)
    for track in tracks:
        inner, ways, there = piece_of(track, clock, burning)
        near = tuple(tuple(round(v, 2) for v in way) for way in ways)
        if pieces and pieces[-1][0] == track.first.part and pieces[-1][2] == near and pieces[-1][3] == tuple(there):
            pieces[-1] = (pieces[-1][0], pieces[-1][1] + inner, near, tuple(there))
        else:
            pieces.append((track.first.part, inner, near, tuple(there)))
    poses = [Parts(seen.pose) for seen in frames]
    out, run, part_now = "", "", ""
    for part, inner, ways, there in [*pieces, ("", "", (), ())]:
        if part != part_now:
            out += in_part(part_now, run, poses, clock) if part_now else ""
            run, part_now = "", part
        if part:
            made = moved(clock, inner, "scale", [way[3:] for way in ways], 0.01)
            made = moved(clock, made, "rotate", [way[2:3] for way in ways], 0.5)
            made = moved(clock, made, "translate", [way[:2] for way in ways], NEAR if part != "root" else NEAR * SX)
            if not all(there):
                made = f'<g visibility="{"visible" if there[0] else "hidden"}">' + clock.steps(
                    "visibility", ["visible" if seen else "hidden" for seen in there]) + made + "</g>"
            run += made
    listed = "".join(re.sub(r"^<(\w+)", rf'<\1 id="{name}"', words) for words, name in gradients.items())
    return listed, out


def limbs(tracks: list[Track], clock: Clock, prefix: str) -> tuple[list[Track], dict[str, str]]:
    """An arm or a leg is one bent line drawn three times, each thinner: its way is kept once, and used."""
    made: list[Track] = []
    bent: dict[str, str] = {}
    known: dict[tuple, str] = {}
    for track in tracks:
        first = track.first
        points = tuple(None if s is None else s.points for s in track.frames)
        if not (first.wide and first.key[0] in ("arm", "leg") and first.verbs in ("MLCL", "MC")):
            made.append(track)
            continue
        if points not in known:
            known[points] = name = f"{prefix}w{len(known)}"
            values = held(points)
            bent[f'<path d="{words_of(first.verbs, values[0], False)}">'
                 + clock.animate("d", values, NEAR, lambda value, v=first.verbs: words_of(v, value, False, 1)) + "</path>"] = name
        name = f"u{known[points]}"
        made.append(Track(replace(first, verbs=name, points=()), [None if s is None else replace(s, verbs=name, points=()) for s in track.frames]))
    return made, bent


def in_part(part: str, inner: str, poses: Sequence[Parts], clock: Clock) -> str:
    """What is in a part's own space, in the film's: where the floor, the body and the head go."""
    if part == "root":
        return inner
    if part in ("body", "head"):
        if part == "head":
            inner = moved(clock, inner, "rotate", [(d.f.tilt,) for d in poses], 0.25, " 55 52")
            inner = moved(clock, inner, "translate", [(0.0, d.f.head_y) for d in poses], NEAR)
        inner = moved(clock, inner, "rotate", [(d.f.lean,) for d in poses], 0.25, " 55 70")
        inner = moved(clock, inner, "translate", [(d.f.hip[0], d.f.hip[1] + (3.0 if d.f.sitting else -bitfine.UP)) for d in poses], NEAR)
        inner = f'<g transform="translate(-55-{num(GROUND)})">{inner}</g>'
        inner = moved(clock, inner, "scale", [(d.f.wide or 1 + (1 - d.f.squash) * 0.4, d.f.squash) for d in poses], 0.003)
        inner = moved(clock, inner, "translate", [(55.0, GROUND - d.f.lift) for d in poses], NEAR)
    return f'<g transform="scale({num(SX, 4)} {num(SY, 4)})translate(-55-{num(GROUND)})">{inner}</g>'
