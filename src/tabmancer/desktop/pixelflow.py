"""A message in the space (graphspace): a body of small squares that runs along the link from one head to another. It has
its sender's colour and comes into its receiver's on the way; the user's own is cream. Each kind of message moves in
its own way (KINDS), leaves its head and goes into the other in its own way (LEAVES, ARRIVALS).

The nose of a body runs a path, and every square of it runs the same path a little later: a quick nose draws the body
out long and thin, a standing one gathers it to a ball. The path is worked out once, as a Flow is made; all the rest
follows from the time alone, so a frame can be left out or asked for again, and nothing jumps.

Flow is numbers in, numbers out: Flow.frame says which squares there are at a moment, in the screen's pixels, under the
heads and over them, and which part of the screen they touch. paint puts squares on the screen, each on whole pixels of
it. With motion reduced (still) a Flow is one still body in the middle of its link, for a moment."""

from __future__ import annotations

import functools
import itertools
import math
from bisect import bisect_left
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import NamedTuple

from PySide6.QtGui import QColor, QPainter, QTransform

from . import look

Spot = tuple[float, float]
Point = tuple[float, float, float]  # along, up (to the top of the screen), pace

TAU = 2 * math.pi
HZ = 60  # samples of a path in a second
CELL = 3.0  # pixels from one square to the next
SIDE = 2.7  # and a square's own side
BROAD, BROAD_OWN = 7.0, 8.0  # pixels: half of a body where it is fullest
CREAM = "#efe6d3"
TONES = (0.58, 0.26, -0.02, -0.44)  # lit rim, light, plain, shade: over 0 to white, under 0 to the ground
HUES = 24  # steps from the one's colour to the other's
LETTERS = 60, 2400  # a message this short is a short body, and one this long the longest
REPORT = 300, 1200  # words: the same of a report
STILL = 1.6  # seconds a still body stands


def clamp(v: float, a: float = 0.0, b: float = 1.0) -> float:
    return a if v < a else min(v, b)


def mix(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def smooth(u: float) -> float:
    u = clamp(u)
    return u * u * (3 - 2 * u)


def hump(u: float, a: float = 0.0, b: float = 1.0) -> float:
    """Up and down again, softly, as u goes from a to b."""
    return math.sin(math.pi * clamp((u - a) / (b - a))) ** 2


def chance(n: int) -> float:
    """0 to 1, by the look of it at random, and always the same for the same whole number."""
    t = ((n ^ 0x9E3779B9) * 0x85EBCA6B) & 0xFFFFFFFF
    t ^= t >> 13
    t = (t * 0xC2B2AE35) & 0xFFFFFFFF
    return (t ^ (t >> 16)) / 4294967296


# --- a movement: a smooth curve by a few points, run at their pace -----------------------------------------------------

ROWS = 120  # a curve is kept as so many steps, even in time
PIECES = 10  # and made of so many between two points


class Curve:
    """Through [along, up, pace] points (it cuts their corners a little): a loop in it is round however long the link is."""

    def __init__(self, points: Sequence[Point]) -> None:
        p = [points[0], points[0], *points, points[-1], points[-1]]
        rows: list[Point] = []
        for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
            rows += [(q * a[0] + r * b[0] + s * c[0] + t * d[0], q * a[1] + r * b[1] + s * c[1] + t * d[1],
                      q * a[2] + r * b[2] + s * c[2] + t * d[2]) for q, r, s, t in _WEIGHTS]
        rows.append(points[-1])
        when = [0.0]
        for a, b in itertools.pairwise(rows):
            when.append(when[-1] + math.hypot(b[0] - a[0], b[1] - a[1]) / max(0.03, (a[2] + b[2]) / 2))
        self.long = when[-1]  # seconds, at a speed of one pixel a second
        self.rows: list[Point] = []
        i = 1
        for n in range(ROWS + 1):
            t = self.long * n / ROWS
            while i < len(when) - 1 and when[i] < t:
                i += 1
            u = clamp((t - when[i - 1]) / max(1e-6, when[i] - when[i - 1]))
            a, b = rows[i - 1], rows[i]
            self.rows.append((mix(a[0], b[0], u), mix(a[1], b[1], u), mix(a[2], b[2], u)))
        self.rows.append(self.rows[-1])

    def at(self, u: float) -> Point:
        f = clamp(u) * ROWS
        i = int(f)
        u = f - i
        a, b = self.rows[i], self.rows[i + 1]
        return a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u


_WEIGHTS = tuple(((1 - t) ** 3 / 6, (3 * t**3 - 6 * t * t + 4) / 6, (-3 * t**3 + 3 * t * t + 3 * t + 1) / 6, t**3 / 6)
                 for t in (k / PIECES for k in range(PIECES)))


def ring(cx: float, cy: float, r: float, start: float, end: float, pace: float = 1.0) -> list[Point]:
    """Points round a ring, in degrees: 0 onward along the link, 90 up."""
    n = max(1, round(abs(end - start) / 45))
    turns = (math.radians(mix(start, end, i / n)) for i in range(n + 1))
    return [(cx + r * 1.1 * math.cos(a), cy + r * 1.1 * math.sin(a), pace) for a in turns]


# --- out of a head, and into one ---------------------------------------------------------------------------------------


class Now(NamedTuple):
    """How a body is where it is just then."""

    wide: float = 1.0  # its breadth
    loose: float = 0.0  # 0 a tidy body, 1 burst open
    light: float = 0.0  # -1 darker, 1 lighter
    over: bool = False  # before the head, else behind it


class Compass(NamedTuple):
    """How the link stands at a head: a unit's length towards the other one, and up, aside from it."""

    x: float
    y: float
    up_x: float
    up_y: float


PLAIN_NOW = Now()


@dataclass(frozen=True)
class Door:
    """A leaving or an arriving: [towards the other one, up, pace] in the head's radii, from its middle."""

    speed: float
    points: Callable[[float, Compass], Sequence[Point]]
    more: Callable[[float, float, float, bool], Now] = lambda u, out, up, before: PLAIN_NOW  # out, up: in radii
    turned: bool = False  # it is another one for another direction of the link

    def curve(self, r: float, way: Compass) -> Curve:
        return _door_curve(self, round(r, 1), way if self.turned else None)


@functools.lru_cache(maxsize=256)
def _door_curve(door: Door, r: float, way: Compass | None) -> Curve:
    return Curve([(x * r, y * r, v) for x, y, v in door.points(r, way or Compass(1.0, 0.0, 0.0, -1.0))])


def before(out: float, up: float, way: Compass) -> bool:
    """What goes round a head goes behind it: only its lower rim may be crossed, so its eyes stay free. In radii."""
    return out * way.y + up * way.up_y > 0.8 and math.hypot(out, up) > 1.15


def _slung(r: float, way: Compass) -> list[Point]:
    """To all: every part runs the same round, clockwise from up on the left, and lets go where its own link begins."""
    start, far = -math.pi * 0.7, (r + 9) / r
    turn = math.atan2(way.y, way.x) - start
    while turn < math.pi * 1.4:
        turn += TAU
    out: list[Point] = [(0, 0, 0.3)]
    n = round(turn / (TAU / 9))
    for i in range(n):
        a, g = start + turn * i / n, far * 1.09 * (1 if i else 0.8)
        x, y = g * math.cos(a), g * math.sin(a)
        out.append((x * way.x + y * way.y, x * way.up_x + y * way.up_y, 0.5 + 0.5 * min(1, i / 3)))
    return [*out, (0.9, 0, 0.9), (1, 0, 0.9)]


def _burst(u: float, out: float, up: float, _before: bool) -> Now:
    opened = hump(u**0.75, 0.02, 0.98)
    return Now(1 + 0.3 * opened, 0.9 * opened, 0.8 * opened, up > 1.9)


LEAVES = {
    "hop": Door(170, lambda r, w: [(0, 0, 0.3), (-0.3, -0.1, 0.3), (-0.3, 0, 0.35), (0.3, 0.05, 0.6), (0.8, 0, 0.8), (1, 0, 0.8)]),
    "shot": Door(230, lambda r, w: [(0, 0, 0.3), (0.5, 0, 0.7), (1, 0, 1)]),
    "push": Door(120, lambda r, w: [(0, 0, 0.3), (0.5, 0.25, 0.5), (0.3, -0.25, 0.5), (0.75, 0.1, 0.7), (1, 0, 1)]),
    "wind": Door(235, lambda r, w: [(0, 0, 0.3), *ring(0, 0, 0.6, 200, 110, 0.5), *ring(0, 0, 2, 40, -230, 1),
                                    *ring(0, 0, 1.5, -285, -325, 0.9), (1, 0, 0.8)],
                 lambda u, out, up, front: Now(0.62 + 0.38 * u * u, over=front)),
    "sling": Door(230, _slung, lambda u, out, up, front: Now(over=front), turned=True),
}
ARRIVALS = {
    "slip": Door(110, lambda r, w: [(1, 0, 0.8), (0.5, 0, 0.7), (-0.2, 0, 0.4), (-0.3, 0.15, 0.3), (0, 0, 0.3)],
                 lambda u, out, up, front: Now(1 - 0.4 * u)),
    "dive": Door(190, lambda r, w: [(1, 0, 1), (0.4, 0, 0.8), (0, 0, 0.5)]),
    "turn": Door(150, lambda r, w: [(1, 0, 0.5), *ring(0, 0, 1.42, 25, 200, 0.85), (-0.8, -0.7, 0.7), (0, 0, 0.4)],
                 lambda u, out, up, front: Now(1 - 0.4 * u, over=front)),
    "burst": Door(130, lambda r, w: [(1, 0, 1), (1.2, 1.2, 1.2), (0.8, 2.7, 0.8), (0, 3.2, 0.3), (-0.3, 2.7, 0.5),
                                     (0, 0.8, 1.4), (0, 0, 1)], _burst),
    "knock": Door(120, lambda r, w: [(1, 0, 1), (1.05, 0, 0.5), (1.9, 0.15, 0.5), (1.9, 0.1, 0.3), (1, 0, 1), (0, 0, 1)],
                  lambda u, out, up, front: Now(1 + 0.3 * hump(u, 0, 0.4))),
    "splash": Door(200, lambda r, w: [(1, 0, 0.9), *ring(0, 0, 1.5, 20, 330, 1), *ring(0, 0, 0.8, 375, 420, 0.7), (0, 0, 0.4)],
                   lambda u, out, up, front: Now(0.95 - 0.5 * u, light=0.4 * hump(u), over=front)),
}

# --- the kinds ---------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Kind:
    """How a message moves: [along, up, pace] in pixels from the speaker's rim, for a way of so many pixels."""

    leave: str
    arrive: str
    breath: float  # seconds the speaker draws breath
    lasts: tuple[float, float]  # seconds from nose to tail, of a short message and of a long one
    speed: float
    points: Callable[[float], Sequence[Point]]
    more: Callable[[float, float], Now] = lambda u, pace: PLAIN_NOW
    trembles: bool = False  # where it stands
    train: bool = False  # several bodies, nose to tail


def _question(gap: float) -> list[Point]:
    x, back = gap - 14, min(44.0, 0.5 * gap)
    return [(0, 0, 0.6), (0.25 * gap, 8, 1), (x - 0.3 * gap, 15, 1.1), (x - 4, 17, 0.8), (x + 7, 6, 0.6), (x - 6, -9, 0.7),
            (x - back + 8, -15, 0.5), (x - back - 6, -9, 0.13), (x - back - 1, 0, 0.2), (x - back + 14, 2, 0.7), (x, 0, 0.7), (gap, 0, 0.6)]


def _answer(gap: float) -> list[Point]:
    r = min(17.0, 0.2 * gap + 3)
    return [(0, 0, 0.8), (0.2 * gap, -1, 1), *ring(0.5 * gap, r - 1, r, -90, 270), (0.8 * gap, -1, 1), (gap, 0, 0.8)]


def _done(gap: float) -> list[Point]:
    h = min(46.0, 20 + 0.16 * gap)
    return [(0, 0, 0.7), (0.12 * gap, 0.6 * h, 1.1), (0.38 * gap, 1.25 * h, 0.9), (0.62 * gap, 1.25 * h, 0.9), (0.92 * gap, 0.7 * h, 1.3), (gap, 0, 1.2)]


def _report(gap: float) -> list[Point]:
    n = max(2, round(gap / 55))
    leaps = [q for i in range(n) for q in (((i + 0.5) * gap / n, 22, 1.05), ((i + 1) * gap / n, -8, 0.95))]
    return [(0, 0, 0.7), *leaps[:-1], (gap - 8, 0, 0.95), (gap, 0, 0.7)]


def _own(gap: float) -> list[Point]:
    h, r = min(26.0, 8 + 0.1 * gap), min(17.0, 0.1 * gap + 5)
    return [(0, 0, 0.8), (0.14 * gap, 0.45 * h, 1), (0.32 * gap, 0.95 * h, 1.05), *ring(0.5 * gap, h + r, r, -90, 270),
            (0.68 * gap, 0.95 * h, 1.05), (0.88 * gap, 0.45 * h, 1.1), (gap, 0, 0.9)]


KINDS = {
    # two light hops
    "plain": Kind("hop", "slip", 0.28, (0.36, 0.75), 175,
                  lambda gap: [(0, 0, 0.6), (0.12 * gap, 5, 0.8), (0.3 * gap, 18, 1.1), (0.5 * gap, -3, 1), (0.7 * gap, 13, 1.1), (0.9 * gap, 2, 0.7), (gap, 0, 0.6)]),
    # runs up, turns back, waits there a moment, then goes in slowly round the head
    "question": Kind("hop", "turn", 0.36, (0.34, 0.6), 215, _question, lambda u, pace: Now(light=0.5 * clamp(1 - pace * 2.2))),
    # quick and slim, with one loop
    "answer": Kind("shot", "dive", 0.16, (0.26, 0.5), 330, _answer, lambda u, pace: Now(0.8)),
    # one high leap; bursts open over the listener and falls in
    "done": Kind("hop", "burst", 0.36, (0.17, 0.26), 210, _done, lambda u, pace: Now(1.15)),
    # dash, stop and tremble, dash, from side to side; knocks before it gets in
    "trouble": Kind("push", "knock", 0.2, (0.24, 0.4), 330,
                    lambda gap: [(0, 0, 0.8), (0.16 * gap, 7, 1.2), (0.31 * gap, 15, 0.05), (0.33 * gap, 15, 0.05), (0.48 * gap, 1, 1.3),
                               (0.63 * gap, -14, 0.05), (0.65 * gap, -14, 0.05), (0.82 * gap, -5, 1.3), (gap, 0, 1)],
                    lambda u, pace: Now(1 + 0.2 * clamp(1.25 - 2.5 * pace), light=-0.45), trembles=True),
    # one body round the speaker's head like a hoop; at each link a part of it lets go
    "all": Kind("sling", "slip", 0.3, (0.42, 0.42), 210,
                lambda gap: [(0, 0, 0.9), (0.2 * gap, 5, 1), (0.5 * gap, 11, 1.1), (0.8 * gap, 5, 0.9), (gap, 0, 0.6)], lambda u, pace: Now(0.9)),
    # several bodies, leaping one after the other like dolphins
    "report": Kind("hop", "slip", 0.34, (0.27, 0.27), 150, _report, lambda u, pace: Now(0.92), train=True),
    # the user's: winds up round their dot, one great leap with a turn at its top, once round the head and in
    "own": Kind("wind", "splash", 0.3, (0.55, 0.9), 260, _own, lambda u, pace: Now(1.12, light=0.3 * hump(u, 0.2, 0.8))),
}


@functools.lru_cache(maxsize=256)
def _kind_curve(name: str, long: int) -> Curve:
    return Curve(KINDS[name].points(float(long)))


# --- the link ----------------------------------------------------------------------------------------------------------


class Line:
    """A link's way from the one's middle to the other's, by its length: where, and which way it goes there."""

    STEP = 4.0

    def __init__(self, points: Sequence[Spot]) -> None:
        far = [0.0]
        for a, b in itertools.pairwise(points):
            far.append(far[-1] + math.dist(a, b))
        self.long = max(1.0, far[-1])
        n = self.n = max(2, math.ceil(self.long / self.STEP))
        spots = []
        for i in range(n + 1):
            s = far[-1] * i / n
            k = max(1, min(len(points) - 1, bisect_left(far, s)))
            u = (s - far[k - 1]) / ((far[k] - far[k - 1]) or 1.0)
            (ax, ay), (bx, by) = points[k - 1], points[k]
            spots.append((ax + (bx - ax) * u, ay + (by - ay) * u))
        cx, cy = spots[-1][0] - spots[0][0], spots[-1][1] - spots[0][1]
        # Which side is up: to the top of the screen; where the way is nearly upright, to the right. One for all of it.
        turn = (1 if cx > 0 else -1) if abs(cx) > 0.12 * math.hypot(cx, cy) else (1 if cy > 0 else -1)
        self.rows = []
        for i, (x, y) in enumerate(spots):
            (ax, ay), (bx, by) = spots[max(0, i - 2)], spots[min(n, i + 2)]
            d = math.hypot(bx - ax, by - ay) or 1.0
            dx, dy = (bx - ax) / d, (by - ay) / d
            self.rows.append((x, y, dx, dy, turn * dy, -turn * dx))

    def at(self, s: float) -> tuple[float, ...]:
        """x, y, along (dx, dy), up (nx, ny)."""
        f = clamp(s / self.long) * self.n
        i = min(self.n - 1, int(f))
        u = f - i
        return tuple([a + (b - a) * u for a, b in zip(self.rows[i], self.rows[i + 1])])


# --- a message ---------------------------------------------------------------------------------------------------------


class Path(NamedTuple):
    """What a nose does, HZ times a second: from the speaker's middle into the listener's."""

    seconds: float
    out: float  # how long of it is the leaving
    into: float  # and the arriving
    rows: list[tuple[float, ...]]  # x, y, dx, dy, speed, wide, loose, light, how far along the link (a share)
    over: list[bool]
    quickest: float  # pixels a second


@dataclass(eq=False)
class Body:
    """One of a message's: when its nose is there, how long it takes to pass, and its share of the squares."""

    n: int
    out: float
    lasts: float
    weight: float
    path: Path
    end: float
    draws: dict[int, float] = field(default_factory=dict)  # the squares' own chances


class Square(NamedTuple):
    x: float  # its middle, on the screen
    y: float
    side: float
    ink: QColor


class Frame(NamedTuple):
    under: list[Square]  # drawn under the heads
    over: list[Square]  # and over them; never over names
    boxes: list[tuple[float, float, float, float]]  # left, top, right, bottom of each body


NOTHING = Frame([], [], [])
AS_IT_WAS = (1.0, 0.0, 0.0)  # a view: how much larger, and how far aside


NEXT = 0.38  # seconds between two bodies of a train


def cars(weight: float) -> int:
    return 5 if weight > 0.75 else 4 if weight > 0.4 else 3


def weighs(letters: int, kind: str = "") -> float:
    """How long its words are, 0 to 1: twice as many are always the same step."""
    if kind == "report":
        return clamp((letters / 6 - REPORT[0]) / (REPORT[1] - REPORT[0]))
    return clamp(math.log(max(1, letters) / LETTERS[0]) / math.log(LETTERS[1] / LETTERS[0]))


def passes(kind: str, weight: float) -> float:
    """Seconds from the first of it out of its speaker to the last."""
    how = KINDS.get(kind, KINDS["plain"])
    return mix(*how.lasts, weight) + (NEXT * (cars(weight) - 1) if how.train else 0.0)


def _box(squares: Sequence[Square]) -> list[tuple[float, float, float, float]]:
    if not squares:
        return []
    xs, ys = [q[0] for q in squares], [q[1] for q in squares]
    return [(min(xs) - CELL, min(ys) - CELL, max(xs) + CELL, max(ys) + CELL)]


class Flow:
    """One message on its way. All places are the screen's as it was when this was made."""

    def __init__(self, kind: str, way: Sequence[Spot], rims: tuple[float, float], colours: tuple[str, str], start: float, *,
                 weight: float = 0.35, own: bool = False, many: int = 1, seed: float = 0.5, still: bool = False) -> None:
        """way: from the one's middle to the other's; rims: their heads' radii; colours: theirs; weight: 0 short words to 1
        long ones (weighs); many: to how many this is said at once, each with its own Flow and the same start and seed."""
        self.kind = "own" if own else kind if kind in KINDS else "plain"
        self.how = KINDS["plain" if still else self.kind]
        self.start, self.own, self.many, self.seed, self.still = start, own, many, seed, still
        self.weight = clamp(weight)
        self.line = Line(way)
        self.rims = rims
        self.inks = _inks(CREAM, CREAM) if own else _inks(*colours)
        self.bodies: list[Body] = []
        path = self._path()
        if self.how.train and not still:
            each = [(NEXT * i, 0.6) for i in range(cars(self.weight))]
        else:
            each = [(0.0, max(1.0, 1.5 / math.sqrt(many)) if self.kind == "all" else 1.0)]
        for i, (after, part) in enumerate(each):
            lasts, out = mix(*self.how.lasts, self.weight), self.how.breath + after
            self.bodies.append(Body(i, out, lasts, part, path, out + path.seconds + lasts))
        self.leaves = start + self.bodies[0].out + path.out  # the first of it is out of the one's head
        self.lands = start + self.bodies[0].out + path.seconds - path.into  # and comes to the other's
        self.end = start + (STILL if still else self.bodies[-1].end)
        self._last: tuple[object, Frame] = (None, NOTHING)

    def _path(self) -> Path:
        line, (ra, rb) = self.line, self.rims
        gap = max(20.0, line.long - ra - rb)
        _, _, dx, dy, nx, ny = line.at(ra)
        here = Compass(dx, dy, nx, ny)
        self.toward = dx, dy  # a unit's length from the one's head to where it leaves, and from the other's to where it comes in
        _, _, dx, dy, nx, ny = line.at(line.long - rb)
        there = Compass(-dx, -dy, nx, ny)
        self.whence = -dx, -dy
        leave, arrive = LEAVES[self.how.leave], ARRIVALS[self.how.arrive]
        first, last = leave.curve(ra, here), arrive.curve(rb, there)
        course = _kind_curve("plain" if self.still else self.kind, round(gap))
        a, c = first.long / leave.speed, last.long / arrive.speed
        b = course.long / (self.how.speed * max(1.0, gap / 200) ** 0.4)  # a long way is run quicker
        n = math.ceil((a + b + c) * HZ) + 1
        cols: list[list[float]] = [[] for _ in range(6)]
        share, over = [], []
        for i in range(n):
            t = min(a + b + c, i / HZ)
            if t < a:
                u = t / a
                s, up, _ = first.at(u)
                now = leave.more(u, s / ra, up / ra, before(s / ra, up / ra, here))
            elif t <= a + b:
                u = (t - a) / b
                x, up, pace = course.at(u)
                now = self.how.more(u, pace)
                if self.how.trembles:
                    up += 2.4 * clamp(1.25 - 2.5 * pace) * math.sin(u * 110)
                s = ra + x / round(gap) * (line.long - ra - rb)
            else:
                u = (t - a - b) / c
                x, up, _ = last.at(u)
                now = arrive.more(u, x / rb, up / rb, before(x / rb, up / rb, there))
                s = line.long - x
            on = min(max(s, ra), line.long - rb)  # within a head it goes on straight, as the link leaves its rim
            x, y, dx, dy, nx, ny = line.at(on)
            for col, v in zip(cols, (x + dx * (s - on) + nx * up, y + dy * (s - on) + ny * up, now.wide, now.loose, now.light, 0.0)):
                col.append(v)
            share.append(s / line.long)
            over.append(now.over)
        for col in cols[:5]:
            _soften(col, 2)
        xs, ys, wide, loose, light, _ = cols
        speeds, ways = [], []
        lx, ly = here.x, here.y
        for i in range(n):  # as it goes; where it hardly moves it keeps the way it had
            j, k = max(0, i - 1), min(n - 1, i + 1)
            dx, dy = xs[k] - xs[j], ys[k] - ys[j]
            d = math.hypot(dx, dy)
            speed = d * HZ / ((k - j) or 1)
            speeds.append(speed)
            if d > 1e-6:
                turn = 0.16 + 0.72 * clamp(speed / 60)
                lx, ly = mix(lx, dx / d, turn), mix(ly, dy / d, turn)
            d = math.hypot(lx, ly) or 1.0
            lx, ly = lx / d, ly / d
            ways.append((lx, ly))
        _soften(speeds, 2)
        rows = [(x, y, dx, dy, v, w, o, lag, s) for x, y, (dx, dy), v, w, o, lag, s
                in zip(xs, ys, ways, speeds, wide, loose, light, share)]
        rows.append(rows[-1])
        over.append(over[-1])
        return Path((n - 1) / HZ, a, c, rows, over, max(speeds))

    # --- what the heads want to know ---

    def nose(self, now: float, view: tuple[float, float, float] = AS_IT_WAS) -> Spot | None:
        """Where the first body's nose is, for the eyes that follow it; None before it leaves and once it is in."""
        b = self.bodies[0]
        t = now - self.start - b.out
        if self.still or not 0.0 <= t <= b.path.seconds:
            return None
        x, y = b.path.rows[int(t * HZ)][:2]
        return x * view[0] + view[1], y * view[0] + view[2]

    def told(self, now: float) -> float:
        """How much of it has left the speaker: 0 to 1."""
        first, last = self.bodies[0], self.bodies[-1]
        return self._share(now, first.out + first.path.out, last.out + last.path.out + last.lasts)

    def heard(self, now: float) -> float:
        """How much of it is in the listener: 0 to 1."""
        first, last = self.bodies[0], self.bodies[-1]
        return self._share(now, first.out + first.path.seconds - first.path.into, last.end - 0.5 * last.path.into)

    def _share(self, now: float, a: float, b: float) -> float:
        return 1.0 if self.still else clamp((now - self.start - a) / max(0.05, b - a))

    # --- a moment of it ---

    def frame(self, now: float, view: tuple[float, float, float] = AS_IT_WAS,
              pull: tuple[Spot, Spot] = ((0.0, 0.0), (0.0, 0.0))) -> Frame:
        """Its squares now. view: how the map went since it was made; pull: how far its two heads were dragged since then.
        Asked again for the same moment it is the same frame: once for what to draw anew, once for drawing it."""
        key = now, view, pull
        if self._last[0] == key:
            return self._last[1]
        under: list[Square] = []
        over: list[Square] = []
        boxes: list[tuple[float, float, float, float]] = []
        t = now - self.start
        if self.still:
            if 0.0 <= t < STILL:
                b = self.bodies[0]  # as it is with its middle half way
                half = b.path.out + (b.path.seconds - b.path.out - b.path.into) / 2
                self._squares(b, b.out + half + b.lasts / 2, view, pull, under, over)
                boxes = _box([*under, *over])
        else:
            for b in self.bodies:
                if b.out < t < b.end:
                    m, n = len(under), len(over)
                    self._squares(b, t, view, pull, under, over)
                    boxes += _box(under[m:] + over[n:])
        self._last = key, Frame(under, over, boxes)
        return self._last[1]

    def _squares(self, b: Body, now: float, view: tuple[float, float, float], pull: tuple[Spot, Spot],
                 under: list[Square], over: list[Square]) -> None:
        """The body is laid over a raster that glides with its nose, so its front never flickers; a square at its edge is
        the smaller the less of it is covered, so none pops."""
        path, t0, lasts = b.path, now - b.out, b.lasts
        zoom, vx, vy = view
        (ax, ay), (bx, by) = pull
        ends = path.seconds

        def place(t: float) -> tuple[float, float, tuple[float, ...], int]:
            f = clamp(t, 0.0, ends) * HZ
            k = int(f)
            u = f - k
            p, q = path.rows[k], path.rows[k + 1]
            row = tuple([v + (w - v) * u for v, w in zip(p, q)])
            s = clamp(row[8])
            return row[0] * zoom + vx + ax + (bx - ax) * s, row[1] * zoom + vy + ay + (by - ay) * s, row, k

        broad = (BROAD_OWN if self.own else BROAD) * 1.08 * min(1.1, math.sqrt(b.weight) * 1.03) * mix(0.9, 1.06, self.weight)
        seed = self.seed * TAU + b.n * 1.7
        ox, oy, _, _ = place(t0)
        come, go = 1 / min(0.34, path.out * 0.9), 1 / min(0.40, path.into * 0.8)
        lo, hi = max(0, int((t0 - lasts) * HZ)), min(len(path.rows) - 1, int(t0 * HZ) + 1)
        if lo >= hi:
            return
        rows, befores = path.rows, path.over
        deepest: dict[int, float] = {}
        whose: dict[int, int] = {}
        spine: list[tuple] = []
        least, most = lasts / LEAST, CELL * LAID / zoom
        lag, step = max(0.0, t0 - ends), 0.0
        while lag <= lasts and lag <= t0:
            t = t0 - lag
            f = t * HZ
            k = int(f)
            u = f - k
            (x, y, dx, dy, v, wide, loose, light, s), (x1, y1, dx1, dy1, v1, wide1, loose1, light1, s1) = rows[k], rows[k + 1]
            v += (v1 - v) * u
            step = min(least, most / (v + 1.0))  # the next is laid down nearly a square further back
            along, lag = lag / lasts, lag + step
            loose += (loose1 - loose) * u
            here = min(1.0, t * come + 0.1, (ends - t) * go + 0.1, 1 - 1.5 * loose)
            if here <= 0:
                continue
            x, y, dx, dy, s = x + (x1 - x) * u, y + (y1 - y) * u, dx + (dx1 - dx) * u, dy + (dy1 - dy) * u, s + (s1 - s) * u
            wide, light = wide + (wide1 - wide) * u, light + (light1 - light) * u
            q = clamp(s)
            x, y = x * zoom + vx + ax + (bx - ax) * q, y * zoom + vy + ay + (by - ay) * q
            v *= zoom
            ball = 1 - smooth((v - 12) / 110) if v < 122 else 0.0
            form = _FORM[int(along * 100)]
            w = broad * wide * clamp((230 / (v + 40)) ** 0.3, 0.72, 1.2) * mix(form, 0.55 + 0.45 * form, ball)
            w *= clamp(min(t / 0.06, (ends - t) / 0.07))
            if w < 0.4:
                continue
            wave = (0.5 + 2.6 * along) * (1 - ball) * math.sin(TAU * (along * lasts * 2 - now * 2.1) + seed)
            x -= dy * wave
            y += dx * wave
            if ball > 0:  # it mills about
                a, r = now * 5 + seed + along * TAU * 0.8, broad * 0.45 * along * ball
                x += math.cos(a) * r
                y += math.sin(a) * r
            band = math.sin(TAU * (along * 1.5 - now * 1.15) + seed) * 0.42
            mine = len(spine)
            spine.append((y, w, here, band, self.inks[round(HUES * smooth((s - 0.2) / 0.6))], round(light * 4), befores[k]))
            reach = w + 0.5 * CELL
            gx, gy = (x - ox) / CELL, (y - oy) / CELL
            far = reach / CELL
            for j in range(math.ceil(gy - far), math.floor(gy + far) + 1):
                e = (j - gy) * (j - gy)
                span = far * far - e
                if span <= 0:
                    continue
                span = math.sqrt(span)
                base = j * 4096
                for g in range(math.ceil(gx - span), math.floor(gx + span) + 1):
                    key = base + g
                    deep = far - math.sqrt((g - gx) * (g - gx) + e)  # in squares; 1 and more: all of it is covered
                    if deep > deepest.get(key, 0.0):
                        deepest[key] = deep
                        whose[key] = mine
        draws = b.draws
        for key, deep in deepest.items():
            y, w, here, band, inks, light, before_it = spine[whose[key]]
            j = (key + 2048) // 4096
            g = key - j * 4096
            h = draws.get(key)
            if h is None:
                h = draws[key] = chance(g * 7919 + j * 104729 + b.n * 31)
            size = deep if deep < 1 else 1.0
            built = (here - h * 0.8) * 5
            if built < 1:
                size *= smooth(built)
            if size < 0.2:
                continue
            py = oy + j * CELL
            up = (y - py) / w
            up = 1.0 if up > 1 else max(up, -1.0)
            lit, edge = up * 0.75 + band, deep < 1.4
            tone = 0 if edge and up > 0.35 else 1 if lit > 0.32 else 2 if lit > -0.42 and not (edge and up < -0.3) else 3
            (over if before_it else under).append(Square(ox + g * CELL, py, SIDE * (0.35 + 0.65 * size), inks[light, tone]))
        # Single ones: they hop out of its back on the way, and are all of it when it bursts.
        many = round(104 * b.weight * (1.118 if self.own else 1.0) / self.many**0.25)
        opened = any(rows[i][6] > 0.02 for i in range(lo, hi + 1))
        for i in range(0, many, 1 if opened else 11):
            lag = (i + 0.5) / many
            t = t0 - lag * lasts
            if t < 0 or t > ends:
                continue
            x, y, row, k = place(t)
            loose, e = row[6], chance(i * 3 + 2)
            h, g = chance(i * 3 + 1), chance(i * 3 + 3)
            if loose > 0.02:
                far, a = 30 * loose * math.sqrt(0.15 + 0.85 * h), e * TAU + now * 0.8
                x += math.cos(a) * far
                y += math.sin(a) * far * 0.85 - 4 * loose
                size = smooth(loose * 4) * mix(0.7, 1.1, g)
            elif i % 11 == 0:
                j = (now * (1 + 0.8 * e) + g * 5) % 1
                x -= row[2] * 8 * j
                y -= (6 + 11 * h) * 4 * j * (1 - j) + broad * 0.5
                size = 4 * j * (1 - j) * smooth(row[4] * zoom / 60) * 0.85 * clamp(min(t, ends - t) / 0.15)
            else:
                continue
            if size > 0.25:
                ink = self.inks[round(HUES * smooth((row[8] - 0.2) / 0.6))][round(row[7] * 4), i % 3]
                (over if path.over[k] else under).append(Square(x, y, SIDE * min(1.1, size), ink))


LAID = 1.3  # of a square: how far apart a body is laid down over the raster
LEAST = 14  # and at so many places at least, as it stands

# a body's outline from nose to tail, in hundredths
_FORM = tuple(math.sin(math.pi / 2 * lag / 0.24) ** 0.7 if lag < 0.24 else mix(0.16, 1.0, 1 - ((lag - 0.24) / 0.76) ** 1.5)
              for lag in (i / 100 for i in range(101)))


def _soften(v: list[float], times: int) -> None:
    """No corners in time: about a twentieth of a second."""
    for _ in range(times):
        v[1:-1] = [0.25 * a + 0.5 * b + 0.25 * c for a, b, c in zip(v, v[1:], v[2:])]


@functools.lru_cache(maxsize=256)
def _inks(one: str, two: str) -> tuple[dict[tuple[int, int], QColor], ...]:
    """For each step from the one's colour to the other's: by how light it is (in quarters) and by its tone."""
    ground, white, a, b = QColor(look.GROUND), QColor("#ffffff"), QColor(one), QColor(two)

    def tint(c: QColor, to: QColor, u: float) -> QColor:
        return QColor(round(mix(c.red(), to.red(), u)), round(mix(c.green(), to.green(), u)), round(mix(c.blue(), to.blue(), u)))

    out = []
    for step in range(HUES + 1):
        base = tint(a, b, step / HUES)
        lights = ((light, n, tone + light / 16) for light in range(-4, 5) for n, tone in enumerate(TONES))
        out.append({(light, n): tint(base, white if u > 0 else ground, min(1.0, abs(u))) for light, n, u in lights})
    return tuple(out)


# --- on the screen -----------------------------------------------------------------------------------------------------


def paint(p: QPainter, squares: Iterable[Square]) -> None:
    """Squares into a painter whose units are the screen's pixels (its own, larger ones too: at 125 % a square stands on
    whole pixels all the same). Whatever is built of squares goes through here."""
    p.save()
    p.resetTransform()
    m = p.deviceTransform()  # what the screen's scale and the widget's place do
    k, left, top = m.m11() or 1.0, m.dx(), m.dy()
    p.setWorldTransform(QTransform(1 / k, 0, 0, 1 / k, -left / k, -top / k))
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    fill = p.fillRect
    for x, y, side, ink in squares:
        s = round(side * k) or 1
        fill(round(x * k + left - s / 2), round(y * k + top - s / 2), s, s, ink)
    p.restore()
