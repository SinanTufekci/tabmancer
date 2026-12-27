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
from .pixelpictures import (
    CELL,
    SIDE,
    Spot,
    Square,
    cell_at,
    chance,
    clamp,
    full_at,
    mix,
    smooth,
    stamp,
    tint,
    whole,
)

Row = tuple[float, float, float]  # along, up (to the top of the screen), pace
Point = Row | tuple[float, float, float, float]  # and how many seconds it waits there

TAU = 2 * math.pi
HZ = 60  # samples of a path in a second
BROAD, BROAD_OWN = 7.0, 8.0  # pixels: half of a body where it is fullest
CREAM = "#efe6d3"
TONES = (0.58, 0.26, -0.02, -0.44)  # lit rim, light, plain, shade: over 0 to white, under 0 to the ground
HUES = 24  # steps from the one's colour to the other's
LETTERS = 60, 2400  # a message this short is a short body, and one this long the longest
REPORT = 300, 1200  # words: the same of a report
STILL = 1.6  # seconds a still body stands


def hump(u: float, a: float = 0.0, b: float = 1.0) -> float:
    """Up and down again, softly, as u goes from a to b."""
    return math.sin(math.pi * clamp((u - a) / (b - a))) ** 2


# --- a movement: a smooth curve by a few points, run at their pace -----------------------------------------------------

ROWS = 120  # a curve is kept as so many steps, even in time
PIECES = 10  # and made of so many between two points


class Curve:
    """Through [along, up, pace] points (it cuts their corners a little): a loop in it is round however long the link is.
    speed: pixels a second at pace 1, for the points at which it waits."""

    def __init__(self, points: Sequence[Point], speed: float = 1.0) -> None:
        p = [points[0], points[0], *points, points[-1], points[-1]]
        drawn: list[Row] = []
        for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
            drawn += [(q * a[0] + r * b[0] + s * c[0] + t * d[0], q * a[1] + r * b[1] + s * c[1] + t * d[1],
                       q * a[2] + r * b[2] + s * c[2] + t * d[2]) for q, r, s, t in _WEIGHTS]
        drawn.append(points[-1][:3])
        waits = {min((j + 1) * PIECES, len(drawn) - 1): q[3] * speed for j, q in enumerate(points) if len(q) > 3}
        rows, when, holds = [drawn[0]], [0.0], []
        for i, (a, b) in enumerate(itertools.pairwise(drawn)):
            if i in waits:
                holds.append((when[-1], when[-1] + waits[i]))
                rows.append(a)
                when.append(when[-1] + waits[i])
            rows.append(b)
            when.append(when[-1] + math.hypot(b[0] - a[0], b[1] - a[1]) / max(0.03, (a[2] + b[2]) / 2))
        self.long = when[-1]  # seconds, at a speed of one pixel a second
        self.holds = [(a / self.long, b / self.long) for a, b in holds]  # from when to when it waits, as shares of it
        self.steps = ROWS * (3 if holds else 1)
        self.rows: list[Row] = []
        i = 1
        for n in range(self.steps + 1):
            t = self.long * n / self.steps
            while i < len(when) - 1 and when[i] < t:
                i += 1
            u = clamp((t - when[i - 1]) / max(1e-6, when[i] - when[i - 1]))
            a, b = rows[i - 1], rows[i]
            self.rows.append((mix(a[0], b[0], u), mix(a[1], b[1], u), mix(a[2], b[2], u)))
        self.rows.append(self.rows[-1])

    def at(self, u: float) -> Row:
        f = clamp(u) * self.steps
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
    seconds: float = 0.0  # how long it takes, whatever the head's size, in place of a speed

    def curve(self, r: float, way: Compass) -> Curve:
        return _door_curve(self, round(r, 1), way if self.turned else None)


@functools.lru_cache(maxsize=256)
def _door_curve(door: Door, r: float, way: Compass | None) -> Curve:
    return Curve([(p[0] * r, p[1] * r, p[2]) for p in door.points(r, way or Compass(1.0, 0.0, 0.0, -1.0))])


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
    "in": Door(0, lambda r, w: [(1, 0, 1), (0, 0, 1)], seconds=0.1),  # its picture is there already: nothing more to see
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
    lasts: tuple[float, float]  # seconds from nose to tail, of a short message and of a long one (long: what takes it from its weight)
    speed: float
    points: Callable[[float], Sequence[Point]]
    more: Callable[[float, float], Now] = lambda u, pace: PLAIN_NOW
    trembles: bool = False  # where it stands
    train: bool = False  # several bodies, nose to tail
    quicker: bool = True  # on a long way
    aimed: Callable[[float, Site], Sequence[Point]] | None = None  # in place of points: they depend on where the heads stand
    forms: Callable[[Site, Path, list[tuple[float, float]]], list[Form]] | None = None  # the pictures it becomes; when it waits
    like: str = ""  # which of KINDS it is, a special one
    long: Callable[[float], float] | None = None
    part: float = 1.0  # how full its body is
    there: int | None = None  # at which of its waits it is with its listener, one that stands there before it goes in
    alone: bool = False  # the next one between the two waits till it is there
    stays: bool = False  # it is in only once its wait there is over, and the next one waits for that
    where: Callable[[float, float, Site], Now] | None = None  # in place of more: by where on its way it is (along, up)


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
def _kind_curve(how: Kind, long: int, speed: float) -> Curve:
    return Curve(how.points(float(long)), speed)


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


class Site(NamedTuple):
    """Where the two heads stand, for a way that ends at a place of its own beside one of them."""

    line: Line
    ra: float
    rb: float
    weight: float = 0.35  # how long the words are
    scale: float = 1.0  # of a square: less on a small map
    mark: Spot | None = None  # a place of its own the message goes by, from the listener's middle on the screen

    @property
    def leftward(self) -> bool:
        return self.line.rows[-1][0] < self.line.rows[0][0]

    @property
    def hat(self) -> float:
        """How far over the listener's middle the top of its hat is."""
        return self.rb + HAT

    def beside(self, x: float, y: float) -> Spot:
        """A place so far from the listener's middle on the screen, as a point of the way: along from the speaker's rim, up."""
        rim = self.line.long - self.rb
        ax, ay, dx, dy, nx, ny = self.line.at(rim)
        bx, by = self.line.rows[-1][:2]
        x, y = bx + x - ax, by + y - ay
        return rim - self.ra + x * dx + y * dy, x * nx + y * ny


HAT = 11.0


class Brush(NamedTuple):
    """What draws a form out of single squares needs to know."""

    at: Callable[[float], Spot]  # where the nose is at a time of its own
    spot: Callable[[Spot, float], Spot]  # where a place of the site is now, so far along the way (0 to 1)
    colour: Callable[[float], str]  # so far along it
    scale: float
    ratio: float


@dataclass(frozen=True)
class Form:
    """A picture a body becomes for a while. Times are seconds since the body began, places pixels; what takes the time
    is asked anew for each frame."""

    pic: str = ""
    start: float = 0.0  # it begins to be built out of the body
    stop: float = 0.0  # and to end:
    end: str = "back"  # as the body again; "fall": it falls apart; "in": its squares go into the listener
    rise: float = 0.36  # how long it takes to be built
    sink: float = 0.30  # and to end; falling apart takes FALLS
    at: float | None = None  # it stands where the nose is then, else it goes along with it
    dx: float | Callable[[float], float] = 0.0  # from there
    up: Callable[[float], float] = lambda t: 0.0
    frame: Callable[[float], int] | None = None  # which of its frames, else by its own time
    flip: bool | None = None  # mirrored; None: it looks the way the message goes
    more: Callable[[float], float] | None = None  # lighter or darker, -1 to 1
    lag: float | None = None  # it stands on that part of the body, 0 nose to 1 tail, and start and stop are that part's own
    beside: bool = False  # it is there beside the body, which stays
    home: Spot | None = None  # where its squares come from, on the site; None: out of the body
    paint: Callable[[float, Brush], list[Square]] | None = None  # in place of a picture: squares of its own
    hides: bool = False  # and the body is not seen from start on

    @property
    def covers(self) -> bool:
        return self.hides or bool(self.pic and not self.beside)

    def takes(self, t: float) -> float:
        """How much of the body it has, 0 to 1."""
        got = clamp((t - self.start) / (self.rise * 0.8))
        return min(got, clamp((self.stop + self.sink - t) / (self.sink * 0.8))) if self.end == "back" else got


def taken(forms: Sequence[Form], t: float, lag: float) -> float:
    """How much of a body is in its forms, at the part so many seconds behind the nose."""
    return max([form.takes(t if form.lag is None else t - lag) for form in forms if form.covers], default=0.0)


FALLS = 0.85


class Path(NamedTuple):
    """What a nose does, HZ times a second: from the speaker's middle into the listener's."""

    seconds: float
    out: float  # how long of it is the leaving
    into: float  # and the arriving
    rows: list[tuple[float, ...]]  # x, y, dx, dy, speed, wide, loose, light, how far along the link (a share)
    over: list[bool]

    def at(self, t: float) -> tuple[float, ...]:
        """Its row at a time, the nearest."""
        return self.rows[whole(clamp(t, 0.0, self.seconds) * HZ)]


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


def _box(squares: Sequence[Square]) -> list[tuple[float, float, float, float]]:
    if not squares:
        return []
    xs, ys = [q[0] for q in squares], [q[1] for q in squares]
    return [(min(xs) - CELL, min(ys) - CELL, max(xs) + CELL, max(ys) + CELL)]


APART_IN = 0.35  # seconds


def apart(frame: Frame, t: float) -> Frame:
    """What is left of a body whose listener is gone, t seconds after: its squares drift off and shrink, none at once."""
    u, out = clamp(t / APART_IN), []
    for squares in (frame.under, frame.over):
        left = []
        for i, (x, y, side, ink) in enumerate(squares):
            h, g = chance(i * 3 + 1), chance(i * 3 + 2)
            size = side * clamp((1 - u) / (0.35 + 0.65 * h))
            if size > 0.5:
                left.append(Square(x + (g - 0.5) * 26 * u, y - 9 * h * u + 20 * u * u, size, ink))
        out.append(left)
    return Frame(out[0], out[1], _box([*out[0], *out[1]]))


class Flow:
    """One message on its way. All places are the screen's as it was when this was made."""

    def __init__(self, kind: str, way: Sequence[Spot], rims: tuple[float, float], colours: tuple[str, str], start: float, *,
                 weight: float = 0.35, own: bool = False, many: int = 1, seed: float = 0.5, still: bool = False,
                 how: Kind | None = None, scale: float = 1.0, mark: Spot | None = None) -> None:
        """way: from the one's middle to the other's; rims: their heads' radii; colours: theirs; weight: 0 short words to 1
        long ones (weighs); many: to how many this is said at once, each with its own Flow and the same start and seed; how: a special
        one, in place of its kind; scale: as frame's size; mark: Site's."""
        self.kind = "own" if own else kind if kind in KINDS else "plain"
        self.how = KINDS["plain"] if still else how or KINDS[self.kind]
        self.start, self.own, self.many, self.seed, self.still = start, own, many, seed, still
        self.weight, self.scale, self.mark = clamp(weight), scale, mark
        self.line = Line(way)
        self.rims = rims
        self.inks = _inks(CREAM, CREAM) if own else _inks(*colours)
        self.colours = _colours(CREAM, CREAM) if own else _colours(*colours)
        self.bodies: list[Body] = []
        self.forms: list[Form] = []
        path = self._path()
        if self.how.train and not still:
            each = [(NEXT * i, 0.6) for i in range(cars(self.weight))]
        else:
            each = [(0.0, max(1.0, 1.5 / math.sqrt(many)) if self.kind == "all" else self.how.part)]
        for i, (after, part) in enumerate(each):
            lasts = mix(*self.how.lasts, self.weight) if self.how.long is None else self.how.long(self.weight)
            out = self.how.breath + after
            self.bodies.append(Body(i, out, lasts, part, path, out + path.seconds + lasts))
        self.leaves = start + self.bodies[0].out + path.out  # the first of it is out of the one's head
        self.passes = self.bodies[-1].out + self.bodies[-1].lasts - self.bodies[0].out  # seconds from its nose to its tail
        there = self.how.there
        meets = path.seconds - path.into if there is None or still else self.waits[there][0]
        self.lands = start + self.bodies[0].out + meets  # and comes to the other's
        if self.how.alone:
            self.passes = self.lands - start
        self.taken = self.lands + 0.4 if there is not None and not still else start + self.bodies[-1].end - 0.5 * path.into  # all of it is in
        if self.how.stays and not still:
            self.taken = start + self.bodies[0].out + self.waits[there or 0][1]
            self.passes = self.taken - self.start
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
        pace = self.how.speed * (max(1.0, gap / 200) ** 0.4 if self.how.quicker else 1.0)  # a long way is run quicker
        site = Site(line, ra, rb, self.weight, self.scale, self.mark)
        course = _kind_curve(self.how, round(gap), pace) if self.how.aimed is None else Curve(self.how.aimed(gap, site), pace)
        a, c = (door.seconds or curve.long / door.speed for door, curve in ((leave, first), (arrive, last)))
        b = course.long / pace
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
                now = self.how.more(u, pace) if self.how.where is None else self.how.where(x, up, site)
                if self.how.trembles:
                    up += 2.4 * clamp(1.25 - 2.5 * pace) * math.sin(u * 110)
                s = ra + x / (round(gap) if self.how.aimed is None else gap) * (line.long - ra - rb)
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
        path = Path((n - 1) / HZ, a, c, rows, over)
        self.waits = [(a + b * u, a + b * w) for u, w in course.holds]
        if self.how.forms is not None:
            self.forms = self.how.forms(site, path, self.waits)
        return path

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
        return self._share(now, self.lands - self.start, self.taken - self.start)

    def _share(self, now: float, a: float, b: float) -> float:
        return 1.0 if self.still else clamp((now - self.start - a) / max(0.05, b - a))

    # --- a moment of it ---

    def frame(self, now: float, view: tuple[float, float, float] = AS_IT_WAS,
              pull: tuple[Spot, Spot] = ((0.0, 0.0), (0.0, 0.0)), ratio: float = 1.0,
              size: float = 1.0) -> Frame:
        """Its squares now. view: how the map went since it was made; pull: how far its two heads were dragged since then;
        ratio: the screen's pixels in one of ours; size: of a square and the body, on a small map.
        Asked again for the same moment it is the same frame: once for what to draw anew, once for drawing it."""
        key = now, view, pull, ratio, size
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
                self._squares(b, b.out + half + b.lasts / 2, view, pull, ratio, size, under, over)
                boxes = _box([*under, *over])
        else:
            for b in self.bodies:
                if b.out < t < b.end:
                    m, n = len(under), len(over)
                    self._squares(b, t, view, pull, ratio, size, under, over)
                    boxes += _box(under[m:] + over[n:])
        self._last = key, Frame(under, over, boxes)
        return self._last[1]

    def _squares(self, b: Body, now: float, view: tuple[float, float, float], pull: tuple[Spot, Spot],
                 ratio: float, scale: float, under: list[Square], over: list[Square]) -> None:
        """The body is laid over a raster that glides with its nose, so its front never flickers; a square at its edge is
        the smaller the less of it is covered, so none pops."""
        path, t0, lasts, cell, full = b.path, now - b.out, b.lasts, cell_at(ratio, scale), full_at(ratio, scale)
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

        broad = (BROAD_OWN if self.own else BROAD) * scale * 1.08 * min(1.1, math.sqrt(b.weight) * 1.03) * mix(0.9, 1.06, self.weight)
        seed = self.seed * TAU + b.n * 1.7
        ox, oy, _, _ = place(t0)
        come, go = 1 / min(0.34, path.out * 0.9), 1 / min(0.40, path.into * 0.8)
        lo, hi = max(0, int((t0 - lasts) * HZ)), min(len(path.rows) - 1, int(t0 * HZ) + 1)
        if lo >= hi:
            return
        rows, befores, forms = path.rows, path.over, self.forms
        deepest: dict[int, float] = {}
        whose: dict[int, int] = {}
        spine: list[tuple] = []
        least, most = lasts / LEAST, cell * LAID / zoom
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
            if forms:
                here = min(here, 1 - taken(forms, t0, t0 - t))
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
            wave = scale * (0.5 + 2.6 * along) * (1 - ball) * math.sin(TAU * (along * lasts * 2 - now * 2.1) + seed)
            x -= dy * wave
            y += dx * wave
            if ball > 0:  # it mills about
                a, r = now * 5 + seed + along * TAU * 0.8, broad * 0.45 * along * ball
                x += math.cos(a) * r
                y += math.sin(a) * r
            band = math.sin(TAU * (along * 1.5 - now * 1.15) + seed) * 0.42
            mine = len(spine)
            spine.append((y, w, here, band, self.inks[round(HUES * smooth((s - 0.2) / 0.6))], round(light * 4), befores[k]))
            reach = w + 0.5 * cell
            gx, gy = (x - ox) / cell, (y - oy) / cell
            far = reach / cell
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
            py = oy + j * cell
            up = (y - py) / w
            up = 1.0 if up > 1 else max(up, -1.0)
            lit, edge = up * 0.75 + band, deep < 1.4
            tone = 0 if edge and up > 0.35 else 1 if lit > 0.32 else 2 if lit > -0.42 and not (edge and up < -0.3) else 3
            (over if before_it else under).append(Square(ox + g * cell, py, full if size >= 1 else SIDE * scale * (0.35 + 0.65 * size), inks[light, tone]))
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
                far, a = 30 * scale * loose * math.sqrt(0.15 + 0.85 * h), e * TAU + now * 0.8
                x += math.cos(a) * far
                y += math.sin(a) * far * 0.85 - 4 * scale * loose
                size = smooth(loose * 4) * mix(0.7, 1.1, g)
            elif i % 11 == 0:
                j = (now * (1 + 0.8 * e) + g * 5) % 1
                x -= row[2] * 8 * scale * j
                y -= (6 + 11 * h) * scale * 4 * j * (1 - j) + broad * 0.5
                size = 4 * j * (1 - j) * smooth(row[4] * zoom / 60) * 0.85 * clamp(min(t, ends - t) / 0.15)
                if forms:
                    size *= 1 - taken(forms, t0, t0 - t)
            else:
                continue
            if size > 0.25:
                ink = self.inks[round(HUES * smooth((row[8] - 0.2) / 0.6))][round(row[7] * 4), i % 3]
                (over if path.over[k] else under).append(Square(x, y, SIDE * scale * min(1.1, size), ink))

        def stand(spot: Spot, share: float) -> Spot:
            return spot[0] * zoom + vx + ax + (bx - ax) * share, spot[1] * zoom + vy + ay + (by - ay) * share

        for form in forms:
            under += self._form(form, b, t0, place, stand, ratio, scale)

    def _form(self, form: Form, b: Body, t0: float, place: Callable[[float], tuple], stand: Callable[[Spot, float], Spot],
              ratio: float, scale: float) -> list[Square]:
        """The picture a body is just then."""
        if form.paint is not None:
            return form.paint(t0, Brush(lambda t: place(t)[:2], stand, self.colour, scale, ratio))
        if not form.pic:
            return []
        behind = 0.0 if form.lag is None else form.lag * b.lasts
        t = t0 - behind
        late = t - form.stop
        built, fall = clamp((t - form.start) / form.rise), 0.0
        if late > 0:
            if form.end == "fall":
                fall = late / FALLS
            else:
                built = min(built, 1 - late / form.sink)
        if built <= 0 or fall >= 1:
            return []
        x, y, row, _ = place(t if form.at is None else form.at)
        into = place(b.path.seconds)[:2]
        broad = (BROAD_OWN if self.own else BROAD) * scale * 0.8

        def home(i: int) -> Spot:  # each square has its own place in the body
            if form.end == "in" and late > 0:
                return into
            if form.home is not None:
                return stand(form.home, 1.0)
            h = chance(i * 13 + 7)
            hx, hy, r, _ = place(t0 - (h if form.lag is None else clamp(form.lag + 0.2 * (h - 0.5))) * b.lasts)
            aside = broad * (2 * chance(i * 29 + 1) - 1)
            return hx - r[3] * aside, hy + r[2] * aside

        dx = form.dx if isinstance(form.dx, float | int) else form.dx(t)
        return stamp(form.pic, x + dx * scale, y - form.up(t) * scale, self.colour(row[8]), t=t,
                     frame=None if form.frame is None else form.frame(t), built=built, home=home, fall=fall, ratio=ratio, scale=scale,
                     flip=self.line.rows[-1][0] < self.line.rows[0][0] if form.flip is None else form.flip,
                     more=0.0 if form.more is None else form.more(t))

    def colour(self, share: float) -> str:
        """So far along the way."""
        return self.colours[round(HUES * smooth((share - 0.2) / 0.6))]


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
def _colours(one: str, two: str) -> tuple[str, ...]:
    """The steps from the one's colour to the other's."""
    return tuple(tint(QColor(one), QColor(two), step / HUES).name() for step in range(HUES + 1))


@functools.lru_cache(maxsize=256)
def _inks(one: str, two: str) -> tuple[dict[tuple[int, int], QColor], ...]:
    """For each step from the one's colour to the other's: by how light it is (in quarters) and by its tone."""
    ground, white = QColor(look.GROUND), QColor("#ffffff")
    out = []
    for name in _colours(one, two):
        base = QColor(name)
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
        s = whole(side * k) or 1
        fill(whole(x * k + left - s / 2), whole(y * k + top - s / 2), s, s, ink)
    p.restore()
