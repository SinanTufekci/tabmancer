"""The magic of Tabmancer's staff in Space (spaceraise): what jumps from the floor where its foot strikes, and what flies from
its flame to under each face that comes back. All of it in small squares that fade by getting smaller: no glow, nothing
that stays.

A way is made once, as it sets off: its places are so many pixels apart, and each is seen for a moment from when the front
passed it. It is kept in the space's own measure, so it stays over the space as that moves."""

from __future__ import annotations

import itertools
import math
import random
from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRect, QRectF
from PySide6.QtGui import QColor, QPainter

from .bitlooks import SPIRIT
from .paint import clamp, mixed

if TYPE_CHECKING:
    from .graphspace import GraphSpace

TRAIL = "spirit"  # what flies: "spirit", a small ghost with a tail; "script", a cursor that writes
LIT, LIGHT, DEEP = QColor(232, 255, 246), QColor(*SPIRIT), QColor(38, 150, 122)
SHADES = tuple(mixed(LIT.name(), LIGHT.name(), k / 2) for k in range(3)) + tuple(mixed(LIGHT.name(), DEEP.name(), k / 4) for k in range(1, 5))
PIECE = 10
APART = 4.0  # pixels from one square of a tail to the next
TAIL, INK = 0.30, 0.46  # seconds each is seen: a square, a sign
SIGN_EVERY = 8  # squares from one sign to the next
SPLASH, HIT, RUN = 0.32, 0.55, 0.26
REACH = 12  # squares that run off to each side of its foot
SOUL = (".###.", "#####", "#o#o#", "#####", "#.#.#")
SIGNS = (("#..", ".#.", "..#", ".#.", "#.."), ("....", "....", "....", "....", "####"), ("###", "###", "###", "###", "###"),
         (".#.#.", "#####", ".#.#.", "#####", ".#.#."))  # ❯ _ ▮ #
EYE = QColor(14, 17, 23)

Box = tuple[float, float, float, float]


def _box(p: QPainter, x: float, y: float, side: float, colour: QColor) -> None:
    """A square about a place, on whole pixels: it never blurs."""
    s = max(1, round(side))
    p.fillRect(round(x - s / 2), round(y - s / 2), s, s, colour)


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


@dataclass
class Way:
    """One of them on its way: from the flame at a time, there so many seconds later."""

    begun: float
    long: float
    spots: list[tuple[float, float]]  # in the space, APART pixels from each other
    times: list[float]  # when the front passes each
    across: list[tuple[float, float]]  # at each, a pixel to its left
    turn: float  # where its waves begin

    @property
    def there(self) -> float:
        return self.begun + self.long


class StaffLight:
    def __init__(self, space: GraphSpace) -> None:
        self.space = space
        self.ways: dict[str, Way] = {}
        self.foot: QPointF | None = None  # where it struck
        self.at = -math.inf
        self.thrown = Thrown()

    def clear(self) -> None:
        self.ways.clear()
        self.foot, self.at = None, -math.inf

    def busy(self, now: float) -> bool:
        return now < self.at + HIT or bool(self.ways)

    # --- what sets off ----------------------------------------------------------------------------------------

    def strike(self, foot: QPointF, now: float) -> None:
        """The staff's foot is down there."""
        self.foot, self.at = QPointF(foot), now

    def send(self, key: str, tip: QPointF, to: tuple[float, float], begun: float, long: float, one: int) -> None:
        """Off from the flame (there on the screen) to a place in the space. one: which of them it is; they take different ways."""
        s, end = self.space.cam.s, self.space.to_screen(*to)
        ax, ay, dx, dy = tip.x(), tip.y(), end.x(), end.y()
        far = math.dist((ax, ay), (dx, dy))
        way = 1 if one % 2 else -1
        steep = max(0.0, 1 - abs(dx - ax) / max(1.0, 0.5 * far)) * (far > 160)  # straight down from it: well out to a side, past the faces between
        bx, by = ax + (dx - ax) * 0.12 + way * (0.05 + 0.05 * (one % 3) + 0.42 * steep) * far, ay - 84 - (0.08 + 0.06 * (one % 3)) * far  # up out of the flame, over its head
        side = way if steep > 0.3 else -1 if dx >= ax else 1  # and level in under the face from the side it comes from: over its name, not across it
        cx, cy = dx + side * (44 + (0.24 + 0.2 * steep) * far), dy + 2
        fine = []
        for i in range(97):
            t = i / 96
            u = 1 - t
            fine.append((u ** 3 * ax + 3 * u * u * t * bx + 3 * u * t * t * cx + t ** 3 * dx, u ** 3 * ay + 3 * u * u * t * by + 3 * u * t * t * cy + t ** 3 * dy))
        gone = [0.0]
        for a, b in itertools.pairwise(fine):
            gone.append(gone[-1] + math.dist(a, b))
        many = max(2, int(gone[-1] / APART) + 1)
        spots, times, across = [], [], []
        for i in range(many):
            want = gone[-1] * i / (many - 1)
            n = min(95, bisect_right(gone, want) - 1)
            k = (want - gone[n]) / max(1e-9, gone[n + 1] - gone[n])
            (x0, y0), (x1, y1) = fine[n], fine[n + 1]
            step = max(1e-9, math.dist((x0, y0), (x1, y1)))
            x, y = x0 + (x1 - x0) * k, y0 + (y1 - y0) * k
            spots.append(self.space.to_world(QPointF(x, y)))
            times.append(begun + long * (1 - (1 - i / (many - 1)) ** (1 / 1.5)))  # off at once, and slower as it comes
            across.append(((y1 - y0) / step / s, -(x1 - x0) / step / s))
        self.ways[key] = Way(begun, long, spots, times, across, one * 1.9)

    # --- a frame ----------------------------------------------------------------------------------------------

    def seen(self, way: Way, now: float) -> range:
        """Its places that are lit."""
        return range(bisect_right(way.times, now - (INK if TRAIL == "script" else TAIL)), bisect_right(way.times, now))

    def step(self, now: float) -> list[QRect]:
        """Those that are over go. Where it is to be drawn."""
        for key in [key for key, way in self.ways.items() if now > way.there + max(SPLASH, INK if TRAIL == "script" else TAIL)]:
            del self.ways[key]
        areas = []
        if self.foot is not None and now < self.at + HIT + 0.05:
            areas.append(self.thrown.area(self.foot.x(), self.foot.y()))
        for way in self.ways.values():  # a piece of it at a time: one rectangle about all of it had every head within drawn again
            lit, near = self.seen(way, now - 0.02), 18 if TRAIL == "script" else 12
            for first in range(lit.start, len(way.spots) if now > way.there - 0.05 else min(len(way.spots), lit.stop + 12), PIECE):
                a, b = (self.space.to_screen(*way.spots[min(i, len(way.spots) - 1)]) for i in (first, first + PIECE))
                areas.append(QRectF(a, b).normalized().adjusted(-near, -near, near, near).toAlignedRect())
            if now > way.there - 0.03:
                end = self.space.to_screen(*way.spots[-1])
                areas.append(QRectF(end.x() - 44, end.y() - 28, 88, 52).toAlignedRect())
        return areas

    def draw(self, p: QPainter, now: float) -> None:
        """In the screen's pixels, no smoothing on."""
        if self.foot is not None:
            self.thrown.draw(p, self.foot.x(), self.foot.y(), now - self.at)
        for way in self.ways.values():
            (self.draw_script if TRAIL == "script" else self.draw_spirit)(p, way, now)
            self.draw_splash(p, way, now)

    def places(self, way: Way, lit: range, now: float, wave: float) -> Iterator[tuple[int, float, float, float]]:
        """The lit squares of a tail: which, where on the screen, how long it has been there."""
        cam, wide, high = self.space.cam, self.space.width() / 2, self.space.view_height() / 2
        for i in lit:
            (x, y), (ax, ay), age = way.spots[i], way.across[i], now - way.times[i]
            off = wave * min(1.0, age * 7) * math.sin(way.turn + i * 0.42 - now * 9)
            yield i, (x + ax * off - cam.x) * cam.s + wide, (y + ay * off - cam.y) * cam.s + high, age

    def draw_spirit(self, p: QPainter, way: Way, now: float) -> None:
        """A small spirit, and behind it a tail that gets thinner and waves a little."""
        lit = self.seen(way, now)
        if not len(lit):
            return
        for i, x, y, age in self.places(way, lit, now, 5.0):
            k = age / TAIL
            _box(p, x, y, 6.6 * (1 - k) ** 0.8 + 0.7 - (i % 3 == 1) * 1.2, SHADES[min(6, int(k * 7 + (i % 4 == 0)))])
        if now < way.there:
            at = self.space.to_screen(*way.spots[lit[-1]])
            self.sign(p, SOUL, at.x(), at.y() + 1.5 * math.sin(now * 16), 2 if way.there - now > 0.05 else 1, LIT, legs=int(now * 14) % 2)

    def draw_script(self, p: QPainter, way: Way, now: float) -> None:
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

    def sign(self, p: QPainter, rows: tuple[str, ...], x: float, y: float, unit: int, colour: QColor, left: float = 1.0, legs: int = -1) -> None:
        """A sign in squares about a place. left: how much of it still is there; legs: the last row's one way or the other."""
        x0, y0 = round(x) - len(rows[0]) * unit // 2, round(y) - len(rows) * unit // 2
        for j, row in enumerate(rows):
            for i, mark in enumerate(row):
                if mark == "." or (left < 1 and (i * 7 + j * 11) % 13 / 13 >= left) or (legs >= 0 and j == len(rows) - 1 and i // 2 % 2 == legs):
                    continue
                p.fillRect(x0 + i * unit, y0 + j * unit, unit, unit, EYE if mark == "o" else colour)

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


__all__ = ["TRAIL", "StaffLight", "Thrown"]
