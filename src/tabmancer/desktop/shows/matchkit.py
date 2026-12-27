"""What The Match is drawn with (match.py): the stands and their crowd, the grass from the side and from above, the goal,
the ball, the players on their two short legs, last week's side, and what a broadcast lays over it."""

from __future__ import annotations

import functools
import math
from collections.abc import Sequence
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPen, QPolygonF

from .cardkit import (
    CREAM,
    Colour,
    Who,
    arc,
    blend,
    box,
    boxes,
    ease,
    face,
    held,
    mix,
    out,
    pix,
    said_wide,
    say,
    tone,
    wide,
)

NIGHT, STAND, STEP, INK, LINE = "#141a33", "#232b4d", "#1b2240", "#1d2036", "#e9f3df"
GRASS, GRASS_2, SHADE = "#2f8a57", "#379861", "#123c28"
RED, GOLD, US, THEM, PALE, STEEL = "#e0605a", "#f0c25a", "#4db6ac", "#8b90a3", "#b9bfd0", "#39416a"
CROWD = ("#4db6ac", "#a08ce0", "#e8c268", "#4fc3f7", "#d48fbd", "#f3ead6")
SEAT, ROW = 34, 30  # how far apart they sit, along and up

BALL = ("..bbb..", ".bbabb.", "bbaaabb", "bbbabbb", "babbbab", ".aabaa.", "..bbb..")
CUP = ("ggggggggg", "g.ggwgg.g", "g.ggwgg.g", ".gggwggg.", "..ggggg..", "...ggg...", "....g....", "..iiiii..", "..iiiii..")


def chance(n: float) -> float:
    """The same number between 0 and 1 for the same n."""
    return (math.sin(n * 127.1 + 311.7) * 43758.5453) % 1


# --- pictures of squares --------------------------------------------------------------------------------------------


@functools.lru_cache(32)
def _squares(rows: tuple[str, ...], turn: int) -> tuple[tuple[str, tuple[tuple[float, float], ...]], ...]:
    by: dict[str, list[tuple[float, float]]] = {}
    for j, row in enumerate(rows):
        for i, c in enumerate(row):
            if c != ".":
                u, v = i - (len(row) - 1) / 2, j - (len(rows) - 1) / 2
                for _ in range(turn):
                    u, v = -v, u
                by.setdefault(c, []).append((u - 0.5, v - 0.5))
    return tuple((c, tuple(at)) for c, at in by.items())


def art(p: QPainter, rows: tuple[str, ...], x: float, y: float, s: float, tones: dict[str, str], turn: int = 0) -> None:
    """A picture with its middle at (x, y), its squares s wide, turned by quarters."""
    for c, at in _squares(rows, turn % 4):
        boxes(p, [QRectF(x + u * s, y + v * s, s + 0.2, s + 0.2) for u, v in at], tones[c])


def ball(p: QPainter, x: float, y: float, rolled: float, s: float = 4.0, ground: float | None = None) -> None:
    """rolled: how many quarters it has turned; ground: where its shadow lies."""
    if ground is not None:
        k = max(0.3, 1 - (ground - y) / 260) * s / 4
        box(p, x - 13 * k, ground + 9, 26 * k, 6, tone(SHADE, 150))
    art(p, BALL, x, y, s, {"a": INK, "b": "#ffffff"}, int(rolled))


def cup(p: QPainter, x: float, y: float, s: float) -> None:
    art(p, CUP, x, y, s, {"g": GOLD, "w": "#fff3c9", "i": "#8d5a3a"})


# --- who plays --------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Clock:
    """Who a week plays against that has none before it: an alarm clock."""

    key: str = ""


Player = Who | Clock


def head(p: QPainter, x: float, y: float, r: float, one: Player, now: float, state: str = "working", *, turn: float = 0.0,
         glad: float = 0.0, gaze: tuple[float, float] = (0.0, 0.0)) -> None:
    if isinstance(one, Who):
        face(p, x, y, r, one, now, state, turn=turn, glad=glad, gaze=gaze)
        return
    with held(p):
        p.translate(x, y)
        p.rotate(turn + 5 * math.sin(now * 23) * (now % 3.1 < 0.5))  # now and then it rings
        k = r / 10
        for side in (-1, 1):
            box(p, side * 6.4 * k - 3 * k, -12 * k, 6 * k, 4 * k, PALE)
        box(p, -1 * k, -13 * k, 2 * k, 4 * k, PALE)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(tone(THEM))
        p.drawEllipse(QPointF(0, 0), r, r)
        p.setBrush(tone(CREAM))
        p.drawEllipse(QPointF(0, 0), r * 0.78, r * 0.78)
        for q in range(4):
            with held(p):
                p.rotate(90 * q)
                box(p, -0.5 * k, -7.2 * k, k, 1.6 * k, INK)
        for angle, long, broad in ((now * 40, 5.6, 1.1), (now * 40 / 12 + 60, 3.8, 1.5)):
            with held(p):
                p.rotate(angle)
                box(p, -broad / 2 * k, -long * k, broad * k, long * k, INK)


def player(p: QPainter, x: float, foot: float, r: float, one: Player, now: float, *, run: float = 0.0, high: float = 0.0,
           turn: float = 0.0, state: str = "working", glad: float = 0.0, gaze: tuple[float, float] = (0.0, 0.0),
           lie: float = 0.0, shade: bool = True) -> None:
    """A head on two short legs; foot: where it stands, high: how far over it, run: how fast the legs go, lie: 1 is flat
    on the grass."""
    if shade:
        box(p, x - r * 0.75, foot - 4, r * 1.5, 8, tone(SHADE, 150))
    y, step = foot - high, math.sin(now * 17) * run
    if lie < 0.5:
        shirt, k = blend(one.tint if isinstance(one, Who) else THEM, INK, 0.35), r / 46
        for side, v in ((-1, step), (1, -step)):
            lift = max(0.0, v) * 9 * k
            box(p, x + side * r * 0.36 - 6 * k + 7 * v * k, y - 24 * k - lift, 12 * k, 18 * k, shirt)
            box(p, x + side * r * 0.36 - 7 * k + 9 * v * k, y - 9 * k - lift, 18 * k, 9 * k, CREAM)
    head(p, x, y - r * 1.25 - abs(step) * 4 + lie * r * 0.5, r, one, now, state, turn=turn, glad=glad, gaze=gaze)


# --- the ground --------------------------------------------------------------------------------------------------------


@functools.lru_cache(4096)
def _seat(i: int, j: int) -> tuple[float, int, bool]:
    n = i * 31 + j * 977
    return chance(n), int(chance(n + 5) * len(CROWD)), chance(n + 9) > 0.55


@functools.lru_cache(512)
def _coat(c: int, j: int, mad: int) -> Colour:
    return blend(CROWD[c], NIGHT, max(0.2, 0.62 - 0.035 * min(j, 8) - 0.012 * mad))


def crowd(p: QPainter, now: float, w: float, mad: float = 0.0, cam: float = 0.0, top: float = 0.0, rows: int = 9) -> None:
    """Rows of squares with eyes; mad: 0 they sit, 1 they are on their feet with their arms up."""
    box(p, 0, 0, w, top + 60, NIGHT)
    coats: dict[tuple[int, int], list[QRectF]] = {}
    seen: list[QRectF] = []
    for j in range(rows):
        y0 = top + 26 + j * ROW
        box(p, 0, y0 + 14, w, ROW, STAND if j % 2 else STEP)
        shift = cam * 0.35 + (j % 2) * SEAT / 2
        for i in range(int(shift // SEAT) - 1, int((shift + w) // SEAT) + 2):
            seat, coat, arms = _seat(i, j)
            if seat < 0.1:
                continue  # nobody sits here
            hop = abs(math.sin(now * (7 + 3 * seat) + seat * 60)) * 15 * mad + max(0.0, math.sin(now * 2.4 - i * 0.22)) ** 8 * 7
            x, y = i * SEAT - shift + 4, y0 - hop
            row = coats.setdefault((j, coat), [])
            row.append(QRectF(x, y, 20, 22))
            if arms and mad > 0.4:
                row += [QRectF(x - 6, y - 3, 4, 13), QRectF(x + 22, y - 3, 4, 13)]
            seen += [QRectF(x + 5, y + 7, 3, 5), QRectF(x + 12, y + 7, 3, 5)]
    for (j, coat), many in coats.items():  # row after row: the ones in front last
        boxes(p, many, _coat(coat, j, round(mad * 10)))
    boxes(p, seen, tone(INK, 190))


def grass(p: QPainter, w: float, h: float, cam: float, y: float) -> None:
    for k in range(int(cam // 160) - 1, int((cam + w) // 160) + 2):
        box(p, k * 160 - cam, y, 160, h - y, GRASS if k % 2 else GRASS_2)


def boards(p: QPainter, w: float, y: float, words: str, now: float, cam: float = 0.0, quiet: float = 0.0, s: float = 4.0) -> None:
    """The boards along the grass, the week's figures running through them; quiet: 1 they are dark."""
    high = 13.5 * s
    box(p, 0, y - high, w, high, INK)
    box(p, 0, y - high, w, s, "#3b4470")
    if quiet >= 1:
        return
    long = wide(words, s) + s
    with held(p):
        p.setClipRect(QRectF(0, y - high + s, w, high - 2 * s), Qt.ClipOperation.IntersectClip)
        x = -((now * 90 + cam) % long)
        while x < w:
            pix(p, x, y - high + 3.3 * s, words, s, blend(GOLD, INK, quiet))
            x += long


def pitch(p: QPainter, w: float, h: float, words: str, now: float, cam: float = 0.0, y: float = 330, quiet: float = 0.0) -> None:
    """The grass from the side."""
    grass(p, w, h, cam, y)
    boards(p, w, y, words, now, cam, quiet)
    box(p, 0, y + 14, w, 5, LINE)


def above(p: QPainter, w: float, h: float, area: QRectF, near: bool = True) -> None:
    """The pitch from above, its lines round `area`. near: the end nearest to the left has its box too."""
    grass(p, w, h, 0, 0)
    pale, x, y, long, high = tone(LINE, 150), area.x(), area.y(), area.width(), area.height()
    for at in (y, y + high):
        box(p, x, at, long, 5, pale)
    for at in (x, x + long / 2, x + long):
        box(p, at, y, 5, high, pale)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(pale, 5))
    p.drawEllipse(QPointF(x + long / 2 + 2, y + high / 2 + 2), 84, 84)
    p.setPen(Qt.PenStyle.NoPen)
    for side in (-1, 1) if near else (1,):
        edge = x if side < 0 else x + long
        inner = edge - side * 128
        for at in (y + high * 0.25, y + high * 0.75):
            box(p, min(edge, inner), at, 128, 5, pale)
        box(p, inner, y + high * 0.25, 5, high * 0.5 + 5, pale)


def goal(p: QPainter, x: float, foot: float, hit: float = -1.0, at: float = 0.0) -> None:
    """The goal from the side; hit: seconds since the ball went into its net, `at` high."""
    high, deep = 214.0, 118.0

    def pushed(v: float, u: float) -> float:
        if hit < 0:
            return 0.0
        swings = 34 * math.exp(-hit * 3.2) * math.cos(hit * 15)
        return swings * math.exp(-(((v * high - at) / 60) ** 2)) * math.sin(math.pi * min(1.0, u + 0.15))

    net = []
    for i in range(8):
        for j in range(12):
            u, v = i / 7, j / 11
            left, up = x + 8 + deep * u * (1 - 0.35 * v) + pushed(v, u), foot - high * v
            net += [QRectF(left, up, 3, high / 11), QRectF(left, up, deep / 7, 3)]
    boxes(p, net, tone(CREAM, 105))
    box(p, x + 8, foot - high + 4, 3, high, PALE)
    boxes(p, [QRectF(x, foot - high - 6, 11, high + 10), QRectF(x, foot - high - 6, 90, 10)], "#ffffff")


def mast(p: QPainter, x: float, lit: float, y: float = 0.0) -> None:
    """A floodlight; lit: 0 to 1."""
    box(p, x - 5, y + 60, 10, 260, STEEL)
    box(p, x - 62, y + 14, 124, 64, STEEL)
    boxes(p, [QRectF(x - 54 + 28 * i, y + 20 + 19 * j, 22, 14) for i in range(4) for j in range(3)], blend("#565f8c", "#fff6d8", lit))


# --- what a broadcast lays over it ----------------------------------------------------------------------------------


def tag(p: QPainter, words: str, u: float = 1.0, day: str = "") -> None:
    """At the top left: what is shown, and its day where one is known."""
    s = 4.0
    first, second = wide(words, s) + 40, wide(day, s) + 40 if day else 0.0
    with held(p):
        p.translate(-(first + second + 60) * (1 - out(u)), 0)
        box(p, 32, 28, first, 56, GOLD)
        pix(p, 52, 42, words, s, INK)
        if day:
            box(p, 32 + first, 28, second, 56, INK)
            pix(p, 52 + first, 42, day, s, CREAM)


def scores(p: QPainter, x: float, y: float, day: str, ours: str, theirs: str, ahead: bool, sides: tuple[str, str], hop: float = 0.0) -> None:
    """The score as a broadcast has it, its middle at x; no theirs: ours alone."""
    s, day_wide = 5.0, max(124.0, wide(day, 5) + 40)
    cells = [(day_wide, GOLD, day, INK), (wide(sides[0], 4) + 32, US, sides[0], INK), (190.0, US if ahead else STEEL, ours, INK if ahead else CREAM)]
    if theirs:
        cells += [(190.0, STEEL if ahead else "#2b3154", theirs, "#d5d9e6"), (wide(sides[1], 4) + 32, THEM, sides[1], INK)]
    x -= sum(cell[0] for cell in cells) / 2
    box(p, x - 6, y - 6, sum(cell[0] for cell in cells) + 12, 80, INK)
    for k, (w, ground, words, ink) in enumerate(cells):
        box(p, x, y, w, 68, ground)
        size = 4.0 if k in (1, 4) else s
        pix(p, x + w / 2, y + 34 - 3.5 * size - (hop if k == 2 else 0), words, size, ink, "c", most=w - 16)
        x += w


def plate(p: QPainter, x: float, y: float, number: str, words: str, s: float = 13.0, most: float = 620.0, swell: float = 0.0) -> None:
    """A number and what it counts, its middle at x."""
    long = min(most, max(376.0, wide(number, s) + 90, said_wide(words, 24) + 60))
    box(p, x - long / 2, y, long, 158, tone(INK, 238))
    box(p, x - long / 2, y, long, 6, GOLD)
    k = s * (1 + 0.1 * swell)
    pix(p, x, y + 62 - 3.5 * k, number, k, GOLD, "c", most=long - 40)
    say(p, x, y + 138, words, 24, CREAM, "c", most=long - 40)


def wipe(p: QPainter, u: float, w: float, h: float) -> None:
    """Slanted bars that cross the picture, u from 0 to 1; in the middle of it nothing else is seen."""
    if not 0 < u < 1:
        return
    p.setPen(Qt.PenStyle.NoPen)
    left = mix(-2010, w + 260, ease(u))
    for x, broad, c in ((0, 122, US), (120, 122, CREAM), (240, 1562, INK), (1800, 122, GOLD)):
        a = left + x - 120
        p.setBrush(tone(c))
        p.drawPolygon(QPolygonF([QPointF(a, h), QPointF(a + broad, h), QPointF(a + broad + 170, 0), QPointF(a + 170, 0)]))


def confetti(p: QPainter, t: float, w: float, h: float, n: int = 90) -> None:
    by: dict[int, list[QRectF]] = {}
    for i in range(n):
        u = t - chance(i) * 0.5
        if u <= 0:
            continue
        y = (170 + 160 * chance(i + 3)) * u
        y = y % (h + 60) - 30  # it goes on for as long as they stand there
        x = w * chance(i + 7) + 24 * math.sin(u * 3 + i)
        by.setdefault(i % 5, []).append(QRectF(x, y, 10, 10 * abs(math.cos(u * 5 + i)) + 2))
    for c, many in by.items():
        boxes(p, many, CROWD[c])


SHOUT = 1.45  # seconds till the letters are gone again


def shout(p: QPainter, u: float, w: float, words: str = "GOAL!", y: float = 130, s: float = 26) -> None:
    """Letters thrown on one after the other, u seconds ago; then they fly off."""
    if not 0 < u < SHOUT:
        return
    x0, gone = w / 2 - wide(words, s) / 2, ease((u - 1.15) / 0.3) * w * 0.8
    for i, c in enumerate(words):
        v = u - 0.05 * i
        if v <= 0:
            continue
        k = s * (1 + 1.6 * max(0.0, 1 - v / 0.12))
        x = x0 + i * 6 * s + 2.5 * s - gone * (1 if i % 2 else -1)
        top = y - 16 * abs(math.sin(v * 9 - i * 0.6)) * math.exp(-v * 1.2) - (k - s) * 3.5
        pix(p, x + 8, top + 8, c, k, INK, "c")
        pix(p, x, top, c, k, GOLD if i % 2 else CREAM, "c")


def podium(p: QPainter, x: float, foot: float, w: float, h: float, place: int, rise: float = 0.0) -> None:
    first = place == 1
    box(p, x - w / 2 - 10, foot + 16 + rise, w + 20, 10, tone(SHADE, 150))
    box(p, x - w / 2, foot - h + rise, w, h + 20, US if first else STEEL)
    box(p, x - w / 2, foot - h + rise, w, 10, "#a5ddd6" if first else "#565f8c")
    s = w / 20 if first else w / 30
    pix(p, x, foot + 15 - h / 2 - 3.5 * s + rise, str(place), s, INK if first else PALE, "c")


def rows_of(n: int) -> tuple[int, ...]:
    """How n of them stand, from their own goal on: 11 are 1-4-3-3."""
    return {0: (), 1: (1,), 2: (1, 1), 3: (1, 2), 4: (1, 2, 1), 5: (1, 2, 2), 6: (1, 2, 2, 1), 7: (1, 2, 2, 2), 8: (1, 3, 2, 2),
            9: (1, 3, 3, 2), 10: (1, 3, 3, 3)}.get(n, (1, 4, 3, 3))


def places(rows: Sequence[int], area: QRectF) -> list[tuple[float, float]]:
    """Where each stands, those in front first."""
    out_ = []
    for k in range(len(rows) - 1, -1, -1):
        many, x = rows[k], area.x() + area.width() * (k + 0.5) / len(rows)
        for j in range(many):
            v = (j + 0.5) / many
            out_.append((x + 26 * (abs(v - 0.5) * 2 - 0.5) * (many > 2), area.y() + area.height() * v))
    return out_


def hop(now: float, k: float, much: float = 30.0) -> float:
    """A jump for joy now and then, each at a time of its own."""
    return much * arc((now * 1.5 + k * 0.4) % 1.3)
