"""Posters: every fact a whole page of one flat colour, in letters as large as the page, and the sessions' faces live among
them. The last page is all of them, small, side by side: the picture to share.

A page is a function of the time since it came (`here`, which stands once the page has said its word) and of `now` (which
goes on: they breathe, look about, throw). The next page is a sheet over the one before: the sessions push it in from a
side or lift it, or it comes down like a blind. Numbers fall from above and land on their feet, words grow out of their line."""

from __future__ import annotations

import functools
import itertools
import math
import os
from collections.abc import Callable, Iterable
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QImage, QPainter, QPainterPath, QPen

from ... import wrapped_poses
from ...tokens import human
from ...wrapstory import DAYS, MONTH, MONTHS, Face, Story, clock, dates, varied
from .. import bitfine, faces, look
from ..paint import mixed
from . import POST, STAGE, TALL

W, H = float(STAGE[0]), float(STAGE[1])
INK, PAPER, NIGHT, GREY = "#0c0e13", "#f4f1ea", "#050608", "#a9adb6"
MINT, YELLOW, VIOLET, PINK, SKY, LEAF, ROSE = "#5ed6a0", "#e9c46a", "#a08ce0", "#d48fc0", "#6cc4ee", "#a9cc6b", "#f2a7b5"
CORAL = "#ee8375"
PAGES = (MINT, YELLOW, VIOLET, PINK, SKY, LEAF, ROSE, CORAL)
BALL_Y, BALL_UP = 520.0, 140.0  # what goes between the two: under the number, over the words
WIPE, LATE = 0.66, 0.46  # seconds: a sheet over the one before; and after so many its own time begins
CARD = QRectF(0, 0, W, H)
LIKE = {"The Quiet One": "THE WELL RESTED", "The Regular": "THE STEADY HAND", "The Record Breaker": "THE WEEKEND WARRIOR"}
BLACK, DEMI = QFont.Weight.Black, QFont.Weight.DemiBold

Page = Callable[["Posters", QPainter, float, float], None]
Part = Callable[[QPainter, QRectF, float, float, float], None]


# --- easing, letters, a face -------------------------------------------------------------------------------------


def unit(v: float) -> float:
    return max(0.0, min(1.0, v))


def out(v: float) -> float:
    return 1 - (1 - unit(v)) ** 3


def back(v: float, much: float = 1.6) -> float:
    """Past its end a little, and back."""
    v = unit(v) - 1
    return 1 + (much + 1) * v ** 3 + much * v ** 2


def fall(v: float) -> float:
    """From 1 (up) to 0 (down), with two small hops."""
    v = unit(v)
    if v < 0.45:
        return 1 - (v / 0.45) ** 2
    if v < 0.78:
        u = (v - 0.45) / 0.33
        return 0.16 * 4 * u * (1 - u)
    u = (v - 0.78) / 0.22
    return 0.04 * 4 * u * (1 - u)


@functools.cache
def family() -> str:
    """The heaviest letters there are: Windows has them in a family of their own, elsewhere the window's own family."""
    have = set(QFontDatabase.families())
    black = Path(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "seguibl.ttf")
    if "Segoe UI Black" not in have and black.exists():  # without a window Qt has them as a weight of Segoe UI
        found = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(str(black)))
        if found:
            return found[0]
    return next((name for name in ("Segoe UI Black", "Arial Black") if name in have), look.ui_family())


def font(px: float, weight: QFont.Weight) -> QFont:
    f = QFont(family() if weight == BLACK else look.ui_family())
    f.setWeight(weight)
    f.setPixelSize(max(1, round(px)))
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


@functools.lru_cache(maxsize=512)
def written(words: str, weight: QFont.Weight) -> tuple[QPainterPath, float]:
    """Letters as shapes at 100 pixels, and how long they are."""
    f = font(100, weight)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, -3.0 if weight == BLACK else 0.0)
    path = QPainterPath()
    path.addText(QPointF(0, 0), f, words)
    return path, QFontMetricsF(f).horizontalAdvance(words)


def long(words: str, px: float, weight: QFont.Weight = BLACK) -> float:
    return written(words, weight)[1] * px / 100


def text(p: QPainter, x: float, y: float, words: str, px: float, colour: str = INK, *, at: str = "left", wide: float = 0.0,
         weight: QFont.Weight = BLACK) -> float:
    """Words with their foot at y, no longer than `wide`: smaller letters rather. How long they came out."""
    if not words:
        return 0.0
    path, length = written(words, weight)
    k = px / 100
    if wide and length * k > wide:
        k = wide / length
    p.save()
    p.translate(x - length * k * {"left": 0.0, "middle": 0.5, "right": 1.0}[at], y)
    p.scale(k, k)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(colour))
    p.drawPath(path)
    p.restore()
    return length * k


def small(p: QPainter, x: float, y: float, words: str, px: float, colour: str = INK, at: str = "left", wide: float = 0.0,
          since: float = 9.0) -> None:
    says(p, x, y, words, px, since, colour, at=at, weight=DEMI, wide=wide)


@functools.lru_cache(maxsize=512)
def spots(words: str, weight: QFont.Weight) -> tuple[float, ...]:
    """Where each letter begins, at 100 pixels."""
    return tuple(written(words[:n], weight)[1] if n else 0.0 for n in range(len(words)))


Letter = Callable[[int], tuple[float, float, float]]  # which one -> how high over its line, how wide, how tall (0: not there)


def moved(p: QPainter, x: float, y: float, words: str, px: float, colour: str, pose: Letter, *, at: str = "left", wide: float = 0.0,
          weight: QFont.Weight = BLACK) -> float:
    """Words as text() has them, each letter in a pose of its own, on its feet."""
    if not words:
        return 0.0
    length = written(words, weight)[1]
    k = min(px / 100, wide / length) if wide else px / 100
    x -= length * k * {"left": 0.0, "middle": 0.5, "right": 1.0}[at]
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(colour))
    for n, (one, spot) in enumerate(zip(words, spots(words, weight), strict=True)):
        up, sx, sy = pose(n)
        if one == " " or sy <= 0.01:
            continue
        path, own = written(one, weight)
        p.save()
        p.translate(x + (spot + own / 2) * k, y - up)
        p.scale(k * sx, k * sy)
        p.translate(-own / 2, 0)
        p.drawPath(path)
        p.restore()
    return length * k


def says(p: QPainter, x: float, y: float, words: str, px: float, since: float, colour: str = INK, *, at: str = "left", wide: float = 0.0,
         weight: QFont.Weight = BLACK) -> None:
    """Words that grow out of their line, a letter after another, a little too tall at first."""
    each, takes = min(0.028, 0.4 / max(1, len(words))), 0.36
    if since >= takes + each * len(words):
        text(p, x, y, words, px, colour, at=at, wide=wide, weight=weight)
    elif since > 0:
        def pose(n: int) -> tuple[float, float, float]:
            tall = back((since - each * n) / takes, 2.4) if since > each * n else 0.0
            return 0.0, 1 + 0.35 * (1 - tall), max(0.0, tall)
        moved(p, x, y, words, px, colour, pose, at=at, wide=wide, weight=weight)


def number(p: QPainter, x: float, y: float, words: str, px: float, since: float, colour: str = INK, *, at: str = "left", wide: float = 0.0,
           hit: float = 0.0) -> float:
    """A large number: its digits fall from above the page one after another and land on their feet, heavily. hit: struck
    now, 0 to 1 (counted to its end, a ball): it gives. How long it is."""
    takes, each = 0.5, 0.055
    if since >= takes + each * len(words) and hit <= 0:
        return text(p, x, y, words, px, colour, at=at, wide=wide)

    def pose(n: int) -> tuple[float, float, float]:
        t = (since - each * n) / takes
        if t <= 0:
            return 0.0, 1.0, 0.0
        flat = 0.24 * max(0.0, 1 - abs(t - 0.52) / 0.16) + 0.12 * hit
        fast = 0.12 * unit(t / 0.3) if t < 0.45 else 0.0  # longer as it falls
        return (y + 20) * fall(t) if t < 1 else 0.0, 1 + 0.6 * flat - 0.5 * fast, 1 - flat + fast
    return moved(p, x, y, words, px, colour, pose, at=at, wide=wide)


def struck(since: float, long_: float = 0.26) -> float:
    """1 just after something happened, and gone soon."""
    return (1 - since / long_) ** 2 if 0 <= since < long_ else 0.0


def wave(now: float, k: float, every: float = 4.4, lasts: float = 0.42) -> float:
    """0 to 1: now and then a hop goes along a row of them, k its place in it."""
    t = (now + 1.7) % every - 0.075 * k
    return math.sin(math.pi * t / lasts) if 0 < t < lasts else 0.0


def rolled(total: int, share: float) -> str:
    """A number on its way up, in the unit it ends in: 0.0M, 31.2M, 62.4M."""
    if share >= 1:
        return human(total)
    for size, sign in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
        if total >= size * 0.9995:
            value = total / size
            return f"{value * share:.0f}{sign}" if value >= 100 else f"{value * share:.1f}{sign}"
    return f"{total * share:.0f}"


def head(p: QPainter, x: float, y: float, r: float, who: Face, now: float, state: str = "working", *, tint: str = "",
         gaze: tuple[float, float, float] | None = None, smile: float = 0.0, squash: float = 0.0, turn: float = 0.0) -> None:
    """A face with its middle at (x, y); squashed, it stays on its feet."""
    p.save()
    p.translate(x, y + r)
    p.scale(1 + squash * 0.5, 1 - squash)
    at = QPointF(0, -r)
    if turn:
        p.translate(at)
        p.rotate(turn)
        p.translate(-at)
    faces.head(p, at, r, who.cli, tint or who.tint, state, lead=who.lead, key=who.key, kept=True)
    faces.eyes(p, at, r, state, key=who.key, now=now, gaze=gaze, smile=smile)
    p.restore()


def scale_of(p: QPainter) -> float:
    """How many of the screen's pixels one of the page's is."""
    device = p.device()
    return p.worldTransform().m11() * (device.devicePixelRatioF() if device is not None else 1.0)


def bit(p: QPainter, x: float, feet: float, k: float, now: float, title: str, fresh: bool = False) -> None:
    """Bit as the week's title has it, hopping a little. Its pose stands, so it is drawn once (fresh: again, for a picture)."""
    size = round(k * scale_of(p), 2)
    p.save()
    p.translate(x, feet - 3 * k * abs(math.sin(now * 5)))
    p.rotate(2.4 * math.sin(now * 5))
    if fresh:
        bitfine.paint(p, posed(title), k, shadow=False, light=False)
    else:
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(QRectF(-60 * k, -80 * k, 120 * k, 100 * k), kept_bit(title, size))
    p.restore()


def posed(title: str) -> bitfine.bitart.Frame:
    frame = wrapped_poses.pose(LIKE.get(title, title.upper()), (217, 119, 87))
    return bitfine.bitart.Frame(frame.pose, []) if frame.effects else frame


@functools.lru_cache(maxsize=6)
def kept_bit(title: str, k: float) -> QImage:
    image = QImage(math.ceil(120 * k), math.ceil(100 * k), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.scale(image.width() / 120 / k, image.height() / 100 / k)
    p.translate(60 * k, 80 * k)
    bitfine.paint(p, posed(title), k, shadow=False, light=False)
    p.end()
    return image


def far(a: str, b: str) -> float:
    one, two = QColor(a), QColor(b)
    return math.dist((one.red(), one.green(), one.blue()), (two.red(), two.green(), two.blue()))


def ground_for(own: str, tints: Iterable[str], taken: Iterable[str] = (), paper: bool = True, used: Iterable[str] = ()) -> str:
    """The page's colour: its own, unless a head on it would be lost there; then the one that shows them best. taken: not
    these; used: rather not these, they were a page's already. paper: it may be the paper's own white, where no other
    colour does."""
    tints, taken = list(tints), set(taken)
    if used := set(used) - taken:
        fresh = ground_for(own, tints, taken | used, paper=False)
        if min((far(fresh, tint) for tint in tints), default=999.0) >= 60:
            return fresh

    def clear(colour: str) -> float:
        return min((far(colour, tint) for tint in tints), default=999.0)

    if clear(own) >= 60 and own not in taken:
        return own
    free = [colour for colour in PAGES if colour not in taken]
    best = max(free, key=clear)
    return PAPER if paper and clear(best) < 36 else best


def under(ground: str, much: float = 0.10) -> str:
    """The page's colour a shade darker (lighter, on the dark page): what they stand on, and what lies under them."""
    return mixed(ground, PAPER if ground in (INK, NIGHT) else INK, much).name()


def floor(p: QPainter, ground: str, y: float) -> None:
    p.fillRect(QRectF(0, y, W, H - y), QColor(under(ground)))


def lies(p: QPainter, ground: str, x: float, y: float, r: float, up: float = 0.0) -> None:
    """What a head, or Bit, up over the floor hides of it: flat, and smaller the higher it is."""
    r *= max(0.0, 0.92 - up / 300)
    if r > 1:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(under(ground, 0.24)))
        p.drawEllipse(QPointF(x, y), r, r * 0.13)


def crown(who: Face, r: float) -> float:
    """How far over its middle a head ends, a lead's cap on it."""
    return r * (1.6 if who.lead else 1.2)


# --- the show ----------------------------------------------------------------------------------------------------


class Posters:
    def __init__(self, story: Story) -> None:
        self.story = story
        self.month = story.period == MONTH
        self.of = "month" if self.month else "week"
        s = story
        self.kept: tuple[tuple[int, float, float], QImage] | None = None  # stood()
        self.row = varied(s.cast, 14)
        self.crowd = self._crowd()
        self.back = tuple(f for f in s.cast if f.back)[:12]
        pages: list[tuple[Page, float]] = [(opening, 3.4 if len(self.row) > 4 else 2.4), (tokens, 3.4)]
        if s.at_once > 1 and len(self.crowd) > 1:
            pages.append((together, 3.4))
        if s.between and s.yours:
            pages.append((talk, 3.6))
        if s.pair is not None and s.pair[2] > 1:
            pages.append((pingpong, 3.8))
        if s.longest >= 1800 and s.longest_by is not None:
            pages.append((longest, 3.6))
        if s.back and self.back:
            pages.append((returned, 1.9 + 0.32 * min(6, len(self.back)) + 1.5))
        pages.append((summary, 2.9))
        self.pages = tuple(pages)
        ends, at = [], 0.0
        for _, takes in pages:
            at += takes + (LATE if ends else 0.0)
            ends.append(at)
        self.stops = tuple(ends)
        self.grounds = self._grounds()

    def _crowd(self) -> tuple[Face, ...]:
        """Who stands for those at work at once."""
        s = self.story
        many = min(s.at_once, 18, len(s.cast))
        return varied(s.cast, many)

    def _grounds(self) -> dict[Page, str]:
        """Each page's colour: not one of those on it, and never twice after one another."""
        s, found, last, shown = self.story, {}, "", {page for page, _ in self.pages}
        self.first_ground = ""
        for page, own, tints in (
                (tokens, YELLOW, [self.neck(k)[1] for k in range(len(s.steps))]),
                (together, VIOLET, [f.tint for f in self.crowd]),
                (talk, SKY, [f.tint for f in self.row[:8]]),
                (pingpong, PINK, [s.cast[k].tint for k in s.pair[:2]] if s.pair else []),
                (longest, LEAF, [s.cast[s.longest_by].tint] if s.longest_by is not None else []),
                (returned, MINT, [f.tint for f in self.back[:6]])):
            found[page] = ground_for(own, tints, (last,), paper=page is not talk,  # your squares are white
                                     used=[colour for one, colour in found.items() if one in shown])
            last = found[page] if page in shown else last  # the next one comes after the one before, then
        self.first_ground = ground_for(MINT, [f.tint for f in self.row[:2]], (found[tokens], found[together], found[pingpong]))
        return found

    def neck(self, k: int) -> tuple[Face, str]:
        """Who stands on a step's bar: the one that did most of it, in the colour of the project that did."""
        s, step = self.story, self.story.steps[k]
        who = max(s.cast, key=lambda f: f.steps[k] if k < len(f.steps) else 0, default=Face(f"step{k}"))
        return who, who.tint if k < len(who.steps) and who.steps[k] else step.parts[0][0] if step.parts else GREY

    def paint(self, p: QPainter, at: float, now: float) -> None:
        start = 0.0
        for k, (page, _) in enumerate(self.pages):
            if at <= self.stops[k] or k == len(self.pages) - 1:
                here = min(at, self.stops[k]) - start
                if k and here < WIPE:
                    self.stood(p, k - 1, now - here)
                    self.sheet(p, k, here / WIPE, now)
                else:
                    page(self, p, here - (LATE if k else 0.0), now)
                return
            start = self.stops[k]

    def stood(self, p: QPainter, k: int, now: float) -> None:
        """A page as it stood when the next one set off: drawn once and kept, two pages a frame would be too much."""
        size = scale_of(p)
        key = (k, round(now, 2), round(size, 3))
        if self.kept is None or self.kept[0] != key:
            image = QImage(math.ceil(W * size), math.ceil(H * size), QImage.Format.Format_RGB32)
            q = QPainter(image)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            q.scale(size, size)
            self.pages[k][0](self, q, self.pages[k][1], now)
            q.end()
            self.kept = key, image
        image = self.kept[1]
        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(QRectF(0, 0, image.width() / size, image.height() / size), image)
        p.restore()

    def sheet(self, p: QPainter, k: int, go: float, now: float) -> None:
        """The next page on its way over the one before, go of the way gone, and who brings it."""
        page, how = self.pages[k][0], ("up", "left", "right", "down")[k % 4]
        ground = self.grounds.get(page, INK)
        heave = go + 0.035 * math.sin(go * math.tau * 3) * (1 - go)  # in heaves
        far_ = 1 - fall(go) if how == "down" else heave ** 2 * (3 - 2 * heave) * 1.0
        x, y = {"up": (0.0, H * (1 - far_)), "left": (W * (1 - far_), 0.0), "right": (-W * (1 - far_), 0.0), "down": (0.0, -H * (1 - far_))}[how]
        p.save()
        p.setClipRect(QRectF(x, y, W, H), Qt.ClipOperation.IntersectClip)
        page(self, p, go * WIPE - LATE, now)
        p.restore()
        near = 1 - out(go / 0.15)  # it runs up to it
        off = unit((go - 0.6) / 0.4) ** 2 * 1.02  # done, on past the edge and away
        if how == "down":  # by its own weight; a dark bar at its foot, as a blind has
            p.fillRect(QRectF(0, y + H - 16 + 18 * off, W, 16), QColor(INK))
            return
        ones = sorted({f.tint: f for f in reversed(self.row)}.values(), key=lambda f: -far(f.tint, ground))  # one of each colour, the clearest first
        ones = [f for n, f in enumerate(ones[:3]) if not n or far(f.tint, ground) > 60]
        stamp = math.sin(go * math.tau * 3.5)
        if how == "up":
            for n, who in enumerate(ones):
                head(p, W * (n + 0.5) / len(ones), y + 74 + 50 * near - 270 * off + 5 * math.sin(go * math.tau * 3 + n), 78, who, now, gaze=(0.0, -1.0, 0.0), squash=0.10 + 0.05 * stamp)
        elif ones:
            side = 1 if how == "left" else -1  # it is behind the edge it pushes
            head(p, (x if how == "left" else x + W) + side * (112 + 40 * near - 340 * off), H - 122 + 5 * abs(stamp), 116, ones[0], now, gaze=(-side * 1.0, 0.0, 0.0), turn=-side * (13 + 4 * stamp),
                 squash=0.05 * abs(stamp))

    def post(self, p: QPainter) -> None:
        p.save()
        p.scale(POST[0] / W, POST[1] / H)
        summary(self, p, 99.0, 0.3)
        p.restore()

    def tall(self, p: QPainter) -> None:
        upright(self, p)

    # --- the last page's parts --------------------------------------------------------------------------------

    def parts(self) -> list[Part]:
        """What stands beside the title: the tokens, and one or two more of what there was."""
        s = self.story
        out_: list[Part] = [self.part_tokens]
        if s.at_once > 1 and len(self.crowd) > 1:
            out_.append(self.part_together)
        if s.pair is not None and s.pair[2] > 1:
            out_.append(self.part_pair)
        if len(out_) < 3:
            out_.append(self.part_sessions)
        if len(out_) < 3 and s.longest >= 1800 and s.longest_by is not None:
            out_.append(self.part_longest)
        return out_[:3]

    def part_tokens(self, p: QPainter, box: QRectF, k: float, now: float, here: float = 9.0) -> None:
        with_box(p, box, self.grounds[tokens])
        side = necks(self, p, box.adjusted(6 * k, 0, -6 * k, 0), here - 0.15, now, r=30 * k, top=118 * k + 38 * k, room=long(human(self.story.tokens), 112 * k) + 50 * k)
        x = box.left() + 28 * k if side == "left" else box.right() - 28 * k
        number(p, x, box.top() + 118 * k, human(self.story.tokens), 112 * k, here - 0.1, at=side)
        small(p, x + (4 * k if side == "left" else -4 * k), box.top() + 154 * k, "tokens", 28 * k, at=side, since=here - 0.5)
        p.restore()

    def part_together(self, p: QPainter, box: QRectF, k: float, now: float, here: float = 9.0) -> None:
        with_box(p, box, self.grounds[together])
        four = self.crowd[:4]
        step = box.width() / len(four)
        for n, who in enumerate(four):
            head(p, box.left() + step * (n + 0.5), box.bottom() - 52 * k + self.rise(here, n, now) * k, min(54 * k, step * 0.60), who, now, smile=1,
                 gaze=(1.0 if n < len(four) / 2 else -1.0, 0, 0))
        wide = number(p, box.left() + 24 * k, box.top() + 104 * k, str(self.story.at_once), 112 * k, here - 0.1)
        room = box.width() - wide - 56 * k
        size = min(40 * k, 40 * k * room / max(long("at work", 40 * k), long("at once", 40 * k)))  # both the same, whatever the font
        says(p, box.left() + 24 * k + wide + 16 * k, box.top() + 62 * k, "at work", size, here - 0.45)
        says(p, box.left() + 24 * k + wide + 16 * k, box.top() + 104 * k, "at once", size, here - 0.55)
        p.restore()

    def part_pair(self, p: QPainter, box: QRectF, k: float, now: float, here: float = 9.0) -> None:
        with_box(p, box, self.grounds[pingpong])
        a, b, many = self.story.pair or (0, 0, 0)
        r = min(56 * k, (box.height() - 146 * k) / 2.5)  # a cap stays under the words
        foot = box.bottom() - 0.9 * r + self.rise(here, 0, now) * k
        head(p, box.left() + 44 * k, foot, r, self.story.cast[a], now, gaze=(1, -0.3, 0), smile=1)
        head(p, box.right() - 44 * k, foot, r, self.story.cast[b], now, gaze=(-1, -0.3, 0), smile=1)
        number(p, box.center().x(), box.top() + 104 * k, f"{many:,}", 112 * k, here - 0.1, at="middle", wide=box.width() - 40 * k)
        small(p, box.center().x(), box.top() + 138 * k, "messages between two", 22 * k, at="middle", wide=box.width() - 30 * k, since=here - 0.5)
        p.restore()

    def part_sessions(self, p: QPainter, box: QRectF, k: float, now: float, here: float = 9.0) -> None:
        with_box(p, box, ground_for(SKY, [f.tint for f in self.row[:5]], (self.grounds[tokens], self.first_ground, self.grounds[longest])))
        many = self.row[:5]
        step = box.width() / max(1, len(many))
        r = min(56 * k, step * 0.5, (box.height() - 146 * k) / 2.5)
        for n, who in enumerate(many):
            head(p, box.left() + step * (n + 0.5), box.bottom() - 0.95 * r + self.rise(here, n, now) * k, r, who, now, smile=1)
        number(p, box.left() + 24 * k, box.top() + 104 * k, f"{self.story.sessions:,}", 112 * k, here - 0.1)
        small(p, box.left() + 28 * k, box.top() + 138 * k, "sessions" if self.story.sessions > 1 else "session", 24 * k, since=here - 0.5)
        p.restore()

    def part_longest(self, p: QPainter, box: QRectF, k: float, now: float, here: float = 9.0) -> None:
        with_box(p, box, self.grounds[longest])
        head(p, box.right() - 62 * k, box.bottom() - 50 * k + self.rise(here, 0, now) * k, 56 * k, self.story.cast[self.story.longest_by or 0], now, smile=1)
        number(p, box.left() + 24 * k, box.top() + 82 * k, clock(self.story.longest), 74 * k, here - 0.1, wide=box.width() - 40 * k)
        small(p, box.left() + 28 * k, box.top() + 118 * k, "the longest at work", 24 * k, since=here - 0.5)
        p.restore()

    @staticmethod
    def rise(here: float, n: int, now: float) -> float:
        """How far under its place a head at a part's foot still is; and the hop that goes along them now and then."""
        return 130 * (1 - back((here - 0.3 - 0.07 * n) / 0.4, 1.3)) - (13 * wave(now, n) if 1.2 < here < 9 else 0.0)

    def title(self, p: QPainter, box: QRectF, k: float, now: float, here: float = 9.0) -> None:
        """The name of the week, a word a line, and the fact that earned it."""
        with_box(p, box, self.first_ground)
        small(p, box.left() + 40 * k, box.top() + 58 * k, f"My {self.of} made me", 28 * k, since=here - 0.35)
        words, y, came = self.story.title.split(), box.top() + 58 * k, 0.75
        for word in words:
            y += 102 * k
            says(p, box.left() + 36 * k, y, word, 104 * k, here - came, wide=box.width() - 70 * k)
            came += 0.2 + 0.02 * len(word)
        room = box.width() - 80 * k if box.bottom() - y > 261 * k else 0.62 * box.width()  # so low, Bit stands beside it
        small(p, box.left() + 40 * k, y + 46 * k, self.story.why, 26 * k, wide=room, since=here - came - 0.15)
        more = max(1.0, min(1.18, (box.bottom() - y - 46 * k) / (250 * k)))  # a short name leaves them more of the page
        for n, who in enumerate(self.row[:2]):
            head(p, box.left() + (96 + 126 * n) * k * more, box.bottom() - (64 - 12 * n) * k * more + self.rise(here - 0.1, n, now) * k * more, (62 - 12 * n) * k * more, who, now, gaze=(0, 0, 1), smile=1)
        down = 1 - out((here - 0.5) / 0.35) if here < 0.85 else 0.0  # Bit jumps in, once there is a floor
        bit(p, box.right() - (180 - 160 * (more - 1)) * k, box.bottom() - 24 * k + 340 * k * down, 3.7 * k * more, now, self.story.title, fresh=here > 50)
        p.restore()


def with_box(p: QPainter, box: QRectF, colour: str) -> None:
    """A page's part: all that follows stays in it till p.restore()."""
    p.save()
    p.setClipRect(box, Qt.ClipOperation.IntersectClip)
    p.fillRect(box, QColor(colour))


# --- the pages ---------------------------------------------------------------------------------------------------


def opening(s: Posters, p: QPainter, here: float, now: float) -> None:
    """They drop in one by one, and the number counts them."""
    p.fillRect(CARD, QColor(INK))
    row, whole = s.row, s.story.sessions
    floor(p, INK, 620)
    each = 0.13 if len(row) > 4 else 0.34
    landed = [here - 0.35 - each * k - 0.34 for k in range(max(1, len(row)))]  # since each stands; nobody left to: the number alone
    many = sum(since > 0 for since in landed)
    n = whole if many >= len(landed) else round(whole * many / len(landed))
    done = 0.35 + each * len(row) + 0.45
    whole_ = f"{whole:,}"
    px, foot_ = min(540.0, 56_000 / long(whole_, 100)), 598.0  # as it ends: those behind it stand still while it counts
    length, top = long(whole_, px), foot_ - 0.70 * px
    digits = [k for k, one in enumerate(whole_) if one.isdigit()]
    behind = min(len(digits), max(0, len(row) - 1))  # they look over the number, one on each digit
    where = spots(whole_, BLACK)

    def one(k: int, x: float, y: float, r: float, drop: float) -> None:
        """The kth to come, its middle at (x, y) once it is there."""
        since = here - 0.35 - each * k
        if since <= 0:
            return
        land = max(0.0, 1 - abs(since - 0.34) / 0.09)
        nod, hop = 0.03 * math.sin(now * 3 + k), wave(now, k) if here > done + 0.4 else 0.0
        up = drop * fall(since / 0.75) + 0.6 * r * hop
        if k >= behind:
            lies(p, INK, x, y + r - 2, r, up)
        head(p, x, y - up, r, row[k], now, squash=0.24 * land + nod - 0.08 * hop, smile=out((here - done) / 0.3) if k % 3 == 1 else min(1.0, 2 * hop))
    for k in range(behind):
        own = written(whole_[digits[k]], BLACK)[1]
        r = min(0.38 * own * px / 100, (top - 14) / (crown(row[k], 1.0) + 0.42))  # its eyes over the edge, its cap on the page
        one(k, 44 + (where[digits[k]] + own / 2) * px / 100, top - 0.40 * r, r, 560)
    x = 44 + length + 40
    if n:
        hit = max((struck(since, 0.2) for since in landed), default=0.0)
        number(p, 44, foot_, f"{n:,}", px, landed[0] + 0.12, PAPER, wide=length, hit=hit * (1.0 if many == len(landed) else 0.4))
        says(p, x, 344, "sessions" if whole > 1 else "session", 150, landed[0] - 0.3, PAPER, wide=W - x - 44)
    says(p, x, 462, "went to work.", 110, here - done, YELLOW, wide=W - x - 44)
    small(p, x, 178, f"Your {s.of}  ·  {dates(s.story)}", 26, GREY, since=here + 0.05, wide=W - x - 44)
    rest = len(row) - behind
    if rest > 4:
        step = (W - 2 * 60) / (rest - 1)
        r = min(66.0, 0.56 * step)
        for k in range(rest):
            one(behind + k, 60 + k * step, 700 - r, r, 700)
    else:
        r = 96.0
        for k in range(rest):
            one(behind + k, max(x + 86, 700.0) + k * min(200.0, (W - x - 200) / max(1, rest - 1)), 700 - r, min(r, 0.56 * (W - x - 100) / max(1, rest)), 700)


def necks(s: Posters, p: QPainter, box: QRectF, here: float, now: float, *, r: float, top: float, room: float, labels: bool = False) -> str:
    """The bars of the period are necks, a face on each. top and room: how low and how wide the words over them are. They
    stand over the lower half of the bars: that side is told."""
    steps = s.story.steps
    most, wide = max((step.tokens for step in steps), default=0) or 1, box.width() / len(steps)
    foot = box.bottom() - (42 if labels else 0)

    def tallest(side: str) -> float:
        """How tall the best may be for the words to stay clear on that side."""
        best = foot - box.top() - 2.4 * r
        for k, step in enumerate(steps):
            left, right = box.left() + wide * (k + 0.5) - r, box.left() + wide * (k + 0.5) + r
            under = left < box.left() + room if side == "left" else right > box.right() - room
            if under and step.tokens:
                best = min(best, (foot - box.top() - top - 2.5 * r) * most / step.tokens)
        return best

    side = max(("left", "right"), key=tallest)
    full = max(tallest(side), r)
    best = s.story.best
    for k, step in enumerate(steps):
        x = box.left() + wide * (k + 0.5)
        if step.tokens:
            share = step.tokens / most
            grown = max(0.0, back((here - 0.12 * k) / 0.55, 2.2 if k == best else 1.1))
            who, tint = s.neck(k)
            stretch = 1 + 0.09 * wave(now, k, 5.2, 0.6) if here > 1.6 else 1.0  # now and then they look who is taller
            tall = max(full * share, r * (1.0 if labels else 0.35)) * grown * stretch  # the smallest too stands over its day
            sway = 5 * math.sin(now * 2.2 + k) * share * r / 52
            head_y, half = foot - tall + (2.3 * r + box.bottom() - foot) * (1 - unit(grown * 2.5)), r * (0.62 if labels and len(steps) <= 4 else 0.42)  # up from under the page; room for a date
            shape = QPainterPath(QPointF(x - half, box.bottom() + r))
            shape.cubicTo(QPointF(x - half, foot - tall * 0.4), QPointF(x + sway - half, head_y + tall * 0.3), QPointF(x + sway - half, head_y))
            shape.lineTo(QPointF(x + sway + half, head_y))
            shape.cubicTo(QPointF(x + sway + half, head_y + tall * 0.3), QPointF(x + half, foot - tall * 0.4), QPointF(x + half, box.bottom() + r))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(mixed(tint, "#0a0a0c", 0.30).name()))
            p.drawPath(shape)
            p.save()  # the light on its one side, as on the heads
            p.setClipPath(shape, Qt.ClipOperation.IntersectClip)
            p.translate(half * 1.45, 0)
            p.setBrush(QColor(mixed(tint, "#0a0a0c", 0.12).name()))
            p.drawPath(shape)
            p.restore()
            aim = (0.0, 0.8, 0.0) if k == best else (math.copysign(0.8, best - k), -0.7 * (1 - share), 0.0)
            head(p, x + sway, head_y, r, who, now, "working" if share > 0.12 else "waiting", tint=tint,
                 gaze=aim if here > 1.4 and math.sin(now * 0.7 + k) > -0.5 else None, smile=1.0 if k == best else 0.0)
        if labels:
            small(p, x, box.bottom() - 14, step.short, 24, "#ffffff" if step.tokens and long(step.short, 24, DEMI) < r * (1.2 if len(steps) <= 4 else 0.8) else INK, at="middle", since=here - 0.12 * k)
    return side


def tokens(s: Posters, p: QPainter, here: float, now: float) -> None:
    p.fillRect(CARD, QColor(s.grounds[tokens]))
    count = rolled(s.story.tokens, out(here / 1.5) if here < 1.5 else 1.0)
    best = s.story.steps[s.story.best]
    what = f"The week to {best.last.day} {MONTHS[best.last.month - 1]}" if s.month else DAYS[best.first.weekday()]
    alone = f"{what} alone: {human(best.tokens)}."
    room = max(long(human(s.story.tokens), 232), long(f"tokens in a {s.of}.", 62), long(alone, 44, DEMI)) + 60
    side = necks(s, p, QRectF(30, 0, 1220, H), here - 0.1, now, r=60 if len(s.story.steps) > 4 else 78, top=352, room=room, labels=True)
    x, back_ = (48, 1) if side == "left" else (W - 48, -1)
    number(p, x, 232, count, 232, here, at=side, wide=760, hit=struck(here - 1.5))
    says(p, x + 10 * back_, 300, f"tokens in a {s.of}.", 62, here - 0.8, at=side)
    if here > 2.0 and sum(1 for step in s.story.steps if step.tokens) > 1:
        small(p, x + 12 * back_, 356, alone, 44, at=side, since=here - 2.0)


def seats(many: int) -> list[tuple[float, float, float]]:
    """(x, y, r) of a crowd at the page's foot, those at the back first."""
    if many <= 4:
        r = min(184.0, 0.56 * W / many)
        return [(W * (k + 0.5) / many if many > 2 else W * (0.27 + 0.46 * k), 744 - r, r) for k in range(many)]
    rows = 2 if many <= 9 else 3
    out_, left = [], many
    for row in range(rows):
        here = left if row == rows - 1 else many // rows
        left -= here
        r = 640 / max(5, many // rows + 1) * 1.16
        out_ += [((k + 0.5 + (0.0 if row % 2 else 0.25)) * W / (here + 0.25), 716 - r * 0.55 - (rows - 1 - row) * r * 1.12, r) for k in range(here)]
    return out_


def together(s: Posters, p: QPainter, here: float, now: float) -> None:
    """They push in beside each other until the page is full."""
    p.fillRect(CARD, QColor(s.grounds[together]))
    crowd, places, whole = s.crowd, seats(len(s.crowd)), s.story.at_once
    each = min(0.38, 1.6 / len(crowd))
    came = sum(here > 0.15 + each * k for k in range(len(crowd)))
    n = whole if came >= len(crowd) else max(1, round(whole * came / len(crowd)))
    done = 0.15 + each * len(crowd) + 0.1
    order = sorted(range(len(crowd)), key=lambda k: places[k][1])
    for k in order:
        x, y, r = places[k]
        since = here - 0.15 - each * k
        if since <= 0:
            continue
        push = 0.0  # the next one makes room for itself
        for later in range(k + 1, min(len(crowd), k + 4)):
            hit = here - 0.15 - each * later
            if 0 < hit < 0.5:
                push -= 0.14 * r * math.sin(math.pi * hit / 0.5) / (later - k)
        aim = (1.0 if x < W / 2 else -1.0, 0.0 if int(now * 1.4 + k) % 3 else -0.6, 0.0)
        hop = wave(now, x / W * 9) if here > done + 0.6 else 0.0
        head(p, x + push, y + 2.3 * r * (1 - back(since / 0.45, 1.3)) - 0.2 * r * hop, r, crowd[k], now, gaze=aim if here > done + 0.2 else None,
             smile=out((here - done - 0.5) / 0.4), squash=0.05 * math.sin(now * 7 + k) - 0.05 * hop if here > done else 0.12 * struck(since - 0.3))
    last = here - 0.15 - each * (len(crowd) - 1)
    wide = number(p, 48, 232, str(n), 250, here, hit=max(struck(last, 0.3), 0.4 * struck((here - 0.15) % each, 0.16) if last < 0 < here - 0.15 else 0.0))
    says(p, 48 + wide + 34, 146, "at work", 100, here - done)
    says(p, 48 + wide + 34, 232, "at once.", 100, here - done - 0.12)
    if here > done + 0.4 and (when := s.story.at_once_at) is not None:
        small(p, W - 48, 84, f"{DAYS[when.weekday()]}, {when:%H:%M}" if not s.month else f"{when.day} {MONTHS[when.month - 1]}, {when:%H:%M}", 42, at="right", since=here - done - 0.5)


def talk(s: Posters, p: QPainter, here: float, now: float) -> None:
    """Every message a square on a wall: yours, white, a short row; then theirs, and those who wrote them stand on it as
    it grows."""
    p.fillRect(CARD, QColor(s.grounds[talk]))
    yours, theirs = s.story.yours or 0, s.story.between or 0
    per, across, size, gap = max(1, math.ceil((yours + theirs) / 195)), 39, 26.0, 5.0
    mine, all_ = max(1, round(yours / per)), max(2, round((yours + theirs) / per))
    laid = mine * unit(here / 0.8) + (all_ - mine) * unit((here - 1.0) / 1.5)
    seen = math.ceil(laid)
    left = (W - across * (size + gap) + gap) / 2
    rows = math.ceil(all_ / across)
    top = H - 34 - min(rows, laid / across + 1.0 * unit(here / 0.8)) * (size + gap)
    crowd = s.row[:8]
    last = left + min(across, laid % across) * (size + gap)
    for k, who in enumerate(crowd):  # they are there first, and go up with it
        came = here + 0.3 - 0.05 * k
        if came > 0:
            x = 112 + k * (W - 224) / max(1, len(crowd) - 1) if len(crowd) > 1 else W / 2
            turn = 1.0 if (last > x if here < 2.5 else int(now * 1.1 + k * 0.6) % 2) else -1.0
            head(p, x, top - 44 + 170 * (1 - back(came / 0.4)), 64, who, now, gaze=(turn, 0.5 if here < 2.5 else 0.0, 0.0),
                 smile=0.6 * unit((here - 1.0) / 0.3), squash=0.04 * math.sin(now * 8 + k))
    p.setPen(Qt.PenStyle.NoPen)
    newest = int(now * 9) % max(1, all_ - mine)
    for k in range(min(seen, all_)):
        col, row = k % across, k // across
        hop = 7.0 if here > 2.6 and k - mine == newest else 0.0  # they go on: here and there one jumps
        if here < 2.6 and (fresh := (laid - k) / (5 if k >= mine else 3)) < 1:  # each drops on the ones under it
            hop = 46 * (1 - max(0.0, fresh)) ** 2
        p.fillRect(QRectF(left + col * (size + gap), H - 34 - (row + 1) * (size + gap) - hop, size, size), QColor("#ffffff" if k < mine else INK))
    plate = max(long(f"{yours:,}", 130), long("messages from you.", 40, DEMI)) + 48  # white on dark, as its squares are white
    p.fillRect(QRectF(36, 36, plate, 184), QColor(INK))
    p.save()
    p.setClipRect(QRectF(36, 36, plate, 184), Qt.ClipOperation.IntersectClip)
    number(p, 60, 148, f"{round(yours * unit(here / 0.8)):,}", 130, here + 0.35, "#ffffff", hit=0.7 * struck(here - 0.8))
    p.restore()
    small(p, 60, 200, "messages from you.", 40, "#ffffff", since=here + 0.2)
    if here > 1.0:
        number(p, W - 48, 232, f"{round(theirs * out((here - 1.0) / 1.5)):,}", 232, here - 1.0, at="right", wide=800, hit=struck(here - 2.5))
        says(p, W - 56, 314, "between themselves.", 62, here - 1.6, at="right")
    if here > 2.8 and s.story.your_words and s.story.their_words and (each := round(s.story.their_words / s.story.your_words)) > 1:
        small(p, W - 58, 370, f"One word of yours, {each} back.", 42, at="right", since=here - 2.8)


def pingpong(s: Posters, p: QPainter, here: float, now: float) -> None:
    """The two who wrote each other most, and what goes between them."""
    p.fillRect(CARD, QColor(s.grounds[pingpong]))
    a, b, many = s.story.pair or (0, 0, 0)
    part, hits = (now / 0.36) % 1.0, int(now / 0.36)
    go = part if hits % 2 == 0 else 1 - part
    near = max(0.0, 1 - part / 0.18)
    number(p, W / 2, 300, f"{round(many * out((here - 0.3) / 2.4)):,}", 330, here, at="middle", wide=620, hit=0.35 * near if here < 2.7 else struck(here - 2.7))
    says(p, W / 2, 688, "messages between these two.", 70, here - 1.0, at="middle")
    x, y = 330 + 620 * go, BALL_Y - BALL_UP * math.sin(math.pi * part)
    for left, who in ((True, s.story.cast[a]), (False, s.story.cast[b])):
        hit = near if (hits % 2 == 0) == left else 0.0
        come = 420 * (1 - back((here - 0.05) / 0.5, 1.2))  # in from its side
        fx = 150 - 22 * hit - come if left else W - 150 + 22 * hit + come
        dx, dy = x - fx, y - 440
        away = max(1.0, math.hypot(dx, dy))
        head(p, fx, 440, 168, who, now, gaze=(dx / away, dy / away, 0.0), squash=0.08 * hit, smile=out((here - 2.6) / 0.4))
        if name := s.story.called(who):
            small(p, fx, 250, name, 30, at="middle", wide=236)
    p.setPen(Qt.PenStyle.NoPen)
    if here < 0.5:
        return
    for k in reversed(range(5)):  # the message: a square, and the smaller ones after it
        lag = max(0.0, part - 0.055 * k)
        g, side = lag if hits % 2 == 0 else 1 - lag, 46 - 9 * k
        p.fillRect(QRectF(330 + 620 * g - side / 2, BALL_Y - BALL_UP * math.sin(math.pi * lag) - side / 2, side, side), QColor(INK))


def longest(s: Posters, p: QPainter, here: float, now: float) -> None:
    """The one that did not stop: its neck is as long as it worked, an hour from line to line."""
    ground = s.grounds[longest]
    p.fillRect(CARD, QColor(ground))
    who, whole = s.story.cast[s.story.longest_by or 0], s.story.longest
    share = out((here - 0.2) / 2.2)
    number(p, 48, 232, clock(whole * share if share < 1 else whole), 210, here, wide=W - 110, hit=struck(here - 2.4))
    small(p, 60, 296, "One of them went on and on." if whole >= 7200 else "The longest at one go.", 44, since=here - 0.5)
    hours = whole / 3600
    every = next(n for n in (0.25, 0.5, 1, 2, 4, 6, 12, 24, 48) if hours / n <= 8 or n == 48)
    left, right, y, r = -40.0, W - 176, 500.0, 136.0
    tip = left + 60 + (right - left - 60) * share
    n = every
    while n < hours:  # the lines stand; the neck goes over them
        x = left + 60 + (right - left - 60) * n / hours
        p.fillRect(QRectF(x - 1.5, 400, 3, 246), QColor(mixed(ground, INK, 0.35 if x < tip else 0.16).name()))
        small(p, x, 690, f"{n:g}h" if n >= 1 else f"{n * 60:g}m", 34, at="middle")
        n += every
    neck = QPainterPath(QPointF(left, y))
    bend = [QPointF(left + (tip - left) * k / 4, y + 20 * math.sin(now * 2.4 + k * 1.7) * (0 if k in (0, 4) else 1)) for k in range(5)]
    for one, two in itertools.pairwise(bend):
        half = (two.x() - one.x()) / 2
        neck.cubicTo(QPointF(one.x() + half, one.y()), QPointF(two.x() - half, two.y()), two)
    p.setBrush(Qt.BrushStyle.NoBrush)

    def band(colour: QColor, thick: float) -> QPen:
        return QPen(colour, thick, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(band(QColor(mixed(who.tint, "#0a0a0c", 0.34).name()), 108))
    p.drawPath(neck)
    other = QPainterPath()  # a scarf: another shade from line to line
    for k in range(1, math.ceil(hours / every), 2):
        a = left + 60 + (right - left - 60) * k * every / hours
        other.addRect(QRectF(a, 0, (right - left - 60) * every / hours, H))
    p.save()
    p.setClipPath(other, Qt.ClipOperation.IntersectClip)
    p.setPen(band(QColor(mixed(who.tint, "#0a0a0c", 0.16).name()), 108))
    p.drawPath(neck)
    p.restore()
    p.setPen(band(QColor(mixed(who.tint, "#0a0a0c", 0.48).name()), 16))  # its underside
    p.drawPath(neck.translated(0, 46))
    tired = here > 2.9 and math.sin(now * 0.9) > 0.55
    head(p, tip, y, r, who, now, "waiting" if tired else "working", gaze=(1.0, 0.0, 0.0) if share < 1 else None, turn=3 * math.sin(now * 2.4 + 5),
         squash=0.16 * struck(here - 2.4, 0.4), smile=out((here - 2.5) / 0.3) if not tired else 0.0)
    if name := s.story.called(who):
        small(p, tip, y - crown(who, r) - 12, name, 30, at="middle", wide=max(120.0, 2 * min(tip, W - tip) - 32))


def returned(s: Posters, p: QPainter, here: float, now: float) -> None:
    """Dark, and they sleep; then one after another is back, and with each its part of the page has its light again."""
    who, whole = s.back[:6], s.story.back
    begin, ground = 1.0, s.grounds[returned]
    lit = begin + 0.32 * len(who) + 0.45
    p.fillRect(CARD, QColor(NIGHT if here <= lit else ground))
    r, stand = (142.0 if len(who) <= 3 else 128.0 if len(who) == 4 else 104.0), 650.0
    room = W / (len(who) + 1)  # Bit has a place among them
    y = stand - r
    places = [room * (k + 0.5 + (k >= (len(who) + 1) // 2)) for k in range(len(who))]
    mine = room * ((len(who) + 1) // 2 + 0.5)
    if here <= lit:
        n = sum(here > begin + 0.32 * k for k in range(len(who)))
        newest = here - begin - 0.32 * (n - 1)

        def words(colour: str) -> None:
            if n:
                number(p, 60, 150, f"{whole if n == len(who) else n} back.", 84, 9.0, colour, wide=W - 120, hit=struck(newest))
            else:
                says(p, 60, 150, "The computer restarted." if s.story.restart else "They had stopped.", 84, here + 0.3, colour, wide=W - 120)
        words(PAPER)
        for k, x in enumerate(places):
            head(p, x, y + 3 * math.sin(now * 1.6 + k), r, who[k], now, "closed", tint=mixed(who[k].tint, NIGHT, 0.6).name())
        for k in range(8):  # it starts again
            a = math.tau * k / 8
            tone = QColor(mixed(PAPER, NIGHT, 0.15 + 0.8 * (((now * 1.2) % 1 * 8 - k) % 8) / 8).name())
            p.fillRect(QRectF(mine + 34 * math.cos(a) - 7, y + 34 * math.sin(a) - 7, 14, 14), tone)
        light, left = QPainterPath(), 0.0  # up from the foot of the page, one part each
        for k in range(n):
            right = places[k + 1] - room / 2 if k + 1 < len(who) else W
            high = H * out((here - begin - 0.32 * k) / 0.4)
            light.addRect(QRectF(left, H - high, right - left, high))
            left = right
        if n:
            p.save()
            p.setClipPath(light, Qt.ClipOperation.IntersectClip)
            p.fillRect(CARD, QColor(ground))
            floor(p, ground, 600)
            words(INK)
            for k, x in enumerate(places[:n]):
                since = here - begin - 0.32 * k
                up = 24 * abs(math.sin(now * 5 + k * 0.7)) * unit(since / 0.4)
                lies(p, ground, x, stand, r, up)
                head(p, x, y - up, r, who[k], now, gaze=(0, 0, out(since / 0.3)),
                     smile=out((since - 0.15) / 0.2), squash=-0.16 * struck(since, 0.35))
            p.restore()
        return
    since = here - lit
    floor(p, ground, 600)
    for k, x in enumerate(places):
        up = 24 * abs(math.sin(now * 5 + k * 0.7)) * unit(since / 0.2)
        lies(p, ground, x, stand, r, up)
        head(p, x, y - up, r, who[k], now, gaze=(0, 0, 1.0), smile=1.0)
    lies(p, ground, mine, 672, 76 * unit(since / 0.4))
    bit(p, mine, 676 + 300 * (1 - back(since / 0.4)), min(4.4, room / 58), now, "The Comeback Kid")
    number(p, W / 2, 190, f"{whole} came back.", 190, since, at="middle", wide=W - 90)


# --- the last page, and the picture to share ---------------------------------------------------------------------


def foot(p: QPainter, s: Posters, box: QRectF, px: float, here: float) -> None:
    small(p, box.left() + 40, box.bottom() - 20, "tabmancer Wrapped", px, PAPER, since=here)
    small(p, box.center().x(), box.bottom() - 20, dates(s.story), px, GREY, at="middle", wide=box.width() * 0.29, since=here - 0.1)
    small(p, box.right() - 40, box.bottom() - 20, "github.com/SinanTufekci/tabmancer", px, GREY, at="right", wide=box.width() * 0.31, since=here - 0.2)


def summary(s: Posters, p: QPainter, here: float, now: float) -> None:
    """The title on the left, three pages of the week beside it. They come one after another, each with its weight: the
    ones that are there give way a little as the next one knocks against them."""
    p.fillRect(CARD, QColor(INK))
    gap, low = 8.0, H - 56
    x = 600 + gap
    wide = W - x
    first, *rest = s.parts()
    when = [-0.22, 0.2] + [0.52 + 0.2 * k for k in range(len(rest))]  # each sets off; it is there 0.3 later

    def way(n: int) -> float:
        """How far the nth still has to go: faster and faster, and a small way back from the knock."""
        t = (here - when[n]) / 0.3
        return 1 - unit(t) ** 2 if t < 1 else 0.035 * math.sin(math.pi * unit((t - 1) / 0.7))

    def knock(n: int) -> float:
        t = (here - when[n] - 0.3) / 0.28
        return 14 * math.sin(math.pi * t) if 0 < t < 1 else 0.0
    s.title(p, QRectF(-knock(1), -low * way(0), 600, low), 1.0, now, here - 0.3)
    top = sum(knock(n) for n in range(2, len(when)))
    first(p, QRectF(x + wide * way(1), -top, wide, 372), 1.0, now, here - when[1] - 0.3)
    each = (wide - gap * (len(rest) - 1)) / len(rest)
    for k, part in enumerate(rest):
        part(p, QRectF(x + k * (each + gap), 372 + gap + 340 * way(2 + k), each, low - 372 - gap), 1.0, now, here - when[2 + k] - 0.3)
    p.fillRect(QRectF(0, low, W, H - low), QColor(INK))
    foot(p, s, CARD, 24, here - 1.5)


def upright(s: Posters, p: QPainter) -> None:
    """The same for a story, 1080 x 1920: under one another."""
    w, h, gap = float(TALL[0]), float(TALL[1]), 12.0
    p.fillRect(QRectF(0, 0, w, h), QColor(INK))
    a = QRectF(0, 0, w, 900)
    s.title(p, a, 1.5, 0.3, 99.0)
    first, *rest = s.parts()
    b = QRectF(0, a.bottom() + gap, w, 500)
    first(p, b, 1.6, 0.3, 9.0)
    each = (w - gap * (len(rest) - 1)) / len(rest)
    for k, part in enumerate(rest):
        part(p, QRectF(k * (each + gap), b.bottom() + gap, each, h - 120 - b.bottom() - gap), 1.5, 0.3, 9.0)
    small(p, 56, h - 46, "tabmancer Wrapped", 34, PAPER)
    small(p, w - 56, h - 46, dates(s.story), 34, GREY, at="right")
