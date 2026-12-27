"""What the days of Bit's game (game.py) are made of: each its own ground, so that two days of one project are not the
same wall twice. The layers keep the colours of that day's projects, for the level is a chart; what lies on them, what
runs through them and what grows there is the day's own. All in squares, drawn once and kept (pixels.Ground)."""

from __future__ import annotations

import functools
import math
from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter

KINDS = ("blossom", "sand", "snow", "brick", "rock", "wheat")  # by turns; the quietest day is a meadow
LONG, HIGH = 96, 224  # a pattern comes round again after so many squares; how deep it is
OVER, DEEP = 5, 9  # rows of a ground's top over where one stands, and under it

TOPS = {"meadow": ("#8fd6a0", "#5fb487", "#3f8f6b"), "sand": ("#fff0c4", "#efd79c", "#d3b173"), "snow": ("#ffffff", "#e6f0fb", "#b9cfe8"),
        "rock": ("#c3cbe0", "#949db8", "#69718e"), "blossom": ("#ffd9e4", "#f2a7c0", "#cf7298"), "wheat": ("#fff0ae", "#ecc868", "#bd913f")}


def kinds(tokens: Sequence[int]) -> list[str]:
    """The ground of each step: a meadow where least was done, the others by turns."""
    least = min((k for k, n in enumerate(tokens) if n), key=lambda k: tokens[k], default=-1)
    out, turn = [], 0
    for k in range(len(tokens)):
        out.append("meadow" if k == least else KINDS[turn % len(KINDS)])
        turn += k != least
    return out


def chance(n: int) -> float:
    n = (n + 1) * 2654435761 % 2 ** 32
    n = (n ^ n >> 15) * 2246822519 % 2 ** 32
    return (n ^ n >> 13) % 10007 / 10007


def _blank(w: int, h: int) -> QImage:
    out = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    return out


def edge(kind: str, x: int) -> tuple[int, int]:
    """How far the top of this ground goes up over where one stands, and down, at x."""
    a = x % LONG / LONG * math.tau
    if kind == "meadow":
        return (2 if x % 7 == 3 else 1 if x % 7 == 4 or x % 11 == 6 else 0), 3 + (x * 5 % 7 in (1, 2)) + 2 * (x % 12 in (4, 5))
    if kind == "sand":
        return 0, 4 + round(1.6 * math.sin(a * 6))
    if kind == "snow":
        return round(0.5 + 0.5 * math.sin(a * 5)), 4 + round(2.4 * max(0.0, math.sin(a * 8)) ** 2)
    if kind == "rock":
        return (1 if x // 12 % 3 == 1 else 0), 5
    if kind == "blossom":
        return (1 if x % 5 == 2 else 0), 3 + (x * 7 % 11 in (2, 3, 7))
    return (4 if x % 6 == 2 else 3 if x % 6 == 5 else 1 if x % 6 in (1, 3) else 0), 3  # wheat


@functools.lru_cache(maxsize=16)
def top(kind: str) -> QImage:
    """What one walks on: LONG squares of it, the row one stands on at OVER."""
    out = _blank(LONG, OVER + DEEP)
    if kind not in TOPS:
        return out
    light, tone, deep = map(QColor, TOPS[kind])
    p = QPainter(out)
    for x in range(LONG):
        up, down = edge(kind, x)
        p.fillRect(x, OVER - up, 1, up + down, tone)
        p.fillRect(x, OVER + down - 1, 1, 1, deep)
        p.fillRect(x, OVER - up, 1, 1, light)
        if kind == "rock" and x % 12 == 0:
            p.fillRect(x, OVER, 1, down, deep)
        elif kind == "blossom" and chance(x) > 0.6:
            p.fillRect(x, OVER + 1, 1, 1, light)
        elif kind == "wheat" and up > 2:
            p.fillRect(x, OVER - up + 2, 1, up, deep)
        elif kind == "sand" and chance(x + 5) > 0.8:
            p.fillRect(x, OVER + 2, 1, 1, deep)
    p.end()
    return out


@functools.lru_cache(maxsize=16)
def grain(kind: str) -> QImage:
    """What runs through it, dark and light over whatever colour the layers have."""
    out = _blank(LONG, HIGH)
    p, dark, light = QPainter(out), QColor(12, 16, 40, 96), QColor(255, 255, 255, 44)

    def dot(x: int, y: int, tone: QColor, w: int = 1, h: int = 1) -> None:
        for i in range(w):
            p.fillRect((x + i) % LONG, y, 1, h, tone)
    if kind == "meadow":  # stones in the earth
        for n in range(84):
            x, y, w = int(chance(n) * LONG), int(chance(n + 300) * HIGH), 2 + n % 4
            dot(x + 1, y, light, w)
            dot(x, y + 1, light, w + 2)
            dot(x + 1, y + 2, dark, w + 1)
    elif kind == "sand":  # lines the wind has left
        for row in range(0, HIGH, 11):
            for x in range(LONG):
                if (x + row * 5) % 32 < 23:
                    dot(x, min(HIGH - 1, row + round(2 * math.sin(x / LONG * math.tau * 3 + row))), dark if row % 2 else light)
    elif kind == "snow":  # clear ice, cut slanting
        for n in range(40):
            x, y, long = int(chance(n + 40) * LONG), int(chance(n + 700) * HIGH), 5 + n % 8
            for i in range(long):
                dot(x + i, max(0, y - i), light, 2)
                if n % 2 and i < long - 2:
                    dot(x + i + 4, max(0, y - i), light)
    elif kind == "rock":  # broken in large pieces
        cell, high = 16, 14
        sites = {(i, j): (i * cell + chance(i % 6 * 31 + j * 7) * cell, j * high + chance(i % 6 * 17 + j * 13 + 5) * high)
                 for i in range(-1, LONG // cell + 1) for j in range(-1, HIGH // high + 2)}

        def near(x: int, y: int) -> tuple[int, int]:
            i, j = x // cell, y // high
            best = min(((i + a, j + b) for a in (-1, 0, 1) for b in (-1, 0, 1) if (i + a, j + b) in sites),
                       key=lambda at: (sites[at][0] - x) ** 2 + 1.5 * (sites[at][1] - y) ** 2)
            return best[0] % (LONG // cell), best[1]
        rows = [[near(x, y) for x in range(LONG)] for y in range(HIGH)]
        for y in range(HIGH - 1):
            for x in range(LONG):
                if rows[y][x] != rows[y][(x + 1) % LONG] or rows[y][x] != rows[y + 1][x]:
                    dot(x, y, dark)
                elif y and rows[y][x] != rows[y - 1][x]:
                    dot(x, y, light)
    elif kind == "blossom":  # roots and petals that went under
        for y in range(6, HIGH, 12):
            for x in range(6 * (y // 12 % 2), LONG, 12):
                dot(x + 1, y, light, 2)
                dot(x, y + 1, light, 2)
                dot(x + 2, y + 1, dark, 2)
    elif kind == "wheat":  # furrows
        for y in range(4, HIGH, 10):
            for x in range(3 * (y // 10 % 2), LONG, 6):
                dot(x, y, dark, 1, 6)
                dot(x + 1, y, light, 1, 4)
    elif kind == "brick":  # only for the small picture of it all: in the level itself they follow the ground
        for y in range(0, HIGH, 9):
            for x in range(LONG):
                dot(x, y, dark)
            for x in range(6 * (y // 9 % 2), LONG, 12):
                dot(x, y, dark, 1, 9)
    p.end()
    return out


# --- what grows there -------------------------------------------------------------------------------------------------

THINGS = {
    "bush": ("....gg....", "..gGGgg...", ".gGGgggGg.", "gGGggggGGg", "ggggdgggdg", ".dddddddd."),
    "flowers": ("...w....p..", "..wyw..pyp.", "...w....p..", "y..s.w..s..", "s..swyw.s..", "s.gs.wg.sg."),
    "cactus": ("...gg....", "...Gg....", "g..Gg..g.", "G..Gg..g.", "Gg.Gg.Gg.", ".gGGgGg..", "...GgG...", "...Gg....", "...Gg....", "..ddddd.."),
    "shell": ("..www..", ".wpwpw.", "wpwpwpw", ".wwwww."),
    "fir": ("....w....", "...wGg...", "..wwGgg..", "...Ggg...", "..wwGgg..", ".wwGGggg.", "..GGggg..", ".wwGgggg.", "wwGGggggg", "...btt...", "...btt..."),
    "snowman": ("...ddd....", "..ddddd...", "...www....", "..wkwkw...", "..wwoow...", "...www....", ".kwwwwwk..", "..wwkww...", ".wwwwwww..", ".wwwkwww..", "..wwwww..."),
    "lamp": (".kkk.", "kyyyk", "kyyyk", ".kkk.", "..k..", "..k..", "..k..", "..k..", "..k..", "..k..", "..k..", ".kkk."),
    "crate": ("bbbbbbbb", "btTTTTtb", "bTtTTtTb", "bTTttTTb", "bTTttTTb", "bTtTTtTb", "btTTTTtb", "bbbbbbbb"),
    "crystal": ("....c.....", "...cCv....", "...cCv.c..", ".c.cCvcCv.", "cCvcCvcCv.", "cCvcCvcCv.", "cCvcCvcCvv"),
    "boulder": ("...llll...", ".llLLLLl..", "lLLLLLmmm.", "lLLLLmmmmm", "LLLLmmmmmm"),
    "cherry": ("....qqqq....", "..qQQqqQqq..", ".qQQqqqqQQq.", "qQQqqqPqqqqq", "qqqPqqqqqPqq", ".PqqqPPqqqP.", "..PPbqqbPP..", ".....bt.....", ".....bt.....", ".....bt.....", "....bbtt...."),
    "petals": ("..q...q....", ".qQq.qQq.q.", "qQqqqqQqqQq", "PPqPPqPPqPP"),
    "bale": (".yyyyyy.", "yYYyyYYy", "yYyYYyYa", "yYyYYyaa", "yYYyyYaa", ".aaaaaa."),
    "sunflower": ("..yyy..", ".yyYyy.", "yytttyy", "yytttyy", ".yyyyy.", "..yyy..", "...g...", ".g.g...", ".ggg.g.", "...ggg.", "...g..."),
}
INKS = {"g": "#4fa87a", "G": "#8fd6a0", "d": "#2f6f58", "w": "#f8fbff", "y": "#f4cf6b", "Y": "#fff0ae", "p": "#f2a7c0", "s": "#3f8f6b", "b": "#5a3829",
        "t": "#8a5a3c", "T": "#b98554", "k": "#22284a", "o": "#e78a5c", "c": "#d6f4ff", "C": "#7fd0ea", "v": "#5a86cf", "l": "#c3cbe0", "L": "#949db8",
        "m": "#69718e", "q": "#f2a7c0", "Q": "#ffd9e4", "P": "#cf7298", "a": "#b98a3a"}
GROWS = {"meadow": ("bush", "flowers"), "sand": ("cactus", "shell"), "snow": ("fir", "snowman"), "brick": ("lamp", "crate"),
         "rock": ("crystal", "boulder"), "blossom": ("cherry", "petals"), "wheat": ("bale", "sunflower")}


@functools.lru_cache(maxsize=32)
def thing(name: str) -> QImage:
    """One of THINGS with a dark line round it, as all things in the game have, its squares two of the game's."""
    rows = THINGS[name]
    w, h = max(map(len, rows)), len(rows)
    out = _blank(w + 2, h + 1)
    p = QPainter(out)
    for ink in ("#0d1024", ""):
        for j, row in enumerate(rows):
            for i, c in enumerate(row):
                if c != "." and ink:
                    p.fillRect(i, j + 1, 3, 1, QColor(ink))
                    p.fillRect(i + 1, j, 1, 2 if j == h - 1 else 3, QColor(ink))
                elif c != ".":
                    p.fillRect(i + 1, j + 1, 1, 1, QColor(INKS[c]))
    p.end()
    return out.scaled(2 * out.width(), 2 * out.height())
