"""The magic of Tabmancer's staff in Space (spaceraise): what jumps from the floor where its foot strikes, and the cursor that
flies from its flame to under each face that comes back. For a few of them (FEW) it goes round over its head first and
writes a line of code there, whose squares then go into the face; for many it only leaves a sign here and there. All of it in small squares that fade by getting smaller: no glow, nothing
that stays.

A way is made once, as it sets off: its places are so many pixels apart, and each is seen for a moment from when the front
passed it. It is kept in the space's own measure, so it stays over the space as that moves."""

from __future__ import annotations

import itertools
import math
import random
from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRect, QRectF
from PySide6.QtGui import QColor, QPainter

from .bitlooks import SPIRIT
from .paint import clamp, mixed

if TYPE_CHECKING:
    from .graphspace import GraphSpace

FEW = 3  # up to so many at once, each has its line of code
LINES = ("resume()", "❯ wake", "git stash pop", "while closed:", "tab.open()", "import soul")  # nothing that would take anything away
LIT, LIGHT, DEEP = QColor(232, 255, 246), QColor(*SPIRIT), QColor(38, 150, 122)
SHADES = tuple(mixed(LIT.name(), LIGHT.name(), k / 2) for k in range(3)) + tuple(mixed(LIGHT.name(), DEEP.name(), k / 4) for k in range(1, 5))
PIECE = 10
APART = 4.0  # pixels from one square of a tail to the next
TAIL, INK = 0.30, 0.46  # seconds each is seen: a square, a sign
SIGN_EVERY = 8  # squares from one sign to the next
SPLASH, HIT, RUN = 0.32, 0.55, 0.26
REACH = 12  # squares that run off to each side of its foot
SIGNS = (("#..", ".#.", "..#", ".#.", "#.."), ("....", "....", "....", "....", "####"), ("###", "###", "###", "###", "###"),
         (".#.#.", "#####", ".#.#.", "#####", ".#.#."))  # ❯ _ ▮ #
EACH, HOLDS, FLOWS, SPREAD = 0.022, 0.40, 0.26, 0.10  # a line of code: seconds from one letter to the next, each stands, is on its way, and its squares apart
GLYPHS = {  # seven rows from the top down, each a number whose bits are its squares, and how many wide it is
    "a": (5, 0, 0, 14, 1, 15, 17, 15), "b": (5, 16, 16, 22, 25, 17, 17, 30), "c": (4, 0, 0, 7, 8, 8, 8, 7), "d": (5, 1, 1, 13, 19, 17, 17, 15),
    "e": (5, 0, 0, 14, 17, 31, 16, 14), "g": (5, 0, 0, 15, 17, 15, 1, 14), "h": (5, 16, 16, 22, 25, 17, 17, 17), "i": (3, 2, 0, 6, 2, 2, 2, 7),
    "k": (4, 8, 8, 9, 10, 12, 10, 9), "l": (3, 6, 2, 2, 2, 2, 2, 7), "m": (5, 0, 0, 26, 21, 21, 21, 21), "n": (5, 0, 0, 22, 25, 17, 17, 17),
    "o": (5, 0, 0, 14, 17, 17, 17, 14), "p": (5, 0, 0, 30, 17, 30, 16, 16), "r": (4, 0, 0, 11, 12, 8, 8, 8), "s": (4, 0, 0, 7, 8, 6, 1, 14),
    "t": (4, 4, 4, 14, 4, 4, 4, 3), "u": (5, 0, 0, 17, 17, 17, 19, 13), "w": (5, 0, 0, 17, 17, 21, 21, 10), "(": (4, 2, 4, 8, 8, 8, 4, 2),
    ")": (3, 4, 2, 1, 1, 1, 2, 4), ":": (1, 0, 0, 1, 0, 0, 1, 0), ".": (1, 0, 0, 0, 0, 0, 0, 1), "_": (4, 0, 0, 0, 0, 0, 0, 15), "-": (4, 0, 0, 0, 15, 0, 0, 0),
    "❯": (4, 8, 4, 2, 1, 2, 4, 8), "#": (5, 10, 10, 31, 10, 31, 10, 10), " ": (2, 0, 0, 0, 0, 0, 0, 0),
    "f": (4, 3, 4, 14, 4, 4, 4, 4), "j": (3, 1, 0, 3, 1, 1, 5, 2), "q": (5, 0, 0, 15, 17, 15, 1, 1), "v": (5, 0, 0, 17, 17, 17, 10, 4),
    "x": (5, 0, 0, 17, 10, 4, 10, 17), "y": (5, 0, 0, 17, 17, 15, 1, 14), "z": (4, 0, 0, 15, 1, 6, 8, 15), "0": (5, 14, 17, 19, 21, 25, 17, 14),
    "1": (3, 2, 6, 2, 2, 2, 2, 7), "2": (5, 14, 17, 1, 2, 4, 8, 31), "3": (5, 31, 2, 4, 2, 1, 17, 14), "4": (5, 2, 6, 10, 18, 31, 2, 2),
    "5": (5, 31, 16, 30, 1, 1, 17, 14), "6": (5, 6, 8, 16, 30, 17, 17, 14), "7": (5, 31, 1, 2, 4, 8, 8, 8), "8": (5, 14, 17, 17, 14, 17, 17, 14),
    "9": (5, 14, 17, 17, 15, 1, 2, 12), '"': (3, 5, 5, 0, 0, 0, 0, 0), "+": (5, 0, 4, 4, 31, 4, 4, 0), "=": (4, 0, 0, 15, 0, 15, 0, 0),
    ">": (4, 8, 4, 2, 1, 2, 4, 8), "/": (4, 1, 1, 2, 2, 4, 8, 8), ",": (2, 0, 0, 0, 0, 0, 1, 2), "!": (1, 1, 1, 1, 1, 1, 0, 1)}

Box = tuple[float, float, float, float]


def _box(p: QPainter, x: float, y: float, side: float, colour: QColor) -> None:
    """A square about a place, on whole pixels: it never blurs."""
    s = max(1, round(side))
    p.fillRect(round(x - s / 2), round(y - s / 2), s, s, colour)


Spots = list[tuple[float, float]]


def code_wide(text: str, unit: int = 2) -> int:
    """How many pixels wide a line of code is (it is seven squares high)."""
    return unit * (sum(GLYPHS[c][0] + 1 for c in text) - 1)


def code_spots(text: str, x: float, y: float, unit: int = 2) -> Spots:
    """Where its letters go when the line stands level, its middle at (x, y): the middle of each."""
    at, out = x - code_wide(text, unit) / 2, []
    for c in text:
        wide = GLYPHS[c][0] * unit
        out.append((at + wide / 2, y))
        at += wide + unit
    return out


def code_cells(text: str, spots: Spots, unit: int = 2) -> list[tuple[int, int, int]]:
    """Its squares: whose letter each is, and its upper left corner."""
    out = []
    for n, (c, (x, y)) in enumerate(zip(text, spots, strict=True)):
        wide, *rows = GLYPHS[c]
        x0, y0 = round(x - wide * unit / 2), round(y - 3.5 * unit)
        out += [(n, x0 + i * unit, y0 + j * unit) for j, row in enumerate(rows) for i in range(wide) if row >> (wide - 1 - i) & 1]
    return out


def code_long(text: str, holds: float = HOLDS) -> float:
    """Seconds till the last of its squares is there."""
    return EACH * len(text) + holds + SPREAD + FLOWS


def draw_code(p: QPainter, text: str, spots: Spots, t: float, to: tuple[float, float] | None = None, *, unit: int = 2,
              holds: float = HOLDS, times: list[float] | None = None, by: tuple[float, float] | None = None) -> None:
    """A line of code, t seconds after its first letter: each letter is lit in its turn (times: when, else EACH apart), stands so
    long, and comes apart into its squares; they go to a place (None: they fall and are gone),
    by: past there, not straight. In pixels, no smoothing on."""
    ages = [t - at for at in (times if times is not None else [n * EACH for n in range(len(text))])]
    for n, x, y in code_cells(text, spots, unit):
        age = ages[n]
        if not 0 <= age < holds + SPREAD + FLOWS:
            continue
        one = (x * 7 + y * 13 + n * 31) % 17 / 17
        u = (age - holds - SPREAD * one) / FLOWS
        if u <= 0:
            p.fillRect(x, y, unit, unit, LIT if age < 0.12 else SHADES[1 if age < holds * 0.7 else 2])
        elif u < 1 and to is None:
            _box(p, x + (one - 0.5) * 16 * u, y + 26 * u * u, unit * (1 - u) + 0.6, SHADES[min(6, int(3 + u * 4))])
        elif u < 1:
            v, bend = u * u * (3 - 2 * u), math.sin(math.pi * u) * (one - 0.5)
            bx, by_ = by or ((x + to[0]) / 2, (y + to[1]) / 2)
            _box(p, (1 - v) ** 2 * x + 2 * v * (1 - v) * bx + v * v * to[0] + bend * 40, (1 - v) ** 2 * y + 2 * v * (1 - v) * by_ + v * v * to[1] - bend * 14, unit * (1 + 0.9 * math.sin(math.pi * u)), SHADES[int(4 * abs(u - 0.5))])


class Thrown:
    """What a blow on the floor throws off: a bright square there first, then squares that run to both sides, each its own
    size and for its own while, and a few up in the air. size: 1 for the staff's, less for a smaller blow."""

    def __init__(self, size: float = 1.0, seed: int = 5) -> None:
        self.size, rng = size, random.Random(seed)
        self.bits: list[tuple[float, float, float, float, float]] = []  # how far off, when it is lit, for how long, how large, how high it jumps
        many = max(3, round(REACH * size))
        for side in (-1, 1):
            for i in range(many):
                far = (i + 1) / many
                self.bits.append((side * (6 + 104 * size * far ** 1.1 + rng.uniform(-3, 3)), RUN * far ** 1.5, rng.uniform(0.10, 0.17) + 0.08 * (1 - far),
                                  rng.uniform(3.8, 8.6) * (1 - 0.45 * far) * size ** 0.5, rng.uniform(1, 11) * (1 - 0.5 * far) * size))

    def area(self, x: float, y: float) -> QRect:
        wide = 20 + 110 * self.size
        return QRectF(x - wide, y - 40 * self.size - 6, 2 * wide, 40 * self.size + 20).toAlignedRect()

    def draw(self, p: QPainter, x: float, y: float, t: float) -> None:
        """t seconds after the blow there, in pixels with no smoothing on; over after HIT."""
        if not 0 <= t < HIT:
            return
        for off, lit, long, side, high in self.bits:
            age = (t - lit) / long
            if 0 <= age < 1:
                hop = high * math.sin(math.pi * (0.25 + age * 0.75))
                _box(p, x + off * (1 + 0.05 * age), y - hop, side * (1 - age) ** 0.7 + 0.6, SHADES[int(age * 7)])
        for i in range(6):
            u = t / (0.30 + 0.035 * i)
            if u < 1:
                _box(p, x + (i - 2.5) * 13 * u * self.size, y - (58 + 7 * (i % 3)) * u * (1 - u) * 1.7 * self.size - 2, 4.6 * (1 - u) + 1, SHADES[min(6, int(1 + u * 6))])
        if t < 0.14:
            k = t / 0.14
            _box(p, x, y - 2, (13 * (1 - k) ** 0.6 + 2) * self.size ** 0.5, LIT if k < 0.6 else LIGHT)


def bezier(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], d: tuple[float, float], many: int) -> Spots:
    out = []
    for i in range(many + 1):
        t = i / many
        u = 1 - t
        out.append((u ** 3 * a[0] + 3 * u * u * t * b[0] + 3 * u * t * t * c[0] + t ** 3 * d[0], u ** 3 * a[1] + 3 * u * u * t * b[1] + 3 * u * t * t * c[1] + t ** 3 * d[1]))
    return out


@dataclass
class Way:
    """One of them on its way: from the flame at a time, there so many seconds later."""

    begun: float
    long: float
    spots: list[tuple[float, float]]  # in the space, APART pixels from each other
    times: list[float]  # when the front passes each
    across: list[tuple[float, float]]  # at each, a pixel to its left
    turn: float  # where its waves begin
    code: str = ""  # what it writes on its way
    letters: Spots = field(default_factory=list)  # in the space
    lit: list[float] = field(default_factory=list)  # when each is

    @property
    def there(self) -> float:
        return self.begun + self.long

    @property
    def over(self) -> float:
        return max([self.there + max(SPLASH, INK), *(at + HOLDS + SPREAD + FLOWS for at in self.lit)])


class StaffLight:
    def __init__(self, space: GraphSpace) -> None:
        self.space = space
        self.ways: dict[str, Way] = {}
        self.foot: QPointF | None = None  # where it struck
        self.at = -math.inf
        self.thrown = Thrown()
        self.written = 0  # lines of code so far: another each time

    def clear(self) -> None:
        self.ways.clear()
        self.foot, self.at = None, -math.inf

    def busy(self, now: float) -> bool:
        return now < self.at + HIT or bool(self.ways)

    # --- what sets off ----------------------------------------------------------------------------------------

    def strike(self, foot: QPointF, now: float) -> None:
        """The staff's foot is down there."""
        self.foot, self.at = QPointF(foot), now

    def send(self, key: str, tip: QPointF, to: tuple[float, float], begun: float, long: float, one: int, few: int = 0) -> None:
        """Off from the flame (there on the screen) to a place in the space. one: which of them it is; they take different ways.
        few: they are only so many, and each writes a line of code on its way."""
        s, end = self.space.cam.s, self.space.to_screen(*to)
        start, there = (tip.x(), tip.y()), (end.x(), end.y())
        code, letters = "", []
        if few:
            code = LINES[self.written % len(LINES)]
            self.written += 1
            fine, letters = self.round_way(start, there, code, few - 1 - one)
        else:
            fine = self.straight_way(start, there, one)
        gone = [0.0]
        for a, b in itertools.pairwise(fine):
            gone.append(gone[-1] + math.dist(a, b))
        many = max(2, int(gone[-1] / APART) + 1)
        spots, times, across = [], [], []
        for i in range(many):
            want = gone[-1] * i / (many - 1)
            n = min(len(fine) - 2, bisect_right(gone, want) - 1)
            k = (want - gone[n]) / max(1e-9, gone[n + 1] - gone[n])
            (x0, y0), (x1, y1) = fine[n], fine[n + 1]
            step = max(1e-9, math.dist((x0, y0), (x1, y1)))
            x, y = x0 + (x1 - x0) * k, y0 + (y1 - y0) * k
            spots.append(self.space.to_world(QPointF(x, y)))
            times.append(begun + long * (1 - (1 - i / (many - 1)) ** (1 / 1.5)))  # off at once, and slower as it comes
            across.append(((y1 - y0) / step / s, -(x1 - x0) / step / s))
        lit = []
        for x, y in letters:
            near = min(range(many), key=lambda i: math.dist((x, y), self.space.to_screen(*spots[i]).toTuple()))
            lit.append(times[near])
        self.ways[key] = Way(begun, long, spots, times, across, one * 1.9, code, [self.space.to_world(QPointF(x, y)) for x, y in letters], lit)

    @staticmethod
    def straight_way(start: tuple[float, float], there: tuple[float, float], one: int) -> Spots:
        (ax, ay), (dx, dy) = start, there
        far = math.dist(start, there)
        way = 1 if one % 2 else -1
        steep = max(0.0, 1 - abs(dx - ax) / max(1.0, 0.5 * far)) * (far > 160)  # straight down from it: well out to a side, past the faces between
        bx, by = ax + (dx - ax) * 0.12 + way * (0.05 + 0.05 * (one % 3) + 0.42 * steep) * far, ay - 84 - (0.08 + 0.06 * (one % 3)) * far  # up out of the flame, over its head
        side = way if steep > 0.3 else -1 if dx >= ax else 1  # and level in under the face from the side it comes from: over its name, not across it
        return bezier(start, (bx, by), (dx + side * (44 + (0.24 + 0.2 * steep) * far), dy + 2), there, 96)

    def round_way(self, start: tuple[float, float], there: tuple[float, float], code: str, under: int) -> tuple[Spots, Spots]:
        """Up out of the flame, back over its head, round, and from left to right above it, where its line is written; then
        down to the face. The next one's line goes under it, as code does: so none of them passes through another's. under: how
        many are still to come there."""
        (ax, ay), (dx, dy) = start, there
        half = code_wide(code) / 2
        low = max(34.0, ay - 34)
        cx, top = self.free_spot(half, ax - 38, low - 28 - 22 * max(0, under))
        left, right = (cx - half, top), (cx + half + 6, top)
        side = 1 if dx < right[0] + 40 else -1
        out = max([right[0], *(self.space.to_screen(*way.letters[-1]).x() + 14 for way in self.ways.values() if way.code)])
        far = math.dist(right, there)
        letters = code_spots(code, cx, top)
        return [*bezier(start, (ax + 16, ay - 34), (cx + 34, low), (cx, low), 24), *bezier((cx, low), (left[0] - 34, low), (left[0] - 46, top), left, 30),
                *bezier(left, (cx - half / 3, top), (cx + half / 3, top), right, 24),
                *bezier(right, (out + 50 + 0.2 * far, top), (dx + side * (50 + 0.3 * far), dy + 2), there, 60)], letters

    def free_spot(self, half: float, x: float, y: float) -> tuple[float, float]:
        """The middle of a line of code near there that covers no head, no name and no other line."""
        s, taken = self.space.cam.s, []
        for n in self.space.space.alive():
            at, r = self.space.to_screen(n.x, n.y), n.radius * self.space.cam.s
            taken += [QRectF(at.x() - r - 6, at.y() - r - 10, 2 * r + 12, 2 * r + 12), QRectF(at.x() - 66, at.y() + n.radius * s, 132, 38)]
        for way in self.ways.values():
            if way.code:
                a, b = self.space.to_screen(*way.letters[0]), self.space.to_screen(*way.letters[-1])
                taken.append(QRectF(a.x() - 8, a.y() - 10, b.x() - a.x() + 16, 20))
        above = max([-math.inf, *(self.space.to_screen(*way.letters[0]).y() + 18 for way in self.ways.values() if way.code)])
        best, least = (x, y), math.inf
        for up in (0, -14, -22, -44, -66, 14):
            for off in (0, -45, 45, -90, 90, -140, 140):
                cx, cy = max(half + 60.0, min(self.space.width() - half - 60.0, x + off)), max(14.0, y + up)
                line = QRectF(cx - half - 4, cy - 9, 2 * half + 8, 18)
                cost = abs(cx - x) * 0.6 + abs(cy - y) + (600 if cy < above else 0) + 4 * sum(both.width() * both.height() for box in taken if not (both := box.intersected(line)).isEmpty())
                if cost < least:
                    best, least = (cx, cy), cost
        return best

    # --- a frame ----------------------------------------------------------------------------------------------

    def seen(self, way: Way, now: float) -> range:
        """Its places that are lit."""
        return range(bisect_right(way.times, now - INK), bisect_right(way.times, now))

    def step(self, now: float) -> list[QRect]:
        """Those that are over go. Where it is to be drawn."""
        for key in [key for key, way in self.ways.items() if now > way.over]:
            del self.ways[key]
        areas = []
        if self.foot is not None and now < self.at + HIT + 0.05:
            areas.append(self.thrown.area(self.foot.x(), self.foot.y()))
        for way in self.ways.values():  # a piece of it at a time: one rectangle about all of it had every head within drawn again
            lit, near = self.seen(way, now - 0.02), 18
            for first in range(lit.start, len(way.spots) if now > way.there - 0.05 else min(len(way.spots), lit.stop + 12), PIECE):
                a, b = (self.space.to_screen(*way.spots[min(i, len(way.spots) - 1)]) for i in (first, first + PIECE))
                areas.append(QRectF(a, b).normalized().adjusted(-near, -near, near, near).toAlignedRect())
            if now > way.there - 0.03:
                end = self.space.to_screen(*way.spots[-1])
                areas.append(QRectF(end.x() - 44, end.y() - 28, 88, 52).toAlignedRect())
            if way.code and now > way.lit[0] - 0.05:
                areas += self.code_areas(way, now)
        return areas

    def code_areas(self, way: Way, now: float) -> list[QRect]:
        """Its line, and once it comes apart the way of its squares, piece by piece."""
        first, last = self.space.to_screen(*way.letters[0]), self.space.to_screen(*way.letters[-1])
        box = QRectF(first, last).normalized().adjusted(-8, -9, 8, 9)
        if now < way.lit[0] + HOLDS - 0.05:
            return [box.toAlignedRect()]
        end, out, by = self.space.to_screen(*way.spots[-1]), [box.toAlignedRect()], self.past(way)
        mid = box.center()
        fine = [((1 - v) ** 2 * mid.x() + 2 * v * (1 - v) * by[0] + v * v * end.x(), (1 - v) ** 2 * mid.y() + 2 * v * (1 - v) * by[1] + v * v * end.y())
                for v in (0.0, 0.15, 0.3, 0.45, 0.6, 0.8, 1.0)]
        for (ax, ay), (bx, by_), v in zip(fine, fine[1:], (0.0, 0.15, 0.3, 0.45, 0.6, 0.8), strict=False):
            wide = box.width() / 2 * (1 - v) ** 2 + 26
            out.append(QRectF(min(ax, bx) - wide, min(ay, by_) - 18, abs(ax - bx) + 2 * wide, abs(ay - by_) + 36).toAlignedRect())
        return out

    def past(self, way: Way) -> tuple[float, float]:
        """What its line comes apart into goes by there: out at its end first, then up or down, past the other lines."""
        first, last = self.space.to_screen(*way.letters[0]), self.space.to_screen(*way.letters[-1])
        end = self.space.to_screen(*way.spots[-1])
        if end.x() > (first.x() + last.x()) / 2:
            return max(end.x(), last.x() + 60), last.y()
        return min(end.x(), first.x() - 60), first.y()

    def draw(self, p: QPainter, now: float) -> None:
        """In the screen's pixels, no smoothing on."""
        if self.foot is not None:
            self.thrown.draw(p, self.foot.x(), self.foot.y(), now - self.at)
        for way in self.ways.values():
            (self.draw_writing if way.code else self.draw_signs)(p, way, now)
            self.draw_splash(p, way, now)

    def places(self, way: Way, lit: range, now: float, wave: float) -> Iterator[tuple[int, float, float, float]]:
        """The lit squares of a tail: which, where on the screen, how long it has been there."""
        cam, wide, high = self.space.cam, self.space.width() / 2, self.space.view_height() / 2
        for i in lit:
            (x, y), (ax, ay), age = way.spots[i], way.across[i], now - way.times[i]
            off = wave * min(1.0, age * 7) * math.sin(way.turn + i * 0.42 - now * 9)
            yield i, (x + ax * off - cam.x) * cam.s + wide, (y + ay * off - cam.y) * cam.s + high, age

    def draw_writing(self, p: QPainter, way: Way, now: float) -> None:
        """A large cursor, a thick tail of squares behind it, and the line it wrote."""
        for i, x, y, age in self.places(way, self.seen(way, now), now, 4.0):
            k = age / TAIL
            if k < 1 and not way.lit[0] - 0.012 < way.times[i] < way.lit[-1] + 0.012:  # none under what it writes
                _box(p, x, y, 6.4 * (1 - k) ** 0.8 + 0.7 - (i % 3 == 1) * 1.2, SHADES[min(6, int(k * 7 + (i % 4 == 0)))])
        end = self.space.to_screen(*way.spots[-1])
        draw_code(p, way.code, [self.space.to_screen(*at).toTuple() for at in way.letters], now, (end.x(), end.y()), times=way.lit, by=self.past(way))
        lit = self.seen(way, now)
        if len(lit) and now < way.there:
            at = self.space.to_screen(*way.spots[lit[-1]])
            x, y = round(at.x()), round(at.y())
            p.fillRect(x - 6, y - 10, 12, 20, LIGHT)
            p.fillRect(x - 4, y - 8, 8, 16, QColor(255, 255, 255))

    def draw_signs(self, p: QPainter, way: Way, now: float) -> None:
        """A cursor that writes as it goes: a thin line of squares, and now and then a sign that stands for a moment."""
        lit = self.seen(way, now)
        if not len(lit):
            return
        for i, x, y, age in self.places(way, lit, now, 0.0):
            if i % SIGN_EVERY == 4 and i < len(way.spots) - 6:
                n = i // SIGN_EVERY
                (ax, ay), s = way.across[i], self.space.cam.s
                off = 9 if n % 2 else -9
                self.sign(p, SIGNS[(n + int(way.turn * 10)) % 4], x + ax * s * off, y + ay * s * off, 2, SHADES[min(5, int(age / INK * 6))],
                          left=1 - clamp((age / INK - 0.45) / 0.55))
            elif age < TAIL * 0.8:
                k = age / (TAIL * 0.8)
                _box(p, x, y, 4.2 * (1 - k) + 0.7, SHADES[min(6, int(1 + k * 6))])
        if now < way.there:
            at = self.space.to_screen(*way.spots[lit[-1]])
            p.fillRect(round(at.x()) - 3, round(at.y()) - 6, 7, 12, LIT)

    @staticmethod
    def sign(p: QPainter, rows: tuple[str, ...], x: float, y: float, unit: int, colour: QColor, left: float = 1.0) -> None:
        """A sign in squares about a place. left: how much of it still is there."""
        x0, y0 = round(x) - len(rows[0]) * unit // 2, round(y) - len(rows) * unit // 2
        for j, row in enumerate(rows):
            for i, mark in enumerate(row):
                if mark != "." and (left >= 1 or (i * 7 + j * 11) % 13 / 13 < left):
                    p.fillRect(x0 + i * unit, y0 + j * unit, unit, unit, colour)

    def draw_splash(self, p: QPainter, way: Way, now: float) -> None:
        """There: it goes in under the face, and a few squares jump out."""
        u = (now - way.there) / SPLASH
        if not 0 <= u < 1:
            return
        at = self.space.to_screen(*way.spots[-1])
        for i in range(8):
            a = math.pi * (0.06 + 0.88 * i / 7)
            quick = 25 + 9 * (i % 3)
            _box(p, at.x() + math.cos(a) * quick * (1 - (1 - u) ** 2), at.y() - math.sin(a) * quick * 0.6 * (1 - (1 - u) ** 2) + 15 * u * u,
                 5.0 * (1 - u) + 0.6, SHADES[min(6, int(u * 7))])


__all__ = ["LINES", "StaffLight", "Thrown", "code_cells", "code_long", "code_spots", "code_wide", "draw_code"]
