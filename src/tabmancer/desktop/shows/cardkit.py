"""What the card and its pictures are drawn with (card.py, cardpics.py): straight boxes, pixel letters, words, faces
and Bit, and the curves things move by."""

from __future__ import annotations

import functools
import math
import re
from collections.abc import Iterable
from contextlib import contextmanager
from dataclasses import dataclass, replace

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath

from ... import card as pixels
from ...bitart import Effect, Frame
from .. import bitfine, faces, look
from ..bitacts import eyes, hang, up
from ..bitfine import Fine
from . import gamebit

CREAM, INK, ROSE = "#f3ead6", "#23222e", "#e7bfc5"
Colour = str | QColor


@dataclass(frozen=True)
class Who:
    """A face in a picture."""

    cli: str
    tint: str
    lead: bool = False
    key: str = ""


# --- numbers -------------------------------------------------------------------------------------------------

def mix(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def part(t: float, a: float, b: float) -> float:
    """How much of the time from a to b is over, 0 to 1."""
    return max(0.0, min(1.0, (t - a) / (b - a)))


def ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def out(x: float) -> float:
    return 1 - (1 - max(0.0, min(1.0, x))) ** 3


def over(x: float, much: float = 1.7) -> float:
    """There, a little too far, and back."""
    x = max(0.0, min(1.0, x)) - 1
    return x * x * ((much + 1) * x + much) + 1


def arc(x: float) -> float:
    """Up and down again, 0 to 1 to 0."""
    return math.sin(math.pi * max(0.0, min(1.0, x)))


def fall(t: float, long: float = 0.3, bounces: float = 1.0) -> float:
    """How high something that began to fall at 0 still is: 1, then 0 and a bounce or two."""
    if t < long:
        return 1 - max(0.0, t / long) ** 2
    since = (t - long) / long
    return 0.16 * bounces * abs(math.sin(since * 2.6)) * max(0.0, 1 - since / 2.4)


# --- colours, boxes, letters ------------------------------------------------------------------------------------

def tone(c: Colour, alpha: float = 255) -> QColor:
    out_ = QColor(c)
    out_.setAlpha(max(0, min(255, round(alpha * out_.alpha() / 255))))
    return out_


def blend(a: Colour, b: Colour, t: float) -> QColor:
    a, b = QColor(a), QColor(b)
    t = max(0.0, min(1.0, t))
    return QColor(round(mix(a.red(), b.red(), t)), round(mix(a.green(), b.green(), t)), round(mix(a.blue(), b.blue(), t)))


def box(p: QPainter, x: float, y: float, w: float, h: float, c: Colour) -> None:
    """Without soft edges where it stands straight: boxes side by side show no seam."""
    soft = QPainter.RenderHint.Antialiasing
    p.setRenderHint(soft, abs(p.transform().m12()) > 1e-6)
    p.fillRect(QRectF(x, y, w, h), tone(c))
    p.setRenderHint(soft, True)


def boxes(p: QPainter, many: list[QRectF], c: Colour) -> None:
    """Many boxes of one colour in one go: a picture has hundreds."""
    soft = QPainter.RenderHint.Antialiasing
    p.setRenderHint(soft, abs(p.transform().m12()) > 1e-6)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(tone(c))
    p.drawRects(many)
    p.setRenderHint(soft, True)


@functools.lru_cache(256)
def stepped(x: float, y: float, w: float, h: float, s: float) -> QPainterPath:
    """A box whose corners go in pixel steps."""
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.WindingFill)
    path.addRect(x + 2 * s, y, w - 4 * s, h)
    path.addRect(x + s, y + s, w - 2 * s, h - 2 * s)
    path.addRect(x, y + 2 * s, w, h - 4 * s)
    return path.simplified()


@functools.lru_cache(2048)
def _glyphs(text: str) -> QPainterPath:
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.WindingFill)
    for i, char in enumerate(text):
        for r, row in enumerate(pixels.FONT.get(char, pixels.FONT["?"])):
            c = 0
            while c < 5:
                n = len(row[c:5]) - len(row[c:5].lstrip("1"))
                if n:
                    path.addRect(i * 6 + c, r, n + 0.4, 1)  # a little bolder than its pixels
                c += max(1, n)
    return path


def wide(text: str, s: float) -> float:
    return (len(text) * 6 - 1) * s


def pix(p: QPainter, x: float, y: float, text: str, s: float, c: Colour, align: str = "l", most: float = 0.0) -> None:
    """Pixel letters, their top at y, a pixel s wide; less when they would be wider than `most`: then their middle
    stays where it was."""
    if most and wide(text, s) > most:
        y, s = y + 3.5 * (s - most / wide(text, 1)), most / wide(text, 1)
    x -= {"l": 0, "c": wide(text, s) / 2, "r": wide(text, s)}[align]
    p.save()
    p.translate(x, y)
    p.scale(s, s)
    p.fillPath(_glyphs(text), tone(c))
    p.restore()


def font(size: float, light: bool = False) -> QFont:
    f = QFont(look.ui_family())
    f.setPixelSize(max(1, round(size)))
    f.setWeight(QFont.Weight.Normal if light else QFont.Weight.DemiBold)
    return f


@functools.lru_cache(1024)
def said_wide(text: str, size: float, light: bool = False) -> float:
    return QFontMetricsF(font(size, light)).horizontalAdvance(text)


def say(p: QPainter, x: float, y: float, text: str, size: float, c: Colour, align: str = "l", light: bool = False,
        most: float = 0.0) -> None:
    """Words, their line at y; smaller when they would be wider than `most`."""
    if most and said_wide(text, size, light) > most:
        size = math.floor(size * most / said_wide(text, size, light))
    p.setFont(font(size, light))
    p.setPen(tone(c))
    p.drawText(QPointF(x - {"l": 0, "c": 0.5, "r": 1}[align] * said_wide(text, size, light), y), text)
    p.setPen(Qt.PenStyle.NoPen)


def lines(text: str, size: float, most: float) -> list[str]:
    """The words in lines no wider than `most`."""
    rows: list[str] = []
    for word in re.sub(r"(\dh) (\d)", "\\1\u00a0\\2", text).split(" "):  # 4h 02m stays in one piece
        if rows and said_wide(f"{rows[-1]} {word}", size) <= most:
            rows[-1] += f" {word}"
        else:
            rows.append(word)
    return rows


@contextmanager
def held(p: QPainter):
    p.save()
    try:
        yield
    finally:
        p.restore()


@contextmanager
def slid(p: QPainter, u: float, gone: float = 0.0):
    """In from a little below since u (seconds), out upwards since `gone`."""
    here, left = out(u / 0.24), ease(gone / 0.16)
    p.save()
    p.setOpacity(p.opacity() * here * (1 - left))
    p.translate(0, 26 * (1 - here) - 26 * left)
    try:
        yield
    finally:
        p.restore()


# --- who is in it --------------------------------------------------------------------------------------------------

def face(p: QPainter, x: float, y: float, r: float, who: Who, now: float, state: str = "working", *, turn: float = 0.0,
         glad: float = 0.0, gaze: tuple[float, float] = (0.0, 0.0), smile: float | None = None) -> None:
    """glad: from 0 to 1, its eyes two arches from a third on; gaze: where it looks then."""
    if r < 1:
        return
    with held(p):
        p.translate(x, y)
        p.rotate(turn)
        at = QPointF(0, 0)
        faces.head(p, at, r, who.cli, who.tint, state, lead=who.lead, key=who.key, kept=True)
        looks = (*gaze, glad) if glad or gaze != (0.0, 0.0) else None
        faces.eyes(p, at, r, state, key=who.key, now=now, gaze=looks, smile=glad if smile is None else smile)


def bit(p: QPainter, x: float, y: float, k: float, pose: Fine, fx: Iterable[Effect] = (), jet=None, shadow: bool = False) -> None:
    """Bit, the feet at (x, y)."""
    with held(p):
        p.translate(x, y)
        bitfine.paint(p, Frame(pose, list(fx)), k, jet=jet, shadow=shadow)


def toward(a: Fine, b: Fine, u: float) -> Fine:
    """From one pose to another, u of the way."""
    return gamebit.between(Frame(a, []), Frame(b, []), ease(u)).pose


def leap(a: Fine, b: Fine, u: float) -> Fine:
    """From one pose to another by a small hop: down into its knees, up, and it lands in the other."""
    if u >= 1:
        return b
    pose, low, high = toward(a, b, part(u, 0.15, 0.7)), arc(part(u, 0, 0.35)) + 0.7 * arc(part(u, 0.8, 1)), arc(part(u, 0.25, 0.85))
    return replace(pose, squash=pose.squash * (1 - 0.13 * low + 0.05 * high), lift=pose.lift + 9 * high, knees=0.35 * high)


def stand(now: float, **more) -> Fine:
    b = math.sin(now * 2.2)
    arm = hang(9 + 1.6 * b)
    return replace(Fine(squash=1 + 0.01 * b, head_y=-0.45 * b, left=arm, right=arm), **more)


def walk(t: float, way: int = 1, **more) -> Fine:
    s, c = math.sin(t * 11), math.cos(t * 11)
    return replace(Fine(turn=38 * way, left_foot=max(0.0, s) * 3.4, right_foot=max(0.0, -s) * 3.4,
                        steps=(3.6 * c, -3.6 * c), head_y=-abs(s), lean=3 * way, left=hang(12 + 16 * s),
                        right=hang(12 - 16 * s), antenna=-6 * way), **more)


def cheer(now: float, **more) -> Fine:
    s = math.sin(now * 9)
    return replace(Fine(lids=eyes("happy"), blush=True, left=up(-4 + 16 * s), right=up(-4 - 16 * s), tilt=3 * s,
                        head_y=-abs(s)), **more)


def dangling(now: float, **more) -> Fine:
    """Sitting on an edge."""
    legs = (24 * math.sin(now * 3), 24 * math.sin(now * 3 + 2.4))
    return replace(Fine(sitting=True, dangle=True, swing=legs, left=hang(17), right=hang(17)), **more)


def puffs(p: QPainter, x: float, y: float, half: float, u: float, c: Colour, n: int = 7) -> None:
    """The dust of something that landed: u of its time is over."""
    if 0 < u < 1:
        for i in range(n):
            s = (10 - i) * (1 - u) * 1.3
            for side in (-1, 1):
                box(p, x + side * (half + 90 * out(u) * (i + 2) / n), y - s - 34 * arc(u) * ((i * 37 % 10) / 10), s, s, c)
