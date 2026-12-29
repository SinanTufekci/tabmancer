"""How the window opens (Sinan's pick, 2026-12-29: the landing), as loading.Loading plays it: Tabmancer hangs over the empty
Space, its staff up, and a small spirit for each session read is drawn into the flame, which grows. The list in, it dives and
lands on one knee and its staff; squares jump off the floor from there outward, and the faces they pass wake, the nearest
first. It looks up, is glad, stands there a while and flies home.

Here: its way (Dive), how it holds itself (pose) and the faces that come (Wave)."""

from __future__ import annotations

import math
import zlib
from bisect import bisect_left
from dataclasses import replace
from types import SimpleNamespace
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from ..bitart import Arm
from . import faces
from .bitacts import eyes, hang
from .bitair import FPS, knelt
from .bitfine import Fine
from .bitlooks import raising
from .paint import clamp, mixed
from .stafflight import LIGHT, SHADES, _box

if TYPE_CHECKING:
    from .graphspace import GraphSpace, Node

Spot = tuple[float, float]

SOUL, EYE = (".###.", "#####", "#o#o#", "#####", "#.#.#"), QColor(14, 17, 23)
RISES = 0.62  # seconds up from its floor
DIVES, KNEELS = 0.20, 0.80  # from the list in to the floor, and on its knee
STANDS = 1.15  # and there, glad, before it goes home
ACTS = 4.2  # seconds from one small thing it does up there to the next
RUNS, FORMS = 0.36, 0.36  # the squares' way to the farthest face; how long a face takes to come together
CELLS = 9  # squares across a face
MANY = 48  # more faces than this: each comes up in rows, no square of it on a way of its own
HOP, APART = 0.20, 21  # how long a square is in the air, and pixels from one to the next
FASTEST = 560.0  # pixels a second home, more or less


def ease(t: float) -> float:
    t = clamp(t)
    return t * t * (3 - 2 * t)


def mix(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def share(text: str, n: int = 0) -> float:
    """0 to 1, always the same for the same."""
    return (zlib.crc32(text.encode("utf-8", "surrogatepass")) >> 8 * n & 255) / 255


def curve(p0: Spot, v0: Spot, p1: Spot, v1: Spot, took: float, u: float) -> Spot:
    """From p0 to p1 in `took` seconds, leaving at the speed v0 and coming in at v1 (a cubic Hermite)."""
    a, b, c, d = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
    return (a * p0[0] + b * took * v0[0] + c * p1[0] + d * took * v1[0],
            a * p0[1] + b * took * v0[1] + c * p1[1] + d * took * v1[1])


class Dive:
    """Where Tabmancer is at each moment: up from its floor and hanging there, down where it lands, home."""

    def __init__(self, home: Spot, middle: Spot, wide: float, tall: float, start: float) -> None:
        self.home, self.middle, self.wide, self.tall, self.start = home, middle, wide, tall, start
        self.side = 1.0 if home[0] <= middle[0] else -1.0
        self.held_at = self.out_at = self.down_at = math.inf  # told to dive, off home, on its floor
        self.held_from = self.rests = self.out_from = middle
        self.out_speed: Spot = (0.0, 0.0)
        self.floor = home

    def hangs(self, t: float) -> Spot:
        x, y = self.middle
        return x + 10 * math.sin(t * 1.3), y - self.tall * 0.62 + 5 * math.sin(t * 2.1)

    def at(self, t: float) -> Spot:
        if t >= self.down_at:
            return self.floor
        if t >= self.out_at:
            took = self.down_at - self.out_at
            return curve(self.out_from, self.out_speed, self.floor, (0.0, 130.0), took, (t - self.out_at) / took)
        if t >= self.held_at:  # a little up first, then faster and faster
            u = clamp((t - self.held_at) / DIVES)
            v = u * u * (1.9 - 0.9 * u) - (0.10 * math.sin(math.pi * u * 2.4) if u < 1 / 2.4 else 0.0)
            return mix(self.held_from[0], self.rests[0], max(0.0, v)), mix(self.held_from[1], self.rests[1], v)
        u, (x, y) = clamp((t - self.start) / RISES), self.hangs(t)
        return mix(self.home[0], x, ease(u)), mix(self.home[1], y, 1 - (1 - u) ** 3)

    def velocity(self, t: float, over: float = 0.03) -> Spot:
        (ax, ay), (bx, by) = self.at(t - over), self.at(t + over)
        return (bx - ax) / (2 * over), (by - ay) / (2 * over)

    def dive(self, t: float, rests: Spot, floor: Spot) -> None:
        """The list is in: down there, and home after a while."""
        self.held_from = self.at(t)
        self.held_at, self.rests = t, rests
        self._leave(t + DIVES + KNEELS + STANDS, rests, (0.0, -150.0), floor)

    def land(self, t: float, floor: Spot) -> None:
        """Home now, from wherever it is."""
        if t < self.out_at:
            here, moving = self.at(t), self.velocity(t, 0.01)
            self._leave(t, here, (max(-300.0, min(300.0, moving[0])), max(-300.0, min(300.0, moving[1]))), floor)

    def _leave(self, t: float, spot: Spot, speed: Spot, floor: Spot) -> None:
        self.out_at, self.out_from, self.out_speed = t, spot, speed
        self.aim(floor)

    def aim(self, floor: Spot) -> None:
        """Its floor, moved or known at last."""
        self.floor = floor
        self.down_at = self.out_at + max(0.7, min(1.35, math.dist(self.out_from, floor) / FASTEST))


# --- how it holds itself --------------------------------------------------------------------------------------------


def pose(way: Dive, t: float, full: float, fed: float) -> tuple[Fine, tuple[float, float], tuple[str, ...]]:
    """How it is at t; what blows its cape; the parts that are there at once (bitbody). full: how much is in its flame, 0 to 1;
    fed: how lately something came into it, 0 to 1."""
    d = 1 if way.side > 0 else -1
    if t < min(way.held_at + DIVES, way.out_at):
        return hung(way, t, full, fed, d)
    s = t - way.held_at - DIVES
    if t < way.out_at and s < KNEELS:
        made, _ = knelt(SimpleNamespace(land_for=KNEELS * FPS, land_bounce=(KNEELS - s) * FPS, land_cool=1.0, direction=d, waiting=False))  # type: ignore[arg-type]
        made["flare"] += (0.6 + full) * max(0.0, 1 - s / 0.3)  # what it gathered goes into the floor
        return Fine(**made), (0.0, -max(0.0, 1 - s / 0.3)), ("squash", "hip", "lift", "lean", "head_y", "right") if s < 2 / FPS else ()
    if t < way.out_at:  # it stands there and looks at them, one side after the other
        s -= KNEELS
        looks = ease(s / 0.25) - 2 * ease((s - 0.5) / 0.25)
        crouch = ease((t - way.out_at + 0.14) / 0.12)
        return (replace(raising(0.0, t), lids=eyes("happy"), turn=16.0 * looks * d, body=6.0 * looks * d, look=(2.4 * looks * d, 0.4), tilt=0.0, lean=0.0,
                        left=hang(14 + 14 * crouch), squash=1 - 0.09 * crouch + 0.008 * math.sin(t * 5), beacon=1.0, chest=1.0), (0.0, 0.0), ())
    vx, vy = way.velocity(t)
    far = 1 / (math.hypot(vx, vy) + 160)
    lands = ease((way.down_at - t) / 0.25)
    return (replace(raising(0.0, t), lids=eyes("happy"), turn=max(-34.0, min(34.0, vx * 0.09)) * lands, body=max(-26.0, min(26.0, vx * 0.07)) * lands,
                    look=(2.0 * vx * far, 2.0 * vy * far), tilt=0.0, lean=0.0, left=hang(30), knees=0.4 * lands, left_foot=2.0 * lands, right_foot=1.5 * lands,
                    beacon=1.0, chest=1.0), (-0.8 * vx * far, max(-0.5, -0.8 * vy * far)), ())


def hung(way: Dive, t: float, full: float, fed: float, d: int) -> tuple[Fine, tuple[float, float], tuple[str, ...]]:
    """Up there, its staff over its head; now and then it turns round, waves, or looks about. Then down."""
    falls = ease((t - way.held_at) / 0.12)
    made = replace(raising(ease((t - way.start) / 0.5), t), knees=0.4 + 0.5 * falls, left_foot=2.0, right_foot=1.5, turn=10.0 * d, body=7.0 * d,
                   flare=1 + full + 0.4 * fed)
    if falls:
        return replace(made, lids=eyes("focused"), left=hang(72)), (0.0, -1.0), ()
    vx, vy = way.velocity(t)
    wind = 0.12 * math.sin(t * 2.1) - vx / 700, 0.10 + max(0.0, -vy) / 900
    up = t - way.start - RISES - 0.9
    which, s = int(up // ACTS) % 3, up % ACTS
    if up < 0 or s > 1.3:
        return replace(made, lids=eyes("happy" if up > 0 and s < 1.8 else "open")), wind, ()
    if which == 0:  # it looks about, at what comes
        looks = math.sin(math.tau * s / 1.3)
        return replace(made, turn=26.0 * looks, body=12.0 * looks, look=(3.0 * looks, 1.6), lids=eyes("open")), wind, ()
    if which == 1:  # once round
        round_ = 360 * ease(s / 0.8) * d
        return replace(made, turn=10.0 * d + round_, body=7.0 * d + round_, lids=eyes("happy")), wind, ("turn", "body")
    waves = 24 * math.sin(math.tau * s / 0.43) * ease(s / 0.2) * ease((1.3 - s) / 0.2)
    return replace(made, left=Arm("raise", waves), lids=eyes("happy")), wind, ()


# --- the faces ------------------------------------------------------------------------------------------------------


def soul(p: QPainter, x: float, y: float, unit: int, colour: QColor, legs: int = 0) -> None:
    """A small spirit, its middle there."""
    x0, y0 = round(x) - 5 * unit // 2, round(y) - 5 * unit // 2
    for j, row in enumerate(SOUL):
        for i, mark in enumerate(row):
            if mark == "." or (j == 4 and i // 2 % 2 == legs):
                continue
            p.fillRect(x0 + i * unit, y0 + j * unit, unit, unit, EYE if mark == "o" else colour)


class Wave:
    """The faces in Space as the first list comes: out from where it landed squares jump off the floor, one here and one
    there, and a face comes together out of squares once they are past it; an open one then opens its eyes."""

    def __init__(self, space: GraphSpace, near: QPointF) -> None:
        self.space, self.foot = space, near  # where it lands: known once the view is where it will be (begin)
        self.heads: dict[str, float] = {}  # when each begins to be there
        self.many = False
        self.pictures: dict[str, tuple[QImage, list[tuple[int, int, QColor]], float]] = {}
        self.hops: list[tuple[float, float, float, float, float]] = []  # when, where, how high, how large

    def begin(self, now: float) -> None:
        heads = {n.key: self.space.to_screen(n.x, n.y).toTuple() for n in self.space.space.alive() if n.key != "you"}
        self.foot = QPointF(*self.clear_spot(*self.foot.toTuple()))
        x0, y0 = self.foot.toTuple()
        far = {key: math.hypot(x - x0, (y - y0) * 1.25) for key, (x, y) in heads.items()}
        most, hit = max([240.0, *far.values()]), now + DIVES
        soon = max(0.0, RUNS * min(far.values(), default=0.0) / most - 0.04)  # the nearest one does not wait for it
        self.many = len(far) > MANY
        self.heads = {key: hit + 0.05 + RUNS * d / most - soon for key, d in far.items()}
        wide, high = self.space.width(), self.space.height()
        for i in range(-int(x0) // APART, int(wide - x0) // APART + 1):
            for j in range(-int(y0) // APART, int(high - y0) // APART + 1):
                a, b, c, late = (share(f"{i},{j}", n) for n in range(4))
                x, y = (i + a - 0.5) * APART, (j + b - 0.5) * APART
                d = math.hypot(x, y * 1.25)
                if c < 0.42 and 26 < d < most + 60:
                    self.hops.append((hit + RUNS * d / most + 0.17 * late - 0.05, x0 + x, y0 + y, 5 + 11 * b * (1 - 0.6 * d / most), 3.0 + 3.4 * a))
        self.hops.sort()

    def clear_spot(self, x0: float, y0: float) -> Spot:
        """For its feet: the nearest place where it covers no face and no name."""
        s, wide, high = self.space.cam.s, self.space.width(), self.space.height()
        taken = []
        for n in self.space.space.alive():
            (x, y), r = self.space.to_screen(n.x, n.y).toTuple(), n.radius * self.space.cam.s
            if abs(x - x0) < 340 and abs(y - y0) < 320:
                taken += [(x - r - 4, y - r - 4, x + r + 4, y + r + 4), (x - 58, y + n.radius * s, x + 58, y + n.radius * s + 34)]
        best, least = (x0, y0), math.inf
        for off, dx, dy in sorted((math.hypot(i * 26, j * 24), i * 26, j * 24) for i in range(-9, 10) for j in range(-6, 8)):
            if off >= least:
                break
            x, y = x0 + dx, y0 + dy
            if not (60 < x < wide - 60 and 80 < y < high - 70):
                continue
            covers = sum(max(0.0, min(x + 40, c) - max(x - 40, a)) * max(0.0, min(y + 4, d) - max(y - 62, b)) for a, b, c, d in taken)
            if off + covers * 0.6 < least:
                best, least = (x, y), off + covers * 0.6
        return best

    def hides(self, n: Node) -> bool:
        return n.key in self.heads

    def over(self) -> None:
        """All of them there at once."""
        self.heads.clear()
        self.space.gathering = None
        self.space.cache = None
        self.space.update()

    def step(self, now: float) -> None:
        for key, there in list(self.heads.items()):
            if now >= there + FORMS:
                del self.heads[key]
                n = self.space.space.nodes.get(key)
                if n is not None and n.live:
                    n.before, n.turned = "closed", now  # its eyes open
        if not self.heads:
            self.over()

    def cut(self, n: Node) -> tuple[QImage, list[tuple[int, int, QColor]], float]:
        """Its closed face in CELLS squares across: the small picture, its squares from the lowest up, half its width."""
        r = n.radius * 0.84
        half, fine = r * 1.3, 4
        big = QImage(CELLS * fine, CELLS * fine, QImage.Format.Format_ARGB32_Premultiplied)
        big.fill(0)
        p = QPainter(big)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = CELLS * fine / (2 * half)
        p.scale(k, k)
        faces.closed(p, QPointF(half, half), r, n.cli, self.space.closed_ink(n), 255.0, seen=r * self.space.cam.s, lead=n.lead, key=n.key)
        p.end()
        small = big.scaled(CELLS, CELLS, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        cells = []
        for j in range(CELLS - 1, -1, -1):
            for i in range(CELLS):
                colour = small.pixelColor(i, j)
                if colour.alpha() > 110:
                    cells.append((i, j, QColor(mixed(LIGHT.name(), colour.name(), 0.45))))
                else:
                    small.setPixel(i, j, 0)
        return small, cells, half

    def draw(self, p: QPainter, now: float) -> None:
        p.save()
        p.resetTransform()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        for when, x, y, high, side in self.hops[bisect_left(self.hops, (now - HOP,)):bisect_left(self.hops, (now,))]:
            u = (now - when) / HOP
            _box(p, x, y - high * 4 * u * (1 - u), side * (1 - u) ** 0.6 + 0.4, SHADES[min(6, 1 + int(u * 6))])
        for key, there in self.heads.items():
            n = self.space.space.nodes.get(key)
            if n is not None and now >= there - 0.04:
                self.draw_face(p, n, self.space.to_screen(n.x, n.y), clamp((now - there) / FORMS))
        p.restore()

    def draw_face(self, p: QPainter, n: Node, at: QPointF, u: float) -> None:
        """Its squares rise from under it, the lowest row first; those there are drawn as one picture."""
        if n.key not in self.pictures:
            self.pictures[n.key] = self.cut(n)
        small, cells, half = self.pictures[n.key]
        half *= self.space.cam.s
        side = 2 * half / CELLS
        rows = u * (CELLS + 3)  # a row is on its way for three rows' time
        done = max(0, min(CELLS, int(rows - 3 + 1)))
        p.setOpacity(n.shade)
        if done:
            p.drawImage(QRectF(at.x() - half, at.y() + half - done * side, 2 * half, done * side), small, QRectF(0, CELLS - done, CELLS, done))
        for i, j, colour in () if self.many else cells:
            row = CELLS - 1 - j
            if row < done or row >= rows:
                continue
            k = 1 - (1 - min(1.0, (rows - row) / 3)) ** 2
            x = at.x() + ((i + 0.5) * side - half) * (0.35 + 0.65 * k)
            y = at.y() + mix(half * 1.25, (j + 0.5) * side - half, k)
            _box(p, x, y, side * (0.6 + 0.4 * k), colour)
        p.setOpacity(1.0)


__all__ = ["Dive", "Wave", "ease", "mix", "pose", "share", "soul"]
