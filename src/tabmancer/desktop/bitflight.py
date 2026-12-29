"""How Bit flies when it is quick: thrown, and in its tricks on the jetpack. A flight is planned whole before it begins, as
pieces that take over from one another at the place and speed the one before ends with; so it knows when it will be at a
wall, turns in time, and can never go through one. All in pixels and seconds, for the middle of Bit's box; y down."""

from __future__ import annotations

import itertools
import math
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass, field

Spot = tuple[float, float]
G = 540.0  # pixels a second, a second: what it falls with, its jetpack off
PUSH = 9000.0  # what its jetpack gives at the most
MOST = 2400.0  # pixels a second: a throw goes no faster
STEP = 1 / 240


@dataclass(frozen=True)
class Now:
    """A moment of a flight."""

    at: Spot
    speed: Spot
    push: Spot  # its acceleration
    act: str
    done: float  # of this piece, 0 to 1
    since: float  # seconds of it
    jet: float  # how hard the jetpack burns; 0: off
    roll: float  # degrees its head is over to the right
    turns: float = 0.0  # how often round its own axis in this piece


@dataclass
class Piece:
    act: str
    long: float
    where: Callable[[float], Spot]  # by the seconds gone in it
    jet: bool = True
    roll: Callable[[Now], float] | None = None  # which way up it wants to be; None: its flames against where it pushes
    burn: float = 0.0  # its jetpack burns so hard at the least
    turns: float = 0.0


def along(p0: Spot, v0: Spot, p1: Spot, v1: Spot, long: float, a0: Spot = (0.0, 0.0), a1: Spot = (0.0, 0.0)) -> Callable[[float], Spot]:
    """The smoothest way from one place and speed to another in that time."""
    def one(p: float, v: float, a: float, q: float, w: float, b: float) -> Callable[[float], float]:
        t = long
        d, e, f = q - p - v * t - a * t * t / 2, w - v - a * t, b - a
        c3, c4, c5 = (10 * d - 4 * e * t + f * t * t / 2) / t ** 3, (-15 * d + 7 * e * t - f * t * t) / t ** 4, (6 * d - 3 * e * t + f * t * t / 2) / t ** 5
        return lambda s: p + v * s + a * s * s / 2 + c3 * s ** 3 + c4 * s ** 4 + c5 * s ** 5
    x, y = (one(p0[i], v0[i], a0[i], p1[i], v1[i], a1[i]) for i in (0, 1))
    return lambda s: (x(s), y(s))


@dataclass
class Plan:
    """A flight being put together: each piece goes on from where the last ends."""

    at: Spot
    speed: Spot
    pieces: list[Piece] = field(default_factory=list)

    def _add(self, piece: Piece, at: Spot, speed: Spot) -> Plan:
        self.pieces.append(piece)
        self.at, self.speed = at, speed
        return self

    def free(self, long: float, act: str = "free", roll: Callable[[Now], float] | None = None) -> Plan:
        """On its own speed, the jetpack off."""
        (x, y), (vx, vy) = self.at, self.speed
        return self._add(Piece(act, long, lambda s: (x + vx * s, y + vy * s + G * s * s / 2), False, roll),
                         (x + vx * long, y + vy * long + G * long * long / 2), (vx, vy + G * long))

    def to(self, at: Spot, speed: Spot, long: float, act: str, roll: Callable[[Now], float] | None = None) -> Plan:
        return self._add(Piece(act, long, along(self.at, self.speed, at, speed, long), True, roll), at, speed)

    def change(self, speed: Spot, act: str, least: float = 0.12, roll: Callable[[Now], float] | None = None, push: float = PUSH) -> Plan:
        """To another speed, as quickly as its jetpack can."""
        long = max(least, 1.5 * math.dist(speed, self.speed) / push)
        return self.to(tuple(p + (v + w) / 2 * long for p, v, w in zip(self.at, self.speed, speed, strict=True)), speed, long, act, roll)

    def room_to_change(self, speed: Spot, least: float = 0.12, push: float = PUSH) -> Spot:
        """How far that takes it."""
        long = max(least, 1.5 * math.dist(speed, self.speed) / push)
        return tuple((v + w) / 2 * long for v, w in zip(self.speed, speed, strict=True))

    def loop(self, radius: float, way: int = 1, slow: float = 0.35, act: str = "loop") -> Plan:
        """Once round, over its own head: slower at the top. way: 1 off to its left (up, going right), -1 to the right."""
        (x, y), (vx, vy) = self.at, self.speed
        quick, head = math.hypot(vx, vy), math.atan2(vy, vx)
        turned, times = [0.0], 0.0
        while turned[-1] < math.tau:
            turned.append(turned[-1] + quick * (1 - slow * (1 - math.cos(turned[-1])) / 2) / radius * STEP)
            times += STEP
        cx, cy = x + way * radius * math.sin(head), y - way * radius * math.cos(head)

        def where(s: float) -> Spot:
            n = min(len(turned) - 2, int(s / STEP))
            a = head - way * (turned[n] + (turned[n + 1] - turned[n]) * (s / STEP - n))
            return cx - way * radius * math.sin(a), cy + way * radius * math.cos(a)
        times -= STEP * (turned[-1] - math.tau) / (turned[-1] - turned[-2])
        return self._add(Piece(act, times, where, True, heading, 1.3), (x, y), (vx, vy))

    def follow(self, curve: Callable[[float], Spot], pace: Callable[[Spot], float], act: str, roll: Callable[[Now], float] | None = None,
               burn: float = 0.0) -> Plan:
        """Along a curve (from 0 to 1), as fast as pace says for each place of it."""
        many = 200
        spots = [curve(n / many) for n in range(many + 1)]
        times = [0.0]
        for a, b in itertools.pairwise(spots):
            times.append(times[-1] + math.dist(a, b) / max(40.0, (pace(a) + pace(b)) / 2))

        def where(s: float) -> Spot:
            n = min(many - 1, max(0, bisect_right(times, s) - 1))
            return curve((n + (s - times[n]) / max(1e-9, times[n + 1] - times[n])) / many)
        (x0, y0), (x1, y1) = spots[-2:]
        quick = pace(spots[-1]) / max(1e-9, math.dist(spots[-2], spots[-1]))
        return self._add(Piece(act, times[-1], where, True, roll, burn), spots[-1], ((x1 - x0) * quick, (y1 - y0) * quick))

    def flight(self, roll: float = 0.0) -> Flight:
        return Flight(self.pieces, roll)


def heading(now: Now) -> float:
    """Its head where it goes."""
    return math.degrees(math.atan2(now.speed[0], -now.speed[1]))


def against(now: Now) -> float:
    """Its flames away from where it is pushed to, and held up by them."""
    return math.degrees(math.atan2(now.push[0], G - now.push[1]))


def upright(now: Now) -> float:
    """On its way down: on its feet, a little into its drift."""
    return max(-14.0, min(14.0, now.speed[0] * 0.05))


class Flight:
    """A plan being flown: by() at any moment of it, going on."""

    def __init__(self, pieces: list[Piece], roll: float = 0.0) -> None:
        self.pieces, self.starts = pieces, [0.0]
        for piece in pieces:
            self.starts.append(self.starts[-1] + piece.long)
        self.long = self.starts[-1]
        self.gone, self.roll, self.rolling = 0.0, roll, 0.0

    def moment(self, t: float) -> Now:
        n = min(len(self.pieces) - 1, bisect_right(self.starts, max(0.0, t)) - 1)
        piece, s = self.pieces[n], min(max(0.0, t - self.starts[n]), self.pieces[n].long)
        h = min(8e-3, piece.long / 8)
        m = min(max(s, h), piece.long - h)
        a, b, c = piece.where(m - h), piece.where(m), piece.where(m + h)
        speed = ((c[0] - a[0]) / (2 * h), (c[1] - a[1]) / (2 * h))
        push = ((c[0] - 2 * b[0] + a[0]) / (h * h), (c[1] - 2 * b[1] + a[1]) / (h * h))
        up = math.radians(self.roll)  # it burns for what of the push goes its own way up: falling faster than it would, not at all
        lifts = (push[0] * math.sin(up) - (push[1] - G) * math.cos(up)) / G
        burns = max(piece.burn, min(2.3, 0.45 + 0.2 * lifts) if piece.jet and lifts > 0.15 else 0.0)
        return Now(piece.where(s), speed, push, piece.act, s / piece.long, s, burns, self.roll, piece.turns)

    def by(self, dt: float) -> Now:
        """So many seconds on; its roll goes after what the piece wants, on a spring."""
        for _ in range(max(1, round(dt / STEP))):
            self.gone = min(self.long, self.gone + STEP)
            now = self.moment(self.gone)
            piece = self.pieces[min(len(self.pieces) - 1, bisect_right(self.starts, self.gone) - 1)]
            off = ((piece.roll or against)(now) - self.roll + 180) % 360 - 180
            stiff = 26.0
            self.rolling += (stiff * stiff * off - 2 * 0.85 * stiff * self.rolling) * STEP
            self.roll += self.rolling * STEP
        return self.moment(self.gone)

    def over(self) -> bool:
        return self.gone >= self.long - 1e-9
