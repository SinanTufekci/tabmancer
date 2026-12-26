"""Pixels for Bit's game (game.py): a letter set of its own, skies in bands, far hills, and ground that is a chart: each
stretch of it as high as a day's tokens, its layers that day's projects. Everything is measured in squares; the painter
is scaled so that one unit is one square. What stands still is drawn once and kept as a small picture."""

from __future__ import annotations

import functools
import math
import unicodedata
from collections.abc import Callable, Sequence

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QPainter

INK, DARK, GOLD, QUIET = "#fbf7ec", "#0d1024", "#ffd98a", "#c9d3ff"
SIGN, SIGN_INK = "#efe6d0", "#232849"
CLEAR = QImage.Format.Format_ARGB32_Premultiplied

_COLUMNS = """!5F|"03 00 03|#14 7F 14 7F 14|$24 2A 7F 2A 12|%23 13 08 64 62|&36 49 56 20 50|'03|(1C 22 41|)41 22 1C|*14 08 3E 08 14
+08 08 3E 08 08|,80 60|-08 08 08|.60 60|/60 18 06 01|:36 36|;80 76 36|<08 14 22|=14 14 14 14|>22 14 08|?02 01 59 09 06
@3E 41 5D 55 1E|[7F 41 41|]41 41 7F|_40 40 40 40|~08 04 08 10 08
03E 41 41 41 3E|144 42 7F 40 40|272 49 49 49 46|321 41 49 4D 33|418 14 12 7F 10|527 45 45 45 39|63C 4A 49 49 31|741 21 11 09 07
836 49 49 49 36|946 49 49 29 1E|A7C 12 11 12 7C|B7F 49 49 49 36|C3E 41 41 41 22|D7F 41 41 41 3E|E7F 49 49 49 41
F7F 09 09 09 01|G3E 41 41 51 73|H7F 08 08 08 7F|I41 7F 41|J20 40 41 3F 01|K7F 08 14 22 41|L7F 40 40 40 40|M7F 02 1C 02 7F
N7F 04 08 10 7F|O3E 41 41 41 3E|P7F 09 09 09 06|Q3E 41 51 21 5E|R7F 09 19 29 46|S26 49 49 49 32|T01 01 7F 01 01
U3F 40 40 40 3F|V1F 20 40 20 1F|W3F 40 38 40 3F|X63 14 08 14 63|Y03 04 78 04 03|Z61 59 49 4D 43|a20 54 54 54 78
b7F 48 44 44 38|c38 44 44 44 28|d38 44 44 48 7F|e38 54 54 54 18|f08 7E 09 02|g18 A4 A4 A4 7C|h7F 08 04 04 78|i44 7D 40
j80 80 7D|k7F 10 28 44|l41 7F 40|m7C 04 78 04 78|n7C 08 04 04 78|o38 44 44 44 38|pFC 24 24 24 18|q18 24 24 24 FC
r7C 08 04 04 08|s48 54 54 54 24|t04 3F 44 20|u3C 40 40 20 7C|v1C 20 40 20 1C|w3C 40 30 40 3C|x44 28 10 28 44
y1C A0 A0 A0 7C|z44 64 54 4C 44"""
LETTERS = {one[0]: tuple(int(c, 16) for c in one[1:].split()) for row in _COLUMNS.splitlines() for one in row.split("|")}
LETTERS[" "] = (0, 0, 0)
_ALIKE = str.maketrans({"–": "-", "—": "-", "ı": "i", "’": "'", "‘": "'", "“": '"', "”": '"', "…": "...", "ß": "s", "ø": "o",
                        "Ø": "O", "ł": "l", "Ł": "L", "æ": "a", "Æ": "A", "đ": "d", "|": "/", "{": "(", "}": ")", "\\": "/"})


def hard(draw: Callable[..., None]) -> Callable[..., None]:
    """For what is put together from boxes side by side: drawn without soft edges, which would show a seam between every
    two of them on a screen of 125 or 150 %, or in a window smaller than the show."""
    @functools.wraps(draw)
    def drawn(p: QPainter, *how, **more) -> None:
        soft = QPainter.RenderHint.Antialiasing
        was = bool(p.renderHints() & soft)
        p.setRenderHint(soft, False)
        draw(p, *how, **more)
        p.setRenderHint(soft, was)
    return drawn


def plain(words: str) -> str:
    """Words as these letters can write them: accents gone, what has no letter here gone too."""
    flat = unicodedata.normalize("NFKD", words.translate(_ALIKE))
    return "".join(c for c in flat if c in LETTERS)


def wide(words: str, s: int = 1) -> int:
    return max(0, sum(len(LETTERS[c]) + 1 for c in plain(words)) * s - s)


def cut(words: str, room: int, s: int = 1) -> str:
    """Words, or as many of their letters as there is room for."""
    words = plain(words)
    if wide(words, s) <= room:
        return words
    while words and wide(words + ".", s) > room:
        words = words[:-1]
    return words.rstrip() + "." if words else ""


def lines(words: str, room: int, s: int = 1) -> list[str]:
    """Words in lines no wider than the room."""
    out = [""]
    for word in plain(words).split():
        longer = f"{out[-1]} {word}".strip()
        if wide(longer, s) > room and out[-1]:
            out.append(word)
        else:
            out[-1] = longer
    return out


def mix(a: str | QColor, b: str | QColor, t: float) -> QColor:
    a, b, t = QColor(a), QColor(b), max(0.0, min(1.0, t))
    return QColor(round(a.red() + (b.red() - a.red()) * t), round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t))


def blank(w: int, h: int) -> QImage:
    out = QImage(max(1, w), max(1, h), CLEAR)
    out.fill(Qt.GlobalColor.transparent)
    return out


@functools.lru_cache(maxsize=512)
def written(words: str, s: int, colour: str, shade: str) -> QImage:
    """Words in large squares with a hard shadow; shade "": none."""
    drop = max(1, round(s * 0.7)) if shade else 0
    out = blank(wide(words, s) + drop, 8 * s + drop)
    p = QPainter(out)
    for off, ink in ((drop, shade), (0, colour)) if shade else ((0, colour),):
        tone, x = QColor(ink), off
        for c in words:
            for i, column in enumerate(LETTERS[c]):
                for j in range(8):
                    if column >> j & 1:
                        p.fillRect(x + i * s, off + j * s, s, s, tone)
            x += (len(LETTERS[c]) + 1) * s
    p.end()
    return out


def write(p: QPainter, x: float, y: float, words: str, s: int = 1, colour: str = INK, shade: str = DARK, clear: float = 1.0) -> None:
    """Words, their upper left corner at x, y (to the nearest square)."""
    words = plain(words)
    if not words or clear <= 0.02:
        return
    if clear < 1:
        p.setOpacity(clear)
    p.drawImage(QPointF(round(x), round(y)), written(words, s, colour, shade))
    if clear < 1:
        p.setOpacity(1.0)


def square(p: QPainter, x: float, y: float, side: float, colour: QColor | str) -> None:
    p.fillRect(QRectF(round(x), round(y), side, side), QColor(colour))


# --- the sky ----------------------------------------------------------------------------------------------------

Tones = tuple[str, str, str]  # its top, its middle and what it goes down to
NIGHT: Tones = ("#171b42", "#3d4190", "#5c62b4")
DAWN: Tones = ("#2b2f6b", "#8a5fa8", "#f5b3a0")
DAY: Tones = ("#1d4a78", "#3f86ab", "#7cc0cc")
PALE: Tones = ("#33679f", "#74aeca", "#bfe2d8")
EVENING: Tones = ("#33256a", "#a24f92", "#f9b98a")
LATE: Tones = ("#171b42", "#5a3f86", "#c77f9d")
DEEP: Tones = ("#142248", "#274777", "#3d6c98")


def toward(a: Tones, b: Tones, t: float) -> Tones:
    """A sky on its way to another, in steps: the pictures of it are kept."""
    t = round(max(0.0, min(1.0, t)) * 24) / 24
    one, two, three = (mix(x, y, t).name() for x, y in zip(a, b, strict=True))
    return one, two, three


@functools.lru_cache(maxsize=64)
def sky(tones: Tones, w: int, h: int, stars: bool = True) -> QImage:
    """Bands of colour, and where two meet a row of both by turns; stars where it is dark."""
    out = QImage(w, h, QImage.Format.Format_RGB32)
    p = QPainter(out)
    bands, deep = 11, h * 0.86
    for n in range(bands):
        y0, y1, f = round(n * deep / bands), round((n + 1) * deep / bands), (n / (bands - 1)) ** 1.2
        tone = mix(tones[0], tones[1], f * 2) if f < 0.5 else mix(tones[1], tones[2], f * 2 - 1)
        p.fillRect(0, y0, w, (h if n == bands - 1 else y1) - y0, tone)
        if n:
            p.fillRect(0, y0 - 2, w, 2, QBrush(tone, Qt.BrushStyle.Dense4Pattern))
    much = max(0.0, min(1.0, 1.5 - QColor(tones[0]).lightnessF() * 4.4)) if stars else 0.0
    for i in range(round(w * h / 1250) if much > 0.05 else 0):
        x, y = i * 7919 % 1009 * w // 1009, i * 104729 % 997 * h * 11 // 997 // 20
        tone = QColor("#e8ecff")
        tone.setAlphaF(much * (0.35 + 0.3 * (i % 3)))
        p.fillRect(x, y, 1, 1, tone)
        if i % 11 == 5:
            tone.setAlphaF(much * 0.4)
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                p.fillRect(x + dx, y + dy, 1, 1, tone)
    p.end()
    return out


FAR = 640  # a far hill comes round again after so many squares


@functools.lru_cache(maxsize=48)
def far(colour: str, seed: int, high: int = 34) -> QImage:
    out = blank(FAR, high + 90)
    p, tone = QPainter(out), QColor(colour)
    for x in range(FAR):
        a = x / FAR * math.tau
        up = 0.5 + 0.28 * math.sin(a * 2 + seed) + 0.22 * math.sin(a * 5 + seed * 2)
        p.fillRect(x, round((1 - up) * high / 2) * 2, 1, high + 90, tone)
    p.end()
    return out


def hills(p: QPainter, w: int, tones: Tones, off: float, base: float) -> None:
    """Two rows of hills far away; off: how far the picture has gone."""
    for much, share, seed, down in ((0.34, 0.15, 1, 0), (0.55, 0.32, 4, 14)):
        image = far(mix(mix(tones[2], tones[1], 0.7), "#1f2450", much).name(), seed)
        x = round(-(off * share % FAR) * 4) / 4
        while x < w:
            p.drawImage(QPointF(x, round(base + down)), image)
            x += FAR


# --- the ground ---------------------------------------------------------------------------------------------------

Parts = Sequence[tuple[str, float]]  # (colour, share), from the top
OVER, UNDER = 128, 96  # squares of a ground's picture over its zero, and under it
EARTH = 34.0  # how far the layers go down under the zero
SEA, SEA_LIGHT = "#2d6fa8", "#9fdcec"


class Ground:
    """Ground from its heights, one for each square across. sea: how high water stands on it (none: none); hole: (from,
    to, how deep) of what has fallen out of it."""

    def __init__(self, tall: Sequence[float], parts: Callable[[int], Parts], sea: float | None = None,
                 hole: tuple[int, int, float] | None = None) -> None:
        self.tall, self.sea, self.hole, self.wide = list(tall), sea, hole, len(tall)
        kinds: dict[tuple[tuple[str, float], ...], list[tuple[QColor, float]]] = {}  # the columns of one day share theirs
        self.layers = []
        for x in range(self.wide):
            here = tuple(parts(x)) or (("#7d86a8", 1.0),)
            if here not in kinds:
                kinds[here] = [(QColor(tint), share) for tint, share in here]
            self.layers.append(kinds[here])

    def at(self, x: float) -> float:
        """How high it is there."""
        x = max(0.0, min(self.wide - 1.001, x))
        i = int(x)
        return self.tall[i] + (self.tall[i + 1] - self.tall[i]) * (x - i)

    @functools.cached_property
    def image(self) -> QImage:
        out = blank(self.wide, OVER + UNDER)
        p, high = QPainter(out), OVER + UNDER
        kept: dict[tuple[str, int, bool], tuple[QColor, QColor, QColor, QColor, QColor]] = {}
        for x in range(self.wide):
            whole = self.tall[x]
            deep = self.hole[2] if self.hole and self.hole[0] <= x < self.hole[1] else None
            top = whole if deep is None else deep
            y, at, body = round(OVER - top), OVER - whole, max(1.0, whole + EARTH)
            seam = x % 12 == 0
            for n, (tint, share) in enumerate(self.layers[x]):
                key = (tint.name(), n, seam)
                if key not in kept:
                    kept[key] = (mix(tint, "#10142c", 0.32 + 0.12 * n + (0.10 if seam else 0)), mix(tint, "#10142c", 0.50 + 0.12 * n),
                                 mix(tint, "#ffffff", 0.10), mix(tint, "#ffffff", 0.52), mix(tint, "#ffffff", 0.16))
                tone, joint, fleck, light, lip = kept[key]
                end = at + body * share if n < len(self.layers[x]) - 1 else high
                a, b = max(y, round(at)), min(high, round(end))
                if b > a:
                    p.fillRect(x, a, 1, b - a, tone)
                    row = round(at) + 6 * (x // 12 % 2)
                    row += max(0, math.ceil((a + 3 - row) / 12)) * 12
                    for q in range(row, b, 12):
                        p.fillRect(x, q, 1, 1, joint)
                    if (x * 7 + n * 5) % 23 == 0:
                        for q in range(a + 5 + x % 5, b, 17):
                            p.fillRect(x, q, 1, 1, fleck)
                if n == 0 and deep is None:
                    p.fillRect(x, y, 1, 1, light)
                    p.fillRect(x, y + 1, 1, 2 if x % 5 in (1, 2, 4) else 1, lip)
                at = end
            if deep is not None:
                p.fillRect(x, y, 1, 2, QColor("#3a4370"))
        p.end()
        return out

    def draw(self, p: QPainter, w: int, left: float, base: float) -> None:
        """What of it is seen: left at the picture's left edge, its zero on the row `base`."""
        first = max(0, math.floor(left))
        p.drawImage(QPointF(first - left, base - OVER), self.image, QRectF(first, 0, min(w + 2, self.wide - first), OVER + UNDER))

    def water(self, p: QPainter, w: int, h: int, left: float, base: float, now: float, across: float = 1.0, up: float = 1.0) -> None:
        if self.sea is None:
            return
        y = round(base - self.sea * up)
        tone = QColor(SEA)
        tone.setAlpha(214)
        p.fillRect(QRectF(0, y, w, h - y), tone)
        p.fillRect(QRectF(0, y, w, 1), QColor(SEA_LIGHT))
        for i in range(w // 13 + 2):  # its waves
            x = (i * 13 + 5 * (i % 3) - left * across + 3 * math.sin(now * 0.9 + i)) % (w + 13) - 6
            p.fillRect(QRectF(round(x), y + 4 + i * 5 % 17, 4, 1), QColor(159, 220, 236, 90))

    def chart(self, p: QPainter, w: int, h: int, left: float, base: float, across: float, up: float) -> None:
        """All of it smaller, its squares as large as ever."""
        tones: dict[int, tuple[list[tuple[QColor, float]], QColor, QColor]] = {}
        fill, hole = p.fillRect, self.hole or (0, 0, 0.0)
        for x in range(w):
            i = int(left + (x + 0.5) / across)
            if not 0 <= i < self.wide:
                continue
            whole, fell, layers = self.tall[i], hole[0] <= i < hole[1], self.layers[i]
            if id(layers) not in tones:
                first = layers[0][0].rgb()
                tones[id(layers)] = [(shade(tint.rgb(), n), share) for n, (tint, share) in enumerate(layers)], shade(first, -1), shade(first, -2)
            colours, light, lip = tones[id(layers)]
            y, at, body = round(base - (hole[2] if fell else whole) * up), base - whole * up, max(1.0, whole + EARTH) * up
            for n, (tone, share) in enumerate(colours):
                a = max(y, round(at))
                if a >= h:
                    break
                at += body * share
                b = min(h, round(at)) if n < len(colours) - 1 else h
                if b > a:
                    fill(x, a, 1, b - a, tone)
            if not fell and y < h:
                fill(x, y, 1, 1, light)
                fill(x, y + 1, 1, 1, lip)


@functools.lru_cache(maxsize=256)
def shade(tint: int, n: int) -> QColor:
    """A layer's colour in the chart, n layers down (-1, -2: its lighter edge)."""
    tone = QColor.fromRgb(tint)
    return mix(tone, "#ffffff", 0.52 if n == -1 else 0.16) if n < 0 else mix(tone, "#10142c", 0.32 + 0.12 * n)


# --- things ---------------------------------------------------------------------------------------------------------

@functools.lru_cache(maxsize=8)
def tab(open_: bool) -> QImage:
    """A terminal's tab, 16 squares across: a session waits in it, or has come out."""
    out = blank(16, 16)
    p, tone = QPainter(out), "#8fa4d8" if open_ else "#434e7c"
    p.fillRect(0, 0, 16, 16, QColor(DARK))
    p.fillRect(1, 1, 14, 14, QColor(tone))
    p.fillRect(2, 4, 12, 10, QColor("#141a34"))
    for x in (2, 5):
        p.fillRect(x, 2, 2, 1, QColor(DARK))
    for x, y in ((4, 6), (5, 7), (6, 8), (5, 9), (4, 10), (8, 11), (9, 11), (10, 11)) if open_ else ():
        p.fillRect(x, y, 1, 1, QColor(INK))
    p.end()
    return out


@hard
def board(p: QPainter, x: float, y: float, words: str, high: int = 12, edge: int | None = None) -> None:
    """A sign on its post, its foot at x, y. edge: how wide the picture is that it must not leave."""
    x, y, w = round(x), round(y), wide(words) + 6
    p.fillRect(x - 1, y - high, 2, high + 1, QColor(DARK))
    left = x - w // 2 if edge is None else max(2, min(edge - w - 2, x - w // 2))
    p.fillRect(left - 1, y - high - 13, w + 2, 14, QColor(DARK))
    p.fillRect(left, y - high - 12, w, 12, QColor(SIGN))
    write(p, left + 3, y - high - 10, words, 1, SIGN_INK, "")


@hard
def button(p: QPainter, x: float, y: float, words: str, down: bool) -> None:
    """A key with words on it, its middle at x."""
    w = wide(words) + 12
    x, y = round(x - w / 2), round(y) + (2 if down else 0)
    p.fillRect(x - 1, y - 1, w + 2, 15 if down else 17, QColor(DARK))
    if not down:
        p.fillRect(x, y + 13, w, 2, QColor("#a99f88"))
    p.fillRect(x, y, w, 13, QColor(SIGN))
    write(p, x + 6, y + 3, words, 1, SIGN_INK, "")


@hard
def fire(p: QPainter, x: float, y: float, now: float) -> None:
    """A small camp fire, its foot at x, y: its flames change eight times a second, a spark goes up now and then."""
    x, y, beat = round(x), round(y), int(now * 8)
    for dx, w, tone in ((-8, 16, "#4a2f22"), (-6, 11, "#6f452c")):
        p.fillRect(x + dx, y - (3 if w == 16 else 5), w, 2, QColor(tone))
    for n, dx in enumerate((-5, -3, -1, 1, 3)):
        high = (6, 10, 14, 11, 7)[n] + (beat * (n + 3) * 7 + n * 5) % 5 - 2
        for share, tone in ((1.0, "#d9622b"), (0.7, "#f39a3d"), (0.38, "#ffe08a")):
            p.fillRect(x + dx, y - 4 - round(high * share), 2, round(high * share), QColor(tone))
    for n in range(4):
        u = (now * 0.45 + n / 4) % 1
        tone = QColor("#ffb65c")
        tone.setAlphaF(1 - u)
        square(p, x + 5 * math.sin(u * 7 + n * 2) + n - 2, y - 16 - 30 * u, 1, tone)


@hard
def tent(p: QPainter, x: float, y: float) -> None:
    """A small tent, its middle at x, a prompt on its cloth: somebody works from here."""
    x, y = round(x), round(y)
    for j in range(24):
        half = 2 + j * 17 // 23
        p.fillRect(x - half - 1, y - 24 + j, 2 * half + 2, 1, QColor(DARK))
        p.fillRect(x - half, y - 24 + j, 2 * half, 1, QColor("#c9785a"))
        p.fillRect(x - half, y - 24 + j, half // 2 + 1, 1, QColor("#e09a76"))
        if j > 9:
            open_ = (j - 9) * 6 // 14
            p.fillRect(x - open_, y - 24 + j, 2 * open_, 1, QColor("#1b2038"))
    p.fillRect(x - 1, y - 28, 2, 5, QColor(DARK))
    for i, j in ((-2, -6), (-1, -5), (-2, -4), (1, -4), (2, -4)):
        p.fillRect(x + i, y + j, 1, 1, QColor("#7fe0a8"))


@hard
def pointer(p: QPainter, x: float, y: float, down: bool) -> None:
    """You, here: a mouse's arrow, its point at x, y."""
    x, y = round(x), round(y) + (1 if down else 0)
    for i, (a, b) in enumerate(((0, 1), (0, 2), (0, 3), (0, 4), (0, 5), (0, 6), (0, 7), (0, 5), (3, 6), (4, 7))):
        p.fillRect(x + a - 1, y + i, b - a + 2, 1, QColor(DARK))
        if i:
            p.fillRect(x + a, y + i, max(1, b - a), 1, QColor("#ffffff"))
    p.fillRect(x + 3, y + 10, 5, 1, QColor(DARK))


@hard
def note(p: QPainter, x: float, y: float, tint: str | QColor, fresh: float = 0.0, side: int = 6) -> None:
    """A message: a square in its sender's colour."""
    x, y = round(x), round(y)
    p.fillRect(x, y, side, side, QColor(DARK))
    p.fillRect(x, y, side - 1, side - 1, mix(tint, "#ffffff", 0.18 + 0.5 * fresh))
    p.fillRect(x, y, side - 1, 1, mix(tint, "#ffffff", 0.6))


@functools.lru_cache(maxsize=8)
def _sun(r: int, low: bool) -> QImage:
    out = blank(2 * r + 1, 2 * r + 1)
    p = QPainter(out)
    for j in range(-r, r + 1):
        half = int(math.sqrt(max(0.0, (r + 0.5) ** 2 - j * j)))
        if not (low and j > r // 7 and (j - r // 7) % 6 in (0, 1)):
            p.fillRect(r - half, r + j, 2 * half, 1, mix("#fff0bd", "#f58aa0" if low else "#ffe08a", (j + r) / (2 * r)))
    p.end()
    return out


def sun(p: QPainter, x: float, y: float, r: int, low: bool) -> None:
    """The sun, cut in stripes when it is low."""
    p.drawImage(QPointF(round(x) - r, round(y) - r), _sun(r, low))


@hard
def moon(p: QPainter, x: float, y: float, r: int) -> None:
    for j in range(-r, r + 1):
        half = int(math.sqrt(max(0.0, (r + 0.5) ** 2 - j * j)))
        bite = int(math.sqrt(max(0.0, (r * 0.9) ** 2 - (j + 1) ** 2)))
        right = min(half, max(-half, round(r * 0.75) - bite))
        p.fillRect(QRectF(round(x) - half, round(y) + j, right + half, 1), QColor("#f3efdc"))


def burst(p: QPainter, s: float, x: float, y: float, tint: str, seed: int, count: int = 9) -> None:
    """Small squares thrown up, s seconds ago."""
    if not 0 < s < 0.7:
        return
    for i in range(count):
        h = (seed * 131 + i) * 2654435761 % 2 ** 32
        vx, vy = (h % 100 / 100 - 0.5) * 90, 55 + h // 100 % 60
        tone = mix(tint, "#ffffff", 0.5 * (h // 7 % 2))
        tone.setAlphaF(1 - (s / 0.7) ** 3)
        square(p, x + vx * s, y - vy * s + 150 * s * s, 2 if h % 3 else 1, tone)


WAYS = ("bars", "round", "squares", "fall")  # how one scene goes over into the next, by turns


@hard
def shut(p: QPainter, w: int, h: int, much: float, closing: bool = True, how: str = "squares", at: tuple[float, float] | None = None) -> None:
    """The change from one scene to the next. much: 0 (open) to 1 (dark). how: squares grow, a round hole closes about
    `at` (Bit), a wall comes down in columns and goes on out below, or bars push in from both sides."""
    if much <= 0:
        return
    if much >= 1:
        p.fillRect(0, 0, w, h, QColor(DARK))
        return
    dark = QColor(DARK)
    if how == "round":
        x, y = at or (w / 2, h / 2)
        x, y = max(24.0, min(w - 24.0, x)), max(24.0, min(h - 24.0, y))
        r = math.hypot(max(x, w - x), max(y, h - y)) * (1 - much) ** 1.5
        for top in range(0, h, 4):
            dy = top + 2 - y
            half = round(math.sqrt(r * r - dy * dy) / 4) * 4 if abs(dy) < r else 0
            left, right = round(x) - half, round(x) + half
            p.fillRect(QRect(0, top, max(0, left), 4), dark)
            p.fillRect(QRect(right, top, max(0, w - right), 4), dark)
        return
    if how == "fall":
        wide_ = 20
        for i in range(math.ceil(w / wide_)):
            late = 0.35 * (i * 7 % 5) / 4
            k = max(0.0, min(1.0, ((much if closing else 1 - much) - late) / 0.65))
            edge = round(h * k * k / 4) * 4
            p.fillRect(QRect(i * wide_, 0 if closing else edge, wide_, edge if closing else h - edge), dark)
        return
    if how == "bars":
        high = 20
        for j in range(math.ceil(h / high)):
            k = max(0.0, min(1.0, much * 1.4 - 0.4 * j * high / h))
            long = round(w * (1 - (1 - k) ** 2) / 4) * 4
            p.fillRect(QRect(0 if (j % 2 == 0) == closing else w - long, j * high, long, high), dark)
        return
    size = 20
    across, down = w // size + 1, h // size + 1
    for j in range(down):
        for i in range(across):
            a = (i + j) / (across + down)
            k = max(0.0, min(1.0, much * 1.7 - 0.7 * (a if closing else 1 - a)))
            s = math.ceil(size * k)
            if s > 0:
                p.fillRect(QRect(i * size + (size - s) // 2, j * size + (size - s) // 2, s, s), dark)


