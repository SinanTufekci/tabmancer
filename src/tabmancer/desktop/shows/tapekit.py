"""What the cassette is drawn with (cassette.py): letters written by hand, the tape with its label, the player it goes
into, and the things that lie about it. All of it is a function of what it is given; the letters are single strokes of
our own, so they need no font and can be written stroke by stroke."""

from __future__ import annotations

import functools
import math
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPen

from .cardkit import (
    Colour,
    Who,
    blend,
    box,
    boxes,
    face,
    held,
    mix,
    over,
    pix,
    said_wide,
    say,
    stepped,
    tone,
    wide,
)

WALL, WALL2, SHELF, SHELF2 = "#f0a29b", "#eb948d", "#7a3b5e", "#93496f"
BODY, LIT, DARK, GLASS, PLUM = "#41306b", "#5b4794", "#2a1f49", "#171126", "#8c3a54"
CREAM, INK, YELLOW, MINT, RED, PINK, BLUE = "#f8eed8", "#2b2140", "#f4c34f", "#58cdb1", "#e4513c", "#f08fb0", "#4f9fe8"
VIOLET, RULE = "#7a5a86", "#cdbf9f"
BEATS = 2.0  # a second
TOP, TABLE = 214.0, 640.0  # the player's upper edge, and what it stands on
DECK = QRectF(490, 372, 300, 206)
SPEAKERS = ((318.0, 470.0), (962.0, 470.0))
INSIDE = (640.0, 475.0, 292.0)  # where a tape lies in it, and how wide
Point = tuple[float, float]


def beat(now: float) -> float:
    """1 on every beat, and gone before the next."""
    return math.exp(-5 * (now * BEATS % 1))


# --- letters written by hand ------------------------------------------------------------------------------------

# Strokes of points on a field 4 wide and 6 high; ~ is a round one.
HAND = {"A": "062046 1434", "B": "0006 ~0020313203 ~033344453606", "C": "~4130100105163645", "D": "0006 ~002041453606", "E": "40000646 0333",
        "F": "400006 0333", "G": "~4130100105163645 454323", "H": "0006 4046 0343", "I": "2026", "J": "~404435160504", "K": "0006 400346",
        "L": "000646", "M": "0600234046", "N": "06004640", "O": "~20100105163645413020", "P": "0006 ~003041423303",
        "Q": "~20100105163645413020 3446", "R": "0006 ~003041423303 2346", "S": "~4130100112324345361605", "T": "0040 2026",
        "U": "~000516364540", "V": "002640", "W": "0016233640", "X": "0046 4006", "Y": "002340 2326", "Z": "00400646",
        "0": "~20100105163645413020", "1": "112026", "2": "~011030414206 0646", "3": "~011030413223 ~23334445361605", "4": "300444 3036",
        "5": "400002 ~02324344361605", "6": "~3011040516364544341304", "7": "004016", "8": "~201001123243453616050413324130",
        "9": "~42321201103041424516", "-": "1333", "_": "0646", ":": "2222 2525", ".": "2626", ",": "2617", "'": "2021", "/": "4006", "+": "2125 0343"}
Stroke = tuple[Point, ...]


def writable(text: str) -> bool:
    """Whether it can be written by hand: another writing, or a sign there is no stroke for, is set in type."""
    return all(c == " " or c in HAND for c in text)


def _round(points: list[Point]) -> list[Point]:
    """A smooth line through the points."""
    q, made = [points[0], *points, points[-1]], []
    for a, b, c, d in zip(q, q[1:], q[2:], q[3:]):
        for k in range(6):
            u = k / 6
            made.append(tuple(0.5 * (2 * b[i] + (c[i] - a[i]) * u + (2 * a[i] - 5 * b[i] + 4 * c[i] - d[i]) * u * u
                                     + (3 * b[i] - a[i] - 3 * c[i] + d[i]) * u ** 3) for i in (0, 1)))
    return [*made, points[-1]]


@functools.lru_cache(256)
def strokes(text: str) -> tuple[tuple[Stroke, ...], float, float]:
    """Its strokes for letters 6 high, how long they are together, and how wide it is. No two letters stand quite alike."""
    made, x = [], 0.0
    for n, c in enumerate(text):
        if c == " ":
            x += 3.4
            continue
        off, lean = 0.28 * math.sin(n * 2.3 + 1), 0.05 * math.sin(n * 1.7)
        for stroke in HAND[c].split():
            digits = stroke.lstrip("~")
            points = [(float(digits[i]), float(digits[i + 1])) for i in range(0, len(digits), 2)]
            if stroke[0] == "~":
                points = _round(points)
            made.append(tuple((x + px + (6 - py) * lean, py + off) for px, py in points))
        x += 5.4 if c not in "I1:.,'" else 4.4
    return tuple(made), sum(_long(one) for one in made), max(0.0, x - 1.4)


def _long(stroke: Stroke) -> float:
    return sum(math.dist(a, b) for a, b in pairwise(stroke)) + 0.1


@functools.lru_cache(256)
def _whole(text: str) -> QPainterPath:
    path = QPainterPath()
    for stroke in strokes(text)[0]:
        path.moveTo(*stroke[0])
        path.lineTo(stroke[0][0] + 0.01, stroke[0][1])
        for point in stroke[1:]:
            path.lineTo(*point)
    return path


def hand(p: QPainter, x: float, y: float, text: str, s: float, c: Colour, u: float = 1.0, align: str = "l", most: float = 0.0) -> Point:
    """Written so far (u of it), its top at y; where the pen is."""
    all_, long, across = strokes(text)
    if most and across * s > most:
        y, s = y + 3 * (s - most / across), most / across
    x -= {"l": 0.0, "c": across * s / 2, "r": across * s}[align]
    if u <= 0 or not all_:
        return x, y
    at = all_[-1][-1]
    path = _whole(text)
    if u < 1:
        left, path = long * u, QPainterPath()
        for stroke in all_:
            if left <= 0:
                break
            at = stroke[0]
            path.moveTo(*at)
            path.lineTo(at[0] + 0.01, at[1])
            for a, b in pairwise(stroke):
                far = math.dist(a, b)
                at = b if far <= left else (mix(a[0], b[0], left / far), mix(a[1], b[1], left / far))
                path.lineTo(*at)
                left -= far
                if left <= 0:
                    break
            left -= 0.1
    with held(p):
        p.translate(x, y)
        p.scale(s, s)
        p.strokePath(path, QPen(tone(c), 0.95, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    return x + at[0] * s, y + at[1] * s


def cut(text: str, wide: Callable[[str], float], most: float) -> str:
    """As much of it as there is room for."""
    if wide(text) <= most:
        return text
    return next((short for n in range(len(text) - 1, 0, -1) if wide(short := text[:n].rstrip(" -_.") + "..") <= most), text[:1])


def noted(p: QPainter, x: float, y: float, text: str, s: float, c: Colour, u: float = 1.0, most: float = 0.0, least: float = 0.0) -> None:
    """A name on the card: by hand, or in type where the hand cannot. It is written smaller down to `least`, then cut."""
    by_hand = writable(text.upper())
    if most and least:
        text = cut(text, (lambda one: strokes(one.upper())[2] * least) if by_hand else (lambda one: said_wide(one, 7.4 * least)), most)
    if by_hand:
        hand(p, x, y, text.upper(), s, c, u, most=most)
    elif u > 0:
        size = 7.4 * s
        if most:
            size = min(size, size * most / max(1.0, said_wide(text, size)))
        with held(p):
            p.setOpacity(p.opacity() * min(1.0, u * 2))
            say(p, x, y + 5.6 * s, text, size, c)


# --- the tape -----------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Label:
    """What is written on it."""

    title: str
    dates: str
    left: str
    right: str


def ball(p: QPainter, x: float, y: float, r: float, c: Colour) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(tone(c))
    p.drawEllipse(QPointF(x, y), r, r)


def _reel(p: QPainter, x: float, y: float, r: float, turn: float) -> None:
    ball(p, x, y, r, CREAM)
    ball(p, x, y, r * 0.62, INK)
    with held(p):
        p.translate(x, y)
        p.rotate(math.degrees(turn))
        for _ in range(6):
            p.rotate(60)
            box(p, -r * 0.09, -r * 0.70, r * 0.18, r * 0.30, CREAM)


def cassette(p: QPainter, x: float, y: float, w: float, label: Label, side: str = "A", *, wrote: float = 1.0, dated: float = 1.0,
             turn: float = 0.0, wound: float = 0.3, flat: float = 1.0) -> Point:
    """Its middle at (x, y), w wide. wrote, dated: how much of its title and dates is there; wound: how much of the tape
    is on the right; flat: how much of its width is seen as it turns over. Where the pen is."""
    k, shell = w / 760, BODY if side == "A" else PLUM
    with held(p):
        p.translate(x, y)
        p.scale(k * flat, k)
        p.translate(-380, -240)
        p.fillPath(stepped(10, 14, 760, 480, 12), tone("#000000", 40))
        p.fillPath(stepped(0, 0, 760, 480, 12), tone(shell))
        p.fillPath(stepped(8, 8, 744, 12, 4), blend(shell, "#ffffff", 0.22))
        for a, b in ((26, 34), (734, 34), (26, 446), (734, 446)):
            box(p, a - 8, b - 8, 16, 16, blend(shell, "#000000", 0.35))
            box(p, a - 6, b - 2, 12, 4, blend(shell, "#ffffff", 0.3))
        p.fillPath(stepped(54, 40, 652, 316, 8), tone(CREAM))
        for j, c in enumerate((RED, YELLOW, MINT, BLUE) if side == "A" else (PINK, YELLOW, RED, MINT)):
            box(p, 54, 214 + 26 * j, 652, 26, c)
        box(p, 54, 318, 652, 38, CREAM)
        pix(p, 78, 62, side, 9, RED if side == "A" else PLUM)
        for b in (142, 196):
            box(p, 150, b, 530, 3, RULE)
        pen = hand(p, 154, 68, label.title, 9.6, INK, wrote, most=520)
        if dated > 0:
            pen = hand(p, 154, 156, label.dates, 5, VIOLET, dated, most=520)
        p.fillPath(stepped(196, 226, 368, 84, 8), tone(INK))
        box(p, 296, 236, 168, 64, GLASS)
        with held(p):
            p.setClipRect(QRectF(296, 236, 168, 64), Qt.ClipOperation.IntersectClip)
            for a, much in ((248, 1 - wound), (512, wound)):
                ball(p, a, 268, 50 + 62 * much, "#6b4433")
        for a in (248, 512):
            _reel(p, a, 268, 33, turn)
        say(p, 78, 347, label.left, 22, INK, most=290)
        say(p, 682, 347, label.right, 22, INK, "r", most=290)
        foot = QPainterPath(QPointF(150, 480))
        for a, b in ((172, 392), (588, 392), (610, 480)):
            foot.lineTo(a, b)
        foot.closeSubpath()
        p.fillPath(foot, blend(shell, "#000000", 0.22))
        for a in (214, 286, 474, 546):
            box(p, a - 9, 432, 18, 18, blend(shell, "#000000", 0.5))
    return x + (pen[0] - 380) * k * flat, y + (pen[1] - 240) * k


# --- small things ---------------------------------------------------------------------------------------------------

def _tool(p: QPainter, x: float, y: float, turn: float, s: float, parts: tuple[tuple[float, float, float, float, str], ...]) -> None:
    with held(p):
        p.translate(x, y)
        p.rotate(turn)
        for a, b, w, h, c in parts:
            box(p, a * s, b * s, w * s, h * s, c)


def marker(p: QPainter, x: float, y: float, s: float, turn: float) -> None:
    """Its tip at (x, y)."""
    _tool(p, x, y, turn, s, ((-3, -10, 6, 11, INK), (-6, -22, 12, 13, "#c9a77f"), (-9, -92, 18, 71, RED), (-9, -92, 6, 71, "#f07a63"),
                             (-9, -104, 18, 13, INK)))


def pencil(p: QPainter, x: float, y: float, turn: float, s: float) -> None:
    """Its tip at (x, y), its other end where Bit sits."""
    _tool(p, x, y, turn, s, ((-7, -96, 14, 81, YELLOW), (-7, -96, 5, 81, "#ffdf8a"), (-7, -110, 14, 15, PINK), (-7, -16, 14, 9, "#c9a77f"),
                             (-4, -8, 8, 6, "#c9a77f"), (-2, -3, 4, 5, INK)))


NOTES = ((".xxxx", ".x..x", ".x..x", "xx.xx", "xx.xx"), ("..xx", "..x.", "..x.", "xxx.", "xxx."))


def notes(p: QPainter, x: float, y: float, now: float, way: int, much: float = 1.0) -> None:
    """They rise from (x, y) to a side, by the clock that never stands."""
    if much <= 0.02:
        return
    for k in range(5):
        v = (now * 0.55 + k / 5) % 1
        s = 6 * (1 - 0.4 * v) * min(1.0, v * 8) * min(1.0, (1 - v) * 4) * much
        a, b = x + way * (30 + 120 * v) + 12 * math.sin(v * 9 + k), y - 190 * v
        boxes(p, [QRectF(a + i * s, b + j * s, s, s) for j, row in enumerate(NOTES[k % 2]) for i, c in enumerate(row) if c == "x"],
              (CREAM, YELLOW, PLUM)[k % 3])


def _spill() -> tuple[Point, ...]:
    """The way a tape lies that was pulled out: loops on the shelf, both ends in the player."""
    return tuple(_round([(600.0, 578.0), (570, 648), (480, 700), (350, 690), (270, 652), (350, 622), (450, 668), (520, 706), (430, 712),
                         (400, 640), (500, 616), (600, 690), (700, 712), (660, 640), (560, 660), (640, 600), (760, 640), (860, 706),
                         (980, 690), (1000, 640), (900, 620), (820, 680), (740, 706), (760, 610), (690, 580)]))


SPILL = _spill()


def spilt(p: QPainter, much: float, now: float) -> None:
    """much: how much of it lies outside."""
    if much <= 0.01:
        return
    path = QPainterPath()
    for k, (x, y) in enumerate(SPILL):
        at = 640 + (x - 640) * (0.25 + 0.75 * much), 578 + (y - 578) * much + 3 * math.sin(now * 3 + k * 0.9) * much
        if k:
            path.lineTo(*at)
        else:
            path.moveTo(*at)
    for w, c in ((11, "#3b2320"), (7, "#7d4f3a")):
        p.strokePath(path, QPen(tone(c), w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.RoundJoin))


# --- the room and the player --------------------------------------------------------------------------------------------

def wall(p: QPainter, w: float, h: float) -> None:
    box(p, -40, -420, w + 80, h + 840, WALL)
    for k in range(math.ceil(w / 160) + 1):
        box(p, k * 160 - 20, -420, 80, h + 840, WALL2)


def shelf(p: QPainter, w: float, y: float, h: float) -> None:
    box(p, -40, y, w + 80, h, SHELF)
    box(p, -40, y, w + 80, 10, SHELF2)


def _speaker(p: QPainter, x: float, y: float, now: float, loud: float) -> None:
    b = beat(now) * loud
    for r, c in ((140, DARK), (132, YELLOW), (124, "#1f1737"), (124 * (0.86 + 0.05 * b), "#35275c"), (124 * (0.72 + 0.07 * b), "#1f1737")):
        ball(p, x, y, r, c)


@dataclass(frozen=True)
class Shown:
    """What the player's display says."""

    words: str
    right: str = ""
    tint: str = MINT
    light: float = 1.0


def player(p: QPainter, now: float, loud: float, shown: Shown, tape: Callable[[], None] | None, door: float, pressed: float,
           folded: float = 0.0) -> None:
    """tape: draws what lies in its deck; door: how much of the glass is before it; pressed: its key PLAY; folded: its
    handle, down behind it."""
    if folded < 1:
        y = 158 + 62 * folded
        box(p, 300, y + 10, 680, 22, DARK)
        box(p, 312, y, 656, 12, DARK)
        box(p, 312, y + 4, 656, 5, LIT)
        for x in (300, 954):
            box(p, x, y + 10, 26, 60, DARK)
    p.fillPath(stepped(130, TOP, 1020, 426, 16), tone(DARK))
    p.fillPath(stepped(138, 222, 1004, 406, 12), tone(BODY))
    box(p, 150, 222, 980, 10, LIT)
    box(p, 180, 252, 920, 88, DARK)
    box(p, 188, 260, 904, 72, GLASS)
    pix(p, 1072, 275, shown.right, 6, blend(GLASS, YELLOW, shown.light), "r", most=500)
    pix(p, 208, 275, shown.words, 6, blend(GLASS, shown.tint, shown.light), most=864 - min(500.0, wide(shown.right, 6)) - 30 * bool(shown.right))
    for at in SPEAKERS:
        _speaker(p, *at, now, loud)
    p.fillPath(stepped(474, 356, 332, 238, 8), tone(DARK))
    box(p, DECK.x(), DECK.y(), DECK.width(), DECK.height(), GLASS)
    if tape is not None:
        with held(p):
            p.setClipRect(DECK, Qt.ClipOperation.IntersectClip)
            tape()
    if door > 0:  # it comes down from above
        glass = QRectF(DECK.x(), DECK.y(), DECK.width(), DECK.height() * door)
        box(p, glass.x(), glass.y(), glass.width(), glass.height(), tone("#bfe9ff", 26))
        with held(p):
            p.setClipRect(glass, Qt.ClipOperation.IntersectClip)
            p.translate(DECK.x() + 40, DECK.y())
            p.rotate(24)
            for x, w in ((60, 26), (98, 10)):
                box(p, x, -160, w, 500, tone("#ffffff", 26))
    for k, c in enumerate((CREAM, CREAM, YELLOW, CREAM, RED)):
        down, x = 7 * pressed if k == 2 else 0.0, 482 + 64 * k
        box(p, x, 602, 58, 24, DARK)
        box(p, x + 2, 600 + down, 54, 18, c)
        box(p, x + 2, 614 + down, 54, 5, blend(c, "#000000", 0.25))


def singer(p: QPainter, at: Point, who: Who, since: float, now: float, loud: float, *, dark: float = 0.0, gaze: Point = (0.0, 0.0),
           way: int = 1) -> None:
    """A face in a speaker, since it came. dark: how far it hangs, its tape eaten."""
    if since <= 0:
        return
    if dark > 0:
        face(p, at[0], at[1] + 6, 72, who, now, "closed", turn=-7 * way * dark)
        return
    b = beat(now) * loud
    face(p, at[0], at[1] + 8 * (1 - b) * loud - 4, 74 * over(min(1.0, since / 0.3)) * (1 + 0.05 * b), who, now, gaze=gaze,
         glad=loud * (0.35 + 0.65 * abs(math.sin(now * 1.1 + way))) if since > 0.3 else 0.0, turn=9 * math.sin(math.pi * BEATS * now) * loud)
