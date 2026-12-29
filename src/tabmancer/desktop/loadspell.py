"""On trial: the first reading as a spell (LOOK), over what loading.py does today.

"eight": today's. "spell": the same eight; squares trail behind it, each session read is left on the way as a small
spirit, and the list in it strikes with its staff in the air: the spirits fly to their places and each face comes together
there out of squares. "call": it comes down in the middle, its staff planted, and a square rises from under it for each
session read and goes round it, slowly; the list in, one blow, and they are off to their places.

Only the open ones open their eyes. The window is yours from the moment the list is in, as today: all of it is over within
GATHER_SECONDS, a key or a drag has every head there at once. Read in no time (QUICK): no spirits, one blow where it is."""

from __future__ import annotations

import math
import time
import zlib
from dataclasses import replace
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QRegion

from ..bitart import Frame
from . import bitfine, faces
from .bitacts import WINDS_S, struck
from .bitair import holding
from .loading import (
    BIG,
    BODY,
    DUST_APART,
    DUST_MOST,
    LAY_EVERY,
    QUICK,
    UP_SECONDS,
    Loading,
    Spot,
    Way,
    curve,
    ease,
    hue_of,
    mix,
)
from .paint import clamp, mixed
from .stafflight import HIT, LIGHT, LIT, SHADES, Thrown, _box

if TYPE_CHECKING:
    from .graphspace import GraphSpace, Node
    from .main import MainWindow

SOUL, EYE = (".###.", "#####", "#o#o#", "#####", "#.#.#"), QColor(14, 17, 23)
LOOK = "eight"  # "eight", "spell", "call"; "typed", "landing" or "door" (loadscenes.py)
STRIKE = 0.20  # seconds from the list in to the blow
LEAVES = 0.50  # and to its way home
TRAIL_S, TRAIL_APART = 1.15, 9.0  # how long a square of its trail is seen, and pixels from one to the next
FLIES, FARTHEST = 0.20, 0.44  # a spirit's way home: the nearest's seconds, the farthest's
FORMS = 0.36  # seconds a face takes to come together
CELLS = 9  # squares across a face
SMOOTH = 16  # ms a frame from the list in till the heads are there


def soul(p: QPainter, x: float, y: float, unit: int, colour: QColor, legs: int = 0) -> None:
    """A small spirit, its middle there."""
    x0, y0 = round(x) - 5 * unit // 2, round(y) - 5 * unit // 2
    for j, row in enumerate(SOUL):
        for i, mark in enumerate(row):
            if mark == "." or (j == 4 and i // 2 % 2 == legs):
                continue
            p.fillRect(x0 + i * unit, y0 + j * unit, unit, unit, EYE if mark == "o" else colour)


class Gathering:
    """The heads in Space as the first list comes: each in squares, once its spirit is there, in a wave from the blow."""

    def __init__(self, space: GraphSpace, after: float, middle: QPointF, souls: dict[str, tuple[QPointF, str, bool]]) -> None:
        self.space, self.after, self.middle, self.souls = space, after, middle, souls
        self.heads: dict[str, tuple[float, float]] = {}  # when its spirit sets off, when it is there
        self.pictures: dict[str, tuple[QImage, list[tuple[int, int, QColor]], float]] = {}

    def begin(self, now: float) -> None:
        heads = [n for n in self.space.space.alive() if n.key != "you"]
        far = {n.key: math.dist(self.space.to_screen(n.x, n.y).toTuple(), self.middle.toTuple()) for n in heads}
        most = max([1.0, *far.values()])
        for n in heads:
            begins = now + self.after
            self.heads[n.key] = begins, begins + mix(FLIES, FARTHEST, far[n.key] / most)

    def hides(self, n: Node) -> bool:
        return n.key in self.heads

    def over(self) -> None:
        """All of them there at once."""
        self.heads.clear()
        self.space.gathering = None
        self.space.cache = None
        self.space.update()

    def step(self, now: float) -> None:
        for key, (_, there) in list(self.heads.items()):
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
        p.setPen(Qt.PenStyle.NoPen)
        for key, (begins, there) in self.heads.items():
            n = self.space.space.nodes.get(key)
            if n is None or now < begins:
                continue
            at = self.space.to_screen(n.x, n.y)
            if now >= there - 0.04:
                self.draw_face(p, n, at, clamp((now - there) / FORMS), now)
            if now < there + 0.16 and (come := self.souls.get(n.session)) is not None:
                self.draw_soul(p, n, at, come, begins, there, now)
        p.restore()

    def draw_soul(self, p: QPainter, n: Node, at: QPointF, come: tuple[QPointF, str, bool], begins: float, there: float, now: float) -> None:
        """From where it was to under its face, squares behind it."""
        (spot, hue, is_open), s = come, self.space.cam.s
        x0, y0, x1, y1 = spot.x(), spot.y(), at.x(), at.y() + n.radius * s * 1.1
        way = 1 if zlib.crc32(n.key.encode("utf-8")) % 2 else -1
        bx, by = (x0 + x1) / 2 - (y1 - y0) * 0.22 * way, (y0 + y1) / 2 + (x1 - x0) * 0.22 * way - 24
        colour = QColor(hue)
        for i in range(10 if is_open else 4, -1, -1):
            u = (now - i * 0.018 - begins) / (there - begins)
            if not 0 <= u <= 1:
                continue
            v = u * u * (2.4 - 1.4 * u)
            x, y = (1 - v) ** 2 * x0 + 2 * v * (1 - v) * bx + v * v * x1, (1 - v) ** 2 * y0 + 2 * v * (1 - v) * by + v * v * y1
            if i or not is_open:
                _box(p, x, y, (5.0 if is_open else 3.4) * (1 - i / 11), SHADES[2 + i // 3] if i % 2 else colour)
            else:
                soul(p, x, y, 2, QColor(mixed(hue, LIT.name(), 0.35)), int(now * 14) % 2)

    def draw_face(self, p: QPainter, n: Node, at: QPointF, u: float, now: float) -> None:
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
        for i, j, colour in cells:
            row = CELLS - 1 - j
            if row < done or row >= rows:
                continue
            k = 1 - (1 - min(1.0, (rows - row) / 3)) ** 2
            x = at.x() + ((i + 0.5) * side - half) * (0.35 + 0.65 * k)
            y = at.y() + mix(half * 1.25, (j + 0.5) * side - half, k)
            _box(p, x, y, side * (0.6 + 0.4 * k), colour)
        p.setOpacity(1.0)


class Spelled(Way):
    """Today's way, but once the list is in it stops in the air, strikes, and goes home from there."""

    held_at = math.inf

    def hold(self, t: float, floor: Spot) -> None:
        if self.out_at < math.inf:
            return
        self.spun = self.trick(t)
        self.held_from = self.at(t), self.velocity(t, 0.01)
        (x, y), (vx, vy) = self.held_from
        self.held_at, self.rests = t, (x + vx * 0.11, y + vy * 0.11)
        self.leave(t + LEAVES, floor, self.rests, (0.0, 0.0))

    def at(self, t: float) -> Spot:
        if self.held_at <= t < self.out_at:
            return curve(self.held_from[0], self.held_from[1], self.rests, (0.0, 0.0), STRIKE - 0.04, clamp((t - self.held_at) / (STRIKE - 0.04)))
        return super().at(t)

    def trick(self, t: float) -> tuple[str, float]:
        if t < self.held_at:
            return super().trick(t)
        what, u = self.spun  # caught in the middle of one: round to the nearer end of it, quickly
        k = (t - self.held_at) / 0.18
        return (what, mix(u, 1.0 if u > 0.4 else 0.0, k)) if what and k < 1 else ("", 0.0)


class Planted(Spelled):
    """Up from its floor and down in the middle, where it stands."""

    def at(self, t: float) -> Spot:
        if t < min(self.held_at, self.in_at):
            return curve(self.home, (self.side * 220.0, -420.0), self.middle, (self.side * 30.0, 260.0), UP_SECONDS, clamp((t - self.start) / UP_SECONDS))
        return super().at(t) if t >= self.held_at else self.middle

    def trick(self, t: float) -> tuple[str, float]:
        return "", 0.0


class Spell(Loading):
    way_of: type[Spelled] = Spelled

    def __init__(self, window: MainWindow, with_bit: bool = True) -> None:
        self.marks: list[tuple[float, float, float, float, str]] = []  # its trail: when, where, how large, the colour being read
        self.came_far = (0.0, None)
        self.souls: list[tuple[float, float, float, str, bool, str]] = []  # when, where, the project's colour, open, whose
        self.lamp = -math.inf  # its flame flares: a session was read
        self.blow: tuple[float, float, float] | None = None
        self.thrown = Thrown(0.6)
        self.gathering: Gathering | None = None
        super().__init__(window, with_bit)

    # --- its way ---------------------------------------------------------------------------------------------

    def take_off(self) -> None:
        super().take_off()
        if self.way is not None:
            old = self.way
            self.way = self.way_of(old.home, old.middle, old.wide, old.tall, old.start)

    def list_shown(self) -> None:
        win, way = self.win(), self.way
        space = win.teams.space
        if not (self.isVisible() and self.moves and self.over_space() and isinstance(way, Spelled) and self.t > way.start + 0.12):
            super().list_shown()  # it is not up yet, or not over Space: as today
            return
        self.in_at = self.t
        home = self.floor()
        way.hold(self.t, home if home is not None else way.home)
        self.timer.setInterval(SMOOTH)
        quick = self.quick()
        souls = {} if quick else {
            whose: (space.mapFrom(win, QPointF(*self.soul_at(i, self.t + STRIKE)[:2])), hue, is_open)
            for i, (_, _, _, hue, is_open, whose) in enumerate(self.souls)}
        if space.isVisible():
            self.gathering = Gathering(space, STRIKE, space.mapFrom(win, QPointF(*way.rests)), souls)
            space.gather_in_squares(self.gathering)
        self.unlaid.clear()
        self.update()

    def finish(self) -> None:
        """The list in before it is up: no scene."""
        self.touch_down()

    def quick(self) -> bool:
        return self.first_read is None or time.monotonic() - self.first_read < QUICK

    def come_down(self) -> None:
        """A key, a drag, a failure: every head is there."""
        if self.gathering is not None and self.gathering.space.gathering is self.gathering:
            self.gathering.over()
            self.gathering.space.gathered_till = self.gathering.space.now()
        self.souls.clear()
        super().come_down()

    def resized(self) -> None:
        old = self.way
        super().resized()
        if self.way is not None and self.way is not old:
            self.way = self.way_of(self.way.home, self.way.middle, self.way.wide, self.way.tall, self.way.start)
            if self.in_at is not None:
                self.way.hold(self.t, self.way.home)
            self.marks.clear()
            self.souls.clear()

    def fly(self, dt: float) -> QRegion:
        way = self.way
        found = super().fly(dt)
        if self.way is None:
            return found
        self.trail.clear()
        if way.start + 0.05 < self.t < way.down_at:
            self.leave_marks(dt)
        while self.marks and self.t - self.marks[0][0] > TRAIL_S:
            self.marks.pop(0)
        if self.in_at is not None and self.blow is None and self.t >= self.in_at + STRIKE and isinstance(way, Spelled) and way.held_at < math.inf:
            self.blow = (self.t, *self.foot())
        return found

    def leave_marks(self, dt: float) -> None:
        """Squares where its two flames end, so far from each other however long a frame was."""
        for part in (0.25, 0.5, 0.75, 1.0):
            t = self.t - dt * (1 - part)
            a, b = self.flames(t, self.lean)
            was = self.came_far[1]
            if was is not None and math.dist(was, a) < TRAIL_APART:
                continue
            self.came_far = (t, a)
            r = len(self.marks)
            for n, (x, y) in enumerate((a, b)):
                self.marks.append((t, x + (r * 7 + n * 3) % 5 - 2, y + (r * 5 + n) % 5 - 2, 6.2 - (r + n) % 3 * 1.3, self.hue_now()))

    def reach(self) -> QRegion:
        found = super().reach()
        for i in range(0, len(self.marks), 10):
            some = self.marks[i:i + 11]
            xs, ys = [m[1] for m in some], [m[2] for m in some]
            found += QRectF(min(xs) - 6, min(ys) - 6, max(xs) - min(xs) + 12, max(ys) - min(ys) + 12).toAlignedRect()
        if self.blow is not None and self.t < self.blow[0] + HIT + 0.05:
            found += self.thrown.area(*self.blow[1:])
        return found + self.souls_reach()

    def souls_reach(self) -> QRegion:
        found = QRegion()
        if self.in_at is not None:  # they are off: all of them go from here
            return found
        for when, x, y, _, _, _ in reversed(self.souls):
            if self.t - when > 0.4:
                break
            found += QRect(round(x) - 9, round(y) - 9, 18, 18)
        beat = int(self.t * 5)  # a few of them blink or shift at a time
        for i in range(beat % 7, len(self.souls), 7):
            found += QRect(round(self.souls[i][1]) - 9, round(self.souls[i][2]) - 9, 18, 18)
        return found

    def fading(self) -> list[QRect]:
        return super().fading() + [QRect(round(x) - 9, round(y) - 9, 18, 18) for x, y in (self.soul_at(i, self.t)[:2] for i in range(len(self.souls)))]

    # --- what was read ---------------------------------------------------------------------------------------

    def lay(self) -> None:
        """A spirit for each session read: an open one with eyes, the others a square."""
        way = self.way
        if way is None or self.in_at is not None or self.t < way.in_at - 0.12:
            return
        x, y = way.at(self.t)
        while self.unlaid:
            read = self.unlaid[0]
            when, spot = self.last_dot
            if read.open and self.t - when < LAY_EVERY:
                return
            self.unlaid.popleft()
            self.lamp = self.t
            r = zlib.crc32(read.session.encode("utf-8"))
            at = (x + r % 9 - 4, y + 13 * BIG + r // 9 % 9 - 4)
            if self.takes(read.open, at, spot):
                self.souls.append((self.t, *at, hue_of(read.project), read.open, read.session))
                self.last_dot = (self.t if read.open else when, at)

    def takes(self, is_open: bool, at: Spot, last: Spot) -> bool:
        return is_open or (len(self.souls) < DUST_MOST and all(
            math.dist(at, one[1:3]) > (14 if one[4] else DUST_APART) for one in self.souls[-8:]))

    def soul_at(self, i: int, t: float) -> tuple[float, float, float]:
        """Where one is, and how far it is before (1) or behind (-1) Tabmancer."""
        return self.souls[i][1], self.souls[i][2], -1.0

    # --- drawn -----------------------------------------------------------------------------------------------

    def pose(self) -> bitfine.Fine:
        """As it strikes."""
        way = self.way
        assert way is not None
        since, d = self.t - way.held_at - STRIKE, way.side
        since = since * WINDS_S / STRIKE if since < 0 else since  # up and down quicker than elsewhere
        air = 1 - ease((self.t - way.out_at) / 0.15) if self.t > way.out_at else 1.0
        return replace(struck(since, self.t, 1 if d > 0 else -1), knees=0.35 * air, left_foot=2.0 * air, right_foot=1.5 * air)

    def foot(self) -> Spot:
        assert self.way is not None
        (x, y), k = self.way.at(self.t), self.scale(self.t)
        _, foot = bitfine.staff_ends(self.pose())
        return x + (foot.x() - bitfine.BOX[0] / 2) * k, y + (BODY - 1) * k + (foot.y() - bitfine.BOX[1] + 1) * k

    def draw_trail(self, p: QPainter) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for i, (when, x, y, size, hue) in enumerate(self.marks):
            k = (self.t - when) / TRAIL_S
            if 0 <= k < 1:
                _box(p, x, y, size * (1 - k) ** 0.8 + 0.6, QColor(hue) if i % 5 == 2 else SHADES[min(6, int(k * 8))])
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

    def draw_dots(self, p: QPainter, region: QRegion, since: float) -> None:
        self.draw_souls(p, region, -1)

    def draw_souls(self, p: QPainter, region: QRegion, side: int) -> None:
        gone = 0.0 if self.in_at is None else clamp((self.t - self.in_at - STRIKE) / 0.35)
        if gone >= 1:
            return
        at_home = {n.session for n in self.win().teams.space.space.alive()} if gone else set()
        box = QRectF(region.boundingRect()).adjusted(-9, -9, 9, 9)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for i, (when, _, _, hue, is_open, whose) in enumerate(self.souls):
            if whose in at_home:
                continue  # on its way home (Gathering)
            x, y, near = self.soul_at(i, self.t)
            if (near >= 0) != (side >= 0) or not box.contains(x, y):
                continue
            k = (self.t - when) / 0.22
            if is_open:
                bob = 1 if int(self.t * 5 + i) % 7 == 0 else 0
                soul(p, x, y - bob, 1 if k < 0.4 else 2, LIT if k < 0.6 else QColor(mixed(hue, LIT.name(), 0.15)), int(self.t * 5 + i) % 7 < 3)
            else:
                _box(p, x, y - 26 * gone, (5 if k < 0.6 else 3) * (1 - gone), LIT if k < 0.6 else QColor(mixed(hue, "#0b0c0f", 0.3)))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

    def draw_bit(self, p: QPainter) -> None:
        way, t = self.way, self.t
        if way is None:
            return
        if way.held_at <= t < way.out_at + 0.1:
            (x, y), what_u = way.at(t), way.trick(t)
            what, u = what_u
            pose = self.pose()
            if what == "roll":
                pose = replace(pose, turn=pose.turn + 360 * ease(u), body=pose.body + 360 * ease(u))
            settle = 1 - ease((t - way.held_at) / 0.2)
            self.put(p, Frame(pose), x, y, self.lean_held() * settle - (360 * ease(u) if what == "flip" else 0.0), self.scale(t), self.jet())
        else:
            super().draw_bit(p)
        if self.blow is not None and t < self.blow[0] + HIT:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            self.thrown.draw(p, self.blow[1], self.blow[2], t - self.blow[0])
            p.setRenderHint(QPainter.RenderHint.Antialiasing)

    def jet(self) -> bitfine.Jet | None:
        return 0.7, int(self.t * 30), 1

    def lean_held(self) -> float:
        return self.lean

    def put(self, p, frame, x, y, angle, k, jet=None) -> None:  # type: ignore[override]
        """Its staff is in its hand all the way."""
        pose = frame.pose if isinstance(frame.pose, bitfine.Fine) and frame.pose.staff else holding(frame.pose)
        burst = max(0.0, 1 - (self.t - self.lamp) / 0.25)
        if self.in_at is None and burst:
            pose = replace(pose, flare=pose.flare + 0.5 * burst)
        Loading.put(p, Frame(pose, frame.effects), x, y, angle, k, jet)


class Call(Spell):
    way_of = Planted

    def scale(self, t: float) -> float:
        return 1 + (super().scale(t) - 1) * 0.7 / (BIG - 1)  # it is what there is to see: larger than in the air

    def takes(self, is_open: bool, at: Spot, last: Spot) -> bool:
        return is_open or len(self.souls) < DUST_MOST

    def soul_at(self, i: int, t: float) -> tuple[float, float, float]:
        """Up out of the floor under it, then round it: each its own way, so that no line is seen."""
        when, _, _, _, is_open, whose = self.souls[i]
        r = zlib.crc32(whose.encode("utf-8"))
        a, b, c = (r & 255) / 255, (r >> 8 & 255) / 255, (r >> 16 & 255) / 255
        age = t - when
        out = ease(age / 0.7)
        wide = (62 + 118 * a if is_open else 48 + 170 * a ** 0.8) * out
        turn = math.tau * b + age * (0.95 - 0.45 * a) * (1 if self.way is None or self.way.side > 0 else -1)
        middle = self.way.middle if self.way is not None else (0.0, 0.0)
        high = mix(26.0, 30 - 120 * c, ease(age / 0.9)) + 3 * math.sin(age * 2 + r % 7)
        return middle[0] + wide * math.cos(turn), middle[1] + high + (wide * 0.2 + 26 * out) * math.sin(turn), math.sin(turn)

    def souls_reach(self) -> QRegion:
        if not self.souls or self.way is None or (self.in_at is not None and self.t > self.in_at + STRIKE + 0.4):
            return QRegion()
        x, y = self.way.middle
        return QRegion(QRect(round(x) - 232, round(y) - 180, 464, 310))

    def leave_marks(self, dt: float) -> None:
        way = self.way
        if self.t < way.in_at or self.t > way.out_at:
            super().leave_marks(dt)

    def fly(self, dt: float) -> QRegion:
        way = self.way
        if way.in_at <= self.t < way.in_at + dt and self.in_at is None:  # down: its staff is planted
            self.blow = (self.t, *self.foot())
        if self.in_at is not None and self.blow is not None and self.blow[0] < self.in_at:
            self.blow = None
        return super().fly(dt)

    def pose(self) -> bitfine.Fine:
        way = self.way
        assert way is not None
        if self.t < way.held_at:  # it stands and waits, its hand on the staff
            return struck(self.t - way.in_at, self.t, 1 if way.side > 0 else -1)
        pose = super().pose()
        return replace(pose, knees=0.0, left_foot=0.0, right_foot=0.0) if way.held_at > way.in_at else pose

    def jet(self) -> bitfine.Jet | None:
        return None if self.way is not None and self.way.held_at > self.way.in_at and self.t < self.way.out_at else super().jet()

    def draw_bit(self, p: QPainter) -> None:
        way, t = self.way, self.t
        if way is not None and way.in_at <= t < way.held_at:
            x, y = way.at(t)
            self.put(p, Frame(self.pose()), x, y, 0.0, self.scale(t))
            if self.blow is not None and t < self.blow[0] + HIT:
                p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
                self.thrown.draw(p, self.blow[1], self.blow[2], t - self.blow[0])
        else:
            super().draw_bit(p)
        self.draw_souls(p, self.visibleRegion() if way is None else QRegion(self.rect()), 1)


def made(window: MainWindow, with_bit: bool) -> Loading:
    from . import loadscenes  # they are made of what is here

    kinds: dict[str, type[Loading]] = {"spell": Spell, "call": Call, "typed": loadscenes.Typed, "landing": loadscenes.Landing, "door": loadscenes.Door}
    return kinds.get(LOOK, Loading)(window, with_bit)


__all__ = ["LOOK", "Call", "Gathering", "Spell", "made"]
