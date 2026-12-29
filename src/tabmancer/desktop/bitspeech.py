"""What Bit says: a bubble in squares as Bit is made of, in the cream of the questions in Space, its tail to Bit's face. It
grows out of there, the words come as they are spoken, and it folds back into Bit. Of a session: its face, its name in its
team's colour, what it wants under it; the pointer on such a bubble holds it, a click goes there (Touch). Nothing moves in
calm or with motion off. The card by the clock (peek) is drawn with the same squares and inks."""

from __future__ import annotations

import functools
import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QHideEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
    QRegion,
)
from PySide6.QtWidgets import QWidget

from . import faces, look
from .paint import ASK, mixed

if TYPE_CHECKING:
    from .peeknews import Who

BUBBLE_MOST = 320  # pixels a speech bubble is across at most: longer words wrap
BUBBLE_PAD = (11, 7)
BUBBLE_TAIL = 6  # the bubble's point towards Bit...
REACH = 13  # ...and so much farther down to its face, beside the antenna
BUBBLE_GAP = 2  # between the point and Bit's picture
BUBBLE_EDGE = 6  # the bubble stays this far in from the window's edges
ALONG, GAPS, BESIDE = 40.0, (2.0, 16.0), 14.0  # pixels Bit may stir and the bubble stands: along it; nearer, farther; and, at
# its side, up and down
LEAN = 13  # its tail's end from Bit's middle, beside the antenna
LEEWAY, FAR, LEAP = 12, 120.0, 150.0  # so little room may be missing on its side; so far off it is looked at anew; so far at
# once and Bit was put there, not gone there
SOFT_S, TURNS, AGAIN = 0.2, 0.8, 8.0  # seconds: how softly it goes after Bit; from one side to another at the soonest; so soon
# after the last words the next ones take their side
UPDATE_CARD = "bit-update-bubble"
TOP_BARS = ("canvas-top-left", "canvas-top-hud", "canvas-top-right")  # Space's bars: what Bit says is often about them

SQUARE = 3  # pixels, of its corners and its tail
CREAM, INK, SOFT = ASK, "#1a1a1f", "#55534f"
CLEAR = 4.6  # contrast its coloured words have on it, at the least
HEAD, NEXT = 10.5, 17.0  # a face in it: half as wide; from one to the next where there are several
MOST_HEADS = 3
MOST_WHAT = 96  # letters of what one wants
LINE = 18.0
OPENS, FOLDS, A_WORD, ALL_IN, WORD_IN = 0.17, 0.2, 0.045, 0.75, 0.09  # seconds: it opens, folds away, from a word to the next,
# till the last one has begun, and a word's own coming
TICK_MS = 16


@dataclass(frozen=True)
class Spoken:
    """Bit's words about sessions: whose, how they are ("needs your OK"), and what they want."""

    title: str
    how: str
    whos: tuple[Who, ...]
    what: str = ""
    code: bool = False  # what is a command
    tone: str = look.TEXT  # of how they are
    link: str = ""  # what a click on it gives, where it is about no session

    @property
    def words(self) -> str:
        return f"{self.title} {self.how}" + (f": {self.what}" if self.what else "")


# --- its squares and inks, by the clock too ------------------------------------------------------------------


def _light(colour: QColor) -> float:
    parts = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (colour.redF(), colour.greenF(), colour.blueF())]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


@functools.lru_cache(maxsize=256)
def on_cream(colour: str) -> str:
    """A colour made for the dark, deep enough to be read here."""
    ground = _light(QColor(CREAM)) + 0.05
    for share in range(20):
        deep = mixed(colour, "#000000", share * 0.05)
        if ground / (_light(deep) + 0.05) >= CLEAR:
            return deep.name()
    return INK


def ink_of(colour: str) -> str:
    """A tone's words here: the plain ones dark, the quiet ones softer, the rest in their own colour."""
    return INK if colour == look.TEXT else SOFT if colour == look.MUTED else on_cream(colour)


def pixels(body: QRect, tip: QPointF | None = None, side: str = "") -> QPainterPath:
    """A bubble's shape: its corners in steps, and in steps its tail to tip. side: "right", the tail at its left; "left", at
    its right; "": up or down, wherever tip is."""
    s, r = SQUARE, body
    region = QRegion(r.adjusted(2 * s, 0, -2 * s, 0)) + QRegion(r.adjusted(s, s, -s, -s)) + QRegion(r.adjusted(0, 2 * s, 0, -2 * s))
    if tip is not None and side:
        way, start = (-1, r.left()) if side == "right" else (1, r.right() + 1)
        y = int(min(max(tip.y(), r.top() + 4 * s), r.bottom() - 4 * s))
        steps = max(2, int(abs(tip.x() - start) // s))
        for k in range(steps):
            high = max(1, round((steps - k) * 3 / steps)) * s
            region += QRegion(int(start + way * k * s - (s if way < 0 else 0)), y - high // 2, s, high)
    elif tip is not None:
        up = tip.y() < r.top()
        way, start = (-1, r.top()) if up else (1, r.bottom() + 1)
        lean = 1 if tip.x() <= r.center().x() + r.width() / 4 else -1  # its straight side is towards Bit's middle
        x = int(min(max(tip.x() - lean * s, r.left() + 5 * s), r.right() - 5 * s))
        steps = max(2, int(abs(tip.y() - start) // s) + 1)
        for k in range(steps):
            wide = max(1, 4 - round(k * 3 / (steps - 1))) * s
            region += QRegion(x if lean > 0 else x - wide, int(start + way * k * s - (s if way < 0 else 0)), wide, s)
    path = QPainterPath()
    path.addRegion(region)
    return path.simplified()


def fill(p: QPainter, shape: QPainterPath) -> None:
    """The bubble itself, a dark rim round it: clear of whatever it lies on."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    p.strokePath(shape, QPen(QColor(look.GROUND), 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap, Qt.PenJoinStyle.MiterJoin))
    p.fillPath(shape, QColor(CREAM))
    p.restore()


def head(p: QPainter, at: QPointF, r: float, who: Who) -> None:
    """A session's face, on a dark round of its own: it is made for the dark."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#1b1b22"))
    p.drawEllipse(at, r + 2.6, r + 2.6)
    faces.head(p, at, r, who.cli, who.tint or "#a9adb6", who.state, lead=who.lead, seen=r * 1.5, key=who.key)
    faces.eyes(p, at, r, who.state, seen=r * 1.5, key=who.key)


# --- its words ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Word:
    text: str
    x: float
    y: float
    kind: str  # plain, name, how, what, code


def fonts() -> dict[str, QFont]:
    return {"plain": look.ui_font(9.5), "name": look.ui_font(9.5, bold=True), "how": look.ui_font(9.5, bold=True), "what": look.ui_font(9.2),
            "code": look.font(8.6)}


def laid(runs: Sequence[tuple[str, str]], room: float, wide: dict[str, QFontMetricsF]) -> tuple[list[Word], float, float]:
    """The runs (words, kind; "\\n" a new line) in lines no wider than room; how wide and how high they come. A word wider
    than that by itself is cut in pieces."""
    out: list[Word] = []
    x = y = far = 0.0
    for text, kind in runs:
        for n, part in enumerate(text.split("\n")):
            if n:
                x, y = 0.0, y + LINE
            for word in part.split():
                measure = wide[kind]
                while word:
                    long = measure.horizontalAdvance(word)
                    if x and x + long > room:
                        x, y = 0.0, y + LINE
                    piece = word
                    while long > room and len(piece) > 1:
                        piece = piece[:max(1, min(len(piece) - 1, int(len(piece) * room / long)))]
                        long = measure.horizontalAdvance(piece)
                    out.append(Word(piece, x, y, kind))
                    far, word = max(far, x + long), word[len(piece):]
                    x += long + (0.0 if word else measure.horizontalAdvance(" "))
    return out, far, y + LINE


def even(runs: Sequence[tuple[str, str]], room: float, wide: dict[str, QFontMetricsF]) -> tuple[list[Word], float, float]:
    """laid(), as narrow as its lines let it be: no word alone on the last one."""
    best = laid(runs, room, wide)
    low, high = min(60.0, room), min(room, best[1])
    while high - low > 3:
        middle = (low + high) / 2
        found = laid(runs, middle, wide)
        if found[2] <= best[2] and found[1] <= middle + 0.5:
            high, best = middle, found
        else:
            low = middle
    return best


# --- in the window ------------------------------------------------------------------------------------------


def trimmed(shape: QRect, way: str) -> QRectF:
    """A bubble's shape (Speech.place) without the room its tail has."""
    less = {"right": (BUBBLE_TAIL, 0, 0, 0), "left": (0, 0, -BUBBLE_TAIL, 0), "under": (0, BUBBLE_TAIL, 0, 0), "over": (0, 0, 0, -BUBBLE_TAIL)}
    return QRectF(shape.adjusted(*less[way]))


class Touch(QWidget):
    """The bubble under the pointer, while it speaks of sessions: held as long as the pointer is on it; a click goes to the
    one whose face is under it, else the first."""

    held = Signal(bool)
    picked = Signal(str)

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self.on = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.who_at: Callable[[QPointF], str] = lambda _at: ""
        self.hide()

    def hold(self, on: bool) -> None:
        if on != self.on:
            self.on = on
            self.held.emit(on)

    def enterEvent(self, event: QEvent) -> None:
        self.hold(True)

    def leaveEvent(self, event: QEvent) -> None:
        self.hold(False)

    def hideEvent(self, event: QHideEvent) -> None:
        self.hold(False)
        super().hideEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.picked.emit(self.who_at(event.position()))


class Folding(QWidget):
    """The bubble on its way back into Bit: a picture of it, smaller and smaller. What was said is over already."""

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.picture, self.tip, self.since = QPixmap(), QPointF(), 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self.step)
        self.hide()

    def fold(self, picture: QPixmap, where: QRect, tip: QPointF) -> None:
        self.picture, self.tip, self.since = picture, tip, time.monotonic()
        self.setGeometry(where)
        self.show()
        self.timer.start()

    def step(self) -> None:
        if time.monotonic() - self.since >= FOLDS:
            self.hide()
        else:
            self.update()

    def hideEvent(self, event: QHideEvent) -> None:
        self.timer.stop()
        self.picture = QPixmap()
        super().hideEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        if self.picture.isNull():
            return
        back = min(1.0, (time.monotonic() - self.since) / FOLDS) ** 2
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setOpacity(1.0 - 0.7 * back)
        p.translate(self.tip)
        p.scale(1.0 - 0.75 * back, 1.0 - 0.75 * back)
        p.translate(-self.tip)
        p.drawPixmap(0, 0, self.picture)
        p.end()


class Speech(QWidget):
    """The bubble over Bit (beside it or under it when there is no room above in the window), on the window over everything
    and never taking a click itself."""

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFont(look.ui_font(9.5))
        self.words = ""
        self.spoken: Spoken | None = None
        self.colour = look.TEXT
        self.lively = True  # whether it may move
        self.text = QRect()  # the words' room in the bubble, the faces' too
        self.point = 0  # where the point is across (or down) the bubble
        self.below = False  # the bubble under Bit, its point up
        self.side = ""  # "", "right" (bubble to Bit's right, tail left), or "left" (bubble to Bit's left, tail right)
        self.stands = QRect()  # in the window, but for what of its tail is over Bit
        self.heads: Callable[[], Callable[[], Sequence[QRect]] | None] = lambda: None  # says what else it had better not
        # cover, in the window (held weakly: bitpet.weakly)
        self.laid: list[Word] = []
        self.high = 0.0  # of the words
        self.aside = 0.0  # the faces' room
        self.kinds = fonts()
        self.wide = {kind: QFontMetricsF(font) for kind, font in self.kinds.items()}
        self.said_of: tuple[str, Spoken | None, bool] | None = None  # what was laid out last
        self.over = QRect()  # Bit
        self.reach = 0
        self.since = -math.inf
        self.timer = QTimer(self)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self.step)
        self.folding, self.touch = Folding(window), Touch(window)
        self.touch.who_at = self.who_at
        self._last: tuple | None = None
        self.way = ""  # the side of Bit these words have: over, under, left or right
        self.nudge = (0.0, 0.0)  # how far along it stands from where that side has it, off what was in its way
        self.picked_for = QRect()  # Bit, where it was going then
        self.top_bound = 0
        self.stood = QRectF()  # the bubble without its tail, in the window
        self.speed = (0.0, 0.0)  # pixels a second
        self.glid = self.turned = self.gone = -math.inf  # when it went on last, took another side, and was put away
        self.ends, self.tailed, self.lean = QPointF(), True, 0  # its tail's end, in the window; none while it passes Bit
        self.over_there = False  # on its way to another side: all the way
        self.drawn: tuple | None = None
        self.hide()

    # --- its words

    def lay_out(self, words: str, spoken: Spoken | None, sign: bool) -> None:
        room = BUBBLE_MOST - 2 * BUBBLE_PAD[0]
        if spoken is None:
            self.aside, runs = (SQUARE + 9.0 if sign else 0.0), [(words, "plain")]
        else:
            self.aside = 2 * HEAD + 3 + NEXT * (min(MOST_HEADS, len(spoken.whos)) - 1) + 8.0 if spoken.whos else 0.0
            what = spoken.what if len(spoken.what) <= MOST_WHAT else spoken.what[:MOST_WHAT - 1].rstrip() + "…"
            runs = [(spoken.title, "name"), (spoken.how, "how"), ("\n" + what if what else "", "code" if spoken.code else "what")]
        self.laid, wide, self.high = even(runs, room - self.aside, self.wide)
        least = 2 * HEAD + 3 if spoken is not None and spoken.whos else 0.0
        self.text = QRect(BUBBLE_PAD[0], BUBBLE_PAD[1], math.ceil(self.aside + wide), math.ceil(max(self.high, least)))

    def sign(self) -> bool:
        """A warning's words have a mark before them: here they are dark as all are."""
        return self.colour in (look.RED, look.AMBER)

    # --- where it stands

    def clear_of(self, off: QRect, over: QRect, top_bound: int, name: int = 26, also: Sequence[QRect] = ()) -> QRect | None:
        """The bubble at Bit but off a head it is up at (and the name under that), and off these also: over Bit, on its
        other side, or under it. Its shape; None where there is no such room, or none is needed."""
        window, off = self.parentWidget(), off.adjusted(-6, -6, 6, name)
        w, h = self.text.width() + 2 * BUBBLE_PAD[0], self.text.height() + 2 * BUBBLE_PAD[1]
        room = QRect(BUBBLE_EDGE, max(top_bound, BUBBLE_EDGE), window.width() - 2 * BUBBLE_EDGE, window.height() - top_bound - 2 * BUBBLE_EDGE)
        x = max(BUBBLE_EDGE, min(over.center().x() - w // 2, room.right() + 1 - w))
        away = off.center().x() >= over.center().x()  # the head to the right: the bubble to the left
        beside = QRect(over.left() - BUBBLE_GAP - 4 - w - BUBBLE_TAIL if away else over.right() + BUBBLE_GAP + 4,
                       over.center().y() - h // 2, w + BUBBLE_TAIL, h)
        for shape, side, below in ((QRect(x, over.top() - BUBBLE_GAP - h - BUBBLE_TAIL, w, h + BUBBLE_TAIL), "", False),
                                   (beside, "left" if away else "right", False),
                                   (QRect(x, over.bottom() + 1 + BUBBLE_GAP, w, h + BUBBLE_TAIL), "", True)):
            if room.contains(shape) and not shape.intersects(off) and not any(shape.intersects(one) for one in also):
                self.side, self.below = side, below
                along, most = (over.center().y() - shape.y(), h) if side else (over.center().x() - shape.x(), w)
                self.point = max(look.RADIUS + BUBBLE_TAIL, min(along, most - look.RADIUS - BUBBLE_TAIL))
                return shape
        return None

    def beside_card(self, shape: QRect, over: QRect, top_bound: int) -> QRect:
        """The bubble off the update's card, which is drawn over it: moved along, as long as it still points at Bit; else
        on another side of Bit; else where it was."""
        for card in self.parentWidget().findChildren(QWidget, UPDATE_CARD, Qt.FindChildOption.FindDirectChildrenOnly):
            there = card.geometry()
            if not card.isVisible() or not there.intersects(shape):
                continue
            middle, edge = over.center().x(), look.RADIUS + BUBBLE_TAIL
            for x in (there.left() - BUBBLE_EDGE - shape.width(), there.right() + 1 + BUBBLE_EDGE) if not self.side else ():
                if (BUBBLE_EDGE <= x <= self.parentWidget().width() - BUBBLE_EDGE - shape.width()
                        and x <= middle <= x + shape.width()):
                    self.point = max(edge, min(middle - x, shape.width() - edge))
                    return QRect(x, shape.y(), shape.width(), shape.height())
            return self.clear_of(there, over, top_bound) or shape
        return shape

    def under_bar(self, shape: QRect, over: QRect, top_bound: int) -> QRect:
        """The bubble off Space's bars: beside Bit or under it; where there is no such room, where it was."""
        window = self.parentWidget()
        bars = [QRect(bar.mapTo(window, QPoint(0, 0)), bar.size()) for name in TOP_BARS
                if (bar := window.findChild(QWidget, name)) is not None and bar.isVisible()]
        met = next((bar for bar in bars if bar.intersects(shape)), None)
        return shape if met is None else self.clear_of(met, over, top_bound, name=6, also=bars) or shape

    def place(self, over: QRect, top_bound: int, off: QRect | None) -> QRect:
        """Its shape at over, staying below top_bound and opening beside Bit into open space when Bit sits on a
        top-left/top-right perch. off: what it is not to cover."""
        window = self.parentWidget()
        body_w, body_h = self.text.width() + 2 * BUBBLE_PAD[0], self.text.height() + 2 * BUBBLE_PAD[1]
        wide, high = body_w, body_h + BUBBLE_TAIL
        most = max(BUBBLE_EDGE, window.width() - wide - BUBBLE_EDGE)
        self.side = ""
        no_room_above = over.top() - BUBBLE_GAP - high < top_bound
        can_place_beside = (top_bound == 0 or top_bound > 10) and (
            (over.center().x() < window.width() // 2 and over.right() + BUBBLE_GAP + 6 + body_w + BUBBLE_TAIL <= window.width() - BUBBLE_EDGE)
            or (over.center().x() >= window.width() // 2 and over.left() - BUBBLE_GAP - 6 - body_w - BUBBLE_TAIL >= BUBBLE_EDGE)
        )
        if no_room_above and can_place_beside:
            # Open beside Bit into the clear canvas/sky so the bubble never covers the Projects rail or top bar.
            self.below = False
            wide, high = body_w + BUBBLE_TAIL, body_h
            if over.center().x() < window.width() // 2:
                self.side = "right"
                x = min(max(BUBBLE_EDGE, window.width() - wide - BUBBLE_EDGE), over.right() + BUBBLE_GAP + 4)
            else:
                self.side = "left"
                x = max(BUBBLE_EDGE, over.left() - wide - BUBBLE_GAP - 4)
            y_floor = 52 if top_bound == 0 else top_bound + 4
            max_y = max(y_floor, window.height() - high - BUBBLE_EDGE)
            y = max(y_floor, min(over.top(), max_y))
            self.point = max(look.RADIUS + BUBBLE_TAIL, min(over.center().y() - y, high - look.RADIUS - BUBBLE_TAIL))
        elif no_room_above:  # nor beside it: under it
            x = max(BUBBLE_EDGE, min(over.center().x() - wide // 2, most))
            self.below = True
            y = over.bottom() + 1 + BUBBLE_GAP
            self.point = max(look.RADIUS + BUBBLE_TAIL, min(over.center().x() - x, wide - look.RADIUS - BUBBLE_TAIL))
        else:
            x = max(BUBBLE_EDGE, min(over.center().x() - wide // 2, most))
            self.below = False
            y = over.top() - BUBBLE_GAP - high
            self.point = max(look.RADIUS + BUBBLE_TAIL, min(over.center().x() - x, wide - look.RADIUS - BUBBLE_TAIL))
        clear = None
        if off is not None:  # off the head it is up at, and off the others' too where that can be
            clear = self.clear_of(off, over, top_bound, also=[one for one in heads() if not one.intersects(off)] if (heads := self.heads()) else ())
            clear = clear or self.clear_of(off, over, top_bound)
        shape = clear or QRect(x, y, wide, high)
        shape = self.under_bar(shape, over, top_bound)
        return self.beside_card(shape, over, top_bound)

    # --- said, and gone

    def say(self, words: str, colour: str, over: QRect, top_bound: int = 0, off: QRect | None = None,
            spoken: Spoken | None = None, *, face: bool = True, to: QRect | None = None, flying: bool = False) -> None:
        """words, at over (Bit's picture in the window, or where it would stand); spoken: whom they are about. face: Bit is
        there, and the tail goes to its face. to: where Bit is going. The side is picked as the words come, for there, and
        is theirs to the end unless there is no room on it any more; the bubble stands still while Bit only stirs, and
        goes softly after it as it leaves. flying: Bit is on a quick flight, and over is where that ends: the words go
        there softly, to be read, and Bit comes to them."""
        here = self.isVisible()
        self.words, self.colour, self.spoken = words, colour, spoken
        said = words, spoken, self.sign()
        new = said != self.said_of
        now = time.monotonic()
        far = here and not flying and math.dist(over.center().toTuple(), self.over.center().toTuple()) > LEAP  # it is somewhere else at once
        if new:
            self.said_of = said
            self.lay_out(*said)
        self.over, self.reach, self.top_bound = QRect(over), REACH if face else 0, top_bound
        aim = QRect(to) if to is not None else QRect(over)
        if new or not here or far:
            self.open(aim, off, here and not far, now)
        else:
            self.keep_side(aim, off, now)
        if new or not here:
            self.since = -math.inf if not self.lively else now - OPENS if here else now
        self.glide(now)
        state = words, colour, spoken, self.reach, here
        if state != self._last:
            self._last = state
            self.update()
        self.folding.hide()
        self.show()
        self.run()
        if spoken is not None and (spoken.whos or spoken.link):
            self.touch.show()
            if new and self.touch.on:  # other words, the pointer still there
                self.touch.held.emit(True)
        else:
            self.touch.hide()

    # --- where it stands from then on

    def size_of(self) -> tuple[int, int]:
        return self.text.width() + 2 * BUBBLE_PAD[0], self.text.height() + 2 * BUBBLE_PAD[1]

    def body_at(self, way: str, over: QRect) -> QRectF:
        """The bubble without its tail on that side of Bit (over, under, left, right), in the window."""
        (w, h), window = self.size_of(), self.parentWidget()
        if way in ("left", "right"):
            x = over.right() + BUBBLE_GAP + 4 + BUBBLE_TAIL if way == "right" else over.left() - BUBBLE_GAP - 4 - BUBBLE_TAIL - w
            y = over.top()
        else:
            x = over.center().x() - w // 2
            y = over.top() - BUBBLE_GAP - BUBBLE_TAIL - h if way == "over" else over.bottom() + 1 + BUBBLE_GAP + BUBBLE_TAIL
        x, y = x + self.nudge[0], y + self.nudge[1]
        floor = self.top_bound if way == "over" else 52 if self.top_bound == 0 else self.top_bound + 4
        return QRectF(max(BUBBLE_EDGE, min(x, window.width() - w - BUBBLE_EDGE)),
                      max(floor, min(y, window.height() - h - BUBBLE_EDGE)) if way != "under" else y, w, h)

    def fits(self, way: str, over: QRect, less: int = 0) -> bool:
        """Whether there is room in the window on that side of Bit; less: so many pixels may be missing."""
        (w, h), window = self.size_of(), self.parentWidget()
        if way == "over":
            return over.top() - BUBBLE_GAP - BUBBLE_TAIL - h >= self.top_bound - less
        if way == "under":
            return over.bottom() + 1 + BUBBLE_GAP + BUBBLE_TAIL + h <= window.height() - BUBBLE_EDGE + less
        if way == "right":
            return over.right() + BUBBLE_GAP + 4 + BUBBLE_TAIL + w <= window.width() - BUBBLE_EDGE + less
        return over.left() - BUBBLE_GAP - 4 - BUBBLE_TAIL - w >= BUBBLE_EDGE - less

    def in_the_way(self, body: QRectF, off: QRect | None) -> bool:
        """The head Bit is up at, or the update's card, which is drawn over it, where the bubble would be."""
        shape = body.toRect()
        return ((off is not None and shape.intersects(off.adjusted(-6, -6, 6, 26)))
                or any(card.isVisible() and card.geometry().intersects(shape) for card in self.parentWidget().findChildren(
                    QWidget, UPDATE_CARD, Qt.FindChildOption.FindDirectChildrenOnly)))

    def pick(self, aim: QRect, off: QRect | None) -> None:
        """The side for Bit there, as place() finds it."""
        shape = self.place(aim, self.top_bound, off)
        self.way = self.side or ("under" if self.below else "over")
        body = trimmed(shape, self.way)
        self.nudge = (0.0, 0.0)
        plain = self.body_at(self.way, aim)
        self.nudge = body.x() - plain.x(), body.y() - plain.y()
        self.picked_for = QRect(aim)

    def open(self, aim: QRect, off: QRect | None, here: bool, now: float) -> None:
        """New words: on the side the last ones had, if that is not long ago and there is room; here: the bubble stands
        already, and the edge its tail is at stays where it is."""
        before, was = self.way, QRectF(self.stood)
        same = bool(before) and (here or now - self.gone < AGAIN)
        if same:
            self.nudge = (0.0, 0.0)
            body = self.body_at(before, aim)
            same = self.fits(before, aim) and not self.in_the_way(body, off) and (here or not self.covers_heads(body, off))
        if same:
            self.picked_for = QRect(aim)
        else:
            self.pick(aim, off)
        w, h = self.size_of()
        if here and self.way == before:
            x, y = was.center().x() - w / 2, was.top()
            if before == "over":
                y = was.bottom() - h
            elif before in ("left", "right"):
                x = was.left() if before == "right" else was.right() - w
            self.stood = self.inside(QRectF(x, y, w, h))
        elif here:
            self.over_there = True
            self.stood = QRectF(was.center().x() - w / 2, was.center().y() - h / 2, w, h)
        else:
            self.stood, self.speed = self.body_at(self.way, self.over), (0.0, 0.0)
            self.lean, self.over_there = 0, False
        self.turned = now

    def covers_heads(self, body: QRectF, off: QRect | None) -> bool:
        heads, shape = self.heads(), body.toRect()
        return heads is not None and any(one.intersects(shape) for one in heads() if off is None or not one.intersects(off))

    def keep_side(self, aim: QRect, off: QRect | None, now: float) -> None:
        """The words' side again: another one only where they have no room on this one, now and where Bit is going, or it
        went far, and what it went to is in the way there. Never back and forth."""
        no_room = not self.fits(self.way, aim, LEEWAY) and not self.fits(self.way, self.over, LEEWAY)
        moved = math.dist(aim.center().toTuple(), self.picked_for.center().toTuple()) > FAR
        hidden = self.in_the_way(self.stood if not moved else self.body_at(self.way, aim), off if moved else None)
        if moved and not no_room and not hidden:
            self.picked_for = QRect(aim)
        if not (no_room or hidden) or (self.lively and now - self.turned < TURNS):
            return
        before = self.way, self.nudge
        self.pick(aim, off)
        if (self.way, self.nudge) != before:
            self.turned, self.over_there = now, True

    def inside(self, body: QRectF) -> QRectF:
        window = self.parentWidget()
        x = max(BUBBLE_EDGE, min(body.x(), window.width() - body.width() - BUBBLE_EDGE))
        y = max(min(self.top_bound, BUBBLE_EDGE), min(body.y(), window.height() - body.height() - BUBBLE_EDGE))
        return QRectF(x, y, body.width(), body.height())

    def wanted(self) -> QPointF:
        """Where it is to be: where it is, as long as its tail reaches Bit from there; else as near as it does."""
        at, (w, _) = self.body_at(self.way, self.over), self.size_of()
        if self.over_there:
            return at.topLeft()
        along, (near, away) = max(0.0, min(ALONG, w / 2 - 30)), GAPS
        if self.way in ("over", "under"):
            slack = -along, along, *((-away, near) if self.way == "over" else (-near, away))
        else:
            slack = *((-near, away) if self.way == "right" else (-away, near)), -BESIDE, BESIDE
        return QPointF(max(at.x() + slack[0], min(self.stood.x(), at.x() + slack[1])),
                       max(at.y() + slack[2], min(self.stood.y(), at.y() + slack[3])))

    def glide(self, now: float) -> bool:
        """A moment on towards where it is to be, softly (at once where nothing may move). Whether it is still on its way."""
        goal, gone = self.wanted(), max(0.0, min(0.05, now - self.glid))
        self.glid = now
        spot, speed = [self.stood.x(), self.stood.y()], [0.0, 0.0]
        for k, to in enumerate((goal.x(), goal.y())):
            if not self.lively:
                spot[k] = to
                continue
            off, pace = spot[k] - to, 2.0 / SOFT_S  # a spring that never swings over
            push, less = (self.speed[k] + pace * off) * gone, math.exp(-pace * gone)
            spot[k], speed[k] = to + (off + push) * less, (self.speed[k] - pace * push) * less
            if abs(spot[k] - to) < 0.3 and abs(speed[k]) < 6.0:
                spot[k], speed[k] = to, 0.0
        if not self.over_there:  # Bit comes nearer: it goes before it, never over its face
            at, near = self.body_at(self.way, self.over), GAPS[0]
            k = 0 if self.way in ("left", "right") else 1
            edge = (at.x(), at.y())[k] + (near if self.way in ("over", "left") else -near)
            if spot[k] > edge if self.way in ("over", "left") else spot[k] < edge:
                spot[k] = edge
        self.stood, self.speed = QRectF(spot[0], spot[1], *self.size_of()), (speed[0], speed[1])
        if math.dist(spot, goal.toTuple()) < 3:
            self.over_there = False
        self.lay()
        return speed != [0.0, 0.0] or math.dist(spot, goal.toTuple()) > 0.3

    def lay(self) -> None:
        """The widget over the bubble as it stands now, and its tail."""
        body = self.stood.toRect()
        self.tail_from(body)
        margins = {"right": (-BUBBLE_TAIL, 0, 0, 0), "left": (0, 0, BUBBLE_TAIL, 0)}.get(
            self.side, (0, -BUBBLE_TAIL, 0, 0) if self.below else (0, 0, 0, BUBBLE_TAIL))
        self.stands = body.adjusted(*margins)
        end = self.ends.toPoint()
        whole = self.stands.united(QRect(end.x() - 2 * SQUARE, end.y() - SQUARE, 4 * SQUARE, 2 * SQUARE + 1)).adjusted(-2, -2, 2, 2)
        drawn = whole, body, self.ends, self.side, self.below, self.tailed
        if drawn == self.drawn:
            return
        self.drawn = drawn
        if self.geometry() != whole:
            self.setGeometry(whole)
        self.touch.setGeometry(body)
        self.update()

    def tail_from(self, body: QRect) -> None:
        """Which edge its tail leaves, as it stands now (it may be passing Bit), and where that ends."""
        bit, face = self.over, self.over.center()
        way = self.way
        if way in ("left", "right") and not (body.left() > face.x() if way == "right" else body.right() < face.x()):
            way = "over" if body.center().y() < face.y() else "under"
        elif way in ("over", "under") and not (body.bottom() < bit.top() + REACH if way == "over" else body.top() > bit.bottom() - REACH):
            way = "right" if body.left() > face.x() else "left" if body.right() < face.x() else way
        self.side, self.below = (way, False) if way in ("left", "right") else ("", way == "under")
        if self.side:
            edge = look.RADIUS + BUBBLE_TAIL
            self.point = int(max(edge, min(face.y() - body.top(), body.height() - edge)))
            x = max(bit.right() + 1 + BUBBLE_GAP, 0) if way == "right" else bit.left() - 1 - BUBBLE_GAP
            x = min(x, body.left() - BUBBLE_TAIL - 1) if way == "right" and x > body.left() - BUBBLE_TAIL - 1 else x
            x = max(x, body.right() + BUBBLE_TAIL + 1) if way == "left" and x < body.right() + BUBBLE_TAIL + 1 else x
            self.ends, self.tailed = QPointF(x, body.top() + self.point), True
            return
        edge = look.RADIUS + BUBBLE_TAIL
        self.point = int(max(edge, min(face.x() - body.left(), body.width() - edge)))
        if not self.reach:
            self.ends = QPointF(face.x(), body.top() - BUBBLE_TAIL if self.below else body.bottom() + 1 + BUBBLE_TAIL)
        elif self.below:
            self.ends = QPointF(face.x() + 6, bit.bottom() - 2)
        else:
            def held(lean: int) -> bool:
                return body.left() + 5 * SQUARE <= face.x() + lean <= body.right() - 5 * SQUARE

            if not self.lean or not held(self.lean) and held(-self.lean):
                self.lean = LEAN if held(LEAN) else -LEAN  # its antenna is at the left
            self.ends = QPointF(face.x() + self.lean, bit.top() + REACH - 1)
        self.tailed = self.ends.y() < body.top() if self.below else self.ends.y() > body.bottom()

    def hush(self) -> None:
        """What was said is over: it folds back into Bit, or is gone at once where nothing may move."""
        if self.isVisible() and self.lively and self.since > -math.inf:
            self.since = -math.inf  # all of its words, on the picture
            self.folding.fold(self.shot(), self.geometry(), self.tip())
        self.gone = time.monotonic()
        self.hide()

    def shot(self) -> QPixmap:
        """Itself, clear round it (grab() would lay a ground under it)."""
        ratio = self.devicePixelRatioF()
        out = QPixmap(self.size() * ratio)
        out.setDevicePixelRatio(ratio)
        out.fill(Qt.GlobalColor.transparent)
        self.render(out, QPoint(), QRegion(), QWidget.RenderFlag(0))
        return out

    def hideEvent(self, event: QHideEvent) -> None:
        self.timer.stop()
        self.touch.hide()
        super().hideEvent(event)

    def coming(self) -> bool:
        """Whether its words are still being spoken."""
        return time.monotonic() - self.since <= OPENS + ALL_IN + A_WORD + WORD_IN

    def run(self) -> None:
        """Its timer goes while it has something to do."""
        busy = self.lively and (self.coming() or self.speed != (0.0, 0.0)
                                or math.dist(self.stood.topLeft().toTuple(), self.wanted().toTuple()) > 0.3)
        if busy != self.timer.isActive():
            self.timer.start() if busy else self.timer.stop()

    def step(self) -> None:
        if self.coming():
            self.update()
        self.glide(time.monotonic())
        self.run()

    # --- drawn

    def body(self) -> QRectF:
        """Itself, without its tail, in its own pixels."""
        return QRectF(self.stood.toRect().translated(-self.geometry().topLeft()))

    def tip(self) -> QPointF:
        """Where its tail ends: at Bit's face, beside its antenna."""
        return self.ends - QPointF(self.geometry().topLeft())

    def faces_at(self) -> list[tuple[QPointF, Who]]:
        if self.spoken is None:
            return []
        body = self.body()
        return [(QPointF(body.left() + BUBBLE_PAD[0] + HEAD + 1.5 + NEXT * n, body.top() + BUBBLE_PAD[1] + self.text.height() / 2), who)
                for n, who in enumerate(self.spoken.whos[:MOST_HEADS])]

    def who_at(self, at: QPointF) -> str:
        """Whose face is there in the body (its session), else the first's."""
        if self.spoken is not None and self.spoken.link:
            return self.spoken.link
        at = at + self.body().topLeft()
        heads = self.faces_at()
        under = [who for spot, who in reversed(heads) if math.dist(spot.toTuple(), at.toTuple()) <= HEAD + 2.5]
        return (under[0] if under else heads[0][1]).session if heads else ""

    def ink(self, kind: str) -> str:
        whos = self.spoken.whos if self.spoken is not None else ()
        if kind == "name":
            return on_cream(whos[0].tint) if len(whos) == 1 and whos[0].tint else INK
        if kind == "how":
            return ink_of(self.colour)
        if kind == "plain":
            return SOFT if self.colour == look.MUTED else INK
        return SOFT

    def paintEvent(self, event: QPaintEvent) -> None:
        if not self.laid:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t, tip, body = time.monotonic() - self.since, self.tip(), self.body()
        size = 1.0 - (1.0 - min(1.0, t / OPENS)) ** 3
        if size < 1.0:  # it grows out of Bit
            p.translate(tip)
            p.scale(0.25 + 0.75 * size, 0.25 + 0.75 * size)
            p.translate(-tip)
        fill(p, pixels(body.toRect(), tip if self.tailed else None, self.side))
        for at, who in self.faces_at():
            head(p, at, HEAD, who)
        left, top = body.left() + BUBBLE_PAD[0], body.top() + BUBBLE_PAD[1] + (self.text.height() - self.high) / 2
        if self.spoken is None and self.sign():
            for y, high in ((3, 8), (13, SQUARE)):  # a mark, in the tone's colour
                p.fillRect(QRectF(left + 1, top + y, SQUARE, high), QColor(ink_of(self.colour)))
        gap = min(A_WORD, ALL_IN / max(1, len(self.laid)))
        for n, word in enumerate(self.laid):
            come = max(0.0, min(1.0, (t - OPENS * 0.7 - n * gap) / WORD_IN))
            if come <= 0.0:
                break
            ink = QColor(self.ink(word.kind))
            ink.setAlphaF(come)
            p.setPen(ink)
            p.setFont(self.kinds[word.kind])
            p.drawText(QPointF(left + self.aside + word.x, top + word.y + 13.0 + 3.0 * (1.0 - come)), word.text)
        p.end()
