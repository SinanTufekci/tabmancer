"""What the New window's cards are painted with: words on a line, ticks, one of a few, five steps of effort, a field
that opens a list, a head wide awake; and Painted, a widget whose places (its spots, by key) take a click."""

from __future__ import annotations

import functools
import zlib
from collections.abc import Iterable, Sequence
from dataclasses import replace

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QHelpEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import QToolTip, QWidget

from .. import picks
from ..facemarks import Own
from . import faces, look, poses
from .graphspace import LONE_TINTS
from .paint import clamp, mixed, tinted

PICKED, PICKED_EDGE, LOOSE_EDGE = "#363640", "#85858f", "#33333b"  # one of a few: the picked one, its edge, the others'
GREY_HEAD = "#8d8d98"  # a CLI's head that is not picked
FIELD = mixed(look.CARD, "#ffffff", 0.035).name()
CUT = Qt.TextElideMode


@functools.lru_cache(maxsize=64)
def font(size: float, bold: bool = False, mono: bool = False) -> QFont:
    return look.font(size, bold) if mono else look.ui_font(size, bold)


@functools.lru_cache(maxsize=64)
def metrics(size: float, bold: bool = False, mono: bool = False) -> QFontMetricsF:
    return QFontMetricsF(font(size, bold, mono))


def width(words: str, size: float, bold: bool = False, mono: bool = False) -> float:
    return metrics(size, bold, mono).horizontalAdvance(words)


def hue(project: str) -> str:
    """A project's own colour, as its lone sessions have it in Space."""
    return LONE_TINTS[zlib.crc32(project.encode("utf-8", "surrogatepass")) % len(LONE_TINTS)]


def say(p: QPainter, x: float, middle: float, words: str, ink: str, size: float = 9.4, bold: bool = False,
        mono: bool = False, *, room: float = 1e9, alpha: float = 1.0, right: bool = False, centre: bool = False,
        cut: CUT = CUT.ElideRight) -> float:
    """Words on one line round `middle`, cut to `room` with '…'; how wide they came."""
    m = metrics(size, bold, mono)
    if m.horizontalAdvance(words) > room:
        words = m.elidedText(words, cut, max(0.0, room))
    wide = m.horizontalAdvance(words)
    p.setFont(font(size, bold, mono))
    p.setPen(tinted(ink, 255 * alpha))
    p.drawText(QPointF(round(x - wide if right else x - wide / 2 if centre else x),
                       round(middle + (m.ascent() - m.descent()) / 2)), words)
    return wide


def wrap(words: str, size: float, room: float, most: int) -> list[str]:
    """The words on `most` lines at the most, the last one cut with '…'."""
    out: list[str] = []
    line, left = "", words.split()
    while left:
        word = left.pop(0)
        tried = f"{line} {word}".strip()
        if width(tried, size) <= room or not line:
            line = tried
        elif len(out) == most - 1:
            line = " ".join([line, word, *left])
            break
        else:
            out.append(line)
            line = word
    return [*out, metrics(size).elidedText(line, CUT.ElideRight, room)] if line else out


def box(p: QPainter, r: QRectF, fill: str, edge: str = "", radius: float = 4.0, alpha: float = 1.0,
        wide: float = 1.0) -> None:
    p.setPen(QPen(tinted(edge, 255 * alpha), wide) if edge else Qt.PenStyle.NoPen)
    p.setBrush(tinted(fill, 255 * alpha) if fill else Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5) if edge else r, radius, radius)


def stage(p: QPainter, r: QRectF, tint: str) -> None:
    """The card a session or a team stands on, a breath of its colour in it."""
    box(p, r, mixed(look.CARD, tint, .07).name(), mixed(look.LINE, tint, .22).name())


def tick(p: QPainter, at: QPointF, on: bool, ink: str, one: bool = False, alpha: float = 1.0) -> None:
    """A box ticked or not; one: a round one, for one of several."""
    r = QRectF(at.x() - 6.5, at.y() - 6.5, 13, 13)
    if one:
        box(p, r, "", ink if on else look.QUIET, 6, alpha, 1.4)
        if on:
            box(p, r.adjusted(3.6, 3.6, -3.6, -3.6), ink, "", 3, alpha)
        return
    box(p, r, ink if on else "", "" if on else look.DIM, 3, alpha, 1.2)
    if on:
        p.setPen(_pen(look.GROUND, 1.9, alpha))
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath(QPointF(r.x() + 3.2, r.y() + 6.8))
        path.lineTo(r.x() + 5.7, r.y() + 9.2)
        path.lineTo(r.x() + 9.9, r.y() + 4.1)
        p.drawPath(path)


def _pen(colour: str, wide: float, alpha: float = 1.0) -> QPen:
    return QPen(tinted(colour, 255 * alpha), wide, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin)


def chevron(p: QPainter, x: float, y: float, ink: str = look.QUIET) -> None:
    p.setPen(_pen(ink, 1.4))
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath(QPointF(x - 3.4, y - 1.6))
    path.lineTo(x, y + 1.8)
    path.lineTo(x + 3.4, y - 1.6)
    p.drawPath(path)


def cross(p: QPainter, at: QPointF, ink: str, alpha: float = 1.0) -> None:
    p.setPen(_pen(ink, 1.3, alpha))
    p.drawLine(at + QPointF(-4, -4), at + QPointF(4, 4))
    p.drawLine(at + QPointF(-4, 4), at + QPointF(4, -4))


def lines(p: QPainter, at: QPointF, ink: str, alpha: float = 1.0) -> None:
    """The sign for what a member is told."""
    p.setPen(_pen(ink, 1.3, alpha))
    for k, long in enumerate((10, 10, 6)):
        p.drawLine(QPointF(at.x() - 5, at.y() - 4 + 4 * k), QPointF(at.x() - 5 + long, at.y() - 4 + 4 * k))


def face(p: QPainter, at: QPointF, r: float, cli: str, tint: str, key: str, now: float | None = None, *,
         lead: bool = False, alpha: float = 1.0, wide: float = 1.0, glad: float = 0.0,
         gaze: tuple[float, float] | None = None, own: Own | None = None) -> None:
    """A head as Space has it, without a ring: nothing runs yet, and it is wide awake. now: None, and it stands still.
    own: the marks it has (None: by its key).
    wide: how much of it shows as it turns (1 to 0 and back)."""
    q = poses.still("waiting", r) if now is None else poses.pose("waiting", key, now, seen=r)
    if gaze is not None:
        q = replace(q, look_x=gaze[0], look_y=gaze[1])
    if glad:
        q = replace(q, glad=max(q.glad, glad))
    p.save()
    p.translate(at)
    p.scale(max(.02, abs(wide)), 1)
    p.translate(-at)
    faces.head(p, at, r, cli, tint, "waiting", 255 * alpha, lead=lead, seen=99, q=q, key=key, own=own)
    faces.eyes(p, at, r, "working", 255 * alpha, key=key, now=now, seen=99, q=q, own=own)
    p.restore()


def small_head(p: QPainter, at: QPointF, r: float, cli: str, tint: str, alpha: float = 1.0) -> None:
    if not faces.head(p, at, r, cli, tint, "waiting", 255 * alpha, seen=99, q=poses.STRAIGHT):
        faces.eyes(p, at, r, "working", 255 * alpha, seen=99, q=poses.STRAIGHT)


class Painted(QWidget):
    """A widget drawn by itself (draw), with places in it: spots, a key each, which draw sets. A click on one is said
    (clicked), the pointer on one lights it (hot). tips: a word on a place, by its key or the start of it."""

    clicked = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.spots: dict[str, QRectF] = {}
        self.tips: dict[str, str] = {}
        self.hot = self.down = ""
        self.setMouseTracking(True)

    def draw(self, p: QPainter) -> None:
        raise NotImplementedError

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self.spots = {}
        self.draw(p)
        p.end()

    def place(self, at: QPointF) -> str:
        """The place there, the one drawn last where two lie on each other; '' for none."""
        return next((key for key, r in reversed(self.spots.items()) if r.contains(at)), "")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        self.down = self.place(event.position())
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return
        was, self.down = self.down, ""
        self.update()
        if was and was == self.place(event.position()):
            self.clicked.emit(was)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        now = self.place(event.position())
        if now != self.hot:
            self.hot = now
            self.setCursor(Qt.CursorShape.PointingHandCursor if now else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, event: QEvent) -> None:
        super().leaveEvent(event)
        self.hot = ""
        self.update()

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.ToolTip and isinstance(event, QHelpEvent):
            key = self.place(QPointF(event.pos()))
            words = self.tips.get(key) or self.tips.get(key.partition("=")[0], "") or self.toolTip()
            if words:
                QToolTip.showText(event.globalPos(), look.tip(words), self)
            else:
                QToolTip.hideText()
            return True
        return super().event(event)

    # --- what they share ------------------------------------------------------------------------------------

    def segment(self, p: QPainter, key: str, r: QRectF, on: bool, alpha: float = 1.0) -> str:
        """One of a few, side by side; the colour its words take."""
        self.spots[key] = r
        hot = self.hot == key
        box(p, r, PICKED if on else look.LIFTED if hot else "", PICKED_EDGE if on else LOOSE_EDGE, 3, alpha)
        return look.TEXT if on or hot else look.QUIET

    def words(self, p: QPainter, key: str, x: float, middle: float, words: str, on: bool, *, size: float = 9.6,
              high: float = 26, side: float = 24) -> float:
        """One of a few in words; where it ends."""
        r = QRectF(x, middle - high / 2, round(width(words, size, True)) + side, high)
        say(p, r.center().x(), middle, words, self.segment(p, key, r, on), size, on, centre=True)
        return r.right()

    def bars(self, p: QPainter, key: str, x: float, middle: float, value: str, ink: str, *,
             values: Sequence[str] = picks.EFFORTS, step: float = 11.0, tall: float = 16.0, alpha: float = 1.0,
             off: bool = False) -> float:
        """Steps filled up to the one picked, a click on a step picks it (key=step); how wide they are."""
        at = values.index(value) if value in values and not off else -1
        for i, v in enumerate(values):
            high = tall * (.36 + .64 * i / (len(values) - 1))
            if not off:
                self.spots[f"{key}={v}"] = QRectF(x + i * step - 1.5, middle - tall / 2 - 4, step, tall + 8)
            hot = self.hot == f"{key}={v}"
            box(p, QRectF(x + i * step, middle + tall / 2 - high, step - 3, high),
                ink if i <= at else look.QUIET if hot else look.TRACK, "", 1.5, alpha)
        return len(values) * step - 3

    def field(self, p: QPainter, key: str, r: QRectF, name: str, value: str, *, quiet: bool = False, alpha: float = 1.0,
              arrow: bool = True, lit: bool = False) -> None:
        """A name and what is picked for it; arrow: a click opens a list. lit: the list is open."""
        self.spots[key] = r
        hot = lit or self.hot == key
        box(p, r, look.LIFTED if hot else FIELD, look.LINE, 3, alpha)
        n = say(p, r.x() + 8, r.center().y(), name, look.QUIET, 9, alpha=alpha) if name else 0.0
        side = (20 if name else 17) if arrow else 8
        say(p, r.right() - side, r.center().y(), value, look.QUIET if quiet else look.TEXT, 9.4,
            not quiet, alpha=alpha, right=True, room=r.width() - n - side - (14 if name else 5))
        if arrow:
            chevron(p, r.right() - (11 if name else 9), r.center().y())


class PickList(Painted):
    """A list open over the window, under what opened it: a word, and what it means; up, down and Enter, or a click,
    pick one (picked). Esc, or anything else the pointer or the keys go to, closes it."""

    picked = Signal(str)
    gone = Signal()

    LINE = 26

    def __init__(self, over: QWidget, under: QRectF, rows: Iterable[tuple[str, str, str]], now: str, accent: str,
                 back: QWidget | None = None) -> None:
        """over: the window it stands in. under: the place that opened it, in the window's pixels. rows: (value, word,
        what it means). back: who has the keys again when it closes."""
        super().__init__(over)
        self.rows, self.now, self.accent, self.back = list(rows), now, accent, back
        self.at = next((i for i, (value, _, _) in enumerate(self.rows) if value == now), 0)
        self.named = max(48.0, max(width(word, 9.6, True) for _, word, _ in self.rows)) + 16
        wide = min(over.width() - 16.0, 26 + self.named + max(width(means, 9) for _, _, means in self.rows) + 20)
        high = 8 + self.LINE * len(self.rows)
        y = under.bottom() + 3 if under.bottom() + 3 + high <= over.height() - 8 else under.y() - 3 - high
        self.setGeometry(round(max(8.0, min(under.x(), over.width() - 8 - wide))), round(max(8.0, y)), round(wide), high)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(", ".join(word for _, word, _ in self.rows))
        self.clicked.connect(self.take)
        self.show()
        self.raise_()
        self.setFocus()
        self.tell()

    def tell(self) -> None:
        _, word, means = self.rows[self.at]
        self.setAccessibleDescription(f"{word}: {means}" if means else word)
        self.update()

    def take(self, value: str) -> None:
        self.shut()
        self.picked.emit(value)

    def shut(self) -> None:
        if self.isHidden():
            return
        had = self.hasFocus()
        self.hide()
        if had and self.back is not None:
            self.back.setFocus()
        self.gone.emit()
        self.deleteLater()

    def draw(self, p: QPainter) -> None:
        r = QRectF(self.rect())
        box(p, r, look.RAISED, look.EDGE_STRONG)
        for i, (value, word, means) in enumerate(self.rows):
            line = QRectF(4, 4 + self.LINE * i, r.width() - 8, self.LINE)
            self.spots[value] = line
            if i == self.at:
                box(p, line, "#34343d", "", 3)
            on = value == self.now
            if on:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(self.accent))
                p.drawEllipse(QPointF(line.x() + 11, line.center().y()), 3, 3)
            say(p, line.x() + 22, line.center().y(), word, look.TEXT, 9.6, on)
            say(p, line.x() + 22 + self.named, line.center().y(), means, look.QUIET, 9,
                room=line.width() - 28 - self.named)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        super().mouseMoveEvent(event)
        at = next((i for i, (value, _, _) in enumerate(self.rows) if value == self.hot and self.hot in self.spots), -1)
        if at >= 0 and at != self.at:
            self.at = at
            self.tell()

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.at = (self.at + (1 if key == Qt.Key.Key_Down else -1)) % len(self.rows)
            self.tell()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.take(self.rows[self.at][0])
        elif key == Qt.Key.Key_Escape:
            self.shut()
        else:
            event.accept()  # nothing goes on to the window under it

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self.shut()


def grown(u: float) -> float:
    """How far something let go has come, 0 to 1: quick at first."""
    return 1 - (1 - clamp(u)) ** 3
