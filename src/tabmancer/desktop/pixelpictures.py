"""Small pictures out of squares (pictures.json), for what a message becomes on its way (pixelflow, pixelspecials):
built square by square out of other squares, standing, falling apart. Also what all that is built of squares shares.

A picture in the file: at, the square that stands on the given place (column, row); fps, how fast its frames go by (0:
whoever shows it says which); frames, rows of '.' for nothing and 0 to 4 for a tone of the one colour it is shown in:
dark, shade, the colour itself, light, nearly white. They look to the right."""

from __future__ import annotations

import functools
import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from PySide6.QtGui import QColor

from . import look

Spot = tuple[float, float]

CELL = 3.0  # pixels from one square to the next
SIDE = 2.7  # and the side of a body's own square, which is less than whole at its edge
LIT = (-0.66, -0.40, 0.0, 0.34, 0.80)  # the tones: under 0 to the ground, over 0 to white
PALE, PALER = 640, 0.16  # a colour this light (red, green and blue together) has its tones so much darker


def clamp(v: float, a: float = 0.0, b: float = 1.0) -> float:
    return a if v < a else min(v, b)


def mix(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def smooth(u: float) -> float:
    u = clamp(u)
    return u * u * (3 - 2 * u)


def whole(v: float) -> int:
    """The nearest whole number, a half always up: neighbours never part over it."""
    return math.floor(v + 0.5 + 1e-6)


def chance(n: int) -> float:
    """0 to 1, by the look of it at random, and always the same for the same whole number."""
    t = ((n ^ 0x9E3779B9) * 0x85EBCA6B) & 0xFFFFFFFF
    t ^= t >> 13
    t = (t * 0xC2B2AE35) & 0xFFFFFFFF
    return (t ^ (t >> 16)) / 4294967296


class Square(NamedTuple):
    x: float  # its middle, on the screen
    y: float
    side: float
    ink: QColor


def tint(c: QColor, to: QColor, u: float) -> QColor:
    return QColor(round(mix(c.red(), to.red(), u)), round(mix(c.green(), to.green(), u)), round(mix(c.blue(), to.blue(), u)))


@functools.lru_cache(maxsize=2048)
def tone(colour: str, n: int, more: float = 0.0) -> QColor:
    """One of the tones of a colour; more: lighter or darker altogether, in few steps (they are kept)."""
    c = QColor(colour)
    u = clamp(LIT[n] - (PALER if n < 4 and c.red() + c.green() + c.blue() > PALE else 0.0) + more, -1.0, 1.0)
    return tint(c, QColor("#ffffff" if u > 0 else look.GROUND), abs(u))


class Bit(NamedTuple):
    """One square of a picture."""

    column: int  # from the one that stands on the place
    row: int
    tones: tuple[int, ...]  # in each frame, -1 for none
    first: float  # its own chances: how early it comes,
    far: float  # and how far it flies


@dataclass(frozen=True)
class Picture:
    fps: float
    frames: int
    bits: tuple[Bit, ...]  # every place that is filled in any frame, from the bottom up


@functools.lru_cache(maxsize=1)
def pictures() -> dict[str, Picture]:
    out = {}
    for name, made in json.loads(Path(__file__).with_name("pictures.json").read_text("utf-8")).items():
        frames, (left, top) = made["frames"], made["at"]
        bits = []
        for y in reversed(range(len(frames[0]))):
            for x in range(len(frames[0][0])):
                tones = tuple(-1 if f[y][x] == "." else int(f[y][x]) for f in frames)
                if max(tones) >= 0:
                    bits.append(Bit(x - left, y - top, tones, chance(x * 71 + y * 977 + 3), chance(x * 131 + y * 389 + 5)))
        out[name] = Picture(made["fps"], len(frames), tuple(bits))
    return out


def cell_at(ratio: float, scale: float = 1.0) -> float:
    """A picture's squares lie on whole pixels of the screen, all alike: at 125 % they are 4 of them, so 3.2 of ours."""
    return max(1, whole(CELL * scale * ratio)) / ratio


def full_at(ratio: float, scale: float = 1.0) -> float:
    """The side of a whole square of a body: it fills its cell; on a screen of two pixels in one of ours, and finer, a thin
    line stays between them."""
    cell = cell_at(ratio, scale)
    return cell if ratio < 2 else min(cell, whole(SIDE * scale * ratio) / ratio)


def stamp(name: str, x: float, y: float, colour: str, *, t: float = 0.0, frame: int | None = None, flip: bool = False,
          built: float = 1.0, home: Callable[[int], Spot] | None = None, fall: float = 0.0, ratio: float = 1.0,
          scale: float = 1.0, more: float = 0.0, mixed: bool = False) -> list[Square]:
    """A picture on the place (x, y). built: how much of it is, 0 to 1, its squares coming from `home`, from below first;
    fall: how far it has fallen apart; frame: which one, else by the time t; ratio: the screen's pixels in one of ours; scale: of all of it, on a
    small map; more: lighter or darker, -1 to 1; mixed: built
    from everywhere at once."""
    picture = pictures()[name]
    if built <= 0 or fall >= 1:
        return []
    cell, n, way = cell_at(ratio, scale), len(picture.bits), -1 if flip else 1
    shown = (math.floor(t * picture.fps) if frame is None else frame) % picture.frames
    x0, y0 = whole(x * ratio) / ratio, whole(y * ratio) / ratio  # all of it on whole pixels: it stays neat as it moves
    out, more = [], round(more * 24) / 24
    for i, (column, row, tones, first, far) in enumerate(picture.bits):
        u = 1.0 if built >= 1 else smooth((built - (first if mixed else 0.72 * i / n + 0.28 * first) * 0.62) / 0.38)
        n_tone = tones[shown]
        if u <= 0 or (u >= 1 and n_tone < 0):
            continue
        px, py, side = x0 + way * column * cell, y0 + row * cell, cell
        if u < 1:
            (hx, hy), turn = home(i) if home is not None else (x, y), math.sin(math.pi * u) * (first - 0.5) * 26
            px, py, side = mix(hx, px, u) + turn * 0.6, mix(hy, py, u) - abs(turn) * 0.7, cell * mix(0.55, 1, u)
        if fall > 0:
            gone = clamp(fall * 1.35 - far * 0.35)
            px += scale * (first - 0.5) * 46 * gone * way + 3 * math.sin(gone * 7 + 9 * far)
            py += scale * (34 * gone * gone - 16 * (0.4 + far) * gone)
            side = cell * ((1 - gone) / 0.45 if gone > 0.55 else 1)
            if side < 0.4:
                continue
        out.append(Square(px, py, side, tone(colour, n_tone if n_tone >= 0 else max(tones), more)))
    return out
