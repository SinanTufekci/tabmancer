"""The sky: a week as one unbroken shot through Space. The sky is empty at first; every star in it is something a session
did, and when the camera goes back at the end, what the week has drawn is a round star map on paper. That map is the
picture to share, and no two weeks have the same one.

A session stands at the time of the period it worked in: the map is a clock, its first day from the top to the right.
Where each of them is, how large, and the camera's way are worked out once from the story (World, Sky). A scene is there
only if what it tells happened."""

from __future__ import annotations

import functools
import math
import random
from bisect import bisect_right
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QTransform,
)

from ... import tokens
from ...wrapstory import DAYS, MONTHS, WEEK, Face, Step, Story, dates, varied
from .. import faces, look, pixelflow
from ..paint import clamp, mixed, tinted
from ..teamgraph import SMALL as SLIM
from . import POST, STAGE, TALL, gamebit

SKY, PAPER, INK, SOFT, WHITE = "#11152e", "#f4ecdd", "#1c1f35", "#6c6a72", "#ffffff"
R = 620.0  # the map's radius, in the world's units
SMALL = 17  # pixels of the screen: a face of that size keeps its eyes as they are, but for a blink
STARS = 1250  # at most: more things done than that share one
MAIL = 1.9  # seconds from one of your messages to the next, on each of two ways
TALK = 1.7  # and from one message between two to the next, on each way
TONES = ("#11152e", "#1a1538", "#0f1f36", "#1d1634", "#0d2230", "#151a3d", "#20142f")  # the sky's own colour, a day after another
DAWN = ((492, "#191a3c"), (540, "#241e49"), (588, "#352654"), (636, "#4c2d5d"), (672, "#6f385f"), (696, "#a04f5e"))  # from where on
VEIL = 15.5  # a square of the veils of colour, in the world's units
QUARTER = math.pi / 2
FLY, POP = 0.75, 0.42  # seconds a star flies out of its face; a face comes up
W, H = STAGE
LEFT, LOW = 72, 640  # where the words stand
BODY = replace(SLIM, part=0.9)  # how a message goes: as in the small team picture, but fuller
YOURS = 532, 214  # and where your messages set off: at your number
CELL = 34.0  # a square of a large number
LONGEST = "one session, without a long pause"
WHOLE = QRectF(0, 0, W, H)
ROOM = QRectF(505, 74, 715, 500)  # where a scene's faces are looked at: beside its words
Point = tuple[float, float]


def smooth(u: float) -> float:
    u = clamp(u)
    return u * u * (3 - 2 * u)


def out(u: float) -> float:
    return 1 - (1 - clamp(u)) ** 3


def back(u: float) -> float:
    """0 to 1 and a little past it."""
    u = clamp(u) - 1
    return 1 + 2.4 * u ** 3 + 1.4 * u ** 2


def mix(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def polar(turn: float, r: float) -> Point:
    """A place on the map: turn 0 to 1 from the top, clockwise."""
    return r * math.sin(turn * math.tau), -r * math.cos(turn * math.tau)


# --- where everything is --------------------------------------------------------------------------------------


@dataclass(eq=False)
class One:
    """A session in the sky."""

    who: Face
    index: int
    r: float
    turn: float  # the time it stands at, 0 to 1 of the period
    x: float = 0.0
    y: float = 0.0
    born: float = 0.0  # when in the film it comes up
    dark: float = math.inf  # when it goes dark, and when it is woken
    woken: float = math.inf


@dataclass
class Star:
    x: float
    y: float
    size: float
    tint: str
    of: One | None
    step: int
    born: float = 0.0
    bend: float = 0.0
    cross: bool = False  # a large one

    def drawn(self, x: float, y: float, size: float) -> tuple[QRectF, ...]:
        """Its squares: a large one is a cross of five."""
        if not self.cross:
            return (QRectF(x - size / 2, y - size / 2, size, size),)
        arm = size / 3
        return QRectF(x - size / 2, y - arm / 2, size, arm), QRectF(x - arm / 2, y - size / 2, arm, arm), QRectF(x - arm / 2, y + arm / 2, arm, arm)


def nice(n: float) -> int:
    """1, 2, 5, 10, 20, 50...: the next of them."""
    if n <= 1:
        return 1
    ten = 10 ** math.floor(math.log10(n))
    return round(next(k for k in (1, 2, 5, 10) if n <= k * ten * 1.0001) * ten)


class World:
    """The map of a story, the same one every time: nothing in it is left to chance but by the story's own seed."""

    def __init__(self, story: Story) -> None:
        self.story, self.steps = story, max(1, len(story.steps))
        rng = random.Random(story.last.toordinal() * 31 + story.tokens % 9973)
        r = min(74.0, 124.0 / math.sqrt(max(1, len(story.cast))))
        self.ones = [One(who, i, r * (1.18 if who.lead else 1.0), self._turn(who)) for i, who in enumerate(story.cast)]
        self.r = r
        self._place(rng)
        self.each = nice(story.calls / STARS)  # things done to a star
        self.stars = self._stars(rng)
        self.lines = self._lines()
        self._veils = self._woven(random.Random(rng.random()))

    def _turn(self, who: Face) -> float:
        worked = [(k, n) for k, n in enumerate(who.steps) if n > 0]
        whole = sum(n for _, n in worked)
        return (sum((k + 0.5) * n for k, n in worked) / whole if whole else self.steps / 2) / self.steps

    def _place(self, rng: random.Random) -> None:
        """Teams as clusters round their lead, the others alone: each near its time, none on another."""
        groups: list[list[One]] = []
        crews = {k: [self.ones[i] for i in crew.faces if i < len(self.ones)] for k, crew in enumerate(self.story.crews)}
        in_crew = {one.index for crew in crews.values() for one in crew}
        groups += [crew for crew in crews.values() if crew]
        groups += [[one] for one in self.ones if one.index not in in_crew]
        spots: list[list[float]] = []  # x, y, how much room it needs, its turn
        far = (0.62, 0.38, 0.70, 0.46, 0.60, 0.34)
        lone = 0
        for crew in groups:
            turn = sum(one.turn for one in crew) / len(crew)
            if len(crew) > 1:
                away, room = 0.58, self._reach(len(crew)) + 1.5 * self.r
            else:
                away, room, lone = far[lone % len(far)], 1.55 * self.r + 8, lone + 1
            x, y = polar(turn + rng.uniform(-0.012, 0.012), away * R)
            spots.append([x, y, room, turn])
        scale = min(1.0, math.sqrt(0.62 * R * R / max(1.0, sum(s[2] ** 2 for s in spots))))  # they never fill the map
        for n in range(260):
            pull = 0.02 * (1 - n / 260)
            for s in spots:
                away = math.hypot(s[0], s[1]) or 1.0
                x, y = polar(s[3], away)
                s[0], s[1] = mix(s[0], x, pull), mix(s[1], y, pull)
            for i, a in enumerate(spots):
                for b in spots[i + 1:]:
                    dx, dy = b[0] - a[0], b[1] - a[1]
                    d, need = math.hypot(dx, dy) or 0.01, (a[2] + b[2]) * scale
                    if d < need:
                        push = (need - d) / 2 / d
                        a[0], a[1], b[0], b[1] = a[0] - dx * push, a[1] - dy * push, b[0] + dx * push, b[1] + dy * push
            for s in spots:
                away, most = math.hypot(s[0], s[1]), R - 34 - s[2] * scale * 0.86
                if away > most:
                    s[0], s[1] = s[0] * most / away, s[1] * most / away
        for one in self.ones:
            one.r *= scale
        self.r *= scale
        for crew, (x, y, _room, _turn) in zip(groups, spots, strict=True):
            if len(crew) == 1:
                crew[0].x, crew[0].y = x, y
                continue
            first, *rest = sorted(crew, key=lambda one: not one.who.lead)
            first.x, first.y = x, y
            reach, start = self._reach(len(crew)), rng.uniform(-0.09, -0.05)
            for k, one in enumerate(rest):
                loose = min(0.12, 0.6 / len(rest))
                off = math.tau * (start + k / len(rest)) + rng.uniform(-loose, loose)
                d = reach * rng.uniform(0.95, 1.05) * (0.62 if len(rest) > 7 and k % 2 else 1.0)  # many: by turns near and far
                one.x, one.y = x + d * math.cos(off), y + d * math.sin(off)

    def _reach(self, many: int) -> float:
        """How far a team's members stand from their lead."""
        return max(4.3 * self.r, (many - 1) * 2.9 * self.r / math.tau)

    def _stars(self, rng: random.Random) -> list[Star]:
        """One for each thing done (or for `each` of them), round the session that did it; those of sessions the cast has
        no room for stand alone, at their own time."""
        made: list[Star] = []
        taken: set[tuple[int, int]] = set()
        most = round(self.story.calls / self.each)
        cell = 9.0 if most > 700 else 11.0
        size = 1.0 if most > 120 else 1.7  # few stars are larger ones
        spread = min(78.0, 2.1 * self.r + 14)

        def free(x: float, y: float) -> bool:
            at = round(x / cell), round(y / cell)
            if math.hypot(x, y) > R - 20 or at in taken or any(math.hypot(x - o.x, y - o.y) < o.r + 10 for o in self.ones):
                return False
            taken.add(at)
            return True

        def put(where: Callable[[], Point], tint: str, one: One | None, step: int) -> None:
            for _ in range(60):
                x, y = where()
                if free(x, y):
                    small = (0.8 if most > 700 else 1.0) * size
                    kind = rng.choices((4.4, 7.0, 12.6), (0.52, 0.36, 0.12))[0]
                    if kind > 12:  # a cross: nothing stands at its arms
                        beside = {(round(x / cell) + i, round(y / cell) + j) for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j}
                        if beside & taken or any(math.hypot(x - o.x, y - o.y) < o.r + 14 for o in self.ones):
                            kind = 7.0
                        else:
                            taken.update(beside)
                    made.append(Star(x, y, kind * small,
                                     mixed(tint, WHITE, rng.choice((0.1, 0.35, 0.6))).name(), one, step, bend=rng.uniform(-1, 1), cross=kind > 12))
                    return

        def near(one: One) -> Point:
            a, d = rng.uniform(0, math.tau), one.r + 12 + abs(rng.gauss(0, spread))
            return one.x + d * math.cos(a), one.y + d * math.sin(a)

        left = [step.calls / self.each for step in self.story.steps]
        for one in self.ones:
            carry = rng.random() * 0.5
            for k, n in enumerate(one.who.calls[:self.steps]):
                carry += n / self.each
                while carry >= 1 and len(made) < most:
                    put(lambda one=one: near(one), one.who.tint, one, k)
                    carry, left[k] = carry - 1, left[k] - 1
        for k, step in enumerate(self.story.steps):
            for _ in range(min(most - len(made), max(0, round(left[k])))):
                tints = [t for t, _ in step.parts] or ["#8f9bc4"]
                tint = rng.choices(tints, [max(0.01, s) for _, s in step.parts] or [1.0])[0]
                put(lambda k=k: polar((k + rng.random()) / self.steps, R * math.sqrt(rng.uniform(0.02, 0.93))), tint, None, k)
        return made

    def _lines(self) -> list[tuple[One, One, bool]]:
        """(from, to, whether in a team): members to their lead, and a project's lone sessions one after the other."""
        lines = []
        for crew in self.story.crews:
            first, *rest = sorted((self.ones[i] for i in crew.faces if i < len(self.ones)), key=lambda one: not one.who.lead) or [None]
            lines += [(first, one, True) for one in rest if first is not None]
        last: dict[tuple[str, str], One] = {}
        for one in sorted((o for o in self.ones if o.who.crew is None), key=lambda o: o.turn):
            key = one.who.name, one.who.tint
            if key in last and math.hypot(one.x - last[key].x, one.y - last[key].y) < 0.95 * R:
                lines.append((last[key], one, False))
            last[key] = one
        return lines


    # --- each day's own sky: veils of colour in squares, where that day is on the map

    def _woven(self, rng: random.Random) -> list[dict[tuple[int, int], tuple[str, float]]]:
        """For every step its squares: whose colour, and how much of it. The more was done, the more of them."""
        most, far = max((step.tokens for step in self.story.steps), default=0) or 1, math.floor(R / VEIL)
        woven = []
        for k, step in enumerate(self.story.steps):
            tints, shares = [t for t, _ in step.parts], [max(0.01, s) for _, s in step.parts]
            clouds = []
            much = math.sqrt(step.tokens / most) if step.tokens else 0.0
            there = sorted((o for o in self.ones if k < len(o.who.steps) and o.who.steps[k]), key=lambda o: -o.who.steps[k])[:2]
            for n in range(2 + round(6 * much) if much else 0):
                if n < len(there):  # behind those who did most of it
                    x, y, tint = there[n].x + rng.uniform(-60, 60), there[n].y + rng.uniform(-40, 40), there[n].who.tint
                else:
                    x, y = polar((k + rng.uniform(0.08, 0.92)) / self.steps, R * rng.uniform(0.3, 0.95))
                    tint = rng.choices(tints, shares)[0] if tints else "#8f9bc4"
                hue = QColor(tint).hue()
                tint = mixed(tint, "#a8407e", 0.42 if 15 < hue < 75 else 0.08).name()  # yellow on night blue would be mud
                clouds.append((x / VEIL, y / VEIL, rng.uniform(4.5, 8.5) * (0.6 + 0.4 * much), rng.uniform(0.4, 1.0), tint))
            squares_: dict[tuple[int, int], tuple[str, float]] = {}
            for cx, cy, reach, flat, tint in clouds:
                for j in range(math.floor(cy - reach), math.ceil(cy + reach) + 1):
                    for i in range(math.floor(cx - 1.7 * reach), math.ceil(cx + 1.7 * reach) + 1):
                        if math.hypot(i + 0.5, j + 0.5) > far:
                            continue
                        near = 1 - math.hypot((i - cx) / 1.7, (j - cy) / (0.55 + 0.45 * flat)) / reach
                        near += 0.16 * math.sin(i * 0.9 + j * 0.5) * math.sin(j * 1.1 - i * 0.3)
                        level = 3 if near > 0.62 else 2 if near > 0.34 else 1 if near > 0.14 or near > 0.04 and (i + j) % 2 else 0
                        if level > squares_.get((i, j), ("", 0))[1]:
                            squares_[i, j] = tint, level
            woven.append(squares_)
        return woven

    @functools.lru_cache(maxsize=16)  # noqa: B019 - a world is there as long as its show
    def veil(self, first: int, last: int) -> QImage:
        """The veils of the steps from first to last, a pixel to a square."""
        side = 2 * math.ceil(R / VEIL)
        image = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        p = QPainter(image)
        for squares_ in self._veils[first:last + 1]:
            for (i, j), (tint, level) in squares_.items():
                p.fillRect(i + side // 2, j + side // 2, 1, 1, tinted(tint, (0, 17, 32, 50)[int(level)]))
        p.end()
        return image


# --- the camera -------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Look:
    """What the camera sees: the world's x, y stands at ax, ay of the stage, z times as large."""

    x: float
    y: float
    z: float
    ax: float
    ay: float
    turn: float = 0.0  # how far the world is turned under it, clockwise; the faces in it stay upright

    def __call__(self, x: float, y: float) -> Point:
        (c, s), x, y = self.round, (x - self.x) * self.z, (y - self.y) * self.z
        return x * c - y * s + self.ax, x * s + y * c + self.ay

    @functools.cached_property
    def way(self) -> QTransform:
        """The same for a painter."""
        c, s = self.round
        return QTransform(c, s, -s, c, self.ax, self.ay).scale(self.z, self.z).translate(-self.x, -self.y)

    @functools.cached_property
    def round(self) -> Point:
        """The turn's cosine and sine: a quarter is one exactly, or squares would shiver as it comes to rest."""
        return round(math.cos(self.turn), 6), round(math.sin(self.turn), 6)


def framed(ones: Sequence[One], nearest: float = 3.0, room: QRectF = ROOM, turn: float = 0.0) -> Look:
    """The camera so that these faces fill the room beside the words."""
    if not ones:
        return Look(0, 0, 0.6, room.center().x(), room.center().y(), turn)
    pad, c, s = 1.9 * max(o.r for o in ones), math.cos(turn), math.sin(turn)
    across, down = [o.x * c - o.y * s for o in ones], [o.x * s + o.y * c for o in ones]
    x0, x1, y0, y1 = min(across) - pad, max(across) + pad, min(down) - pad, max(down) + pad
    z = min(room.width() / (x1 - x0), room.height() / (y1 - y0), nearest, 118.0 / max(o.r for o in ones))
    x, y = (x0 + x1) / 2, (y0 + y1) / 2
    return Look(x * c + y * s, y * c - x * s, z, room.center().x(), room.center().y(), turn)


def unhurried(keys: Sequence[tuple[float, Look, bool]]) -> list[tuple[float, Look, bool]]:
    """Without the places it would have to rush to: from where it stands it takes its time, by way of the next one."""
    kept: list[tuple[float, Look, bool]] = []
    for k, key in enumerate(keys):
        rushed = kept and kept[-1][2] and key[0] - kept[-1][0] < 0.85
        if not rushed or key[2] or k == len(keys) - 1:
            kept.append(key)
    return kept


def travelled(keys: Sequence[tuple[float, Look, bool]], at: float) -> Look:
    """Where the camera is: through its keys on a smooth way that never goes past one; it stands at each stop."""
    if at <= keys[0][0]:
        return keys[0][1]
    i = min(len(keys) - 1, bisect_right([k[0] for k in keys], at)) - 1
    if at >= keys[-1][0]:
        return keys[-1][1]
    t0, long = keys[i][0], keys[i + 1][0] - keys[i][0]
    u = (at - t0) / long

    def value(k: int, name: str) -> float:
        v = getattr(keys[k][1], name)
        return math.log(v) if name == "z" else v

    def slope(k: int, name: str) -> float:
        if k in (0, len(keys) - 1) or keys[k][2]:
            return 0.0
        m0 = (value(k, name) - value(k - 1, name)) / (keys[k][0] - keys[k - 1][0])
        m1 = (value(k + 1, name) - value(k, name)) / (keys[k + 1][0] - keys[k][0])
        return 0.0 if m0 * m1 <= 0 else 2 * m0 * m1 / (m0 + m1)

    got = []
    for name in ("x", "y", "z", "ax", "ay", "turn"):
        p, q, m0, m1 = value(i, name), value(i + 1, name), slope(i, name) * long, slope(i + 1, name) * long
        v = (2 * u ** 3 - 3 * u ** 2 + 1) * p + (u ** 3 - 2 * u ** 2 + u) * m0 + (3 * u ** 2 - 2 * u ** 3) * q + (u ** 3 - u ** 2) * m1
        got.append(math.exp(v) if name == "z" else v)
    return Look(*got)


# --- words ------------------------------------------------------------------------------------------------------


@functools.lru_cache(maxsize=256)
def _written(text: str, px: int, bold: bool, track: float) -> tuple[QPainterPath, float]:
    font = look.ui_font(10, bold)
    font.setPixelSize(px)
    if track:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, track)
    path = QPainterPath()
    path.addText(QPointF(0, 0), font, text)
    return path, QFontMetricsF(font).horizontalAdvance(text)


def wide(text: str, px: float, bold: bool = True, track: float = 0.0) -> float:
    return _written(text, round(px), bold, track)[1]


SAID, ROOM = 46, 740  # how large a line of the film is, and how long at most


@functools.lru_cache(maxsize=256)
def size_of(text: str) -> int:
    """How large a line of the film is written: smaller where a font's wider letters (Linux's) ask for it."""
    return next((px for px in range(SAID, 30, -1) if wide(text, px) <= ROOM), 30)


def words(p: QPainter, x: float, y: float, text: str, px: float, colour: str, alpha: float = 255.0, *, bold: bool = True,
          to: str = "left", track: float = 0.0) -> float:
    """A line of words, its foot at y; to: which of its ends (or its middle) is at x. Its length."""
    path, long = _written(text, round(px), bold, track)
    if alpha > 2 and text:
        p.save()
        p.translate(x - (long if to == "right" else long / 2 if to == "middle" else 0), y)
        p.fillPath(path, tinted(colour, min(255.0, alpha)))
        p.restore()
    return long


DIGITS = {"0": "01110 10001 10011 10101 11001 10001 01110", "1": "010 110 010 010 010 010 111", "2": "01110 10001 00001 00110 01000 10000 11111",
          "3": "11110 00001 00001 01110 00001 00001 11110", "4": "00010 00110 01010 10010 11111 00010 00010",
          "5": "11111 10000 11110 00001 00001 10001 01110", "6": "00110 01000 10000 11110 10001 10001 01110",
          "7": "11111 00001 00010 00100 00100 01000 01000", "8": "01110 10001 10001 01110 10001 10001 01110",
          "9": "01110 10001 10001 01111 00001 00010 01100", ",": "00 00 00 00 00 01 10", " ": "0 0 0 0 0 0 0",
          "h": "1000 1000 1110 1001 1001 1001 1001", "m": "00000 00000 11110 10101 10101 10101 10101"}


@functools.lru_cache(maxsize=64)
def squares(text: str) -> tuple[tuple[tuple[int, int], ...], int]:
    """A number in squares: (column, row) of each, and how many columns it is wide."""
    found, col = [], 0
    for ch in text:
        rows = DIGITS[ch].split()
        found += [(col + c, r) for r, row in enumerate(rows) for c, on in enumerate(row) if on == "1"]
        col += len(rows[0]) + 1
    return tuple(found), col - 1


@functools.lru_cache(maxsize=64)
def top_of(text: str) -> float:
    """The column in the middle of a number's widest flat top, the last one of them: where one can stand."""
    top, runs = sorted(col for col, row in squares(text)[0] if row == 0), [[0, 0]]
    for col in top:
        if col == runs[-1][1]:
            runs[-1][1] = col + 1
        else:
            runs.append([col, col + 1])
    first, last = max(runs, key=lambda run: (run[1] - run[0], run[0]))
    return (first + last) / 2


@functools.lru_cache(maxsize=512)
def _head(cli: str, tint: str, lead: bool, state: str, size: int, key: str, eyes: str = "") -> QPixmap:
    """A head without its eyes (a closed one with them), size pixels of the screen large: forty of them, and only their
    eyes move. A very small one with them, "open" or "glad": there they only blink."""
    side = 2 * math.ceil(1.75 * size)
    kept = QPixmap(side, side)
    kept.fill(Qt.GlobalColor.transparent)
    p = QPainter(kept)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    middle = QPointF(side / 2, side / 2)
    if state == "closed":
        faces.closed(p, middle, size, cli, mixed(tint, SKY, 0.35).name(), 255.0, key=key, seen=max(faces.PLAIN, size))
    else:
        faces.head(p, middle, size, cli, tint, state, lead=lead, key=key, seen=max(faces.PLAIN, size))
    if eyes:
        faces.eyes(p, middle, size, state, gaze=(0, 0, 1) if eyes == "glad" else None, smile=eyes == "glad", seen=size,
                   key=key)
    p.end()
    return kept.copy()  # without what it was drawn with, which stays with it else (faces.stamp)


# --- the film ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Line:
    """Words at the foot of the stage, from one second of the film to another."""

    start: float
    end: float
    text: str


@dataclass(frozen=True)
class Number:
    """A number put together by squares that come out of the faces, and go back to being stars."""

    start: float
    end: float
    text: str
    tint: str
    of: tuple[One, ...] = ()  # none: out of you


@dataclass(frozen=True)
class Talk:
    """Messages between faces, by the clock that never stands: from when, till when, how many at a time."""

    start: float
    end: float
    pairs: tuple[tuple[One, One], ...]
    many: int


@dataclass
class Film:
    """What happens when; Sky writes it, its paint reads it."""

    stops: list[float] = field(default_factory=list)
    camera: list[tuple[float, Look, bool]] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)
    numbers: list[Number] = field(default_factory=list)
    talks: list[Talk] = field(default_factory=list)
    names: list[tuple[float, str]] = field(default_factory=list)  # the day at the top, from when
    days: list[tuple[float, float]] = field(default_factory=list)  # when each step begins and ends
    glad: list[tuple[float, float, tuple[One, ...]]] = field(default_factory=list)
    bit: list[tuple[float, float, float, float, bool]] = field(default_factory=list)  # when, x, y, size, whether it rests
    perches: list[tuple[float, float, tuple[str, ...]]] = field(default_factory=list)  # when it lands and leaves, what it does
    about: list[tuple[float, float, frozenset[int]]] = field(default_factory=list)  # whom a scene is about: the others dim
    works: list[tuple[float, float, One]] = field(default_factory=list)  # one that goes on working while you look
    mail: list[tuple[float, float, tuple[One, ...]]] = field(default_factory=list)  # your messages, to each of these by turns
    you: tuple[float, float] | None = None
    end: float = 0.0  # when the camera begins to go back
    map: float = 0.0  # when it is there


def count(n: float) -> str:
    return f"{round(n):,}"


def step_name(story: Story, k: int) -> str:
    step = story.steps[k]
    return DAYS[step.first.weekday()] if story.period == WEEK else span(step)


def span(step: Step) -> str:
    a, b = step.first, step.last
    return f"{a.day} – {b.day} {MONTHS[b.month - 1]}" if a.month == b.month else f"{step.short} – {Step(b, b).last.day} {MONTHS[b.month - 1]}"


class Sky:
    def __init__(self, story: Story) -> None:
        self.story = story
        self.world = World(story)
        self.film = Film()
        self._quarter = 0  # how the world is turned now, in quarters: no scene looks at a team from where the last one did
        self._write()
        self.film.camera = unhurried(self.film.camera)
        self.film.bit.sort(key=lambda spot: spot[0])
        self.stops = tuple(self.film.stops)
        self._born()
        self._ready: dict[str, tuple[list[float], list[QRectF]]] = {}
        for star in sorted(self.world.stars, key=lambda s: s.born):
            born, rects = self._ready.setdefault(star.tint, ([], []))
            for square in star.drawn(star.x, star.y, star.size):
                born.append(star.born + FLY)
                rects.append(square)
        self._late = sorted(self.world.stars, key=lambda s: s.born)
        self._births = [s.born for s in self._late]

    # --- writing the film

    def _write(self) -> None:
        story, world, film = self.story, self.world, self.film
        ones, last = world.ones, len(story.steps) - 1
        events = self._events()
        begin = min((o.who.first for o in ones), default=0)
        opener = min((o for o in ones if o.who.first == begin), key=lambda o: (o.who.crew is not None, -sum(o.who.calls[:begin + 1]), o.index), default=None)
        film.names.append((0.3, step_name(story, 0)))
        film.lines.append(Line(0.5, 2.3, "The sky is empty."))
        film.bit += [(-0.5, -220, 300, 3.0, False), (0.55, 430, 440, 3.0, False), (1.15, 760, 300, 2.8, False), (1.7, 560, 190, 2.6, False)]
        t = 1.5
        for k in range(begin):  # days on which nobody came
            film.days.append((0.3 if k == 0 else t - 0.45, t))
            film.names.append((t, step_name(story, k + 1)))
            t += 0.45
        t = max(2.6, t + 0.15)
        film.days.append((t - 0.3 if begin else 0.3, math.inf))
        if opener is None:
            film.camera.append((0.0, framed(()), False))
            film.bit.append((2.7, 300, 300, 2.1, True))
            self._finish(2.7)
            return
        near = framed([opener], 2.0)
        film.camera += [(0.0, Look(near.x * 1.1, near.y * 1.1, near.z * 0.72, near.ax, near.ay), False), (t + 0.2, near, False)]
        opener.born = t
        film.lines += [Line(t + 0.25, t + 1.8, "Then a session starts to work."),
                       Line(t + 2.1, t + 3.7, "Every star is one thing it did." if world.each == 1 else f"Every star is {world.each} things it did.")]
        film.bit += [(t - 0.35, 330, 400, 2.4, False), (t + 0.4, 300, 330, 2.1, True)]
        t += 3.7
        film.camera.append((t, Look(near.x, near.y, near.z * 0.92, near.ax, near.ay), True))
        film.stops.append(t)
        now, told = begin, {opener.index}
        for place, (k, kind) in enumerate(events):
            t = self._pass(t, now, k, told, bool(events[place:]))
            now = max(now, k)
            t = getattr(self, f"_{kind}")(t, k, told)
        if story.yours or story.between:
            t = self._said(t, told)
        t = self._pass(t, now, last, told, False)
        self._finish(t)

    def _events(self) -> list[tuple[int, str]]:
        story, ones = self.story, self.world.ones
        events: list[tuple[int, str]] = []
        if story.crews and any(i < len(ones) for i in story.crews[0].faces):
            events.append((min(ones[i].who.first for i in story.crews[0].faces if i < len(ones)), "team"))
        if story.pair and story.pair[2] > 1 and not self._pair_in_team():
            events.append((max(ones[i].who.first for i in story.pair[:2]), "pair"))
        if story.back:
            events.append((self._step_of(story.back_at), "back"))
        if story.at_once > (4 if len(events) > 1 else 2):
            events.append((self._step_of(story.at_once_at), "crowd"))
        if story.longest_by is not None and story.longest >= 600 and len(events) < 3:
            events.append((max(range(len(story.steps)), key=lambda k: ones[story.longest_by].who.steps[k:k + 1] or (0,)), "longest"))
        order = ("team", "pair", "back", "crowd", "longest")
        return sorted(events, key=lambda e: (e[0], order.index(e[1])))

    def _pair_in_team(self) -> bool:
        """Whether the two who talked most are of the team that did most: then its scene tells both."""
        pair, crews, ones = self.story.pair, self.story.crews, self.world.ones
        if not pair or not crews or not set(pair[:2]) <= set(crews[0].faces):
            return False
        first = min(ones[i].who.first for i in crews[0].faces)
        return all(ones[i].who.first <= first for i in pair[:2])

    def _step_of(self, when) -> int:
        """The step a moment is in; the best one if it is not known."""
        if when is not None:
            for k, step in enumerate(self.story.steps):
                if step.first <= when.date() <= step.last:
                    return k
        return self.story.best

    def _day(self, t: float, k: int) -> float:
        """The next step begins at t."""
        film = self.film
        a, _ = film.days[-1]
        film.days[-1] = (a, t)
        film.days.append((t, math.inf))
        film.names.append((t, step_name(self.story, k)))
        return t

    def _pass(self, t: float, now: int, to: int, told: set[int], more: bool) -> float:
        """The days between go by, their sessions come up."""
        film, story = self.film, self.story
        most = max((s.tokens for s in story.steps), default=0)
        moved = False
        for k in range(now, to + 1):
            here = [o for o in self.world.ones if o.who.first <= k and o.index not in told]
            if k > now:
                self._day(t + 0.15, k)
            elif not here:
                continue
            start = t + 0.25
            for n, one in enumerate(sorted(here, key=lambda o: (o.who.crew if o.who.crew is not None else 99, not o.who.lead, o.turn))):
                if k == to and more and self._comes_later(one, k):
                    continue
                one.born = start + min(0.9, 0.16 * len(here)) * n / max(1, len(here))
                told.add(one.index)
            seen = [o for o in here if o.index in told]
            worked = seen or [o for o in self.world.ones if k < len(o.who.steps) and o.who.steps[k]]
            quiet = k > now and k < to and story.steps[k].tokens < 0.2 * most
            long = 1.35 if quiet and k == now + 1 else 1.0 if seen else 0.6
            if quiet and not any(one.text.startswith("A quiet") for one in film.lines):
                film.lines.append(Line(t + 0.25, t + long - 0.05, "A quiet day." if story.period == WEEK else "A quiet week."))
            if worked and (k < to or seen):
                view = framed(worked, 1.45, turn=self._quarter * QUARTER)
                film.camera.append((t + 0.62 * long, view, False))
            t += long
            moved = True
        return t if moved else t + 0.1

    def _comes_later(self, one: One, k: int) -> bool:
        """The first team's own come up in its scene."""
        return one.who.crew == 0 and any(kind == "team" and at == k for at, kind in self._events())

    def _view(self, ones: Sequence[One], nearest: float, told: set[int], text: str, number: str = "") -> Look:
        """The camera on these faces, moved until no other one is behind the words or cut by the edge."""
        base = framed(ones, nearest, turn=self._quarter * QUARTER)
        boxes = [QRectF(LEFT, LOW - 40, wide(text, size_of(text)), 50), QRectF(LEFT, 66, 330, 44), QRectF(230, 160, 140, 120)]
        if self.film.you:
            boxes.append(QRectF(470, 184, 60, 92))
        if number:
            columns = squares(number)[1]
            cell = min(CELL, 400 / columns)
            boxes.append(QRectF(LEFT, 330 + 7 * (CELL - cell), columns * cell, 7 * cell))
        mine, others = {one.index for one in ones}, 0.25 if len(ones) < len(told) else 1.0
        there = [one for one in self.world.ones if one.index in told or one.index in mine]
        best, least = base, math.inf
        for near in (1.0, 0.92, 0.84, 0.76, 0.68):
            for dx in (0, 50, 100, -50, 150):
                for dy in (0, -50, 50, -100, 100):
                    view = Look(base.x, base.y, base.z * near, base.ax + dx, base.ay + dy, base.turn)
                    cost = 4 * (1 - near) + (abs(dx) + abs(dy)) / 400
                    for one in there:
                        (x, y), r, much = view(one.x, one.y), 1.2 * one.r * view.z, 12.0 if one.index in mine else others
                        edge = min(x, W - x, y, H - y)
                        if edge < r + 12 and one.index in mine:
                            cost += much
                        for box in boxes:
                            far = math.hypot(max(box.left() - x, x - box.right(), 0.0), max(box.top() - y, y - box.bottom(), 0.0))
                            if far < r + 30:
                                cost += 1.2 * much
                        if cost > least:
                            break
                    if cost < least:
                        best, least = view, cost
        return best

    def _turned(self, quarter: int) -> None:
        """The next scene is seen from another side: a quarter at a time, never half round."""
        self._quarter = quarter if abs(quarter - self._quarter) < 2 else 0

    def _stop(self, t: float, view: Look) -> float:
        film = self.film
        film.camera.append((t, view, True))
        film.stops.append(t)
        return t

    def _team(self, t: float, k: int, told: set[int]) -> float:
        story, film, ones = self.story, self.film, self.world.ones
        crew = [ones[i] for i in story.crews[0].faces if i < len(ones)]
        coming = [o for o in crew if o.index not in told]
        for n, one in enumerate(coming):
            one.born = t + 0.25 + 1.0 * n / max(1, len(coming))
            told.add(one.index)
        name = story.called(story.crews[0])
        text = f"Team {name} moves in."
        if not name or wide(text, size_of(text)) > ROOM:
            text = "A team moves in."
        view = self._view(crew, 2.0, told, text)
        self._only(t + 0.3, t + (2.0 if self._pair_in_team() else 3.0), crew)
        film.lines.append(Line(t + 0.2, t + (2.2 if self._pair_in_team() else 3.0), text))
        film.camera.append((t + 0.9, view, False))
        lead, rest = crew[0], crew[1:]
        pairs = tuple((lead, o) for o in rest) or ()
        if not self._pair_in_team():
            if pairs:
                film.talks.append(Talk(t + 1.4, t + 3.6, pairs, 4))
            film.bit += [(t + 1.0, 300, 330, 2.0, True)]
            return self._stop(t + 3.0, view)
        if pairs:
            film.talks.append(Talk(t + 1.3, t + 2.4, pairs, 4))
        return self._two(t + 2.0, told)

    def _pair(self, t: float, k: int, told: set[int]) -> float:
        return self._two(t, told)

    def _two(self, t: float, told: set[int]) -> float:
        """The two who talked most."""
        story, film, ones = self.story, self.film, self.world.ones
        a, b = (ones[i] for i in story.pair[:2])
        named = [story.called(one.who) for one in (a, b)]
        text = f"messages, {' and '.join(named)}"
        if not all(named) or wide(text, size_of(text)) > ROOM:
            text = "messages between these two"
        self._turned(0)
        view = self._view([a, b], 2.8, told, text, count(story.pair[2]))
        stop = t + 2.9
        film.names.append((t + 0.1, ""))  # of all its days, not of this one
        self._only(t + 0.4, stop, (a, b))
        film.lines.append(Line(t + 0.7, stop, text))
        film.numbers.append(Number(t + 0.45, stop, count(story.pair[2]), a.who.tint, (a, b)))
        film.talks.append(Talk(t + 0.3, stop + 0.2, ((a, b), (b, a)), 9))
        film.glad.append((t + 1.2, stop + 0.4, (a, b)))
        self._perch(film.numbers[-1], t + 1.5, stop, ("look", "stand", "nod", "stand"))
        film.camera.append((t + 1.2, view, False))
        return self._stop(stop, view)

    def _back(self, t: float, k: int, told: set[int]) -> float:
        """The computer restarts: they go dark, and Bit wakes them."""
        story, film = self.story, self.film
        dark = [o for o in self.world.ones if o.who.back]
        when = story.back_at
        stop = t + 3.4
        if story.restart and when is not None and story.period == WEEK:
            film.names.append((t + 0.1, f"{step_name(story, k)}, {when:%H:%M}"))
        elif when is not None and story.period != WEEK:
            film.names.append((t + 0.1, f"{when.day} {MONTHS[when.month - 1]}, {when:%H:%M}"))
        if not dark:
            film.lines.append(Line(t + 0.3, stop, "sessions came back." if story.back != 1 else "session came back."))
            film.numbers.append(Number(t + 0.3, stop, count(story.back), self._tint(), tuple(self.world.ones[:4])))
            return self._stop(stop, self._view([o for o in self.world.ones if o.index in told], 1.3, told, "sessions came back.", count(story.back)))
        groups: dict[int, list[One]] = {}
        for one in dark:
            groups.setdefault(one.who.crew if one.who.crew is not None else 100 + one.index, []).append(one)
        self._turned(-1)
        view = self._view(dark, 1.9, told, "The computer restarts.", count(story.back))
        film.camera.append((t + 0.7, view, False))
        for n, one in enumerate(dark):
            one.dark = t + 0.55 + 0.35 * n / len(dark)
            if one.index not in told:  # what it did came later, but it was there
                one.born = t + 0.02 * n
                told.add(one.index)
        film.lines.append(Line(t + 0.45, t + 1.75, "The computer restarts." if story.restart else "These were closed."))
        visits = [o for group in groups.values() for o in group] if len(dark) <= 5 else [group[0] for group in groups.values()][:5]
        first, each = t + 1.95, 1.3 / max(1, len(visits))
        film.bit += [(t + 0.6, 300, 270, 1.8, False), (t + 1.2, 330, 300, 1.8, False)]
        for n, one in enumerate(visits):
            at = first + each * n
            x, y = view(one.x, one.y)
            film.bit.append((at, x - 4, y - one.r * view.z - 6, 1.6, False))
            for m, other in enumerate(o for o in (groups[one.who.crew if one.who.crew is not None else 100 + one.index]
                                                  if len(dark) > 5 else [one])):
                other.woken = min(other.woken, at + 0.07 * m)
        late = first + each * len(visits)
        for n, one in enumerate(o for o in dark if o.woken == math.inf):
            one.woken = first + 0.4 + (late - first) * n / max(1, len(dark))
        film.glad.append((first, late + 1.1, tuple(dark)))
        stop = late + 1.0
        self._only(t + 0.4, stop, dark)
        film.numbers.append(Number(first + 0.2, stop, count(story.back), self._tint(), tuple(dark)))
        self._perch(film.numbers[-1], late + 0.8, stop, ("cheer", "stand", "wave", "stand"))
        film.lines.append(Line(first + 0.25, stop, "sessions came back." if story.back != 1 else "session came back."))
        return self._stop(stop, view)

    def _crowd(self, t: float, k: int, told: set[int]) -> float:
        """When the most of them were at work at once."""
        story, film = self.story, self.film
        there = [o for o in self.world.ones if o.index in told]
        busy = [o for o in there if k < len(o.who.steps) and o.who.steps[k]]
        by = {id(one.who): one for one in there}  # who exactly it was is not known: as many, a colour after another
        here = [by[id(who)] for who in varied(tuple(one.who for one in busy), story.at_once)]
        here += [o for o in there if o not in here][:story.at_once - len(here)]
        when, stop = story.at_once_at, t + 2.8
        if when is not None:
            day = step_name(story, k) if story.period == WEEK else f"{when.day} {MONTHS[when.month - 1]}"
            film.names.append((t + 0.15, f"{day}, {when:%H:%M}"))
        film.lines.append(Line(t + 0.5, stop, "sessions at work at once"))
        film.numbers.append(Number(t + 0.35, stop, count(story.at_once), self._tint(), tuple(here)))
        pairs = tuple((a, b) for a, b, team in self.world.lines if team and a in here and b in here)
        if pairs:
            film.talks.append(Talk(t + 0.6, stop + 0.2, pairs + tuple((b, a) for a, b in pairs), min(12, 3 * len(pairs))))
        self._perch(film.numbers[-1], t + 1.45, stop, ("dance", "stand", "cheer", "stand"))
        self._only(t + 0.4, stop, here)
        self._turned(1)
        view = self._view(here, 1.75, told, "sessions at work at once", count(story.at_once))
        film.camera.append((t + 1.3, view, False))
        return self._stop(stop, view)

    def _longest(self, t: float, k: int, told: set[int]) -> float:
        story, film = self.story, self.film
        one = self.world.ones[story.longest_by or 0]
        minutes, stop = round(story.longest / 60), t + 2.8
        text = f"{minutes // 60}h {minutes % 60:02d}m" if minutes >= 60 else f"{minutes}m"
        film.names.append((t + 0.1, ""))  # on which day is not known
        film.lines.append(Line(t + 0.5, stop, LONGEST))
        film.numbers.append(Number(t + 0.35, stop, text, one.who.tint, (one,)))
        self._perch(film.numbers[-1], t + 1.45, stop, ("coffee", "stand", "whistle", "stand"))
        self._only(t + 0.4, stop, (one,))
        film.works.append((t + 1.0, stop + 0.3, one))
        self._turned(0)
        view = self._view([one], 2.6, told, LONGEST, text)
        film.camera.append((t + 1.2, view, False))
        return self._stop(stop, view)

    def _said(self, t: float, told: set[int]) -> float:
        """What you said, and what they said to each other."""
        story, film = self.story, self.film
        ones, whole = self.world.ones, " this week" if story.period == WEEK else ""
        film.names.append((t + 0.1, ""))
        if story.yours:
            here = self._crew(0, told)
            self._turned(1)
            view = self._view(here, 1.75, told, f"messages from you{whole}", count(story.yours))
            stop = t + 2.6
            film.camera.append((t + 0.9, view, False))
            film.lines.append(Line(t + 0.5, stop, f"message{'s' * (story.yours != 1)} from you{whole}"))
            film.numbers.append(Number(t + 0.3, stop, count(story.yours), WHITE))
            self._perch(film.numbers[-1], t + 1.4, stop, ("wave", "stand", "nod", "stand"))
            self._only(t + 0.4, stop, here)
            film.mail.append((t + 0.9, stop + 0.2, tuple(here)))
            film.you = (t + 0.1, stop + (2.9 if story.between else 0.1))
            t = self._stop(stop, view)
            if not story.between:
                return t
        # The teams there are, not the first one again: as many as can be looked at beside the words.
        here = [o for k in range(min(3, len(story.crews))) for o in self._crew(k, told)] or [o for o in ones if o.index in told][:6]
        said = "between themselves" if story.yours else f"messages between them{whole}"
        self._turned(0)
        view = self._view(here, 1.35, told, said, count(story.between or 0))
        stop = t + 2.7
        film.camera.append((t + 1.1, view, False))
        film.lines.append(Line(t + 0.6, stop, said))
        film.numbers.append(Number(t + 0.4, stop, count(story.between or 0), self._tint(), tuple(here)))
        self._only(t + 0.4, stop, here)
        self._perch(film.numbers[-1], t + 1.55, stop, ("sit", "stand", "look", "stand"))
        pairs = tuple((a, b) for a, b, team in self.world.lines if team and a in here and b in here)
        if pairs:
            film.talks.append(Talk(t + 0.2, stop + 0.3, pairs + tuple((b, a) for a, b in pairs), min(24, 8 + 2 * len(pairs))))
        return self._stop(stop, view)

    def _crew(self, k: int, told: set[int]) -> list[One]:
        """The faces there are of a team; without teams, the first few."""
        ones, crews = self.world.ones, self.story.crews
        mine = [ones[i] for i in crews[k].faces if i < len(ones) and i in told] if k < len(crews) else []
        return mine or ([one for one in ones if one.index in told][:4] if k == 0 else [])

    def _only(self, start: float, stop: float, ones: Sequence[One]) -> None:
        """A scene about these: the others step back until it is over."""
        self.film.about.append((start, stop + 0.1, frozenset(one.index for one in ones)))

    def _perch(self, number: Number, land: float, stop: float, acts: tuple[str, ...]) -> None:
        """Bit comes down on the number and stays on it, busy, until you click."""
        film, cell = self.film, self._cell(number)
        x, y = LEFT + top_of(number.text) * cell, 330 + 7 * (CELL - cell) + 1
        film.bit += [(land - 0.75, x + 70, y - 90, 1.8, False), (land, x, y, 1.75, True), (stop + 0.12, x, y, 1.75, True),
                     (stop + 0.6, x + 60, y - 60, 1.8, False)]
        film.perches.append((land, stop + 0.12, acts))

    def _tint(self) -> str:
        story = self.story
        return story.crews[0].tint if story.crews else story.cast[0].tint if story.cast else "#8f9bc4"

    def _finish(self, t: float) -> None:
        """Back, until the whole sky is a map on paper; Bit comes down beside it."""
        film = self.film
        a, _ = film.days[-1]
        film.days[-1] = (a, t + 0.5)
        while len(film.days) < len(self.story.steps):
            film.days.append((t, t + 0.5))
        film.end, film.map = t, t + 2.3
        film.names.append((t + 0.2, ""))
        end = Look(0, 0, 624 / 2 / R, 0.703 * W, 0.5 * H)
        film.camera.append((film.map, end, True))
        film.bit += [(t + 0.3, 330, 330, 1.8, False), (t + 1.7, 548, 610, 1.7, False), (t + 2.2, 566, 677, 1.68, True)]
        film.stops.append(film.map + 2.2)

    def _born(self) -> None:
        """When each star flies out of its session: while its day is told, and none is on its way at a stop."""
        rng, film = random.Random(7), self.film
        for star in self.world.stars:
            a, b = film.days[star.step]
            one = star.of
            low = max(a + 0.1, one.born + 0.3 if one else a)
            high = max(low + 0.2, min(b, film.end + 0.6) - 0.1)
            born = rng.uniform(low, high)
            if one and one.dark - FLY < born < one.woken:
                born = one.woken + rng.uniform(0.1, 0.9)
            for stop in film.stops:
                if stop - FLY - 0.05 < born < stop + 0.05:
                    born = stop + 0.05 + 0.6 * rng.random() if stop < film.stops[-1] else film.map - FLY
            star.born = born

    # --- painting

    def paint(self, p: QPainter, at: float, now: float) -> None:
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        film, view = self.film, travelled(self.film.camera, at)
        pull = smooth((at - film.end - 0.35) / (film.map - film.end - 0.35))
        zones = self._zones(at)
        self._sky(p, view, at, now, WHOLE, None if pull <= 0 else math.exp(mix(math.log(3200), math.log(R), pull)), zones)
        if at < film.map:  # behind the faces they come out of
            for n, number in enumerate(film.numbers):
                if number.start <= at <= number.end + 0.75:
                    self._number(p, view, at, number, n)
        if at < film.stops[0] + 0.9:
            self._ground(p, at, now, film.stops[0])
        self._messages(p, view, at, now)
        self._goes_on(p, view, at, now)
        self._faces(p, view, at, now, zones)
        if film.you:
            self._you(p, at)
        if at < film.map:
            self._words(p, view, at)
        if at > film.map - 0.6:
            self._rim(p, view, smooth((at - film.map + 0.6) / 0.5))
            self._told(p, STAGE, at - film.map)
        self._bit(p, at, now)

    def _aside(self, at: float) -> Callable[[One], float]:
        """How much of a face there is while a scene is about others."""
        shares = [(min(smooth((at - start) / 0.4), smooth((end + 0.4 - at) / 0.4)), who) for start, end, who in self.film.about
                  if start < at < end + 0.4]
        return lambda one: 1 - 0.72 * max((share for share, who in shares if one.index not in who), default=0.0)

    def _zones(self, at: float) -> list[tuple[QRectF, float]]:
        """Where words stand now, and how much of them is there."""
        film = self.film

        def much(start: float, end: float) -> float:
            return min(smooth((at - start + 0.3) / 0.35), smooth((end + 0.35 - at) / 0.35))

        zones = [(QRectF(LEFT - 8, LOW - 42, wide(one.text, size_of(one.text)) + 16, 58), much(one.start, one.end)) for one in film.lines]
        for n, (start, text) in enumerate(film.names):
            end = film.names[n + 1][0] if n + 1 < len(film.names) else film.map
            if text:
                zones.append((QRectF(LEFT - 8, 60, wide(text, size_of(text)) + 16, 58), much(start, end - 0.1)))
        if film.you:
            zones.append((QRectF(470, 184, 60, 92), much(*film.you)))
        for number in film.numbers:
            _, columns = squares(number.text)
            zones.append((QRectF(LEFT - 8, 322, columns * self._cell(number) + 16, 7 * CELL + 16), much(number.start, number.end)))
        return [(box, share) for box, share in zones if share > 0.01]

    @staticmethod
    def _cell(number: Number) -> float:
        return min(CELL, 400 / squares(number.text)[1])

    def _sky(self, p: QPainter, view: Look, at: float, now: float, stage: QRectF, disc: float | None, zones: Sequence[tuple[QRectF, float]]) -> None:
        """The dark, the stars there are, those that fly, and the lines."""
        p.setPen(Qt.PenStyle.NoPen)
        self._behind(p, view, at, stage, disc)
        p.save()
        p.setTransform(view.way, True)
        for tint, (born, rects) in self._ready.items():
            there = bisect_right(born, at)
            if there:
                p.setBrush(QColor(tint))
                p.drawRects(rects[:there])
        for star in self._late[bisect_right(self._births, at - FLY):bisect_right(self._births, at)]:
            u = (at - star.born) / FLY
            g, one = out(u), star.of
            if one is None:  # nobody's face is there: it only comes up
                x, y, size = star.x, star.y, star.size * back(u)
            else:
                b = 26 * star.bend * math.sin(math.pi * u) / 110
                x = mix(one.x, star.x, g) - (star.y - one.y) * b
                y = mix(one.y, star.y, g) + (star.x - one.x) * b
                size = star.size * (1.7 - 0.7 * g)
            for square in star.drawn(x, y, size):
                p.fillRect(square, QColor(star.tint))
        p.restore()
        for box, share in zones:  # the sky itself again under words: no star stands in them
            p.save()
            p.setClipPath(self._hush(view, at, QRectF(box.adjusted(-8, -4, 8, 4).toAlignedRect())), Qt.ClipOperation.IntersectClip)
            p.setOpacity(share)
            self._behind(p, view, at, stage, disc)
            p.restore()
        aside = self._aside(at)
        for a, b, team in self.world.lines:
            share = smooth((at - max(a.born, b.born) - 0.15) / 0.5)
            if share <= 0:
                continue
            dim = 1.0 if team or disc is not None else 0.9
            if any(o.dark <= at < o.woken for o in (a, b)):
                dim = 0.3
            dim *= min(aside(a), aside(b))
            self._line(p, view, a, b, share, (235 if team else 120) * dim, (3.4 if team else 2.0) * min(1.0, self.world.r / 24), not team, zones)

    def _behind(self, p: QPainter, view: Look, at: float, stage: QRectF, disc: float | None) -> None:
        """The sky before there is a star in it: its colour, which is another every day, the veils of the days there were, and
        the first morning."""
        film = self.film
        k = max(0, bisect_right([a for a, _ in film.days], at) - 1)
        dark = mixed(TONES[max(0, k - 1) % len(TONES)], TONES[k % len(TONES)], smooth((at - film.days[k][0]) / 0.8)) if film.days else QColor(SKY)
        dark = mixed(dark.name(), SKY, smooth((at - film.end) / 0.5))
        if disc is None:
            p.fillRect(stage, dark)
        else:
            p.fillRect(stage, QColor(PAPER))
            p.setBrush(dark)
            p.drawEllipse(QPointF(*view(0, 0)), disc * view.z, disc * view.z)
        there = [smooth((at - a) / 1.1) for a, _ in film.days]
        whole = next((n for n, share in enumerate(there) if share < 1), len(there))
        p.save()
        p.setTransform(view.way, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        side = 2 * math.ceil(R / VEIL) * VEIL
        box, much = QRectF(-side / 2, -side / 2, side, side), p.opacity()
        if whole:
            p.drawImage(box, self.world.veil(0, whole - 1))
        for n in range(whole, len(there)):
            if there[n] > 0:
                p.setOpacity(much * there[n])
                p.drawImage(box, self.world.veil(n, n))
        p.restore()
        if disc is None and at < film.stops[0] + 0.9:
            low = 210 * (1 - out((at + 0.25) / 1.6)) + 520 * max(0.0, at - film.stops[0]) ** 2
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            for n, (y, tint) in enumerate(DAWN):  # its upper edge in squares
                y += round(low * (1 + 0.12 * n) / 4) * 4
                p.fillRect(QRectF(stage.x(), y, stage.width(), max(0.0, H - y)), QColor(tint))
                for i in range(54):
                    high = (i * 7 + n * 5) % 11
                    if high < 5:
                        p.fillRect(QRectF(i * 24, y - 12, 24, 12), QColor(tint))
                    if high == 2:
                        p.fillRect(QRectF(i * 24, y - 24, 24, 12), QColor(tint))
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    def _hush(self, view: Look, at: float, box: QRectF) -> QPainterPath:
        """The words' box, and whole every star its edge would cut: half a star is a stroke."""
        there = view.way.inverted()[0].mapRect(box)
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.WindingFill)
        path.addRect(box)
        for star in self._late[:bisect_right(self._births, at - FLY)]:
            half = star.size / 2
            if there.left() < star.x + half and star.x - half < there.right() and there.top() < star.y + half and star.y - half < there.bottom():
                seen = view.way.mapRect(QRectF(star.x - half, star.y - half, star.size, star.size))
                if seen.intersects(box) and not box.contains(seen):
                    path.addRect(seen.adjusted(-1, -1, 1, 1))
        return path

    def _line(self, p: QPainter, view: Look, a: One, b: One, share: float, alpha: float, thick: float, dashed: bool, zones) -> None:
        (x0, y0), (x1, y1) = view(a.x, a.y), view(b.x, b.y)
        far = math.hypot(x1 - x0, y1 - y0)
        ra, rb = (a.r * 1.22 + 2) * view.z, (b.r * 1.22 + 2) * view.z
        if far <= ra + rb:
            return
        ux, uy = (x1 - x0) / far, (y1 - y0) / far
        x0, y0, x1, y1 = x0 + ux * ra, y0 + uy * ra, x1 - ux * rb, y1 - uy * rb
        alpha *= min(clear(zones, x0, y0), clear(zones, x1, y1), clear(zones, (x0 + x1) / 2, (y0 + y1) / 2))
        pen = QPen(tinted(b.who.tint, alpha), max(1.4, thick * view.z), Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap)
        if dashed:
            pen.setDashPattern([2.2, 2.6])
        p.setPen(pen)
        p.drawLine(QPointF(x0, y0), QPointF(mix(x0, x1, share), mix(y0, y1, share)))
        p.setPen(Qt.PenStyle.NoPen)

    @functools.lru_cache(maxsize=256)  # noqa: B019 - a film is there as long as its show
    def _body(self, a: One | None, b: One, bend: float, when: float) -> tuple[pixelflow.Flow, float, Point, Point]:
        """A message as in the Space, a body of squares, from a (None: out of your number) to b, from second 0 on; its size
        against the Space's; and where its two ends are as the camera stands at that time of the film. bend: how far its
        way swings out to its left, as a share of it."""
        view = travelled(self.film.camera, when)
        size = min(2.4, max(0.5, b.r * view.z / 34))
        start, end = YOURS if a is None else view(a.x, a.y), view(b.x, b.y)
        across = (start[1] - end[1]) * 2 * bend, (end[0] - start[0]) * 2 * bend
        way = [tuple((mix(start[n], end[n], u) + across[n] * 2 * u * (1 - u)) / size for n in (0, 1)) for u in (k / 24 for k in range(25))]
        flow = pixelflow.Flow("plain", way, (4 / size if a is None else a.r * view.z / size, b.r * view.z / size),
                              tuple(mixed((one or b).who.tint, WHITE, 0.35).name() for one in (a, b)), 0.0, own=a is None, weight=0.3,
                              seed=pixelflow.chance(b.index), how=BODY)
        return flow, size, start, end

    def _send(self, p: QPainter, view: Look, a: One | None, b: One, bend: float, when: float, since: float, much: float) -> None:
        """Its squares, since seconds after it set off; it goes with its two faces as the camera moves."""
        flow, size, start, end = self._body(a, b, bend, when)
        if not 0 <= since < flow.end:
            return
        (ax, ay), (bx, by) = start if a is None else view(a.x, a.y), view(b.x, b.y)
        to = p.worldTransform()  # the stage as large as it is shown: paint asks for the screen's own pixels
        k, left, top = to.m11(), to.dx(), to.dy()
        now = flow.frame(since, (size, 0.0, 0.0), ((ax - start[0], ay - start[1]), (bx - end[0], by - end[1])),
                         ratio=p.deviceTransform().m11() or 1.0, size=size)  # its squares are whole pixels in a film of any size
        pixelflow.paint(p, [pixelflow.Square(x * k + left, y * k + top, side * k * much, ink) for x, y, side, ink in (*now.under, *now.over)])

    def _messages(self, p: QPainter, view: Look, at: float, now: float) -> None:
        """Those on their way now: by the clock that never stands, so they go on while you wait."""
        for talk in self.film.talks:
            much = min(smooth((at - talk.start) / 0.3), smooth((talk.end - at) / 0.3))
            if much <= 0:
                continue
            many = len(talk.pairs)
            for lane in range(min(talk.many, max(4, many))):
                turn, part = divmod(now / TALK + lane * 0.618, 1.0)
                for back_ in (0, 1):  # a long one is on its way still as the next sets off
                    a, b = talk.pairs[(lane + 5 * (int(turn) - back_)) % many]
                    self._send(p, view, a, b, 0.07 + 0.09 * (lane // many), (talk.start + talk.end) / 2, (part + back_) * TALK, much)

    @staticmethod
    def _ground(p: QPainter, at: float, now: float, sinks: float) -> None:
        """Where Bit sets off from, as long as the sky is empty: a small world that turns, in squares; it sinks away."""
        cell, r = 12, 264
        x0, y0 = 1010, 850 + round((300 * (1 - out(at / 0.9)) + 460 * max(0.0, at - sinks) ** 2) / 2) * 2
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)  # no seams between its squares
        for j in range(-r // cell, 0):
            y = y0 + j * cell
            half = math.floor(math.sqrt(max(0.0, r * r - (j * cell + cell / 2) ** 2)) / cell)
            if y > H or half < 1:
                continue
            p.fillRect(QRectF(x0 - half * cell, y, 2 * half * cell, cell), QColor("#262e5c"))
            up = -j * cell / r
            for i in range(-half, half):  # what is on it goes round
                turn = math.asin((i + 0.5) / half) + now * 0.28
                if math.sin(turn * 3 + up * 5) + 0.7 * math.sin(turn * 5 - up * 9 + 2) > 0.55:
                    p.fillRect(QRectF(x0 + i * cell, y, cell, cell), QColor("#3a467f" if j % 2 else "#354076"))
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    def _goes_on(self, p: QPainter, view: Look, at: float, now: float) -> None:
        """What the number tells goes on while you look: one works, a star after another; your messages arrive."""
        for start, end, one in self.film.works:
            much = min(smooth((at - start) / 0.3), smooth((end - at) / 0.3))
            x, y = view(one.x, one.y)
            for lane in range(5 if much > 0 else 0):
                turn, u = divmod(now / 1.9 + lane / 5, 1.0)
                rng = random.Random(lane * 131 + int(turn) * 17)
                angle, far = rng.uniform(-1.25, 1.25), one.r * view.z * rng.uniform(1.7, 2.5)
                g = out(u / 0.75)
                size = one.r * view.z * 0.13 * min(1.0, u * 8, (1 - u) * 5) * much
                sx, sy = x + far * g * math.cos(angle), y + far * g * math.sin(angle) - 40 * u * (1 - u)
                p.fillRect(QRectF(sx - size / 2, sy - size / 2, size, size), QColor(mixed(one.who.tint, WHITE, 0.45).name()))
        for start, end, ones in self.film.mail:
            much = min(smooth((at - start) / 0.3), smooth((end - at) / 0.2))
            if much <= 0 or not ones:
                continue
            for lane in range(2):
                turn, part = divmod(now / MAIL + lane / 2, 1.0)
                for on in (0, 1):  # it is there at 0.8 of its turn (_hop), and may set off before that
                    one = ones[((int(turn) + on) * 2 + lane) % len(ones)]
                    lands = self._body(None, one, -0.12, (start + end) / 2)[0].lands
                    self._send(p, view, None, one, -0.12, (start + end) / 2, (part - on - 0.8) * MAIL + lands, much)

    def _hop(self, one: One, at: float, now: float) -> tuple[float, bool]:
        """How far over its place one is, in its own size, and whether it is glad: a message came; at the end they hop
        once round the map, day after day."""
        film = self.film
        if at > film.map + 1.0:
            u = (now / 5.5 - math.atan2(one.x, -one.y) / math.tau) % 1 / 0.075
            return (0.7 * 4 * u * (1 - u) * smooth((at - film.map - 1.0) / 0.4) if u < 1 else 0.0), False
        for start, end, who in film.about:
            if start < at < end and one.index in who:
                share = min(smooth((at - start) / 0.5), smooth((end - at) / 0.1))
                hop, glad = 0.05 * math.sin(now * 1.9 + one.index), False
                for begun, over_, ones in film.mail:
                    if begun < at < over_ and one in ones:
                        for lane in range(2):
                            turn, part = divmod(now / MAIL + lane / 2 - 0.8, 1.0)
                            if ones[(int(turn) * 2 + lane) % len(ones)] is one and part < 0.3:
                                u = part / 0.3
                                hop, glad = hop + 0.3 * 4 * u * (1 - u), True
                for begun, over_, busy in film.works:
                    if begun < at < over_ and busy is one:
                        hop += 0.06 * abs(math.sin(now * math.pi * 5 / 1.9))
                return hop * share, glad
        return 0.0, False

    def _faces(self, p: QPainter, view: Look, at: float, now: float, zones: Sequence[tuple[QRectF, float]], still: bool = False,
               stage: QRectF = WHOLE) -> None:
        film = self.film
        told, aside = at >= film.end + 0.4, self._aside(at)
        for one in self.world.ones:
            up = back((at - one.born) / POP) if at > one.born else 0.0
            if at >= one.woken:
                up *= 0.8 + 0.2 * back((at - one.woken) / 0.35)
            x, y = view(one.x, one.y)
            r = one.r * view.z * up
            if r < 1.5 or not stage.adjusted(-2 * r, -2 * r, 2 * r, 2 * r).contains(x, y):
                continue
            seen = clear(zones, x, y, r) * aside(one)
            if seen <= 0.02:
                continue
            state = "closed" if one.dark <= at < one.woken else "working"
            hop, pleased = (0.0, False) if still or state == "closed" else self._hop(one, at, now)
            y -= hop * r
            glad = 1.0 if pleased else 0.0
            for start, end, who in film.glad:
                if one in who and state != "closed":
                    since = one.woken if one.woken < math.inf and start <= one.woken else start
                    glad = max(glad, min(1.0, (at - since) * 5, (end - at) * 4))
            if told and one.who.back and self.story.back:
                glad = smooth((at - film.end - 0.4) / 0.4)
            elif glad > 0 and not pleased and one.dark == math.inf and math.sin(now * 2.1 + one.index * 1.7) < -0.2:
                glad = 0.0  # those who talk smile now and then
            self._face(p, x, y, r, one.who, state, now, glad, seen, still)
            if not told and r > 17 and (name := self.story.called(one.who)):
                share = smooth((at - one.born - 0.3) / 0.3) * seen
                px = max(14.0, min(26.0, 0.36 * r))
                name = name if len(name) <= 16 else name[:15].rstrip(" -_") + "…"  # they stand close to one another
                if one.who.lead:
                    words(p, x - 1.3 * r, y + 0.35 * px, name, px, "#e9ebf5", 235 * share, to="right")
                else:
                    words(p, x, y + 1.22 * r + px, name, px, "#e9ebf5", 235 * share, to="middle")

    def _face(self, p: QPainter, x: float, y: float, r: float, who: Face, state: str, now: float, glad: float = 0.0, alpha: float = 1.0,
              still: bool = False) -> None:
        screen = math.hypot(p.deviceTransform().m11(), p.deviceTransform().m12())
        size = max(3, math.ceil(r * screen))
        if size > 14:  # while the camera moves a few sizes do for all
            size = math.ceil(14 * 1.09 ** math.ceil(math.log(size / 14, 1.09)))
        small = state != "closed" and size <= SMALL and (still or glad > 0.35 or faces.openness(who.key, now) >= 1)
        kept = _head(who.cli, who.tint, who.lead, state, size, who.key, ("glad" if glad > 0.35 else "open") if small else "")
        half = kept.width() / 2 * r / size
        p.setOpacity(alpha)
        p.drawPixmap(QRectF(x - half, y - half, 2 * half, 2 * half), kept, QRectF(kept.rect()))
        if state != "closed" and not small:
            gaze = (0.0, 0.0, 1.0) if glad > 0.35 else None
            faces.eyes(p, QPointF(x, y), r, state, key=who.key, now=None if still else now, gaze=gaze, smile=glad, seen=r * screen)
        p.setOpacity(1.0)

    def _you(self, p: QPainter, at: float) -> None:
        start, end = self.film.you or (0.0, 0.0)
        a = back((at - start) / 0.4) if at < end else 1 - smooth((at - end) / 0.4)
        if at > start and a > 0.02:
            faces.you(p, QPointF(500, 214), 24 * a, 255)
            words(p, 500, 266, "you", 21, "#e9ebf5", 235 * min(1.0, a), to="middle")

    def _words(self, p: QPainter, view: Look, at: float) -> None:
        film = self.film
        for n, (start, text) in enumerate(film.names):
            end = film.names[n + 1][0] if n + 1 < len(film.names) else film.map
            a = min(smooth((at - start) / 0.2), smooth((end - at) / 0.12))
            words(p, LEFT, 104 + (1 - a) * (10 if at < start + 0.3 else -10), text, size_of(text), WHITE, 255 * a)
        for one in film.lines:
            stopped = one.end in film.stops  # it waits there with you
            a = min(smooth((at - one.start) / 0.3), smooth((one.end + (0.3 if stopped else 0.0) - at) / 0.25))
            words(p, LEFT, LOW + (1 - a) * 12, one.text, size_of(one.text), WHITE, 255 * a)

    def _number(self, p: QPainter, view: Look, at: float, number: Number, seed: int) -> None:
        rng, cell = random.Random(seed * 101 + 3), self._cell(number)
        found, _ = squares(number.text)
        come_from = [view(o.x, o.y) for o in number.of] or [(500.0, 214.0)]
        tint = number.tint if number.tint == WHITE else mixed(number.tint, WHITE, 0.25).name()
        foot = mixed(tint, SKY, 0.18).name()
        top = 330 + 7 * (CELL - cell)
        for col, row in found:
            wait, (sx, sy), bend = rng.uniform(0, 0.32), rng.choice(come_from), rng.uniform(-90, 90)
            ox, oy = rng.uniform(-300, 900), rng.uniform(-260, 260)
            u, g = smooth((at - number.start - wait) / 0.5), smooth((at - number.end - 0.05 - wait * 0.5) / 0.5)
            if u <= 0 or g >= 1:
                continue
            x = mix(sx, LEFT + (col + 0.5) * cell, u) + 2 * bend * u * (1 - u) + ox * g
            y = mix(sy, top + (row + 0.5) * cell, u) - 130 * u * (1 - u) + oy * g
            size = mix(cell * 0.45, cell - max(1.0, cell * 0.06), u) * (1 - 0.75 * g)
            p.fillRect(QRectF(x - size / 2, y - size / 2, size, size), tinted(foot if row == 6 else tint, 255 * (1 - g)))

    def _bit(self, p: QPainter, at: float, now: float) -> None:
        """Bit on its way through the film; it hovers wherever that stands still, and at the end it lands and waves."""
        spots = self.film.bit
        x, y, k = flown(spots, at)
        if at >= spots[-1][0]:
            since = at - spots[-1][0]
            stands = gamebit.stand(now)
            frame = gamebit.between(gamebit.flying(now, 0.0), stands, smooth(since / 0.3)) if since < 0.3 else \
                gamebit.between(stands, gamebit.idle(now, ("wave", "stand", "look", "stand", "nod", "stand")), smooth((since - 0.3) / 0.4))
            gamebit.draw(p, x, y, frame, k, 1.0, shadow=True)
            return
        (x0, *_), (x1, *_) = flown(spots, at - 0.04), flown(spots, at + 0.04)
        frame, rests = gamebit.flying(now, (x1 - x0) / 0.08 * 0.032 / 0.8), 0.0
        for land, leave, acts in self.film.perches:
            if land - 0.1 < at < leave + 0.2:
                rests = min(smooth((at - land + 0.1) / 0.3), smooth((leave + 0.2 - at) / 0.25))
                frame = gamebit.between(frame, gamebit.idle(now, acts), rests)
        air = 1 - rests
        gamebit.draw(p, x + 5 * air * math.sin(now * 0.9), y + 6 * air * math.sin(now * 1.7), frame, k, 1.0, jet=1.1 * air, beat=now,
                     shadow=False)

    # --- the map on paper

    def _rim(self, p: QPainter, view: Look, share: float) -> None:
        """The days round the map."""
        p.save()
        p.setTransform(view.way, True)
        p.setPen(QPen(tinted(INK, 255 * share), 3.2))
        n = self.world.steps
        for k in range(n):
            p.drawLine(QPointF(*polar(k / n, R + 8)), QPointF(*polar(k / n, R + 26)))
        p.fillPath(self._names_round, tinted(INK, 255 * share))
        p.restore()

    @functools.cached_property
    def _names_round(self) -> QPainterPath:
        """The names of the steps along the rim, their feet to the middle in its upper half and away from it below."""
        whole, px, n = QPainterPath(), 31, self.world.steps
        font = look.ui_font(10, True)
        font.setPixelSize(px)
        metrics = QFontMetricsF(font)
        for k, step in enumerate(self.story.steps):
            text = f"{DAYS[step.first.weekday()][:3]} {step.first.day}" if step.first == step.last else span(step)
            text = f"{DAYS[step.first.weekday()][:3]} {step.first.day}" if step.first == step.last else text
            middle = -90 + (k + 0.5) * 360 / n
            low = 0 < middle % 360 < 180
            r = R + 14 + (px * 0.74 if low else 0)
            letters = [(c, metrics.horizontalAdvance(c) + px * 0.06) for c in text]
            run = -sum(w for _, w in letters) / 2
            for c, w in letters:
                off = math.degrees((run + w / 2) / r)
                turn = middle - off if low else middle + off
                run += w
                p = QPainterPath()
                p.addText(QPointF(-metrics.horizontalAdvance(c) / 2, 0), font, c)
                spin = math.radians(turn - 90 if low else turn + 90)
                cos, sin = math.cos(spin), math.sin(spin)
                x, y = r * math.cos(math.radians(turn)), r * math.sin(math.radians(turn))
                whole.addPath(_moved(p, cos, sin, x, y))
        return whole

    def _rows(self) -> list[tuple[str, str, str]]:
        """What the map is made of, which is also what the week was."""
        story, each = self.story, self.world.each
        rows = [("face", count(story.sessions), "session" if story.sessions == 1 else "sessions")]
        if story.between:
            rows.append(("line", count(story.between), "message between them" if story.between == 1 else "messages between them"))
        if story.calls:
            rows.append(("star", count(story.calls), "things done, each a star" if each == 1 else f"things done, a star for every {each}"))
        rows.append(("sum", tokens.human(story.tokens), "tokens in all"))
        return rows

    def _key(self, p: QPainter, x: float, y: float, k: float, share: Callable[[int], float]) -> None:
        story = self.story
        tints = list(dict.fromkeys(f.tint for f in story.cast)) or ["#8f9bc4"]
        tints = (tints * 4)[:4]
        for n, (kind, many, what) in enumerate(self._rows()):
            a = share(n)
            if a <= 0:
                continue
            gx, gy = x - (1 - a) * 24 * k, y + n * 58 * k
            mx, my = gx + 19 * k, gy - 11 * k
            p.setOpacity(a)
            if kind == "face" and story.cast:
                who = next((f for f in story.cast if not f.lead), story.cast[0])
                p.save()
                faces.head(p, QPointF(mx, my), 19 * k, who.cli, who.tint, "working", key=who.key)
                faces.eyes(p, QPointF(mx, my), 19 * k, "working", gaze=(0, 0, 1), smile=1.0, key=who.key)
                p.restore()
            elif kind == "line":
                p.setPen(QPen(QColor(self._tint()), 4 * k))
                p.drawLine(QPointF(mx - 18 * k, my + 8 * k), QPointF(mx + 18 * k, my - 8 * k))
                for j, row in enumerate((".####", "#####", "####.")):  # a message on it, on its way up
                    for i, there in enumerate(row):
                        if there == "#":
                            ink = mixed(self._tint(), INK, (0.18, 0.36, 0.56)[j])
                            p.fillRect(QRectF(mx + (i * 6 - 14.5) * k, my + (j * 6 - 8.5 - (i - 2) * 2.7) * k, 5 * k, 5 * k), ink)
            elif kind == "star":
                for (dx, dy, s), c in zip(((-12, 6, 9), (3, -9, 11), (13, 8, 8), (-3, 14, 6), (-14, -10, 6)), tints + tints[:1], strict=True):
                    p.fillRect(QRectF(mx + (dx - s / 2) * k, my + (dy - s / 2) * k, s * k, s * k), QColor(mixed(c, INK, 0.12)))
            else:
                for i, (c, s) in enumerate(zip(tints, (22, 14, 10, 12), strict=True)):
                    p.fillRect(QRectF(mx + (-18 + i * 10) * k, my + (12 - s) * k, 8 * k, s * k), QColor(mixed(c, INK, 0.08)))
            long = words(p, gx + 58 * k, gy, many, 33 * k, INK)
            words(p, gx + (69 * k) + long, gy, what, 23 * k, SOFT, bold=False)
            p.setOpacity(1.0)

    def _told(self, p: QPainter, size: tuple[int, int], since: float) -> None:
        """The words beside (or under) the map; since: seconds the map has been there."""
        story, (w, h) = self.story, size
        whole = "My week in Space" if story.period == WEEK else "My four weeks in Space"

        def e(when: float) -> float:
            return 255 * smooth((since - when) / 0.45)

        if w > h:
            k, x = w / 1600, 92 * w / 1600
            words(p, x, 118 * k, whole, 27 * k, INK, e(-0.4))
            words(p, x, 152 * k, dates(story), 21 * k, SOFT, e(-0.3), bold=False)
            px, lines = fitted(story.title, 86, 590, 2)
            y = 312 - (86 - px)
            for n, text in enumerate(lines):
                words(p, x - 4 * k, (y + n * 90) * k, text, px * k, INK, e(0.0 + 0.1 * n), track=-1.5 * k)
            y += 90 * (len(lines) - 1) + 60
            small, why = fitted(sentence(story.why), 26, 590, 2, bold=False)
            for n, text in enumerate(why):
                words(p, x, (y + n * 36) * k, text, small * k, INK, e(0.3), bold=False)
            y += 36 * (len(why) - 1) + 108
            self._key(p, x, y * k, k, lambda n: e(0.6 + 0.16 * n) / 255)
            words(p, x, 842 * k, "tabmancer", 23 * k, INK, e(1.4))
        else:
            words(p, 72, 126, whole, 36, INK)
            words(p, w - 72, 126, dates(story), 27, SOFT, bold=False, to="right")
            px, lines = fitted(story.title, 112, w - 148, 1, 60)
            words(p, 72 - px * 0.05, 1372, lines[0], px, INK, track=-2.5)
            small, why = fitted(sentence(story.why), 36, w - 144, 1, 24, bold=False)
            words(p, 72, 1436, why[0], small, INK, bold=False)
            self._key(p, 72, 1534, 1.22, lambda n: 1.0)
            words(p, 72, 1836, "tabmancer", 32, INK)

    def _map(self, p: QPainter, size: tuple[int, int], view: Look, bit: tuple[float, float, float]) -> None:
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        at, stage = self.stops[-1] + 9.0, QRectF(0, 0, *size)
        self._sky(p, view, at, 1.3, stage, R, ())
        self._faces(p, view, at, 1.3, (), True, stage)
        if self.story.names:
            self._crews(p, view)
        self._rim(p, view, 1.0)
        self._told(p, size, 9.0)
        x, y, k = bit
        gamebit.draw(p, x, y, gamebit.idle(1.06, ("wave",)), k, 1.0)

    def _crews(self, p: QPainter, view: Look) -> None:
        """The teams' names under them."""
        for crew in self.story.crews:
            ones = [self.world.ones[i] for i in crew.faces if i < len(self.world.ones)]
            if ones:
                low = max(ones, key=lambda o: o.y)
                x, y = view(low.x, low.y)
                px = max(15.0, 0.62 * self.world.r * view.z)
                words(p, x, y + 1.3 * low.r * view.z + px, crew.name, px, mixed(crew.tint, WHITE, 0.6).name(), to="middle")

    def post(self, p: QPainter) -> None:
        w, h = POST
        self._map(p, POST, Look(0, 0, 780 / 2 / R, 0.703 * w, 0.5 * h), (712, 846, 2.1))

    def tall(self, p: QPainter) -> None:
        w, _ = TALL
        self._map(p, TALL, Look(0, 0, 928 / 2 / R, w / 2, 712), (900, 1850, 2.9))


def _moved(path: QPainterPath, cos: float, sin: float, x: float, y: float) -> QPainterPath:
    return QTransform(cos, sin, -sin, cos, x, y).map(path)


def clear(zones: Sequence[tuple[QRectF, float]], x: float, y: float, r: float = 0.0) -> float:
    """How much may be seen at a place: nothing behind words, all of it a little away from them."""
    least = 1.0
    for box, share in zones:
        dx = max(box.left() - x, x - box.right(), 0.0)
        dy = max(box.top() - y, y - box.bottom(), 0.0)
        if dx < r + 42 and dy < r + 42:
            least = min(least, 1 - share * (1 - smooth((math.hypot(dx, dy) - r - 2) / 40)))
    return least


def sentence(text: str) -> str:
    return text if not text or text[-1] in ".!?" else text + "."


def fitted(text: str, px: float, room: float, most: int, least: float = 40, *, bold: bool = True) -> tuple[float, list[str]]:
    """Words in at most so many lines of that length, smaller if they must be: (their size, the lines)."""
    while True:
        lines = [""]
        for word in text.split():
            longer = f"{lines[-1]} {word}".strip()
            if wide(longer, px, bold) <= room or not lines[-1]:
                lines[-1] = longer
            else:
                lines.append(word)
        if (len(lines) <= most and all(wide(one, px, bold) <= room for one in lines)) or px <= min(least, 18):
            return px, lines[:most]
        px -= 2


def flown(spots: Sequence[tuple[float, float, float, float, bool]], at: float) -> tuple[float, float, float]:
    """Where Bit is on its way: a smooth one, each spot reached at its time; it rests at those it stands at."""
    at = max(spots[0][0], min(spots[-1][0], at))
    i = max(0, min(len(spots) - 2, bisect_right([s[0] for s in spots], at) - 1))
    a, b = spots[i], spots[i + 1]
    long = max(1e-6, b[0] - a[0])
    u = (at - a[0]) / long

    def slope(n: int, axis: int) -> float:
        if n in (0, len(spots) - 1) or spots[n][4]:
            return 0.0
        return (spots[n + 1][axis] - spots[n - 1][axis]) / max(0.05, spots[n + 1][0] - spots[n - 1][0])

    got = [(2 * u ** 3 - 3 * u ** 2 + 1) * a[k] + (u ** 3 - 2 * u ** 2 + u) * slope(i, k) * long
           + (3 * u ** 2 - 2 * u ** 3) * b[k] + (u ** 3 - u ** 2) * slope(i + 1, k) * long for k in (1, 2, 3)]
    return got[0], got[1], max(0.5, got[2])
