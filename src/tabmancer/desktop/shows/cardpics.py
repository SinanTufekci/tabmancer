"""The pictures of the cards: a small scene for each title a week can earn (wraptell.TITLES), 1280 x 720 in pixels of
16. Bit has the week's part in it, with the sessions the card shows.

A scene plays once, from 0 to its `long`, and stays as it is then, alive by `now`; the card in the album shows its end.
The top left stays calm: the week's fact is told there."""

from __future__ import annotations

import functools
import itertools
import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainter

from ...bitart import Effect
from ..bitacts import eyes, hang, reach, up
from ..bitfine import Fine
from .cardkit import (
    CREAM,
    INK,
    Colour,
    Who,
    arc,
    bit,
    blend,
    box,
    boxes,
    cheer,
    ease,
    face,
    fall,
    mix,
    out,
    over,
    part,
    stand,
    tone,
    walk,
)

G, ACROSS, GROUND = 16, 80, 592  # a pixel, how many across, where the ground begins
Cast = Sequence[Who]


@dataclass(frozen=True)
class Scene:
    draw: Callable[[QPainter, float, float, Cast], None]
    long: float = 2.6  # seconds until it has told it
    ink: str = CREAM  # the words' colour on its sky
    before: str = ""  # what is said before the fact...
    told: Callable[[float], float] = lambda t: out((t - 0.3) / 1.0)  # ...and how much of its number is there at t


# --- the land -----------------------------------------------------------------------------------------------------

def bands(p: QPainter, colours: Sequence[Colour], bottom: int = 560) -> None:
    """A sky, a row of the next colour's pixels where two meet."""
    h = math.ceil(bottom / len(colours) / G) * G
    for i, c in enumerate(colours):
        box(p, 0, i * h, 1280, h if i < len(colours) - 1 else 720 - i * h, c)
        if i:
            boxes(p, [QRectF(x * G, i * h - G, G, G) for x in range(i % 2, ACROSS, 2)], c)


@functools.lru_cache(64)
def _ridge(seed: int, base: int, high: int) -> tuple[int, ...]:
    rnd = random.Random(seed)
    a, b, d = rnd.random() * 6, rnd.random() * 6, rnd.uniform(0.09, 0.14)
    return tuple(round((base + high * (0.6 * math.sin(i * d + a) + 0.4 * math.sin(i * d * 2.3 + b))) / G) * G
                 for i in range(4 * ACROSS))


def hills(p: QPainter, seed: int, base: int, high: int, c: Colour, by: float = 0.0) -> None:
    """by: how far they have gone past to the left."""
    first, rest = divmod(by, G)
    ridge = _ridge(seed, base, high)
    many, i = [], 0
    while i <= ACROSS:  # as wide as the ridge stays level
        y, n = ridge[(int(first) + i) % len(ridge)], 1
        while i + n <= ACROSS and ridge[(int(first) + i + n) % len(ridge)] == y:
            n += 1
        many.append(QRectF(i * G - rest, y, n * G, 720 - y))
        i += n
    boxes(p, many, c)


def ground(p: QPainter, c: Colour, tufts: bool = False, by: float = 0.0) -> None:
    box(p, 0, GROUND, 1280, 720 - GROUND, c)
    if tufts:
        boxes(p, [QRectF((x * G - by) % (1296 + 2 * G) - G, GROUND - (G if x % 4 == 0 else G / 2), G, G)
                  for x in range(-3, ACROSS + 3, 3)], c)


def disc(p: QPainter, x: float, y: float, r: int, c: Colour) -> None:
    for j in range(-r, r + 1):
        w = round(math.sqrt(max(0.0, r * r + r * 0.8 - j * j)))
        box(p, x - w * G, round(y / G) * G + j * G, 2 * w * G, G, c)


@functools.lru_cache(16)
def _dots(seed: int, n: int, low: int) -> tuple[tuple[int, int, float], ...]:
    rnd = random.Random(seed)
    return tuple((rnd.randrange(ACROSS) * G + 4, rnd.randrange(low) * G + 4, rnd.random() * 6) for _ in range(n))


def stars(p: QPainter, now: float, much: float = 1.0, seed: int = 5, low: int = 24) -> None:
    if much > 0:
        for x, y, when in _dots(seed, 46, low):
            if y > 230 or x > 1090 or y < 40:  # none behind the words
                box(p, x, y, 8, 8, tone(CREAM, (170 + 70 * math.sin(now * 1.3 + when)) * much))


def some(cast: Cast, most: int) -> list[Who]:
    return list(cast[:most])  # in the order the card gives them: a colour after another


# --- a scene for each title ---------------------------------------------------------------------------------------

WAKES = (1.35, 2.0, 2.65, 3.3)
NIGHT, DAWN = ("#14163a", "#1b1f4b", "#262a5c", "#343467"), ("#35569f", "#5a6bb3", "#e39fae", "#fbd49a")
SEATS = {0: (), 1: (640 - 210,), 2: (430, 850), 3: (200, 430, 850), 4: (200, 430, 850, 1080)}


def _comeback(p: QPainter, t: float, now: float, cast: Cast) -> None:
    """The night they were gone: Bit goes from one to the next, and it gets light."""
    front, behind = some(cast, 4), list(cast[4:8])
    seats = SEATS[len(front)]
    wakes = WAKES[:len(seats)]
    light = sum(ease((t - w) / 0.6) for w in wakes) / len(wakes) if wakes else ease(t / 2)
    bands(p, [blend(a, b, light) for a, b in zip(NIGHT, DAWN, strict=True)])
    stars(p, now, 1 - light)
    disc(p, 640, mix(620, 330, ease(light)), 7, blend("#343467", "#fff1c2", light))
    hills(p, 3, 430, 50, blend("#1d2450", "#a5698f", light))
    for k, (who, x) in enumerate(zip(behind, (315, 965, 82, 1198))):  # the others, further off
        u = t - wakes[k % len(wakes)] - 0.2
        _wakes(p, x, 470, 30, who, u, now, k)
    hills(p, 8, 520, 30, blend("#171c42", "#7d4d7c", light))
    ground(p, blend("#10142f", "#4f3260", light), tufts=True)
    for k, (who, x, w) in enumerate(zip(front, seats, wakes)):
        _wakes(p, x, 540, 60, who, t - w, now, k)
    if not wakes:
        bit(p, 640, 640, 4.2, cheer(now))
        return
    last = wakes[-1] + 0.25
    if t < last:
        spots = [(0.2, -90.0)] + [(w, x + (116 if x < 640 else -116)) for w, x in zip(wakes, seats)]
        x, moving = spots[0][1], False
        for (a, xa), (b, xb) in itertools.pairwise(spots):
            if t >= a:
                x, moving = mix(xa, xb, ease((t - a - 0.12) / (b - a - 0.12))), a + 0.16 < t < b - 0.05
        bit(p, x, 640, 3.5, walk(t * 1.6) if moving else stand(now, right=reach(80, 48), turn=-14, lids=eyes("happy")))
        return
    u = part(t, last, last + 0.7)
    x = mix(seats[-1] + (116 if seats[-1] < 640 else -116), 642, ease(u))
    pose = cheer(now) if u >= 1 else Fine(turn=-30 * (1 - u), knees=0.6, left=up(8), right=up(8), lids=eyes("happy"))
    bit(p, x, 640 - 150 * arc(u), 3.5 + 0.7 * ease(u), pose)


def _wakes(p: QPainter, x: float, y: float, r: float, who: Who, u: float, now: float, k: int) -> None:
    """One that was out, and since u is back."""
    if u <= 0:
        dark = Who(who.cli, blend(who.tint, "#1b1f4b", 0.62).name(), who.lead, who.key)
        face(p, x, y, r, dark, now, "stopped", turn=-14 if k % 2 else 12)
        return
    hop = r * arc(u / 0.5) + r * 0.22 * abs(math.sin(now * 2.6 + k)) * ease((u - 0.5) / 0.6)
    face(p, x, y - hop, r, who, now, glad=1.0, gaze=(0, -0.2))


def _night(p: QPainter, t: float, now: float, cast: Cast) -> None:
    """A town by night: one window after the other goes dark, but not theirs."""
    bands(p, ("#12123a", "#1d1c49", "#2b2760", "#3d3373"))
    stars(p, now, seed=2, low=26)
    y = mix(330, 200, out(t / 2.2))
    disc(p, 1072, y, 5, "#f6e7b4")
    disc(p, 1120, y - G, 4, "#1d1c49")
    rnd, x, late = random.Random(4), 0, 0
    while x < ACROSS:
        w, h = rnd.choice((7, 8, 9)), rnd.randrange(9, 17)
        top = GROUND - h * G
        box(p, x * G, top, w * G, h * G, ("#1b1a45", "#211f50", "#181740")[x % 3])
        for row in range(top + 2 * G, GROUND - 2 * G, 3 * G):
            for col in range(x + 1, x + w - 1, 2):
                late += 1
                if t < 0.3 + rnd.random() * 1.9:
                    box(p, col * G, row, G, G * 1.5, "#f0c46a")
                else:
                    box(p, col * G, row, G, G * 1.5, "#141336")
        x += w
    ground(p, "#100f2c")
    who = some(cast, 4)
    for k, (one, x) in enumerate(zip(who, (210, 400, 880, 1070))):
        face(p, x, 536 - 5 * abs(math.sin(now * 1.7 + k)), 58, one, now)
    sip = ease(math.sin(now * 0.9) * 3 - 1.6)
    bit(p, 640, 660, 5.2, stand(now, prop="mug", prop_at=(66.5, 54.5 - 9 * sip), right=reach(66, 56 - 9 * sip),
                                eyes="half", tilt=-6 * sip))


def _early(p: QPainter, t: float, now: float, cast: Cast) -> None:
    """The sun comes up behind the hills, and they are at it already."""
    day = ease(t / 2.0)
    bands(p, [blend(a, b, day) for a, b in zip(("#3d4a8c", "#6a62a0", "#b07a9e", "#e8a08c"),
                                               ("#6cc3dd", "#a7dcd7", "#f4dfa6", "#f7c08a"), strict=True)])
    disc(p, 960, mix(660, 400, out(t / 2.2)), 8, blend("#f6a56c", "#fbe08a", day))
    for k in range(3):  # birds
        x, y, wing = 780 + k * 90 + 30 * math.sin(now * 0.4) - 60 * (1 - day), 130 + 34 * (k % 2), G * math.sin(now * 6 + k)
        for side in (-1, 1):
            box(p, x + side * 12 - 6, y, 12, 8, "#4a4a72")
            box(p, x + side * 24 - 6, y - wing * 0.6, 12, 8, "#4a4a72")
    hills(p, 11, 480, 46, blend("#3f6b6c", "#6aa77c", day))
    ground(p, blend("#274d50", "#41806a", day), tufts=True)
    for k, (who, x) in enumerate(zip(some(cast, 4), (640, 800, 960, 1120))):
        u = part(t, 0.7 + 0.25 * k, 1.1 + 0.25 * k)
        y = mix(700, 540, over(u))
        if u > 0:
            face(p, x, y - 7 * abs(math.sin(now * 2 + k)), 56, who, now, glad=1.0 if k % 2 else 0.0, gaze=(0.0, -0.4))
    ground(p, blend("#274d50", "#41806a", day))
    s = math.sin(now * 1.4)
    bit(p, 330, 664, 5.2, stand(now, left=up(20 + 6 * s), right=up(12 - 6 * s), lids=eyes("happy" if t > 1.2 else "sleepy")))


CRATES = ((96, 0), (288, 0), (1000, 0), (192, 1), (1000, 1))


def _builder(p: QPainter, t: float, now: float, cast: Cast) -> None:
    """Crate on crate, and someone on each pile."""
    bands(p, ("#f0d9a8", "#ecc98f", "#e6b87c"))
    hills(p, 21, 520, 20, "#d49f6c")
    ground(p, "#8f5a50")
    tints = [who.tint for who in cast] or ["#e9c46a"]
    for k, (x, up_) in enumerate(CRATES):
        high = fall(t - 0.2 - 0.32 * k, 0.32, 0.6)
        if t > 0.2 + 0.32 * k:
            _crate(p, x, GROUND - 176 * (up_ + 1) - 700 * high, tints[k % len(tints)])
    for k, (who, x) in enumerate(zip(some(cast, 2), (280, 1088))):
        u = t - 1.75 - 0.12 * k
        if u > 0:
            face(p, x, 186 - 640 * fall(u, 0.3, 0.5) - 5 * abs(math.sin(now * 2 + k)), 54, who, now, glad=1.0, gaze=(0, 0.2))
    b = math.sin(now * 2.2)
    bit(p, 660, 660, 5.4, stand(now, prop="box", prop_at=(55, 66 + b), left=reach(43, 66 + b), right=reach(67, 66 + b),
                                lids=eyes("happy")))


def _crate(p: QPainter, x: float, y: float, c: Colour) -> None:
    dark = blend(c, "#000000", 0.35)
    box(p, x, y, 176, 176, dark)
    box(p, x + G, y + G, 144, 144, c)
    box(p, x + 72, y + G, 32, 144, blend(c, "#000000", 0.2))


def _marathon(p: QPainter, t: float, now: float, cast: Cast) -> None:
    """One keeps going, past hill after hill, to the ribbon."""
    way = 2300 * ease(t / 2.4)
    bands(p, ("#79c9ee", "#a5dbf0", "#cdebe9"))
    for k in range(4):  # clouds
        x = (k * 420 + 700 - way * 0.12 + now * 6) % 1600 - 200
        box(p, x, 96 + 56 * (k % 2), 160, 32, "#ffffff")
        box(p, x + 32, 80 + 56 * (k % 2), 80, 16, "#ffffff")
    hills(p, 31, 440, 60, "#a3cf9a", way * 0.3)
    hills(p, 32, 510, 36, "#79b36c", way * 0.6)
    ground(p, "#c56b57")
    for k in range(-1, 14):
        box(p, (k * 112 - way) % (14 * 112) - 112, 648, 64, 8, "#e8b09c")
    end = 2020 - way  # how far the ribbon still is
    for x in (720 + end, 1120 + end):
        box(p, x, 240, G, 368, "#f3ead6")
    for i in range(24):
        for j in range(3):
            box(p, 736 + end + i * G, 240 + j * G, G, G, INK if (i + j) % 2 else CREAM)
    runner = cast[0] if cast else Who("claude", "#4db6ac")
    for k, who in enumerate(list(cast[1:4])):  # those who looked on
        face(p, 1290 + end + k * 92, 552 - 16 * abs(math.sin(now * 4 + k)), 38, who, now, glad=1.0, gaze=(-0.6, 0))
    go = 1 - ease((t - 2.0) / 0.5)
    hop = 26 * abs(math.sin(t * 9)) * go + 14 * abs(math.sin(now * 3)) * (1 - go)
    face(p, 640, 530 - hop, 84, runner, now, glad=0.0 if t < 2.2 else 1.0, gaze=(0.8, 0) if t < 2.2 else (0, -0.3), turn=8 * go)
    run = walk(t * 1.7, lids=eyes("focused"))
    bit(p, 300, 664, 4.2, run if go > 0.4 else cheer(now),
        [Effect("dust", 16, 80, 1.6, 0.9 * go), Effect("sweat", 14, 14, 1.2, go)] if go > 0.05 else ())


def _conductor(p: QPainter, t: float, now: float, cast: Cast) -> None:
    """All of them at once, and Bit has the beat."""
    bands(p, ("#3b1d4f", "#53296a", "#6d3a83"))
    _flags(p, now, y=0)
    for side in (-1, 1):  # the curtains
        shut = 1 - ease(t / 0.8)
        for i in range(7):
            x = (i * 32 + shut * 420 * (i + 1) / 7) if side < 0 else 1280 - 32 - i * 32 - shut * 420 * (i + 1) / 7
            box(p, x, 0, 32 + shut * 64, 640 - 16 * (i % 2), ("#8c2f55", "#a53c64")[i % 2])
    ground(p, "#2a1438")
    who = some(cast, 6)
    beat = now * 3.4
    for x in (296, 872):  # what the back row stands on
        box(p, x, 432, 112, 160, "#4a2560")
        box(p, x, 432, 112, G, "#7d4a96")
    seats = ((352, 384), (928, 384), (300, 530), (980, 530), (450, 530), (830, 530))
    for k, (one, (x, y)) in enumerate(zip(who, seats)):
        u = part(t, 0.7 + 0.16 * k, 1.0 + 0.16 * k)
        if u > 0:
            r = (46 if y < 500 else 56) * over(u)
            face(p, x, y - 16 * abs(math.sin(beat + (k % 2) * math.pi / 2)), r, one, now, glad=1.0 if k % 2 else 0.0,
                 gaze=(0.5 if x < 640 else -0.5, 0.2))
    box(p, 544, 576, 192, 96, "#7a4a35")
    box(p, 544, 576, 192, G, "#a5684a")
    s = math.sin(beat)
    bit(p, 640, 580, 4.2, stand(now, left=up(32 + 16 * s), right=up(32 - 16 * s), eyes="focused", tilt=3 * s))


def _flags(p: QPainter, now: float, y: int = 128, colours: Sequence[str] = ("#d48fc0", "#e9c46a", "#4db6a8", "#f3ead6")) -> None:
    for i in range(20):
        box(p, i * 64 + 8, y + 8 + 8 * (i % 2) + 4 * math.sin(now * 2 + i * 0.7), 40, 40, colours[i % 4])
    box(p, 0, y, 1280, 8, "#2a1438")


def _weekend(p: QPainter, t: float, now: float, cast: Cast) -> None:
    """At the beach, a ball in the air."""
    bands(p, ("#f39ab0", "#f7b9b0", "#fbd8b8"), 440)
    disc(p, 1010, 330, 6, "#fff0c0")
    for j, c in enumerate(("#3f8fae", "#4ba3bd", "#62b8c8")):
        box(p, 0, 400 + j * 64, 1280, 80, c)
        for i in range(-1, 9):
            box(p, i * 176 + (j % 2) * 80 + 30 * math.sin(now * 0.8 + j * 1.7), 416 + j * 64, 64, 8, "#a9dbe0")
    box(p, 0, 576, 1280, 144, "#f0d39c")
    for i in range(0, ACROSS, 5):
        box(p, (i + i % 3) * G, 640 + 32 * (i % 2), G, 8, "#dcb87c")
    box(p, 188, 300, 12, 300, CREAM)  # a parasol
    for j in range(5):
        for i in range(-2 - j, 3 + j):
            box(p, 178 + i * 32, 256 + j * G, 32, G, "#d9536f" if i % 2 else CREAM)
    who = some(cast, 4)
    spots = [x for x, _ in zip((420, 860, 1060, 240), who)]
    for k, (one, x) in enumerate(zip(who, spots)):
        u = part(t, 0.3 + 0.2 * k, 0.8 + 0.2 * k)
        y = 556 - 340 * fall(u * 0.9, 0.4) if u < 1 else 556
        if u > 0:
            face(p, x, y - 12 * abs(math.sin(now * 3 + k * 1.3)), 58, one, now, glad=1.0, gaze=(0, -0.6))
    u = (now * 0.55) % 1.0  # from the first to Bit and back
    a, b = (420, 640) if int(now * 0.55) % 2 else (640, 420)
    if t > 1.2:
        x, y = mix(a, b, u), 400 - 150 * arc(u)
        for dx, dy, w, h, c in ((-24, -8, 48, 16, CREAM), (-16, -24, 32, 16, "#d9536f"), (-16, 8, 32, 16, "#d9536f")):
            box(p, x + dx, y + dy, w, h, c)
    bit(p, 640, 672, 4.6, cheer(now * 0.7))


def _quiet(p: QPainter, t: float, now: float, cast: Cast) -> None:
    """Snow, and everyone asleep."""
    bands(p, ("#7f9cc4", "#9fb9d6", "#c3d5e2"))
    hills(p, 41, 470, 50, "#dfe9ea")
    for k, x in enumerate((130, 1010, 1170)):  # firs
        for j in range(7):
            w = 1 + j - (j // 3)
            box(p, x + 40 - w * G, 330 + 24 * (k % 2) + j * 32, 2 * w * G, 32, ("#3f6b68", "#4a7a74")[j % 2])
            if j % 3 == 0:
                box(p, x + 40 - w * G, 330 + 24 * (k % 2) + j * 32, 2 * w * G, 8, "#ffffff")
    ground(p, "#c4d6dc", tufts=True)
    for k, (who, x) in enumerate(zip(some(cast, 2), (380, 880))):
        face(p, x, 548 + 3 * math.sin(now * 1.3 + k), 56, who, now, "idle", turn=-6 if k else 6)
        box(p, x - 32, 488 + 3 * math.sin(now * 1.3 + k), 64, 12 * ease(t / 2), "#ffffff")
    zs = [Effect("z", 84 + 7 * v, 16 - 26 * v, 1.0 + v, arc(v)) for v in ((now * 0.35 + k / 3) % 1.0 for k in range(3))]
    b = math.sin(now * 1.3)
    bit(p, 630, 660, 5.4, stand(now, sitting=True, eyes="closed", lids=eyes("closed"), tilt=8 + 1.5 * b), zs)
    for x, y, when in _dots(9, 60, 45):
        down = (y + (now * 34 + when * 90)) % 740 - 10
        if down > 220 or x > 1000:
            box(p, x + 14 * math.sin(now * 0.7 + when), down, 8, 8, "#ffffff")


def _between(p: QPainter, t: float, now: float, cast: Cast) -> None:
    """Two hills with a valley between: what they say to one another flies over Bit's head."""
    bands(p, ("#1f3a5f", "#2f5a80", "#4c86a0", "#8fc1b8"))
    hills(p, 51, 500, 24, "#2f6b74")
    for x, w, h in ((0, 24, 12), (0, 19, 14), (56, 24, 12), (61, 19, 14)):
        box(p, x * G, GROUND - (h - 6) * G, w * G, 400, "#24535f")
    ground(p, "#1d434f")
    left, right = [who for k, who in enumerate(some(cast, 6)) if k % 2 == 0], [who for k, who in enumerate(some(cast, 6)) if k % 2]
    if not right:
        right = [Who("agy", "#d48fc0", key="r")]
    beat = now * 1.1
    for side, these in ((-1, left), (1, right)):
        for k, who in enumerate(these[:3]):
            x = 640 + side * (330 + 112 * k)
            tells = arc(((beat + (0 if side < 0 else 0.5)) % 1.0) * 2.5) if k == 0 else 0
            u = part(t, 0.1 + 0.15 * k, 0.45 + 0.15 * k)
            face(p, x, 432 - 14 * tells, (56 if k == 0 else 46) * over(u), who, now, glad=tells,
                 gaze=(-side * 0.9, -0.2))
    much = ease((t - 0.5) / 0.6)
    a, b = (left[0].tint if left else "#4db6a8"), right[0].tint
    for j in range(4):
        v = (beat + j / 4) % 1.0
        way = j % 2
        x = mix(330, 950, v if way == 0 else 1 - v)
        for q in range(3):
            w = max(0.0, v - 0.035 * q)
            s = (22 - q * 6) * much
            x = mix(330, 950, w if way == 0 else 1 - w)
            box(p, round((x - s / 2) / 4) * 4, round((390 - (130 + 50 * way) * arc(w) - s / 2) / 4) * 4, s, s,
                CREAM if q == 0 else (a, b)[way])
    s = math.sin(beat * 2 * math.pi)
    bit(p, 640, 664, 4.6, stand(now, turn=26 * s, look=(0, -2), lids=eyes("wide"), left=hang(16), right=hang(16)))


def _record(p: QPainter, t: float, now: float, cast: Cast) -> None:
    """To the top, and a flag on it."""
    bands(p, ("#2d5f9a", "#4f8cc0", "#8fc0dc", "#cfe3e6"))
    for k in range(3):
        x = (k * 520 + 260 + now * 7) % 1560 - 200
        box(p, x, 420 + 48 * (k % 2), 192, 32, "#e9f3f3")
        box(p, x + 48, 404 + 48 * (k % 2), 96, 16, "#e9f3f3")
    for i in range(40):  # the mountain, in steps
        h = 22 - abs(i - 20) if abs(i - 20) > 1 else 21
        if h > 0:
            x = 860 + (i - 20) * 32
            box(p, x, 720 - h * 22 - 30, 32, h * 22 + 30, "#6d6a8c" if i < 20 else "#5a5778")
            if h > 14:
                box(p, x, 720 - h * 22 - 30, 32, (h - 13) * 14, "#ffffff" if i < 20 else "#dfe6f0")
    u = ease(t / 1.9)
    step = u * 16
    i = 4 + step
    x, y = 860 + (i - 20) * 32 + 16, 720 - (22 - abs(i - 20)) * 22 - 30 + 22
    if u < 1:
        y -= 14 * abs(math.sin(step * math.pi))
        bit(p, x, y, 2.9, walk(t * 1.6, lids=eyes("focused")))
    else:
        box(p, 916, 96, 10, 146, CREAM)
        tint = cast[0].tint if cast else "#e9c46a"
        grow = over(part(t, 1.95, 2.25))
        for j in range(4):
            for k in range(5):
                box(p, 926 + k * 22 * grow, 100 + j * 16 + 5 * math.sin(now * 5 - k * 0.9), 23 * grow, 16, tint)
        bit(p, 860, 242, 2.9, cheer(now, right=reach(86, 40)))
    for k, who in enumerate(some(cast, 3)):  # on their way up
        i = 12.5 - k * 3.4
        v = ease((t - 0.4) / 1.8)
        i -= 7 * (1 - v)
        face(p, 860 + (i - 20) * 32 + 16, 720 - (i + 2) * 22 - 66 - 6 * abs(math.sin(now * 3 + k)), 34, who, now,
             glad=1.0 if v >= 1 else 0.0, gaze=(0.6, -0.6))


def _regular(p: QPainter, t: float, now: float, cast: Cast) -> None:
    """Seven stones over the water, one a day, and not one left out."""
    bands(p, ("#274b7a", "#3c78a0", "#72b1b8", "#cfe0b4"))
    hills(p, 61, 470, 40, "#4f8d7c")
    box(p, 0, 540, 1280, 180, "#2d6a86")
    for i in range(12):
        box(p, i * 112 + 24 * math.sin(now * 0.9 + i * 1.9), 688 - 24 * (i % 2), 48, 8, "#5fa3b4")
    who = some(cast, 4)
    for k, (one, x) in enumerate(zip(who, (470, 600, 730, 860))):
        face(p, x, 446 - 8 * abs(math.sin(now * 2.2 + k)), 44, one, now, glad=1.0 if t > 2.2 else 0.0, gaze=(0, 0.6))
    tints = [one.tint for one in cast] or ["#e9c46a"]
    at = min(6.0, max(-1.0, (t - 0.35) / 0.27 - 1))
    for k in range(7):
        x, on = 88 + k * 172, at >= k - 0.05
        dip = 8 * arc((at - k + 0.05) / 1.2) if on else 0
        box(p, x, 616 + dip, 128, 48, blend("#54707c", "#000000", 0.25) if not on else blend(tints[k % len(tints)], "#000000", 0.3))
        box(p, x, 600 + dip, 128, 32, "#6f8d98" if not on else tints[k % len(tints)])
    k = math.floor(at)
    v = at - k
    x = 152 + (k + ease(v)) * 172
    pose = Fine(turn=24, knees=0.6 * arc(v), left=up(4), right=up(4), lids=eyes("happy")) if at < 6 else cheer(now, turn=-16)
    bit(p, x, 606 - 90 * arc(v), 2.9, pose)


def _explorer(p: QPainter, t: float, now: float, cast: Cast) -> None:
    """In a boat, a map in its hands: to look, and to leave everything as it was."""
    bands(p, ("#1f6f8c", "#3a9bab", "#83c9b8", "#e9dca4"), 470)
    disc(p, 1090, 250, 4, "#fff0c0")
    far = 220 * ease(t / 2.6)
    for x, w in ((980 - far * 0.5, 14), (150 - far * 0.3, 9)):  # islands
        for j in range(4):
            box(p, x + j * G, 464 - j * G, (w - 2 * j) * G, G, ("#d9b36c", "#5f9a5c", "#4f8a52", "#4f8a52")[j])
        box(p, x + w * 8, 330, G, 96, "#7a5136")
        for i in range(-3, 4):
            box(p, x + w * 8 + i * G, 320 + abs(i) * 12, G, G, "#3f7d4c")
    box(p, 0, 480, 1280, 240, "#2b7f93")
    roll = math.sin(now * 1.5)
    x0 = mix(-460, 0, ease(t / 2.0))
    y = 560 + 5 * roll
    who = some(cast, 4)
    for k, (one, dx) in enumerate(zip(who, (330, 440, 850, 950))):
        face(p, x0 + dx, y - 52 + 3 * math.sin(now * 2 + k), 46, one, now, gaze=(math.sin(now * 0.7 + k), -0.2), smile=0.6)
    b = 2 * roll
    bit(p, x0 + 640, y + 20, 4.6, stand(now, prop="clipboard", prop_at=(55, 62), left=reach(44, 64), right=reach(66, 64),
                                        look=(3 * math.sin(now * 0.7), 1), tilt=b))
    for j, (left, wide_) in enumerate(((16, 48), (17, 46), (19, 42), (21, 38))):
        box(p, x0 + left * G, y - 16 + j * G * 1.5, wide_ * G, G * 1.5, ("#e8a35c", "#b5633f", "#9c5236", "#85442e")[j])
    for j in range(3):
        for i in range(-1, 13):
            box(p, i * 112 + 56 * (j % 2) - (now * 14 + far) % 112, 624 + j * 32, 56, 8, "#6cbcc4")
    box(p, 0, 640, 1280, 80, tone("#2b7f93", 140))


PICTURES: dict[str, Scene] = {
    "The Comeback Kid": Scene(_comeback, 4.4, before="They were all gone.",
                              told=lambda t: sum(t >= w for w in WAKES) / len(WAKES)),
    "The Conductor": Scene(_conductor, 2.6),
    "The Go-Between": Scene(_between, 2.2),
    "The Marathoner": Scene(_marathon, 3.0, INK),
    "The Night Owl": Scene(_night, 2.8),
    "The Early Bird": Scene(_early, 2.6, INK),
    "The Weekend Warrior": Scene(_weekend, 2.2, INK),
    "The Record Breaker": Scene(_record, 2.8),
    "The Regular": Scene(_regular, 2.9),
    "The Quiet One": Scene(_quiet, 2.4, INK),
    "The Builder": Scene(_builder, 2.8, INK),
    "The Explorer": Scene(_explorer, 2.8),
}


def of(title: str) -> Scene:
    return PICTURES.get(title, PICTURES["The Builder"])

