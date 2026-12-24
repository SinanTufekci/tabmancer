"""Your own message in the Space: your dot goes to pieces, the squares fly to the receiver and put a small picture
together over its head (a heart, a tick, a smile, by turns), which drops into it. An answer to a question is always
the tick, and drops into the question's bubble; a permission given is a smaller tick, one refused a small cross that
only stands there a moment.

All of it is a picture of its time: squares() says where each square is so long after the start, from where you are,
where the picture stands and what it drops into, in screen pixels. Nothing here is scaled with the zoom.
"""

from __future__ import annotations

import functools
import math
from collections.abc import Callable
from typing import NamedTuple

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QPainter

from . import look
from .paint import clamp, ease_out

Point = tuple[float, float]

HEART = (".#.#.", "#####", "#####", ".###.", "..#..")
TICK = ("....#", "...##", "#.##.", "###..", ".#...")
SMILE = (".#.#.", ".#.#.", ".....", "#...#", ".###.")
CROSS = ("#...#", ".#.#.", "..#..", ".#.#.", "#...#")
TURNS = (HEART, TICK, SMILE)

CELL, SMALL = 8.0, 5.0  # a square of the picture, in pixels; a permission's
BURST = 0.12  # seconds your dot takes to go to pieces
STANDS, FALLS = 1.02, 1.42  # when a wave goes through the picture, and when it starts to drop...
DROP = 0.2  # ...for so long: then it is in
LANDS = FALLS + DROP
MEETS = 1.6  # its head takes it from here
FELT = 1.1  # seconds after it its head is glad of it
CALM_FALLS = 0.9  # calm motion: it comes up over the head, stands, drops
CALM_LANDS = CALM_FALLS + DROP
WHITE, SHADE = QColor("#ffffff"), QColor("#c3c8d6")  # the lowest row of a picture is a shade darker


def quick(x: float) -> float:
    """Slow, fast, slow (the way a square flies)."""
    x = clamp(x)
    return 2 * x * x if x < 0.5 else 1 - 2 * (1 - x) * (1 - x)


def hump(t: float, a: float, b: float) -> float:
    """Up and down again between two moments."""
    return math.sin(math.pi * (t - a) / (b - a)) if a < t < b else 0.0


def ease(x: float) -> float:
    x = clamp(x)
    return x * x * (3 - 2 * x)


def dice(seed: int) -> Callable[[], float]:
    """The same numbers for the same seed, 0 to 1 (mulberry32)."""
    state = seed & 0xFFFFFFFF

    def roll() -> float:
        nonlocal state
        state = (state + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((state ^ state >> 15) * (1 | state)) & 0xFFFFFFFF
        t = ((t + ((t ^ t >> 7) * (61 | t) & 0xFFFFFFFF)) & 0xFFFFFFFF) ^ t
        return ((t ^ t >> 14) & 0xFFFFFFFF) / 4294967296

    return roll


class Piece(NamedTuple):
    """One square: its place in the picture, when it leaves you and for how long it flies, where it bursts to and
    how far off the straight way it goes."""

    col: int
    row: int
    leaves: float
    flies: float
    turn: float
    out: float
    lane: float


@functools.lru_cache(maxsize=64)
def pieces(picture: tuple[str, ...], seed: int) -> tuple[Piece, ...]:
    """A picture's squares, those at its top left first."""
    spots = sorted(((x, y) for y, row in enumerate(picture) for x, c in enumerate(row) if c == "#"),
                   key=lambda at: at[0] + at[1] * 0.6)
    roll, made = dice(seed), []
    for i, (x, y) in enumerate(spots):
        leaves, flies = 0.1 + i * 0.014 + roll() * 0.05, 0.66 + roll() * 0.1
        turn, out = i / len(spots) + roll() / math.tau, 5.0 + roll() * 9.0
        made.append(Piece(x, y, leaves, flies, turn, out, (roll() - 0.5) * 70.0))
    return tuple(made)


class Square(NamedTuple):
    x: float  # its middle
    y: float
    size: float
    low: bool  # of the lowest row


def high(picture: tuple[str, ...], cell: float) -> float:
    return len(picture) * cell


def squares(t: float, picture: tuple[str, ...], seed: int, you: Point, over: Point, into: Point, *,
            cell: float = CELL, part: tuple[float, float] | None = None) -> list[Square]:
    """Where the squares are t seconds after the start: from you, to the picture standing round `over`, into `into`.
    part: they burst out of you only that way (its middle, how wide; in turns) when the message goes to several."""
    if t < 0.02 or t >= LANDS:
        return []
    wide, tall = len(picture[0]), len(picture)
    fall, burst, made = clamp((t - FALLS) / DROP) ** 2, ease_out(clamp(t / BURST)), []
    flies = cell * 0.875
    for bit in pieces(picture, seed):
        angle = math.tau * (bit.turn if part is None else part[0] + (bit.turn % 1.0 - 0.5) * part[1])
        from_x, from_y = you[0] + math.cos(angle) * bit.out, you[1] + math.sin(angle) * bit.out
        to_x, to_y = over[0] + (bit.col - (wide - 1) / 2) * cell, over[1] + (bit.row - (tall - 1) / 2) * cell
        u = quick((t - bit.leaves) / bit.flies)
        if u <= 0:
            x, y, size = you[0] + (from_x - you[0]) * burst, you[1] + (from_y - you[1]) * burst, flies
        else:
            dx, dy = to_x - from_x, to_y - from_y
            long, v = math.hypot(dx, dy) or 1.0, 1 - u
            bend_x = (from_x + to_x) / 2 - dy / long * bit.lane
            bend_y = (from_y + to_y) / 2 - 30.0 + dx / long * bit.lane
            x = v * v * from_x + 2 * u * v * bend_x + u * u * to_x
            y = v * v * from_y + 2 * u * v * bend_y + u * u * to_y
            size = cell if u >= 1 else flies
            if u >= 1:
                y -= 5.0 * math.sin(math.pi * clamp((t - STANDS - bit.col * 0.028) / 0.2))
        if fall > 0:
            x, y, size = x + (into[0] - x) * fall, y + (into[1] - y) * fall, cell + (2.0 - cell) * fall
        made.append(Square(x, y, size, bit.row == tall - 1))
    return made


def standing(t: float, picture: tuple[str, ...], over: Point, into: Point | None, *, cell: float = CELL) -> list[Square]:
    """Without the flight (calm motion; a refusal): it comes up where it stands, and drops into `into` (None: is
    gone where it stands)."""
    if t < 0 or t >= CALM_LANDS:
        return []
    wide, tall = len(picture[0]), len(picture)
    up, fall = ease_out(clamp(t / 0.15)), clamp((t - CALM_FALLS) / DROP) ** 2
    size = up if into is not None else up * (1 - fall)
    made = []
    for y, row in enumerate(picture):
        for x, c in enumerate(row):
            if c != "#":
                continue
            at = over[0] + (x - (wide - 1) / 2) * cell * size, over[1] + (y - (tall - 1) / 2) * cell * size
            side = max(1.0, cell * size)
            if fall > 0 and into is not None:
                at = at[0] + (into[0] - at[0]) * fall, at[1] + (into[1] - at[1]) * fall
                side = cell + (2.0 - cell) * fall
            made.append(Square(*at, side, y == tall - 1))
    return made


def draw(p: QPainter, made: list[Square], ratio: float = 1.0) -> None:
    """On the screen's own pixels, each square with a pixel of the ground round it: it reads over words and heads. Both
    its edges are put on them, not one and a size: side by side, two squares meet on any screen (a 125 % one left a
    line between some)."""
    def snap(v: float) -> float:
        return round(v * ratio) / ratio

    ground = QColor(look.GROUND)
    for edge in (1.0, 0.0):
        for sq in made:
            left, top = snap(sq.x - sq.size / 2), snap(sq.y - sq.size / 2)
            wide = max(1 / ratio, snap(sq.x + sq.size / 2) - left)
            tall = max(1 / ratio, snap(sq.y + sq.size / 2) - top)
            p.fillRect(QRectF(left - edge, top - edge, wide + 2 * edge, tall + 2 * edge),
                       ground if edge else SHADE if sq.low else WHITE)


class Felt(NamedTuple):
    """What a head does of a message (its size, its squash, how much of a smile)."""

    big: float = 1.0
    wide: float = 1.0
    tall: float = 1.0
    smile: float = 0.0


def felt(t: float) -> Felt:
    """A head as the picture comes together over it and drops in."""
    a = t - MEETS
    if a <= 0:
        return Felt(1.0 + 0.06 * hump(t, 1.0, 1.4))
    tall = 1.0 - 0.2 * hump(a, 0.0, 0.2) + 0.08 * hump(a, 0.18, 0.4)
    return Felt(1.0 + 0.12 * hump(a, 0.05, 0.6), 2.0 - tall, tall, hump(a, 0.1, 1.0))


def yours(t: float) -> float:
    """How much of your dot is left: it goes to pieces, and is whole again as they are there."""
    if t < 0.1:
        return 1.0 - 0.62 * ease(t / 0.1)
    if t <= 0.75:
        return 0.38
    x = clamp((t - 0.75) / 0.25) - 1.0
    return 0.38 + 0.62 * (1.0 + 2.9 * x ** 3 + 1.9 * x ** 2)
