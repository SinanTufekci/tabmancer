"""The canvas's floating bars, drawn: a Strip is a row of Parts on a plate. A part is as wide as it has something to say; it
widens under the pointer (its word comes out), and the strip grows and shrinks with its parts instead of jumping."""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QToolTip, QWidget

from . import bitpet, faces, look, spaceacts, teamgraph
from .panelparts import Face

FRAME_MS = 16
EASE = 0.060  # seconds in which a part goes some two thirds of its way
PAD = 5.0
ICON = 28.0  # a part that is only a picture
WORD = "#b9b9c2"  # a word at rest: a little under the text
SIZES = {"word": (9.2, False), "strong": (9.2, True), "small": (8.4, False), "number": (9.6, True)}

spaceacts.LINES.update({  # in the hand of the menu at a head: a square of 14, lines of 1.4
    "menu": (((2, 3.5), (12, 3.5)), ((2, 7), (12, 7)), ((2, 10.5), (12, 10.5))),
    "space": (((5, 5), (9, 5), (9, 9), (5, 9), (5, 5)), ((1.5, 2.5), (5, 5)), ((12.5, 2.5), (9, 5)), ((12, 12), (9, 9)), ((2.5, 11.5), (5, 9))),
    "table": (((1.5, 2), (12.5, 2), (12.5, 12), (1.5, 12), (1.5, 2)), ((1.5, 5.3), (12.5, 5.3)), ((5, 5.3), (5, 12)), ((1.5, 8.7), (12.5, 8.7))),
    "board": (((1.5, 2), (6, 2), (6, 12), (1.5, 12), (1.5, 2)), ((8, 2), (12.5, 2), (12.5, 7.5), (8, 7.5), (8, 2))),
    "live": (((1.5, 3), (8.5, 3)), ((4.5, 7), (8.5, 7)), ((2.5, 11), (8.5, 11)), ((11.5, 1.5), (11.5, 12.5))),
    "search": (((4, 1.5), (7.5, 1.5), (10, 4), (10, 7.5), (7.5, 10), (4, 10), (1.5, 7.5), (1.5, 4), (4, 1.5)), ((9, 9), (12.6, 12.6))),
    "stats": (((1.5, 12.3), (12.5, 12.3)), ((3.2, 9.6), (3.2, 7.5)), ((7, 9.6), (7, 2)), ((10.8, 9.6), (10.8, 5))),
    "wrapped": (((2.5, 6.5), (11.5, 6.5), (11.5, 12.3), (2.5, 12.3), (2.5, 6.5)), ((1.5, 4), (12.5, 4), (12.5, 6.5), (1.5, 6.5), (1.5, 4)),
                ((7, 4), (7, 12.3)), ((3.8, 1.5), (7, 4), (10.2, 1.5))),
    "crew": (((1.5, 1.5), (6, 1.5), (6, 6), (1.5, 6), (1.5, 1.5)), ((1.5, 8), (6, 8), (6, 12.5), (1.5, 12.5), (1.5, 8)),
             ((8, 1.5), (12.5, 1.5), (12.5, 6), (8, 6), (8, 1.5)), ((10.3, 8.2), (10.3, 12.8)), ((8, 10.5), (12.6, 10.5))),
    "less": (((3, 7), (11, 7)),),
    "tick": (((2, 7.5), (5.5, 11), (12, 3.5)),),
})


def ui(kind: str):
    size, bold = SIZES[kind]
    return look.ui_font(size, bold=bold)


def wide(words: str, kind: str = "word") -> float:
    return QFontMetricsF(ui(kind)).horizontalAdvance(words)


def say(p: QPainter, words: str, kind: str, x: float, box: QRectF, colour: str, alpha: float = 1.0) -> float:
    """Words from x on, in the box's middle; where they end."""
    font = ui(kind)
    metrics, ink = QFontMetricsF(font), QColor(colour)
    ink.setAlphaF(max(0.0, min(1.0, alpha)))
    p.setFont(font)
    p.setPen(ink)
    p.drawText(QPointF(x, box.center().y() + (metrics.ascent() - metrics.descent()) / 2), words)
    return x + metrics.horizontalAdvance(words)


@dataclass
class Live:
    """How a part is by now, each on its way to where it goes."""

    wide: float = 0.0
    there: float = 0.0  # 0: not there yet, or gone
    hot: float = 0.0  # under the pointer
    x: float = 0.0
    since: float = -99.0  # when what it says changed last


@dataclass
class Part:
    key: str
    rest: float  # how wide it is
    draw: Callable[[QPainter, QRectF, Live, float], None]  # in its box, and what time it is
    tip: str = ""
    act: Callable[[], None] | None = None
    open: float = 0.0  # how wide under the pointer (0: as at rest)
    gap: float = 3.0  # before it
    says: object = None  # what it says: when that changes it is shown (Live.since)


class Strip(QWidget):
    """side: which of its edges stands still while it grows (-1 left, 0 its middle, 1 right)."""

    resized = Signal()

    def __init__(self, parent: QWidget | None, side: int = 0, tall: int = 38, perch: bool = False) -> None:
        super().__init__(parent)
        self.side, self.tall, self.parts = side, tall, []
        self.live: dict[str, Live] = {}
        self.leaving: list[Part] = []
        self.hot = self.down = ""
        self.pointer: QPoint | None = None  # on the screen, while it is over the bar
        self.hangs = ""  # a last part that comes and goes beside the others: they keep the middle
        self.asks = 0  # how often fit() may still ask what is under it
        self.anchor = QPoint(0, 0)  # where its side stands, and its top
        self.fields: dict[str, QWidget] = {}  # real widgets that stand in a part
        self.clock, self.last = time.monotonic, 0.0
        self.runs = QTimer(self)
        self.runs.setInterval(FRAME_MS)
        self.runs.timeout.connect(self.step)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        if perch:
            self.setProperty(bitpet.FLOOR_PROPERTY, 0)

    # --- what is in it --------------------------------------------------------------------------------

    def show_parts(self, parts: Sequence[Part]) -> None:
        now, keys, first = self.clock(), {part.key for part in parts}, not self.live
        before = {part.key: part for part in self.parts}
        self.leaving = [one for one in self.leaving if one.key not in keys] + [one for one in self.parts if one.key not in keys]
        self.order = [part.key for part in parts]
        for part in parts:
            if part.key not in self.live:
                self.live[part.key] = Live(part.rest + part.gap, 1.0) if first else Live()
            elif part.key in before and before[part.key].says != part.says:
                self.live[part.key].since = now
        self.parts = list(parts)
        self.asks = 3
        self.go()

    def wanted(self, part: Part) -> float:
        return (part.open if part.open and part.key == self.hot else part.rest) + part.gap

    def go(self) -> None:
        if teamgraph.motion() == "off":
            self.settle()
        elif not self.runs.isActive():
            self.last = self.clock()
            self.runs.start()
            self.step()

    def step(self) -> None:
        now = self.clock()
        k, moving = 1 - math.exp(-max(0.0, min(0.1, now - self.last)) / EASE), False
        self.last = now

        def on(value: float, to: float, near: float) -> float:
            nonlocal moving
            value += (to - value) * k
            if abs(to - value) < near:
                return to
            moving = True
            return value

        for part in self.parts:
            one = self.live[part.key]
            one.wide, one.there = on(one.wide, self.wanted(part), 0.3), on(one.there, 1.0, 0.01)
            one.hot = on(one.hot, float(part.key == self.hot), 0.01)
            moving = moving or now - one.since < 0.6
        for part in list(self.leaving):
            one = self.live[part.key]
            one.wide, one.there = on(one.wide, 0.0, 0.3), on(one.there, 0.0, 0.02)
            if one.wide == 0.0:
                self.leaving.remove(part)
                self.live.pop(part.key)
        if not moving:
            self.runs.stop()
        self.fit()

    def settle(self) -> None:
        """Everything where it was going, now."""
        for part in self.leaving:
            self.live.pop(part.key, None)
        self.leaving = []
        for part in self.parts:
            one = self.live[part.key]
            one.wide, one.there, one.hot = self.wanted(part), 1.0, float(part.key == self.hot)
        self.fit()

    # --- where it stands ------------------------------------------------------------------------------

    def width_now(self) -> float:
        return sum(self.live[part.key].wide for part in (*self.parts, *self.leaving)) + 2 * PAD

    def hung(self) -> float:
        """How wide what hangs beside the middle is by now (its word under the pointer grows both ways, as any)."""
        part = next((one for one in (*self.parts, *self.leaving) if one.key == self.hangs), None)
        return min(self.live[part.key].wide, part.rest + part.gap) if part is not None else 0.0

    def width_then(self) -> float:
        """At rest, with nothing under the pointer."""
        return sum(part.rest + part.gap for part in self.parts) + 2 * PAD

    def sizeHint(self) -> QSize:
        return QSize(round(self.width_now()), self.tall)

    def stand(self, x: int, y: int) -> None:
        """x: of its left edge, its middle or its right edge, by its side."""
        if QPoint(x, y) != self.anchor:
            self.anchor = QPoint(x, y)
            self.fit()

    def fit(self) -> None:
        w = round(self.width_now())
        middle = round(self.width_now() - self.hung()) // 2
        rect = QRect(self.anchor.x() - (0 if self.side < 0 else middle if self.side == 0 else w), self.anchor.y(), w, self.tall)
        x = PAD
        for key, field in self.fields.items():
            if key not in self.live:
                field.hide()
        for part in self.shown():
            one = self.live[part.key]
            one.x = x
            x += one.wide
            if (field := self.fields.get(part.key)) is not None:
                box = self.box(part)
                field.setGeometry(round(box.x()), round(box.center().y()) - 12, max(1, round(box.width())), 24)
                field.setVisible(part not in self.leaving)  # from the first step on: one hidden for a moment loses the keys
        if rect != self.geometry():
            self.setGeometry(rect)
            self.resized.emit()
        self.update()
        if self.pointer is not None and self.asks and not self.runs.isActive():  # the parts moved under a pointer at rest
            self.asks -= 1
            part = self.part_at(self.mapFromGlobal(self.pointer).x())
            self.point_at(part.key if part is not None else "")

    def shown(self) -> list[Part]:
        """In their order; one that leaves stays where it was till it is gone."""
        out = list(self.parts)
        for part in self.leaving:
            at = next((i for i, other in enumerate(out) if self.live[other.key].x > self.live[part.key].x), len(out))
            out.insert(at, part)
        return out

    def box(self, part: Part) -> QRectF:
        one = self.live[part.key]
        gap = min(part.gap, one.wide)
        return QRectF(one.x + gap, 4, max(0.0, one.wide - gap), self.tall - 8)

    def rect_of(self, key: str) -> QRect:
        """Where one is, for a menu that opens at it."""
        part = next((one for one in self.parts if one.key == key), None)
        return self.box(part).toRect() if part is not None else QRect()

    def says(self, key: str) -> object:
        """What a part says, None where there is none."""
        return next((part.says for part in self.parts if part.key == key), None)

    def click(self, key: str) -> None:
        part = next(one for one in self.parts if one.key == key)
        if part.act is not None:
            part.act()

    # --- drawn ----------------------------------------------------------------------------------------

    def paintEvent(self, event) -> None:
        p, now = QPainter(self), self.clock()
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.setPen(QPen(QColor(look.LIFTED), 1.0))
        p.setBrush(QColor(20, 20, 23, 248))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS, look.RADIUS)
        for part in self.shown():
            one, box = self.live[part.key], self.box(part)
            if box.width() < 0.5:
                continue
            p.save()
            p.setClipRect(box.adjusted(-1, -4, 1, 4))
            p.setOpacity(one.there)
            part.draw(p, box, one, now)
            p.restore()
        p.end()

    # --- the pointer ----------------------------------------------------------------------------------

    def part_at(self, x: float) -> Part | None:
        for part in self.parts:
            box = self.box(part)
            if box.left() - part.gap / 2 <= x <= box.right() + 1 and part.act is not None:
                return part
        return None

    def point_at(self, key: str) -> None:
        if key != self.hot:
            self.hot = key
            self.go()

    def mouseMoveEvent(self, event) -> None:
        self.pointer, self.asks = event.globalPosition().toPoint(), 3
        part = self.part_at(event.position().x())
        self.setCursor(Qt.CursorShape.PointingHandCursor if part is not None else Qt.CursorShape.ArrowCursor)
        self.point_at(part.key if part is not None else "")

    def leaveEvent(self, event) -> None:
        self.down, self.pointer = "", None
        self.point_at("")

    def mousePressEvent(self, event) -> None:
        part = self.part_at(event.position().x())
        self.down = part.key if part is not None and event.button() == Qt.MouseButton.LeftButton else ""
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        part, down = self.part_at(event.position().x()), self.down
        self.down = ""
        self.update()
        if part is not None and part.key == down and part.act is not None:
            part.act()

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ToolTip:
            part = self.part_at(event.pos().x())
            self.setToolTip(part.tip if part is not None else "")
            if part is None:  # the one before it would stand on
                QToolTip.hideText()
                return True
        return super().event(event)


# --- the kinds of parts ---------------------------------------------------------------------------------------


def ground(p: QPainter, box: QRectF, one: Live, chosen: bool = False, main: bool = False, plain: bool = False) -> None:
    """Under a part that can be pressed: only where it is chosen, the main one, or under the pointer (plain: always)."""
    fill = QColor(spaceacts.MAIN if main else look.LIFTED if chosen else look.RAISED)
    if one.hot > 0:
        to = QColor(spaceacts.MAIN_ON if main else look.LIFTED)
        fill = QColor.fromRgbF(*(a + (b - a) * one.hot for a, b in zip(fill.getRgbF()[:3], to.getRgbF()[:3], strict=True)))
    if not (chosen or main or plain):
        fill.setAlphaF(one.hot)
    edge = QColor(spaceacts.MAIN_EDGE if main else look.EDGE_STRONG if chosen else look.LINE)
    edge.setAlphaF(1.0 if chosen or main or plain else one.hot)
    p.setPen(QPen(edge, 1.0))
    p.setBrush(fill)
    p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS_SMALL, look.RADIUS_SMALL)


def icon(key: str, lines: str, word: str, act: Callable[[], None], *, tip: str = "", words: str = "hover", chosen: bool = False,
         main: bool = False, plain: bool = False, gap: float = 3.0, size: float = ICON, ink: str = "",
         steady: bool = False) -> Part:
    """A picture in the house's thin lines. words: 'always' beside it, or as it comes under the pointer ('hover'), or 'never'.
    steady: as wide with its word plain as with it bold, so what is beside it stands still when it is chosen."""
    kind = "strong" if chosen or main else "word"
    full = size + (max(wide(word), wide(word, "strong")) if steady else wide(word, kind)) + 9
    says = words == "always"

    def draw(p: QPainter, box: QRectF, one: Live, now: float) -> None:
        ground(p, box, one, chosen, main, plain)
        colour = ink or (look.TEXT if chosen or main or plain or one.hot > 0.5 else WORD)
        spaceacts.draw_lines(p, lines, QPointF(box.left() + size / 2, box.center().y()), colour)
        if box.width() > size + 4:
            p.setClipRect(box.adjusted(0, 0, -5, 0), Qt.ClipOperation.IntersectClip)
            say(p, word, kind, box.left() + size + 1, box, colour, (box.width() - size) / (full - size))

    return Part(key, full if says else size, draw, tip, act, full if words == "hover" else 0.0, gap, (word, chosen))


def bar(key: str, gap: float = 6.0) -> Part:
    def draw(p: QPainter, box: QRectF, _one: Live, _now: float) -> None:
        p.fillRect(QRectF(box.left(), box.top() + 5, 1, box.height() - 10), QColor(look.EDGE_STRONG))

    return Part(key, 1.0, draw, gap=gap)


def roll(p: QPainter, now: float, one: Live, was: str, words: str, x: float, box: QRectF, colour: str) -> float:
    """A number that changed: the old one goes up as the new one comes from under it."""
    u = min(1.0, max(0.0, (now - one.since) / 0.28))
    u = 1 - (1 - u) ** 3
    if u < 1 and was != words:
        say(p, was, "number", x, box.translated(0, -12 * u), colour, 1 - u)
        return say(p, words, "number", x, box.translated(0, 12 * (1 - u)), colour, u)
    return say(p, words, "number", x, box, colour)


def head(p: QPainter, face: Face, at: QPointF, r: float, hop: float = 9.0, ringed: bool = True) -> None:
    """A small face in its state; hop: seconds since something came for it: it jumps once."""
    y = -4.0 * math.sin(math.pi * hop / 0.34) if 0 <= hop < 0.34 else 0.0
    at = at + QPointF(0, y)
    if not face.live:
        faces.closed(p, at, r, face.cli, face.tint, 255.0, seen=r, lead=face.lead, key=face.key)
        return
    if ringed and face.state != "idle":
        faces.ring(p, at, faces.ring_at(r, face.cli, 0.7), face.state, size=0.7, cli=face.cli, sign=face.state in ("needs", "stopped"))
    if not faces.head(p, at, r, face.cli, face.tint, face.state, lead=face.lead, seen=r, key=face.key):
        faces.eyes(p, at, r, face.state, seen=r, key=face.key)
    if ringed and face.state in ("needs", "stopped"):
        faces.badge(p, at, r, face.state, face.mark, size=0.7, cli=face.cli)


def count(key: str, crew: Sequence[Face], number: int, was: int, word: str, act: Callable[[], None], *, tip: str = "", colour: str = look.TEXT,
          words: str = "hover", r: float = 7.6, gap: float = 3.0, came: int = 0) -> Part:
    """How many, beside a face in that state, or beside their own faces, one over the other. came: which of them came last: it
    hops as the number grows."""
    crew = list(crew)
    several = len(crew) > 1  # side by side, without rings: the red number says what of them all
    step, side = r * 2.35, r + 4.5
    heads = 2 * side + step * (len(crew) - 1)
    rest = heads + 2 + wide(str(number), "number") + 7
    full = rest + wide(word) + 5

    def draw(p: QPainter, box: QRectF, one: Live, now: float) -> None:
        ground(p, box, one)
        for i in reversed(range(len(crew))):
            head(p, crew[i], QPointF(box.left() + side + step * i, box.center().y() + 0.5), r, now - one.since if number > was and i == (came if several else 0) else 9.0, ringed=not several)
        x = roll(p, now, one, str(was), str(number), box.left() + heads + 2, box, colour)
        if box.width() > rest + 3:
            say(p, word, "word", x + 5, box, look.TEXT, (box.width() - rest) / (full - rest))

    return Part(key, full if words == "always" else rest, draw, tip, act, full if words == "hover" else 0.0, gap, number)


def chip(number: int, word: str, act: Callable[[], None], accent: str, *, gap: float = 3.0, tip: str = "") -> Part:
    """What is ticked: orange, as it is what you chose."""
    words = f"{number} ticked"
    rest = ICON - 2 + wide(words, "strong") + 8
    full = rest + wide(word) + 10

    def draw(p: QPainter, box: QRectF, one: Live, now: float) -> None:
        p.setPen(QPen(QColor(accent), 1.0))
        p.setBrush(QColor("#2b1c16"))
        p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS_SMALL, look.RADIUS_SMALL)
        spaceacts.draw_lines(p, "tick", QPointF(box.left() + ICON / 2 - 1, box.center().y()), accent)
        x = say(p, words, "strong", box.left() + ICON - 2, box, accent)
        if box.width() > rest + 3:
            say(p, word, "word", x + 8, box, look.TEXT, (box.width() - rest) / (full - rest))

    return Part("ticked", rest, draw, tip, act, full, gap, number)


def cells(p: QPainter, x: float, y: float, percent: int, ink: str, wide: float = 46.0, h: float = 6.0, many: int = 8) -> float:
    """How much is used, in whole small blocks, as tabmancer has always drawn a limit; where they end."""
    full, step = round(percent / 100 * many), (wide + 2) / many
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    for i in range(many):
        p.fillRect(QRectF(round(x + i * step), round(y - h / 2), max(2, round(step) - 2), h), QColor(ink if i < full else look.TRACK))
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    return x + wide


def number(key: str, words: str, act: Callable[[], None] | None = None, tip: str = "", room: float = 36.0) -> Part:
    def draw(p: QPainter, box: QRectF, one: Live, _now: float) -> None:
        if act is not None:
            ground(p, box, one)
        say(p, words, "small", box.center().x() - wide(words, "small") / 2, box, look.TEXT)

    return Part(key, room, draw, tip, act, gap=1.0, says=words)


def shut(on: bool, act: Callable[[], None], tip: str = "") -> Part:
    """Whether Space shows the closed ones too: a face switched off, struck through while they are left out."""
    word = "Closed ones shown" if on else "Closed ones hidden"

    def draw(p: QPainter, box: QRectF, one: Live, _now: float) -> None:
        ground(p, box, one)
        at = QPointF(box.left() + 14, box.center().y())
        faces.closed(p, at, 7.0, "claude", "#c3c9d8", 255.0 if on else 150.0, seen=7.0)
        if not on:
            p.setPen(QPen(QColor(look.TEXT), 1.4))
            p.drawPolyline(QPolygonF([at + QPointF(-8, 7), at + QPointF(8, -7)]))
        if box.width() > ICON + 4:
            say(p, word, "word", box.left() + ICON, box, look.TEXT, (box.width() - ICON) / (wide(word) + 8))

    return Part("closed", ICON, draw, tip, act, ICON + wide(word) + 8, 3.0, on)


def field(key: str, room: float, gap: float = 3.0) -> Part:
    return Part(key, room, lambda *_: None, gap=gap)
