"""The newspaper: every week is a front page. It comes out of the press with Bit running on the rolls, its photo wakes up,
you go over the weather (a day's rain is its tokens) and the small ads, and at the end those it is about read it.

What it says is paperwords.py's. How it is laid out goes by the issue as well: the photo changes sides, the headline its
colour, and the photo is taken at another place for every title."""

from __future__ import annotations

import math
from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPolygonF

from ...tokens import human
from ...wrapstory import DAYS, MONTH, Face, Story, varied
from .. import faces
from .cardkit import (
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
    held,
    lines,
    mix,
    out,
    over,
    part,
    pix,
    said_wide,
    say,
    stand,
    tone,
    walk,
    wide,
)
from .paperwords import Ad, words_of

PW, PH = 1000, 1420  # the page
PAPER, INK, SOFT, FAINT = "#f1e9d6", "#262430", "#8a8272", "#cbbfa4"
HALL, STEEL, SHINE, DARK, STACK = "#27395c", "#5b7199", "#9db2d6", "#1a2744", "#e3d8bf"
RED, TEAL, VIOLET, BLUE = "#c8503f", "#2f8f86", "#7a63c4", "#3a6fb0"
HEADLINES = (RED, BLUE, TEAL, VIOLET, "#b1622a")
PHOTO_W, PHOTO_H, PHOTO_Y = 590.0, 370.0, 390.0
SKY_Y, ADS_Y = 808.0, 1156.0
STRIKES = 0.5, 0.84  # seconds since its day came up: the lightning, once, and over before the scene comes to rest


# --- pictures of squares ----------------------------------------------------------------------------------------------------

def _art(rows: str) -> tuple[str, ...]:
    return tuple(rows.split("|"))


SUN = _art("....a....|.a.....a.|...aaa...|..aaaaa..|a.aaaaa.a|..aaaaa..|...aaa...|.a.....a.|....a....")
CLOUD = _art("....bbb.....|..bbbbbb....|.bbbbbbbbb..|bbbbbbbbbbb.|bbbbbbbbbbbb|.cccccccccc.")
BOLT = _art("..dd|.dd.|dddd|..dd|.dd.|dd..")
BROLLY = _art(".....e.....|...eeeee...|..eefffee..|.eeefffeee.|eeeefffeeee|e..e.g.e..e|.....g.....|.....g.....|.....g.....|...g.g.....|...ggg.....")
HAMMER = _art("..cccccc..|.ccccccccc|.cccccccc.|....hh....|....hh....|....hh....|....hh....|....hh....|....hh....")
MOON = _art("..aaa..|.aaa...|aaa....|aaa....|aaa....|.aaa...|..aaa..")
HOUSE = _art(".....e.....|....eee....|...eeeee...|..eeeeeee..|.eeeeeeeee.|..iiiiiii..|..iagiiii..|..iaaihhi..|..iiiihhi..|..iiiihhi..")
NOTE = _art("..ggg|..g.g|..g..|..g..|ggg..|ggg..")
PLANT = _art("...jj.jj...|..jjj.jjj..|...jjkjj...|.jj..k..jj.|.jjj.k.jjj.|...jjkjj...|.....k.....|..eeeeeee..|..eeeeeee..|...eeeee...|...eeeee...")
LETTER = _art("iiiiiiiiiiii|igiiiiiiiigi|iigiiiiiigii|iiigiiiigiii|iiiiggggiiii|iiiiiiiiiiii|iiiiiiiiiiii")
FLAG = _art("geeee.|geeeee|geeee.|g.....|g.....|g.....|g.....|g.....")
ASK = _art(".ggg.|g...g|....g|...g.|..g..|.....|..g..")
TONES = {"a": "#e3b045", "b": "#a9b4c4", "c": "#7f8ba0", "d": "#e8b52e", "e": RED, "f": "#e8887a", "g": INK, "h": "#9a6b43",
         "i": "#fbf6ea", "j": "#4f9a63", "k": "#38734a"}


def art(p: QPainter, rows: tuple[str, ...], x: float, y: float, s: float, built: float = 1.0, dark: float = 0.0) -> None:
    """x, y: its middle; s: a square. It is built from below."""
    high, long = len(rows), max(map(len, rows))
    side = s if abs(p.transform().m12()) < 1e-6 else s + 0.5  # on a page that lies askew they reach under one another
    by: dict[str, list[QRectF]] = {}
    for j, row in enumerate(rows):
        for i, c in enumerate(row):
            if c != "." and (high - j - 1) / high < built:
                by.setdefault(c, []).append(QRectF(x + (i - long / 2) * s, y + (j - high / 2) * s, side, side))
    for c, those in by.items():
        boxes(p, those, blend(TONES[c], INK, dark))


# --- where the photo was taken: one place for every title. w, h: its size; t: seconds since they woke up
# (0: not yet); now: what goes on for as long as you look

def _ground(p: QPainter, w: float, h: float, sky: str, ground: str, edge: str) -> float:
    p.fillRect(QRectF(0, 0, w, h), tone(sky))
    y = h * 0.68
    box(p, 0, y, w, h - y, ground)
    box(p, 0, y, w, 6, edge)
    return y


def _sunrise(p: QPainter, w: float, h: float, t: float, now: float) -> None:
    p.fillRect(QRectF(0, 0, w, h), tone("#8fc9c0"))
    y = h * 0.68
    for k in range(9):  # in steps
        box(p, w / 2 - 210 + k * 20, y - 22 - k * 22, 420 - k * 40, 22, blend("#f3cf7a", "#8fc9c0", k / 14))
    box(p, 0, y, w, h - y, "#3f8f86")
    box(p, 0, y, w, 6, "#63aea4")


def _dawn(p: QPainter, w: float, h: float, t: float, now: float) -> None:
    y = _ground(p, w, h, "#f2c9a8", "#7d9a6a", "#9dba86")
    for k in range(4):
        box(p, 0, y - 40 - k * 34, w, 12, "#f7dcc0")
    art(p, SUN, 96, y - 46 - 16 * ease(t / 3), 13)
    boxes(p, [QRectF(470, y - 118, 8, 118), QRectF(440, y - 118, 68, 8)], "#8a6242")  # a post, and who sits on it
    boxes(p, [QRectF(452, y - 142, 22, 20), QRectF(470, y - 150, 12, 14), QRectF(444, y - 138, 10, 8)], "#f7f1e2")
    boxes(p, [QRectF(472, y - 156, 6, 6), QRectF(482, y - 146, 6, 4)], RED)


def _night(p: QPainter, w: float, h: float, t: float, now: float) -> None:
    y = _ground(p, w, h, "#232c4d", "#343f63", "#4d5a83")
    boxes(p, [QRectF((k * 97 + 31) % w, (k * 53 + 17) % (y - 30), 4, 4) for k in range(26)], "#cdd6f2")
    art(p, MOON, w - 90, 74, 12)
    for k in range(7):  # a town, some windows lit
        x, high = 14 + k * 84, 46 + (k * 37) % 60
        box(p, x, y - high, 62, high, "#1b2340")
        boxes(p, [QRectF(x + 10 + 16 * i, y - high + 10 + 18 * j, 8, 9) for i in range(3) for j in range(int(high // 20))
                  if (i * 3 + j * 5 + k + int(now * 0.8)) % 4 == 0], "#f0c866")


def _stage(p: QPainter, w: float, h: float, t: float, now: float) -> None:
    y = _ground(p, w, h, "#4a2440", "#a8713f", "#c98f57")
    for x in (0, w - 96):
        for k in range(6):
            box(p, x + k * 16, 0, 16, y, "#b23f4a" if k % 2 else "#93303d")
    for k in range(12):
        box(p, k * w / 12, 0, w / 12, 34 + 10 * (k % 2), "#93303d" if k % 2 else "#b23f4a")
    for k in range(3):
        x = 190 + 105 * k
        with held(p):
            p.translate(x, y - 126 - 12 * arc((now * 0.8 + k / 3) % 1) * ease(t))
            art(p, tuple(row.replace("g", "d") for row in NOTE), 0, 0, 7)


def _square(p: QPainter, w: float, h: float, t: float, now: float) -> None:
    """A street with two letter boxes."""
    y = _ground(p, w, h, "#bcd8e6", "#a99f8d", "#c4bbaa")
    for k, c in enumerate(("#d99a72", "#7fa5b8", "#cdb06c", "#a98db5", "#86a986")):
        high = 120 + (k * 41) % 50
        box(p, k * 118, y - high, 118, high, c)
        boxes(p, [QRectF(k * 118 + 18 + 32 * i, y - high + 16 + 38 * j, 18, 22) for i in range(3) for j in range(2)], "#f3ecd8")
    for x in (56, w - 92):
        boxes(p, [QRectF(x, y - 62, 36, 46), QRectF(x + 14, y - 16, 8, 24)], RED)
        box(p, x + 7, y - 50, 22, 5, INK)


def _track(p: QPainter, w: float, h: float, t: float, now: float) -> None:
    y = _ground(p, w, h, "#cfe3d8", "#c96f4c", "#e39a78")
    for k in range(3):
        box(p, 0, y + 22 + 34 * k, w, 4, "#efc3ac")
    boxes(p, [QRectF((k * 41) % w, y - 92 + (k * 29) % 70, 20, 20) for k in range(46)], "#9db7ab")
    for j in range(2):  # the line
        boxes(p, [QRectF(w - 78 + 14 * j, y - 176 + 14 * k, 14, 14) for k in range(13) if (j + k) % 2], INK)
    box(p, w - 82, y - 180, 4, 184, "#ece5d2")
    box(p, w - 50, y - 180, 4, 184, "#ece5d2")


def _beach(p: QPainter, w: float, h: float, t: float, now: float) -> None:
    y = _ground(p, w, h, "#a9dbe8", "#ead7a2", "#f6e8c0")
    art(p, SUN, 86, 70, 10)
    box(p, 0, y - 56, w, 56, "#4d9fc0")
    boxes(p, [QRectF((k * 83 + 24 * math.sin(now + k)) % w, y - 46 + (k * 17) % 40, 34, 4) for k in range(14)], "#bfe6f0")
    with held(p):
        p.translate(w - 100, y - 30)
        p.rotate(12)
        art(p, BROLLY[:9], 0, -34, 17)


def _podium(p: QPainter, w: float, h: float, t: float, now: float) -> None:
    y = _ground(p, w, h, "#e9c46a", "#c9973d", "#f3d98f")
    for k in range(10):  # rays
        a = math.pi * k / 10 + 0.1 * now
        p.setBrush(tone("#f1d58c"))
        middle = QPointF(w / 2, y)
        p.drawPolygon(QPolygonF([middle, *(QPointF(w / 2 + 700 * math.cos(b), y - 700 * abs(math.sin(b))) for b in (a, a + 0.13))]))
    box(p, 0, y, w, h - y, "#c9973d")
    if t > 0:
        for k, c in enumerate((RED, TEAL, VIOLET, BLUE, "#ffffff")):
            boxes(p, [QRectF((j * 197 + k * 83) % w, (j * j * 61 + k * 97 + 90 * now) % h, 7, 7) for j in range(7)], c)


def _calendar(p: QPainter, w: float, h: float, t: float, now: float) -> None:
    y = _ground(p, w, h, "#d6d0e4", "#8d82ab", "#aba1c6")
    for k in range(7):  # a sheet for each day, all of them ticked
        x = 24 + k * 79
        box(p, x, 40, 66, 78, "#fbf6ea")
        box(p, x, 40, 66, 18, RED)
        if t <= 0 or t > 0.15 * k:
            boxes(p, [QRectF(x + 14 + 6 * i, 88 + 6 * j, 7, 7) for i, j in ((0, 0), (1, 1), (2, 2), (3, 1), (4, 0), (5, -1), (6, -2))], TEAL)
    box(p, 0, 30, w, 5, "#8d82ab")
    box(p, 0, y, w, 6, "#aba1c6")


def _meadow(p: QPainter, w: float, h: float, t: float, now: float) -> None:
    y = _ground(p, w, h, "#cfe4ea", "#a9c48a", "#c3daa6")
    art(p, CLOUD, 150 + 24 * math.sin(now * 0.3), 74, 10)
    art(p, CLOUD, 430 + 16 * math.sin(now * 0.23 + 1), 116, 7)
    boxes(p, [QRectF((k * 67 + 20) % w, y + 20 + (k * 31) % 80, 6, 6) for k in range(24)], "#f6f1de")
    boxes(p, [QRectF(w - 130, y - 60, 14, 64), QRectF(w - 170, y - 112, 94, 56), QRectF(w - 152, y - 130, 58, 20)], "#5d8f5c")


def _site(p: QPainter, w: float, h: float, t: float, now: float) -> None:
    y = _ground(p, w, h, "#d9e2e8", "#b98e5e", "#d3ad80")
    rows = min(5, 3 + int(t * 1.2))
    for j in range(rows):  # a wall that grows
        shift = 24 * (j % 2)
        boxes(p, [QRectF(20 + shift + 48 * i, y - 26 * (j + 1), 44, 22) for i in range(11)], ("#c7714f", "#b8623f")[j % 2])
    boxes(p, [QRectF(w - 60, 26, 14, y - 26), QRectF(210, 36, w - 256, 12), QRectF(250, 48, 4, 34)], "#e0b23f")
    box(p, 236, 82, 32, 16, "#8a6242")


def _hills(p: QPainter, w: float, h: float, t: float, now: float) -> None:
    y = _ground(p, w, h, "#d8e4d2", "#8fa870", "#abc28e")
    for x, high, c in ((120, 9, "#9fb3a6"), (330, 12, "#86a093"), (520, 8, "#9fb3a6")):
        for k in range(high):
            box(p, x - (high - k) * 15, y - 16 * (k + 1), (high - k) * 30, 16, c if k < high - 3 else "#f4f2ea")
    art(p, FLAG, 346, y - 222, 7)


PLACES: dict[str, Callable[[QPainter, float, float, float, float], None]] = {
    "The Comeback Kid": _sunrise, "The Conductor": _stage, "The Go-Between": _square, "The Marathoner": _track,
    "The Night Owl": _night, "The Early Bird": _dawn, "The Weekend Warrior": _beach, "The Record Breaker": _podium,
    "The Regular": _calendar, "The Quiet One": _meadow, "The Builder": _site, "The Explorer": _hills}


# --- the show -----------------------------------------------------------------------------------------------------------------

class Paper:
    """The page is one drawing, and a camera goes over it."""

    PRINTED, FLASH, SKY, SMALL, READ = 2.75, 5.7, 8.25, 11.5, 14.0  # when each of its parts sets off

    def __init__(self, story: Story) -> None:
        self.story, self.month = story, story.period == MONTH
        self.who = [Who(f.cli, f.tint, f.lead, f.key) for f in story.cast]
        self.posed = self._posed()
        self.words = words_of(story, len(self.posed))
        self.most = max((step.tokens for step in story.steps), default=0)
        self.does_most = [self._does_most(k) for k in range(len(story.steps))]
        self.reading = [self._who(f) for f in varied(story.cast, 3)]
        self.tint = HEADLINES[self.words.issue % len(HEADLINES)]
        self.photo = QRectF(40 if self.words.issue % 2 else 370, PHOTO_Y, PHOTO_W, PHOTO_H)
        self.figures_x = 660.0 if self.words.issue % 2 else 40.0
        self.prints: dict[int, QImage] = {}  # the photo in dots, by their size: the same whenever it is asked for
        self.skies = self.most > 0
        shift = 0.0 if self.skies else self.SMALL - self.SKY  # nothing ran: no weather, all after it is sooner
        self.small, self.read = self.SMALL - shift, self.READ - shift
        self.stops = (4.4, 7.7, *((10.8,) if self.skies else ()), 13.7 - shift, 17.4 - shift)
        away = self.stops[-2]
        self.keys = [(0.0, 0.0, 1.0), (4.4, 0.0, 1.0), (5.2, 572.0, 1.18), (7.7, 572.0, 1.18)]  # when, the middle's y, how large
        if self.skies:
            self.keys += [(8.5, 984.0, 1.22), (10.8, 984.0, 1.22)]
        self.keys += [(self.small + 0.1, 1280.0, 1.26), (away, 1280.0, 1.26), (away + 0.95, 710.0, 0.47), (1e9, 710.0, 0.47)]
        self.away = away

    @staticmethod
    def _who(f: Face) -> Who:
        return Who(f.cli, f.tint, f.lead, f.key)

    def _posed(self) -> list[int]:
        """Who is in the photo, in cast: those the title is about first."""
        story, cast = self.story, self.story.cast
        if story.title == "The Comeback Kid":
            those = [k for k, f in enumerate(cast) if f.back]
        elif story.title == "The Go-Between" and story.pair is not None:
            those = [k for k in story.pair[:2] if k < len(cast)]
        elif story.title == "The Marathoner" and story.longest_by is not None and story.longest_by < len(cast):
            those = [story.longest_by]
        else:
            those = []
        if len(those) < 2 and story.title != "The Go-Between":
            those += [k for f in varied(cast, 4) if (k := cast.index(f)) not in those]
        return those[:4]

    def _does_most(self, k: int) -> Who | None:
        best = max(self.story.cast, key=lambda f: f.steps[k] if k < len(f.steps) else 0, default=None)
        return self._who(best) if best is not None and k < len(best.steps) and best.steps[k] else None

    # --- the photo --------------------------------------------------------------------------------------------------------------

    def _scene(self, p: QPainter, t: float, now: float) -> None:
        """t: seconds since they woke up; before that they stand still, and one has its eyes shut, as always."""
        w, h, alive = PHOTO_W, PHOTO_H, t > 0
        PLACES.get(self.story.title, _meadow)(p, w, h, max(0.0, t), now)
        n = len(self.posed)
        blinks = 2 if n > 2 else n - 1
        for i, k in enumerate(self.posed):
            one = self.who[k]
            x = w * (0.5 + 0.225 * (i - (n - 1) / 2))
            hop = arc((now * 1.6 - i * 0.22) % 2.4) * ease((t - 0.5) / 0.4)
            glad = ease((t - 0.35 - i * 0.12) / 0.2) if alive else 0.0
            r = 52 if one.lead or n == 1 else 46
            box(p, x - 40, h * 0.86, 80, 8, tone("#000000", 48))
            face(p, x, h * 0.86 - r + 8 - 26 * hop, r, one, now if alive else self._open(one), "working" if alive or i != blinks else "closed",
                 glad=glad, turn=4 * math.sin(now * 3 + i) * glad)
        if not n:  # nobody left of it: the photographer steps in
            bit(p, w / 2, h * 0.88, 3.0, cheer(now) if alive else stand(0.0), shadow=True)

    @staticmethod
    def _open(one: Who) -> float:
        """A moment at which it does not blink."""
        return next((k / 10 for k in range(30, 90) if faces.openness(one.key, k / 10) == 1), 3.0)

    def _photo(self, p: QPainter, t: float, now: float) -> None:
        """t: seconds since the flash."""
        at, w, h = self.photo, PHOTO_W, PHOTO_H
        box(p, at.x() - 5, at.y() - 5, w + 10, h + 10, INK)
        if t < 1.1:  # the dots of a print, ever finer
            cell = 26 if t < -0.35 else 18 if t < 0 else 12 if t < 0.3 else 8 if t < 0.55 else 5 if t < 0.8 else 3
            smooth = QPainter.RenderHint.SmoothPixmapTransform
            p.setRenderHint(smooth, False)
            p.drawImage(at, self._print(cell))
            p.setRenderHint(smooth, True)
            if cell > 12:
                p.fillRect(at, tone("#e8dcc0", 70))
        else:
            with held(p):
                p.setClipRect(at, Qt.ClipOperation.IntersectClip)
                p.translate(at.topLeft())
                self._scene(p, t - 1.1, now)
        if 0 <= t < 0.22:
            p.fillRect(at, tone("#ffffff", 255 * (1 - t / 0.22)))

    def _print(self, cell: int) -> QImage:
        if cell not in self.prints:
            image = QImage(int(PHOTO_W), int(PHOTO_H), QImage.Format.Format_RGB32)
            q = QPainter(image)
            try:
                q.setRenderHint(QPainter.RenderHint.Antialiasing)
                self._scene(q, 0.0, 0.0)
            finally:
                q.end()
            small = image.scaled(math.ceil(PHOTO_W / cell), math.ceil(PHOTO_H / cell), Qt.AspectRatioMode.IgnoreAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
            if cell > 12:
                small = small.convertToFormat(QImage.Format.Format_Grayscale8).convertToFormat(QImage.Format.Format_RGB32)
            self.prints[cell] = small
        return self.prints[cell]

    def _caption(self) -> str:
        names = [name for k in self.posed if (name := self.story.called(self.story.cast[k]))]
        if len(names) < 2:
            return f"{names[0]}. Photo: Tabmancer" if names else self.words.caption
        words = f"From the left: {', '.join(names)}. Photo: Tabmancer"
        for told in range(min(len(names) - 1, 2), 0, -1):  # long names: not all of them, but to be read
            if said_wide(words, 21) <= 1.2 * PHOTO_W:
                break
            words = f"From the left: {', '.join(names[:told])} and {('one', 'two', 'three')[len(names) - told - 1]} more. Photo: Tabmancer"
        if said_wide(words, 21) > 1.5 * PHOTO_W:  # still too long to be read: the photographer goes unnamed
            words = words.removesuffix(" Photo: Tabmancer")
        return words

    # --- the page ---------------------------------------------------------------------------------------------------------------

    def _page(self, p: QPainter, now: float, seen: tuple[float, float], head: float = 9.0, flash: float = 9.0, sky: float = 9.0,
              small: float = 9.0) -> None:
        """seen: from where to where on it the camera looks; the rest: seconds since each part of it set off."""
        box(p, 0, 0, PW, PH, PAPER)
        boxes(p, [QRectF((i * 173) % (PW - 10), (i * 311) % (PH - 10), 5, 3) for i in range(70)], "#e6dcc4")
        if seen[0] < PHOTO_Y:
            self._head(p, head)
        if seen[0] < SKY_Y and seen[1] > PHOTO_Y - 10:
            self._photo(p, flash, now)
            say(p, self.photo.x(), 790, self._caption(), 21, SOFT, most=PHOTO_W)
            self._figures(p, flash + 0.5)
        box(p, 30, SKY_Y, PW - 60, 2, INK)
        if seen[1] > SKY_Y and seen[0] < ADS_Y:
            if self.skies:
                self._weather(p, sky, now)
            else:
                self._blank(p, now)
        box(p, 30, ADS_Y, PW - 60, 2, INK)
        if seen[1] > ADS_Y:
            self._ads(p, small, now)
        box(p, 30, PH - 22, PW - 60, 2, INK)

    def _head(self, p: QPainter, t: float) -> None:
        words = self.words
        say(p, 40, 52, words.number, 22, INK)
        say(p, 500, 52, words.dates, 22, INK, "c")
        say(p, 960, 52, words.price, 22, INK, "r")
        box(p, 30, 66, PW - 60, 2, INK)
        pix(p, 500, 84, words.name, 11, INK, "c", most=920)
        box(p, 30, 180, PW - 60, 5, INK)
        box(p, 30, 189, PW - 60, 2, INK)
        s = min(9.4, 920 / wide(words.headline, 1))
        x = 500 - wide(words.headline, s) / 2
        for i, c in enumerate(words.headline):  # letter by letter, as it is set
            u = t - 0.045 * i
            if u > 0 and c != " ":
                pix(p, x + i * 6 * s, 246 + 3.5 * (9.4 - s) - 60 * max(0.0, 1 - u / 0.1) ** 2, c, s, self.tint)
        done = 0.045 * len(words.headline)
        if t > done:  # stamped over it
            big, half = 1 + 0.8 * max(0.0, 1 - (t - done) / 0.12), wide(words.kicker, 3) / 2 + 14
            with held(p):
                p.translate(500, 217)
                p.scale(big, big)
                box(p, -half, -15, 2 * half, 30, INK)
                pix(p, 0, -10.5, words.kicker, 3, PAPER, "c")
        if t > done + 0.15:
            with held(p):
                p.setOpacity(p.opacity() * ease((t - done - 0.15) / 0.2))
                say(p, 500, 345, words.deck, 29, INK, "c", most=920)
        box(p, 30, 364, PW - 60, 2, INK)

    def _figures(self, p: QPainter, t: float) -> None:
        x, y = self.figures_x, 434.0
        pix(p, x, PHOTO_Y, self.words.figures, 4, INK, most=300)
        for k, (big, a, b) in enumerate(self.words.rows):
            if t <= 0.14 * k:  # not printed yet
                break
            if k == 0 and self.skies:
                big = human(round(self.story.tokens * out(t / 0.9)))
                pix(p, x, y, big, 9, self.tint if self.tint != RED else VIOLET, most=300)
                say(p, x, y + 94, a, 22, INK, most=300)
                say(p, x, y + 120, b, 22, INK, most=300)
                y += 146
            else:
                s = min(5.0, 190 / wide(big, 1))
                pix(p, x, y + 3.5 * (5 - s), big, s, INK)
                left = x + wide(big, s) + 14
                say(p, left, y + (15 if b else 28), a, 21, INK, most=x + 300 - left)
                say(p, left, y + 38, b, 21, INK, most=x + 300 - left)
                y += 62
            if k < len(self.words.rows) - 1:
                box(p, x, y - 14, 300, 2, FAINT)

    def _weather(self, p: QPainter, t: float, now: float) -> None:
        words, steps = self.words, self.story.steps
        pix(p, 40, 824, words.sky, 5, INK)
        say(p, 960, 854, words.sky_says, 21, SOFT, "r")
        across = 920 / len(steps)
        for k, step in enumerate(steps):
            x, u, share = 40 + across * (k + 0.5), t - 0.24 * k, step.tokens / self.most
            half = across / 2 - 2.7
            worst = k == self.story.best  # one storm, however flat the week was
            strikes = worst and STRIKES[0] < u < STRIKES[1]
            with held(p):
                p.setClipRect(QRectF(x - half, 876, 2 * half, 212), Qt.ClipOperation.IntersectClip)
                sky = "#d8e6ea" if share < 0.15 else "#cfdbe4" if share < 0.45 else "#b9c5d6" if share < 0.7 else "#59658a" if worst else "#93a2bd"
                bright = strikes and u < STRIKES[0] + 0.1
                box(p, x - half, 876, 2 * half, 212, blend(PAPER, "#ffffff" if bright else sky, out(u / 0.3)))
                if u > 0:
                    self._heaven(p, x, half, u, share, worst, now + k)
            if u <= 0:
                continue
            one = self.does_most[k]
            if one is not None:
                if share >= 0.7:
                    art(p, BROLLY, x + 4, 1010 + 2 * math.sin(now * 2 + k), 7.5 if worst else 7, out(u / 0.3))
                face(p, x - 8 + (2 * math.sin(u * 40) if strikes else 0), 1049, 30 * over(min(1.0, u / 0.35)), one, now,
                     "idle" if share < 0.15 else "working", glad=1 if 0.15 <= share < 0.45 else 0)
            say(p, x, 1114, step.short if self.month else DAYS[step.first.weekday()][:3], 21, INK, "c")
            if step.tokens:
                pix(p, x, 1124, human(step.tokens), 3, RED if worst else INK, "c")
            else:
                say(p, x, 1143, "a day off" if not self.month else "a week off", 18, SOFT, "c")

    @staticmethod
    def _heaven(p: QPainter, x: float, half: float, u: float, share: float, worst: bool, now: float) -> None:
        lift = 22 * (1 - over(min(1.0, u / 0.35)))
        if share < 0.45:
            clear = share < 0.15
            art(p, SUN, x - (0 if clear else 20), 923 + lift - (0 if clear else 8), 6.5 if clear else 5)
        if share >= 0.15:
            art(p, CLOUD, x + 4 * math.sin(now * 1.3), 930 + lift, 7.5 if worst else 6, dark=0.5 if worst else 0.22 if share >= 0.7 else 0)
        if share >= 0.7:
            n = round((13 if worst else 7) * half / 63)
            boxes(p, [QRectF(x + (half - 10) * (2 * ((i * 37 + 11) % 100) / 100 - 1), 954 + ((now * 150 + i * 53) % 128), 3, 11) for i in range(n)],
                  "#cfe0ff" if worst else "#3f6fa8")
        if worst and u > STRIKES[0]:
            art(p, BOLT, x + 20, 974, 7)

    def _blank(self, p: QPainter, now: float) -> None:
        """No tokens: this space is to let."""
        box(p, 40, 830, 920, 304, "#e8dfc8")
        pix(p, 500, 900, "THIS SPACE STAYED EMPTY", 5, INK, "c")
        say(p, 500, 976, f"No tokens this {self.story.period}, no weather to tell of.", 26, SOFT, "c")
        bit(p, 500, 1116, 2.6, stand(now), shadow=True)

    # --- the small ads ------------------------------------------------------------------------------------------------------------

    def _ads(self, p: QPainter, t: float, now: float) -> None:
        ads, w, h = self.words.ads, 222, 205
        for k, (ad, says) in enumerate(ads):
            u = t - 0.42 * k
            if u <= 0:
                continue
            with held(p):  # stamped on
                big = 1 + 0.5 * max(0.0, 1 - u / 0.13)
                p.translate(500 + 232.5 * (k - (len(ads) - 1) / 2), 1176 + h / 2)
                p.rotate((-1.6, 1.2, -1.0, 1.7)[k])
                p.scale(big, big)
                p.setOpacity(p.opacity() * min(1.0, u / 0.08))
                p.translate(-w / 2, -h / 2)
                box(p, 0, 0, w, h, ad.tint)
                box(p, 5, 5, w - 10, h - 10, blend(ad.tint, PAPER, 0.82))
                box(p, 5, 5, w - 10, 40, ad.tint)
                pix(p, w / 2, 14, ad.name, 3.4, PAPER, "c", most=w - 30)
                size, rows = said(says, w - 30)
                for j, row in enumerate(rows):
                    say(p, 15, 50 + size + (size + 4) * j, row, size, INK)
                self._drawn(p, ad, w, now)

    def _one(self, p: QPainter, k: int, x: float, y: float, r: float, now: float, **more) -> None:
        """The k-th of them, or Bit where there are not so many."""
        if k < len(self.who):
            face(p, x, y, r, self.who[k], now, **more)
        else:
            bit(p, x, y + r, r / 17, stand(now + k))

    def _drawn(self, p: QPainter, ad: Ad, w: float, now: float) -> None:
        """The picture in an ad, its middle at 168."""
        story, middle, what = self.story, w / 2, ad.picture
        if what == "home":
            back = [k for k, f in enumerate(story.cast) if f.back][:4]
            for j, k in enumerate(back or [len(self.who)]):
                self._one(p, k, middle + 48 * (j - (max(1, len(back)) - 1) / 2), 172 - 7 * arc((now * 1.5 - j * 0.2) % 2), 19, now, glad=1.0)
        elif what == "talk":
            a, b = story.pair[:2] if story.pair is not None else (0, 1)
            self._one(p, a, 46, 170, 22, now, gaze=(1.0, 0.0))
            self._one(p, b, w - 46, 170, 22, now, gaze=(-1.0, 0.0))
            for j in range(3):
                v = (now * 0.9 + j / 3) % 1
                v = v if j % 2 else 1 - v
                box(p, mix(78, w - 86, v), 168 - 26 * arc(v), 8, 8, ad.tint)
        elif what == "storm":
            art(p, CLOUD, middle + 6 * math.sin(now), 162, 7, dark=0.4)
            if now % 1.9 < 0.3:
                art(p, BOLT, middle + 8, 184, 4)
        elif what == "run":
            run = now * 1.4
            self._one(p, story.longest_by if story.longest_by is not None else len(self.who), middle + 50 * math.sin(run * 0.7),
                      168 - 8 * abs(math.sin(run * 4)), 22, now, turn=8 * math.sin(run * 4))
            boxes(p, [QRectF(20 + (j * 40 - now * 60) % 164, 192, 18, 3) for j in range(4)], blend(ad.tint, INK, 0.3))
        elif what == "hammer":
            hit = (now * 1.1) % 1
            with held(p):
                p.translate(middle + 6, 190)
                p.rotate(-38 * (1 - ease(hit / 0.25)) if hit < 0.25 else -38 * ease((hit - 0.4) / 0.6))
                art(p, HAMMER, 0, -28, 6)
            box(p, middle - 34, 186, 16, 6, INK)
        elif what == "ask":
            self._one(p, 0, middle - 34, 170, 23, now, gaze=(0.8, -0.4))
            art(p, ASK, middle + 26, 166 - 4 * math.sin(now * 2.4), 6)
        elif what == "night":
            box(p, 5, 132, w - 10, 68, "#2d3557")
            art(p, MOON, 44, 160, 5)
            boxes(p, [QRectF(70 + (k * 47) % 130, 138 + (k * 23) % 34, 3, 3) for k in range(8) if (k + int(now * 1.5)) % 5], "#cdd6f2")
            art(p, HOUSE, 150, 169, 6)
        elif what == "band":
            for j in range(min(3, max(1, len(self.who)))):
                self._one(p, j, middle + 56 * (j - 1), 176 - 5 * abs(math.sin(now * 4 + j)), 20, now, glad=1.0)
            for j in range(2):
                art(p, NOTE, middle - 28 + 56 * j, 146 - 5 * math.sin(now * 2 + 2 * j), 3.5)
        elif what == "books":
            for j, (c, long) in enumerate(((RED, 96), (TEAL, 80), ("#e3b045", 104), (VIOLET, 72))):
                box(p, middle - long / 2 + 4 * (j % 2), 184 - 14 * j, long, 13, c)
                box(p, middle - long / 2 + 10 + 4 * (j % 2), 184 - 14 * j, 5, 13, PAPER)
        elif what == "plant":
            art(p, PLANT, middle + 1.5 * math.sin(now * 1.6), 165, 6, 0.55 + 0.45 * min(1.0, now % 6 / 1.5))
        elif what == "scale":
            box(p, middle - 38, 188, 76, 10, INK)
            self._one(p, 0, middle, 167 - 3 * abs(math.sin(now * 3)), 21, now, glad=1.0)
        elif what == "sun":
            with held(p):
                p.translate(middle, 164)
                p.rotate(4 * math.sin(now))
                art(p, SUN, 0, 0, 7)
        elif what == "issues":
            for j in range(4):
                box(p, middle - 50 + 3 * (j % 2), 184 - 13 * j, 100, 12, STACK)
                box(p, middle - 50 + 3 * (j % 2), 193 - 13 * j, 100, 3, FAINT)
            box(p, middle - 5, 145, 10, 51, ad.tint)
        elif what == "letter":
            with held(p):
                p.translate(middle, 166 - 4 * abs(math.sin(now * 2.2)))
                p.rotate(3 * math.sin(now * 2.2))
                art(p, LETTER, 0, 0, 8)
        elif what == "cross":
            cells = [(i, j) for j, row in enumerate((".xx.x.xx", "xxxxxxx.", ".x..x.xx")) for i, c in enumerate(row) if c == "x"]
            boxes(p, [QRectF(middle - 88 + 22 * i, 132 + 22 * j, 21, 21) for i, j in cells], INK)
            boxes(p, [QRectF(middle - 86 + 22 * i, 134 + 22 * j, 17, 17) for i, j in cells], "#fbf6ea")
        elif what == "outlook":
            art(p, SUN, middle - 26, 160, 6)
            art(p, CLOUD, middle + 18 + 5 * math.sin(now * 0.9), 172, 6)
        else:
            bit(p, middle, 197, 1.45, cheer(now))

    # --- the press, and those who read it ---------------------------------------------------------------------------------------------

    @staticmethod
    def _hall(p: QPainter, w: float = 1280, h: float = 720) -> None:
        box(p, 0, 0, w, h, HALL)
        for k in range(math.ceil(w / 260)):
            box(p, 90 + k * 260, 0, 60, h, "#2c4068")
        box(p, 0, 0, w, 34, DARK)

    @staticmethod
    def _press(p: QPainter, turn: float, low: float, now: float, speed: float) -> None:
        """Its two rolls, low: how far they have gone down out of the picture; and Bit, who runs on them."""
        if low > 330:
            return
        y = 566 + low
        box(p, 0, y, 1280, 190, DARK)
        for top, high, way in ((y, 84, 1), (y + 92, 80, -1)):
            for j in range(12):  # bars on a roll that turns: narrow at its edges
                a = (j / 12 + way * turn) % 1
                y0, y1 = (top + high * (1 - math.cos(math.pi * b)) / 2 for b in (a, min(1.0, a + 1 / 24)))
                box(p, 0, y0, 1280, max(1.0, y1 - y0), blend(STEEL, SHINE, math.sin(math.pi * a)))
            box(p, 0, top, 1280, 5, SHINE)
            box(p, 0, top + high - 5, 1280, 5, DARK)
        bit(p, 1208, y + 2, 2.3, walk(turn * 1.1, -1) if speed > 0.05 else stand(now, turn=-24))

    @staticmethod
    def _came(t: float) -> float:
        """How far the page has come out of the press: in strokes, ever slower."""
        u = 1 - (1 - part(t, 0.35, 2.7)) ** 2.2
        return u + 0.018 * math.sin(u * 40) * (1 - u)

    def _bundle(self, p: QPainter, x: float, y: float, n: int, c: str) -> float:
        for k in range(n):
            top = y - 26 * (k + 1)
            box(p, x - 64, top, 128, 24, blend(STACK, "#cdbf9f", (k % 2) * 0.5))
            box(p, x - 64, top + 20, 128, 4, "#b3a583")
            box(p, x - 6, top, 12, 24, c)
        return y - 26 * n

    def _reader(self, p: QPainter, x: float, top: float, one: Who, k: int, now: float) -> None:
        """On its bundle, the paper held up to under its eyes."""
        r = 46
        face(p, x, top - r - 6, r, one, now, gaze=(0.5 * math.sin(now * 1.7 + k), 0.75), smile=0.6)
        y, c = top - 30, (TEAL, VIOLET, BLUE)[k % 3]
        box(p, x - 56, y, 112, 46, PAPER)
        box(p, x - 1, y, 2, 46, FAINT)
        box(p, x - 48, y + 7, 40, 6, self.tint)
        box(p, x + 9, y + 7, 38, 6, c)
        boxes(p, [QRectF(x + dx, y + 18 + 7 * j, 38, 3) for dx in (-48, 9) for j in range(3)], "#a79c86")

    def _end(self, p: QPainter, t: float, now: float) -> None:
        """t: seconds since the page began to go aside."""
        rise = 90 * (1 - out((t - 0.1) / 0.5))
        box(p, 700, 640 + rise, 560, 80, DARK)
        box(p, 700, 640 + rise, 560, 6, STEEL)
        n = len(self.reading)
        for k, one in enumerate(self.reading):
            u = t - 0.7 - 0.12 * k
            with held(p):
                p.translate(0, -800 * (fall(u, 0.32) if u > 0 else 1))
                x = 900 + 140 * (k - (n - 1) / 2)
                self._reader(p, x, self._bundle(p, x, 640, (3, 5, 2)[k], (TEAL, VIOLET, BLUE)[k]), one, k, now)
        u = t - 1.3
        if u > 0:
            to = 1190 if n else 960
            bit(p, mix(1360, to, out(u / 0.7)), 640, 2.5 if n else 4.0, walk(u, -1) if u < 0.7 else cheer(now))
        for j, (y, row) in enumerate(zip((92, 170), self.words.cry)):
            u = t - 1.15 - 0.16 * j
            if u > 0:
                pix(p, 960, y - 40 * max(0.0, 1 - u / 0.1) ** 2, row, 9, PAPER, "c", most=560)
        if t > 1.6:
            with held(p):
                p.setOpacity(ease((t - 1.6) / 0.2))
                say(p, 960, 268, f"Your {'four weeks' if self.month else 'week'}, {self.words.dates}", 27, "#c9d6ee", "c", most=560)

    def paint(self, p: QPainter, at: float, now: float) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        self._hall(p)
        k = max(i for i, key in enumerate(self.keys[:-1]) if key[0] <= at)
        a, b = self.keys[k], self.keys[k + 1]
        u = ease((at - a[0]) / (b[0] - a[0]))
        z = math.exp(mix(math.log(a[2]), math.log(b[2]), u))
        top = 360 - (566 - 536 * self._came(at))  # while it comes out, the camera is where the page's top is by then
        cy = mix(a[1] or top, b[1] or top, u)
        aside = ease((at - self.away) / 0.95)
        with held(p):
            if at < 4.6:  # what is still in the press
                p.setClipRect(QRectF(0, 0, 1280, 570 + 200 * ease((at - 4.4) / 0.2)), Qt.ClipOperation.IntersectClip)
            p.translate(mix(640, 345, aside), 360)
            p.rotate(-2.2 * aside)
            p.scale(z, z)
            p.translate(-500, -cy)
            box(p, 14, 16, PW, PH, tone("#0d1424", 90))
            half = 400 / z
            self._page(p, now, (cy - half, cy + half), at - self.PRINTED, at - self.FLASH, at - self.SKY, at - self.small)
        slows = part(at, 2.0, 2.8)
        self._press(p, 1.9 * min(at, 2.0) + 1.52 * (slows - slows**2 / 2), 340 * ease((at - 4.4) / 0.7), now, 1 - slows)
        if at > self.away:
            self._end(p, at - self.away, now)

    # --- to share -----------------------------------------------------------------------------------------------------------------------

    def _still(self, p: QPainter, x: float, y: float, s: float, turn: float) -> None:
        with held(p):
            p.translate(x, y)
            p.rotate(turn)
            p.scale(s, s)
            box(p, 14, 16, PW, PH, tone("#0d1424", 90))
            self._page(p, self._calm(), (0, PH))

    def _calm(self) -> float:
        """A moment at which none of them blinks."""
        return next((k / 10 for k in range(4, 90) if all(faces.openness(one.key, k / 10) == 1 for one in self.who)), 0.4)

    def _signed(self) -> str:
        return "my last four weeks" if self.month else f"No. {self.story.number} of my weeks"

    def post(self, p: QPainter) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        self._hall(p, 1600, 900)
        self._still(p, 74, 74, 0.72, -2.0)
        box(p, 880, 790, 720, 110, DARK)
        box(p, 880, 790, 720, 7, STEEL)
        now, n = self._calm(), len(self.reading)
        say(p, 1210, 150, f"My {'four weeks' if self.month else 'week'} made", 40, "#c9d6ee", "c")
        pix(p, 1210, 186, "THE FRONT", 12, PAPER, "c")
        pix(p, 1210, 290, "PAGE", 12, PAPER, "c")
        for k, one in enumerate(self.reading):
            x = 1100 + 150 * (k - (n - 1) / 2)
            self._reader(p, x, self._bundle(p, x, 790, (3, 5, 2)[k], (TEAL, VIOLET, BLUE)[k]), one, k, now)
        bit(p, 1440 if n else 1210, 790, 3.6 if n else 5.0, cheer(0.05))
        say(p, 930, 860, "tabmancer", 30, PAPER)
        say(p, 930 + said_wide("tabmancer", 30) + 14, 860, self._signed(), 26, "#c9d6ee")

    def tall(self, p: QPainter) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        self._hall(p, 1080, 1920)
        say(p, 540, 130, f"My {'four weeks' if self.month else 'week'} made", 46, "#c9d6ee", "c")
        pix(p, 540, 164, "THE FRONT PAGE", 11, PAPER, "c", most=960)
        self._still(p, 56, 300, 0.95, -1.4)
        box(p, 0, 1786, 1080, 134, DARK)
        box(p, 0, 1786, 1080, 8, STEEL)
        bit(p, 930, 1786, 4.2, cheer(0.05))
        say(p, 80, 1864, "tabmancer", 38, PAPER)
        say(p, 80 + said_wide("tabmancer", 38) + 16, 1864, self._signed(), 33, "#c9d6ee")


def said(words: str, most: float) -> tuple[int, list[str]]:
    """An ad's words: how large, and in which lines, so that its picture has room under them."""
    rows: list[str] = []
    for size, many in ((19, 3), (17, 4), (15, 4)):
        rows = lines(words, size, most)
        if len(rows) <= many:
            return size, rows
    return 15, rows[:4]
