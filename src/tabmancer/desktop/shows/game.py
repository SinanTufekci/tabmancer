"""Bit's game: the week as a level Bit runs through. While it runs you do not see that the level is a chart: every hill
as high as that day's tokens, in the colours of that day's projects. At the end the picture goes back and the whole
week lies there, the hole of a restart still in it; that is the picture to share.

A scene is there only if what it tells happened. Each runs to its stop and lives on there by the other clock: Bit has
something to do, messages go on, the eight goes round. Space makes Bit jump, and whoever is with it."""

from __future__ import annotations

import functools
import math
from collections.abc import Callable, Sequence
from dataclasses import replace
from itertools import pairwise

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from ...bitart import Frame
from ...wrapstory import DAYS, MONTHS, WEEK, Crew, Face, Step, Story, clock, dates, varied
from .. import bitacts, bitfine, faces
from ..bitacts import eyes, hang
from . import gamebit as bit
from . import grounds
from . import pixels as px
from .gamebit import FPS, acted, back, idle, mix, moment, smooth
from .pixels import DARK, GOLD, INK, QUIET, Ground, write

W, H, UNIT = 320, 180, 4  # a scene in squares, and how many points of the stage a square is
BIT = 2.6  # how many times as large as in the window Bit is
RUN = 128.0  # squares a second
CHANGE = 0.5  # seconds the picture takes to go on to the next scene, Bit running and jumping over the seam
ENTER = 38.0  # where Bit is when a scene that it runs into begins
LAG = 0.165  # seconds from one to the next of those who follow Bit through the air
NUMBERS = ("No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve")
Spot = tuple[float, float]


def short(n: float) -> str:
    """62.4M"""
    for size, sign in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
        if n >= size * 0.9995:
            much = n / size
            return f"{much:.0f}{sign}" if much >= 99.95 or sign == "k" else f"{much:.1f}".removesuffix(".0") + sign
    return f"{n:.0f}"


def counted(n: float) -> str:
    return f"{round(n):,}"


def day_of(step: Step) -> str:
    return DAYS[step.first.weekday()] if step.first == step.last else f"the week of {step.short}"


def way(spots: Sequence[tuple[float, float, float]], t: float) -> Spot:
    """Where it is on a smooth way through (when, x, y)."""
    i = max(0, min(len(spots) - 2, sum(t >= s[0] for s in spots) - 1))
    a, b = spots[i], spots[i + 1]
    long = b[0] - a[0]
    u = max(0.0, min(1.0, (t - a[0]) / long))
    out = []
    for k in (1, 2):
        before, after = spots[max(0, i - 1)], spots[min(len(spots) - 1, i + 2)]
        m0, m1 = (b[k] - before[k]) / (b[0] - before[0]) * long, (after[k] - a[k]) / (after[0] - a[0]) * long
        out.append((2 * u ** 3 - 3 * u ** 2 + 1) * a[k] + (u ** 3 - 2 * u ** 2 + u) * m0 + (3 * u ** 2 - 2 * u ** 3) * b[k]
                   + (u ** 3 - u ** 2) * m1)
    return out[0], out[1]


def key(points: Sequence[tuple[float, ...]], t: float) -> tuple[float, ...]:
    """Softly from one to the next: (when, a, b, ...)."""
    if t <= points[0][0]:
        return points[0][1:]
    for a, b in pairwise(points):
        if t < b[0]:
            u = smooth((t - a[0]) / (b[0] - a[0]))
            return tuple(mix(p, q, u) for p, q in zip(a[1:], b[1:], strict=True))
    return points[-1][1:]


@functools.lru_cache(maxsize=96)
def _head(cli: str, tint: str, lead: bool, state: str, r: float, key: str) -> QImage:
    """A head without its eyes, r pixels of the screen large: there can be forty of them, and only their eyes move."""
    side = 2 * math.ceil(1.75 * r)
    out = px.blank(side, side)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    faces.edge(p, QPointF(side / 2, side / 2), r, cli, DARK, 190, 3.0 * r / 27)
    faces.head(p, QPointF(side / 2, side / 2), r, cli, tint, state, lead=lead, key=key, seen=max(faces.PLAIN, r))
    p.end()
    return out.copy()  # without what it was drawn with, which stays with it else (faces.stamp)


class Scene:
    say, out, joins = 2.0, CHANGE, False  # when it has said its word; how long it goes on after the click; it is where the last one was

    def __init__(self, game: Game) -> None:
        self.game, self.story = game, game.story

    def draw(self, p: QPainter, s: float, now: float) -> None:
        raise NotImplementedError

    # --- what they share

    def backdrop(self, p: QPainter, tones: px.Tones, off: float = 0.0, base: float = 128.0, w: int = W, h: int = H) -> None:
        p.drawImage(QPointF(0, 0), px.sky(tones, w, h))
        px.hills(p, w, tones, off, base)

    def face(self, p: QPainter, x: float, y: float, r: float, who: Face, now: float, *, glad: float = 0.0, state: str = "working",
             gaze: Spot | None = None, turn: float = 0.0, shut: bool = False, grows: bool = False, legs: float | None = 0.0) -> None:
        """A session, r over the ground at y without its legs. gaze: where it looks; glad: how much it smiles; grows: its
        size is changing; legs: how fast they go (None: it lies, or has drawn them in)."""
        if legs is not None and not shut:
            y = self.legs(p, x, y, r, who, now, legs)
        unit, drawn = 1 / UNIT, not (turn or shut or grows)
        if drawn:
            screen = p.deviceTransform()
            size = screen.m11()  # pixels of the screen a square is
            head = _head(who.cli, who.tint, who.lead, state, round(r * size * 2) / 2, who.key)
            x, y = (round(x * size + screen.dx()) - screen.dx()) / size, (round(y * size + screen.dy()) - screen.dy()) / size
            half = head.width() / 2 / size
            p.drawImage(QRectF(x - half, y - half, 2 * half, 2 * half), head)
        p.save()
        p.translate(x, y)
        p.scale(unit, unit)
        if turn:
            p.rotate(turn)
        o, r = QPointF(0, 0), r / unit
        if shut:
            faces.closed(p, o, r, who.cli, who.tint, 255, key=who.key)
        else:
            if not drawn:
                faces.edge(p, o, r, who.cli, DARK, 190, r / 9, q=faces.still(state, 99.0))  # it nods as the head does
                faces.head(p, o, r, who.cli, who.tint, state, lead=who.lead, key=who.key, kept=True)
            seen = (*gaze, 0.0) if gaze is not None and glad < 0.5 else (1.0, 0.0, 1.0) if glad >= 0.5 else None
            faces.eyes(p, o, r, state, key=who.key, now=now, gaze=seen, smile=glad)
        p.restore()

    def legs(self, p: QPainter, x: float, y: float, r: float, who: Face, now: float, pace: float) -> float:
        """Its two short legs, in squares; and how high its middle is on them."""
        up, foot, own = 0.42 * r, y + r, faces.seed(who.key) % 97 / 15
        cloth, thick = px.mix(who.tint, "#10142c", 0.45), max(1.0, round(r * 0.5) / 2)
        for side in (-1, 1):
            step = math.sin(now * 15 + own) * side * pace
            fx, fy = x + side * r * 0.36 + 0.22 * r * step, foot - max(0.0, step) * 0.22 * r
            p.fillRect(QRectF(fx - thick / 2, fy - up - 0.25 * r, thick, up + 0.25 * r), cloth)
            p.fillRect(QRectF(fx - thick / 2 - 0.25, fy - 0.19 * r, thick + 0.16 * r, 0.19 * r), QColor(INK))
        return y - up

    def named(self, who: Face | Crew) -> str:
        """Its name as these letters can write it; nothing when they can write none of it (日本語)."""
        name = " ".join(px.plain(self.story.called(who)).split())
        return name if any(c.isalnum() for c in name) else ""

    def said(self, p: QPainter, s: float, number: str, label: str, since: float = 0.0, size: int = 5, right: bool = False,
             gone: float = 0.0, colour: str = INK, room: float = 296, beside: bool = False, more: str = "") -> None:
        """The one large number of a scene, and what it is, dropping in from above. room: how wide a line of its words
        may be; beside: they stand after the number, not under it; more: said in small letters below."""
        if s < since:
            return
        y = 12 - 80 * (1 - back((s - since) / 0.38)) - 90 * gone
        while px.wide(number, size) > W - 90 and size > 2:
            size -= 1
        x = W - 15 - px.wide(number, size) if right else 14
        write(p, x, y, number, size, colour)
        left, top, big = 15.0, y + 8 * size + 2, 2
        if beside:
            left, top = x + px.wide(number, size) + 9, y + 1
            room = min(room, W - 12 - left)
        parts = label.split("|")  # where a line must end
        rows = [row for part in parts for row in px.lines(part, round(room), 2)]
        if len(rows) > 2 or any(px.wide(row, 2) > room for row in rows):
            rows, big = px.lines(label.replace("|", " "), round(room)), 1
        for n, row in enumerate(rows):
            write(p, W - 14 - px.wide(row, big) if right else left, top + (19 if big == 2 else 11) * n, row, big, GOLD if not right else QUIET)
        if more:
            write(p, left, top + (19 if big == 2 else 11) * len(rows) + 1, more, 1, QUIET)

    def hopping(self, t: float, n: int, quick: float = 1.0) -> float:
        """How high one is as it hops along."""
        return abs(math.sin((t * 2.3 * quick + n * 0.37) * math.pi)) * 6.5 * quick

    def restless(self, now: float, who: Face) -> float:
        """One that stands about hops now and then, each when it feels like it."""
        own = faces.seed(who.key) % 97 / 97
        u = (now / 3.7 + own) % 1 / 0.12
        return 5.0 * 4 * u * (1 - u) if u < 1 else 0.0

    def trail(self, p: QPainter, where: Callable[[float], Spot | None], k: float, down: float = 0.0) -> None:
        """What its two flames leave behind it, in squares, cooling. where: its feet, so many seconds ago (or what
        is `down` squares over them)."""
        steps = [where(n / FPS) for n in range(38)]
        for n in range(1, len(steps) - 1):
            a, b, c = steps[n - 1], steps[n], steps[n + 1]
            if a is None or b is None or c is None:
                break
            age = n / 38
            lean = math.radians(22 * math.tanh((a[0] - c[0]) * FPS / 2 * UNIT / k * 0.075 / 22))
            tone = px.mix("#fff2b8", "#ff9a5c", age * 2.4) if age < 0.4 else px.mix("#ff9a5c", "#b04a78", (age - 0.4) / 0.6)
            tone.setAlphaF(1 - age ** 2)
            side = 2 if age < 0.5 else 1
            for off in (-0.45, 0.45):
                x, y = mix(b[0], c[0], 0.5 + off), mix(b[1], c[1], 0.5 + off)
                for foot in (-9.3, 9.3):
                    dx, dy = foot * k / UNIT, 1.2 * k
                    px.square(p, x + dx * math.cos(lean) - dy * math.sin(lean) - side / 2, y + down + dy * math.cos(lean) + dx * math.sin(lean), side, tone)

    def flight(self, where: Callable[[float], Spot], t: float, k: float, glad: bool = True) -> Frame:
        """How it holds itself in the air; where: its feet, so many seconds ago (or ahead)."""
        (x0, _), (x1, _) = where(0.05), where(-0.05)
        return bit.flying(t, (x1 - x0) / 0.1 * UNIT / k * 0.075, glad)


# --- the scenes ------------------------------------------------------------------------------------------------------

class Open(Scene):
    """Night, Bit asleep beside the first sign. Your click is the start button."""
    say, out = 1.2, 1.55

    def draw(self, p: QPainter, s: float, now: float) -> None:
        self.backdrop(p, px.NIGHT, 90, 104)
        u = now / 6.5 % 1  # a star falls now and then
        if u < 0.09:
            for n in range(9):
                tone = QColor("#e8ecff")
                tone.setAlphaF((1 - n / 9) * (1 - u / 0.09) ** 0.5)
                px.square(p, 210 + 900 * u - 3 * n, 14 + 330 * u - 1.2 * n, 1, tone)
        ground, base = self.game.road, 150.0
        ground.draw(p, W, 0, base)
        px.moon(p, 293, 82, 11)
        px.tent(p, 268, base - ground.at(268) + 2)
        px.fire(p, 128, base - ground.at(128) + 2, now)
        sign = 96.0
        px.board(p, sign, base - ground.at(sign) + 1, self.game.active[0].short)
        gone = s - self.say
        up = 95 * smooth((gone - 0.35) / 0.45)
        title = "Your week" if self.story.period == WEEK else "Your month"
        size = 5
        x: float = (W - px.wide(title, size)) // 2
        for n, c in enumerate(title):
            drop = 1 - back((s - 0.05 * n) / 0.45)
            write(p, x, 24 - up - 90 * drop + 2.2 * math.sin(now * 2.6 + n * 0.6), c, size)
            x += (len(px.LETTERS[c]) + 1) * size
        when = px.plain(dates(self.story))
        write(p, (W - px.wide(when)) / 2, 71 - up, when, 1, GOLD, clear=smooth((s - 0.5) / 0.3))
        if s > 0.8:
            px.button(p, W / 2 + 36, 100 - 1.4 * up + (1 if now % 1.6 < 0.8 and gone <= 0 else 0), "click to start", 0 < gone < 0.3)
        a = max(0.0, gone - 0.62)
        x = 62 + (RUN * a * a if a < 0.5 else RUN * (a - 0.25))
        frame = acted(gone, ((-99.0, lambda t: bitacts.sleep(moment(now))), (0.04, lambda t: bitacts.wake(moment(t - 0.04, 0.8 - t))),
                             (0.62, lambda t: bit.running(t, min(1.0, a * 2.2)))), 0.14)
        self.game.bit(p, x, base - ground.at(x), frame, now)


class Come(Scene):
    """Tabs hang in the air. Bit bumps them from below, a session jumps out of each; in the end all stand together."""

    def __init__(self, game: Game) -> None:
        super().__init__(game)
        cast = varied(self.story.cast, 36)
        units: dict[tuple[int, int], list[int]] = {}
        for n, one in enumerate(cast):
            units.setdefault((one.first, -1 if one.crew is None else one.crew), []).append(n)
        for (first, crew), who in list(units.items()):  # a team comes as one, on its first day
            if crew >= 0:
                early = min(k for k in units if k[1] == crew)
                if early != (first, crew):
                    units[early] += units.pop((first, crew))
        groups = [units[k] for k in sorted(units)]
        while len(groups) > 6:
            groups[-2:] = [groups[-2] + groups[-1]]
        self.blocks: list[tuple[float, float, int, float]] = []  # x, over the ground, who, when it is hit
        self.hits: list[tuple[float, float, int, str]] = []  # when, x, how many, whose colour
        x, crowd = 122.0, max(0, self.story.sessions - len(cast))
        for g, who in enumerate(groups):
            more = crowd if g == len(groups) - 1 else 0
            shown = len(who) + min(more, 24)
            across = min(8, shown if shown <= 4 else max(4, math.ceil(shown / 3)))
            middle = x + across * 8
            hit = (middle - ENTER) / RUN
            for n in range(shown):
                bx, by = x + n % across * 16, 50 + n // across * 16
                self.blocks.append((bx, by, who[n] if n < len(who) else -1, hit + 0.018 * abs(bx + 8 - middle) / 4 + 0.05 * (n // across)))
            self.hits.append((hit, middle, len(who) + more, cast[who[0]].tint))
            x += across * 16 + 78
        self.end = self.hits[-1][1] + 104  # where Bit stops
        self.brake = (self.end - 32 - ENTER) / RUN
        self.still = self.brake + 0.5
        self.cast = cast
        self.popped = {who: at for *_, who, at in self.blocks if who >= 0}
        self.from_ = {who: (bx + 8, by + 8) for bx, by, who, _ in self.blocks if who >= 0}
        self.order = sorted(self.popped, key=lambda who: (self.popped[who], who))
        self.say = self.still + 1.15 + 0.022 * len(cast)
        self.r = 9.0 if len(cast) <= 14 else 7.4 if len(cast) <= 24 else 6.2
        self.places = self.photo()

    def photo(self) -> dict[int, tuple[float, float, int]]:
        """Where each stands at the end, for one picture of them all: rows, the later ones behind."""
        n, gap = len(self.cast), self.r * 2.12
        front = max(1, min(n, math.ceil((math.sqrt(8 * n + 1) + 1) / 2) + (2 if n > 6 else 0)))
        out: dict[int, tuple[float, float, int]] = {}
        row, left, who = 0, front, list(range(n))
        while who:
            here, who = who[:left], who[left:]
            for i, one in enumerate(here):
                out[one] = ((i - (len(here) - 1) / 2) * gap, row * self.r * 1.5, row)
            row, left = row + 1, max(1, left - 1)
        return out

    @functools.cached_property
    def ground(self) -> Ground:
        return self.game.rolling(round(self.end) + 330, level=(self.end - 190, self.end + 40))

    def bit_x(self, s: float) -> float:
        t = max(0.0, s - self.brake)
        if s <= self.brake:
            return ENTER + RUN * s
        u = min(1.0, t / 0.5)
        return self.end - 32 + 32 * (1 - (1 - u) ** 2)

    def draw(self, p: QPainter, s: float, now: float) -> None:
        ground, x = self.ground, self.bit_x(s)
        middle = self.end - 104
        close = smooth((s - self.brake) / 0.9)
        left = max(0.0, mix(max(0.0, x - 118), self.end - 243, close))
        base = 134.0 + 14 * close
        self.backdrop(p, px.toward(px.NIGHT, px.DAY, s / self.brake * 0.9), left, base)
        ground.draw(p, W, left, base)
        for n, (bx, by, _, at) in enumerate(self.blocks):
            off = (s - at - 0.45) / 0.3  # an empty tab shuts
            if -20 < bx - left < W and off < 1:
                b = (s - at) / 0.2
                hang_ = 4 * math.sin(now * 1.7 + bx * 0.05) * 0.25
                y = round(base - self.under(n) - by - 16 - (5 * math.sin(math.pi * b) if 0 < b < 1 else 0) + hang_)
                half = 8 - round(8 * max(0.0, off))
                p.drawImage(QRectF(round(bx - left), y + 8 - half, 16, 2 * half), px.tab(s < at), QRectF(0, 8 - half, 16, 2 * half))
        for n, (bx, by, who, at) in enumerate(self.blocks):
            px.burst(p, s - at, bx + 8 - left, base - self.under(n) - by - 16, self.cast[who].tint if who >= 0 else "#8fa4d8", n, 6)
        party = []
        for n, who in enumerate(self.order):
            at = self.popped[who]
            if s < at:
                continue
            one, (bx, by) = self.cast[who], self.from_[who]
            fx = x - 26 - 18.5 * n
            fy = ground.at(fx) + self.r + self.hopping(s, n)
            u = (s - at) / 0.8
            if u < 1:
                y0 = self.under_x(bx) + by + 14
                fx, fy = bx + (fx - bx) * u * (1.6 - 0.6 * u), y0 + (fy - y0) * u + 100 * u * (1 - u) * (1 if fx > left - 60 else 0.4)
            dx, dy, row = self.places[who]
            v = (s - self.still - 0.022 * n) / 0.5
            if v > 0:
                goal = middle + dx, ground.at(middle + dx) + self.r + dy
                fx, fy = mix(max(fx, left - 14), goal[0], smooth(v)), mix(fy, goal[1], smooth(v)) + 18 * 4 * min(1, v) * (1 - min(1, v))
                if v >= 1:
                    fy += self.restless(now, one) * (1 if row == 0 or n % 3 else 0.6) + 9 * self.game.leap(now, 0.05 + 0.03 * n)
            if -14 < fx - left < W + 14:
                party.append((row if v > 0 else 0, fx - left, base - fy, one, u < 1.3 or (v > 0.6 and n % 3 == 0), 1.0 if v < 1 else 0.0))
        for _, fx, fy, one, glad, pace in sorted(party, key=lambda f: -f[0]):
            self.face(p, fx, fy, self.r, one, now, glad=1.0 if glad else 0.0, legs=pace)
        y, frame = ground.at(x), None
        for hit, *_ in self.hits:
            u = (s - hit + 0.27) / 0.54
            if 0 < u < 1:
                y += 20 * 4 * u * (1 - u)
                frame = bit.between(bit.running(s), bit.leaping(1 - 2 * u), min(1.0, u / 0.12, (1 - u) / 0.12))
        frame = frame or acted(s, ((-9.0, lambda t: bit.running(t, min(1.0, max(0.0, 1 - (t - self.brake) / 0.5)))),
                                   (self.still, lambda t: idle(now, ("wave", "look", "stand", "whistle", "cheer")))))
        self.dust(p, s, x - left, base, ground, left, s < self.brake)
        self.game.bit(p, x - left, base - y, frame, now, still=s >= self.still)
        there = sum(n * smooth((s - hit) / 0.25) for hit, _, n, _ in self.hits)
        self.said(p, s, counted(there), "session" if self.story.sessions == 1 else "sessions", self.hits[0][0])
        for hit, bx, n, tint in self.hits:
            u = (s - hit) / 0.8
            if 0 < u < 1:
                words = f"+{n}"
                write(p, bx + 44 - (x - 118 if left > 0 else 0) - px.wide(words, 2) / 2, base - ground.at(bx) - 78 - 14 * smooth(u), words, 2,
                      px.mix(tint, "#ffffff", 0.4).name(), clear=min(1.0, (1 - u) * 4))

    def under(self, n: int) -> float:
        """How high the ground is under a block (all of a group hang level)."""
        return self.under_x(self.blocks[n][0])

    def under_x(self, x: float) -> float:
        return self.ground.at(min(self.hits, key=lambda hit: abs(hit[1] - x))[1])

    def dust(self, p: QPainter, t: float, x: float, base: float, ground: Ground, left: float, on: bool) -> None:
        for n in range(4 if on else 0):
            a = (t * 3 + n / 4) % 1
            side = 2 if a < 0.5 else 1
            tone = QColor("#ffffff")
            tone.setAlphaF(0.7 * (1 - a))
            px.square(p, x - 6 - 14 * a, base - ground.at(x + left - 6 - 14 * a) - 1 - 5 * a * (1 + n % 2), side, tone)


class Quiet(Scene):
    """The day with the least in it: a low meadow, everyone lies down for a while."""
    say = 2.3

    def __init__(self, game: Game, step: int) -> None:
        super().__init__(game)
        self.step, self.kind = self.story.steps[step], game.kinds[step]
        here = sorted((f for f in self.story.cast if step < len(f.steps) and f.steps[step]), key=lambda f: -f.steps[step])
        self.here = here[:5] or list(self.story.cast[:2])

    @functools.cached_property
    def ground(self) -> Ground:
        return Ground([24 + 3.0 * math.sin(x / 46) + 1.2 * math.sin(x / 13) for x in range(W + 40)], lambda _: self.step.parts, made=lambda _: self.kind)

    def draw(self, p: QPainter, s: float, now: float) -> None:
        base, ground = 160.0, self.ground
        self.backdrop(p, px.PALE, 260, 122)
        px.sun(p, 262, 40, 13, False)
        ground.draw(p, W, 0, base)
        self.tree(p, 268, base - ground.at(268) + 1, now)
        for n in range(16):  # flowers, in a light wind
            x = 9 + n * 41 % W
            y, lean = base - ground.at(x), math.sin(now * 1.3 + x * 0.05)
            px.square(p, x, y - 3, 1, "#3f7d57")
            px.square(p, x, y - 2, 1, "#3f7d57")
            px.square(p, x - 1 + 0.8 * lean, y - 5, 2, ("#fbf7ec", "#f2a7b5", "#ffd98a")[n % 3])
        px.board(p, 26, base - ground.at(26) + 1, self.step.short)
        for n, one in enumerate(self.here):
            x = 120 + n * 26.0
            a = smooth((s - 0.10 * n) / 0.9)
            fx = mix(x - 54, x, a)
            high = self.hopping(s * 0.8, n, 0.8) * (1 - a) + 9 * self.game.leap(now, 0.1 + 0.05 * n)
            asleep = s > 1.2 + 0.1 * n and not self.game.leap(now, 0.1 + 0.05 * n) and self.woken(now) > 1.6
            breath = 0.25 * math.sin(now * 1.6 + n)
            self.face(p, fx, base - ground.at(fx) - 9.4 - high + breath, 10.0, one, now, state="idle" if asleep else "working", turn=-7 if asleep and n % 2 else 0,
                      legs=None if asleep else 1 - a)
            if asleep:
                for i in range(2):
                    u = (now * 0.35 + n * 0.31 + i / 2) % 1
                    write(p, fx + 7 + 7 * u, base - ground.at(fx) - 24 - 15 * u, "z", 1, "#ffffff", "", 0.8 * math.sin(math.pi * u))
        bx, by = 210 + 60 * math.sin(now * 0.37) + 9 * math.sin(now * 2.1), 96 + 14 * math.sin(now * 0.8) + 4 * math.sin(now * 5)
        wing, bx, by = 3 if math.sin(now * 19) > 0 else 1, round(bx), round(by)  # a butterfly
        for side in (-1, 1):
            p.fillRect(QRectF(bx - wing if side < 0 else bx + 1, by - 2, wing, 3), QColor("#ff9fb4"))
            p.fillRect(QRectF(bx - wing if side < 0 else bx + 1, by + 1, max(1, wing - 1), 2), QColor("#ffd98a"))
        p.fillRect(QRectF(bx, by - 2, 1, 5), QColor(DARK))
        a = smooth(s / 1.1)
        x = mix(ENTER, 84, a)
        frame = acted(s, ((-9.0, lambda t: bit.running(t * 0.7, 0.5 * min(1.0, (1.1 - t) * 3))), (1.1, lambda t: idle(now, ("sit", "coffee")))))
        self.game.bit(p, x, base - ground.at(x), frame, now, still=s > 1.1)
        name = day_of(self.step)
        self.said(p, s, short(self.step.tokens), f"tokens. A quiet {name}." if self.step.first == self.step.last else f"tokens. A quiet week, from {self.step.short}.", 0.7, room=248)

    @staticmethod
    @px.hard
    def tree(p: QPainter, x: float, y: float, now: float) -> None:
        x, y = round(x), round(y)
        p.fillRect(QRectF(x - 3, y - 26, 6, 26), QColor("#6f452c"))
        p.fillRect(QRectF(x - 3, y - 26, 2, 26), QColor("#8a5a3c"))
        for n, (dx, dy, r) in enumerate(((-12, 31, 11), (12, 33, 11), (0, 43, 15))):
            sway = round(1.2 * math.sin(now * 1.1 + n))
            for j in range(-r, r + 1, 1):
                half = round(math.sqrt((r + 0.5) ** 2 - j * j) / 2) * 2
                p.fillRect(QRectF(x + dx + sway - half, y - dy + j, 2 * half, 1), QColor("#3f8f6b" if j > -r // 3 else "#5fb487"))
        for n in range(3):  # a leaf comes down now and then
            u = (now / 5 + n / 3) % 1
            px.square(p, x - 14 + 13 * n + 6 * math.sin(u * 9 + n), y - 24 + 23 * u, 2, "#5fb487")

    def woken(self, now: float) -> float:
        """Seconds since you made them jump."""
        return now - self.game.jumped if now >= self.game.jumped else 99.0


CLIFF, OTHER, FLOOR, SIDE = 92, 236, 122, 6  # the two cliffs, their top's row, and a square of the bridge


class Bridge(Scene):
    """What they said to each other flies over, a square a message, and lies down as a bridge. Bit runs over it."""
    say = 3.0
    FLIGHT = 0.46

    def __init__(self, game: Game) -> None:
        super().__init__(game)
        cast, crews = self.story.cast, self.story.crews
        if len(crews) > 1:
            sides = [list(crews[0].faces[:4]), list(crews[1].faces[:4])]
            self.signs = [self.named(crew) for crew in crews[:2]]
        else:
            all_ = list(crews[0].faces[:8]) if crews else list(range(min(6, len(cast))))
            sides = [all_[:(len(all_) + 1) // 2], all_[(len(all_) + 1) // 2:]]
            self.signs = ["", ""]
        self.left, self.right = ([cast[i] for i in side] for side in sides)
        self.at = [(CLIFF - 13 - 21.5 * n, one) for n, one in enumerate(self.left)] + [(OTHER + 13 + 20.5 * n, one) for n, one in enumerate(self.right)]
        rows = 2 + min(2, (self.story.between or 0) // 1500)
        self.tiles: list[tuple[int, int, int, float]] = []  # x, row, whose, when it is there
        for i in range((OTHER - CLIFF) // SIDE):
            for r in range(rows + i % 2):
                h = (i * 131 + r * 977 + 7) * 2654435761 % 2 ** 32
                who = h // 40 % len(self.left) if h // 7 % 5 or not self.right else len(self.left) + h % len(self.right)
                self.tiles.append((CLIFF + i * SIDE, r, who, 0.5 + 1.7 * (i + r * 1.4 + h % 10 / 10) / 26))
        self.tiles.sort(key=lambda tile: tile[3])

    @functools.cached_property
    def ground(self) -> Ground:
        tints = [self.left[0].tint, (self.right or self.left)[0].tint]
        made = [self.game.kind_of(side[0]) for side in (self.left, self.right or self.left)]
        return Ground([-90.0 if CLIFF <= x < OTHER else round(1.2 * math.sin(x / 9)) for x in range(W + 2)], lambda x: ((tints[x >= OTHER], 1.0),),
                      made=lambda x: made[x >= OTHER])

    @staticmethod
    def sag(x: float) -> float:
        return 7 * math.sin(math.pi * max(0.0, min(1.0, (x - CLIFF) / (OTHER - CLIFF))))

    def draw(self, p: QPainter, s: float, now: float) -> None:
        self.backdrop(p, px.DEEP, 40, 118)
        self.ground.draw(p, W, 0, FLOOR)
        for name, x in zip(self.signs, (13, 306)):
            if name:
                px.board(p, x, FLOOR + 1, px.cut(name, 60), 26, W)
        sent = [9.0] * len(self.at)
        fly = []
        for x, r, who, at in self.tiles:
            y, tint, u = FLOOR + round(self.sag(x)) + r * SIDE, self.at[who][1].tint, (s - at) / self.FLIGHT + 1
            if u > 0:
                sent[who] = min(sent[who], s - at + self.FLIGHT)
            if u >= 1:
                px.note(p, x, y + 2 * math.exp(-(s - at) * 14), tint, math.exp(-(s - at) * 9))
            elif u > 0:
                x0, y0 = self.at[who][0], FLOOR - 19
                fly.append((mix(x0, x, u), mix(y0, y, u) - (20 + abs(x - x0) * 0.16) * 4 * u * (1 - u), tint))
        done = s > 2.45
        glad = [0.0] * len(self.at)
        if done:  # and they go on talking
            for lane, (period, off) in enumerate(((1.7, 0.0), (2.3, 0.9))):
                n, u = divmod((now + off) / period, 1.0)
                a = int(n) * 5 % len(self.left)
                b = len(self.left) + int(n) * 3 % max(1, len(self.right)) if self.right else (a + 1) % len(self.left)
                a, b = (b, a) if (int(n) + lane) % 3 == 0 else (a, b)
                if u < 0.6:
                    v = u / 0.6
                    fly.append((mix(self.at[a][0], self.at[b][0], v) - 3, FLOOR - 19 - 40 * 4 * v * (1 - v), self.at[a][1].tint))
                    sent[a] = min(sent[a], u * period)
                elif u < 0.95:
                    glad[b] = 1.0
        for x, y, tint in fly:
            px.note(p, x, y, tint, 0.2)
        for n, (x, one) in enumerate(self.at):
            up = 5 * abs(math.sin(min(1.0, sent[n] / 0.3) * math.pi)) + (self.restless(now, one) if done else 0) + 9 * self.game.leap(now, 0.05 * n)
            self.face(p, x, FLOOR - 8.4 - up, 8.6, one, now, glad=glad[n], gaze=(1.0 if x < W / 2 else -1.0, -0.3))
        x = min(196.0, 97 + max(0.0, s - 0.78) * 72)
        go = 0.78 < s < 0.78 + 99 / 72
        frame = acted(s, ((-9.0, lambda t: Frame(replace(bitfine.fine(bit.stand(t).pose), turn=26, body=20, look=(2, -2.5)))),
                          (0.78, lambda t: bit.running(t, 0.62)), (0.78 + 99 / 72, lambda t: idle(now, ("look", "wave", "whistle", "stand")))))
        self.game.bit(p, x, FLOOR + round(self.sag(x)) + 0.2, frame, now, still=not go)
        got = sum(at <= s for *_, at in self.tiles) / len(self.tiles)
        if got:
            self.said(p, s, counted((self.story.between or 0) * got), "messages to each other", 0.5, 6)
        if self.story.yours:
            self.said(p, s, counted(self.story.yours), "from you", 1.8, 3, right=True, colour=QUIET)


class Pair(Scene):
    """The two who talked most, throwing a message back and forth, and Bit between them, watching."""
    say, THROW = 1.9, 0.86

    def __init__(self, game: Game) -> None:
        super().__init__(game)
        a, b, self.many = self.story.pair or (0, 0, 0)
        self.two = self.story.cast[a], self.story.cast[b]
        names = [self.named(one) for one in self.two]
        self.label = f"between {names[0]} and {names[1]}" if all(names) else "between just these two"
        if len(px.lines(self.label, 170)) > 3:
            self.label = "between just these two"

    @functools.cached_property
    def ground(self) -> Ground:
        a, b = self.two
        return Ground([22 + 13 * (smooth((34 - abs(x - 74)) / 12) + smooth((34 - abs(x - 246)) / 12)) + 1.2 * math.sin(x / 15) for x in range(W + 2)],
                      lambda x: ((a.tint if x < W / 2 else b.tint, 0.6), (b.tint if x < W / 2 else a.tint, 0.4)),
                      made=lambda x: self.game.kind_of(a if x < W / 2 else b))

    def draw(self, p: QPainter, s: float, now: float) -> None:
        base, ground = 166.0, self.ground
        self.backdrop(p, px.DAWN, 500, 126)
        ground.draw(p, W, 0, base)
        count = self.many * smooth((s - 0.3) / 1.3)
        for side, x in ((0, 14), (1, 278)):  # what each has got so far
            tint = self.two[1 - side].tint
            for n in range(min(30, math.ceil(count / 2))):
                px.note(p, x + n % 5 * SIDE, base - ground.at(x + 14) - 5 - n // 5 * SIDE, tint)
        n, u = divmod(now / self.THROW, 1.0)
        to = int(n) % 2  # who catches this one
        u = smooth(u) * 0.4 + u * 0.6
        spots = [(x, base - ground.at(x) - 16.5) for x in (74, 246)]
        x = mix(spots[1 - to][0], spots[to][0], u)
        for side, one in enumerate(self.two):
            t = now % self.THROW
            hop = 7 * math.sin(math.pi * min(1.0, t / 0.26)) if side != to else 0.0
            lands = max(0.0, 1 - (self.THROW - t) / 0.1) if side == to else 0.0
            self.face(p, spots[side][0], spots[side][1] - hop - 9 * self.game.leap(now, 0.08) + 1.5 * lands, 17, one, now,
                      glad=1.0 if side != to and t < 0.45 else 0.0, gaze=((x - spots[side][0]) / 172, -0.7 * math.sin(math.pi * u)))
        px.note(p, x - 4, spots[0][1] - 21 - 25 * 4 * u * (1 - u), self.two[1 - to].tint, 0.25, 8)
        look = (x - W / 2) / 86
        pose = replace(bitfine.fine(bit.stand(now).pose), turn=30 * look, body=12 * look, look=(2.6 * look, -1.8 * math.sin(math.pi * u)), left=hang(12), right=hang(12),
                       antenna=-9 * look, tilt=3 * look, lids=eyes("happy") if now % 5 > 4.2 else eyes("open"))
        self.game.bit(p, W / 2, base - ground.at(W / 2), Frame(pose), now, still=s > 0.3)
        self.said(p, s, counted(count), self.label, 0.25)


class Gate(Scene):
    """Sessions with a question come to a gate. You answer, it opens, they go on; Bit sits on top and nods."""
    say, ROUND, WALL = 3.2, 2.2, 160.0  # long enough for one whole round, wherever `now` is
    LINE = (-14.0, 22.0, 54.0, 87.0, 120.0, 198.0, 236.0, 272.0, 336.0)  # where they stand, one after the other

    def __init__(self, game: Game) -> None:
        super().__init__(game)
        self.who = list(varied(self.story.cast, 9))

    @functools.cached_property
    def ground(self) -> Ground:
        step = self.game.active[min(2, len(self.game.active) - 1)]
        return Ground([26 + 1.4 * math.sin(x / 19) for x in range(W + 2)], lambda _: step.parts, made=lambda _: self.game.kinds[self.story.steps.index(step)])

    def draw(self, p: QPainter, s: float, now: float) -> None:
        base, ground, wall = 172.0, self.ground, self.WALL
        self.backdrop(p, px.DAY, 120, 130)
        ground.draw(p, W, 0, base)
        n, c = divmod(now, self.ROUND)
        floor = base - ground.at(wall)
        done = smooth((s - self.say + 0.3) / 0.25)  # all answered: it stands open, and they walk through
        yes, open_ = 1.02 < c < 2.1 or done > 0, 26 * max(done, smooth((c - 1.08) / 0.22) - smooth((c - 1.95) / 0.25))
        stone, light, dim = QColor("#59659c"), QColor("#8793c9"), QColor("#3c4678")
        p.fillRect(QRectF(wall - 14, floor - 34, 28, 34), QColor("#1b2346"))  # what is behind it
        door = QRectF(wall - 13, floor - 33 - open_, 26, 34)
        p.fillRect(door, QColor("#a5784a"))
        for i in range(4):
            p.fillRect(QRectF(door.left() + i * 7 + 5, door.top(), 1, 34), QColor("#7d5634"))
        p.fillRect(QRectF(door.left(), door.bottom() - 2, 26, 1), QColor("#c79a63"))
        move = smooth((c - 1.45) / 0.65)
        many = len(self.who)
        for slot in range(len(self.LINE) - 1):
            one = self.who[(slot - int(n)) % many]
            if many < 8 and (slot - int(n)) % 8 >= max(3, many):
                continue
            x = mix(self.LINE[slot], self.LINE[slot + 1], move)
            up = 7 * abs(math.sin(move * math.pi * 2)) if 0 < move < 1 else 0.0
            asks = slot == 4 and c < 1.05 and not done
            y = base - ground.at(x) - 8.6 - up - 9 * self.game.leap(now, 0.04 * slot) - (0 if asks else self.restless(now, one) * 0.6 * (move in (0.0, 1.0)))
            self.face(p, x, y, 8.8, one, now, state="asks" if (slot < 4 and not done) or asks else "working", glad=1.0 if slot == 4 and (1.05 < c < 1.9 or done) else 0.0,
                      legs=1.0 if 0 < move < 1 else 0.0)
            if asks and c > 0.12:
                write(p, x - 4, y - 24 - 8 * back((c - 0.12) / 0.25), "?", 2, GOLD)
        for x in (wall - 25, wall + 13):  # its two posts, before those who go through
            p.fillRect(QRectF(x - 1, floor - 46, 14, 48), QColor(DARK))
            p.fillRect(QRectF(x, floor - 45, 12, 46), stone)
            p.fillRect(QRectF(x, floor - 45, 2, 46), light)
            for i in range(4):
                p.fillRect(QRectF(x + 2, floor - 37 + i * 11, 10, 1), dim)
        p.fillRect(QRectF(wall - 27, floor - 58, 54, 24), QColor(DARK))
        p.fillRect(QRectF(wall - 26, floor - 57, 52, 22), stone)
        p.fillRect(QRectF(wall - 26, floor - 57, 52, 2), light)
        p.fillRect(QRectF(wall - 9, floor - 53, 18, 15), QColor("#141a34"))
        if yes:
            for a, b in ((-5, -46), (-4, -45), (-3, -44), (-2, -43), (-1, -44), (0, -45), (1, -46), (2, -47), (3, -48), (4, -49)):
                p.fillRect(QRectF(wall + a, floor + b, 2, 2), QColor("#7fe0a8"))
        else:
            write(p, wall - 2, floor - 49, "?", 1, GOLD, "")
        sits = bitacts.dangle(moment(now % 600))
        pose = bitfine.fine(sits.pose)
        if 1.0 < c < 1.75:  # glad for them
            pose = replace(pose, lids=eyes("happy"), head_y=pose.head_y + 2.2 * abs(math.sin((c - 1.0) / 0.75 * math.tau)), look=(0.0, 1.5))
        else:
            pose = replace(pose, look=(-2.4, 2.4) if c < 1.0 else (2.4, 2.0), turn=-12 if c < 1.0 else 12)
        self.game.bit(p, wall, floor - 57, Frame(pose), now, k=2.2, shadow=False)
        a = smooth((c - 0.45) / 0.5) * (1 - smooth((c - 1.5) / 0.5)) * (1 - done)
        px.pointer(p, mix(214, wall + 5, a), mix(66, floor - 44, a), 0.98 < c < 1.14 and not done)
        many_ = self.story.questions or 0
        self.said(p, s, counted(max(1, many_ * smooth((s - 0.3) / 2.4))), "question you answered" if many_ == 1 else "questions you answered", 0.3, room=150, beside=True)


class Rescue(Scene):
    """The computer restarts, the ground goes from under them. Bit fetches them and leads them out in its figure eight."""
    def __init__(self, game: Game) -> None:
        super().__init__(game)
        story = self.story
        mine = varied(tuple(f for f in story.cast if f.back) or story.cast, 6)
        self.who = mine[:max(1, min(6, story.back))]
        n = len(self.who)
        self.dark = story.restart
        self.a, self.b = 150, 150 + n * 19 + 12
        self.edge, self.mid = self.b + 24.0, (self.a + self.b) / 2
        self.lie = [self.b - 14 - 19.0 * i for i in range(n)]
        step = game.step_at(story.back_at)
        self.step = step if step is not None else story.best
        self.t0 = 1.15 if self.dark else 0.0  # the lights go out
        self.off = 3.55 if self.dark else 1.95
        o, rim = self.off, self.tall(self.b + 8)
        self.rim = rim
        self.picks = [o + 0.84 + 0.15 * i for i in range(n)]
        end = self.picks[-1]
        self.spots = [(o, self.edge, self.tall(self.edge)), (o + 0.22, self.edge - 6, rim + 20), (o + 0.5, self.b + 4, rim + 8),
                      (o + 0.82, self.lie[0] + 2, -16.0)]
        self.spots += [(t + 0.02, x - 1, -18.0 + (2 if i % 2 else 0)) for i, (t, x) in enumerate(zip(self.picks[1:], self.lie[1:], strict=True))]
        self.spots += [(end + 0.22, self.a + 13.0, -4.0), (end + 0.5, self.a + 9.0, rim * 0.5), (end + 0.78, self.a - 8.0, rim + 24),
                       (end + 1.05, self.a + 6.0, rim + 78), (end + 1.5, self.mid, rim + 62)]
        self.join = end + 0.75
        self.say = self.join + 1.35 + max(0.9, LAG * n)  # till the last of them is in the eight too

    def tall(self, x: float) -> float:
        a, b = self.a, self.b
        if x < a:
            return 34 + 36 * smooth(x / 95)
        if x < b + 60:
            return 70 - 24 * smooth((x - a) / (b + 40 - a))
        return 46 + 50 * smooth((x - b - 60) / 130)

    @functools.cached_property
    def grounds(self) -> tuple[Ground, Ground]:
        tall = [self.tall(x) for x in range(W + 260)]
        parts, kind = self.story.steps[self.step].parts, self.game.kinds[self.step]
        return Ground(tall, lambda _: parts, made=lambda _: kind), Ground(tall, lambda _: parts, hole=(self.a, self.b, -26.0), made=lambda _: kind)

    def eight(self, t: float) -> Spot:
        a = t * 2.35
        return self.mid + 72 * math.sin(a), self.rim + 58 - 25 * math.sin(2 * a)

    def flown(self, s: float, now: float) -> Spot:
        """Bit's feet in the air: on its way, then round and round."""
        x, y = way(self.spots, min(s, self.spots[-1][0]))
        u = smooth((s - self.join) / 1.3)
        ex, ey = self.eight(now) if u else (0.0, 0.0)
        return mix(x, ex, u), mix(y, ey, u)

    def ago(self, s: float, now: float, off: float) -> tuple[float, float]:
        """The two clocks, so long ago: the film's stands while it waits for you."""
        return (s if s >= self.say else s - off), now - off

    def draw(self, p: QPainter, s: float, now: float) -> None:
        whole, holed = self.grounds
        t0, off = self.t0, self.off
        gone = s - t0 if self.dark else 9.0
        start = self.edge - 26 - RUN * t0 if self.dark else self.edge - 40
        if self.dark:
            x = start + RUN * s if s < t0 else mix(self.edge - 26, self.edge, 1 - (1 - min(1.0, gone / 0.3)) ** 2)
        else:
            x = mix(self.edge + 90, self.edge, smooth(s / 0.8))
        centre = self.mid - W / 2 + 6
        left, base = key(((0.0, centre, 150.0), (t0 + 0.2, centre, 150.0), (t0 + 0.6, centre, 144.0), (off + 1.2, centre, 143.0),
                          (self.join + 0.1, centre, 141.0 + self.rim)), s)
        left = max(0.0, left)
        self.backdrop(p, px.DEEP, 640, 96 + (base - 144) * 0.3)
        (holed if gone > 0.06 else whole).draw(p, W, left, base)
        sign = self.b + 74
        px.board(p, sign - left, base - self.tall(sign) + 1, self.story.steps[self.step].short)
        if self.dark and 0 < gone < 1.2:
            self.fall(p, gone, left, base)
        light = t0 + 1.35  # when it comes on again
        if self.dark and 0 < gone and s < light + 0.5:
            self.night(p, min(1.0, gone / 0.12), (s - light) / 0.45)
        flies = s >= off
        if flies:
            self.trail(p, lambda ago: self.seen(*self.ago(s, now, ago), left, base) if self.ago(s, now, ago)[0] >= off else None, BIT)
        glide = [self.follower(i, s, now, x) for i in range(len(self.who))]
        for i in reversed(range(len(self.who))):
            fx, fy, turn, shut, glad = glide[i]
            self.face(p, fx - left, base - fy, 8.6, self.who[i], now, turn=turn, shut=shut, glad=glad, legs=1.0 if self.dark and s < self.t0 else None if turn else 0.25)
        if flies:
            x, y = self.flown(s, now)

            def where(ago: float) -> Spot:
                return self.flown(*self.ago(s, now, ago))
            frame = bit.between(bit.crouching(1.0, -1), self.flight(where, now, BIT, s > self.picks[0]), (s - off) / 0.15)
            self.game.bit(p, x - left, base - y, frame, now, jet=1.12, air=True)
        else:
            frame = acted(s, (*(((-9.0, lambda t: bit.running(t)), (t0, lambda t: self.startled(t - t0)))
                               if self.dark else ((-9.0, lambda t: bit.running(t, min(1.0, (0.8 - t) * 3), -1)),)),
                              (light if self.dark else 0.8, lambda t: self.worried(t)),
                              (off - 0.28, lambda t: bit.crouching((t - off + 0.28) / 0.28, -1))), 0.16)
            self.game.bit(p, x - left, base - self.tall(x), frame, now, jet=0.9 if s > off - 0.2 else 0.0)
        self.words(p, s, gone, light)

    def seen(self, s: float, now: float, left: float, base: float) -> Spot:
        x, y = self.flown(s, now)
        return x - left, base - y

    def follower(self, i: int, s: float, now: float, bx: float) -> tuple[float, float, float, bool, float]:
        """x, how high, turned, shut, glad"""
        low, tip = -17.6, (14, -10, 18, -16, 9, -13)[i]
        if self.dark and s < self.t0:
            x = bx - 26 - 19 * i
            return x, self.tall(x) + 8.6 + self.hopping(s, i), 0.0, False, 0.0
        if s < self.picks[i]:
            if not self.dark:
                return self.lie[i], low, tip, True, 0.0
            t = max(0.0, s - self.t0 - 0.08 - 0.05 * i)
            x0 = self.edge - 26 - 26 - 19 * i
            y0 = self.tall(x0) + 10
            down = min(1.0, t * math.sqrt(330 / (2 * (y0 - low))))
            after = t - math.sqrt(2 * (y0 - low) / 330)
            y = y0 - (y0 - low) * down ** 2 + (9 * abs(math.sin(after * 9)) * math.exp(-after * 6) if after > 0 else 0)
            return mix(x0, self.lie[i], down), y, (tip - 360) * down, True, 0.0
        lag = LAG * (i + 1)
        u = smooth((s - self.picks[i]) / 0.34)
        x, y = self.flown(*self.ago(s, now, lag))
        x, y = mix(self.lie[i], x, u), mix(low, y + 13, u)
        return x, y + 9 * math.sin(math.pi * u), tip * (1 - u), False, 1.0 if s < self.picks[i] + 1.0 or s > self.join else 0.0

    def startled(self, t: float) -> Frame:
        pose = bitfine.Fine(turn=-8 if t > 0.5 else 20, lids=eyes("wide"), left=hang(26), right=hang(26), beacon=1.0, chest=1.0, head_y=0.8,
                            look=(-3.0, 1.6) if t > 0.6 else (0.0, 0.0))
        return Frame(pose, [bitfine.Mark("bang", 88, 2, size=1.1, alpha=1.0)] if t < 0.45 else [])

    def worried(self, t: float) -> Frame:
        made = bitacts.worried(moment(t))
        return Frame(replace(bitfine.fine(made.pose), turn=-34, body=-28, lean=-7, look=(-3, 4), tilt=-6), made.effects)

    def fall(self, p: QPainter, t: float, left: float, base: float) -> None:
        tints = [tint for tint, _ in self.story.steps[self.step].parts] or ["#7d86a8"]
        for n in range(24):
            v = (n * 977 + 13) * 2654435761 % 2 ** 32
            s = t - v % 100 / 380
            x = self.a + 1 + v // 100 % max(1, self.b - self.a - 9)
            y = self.tall(x) - v // 9000 % 56 - 165 * s * s
            if s > 0 and y > -26:
                side = 5 + v % 4
                px.square(p, x - left, base - y, side + 2, DARK)
                px.square(p, x - left + 1, base - y + 1, side, px.mix(tints[v % len(tints)], "#ffffff", 0.1))

    def night(self, p: QPainter, dark: float, gone: float) -> None:
        """Everything is off; the light comes back a square at a time."""
        tone = QColor(9, 11, 24, round(206 * dark))
        if gone <= 0:
            p.fillRect(0, 0, W, H, tone)
            return
        for j in range(18):
            for i in range(32):
                if (i * 7919 + j * 104729) % 97 / 97 * 0.55 + 0.45 * (1 - i / 32) >= gone * 1.05:
                    p.fillRect(i * 10, j * 10, 10, 10, tone)

    def words(self, p: QPainter, s: float, gone: float, light: float) -> None:
        if self.dark and gone > 0.3 and s < light:
            words = "The computer restarts"
            write(p, (W - px.wide(words, 2)) / 2, 20, words, 2, "#cfd8ff")
            for n in range(8):
                a, lit = n / 8 * math.tau, (s * 1.6 - n / 8) % 1
                p.fillRect(round(W / 2 + 9 * math.sin(a)) - 1, 52 - round(9 * math.cos(a)) - 1, 3, 3, px.mix("#141a34", "#cfd8ff", 1 - lit))
        many, last = self.story.back, self.picks[-1]
        got = sum(s >= at for at in self.picks)
        if got and s < last + 0.95:
            n = str(round(many * got / len(self.picks)))
            size = 7 if s - self.picks[got - 1] < 0.07 else 6
            write(p, (W - px.wide(n, size)) / 2, 22 - (size - 6) * 3, n, size)
        elif s >= last + 0.95:
            y = 9 - 40 * (1 - back((s - last - 0.95) / 0.35))
            words = f"{counted(many)} session{'' if many == 1 else 's'} brought back"
            write(p, (W - px.wide(words, 2)) / 2, y, words, 2)


class Longest(Scene):
    """The one that was at work the longest, walking on with its rucksack while the sky changes over it."""
    say = 2.9

    def __init__(self, game: Game) -> None:
        super().__init__(game)
        self.who = self.story.cast[self.story.longest_by or 0]
        self.days = max(0.32 + 0.3 * min(1.0, self.story.longest / 10_800), self.story.longest / 86_400 + 0.25)

    @functools.cached_property
    def ground(self) -> Ground:
        step, kind = self.story.steps[max(range(len(self.who.steps)), key=self.who.steps.__getitem__, default=0)], self.game.kind_of(self.who)
        tall = [30 + 7 * math.sin(x / 640 * math.tau * 3) + 3 * math.sin(x / 640 * math.tau * 8) for x in range(640)]
        return Ground(tall, lambda _: step.parts or ((self.who.tint, 1.0),), made=lambda _: kind,
                      things=[(x, grounds.GROWS[kind][n % 2]) for n, x in enumerate((60, 215, 330, 505))])

    def tones(self, day: float) -> px.Tones:
        turns = ((0.0, px.DAY), (0.28, px.DAY), (0.42, px.EVENING), (0.56, px.NIGHT), (0.84, px.NIGHT), (0.93, px.DAWN), (1.0, px.DAY))
        for (a, one), (b, two) in pairwise(turns):
            if day % 1 < b:
                return px.toward(one, two, smooth((day % 1 - a) / (b - a)))
        return px.DAY

    def draw(self, p: QPainter, s: float, now: float) -> None:
        gone = 1 - (1 - min(1.0, s / (self.say - 0.2))) ** 1.6
        day, base, left = 0.05 + self.days * gone, 168.0, now * 34 % 640
        tones = self.tones(day)
        p.drawImage(QPointF(0, 0), px.sky(tones, W, H))
        for lamp, off in ((px.sun, 0.22), (px.moon, 0.72)):
            u = (day - off + 0.5) % 1 - 0.5
            if abs(u) < 0.27:
                x, y = 236 + 260 * u, 48 + 1100 * u * u
                px.sun(p, x, y, 15, abs(u) > 0.13) if lamp is px.sun else px.moon(p, x, y, 11)
        px.hills(p, W, tones, now * 34 % (640 * 100), 124)
        self.ground.draw(p, W, left, base)
        if left > 640 - W - 2:
            self.ground.draw(p, W, left - 640, base)

        def floor(x: float) -> float:
            return base - self.ground.at((x + left) % 640)
        x = 186.0
        step = now * 1.9
        y = floor(x) - 13.6 - 1.4 * abs(math.sin(step * math.pi)) - 9 * self.game.leap(now, 0.1)
        for a, b, w, h, tone in ((-21, -9, 12, 16, "#8a5a3c"), (-21, -9, 12, 5, "#a87049"), (-19, 0, 8, 5, "#6f452c"), (-22, -13, 14, 5, "#4f8a8b"), (-22, -13, 14, 1, "#7fb8b4")):
            p.fillRect(QRectF(round((x + a - 3) * 4) / 4, round((y + b - 4) * 4) / 4, w, h), QColor(tone))
        self.face(p, x, y, 13.6, self.who, now, turn=4 * math.sin(step * math.pi), legs=0.9)
        bx = 124.0
        self.game.bit(p, bx, floor(bx), bit.running(now * 0.62, 0.42), now, still=True)
        name = self.named(self.who) or "One of them"
        long = "went on and on" if self.story.longest >= 7200 else "kept at it"
        self.said(p, s, clock(self.story.longest * max(0.02, gone)), f"{name}|{long}", 0.25, room=196, more="almost without a pause")


class Top(Scene):
    """Up the hill of the day most of them worked at once; all of them hop at the same moment."""
    out = 0.0
    LAST = 2.0  # seconds up

    def __init__(self, game: Game) -> None:
        super().__init__(game)
        story, step = self.story, game.step_at(self.story.at_once_at)
        self.together = story.at_once > 1 and step is not None and story.steps[step].tokens > 0
        self.step = step if self.together and step is not None else story.best
        here = [n for n, f in enumerate(story.cast) if self.step < len(f.steps) and f.steps[self.step]]
        here.sort(key=lambda n: -story.cast[n].steps[self.step])
        rest = [n for n in range(len(story.cast)) if n not in here]
        back_ = [n for n in here if story.cast[n].back]  # the ones just brought back come along
        mixed = [one for some in (back_, [n for n in here if n not in back_], rest) for one in self.mixed(some)]
        self.who = mixed[:max(1, min(24, story.at_once if self.together else min(4, len(here) or 1)))]
        self.r, self.across, self.gap, self.row = (8.8, 6, 18.6, 12.0) if len(self.who) <= 12 else (6.6, 10, 14.2, 9.0)
        self.top = game.world_x(self.step, 0.655)
        shore = self.step == 0 or not story.steps[self.step - 1].tokens
        self.from_ = max(self.top - 210, game.world_x(self.step, 0.15)) if game.sea is not None and shore else self.top - 210
        self.say = self.LAST + 1.5

    def mixed(self, some: list[int]) -> list[int]:
        """These of the cast, a colour after another."""
        which = {id(self.story.cast[n]): n for n in some}
        return [which[id(one)] for one in varied(tuple(self.story.cast[n] for n in some), len(some))]

    def place(self, n: int) -> tuple[float, float]:
        """Where the nth of them stands beside Bit at the end."""
        a, row = n % self.across, n // self.across
        return self.top - 27 - self.gap * a - self.gap / 3 * (row % 2), row * self.row

    def view(self, s: float) -> tuple[float, float]:
        """The left edge of the picture in the world, and the row of the world's zero."""
        u = smooth(s / (self.LAST - 0.1))
        x = self.bit_x(min(s, self.LAST))
        world = self.game.world
        return mix(x - 140, self.top - 182, u), mix(126 + world.at(self.from_ + self.game.MARGIN), 137 + world.at(self.top + self.game.MARGIN), u)

    def bit_x(self, s: float) -> float:
        u = max(0.0, min(1.0, s / self.LAST))
        return mix(self.from_, self.top, u - 0.10 * math.sin(math.tau * u) * (1 if u > 0.5 else 0.25))

    def light(self) -> tuple[px.Tones, str]:
        hour = self.story.at_once_at.hour if self.together and self.story.at_once_at else 18
        if 16 <= hour < 21:
            return px.EVENING, "low"
        return (px.DAY, "high") if 9 <= hour < 16 else (px.DAWN, "low") if 5 <= hour < 9 else (px.NIGHT, "moon")

    def back(self, p: QPainter, s: float, left: float, base: float) -> None:
        tones, lamp = self.light()
        self.backdrop(p, px.toward(px.DEEP, tones, smooth((s - 0.3) / 1.2)), left, 126)
        up = 78 * smooth((s - 0.7) / 1.2)
        if lamp == "moon":
            px.moon(p, 246, 128 - up, 13)
        elif up:
            px.sun(p, 246, 150 - up, 26 if lamp == "low" else 15, lamp == "low")
            if lamp == "low":
                px.hills(p, W, tones, left, 126) if up < 40 else None

    def draw(self, p: QPainter, s: float, now: float) -> None:
        game, (left, base) = self.game, self.view(s)
        self.back(p, s, left, base)
        game.draw_world(p, left, base, now)
        x = self.bit_x(s)
        there = s >= self.LAST
        beat = now * 1.35 % 1
        for n in reversed(range(len(self.who))):
            fx, fy, glad = self.stands(n, s, now)
            self.face(p, fx - left, base - fy, self.r, self.story.cast[self.who[n]], now, glad=glad, legs=1.0 - glad)
            if there and beat < 0.7 and s > self.LAST + 0.4 and n < self.across:
                px.burst(p, beat / 1.35, self.place(n)[0] - left, base - game.floor(self.place(n)[0]) - 2, self.story.cast[self.who[n]].tint, n + int(now * 1.35) % 50 * 9, 6)
        frame = acted(s, ((-9.0, lambda t: bit.running(t, min(1.0, max(0.0, (self.LAST - t) * 4)))),
                          (self.LAST, lambda t: idle(now, ("cheer", "wave", "stand") if self.together else ("wave", "look", "cheer")))))
        u = game.over(x)
        if u > 0:
            frame = bit.between(frame, bit.leaping(1 - 2 * u), min(1.0, u / 0.12, (1 - u) / 0.12))
        game.bit(p, x - left, base - game.road_over(x), frame, now, still=there)
        self.words(p, s, 0.0)

    def stands(self, n: int, s: float, now: float) -> tuple[float, float, float]:
        """x, how high, glad"""
        x, up = self.place(n)
        run = self.bit_x(s) - (self.top - x)
        high = self.game.road_over(run)
        there = smooth((s - self.LAST) / 0.3)
        hop = self.hopping(s, n) * (1 - there)
        u = now * 1.35 % 1 / 0.62
        hop += (15 if len(self.who) <= self.across else 11) * 4 * u * (1 - u) * there if u < 1 else 0.0
        return run, high + self.r + up + hop + 7 * self.game.leap(now, 0.05), there

    def words(self, p: QPainter, s: float, gone: float) -> None:
        story, step = self.story, self.story.steps[self.step]
        if self.together and story.at_once_at is not None:
            at = story.at_once_at
            day = DAYS[at.weekday()] if story.period == WEEK else f"{DAYS[at.weekday()]}, {at.day} {MONTHS[at.month - 1]}"
            many = NUMBERS[story.at_once] if story.at_once < len(NUMBERS) else str(story.at_once)
            self.said(p, s, f"{at.hour:02d}:{at.minute:02d}", f"{day}.|{many} at once.", 1.5, gone=gone, room=196)
        else:
            name = day_of(step)
            self.said(p, s, short(step.tokens), f"tokens. {name[0].upper() + name[1:]}, your best {'day' if step.first == step.last else 'one'}.", 1.5, gone=gone, room=196)


class Layout:
    """Where everything is in the last picture, in its own squares."""

    def __init__(self, game: Game, w: int, h: int) -> None:
        story = game.story
        self.w, self.h, self.flat = w, h, w > h
        self.across = w / (len(story.steps) * game.D)
        self.up, self.base, self.k, self.r = (0.70, 150.0, 2.1, 7.0) if self.flat else (0.86, 312.0, 3.3, 10.6)
        self.small = 5.6 if self.flat else 7.6
        wide, high, y = (74, 20, 83.0) if self.flat else (78, 25, 186.0)

        def hills(x: float) -> float:
            return max(game.floor(v / self.across) for v in range(round(max(0, x - wide)), round(min(w - 1, x + wide)), 6))
        room = [float(x) for x in range(wide + 23, w - wide - 22, 21)] or [w / 2 - 2]
        self.why = px.lines(story.why, w - 92 if self.flat else w - 26)[:2 if self.flat else 3]
        if self.flat and len(self.why) > 1:  # they fly under its second line
            y, high = y + 5, high - 3
        self.eight = (min(room, key=lambda x: (round(hills(x) / 8), abs(x - w * 0.3))), y, wide, high)
        size = 3 if self.flat else 4
        title = px.plain(story.title)
        self.title = [title] if self.flat else title.split()
        while max(px.wide(line, size) for line in self.title) > w - 22 and size > 1:
            size -= 1
        self.size = size

    def at(self, t: float) -> Spot:
        a = t * 1.5
        x, y, wide, high = self.eight
        return x + wide * math.sin(a), y - high * math.sin(2 * a)


class End(Scene):
    """The picture goes back: it was the week all along. Its name falls into place, the score counts up."""
    say, joins = 4.1, True
    ZOOM = 1.45
    POSE = 5.0  # the moment that is shared: Bit high up, ahead of them all

    def __init__(self, game: Game, top: Top) -> None:
        super().__init__(game)
        self.top = top
        cast = self.story.cast
        flock = [n for n in top.who if cast[n].back or not any(f.back for f in cast)] or top.who
        crew = self.story.crews[0].faces if self.story.crews and self.story.crews[0].faces else ()
        self.flock = (flock + [n for n in crew if n not in flock])[:4] if crew else flock[:4]
        self.wide = Layout(game, W, H)
        self.homes: dict[int, list[tuple[int, float]]] = {}

    def home(self, z: Layout) -> list[tuple[int, float]]:
        """Who stands where in the world, on the hill of its best day: as many as there is room for."""
        if z.w not in self.homes:
            step, gap = self.game.D * z.across, 2.24 * z.small  # both in squares of the picture
            room, full = max(1, int(step * 0.62 / gap) + (step > 26)), {}
            for n, one in enumerate(self.story.cast):
                if n not in self.flock and one.tokens:
                    for k in sorted(range(len(one.steps)), key=lambda k: -one.steps[k]):
                        if one.steps[k] and len(full.setdefault(k, [])) < room:
                            full[k].append(n)
                            break
            self.homes[z.w] = [(n, self.game.world_x(k, 0.54) + (i - (len(who) - 1) / 2) * gap / z.across) for k, who in full.items() for i, n in enumerate(who)]
        return self.homes[z.w]

    def draw(self, p: QPainter, s: float, now: float) -> None:
        self.scene(p, s, now, self.wide)

    def scene(self, p: QPainter, s: float, now: float, z: Layout) -> None:
        game, top, u = self.game, self.top, smooth((s - 0.1) / self.ZOOM)
        left0, base0 = top.view(99.0)
        across, up = math.exp(math.log(z.across) * u), mix(1.0, z.up, u)
        left = top.top - ((top.top - left0) + (top.top * z.across - (top.top - left0)) * u) / across
        base = mix(base0, z.base, u)
        tones, lamp = top.light()
        tones = px.toward(tones, px.LATE, u)
        p.drawImage(QPointF(0, 0), px.sky(tones, z.w, z.h))
        if u < 1 and z.flat and lamp != "moon":
            px.sun(p, 246, 72 + 100 * u, 26 if lamp == "low" else 15, lamp == "low")
        px.hills(p, z.w, tones, mix(left0, 260, u), mix(126.0, z.base - 24, u))
        if u >= 1:
            p.drawImage(QPointF(0, 0), game.charted(z))
        else:
            game.world.chart(p, z.w, z.h, left + game.MARGIN, base, across, up) if across < 0.85 else None
        if u < 1 and across > 0.55:
            p.save()
            p.setOpacity(min(1.0, (across - 0.55) / 0.3))
            p.translate(-left * across, base)
            p.scale(across, up)
            p.drawImage(QPointF(-game.MARGIN, -px.OVER), game.world.image)
            p.restore()
        game.world.water(p, z.w, z.h, left, base, now, across, up)

        def seen(x: float) -> Spot:
            return (x - left) * across, base - game.floor(x) * up
        for i, (n, x) in enumerate(self.home(z)):
            v = (s - 1.35 - 0.05 * i) / 0.35
            if v > 0:
                fx, fy = seen(x)
                r = z.small * back(v)
                one = self.story.cast[n]
                self.face(p, fx, fy - r * 0.95 - self.restless(now, one) * 0.7 - 5 * game.leap(now, 0.1 + 0.03 * i), r, one, now, glad=1.0 if i % 3 == 0 else 0.0, grows=v < 1)
        for n, who in enumerate(top.who):  # who was on the hill and does not fly along goes home
            if who not in self.flock and s < 0.45:
                x, y, _ = top.stands(n, 99.0, now)
                self.face(p, (x - left) * across, base - y * up, top.r * (1 - s / 0.45), self.story.cast[who], now, glad=1.0, grows=True)

        def where(ago: float, n: int = 0) -> Spot:
            """The middle of Bit (0), or of the nth behind it, so long ago."""
            t, back_ = max(0.0, s - ago) if s < self.say else s, now - ago - n * 0.29 - (0.08 if n else 0)
            v = smooth((t - 0.02 * n) / 1.5)
            if n:
                k = self.flock[n - 1]
                x, y, _ = top.stands(top.who.index(k), 99.0, now) if k in top.who else (top.top - 27 - 18.6 * n, game.floor(top.top) + 8.8, 0)
            else:
                x, y = top.top, game.floor(top.top) + 13
            x, y = x - left0, base0 - y
            gx, gy = z.at(back_)
            return mix(x, gx, v), mix(y, gy, v) - 30 * math.sin(math.pi * v)
        k = mix(BIT, z.k, u)
        feet = 5.0 * k
        if s > 0.12 or u >= 1:
            self.trail(p, lambda ago: where(ago) if s - ago > 0.12 or s >= self.say else None, k, feet)
        for n in range(len(self.flock), 0, -1):
            x, y = where(0.0, n)
            self.face(p, x, y, mix(top.r, z.r, u), self.story.cast[self.flock[n - 1]], now, glad=1.0, grows=0 < u < 1, legs=0.25)
        x, y = where(0.0)
        ready = idle(now, ("cheer", "wave", "stand") if top.together else ("wave", "look", "cheer"))
        frame = bit.between(ready, self.flight(where, now, k), smooth(s / 0.25))
        game.bit(p, x, y + feet, frame, now, k=k, jet=1.12 if s > 0.05 else 0.0, air=True, still=True)
        if s < 0.5:
            top.words(p, 99.0, smooth(s / 0.4))
        self.score(p, s - 1.0, now, z)

    def score(self, p: QPainter, s: float, now: float, z: Layout) -> None:
        story, w, h = self.story, z.w, z.h
        many = len(story.steps)
        for i, step in enumerate(story.steps):
            since = s - 0.5 - 0.05 * i
            if since > 0:
                middle = 0.54
                if self.game.world.hole and self.game.hole_step == i:
                    middle = 0.42 if self.game.hole_late else 0.62
                write(p, (i + middle) * w / many - px.wide(step.short) / 2, z.base - 10 + 8 * (1 - back(since / 0.3)), step.short)
        high = round((25 if z.flat else 66) * (back((s - 0.35) / 0.4) if s > 0.35 else 0))
        top = h - high
        if high > 0:
            p.fillRect(0, top, w, high, QColor(DARK))
            p.fillRect(0, top, w, 1, QColor(GOLD))
        had = story.tokens * mix(0.6, 1.0, smooth((s - 0.5) / 1.0))
        big, size = short(had), 2 if z.flat else 4
        facts = [(counted(story.sessions), "session" if story.sessions == 1 else "sessions", 1.0), (clock(story.seconds), "at work", 1.2)]
        if high > 0:
            write(p, 10, top + (6 if z.flat else 9), big, size)
            write(p, 10 + px.wide(big, size) + 5, top + (13 if z.flat else 30), "tokens", 1, GOLD)
            x = 134 if z.flat else 12
            for n, (a, b, at) in enumerate(facts):
                if s > at:
                    write(p, x, top + (13 if z.flat else 46), a)
                    write(p, x + px.wide(a) + 4, top + (13 if z.flat else 46), b, 1, "#a9b3e0")
                x = max(x + px.wide(a) + px.wide(b) + 14, 218 if z.flat else 86) if n == 0 else x
        n, y = 0, 11 if z.flat else 24
        if z.flat:
            y += (3 - z.size) * 4
        for line in z.title:
            x = 12
            if s > 2.4:  # all of it is there: one picture instead of twenty
                write(p, x, y, line, z.size)
                y += round(8.5 * z.size)
                continue
            for c in line:
                v = (s - 0.15 - 0.035 * n) / 0.38
                if v > 0:
                    write(p, x, y - 120 * (1 - back(v)), c, z.size)
                x += (len(px.LETTERS[c]) + 1) * z.size
                n += 1
            y += round(8.5 * z.size)
        y = 39 if z.flat else y + 2
        for n, line in enumerate(z.why):
            write(p, 13, y + 11 * n, line, 1, GOLD, clear=smooth((s - 1.0 - 0.1 * n) / 0.25))
        if z.flat:
            write(p, w - 11 - px.wide("tabmancer"), 39, "tabmancer", 1, "#c9b4ea", clear=smooth((s - 1.0) / 0.25))
        else:
            write(p, 13, 10, f"My {story.period} with tabmancer", 1, "#a9b3e0")


# --- the show --------------------------------------------------------------------------------------------------------

class Game:
    D = 300  # squares of the world a step is wide
    MARGIN = 200  # squares of it before the first

    def __init__(self, story: Story) -> None:
        self.story, self.jumped = story, -99.0
        self.kinds = grounds.kinds([step.tokens for step in story.steps])
        self.hidden = False  # Bit is on its way from one scene to the next, and drawn there
        self.seen: tuple[float, float, float, Frame] = (W / 2, 150.0, BIT, bit.stand(0.0))  # its feet, its size and how it holds itself
        self.active = [step for step in story.steps if step.tokens] or list(story.steps[:1])
        self.build()
        top = Top(self)
        self.end = End(self, top)
        scenes: list[Scene] = [Open(self)]
        if story.cast and story.sessions:
            scenes.append(Come(self))
            least = min(self.active, key=lambda step: step.tokens)
            if len(self.active) > 3 and least.tokens < 0.35 * max(step.tokens for step in self.active):
                scenes.append(Quiet(self, story.steps.index(least)))
            if story.between and len(story.cast) > 1:
                scenes.append(Bridge(self))
            if story.pair and story.pair[2] > 1:
                scenes.append(Pair(self))
            if story.questions:
                scenes.append(Gate(self))
            if story.back:
                scenes.append(Rescue(self))
            if story.longest_by is not None and story.longest >= 1800 and len(story.cast) > 1:
                scenes.append(Longest(self))
            scenes += [top, self.end]
        self.scenes = scenes
        self.starts = [0.0]
        for scene in scenes:
            self.starts.append(self.starts[-1] + scene.say + scene.out)
        self.stops = tuple(start + scene.say for start, scene in zip(self.starts, scenes))

    # --- the world

    def build(self) -> None:
        story, steps = self.story, self.story.steps
        best = max(1, max(step.tokens for step in steps))
        dry = all(step.tokens for step in steps)
        low, self.sea = (10.0, None) if dry else (30.0, 15.0)
        self.hills = [low + (102 - low) * step.tokens / best if step.tokens else -14.0 for step in steps]
        hole = self.step_at(story.back_at) if story.back and story.restart else None
        self.hole_step, self.hole_late = hole, False
        gone: tuple[int, int, float] | None = None
        if hole is not None and steps[hole].tokens:
            self.hole_late = bool(steps[hole].first == steps[hole].last and story.back_at and story.back_at.hour >= 15 and self.step_at(story.at_once_at) != hole)
            a = self.MARGIN + round(self.D * (hole + (0.74 if self.hole_late else 0.07)))
            gone = (a, a + round(self.D * 0.19), -26.0)
        last = len(steps) - 1
        things = []
        for k, step in enumerate(steps):
            if step.tokens:
                for n, share in enumerate((0.21, 0.83)):
                    x = self.MARGIN + round(self.D * (k + share))
                    if gone is None or not gone[0] - 9 < x < gone[1] + 9:
                        things.append((x, grounds.GROWS[self.kinds[k]][n]))

        def parts(x: int) -> px.Parts:
            return steps[max(0, min(last, (x - self.MARGIN) // self.D))].parts or self.active[0].parts[-1:]
        self.world = Ground([self.height(x - self.MARGIN) for x in range(self.D * len(steps) + 2 * self.MARGIN)], parts, self.sea, gone,
                            lambda x: self.kinds[max(0, min(last, (x - self.MARGIN) // self.D))], things)

    def height(self, x: float) -> float:
        """How high the world is there: a hill for each step, a dip between two, the sea where nothing was done."""
        hills, last = self.hills, len(self.hills) - 1
        if x < 0 or x >= self.D * len(hills):
            side = hills[0 if x < 0 else last]
            edge = min(side, side * 0.62) if side > 0 else side
            return mix(edge, -14.0, smooth((-x if x < 0 else x - self.D * len(hills)) / 90)) if self.sea is not None else edge
        i = int(x // self.D)
        u, here = x / self.D - i, hills[i]

        def dip(k: int) -> float:
            other = hills[k] if 0 <= k <= last else here * 0.8
            low = min(here, other)
            return low * 0.62 if low > 0 else -14.0
        ripple = 2.0 * math.sin(x / 17) * min(1.0, u * 9, (1 - u) * 9) * (0 if 0.34 < u < 0.74 else 1) if here > 0 else 0.0
        if u < 0.36:
            return mix(dip(i - 1), here, smooth(u / 0.36)) + ripple * min(1.0, (0.36 - u) * 9)
        if u > 0.72:
            return mix(here, dip(i + 1), smooth((u - 0.72) / 0.28)) + ripple * min(1.0, (u - 0.72) * 9)
        return here

    def floor(self, x: float) -> float:
        return self.world.at(x + self.MARGIN)

    def over(self, x: float) -> float:
        """How far over the hole one is that jumps it (0 to 1; -1: it is not there)."""
        a, b, _ = self.world.hole or (0, 0, 0.0)
        u = (x + self.MARGIN - a + 10) / (b - a + 24)
        return u if b and 0 < u < 1 else -1.0

    def road_over(self, x: float) -> float:
        """How high the way is there, the jump over the hole with it."""
        u = self.over(x)
        if u < 0 or self.world.hole is None:
            return max(self.floor(x), -99.0 if self.sea is None else self.sea - 1)
        a, b, _ = self.world.hole
        return mix(self.floor(a - self.MARGIN - 10), self.floor(b - self.MARGIN + 14), u) + 30 * 4 * u * (1 - u)

    def world_x(self, step: int, share: float) -> float:
        return self.D * (step + share)

    def step_at(self, when: object) -> int | None:
        """The step a moment lies in."""
        day = getattr(when, "date", lambda: None)()
        return next((k for k, step in enumerate(self.story.steps) if day is not None and step.first <= day <= step.last), None)

    def draw_world(self, p: QPainter, left: float, base: float, now: float) -> None:
        self.world.draw(p, W, left + self.MARGIN, base)
        self.world.water(p, W, H, left, base, now)
        for k, step in enumerate(self.story.steps):
            x = self.world_x(k, 0.30 if self.hole_step == k and not self.hole_late else 0.09)
            if step.tokens and -40 < x - left < W + 40:
                px.board(p, x - left, base - self.floor(x) + 1, step.short)

    @functools.cached_property
    def charts(self) -> dict[tuple[int, int], QImage]:
        return {}

    def charted(self, z: Layout) -> QImage:
        """The whole week, once for each size of the last picture."""
        if (z.w, z.h) not in self.charts:
            image = px.blank(z.w, z.h)
            p = QPainter(image)
            self.world.chart(p, z.w, z.h, self.MARGIN, z.base, z.across, z.up)
            p.end()
            self.charts[(z.w, z.h)] = image
        return self.charts[(z.w, z.h)]

    def rolling(self, wide: int, each: int = 230, level: Spot = (0.0, 0.0)) -> Ground:
        """A road over low hills in the days' own colours, for what happens before you have seen the week. level: from
        where to where it is flat, for all of them to stand on."""
        steps, best = self.active, max(step.tokens for step in self.active) or 1

        def tall(x: int) -> float:
            u = x % each / each
            up = 24 + (6 + 16 * steps[x // each % len(steps)].tokens / best) * smooth(min(u, 1 - u) / 0.34) + 0.9 * math.sin(x / 14)
            return mix(up, 34, smooth((x - level[0] + 50) / 50) * smooth((level[1] + 50 - x) / 50)) if level[1] else up
        made = [self.kinds[self.story.steps.index(step)] for step in steps]
        things = [(x + round(share * each), grounds.GROWS[made[x // each % len(steps)]][n]) for x in range(0, wide, each)
                  for n, share in enumerate((0.16, 0.86)) if not level[0] - 20 < x + share * each < level[1] + 90]
        return Ground([tall(x) for x in range(wide)], lambda x: steps[x // each % len(steps)].parts, made=lambda x: made[x // each % len(steps)],
                      things=things if level[1] else ((22, grounds.GROWS[made[0]][0]), (238, grounds.GROWS[made[0]][1])))

    @functools.cached_property
    def road(self) -> Ground:
        return self.rolling(W + 40, 300)

    def kind_of(self, who: Face) -> str:
        """The ground of the day this one did most on."""
        return self.kinds[max(range(len(who.steps)), key=who.steps.__getitem__, default=0)]

    # --- Bit, and you

    def key(self, name: str, now: float) -> bool:
        """Space: Bit jumps. The one thing it remembers."""
        if name != "space":
            return False
        if not 0 <= now - self.jumped < bit.JUMP:
            self.jumped = now
        return True

    def ahead(self, scene: int) -> None:
        """While the one before it rests: a scene's ground and heads drawn once, so that its first frame is as quick as the rest."""
        if not 0 < scene < len(self.scenes):
            return
        if scene == 1:
            self.world.image  # noqa: B018 - the largest of them, long before it is seen
        out = QImage(W * UNIT, H * UNIT, QImage.Format.Format_RGB32)
        p = QPainter(out)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.paint(p, self.starts[scene] + 0.1, 0.0)
        if self.scenes[scene] is self.end:
            self.charted(self.end.wide)
        p.end()

    def leap(self, now: float, after: float) -> float:
        """How high (0 to 1) those with Bit are, who jump a moment after it."""
        u = (now - self.jumped - after - 0.1) / 0.42
        return 4 * u * (1 - u) if 0 < u < 1 else 0.0

    def bit(self, p: QPainter, x: float, y: float, frame: Frame, now: float, *, k: float = BIT, jet: float = 0.0, air: bool = False,
            shadow: bool = True, still: bool = False) -> None:
        """Its feet at x, y. still: it stands, so a jump of yours is all it does."""
        self.seen = x, y, k, frame
        if self.hidden:
            return
        u = now - self.jumped
        if 0 <= u < bit.JUMP and (air or still or not jet):
            frame = bit.jumping(frame, u, air)
            if not air:
                for n in range(3):  # a coin over its head, for fun: it counts for nothing
                    px.square(p, x - 2 + 0.5 * n, y - 44 * k / BIT - 16 * smooth(u / 0.4) - 1, 4 - n, ("#a87a1f", GOLD, "#fff6d8")[n]) if 0.24 < u else None
        bit.draw(p, x, y, frame, k, 1 / UNIT, jet, now, shadow and not air)

    # --- the pictures

    def paint(self, p: QPainter, at: float, now: float) -> None:
        i = max(0, min(len(self.scenes) - 1, sum(at >= start for start in self.starts[:-1]) - 1))
        scene, s = self.scenes[i], at - self.starts[i]
        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.setClipRect(QRectF(0, 0, W * UNIT, H * UNIT))
        p.scale(UNIT, UNIT)
        u = (s - scene.say - scene.out + CHANGE) / CHANGE
        if u > 0 and i + 1 < len(self.scenes) and not self.scenes[i + 1].joins:
            self.go_on(p, scene, self.scenes[i + 1], s, u, now)
        else:
            scene.draw(p, s, now)
        p.restore()

    def go_on(self, p: QPainter, old: Scene, new: Scene, s: float, u: float, now: float) -> None:
        """From one scene to the next with the light on: the picture runs on to the right, and Bit runs with it and
        jumps over the seam. There is one Bit: it is where the old one was, and comes to where the new one begins."""
        size = abs(p.deviceTransform().m11()) or 1.0
        gone = round(W * size * smooth(u)) / size  # whole pixels of the screen, else a line shows between the two
        self.hidden = True
        try:
            for scene, at, x in ((old, s, -gone), (new, 0.0, W - gone)):
                p.save()
                p.translate(x, 0)
                p.setClipRect(QRectF(0, 0, W, H), Qt.ClipOperation.IntersectClip)
                scene.draw(p, at, now)
                p.restore()
                if scene is old:
                    x0, y0, k0, was = self.seen
        finally:
            self.hidden = False
        x1, y1, k1, then = self.seen
        frame = bit.between(was, bit.leaping(1 - 2 * u), u / 0.25) if u < 0.75 else bit.between(bit.leaping(1 - 2 * u), then, (u - 0.75) / 0.25)
        self.bit(p, mix(x0, x1, smooth(u)), mix(y0, y1, u) - 30 * 4 * u * (1 - u), frame, now, k=mix(k0, k1, u), air=True)

    def shared(self, p: QPainter, w: int, h: int) -> None:
        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.scale(5, 5)
        p.setClipRect(QRectF(0, 0, w, h))
        self.end.scene(p, 99.0, self.end.POSE, Layout(self, w, h))
        p.restore()

    def post(self, p: QPainter) -> None:
        self.shared(p, 320, 180)

    def tall(self, p: QPainter) -> None:
        self.shared(p, 216, 384)
