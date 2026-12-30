"""The bubble that answers: a session's question opened over Space, its options to click, or a plan to read and OK.

A click on a question's small bubble (graphspace) opens it here when it can be answered from tabmancer
(asking.waiting); any other goes to its tab, as it always did. The one question of most is answered by a click on an
option; several go one after another and are sent together. Beside the options there is always a place for your own
words, and always the way to the tab. A plan shows whole, with OK and what to change.

What you looked at is what is answered: the card keeps its Asking and never fetches another. While it is open it looks
a few times a second whether the question still waits; answered in the tab, or by another window, it says so, takes
the options away and leaves the words you typed. Only once the session has the answer does the card go, and the tick
drops into the bubble (answered)."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen, QTextCharFormat, QTextCursor, QTextFormat
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .. import asking
from ..asking import Asking, Question
from . import look
from .inboxnotes import NoteOpen
from .listrows import RECOMMENDED
from .spacecanvas import GlassCard, keeps_key
from .teamgraph import ASK

NOTE_WIDE = 300  # a note's card: narrow, to fit between the heads
SHORT_TAIL, FAR = 50, 30  # pixels from its head that cost nothing; each one more, as so many covered ones
LONG_TAIL, TOO_FAR = 100, 400  # past this no other head is worth it: only where there is no room at all nearer
BY_BUBBLE, BY_MIDDLE = 60, 8  # each pixel between it and the bubble that was clicked, and between their middles, the same way
ON_PANEL, ON_ASKER = 4, 20  # a panel's pixel, and one of the head that asks, for so many of another head's
WIDE, WIDE_PLAN = 360, 620  # pixels; with previews or a plan
TALL_PLAN = 440  # a plan's text at the most: it scrolls
LOOKS = 300  # milliseconds between two looks at the question
LINGERS = 2200  # milliseconds "answered in its tab" stands before the card goes by itself
DEAF = 0.4  # seconds after it opens in which nothing is taken: the second click of a double one
OPENS = 150  # milliseconds it takes to open
STRAYS = 140  # pixels its head may walk off from an open card before it goes after it
GAP, UNDER = 14, 48  # pixels from the head; under it, clear of its words
KEPT = 8  # questions closed half way: what you picked and typed in them
HEADINGS = {1: 12.5, 2: 11.0, 3: 10.0}  # points, a plan's
OVER = {"gone": "It is not waiting any more.", "elsewhere": "Answered elsewhere.",
        "failed": "It did not take the answer. Please answer in its tab."}


@dataclass
class Draft:
    """What you have picked and typed of one question."""

    picked: list[str] = field(default_factory=list)  # labels
    words: str = ""

    def said(self, q: Question) -> str | list[str]:
        """As asking.answer takes it."""
        words = self.words.strip()
        if q.multi:
            return [*(o.label for o in q.options if o.label in self.picked), *([words] if words else [])]
        return words or (self.picked[0] if self.picked else "")


class OptionRow(QPushButton):
    """One option: its number, its label, what it means under it."""

    def __init__(self, number: int, label: str, description: str, multi: bool, wide: int) -> None:
        super().__init__()
        self.number, self.multi = number, multi
        self.label = label.removesuffix(RECOMMENDED)
        self.best, self.description = self.label != label, description
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName(label)
        self.wide = wide
        self.setFixedSize(wide, self.sizeHint().height())

    def parts(self) -> tuple[QRectF, QRectF]:
        """Where its label and its description go."""
        room = self.wide - 34.0 - 10.0
        flags = Qt.TextFlag.TextWordWrap
        name = QFontMetricsF(look.ui_font(9.2, bold=True)).boundingRect(QRectF(0, 0, room - (90 if self.best else 0), 999), flags, self.label)
        told = QFontMetricsF(look.ui_font(8.4)).boundingRect(QRectF(0, 0, room, 999), flags, self.description) if self.description else QRectF()
        top = QRectF(34, 7, name.width() + 2, name.height())
        return top, QRectF(34, top.bottom() + 1, room, told.height())

    def sizeHint(self) -> QSize:
        name, told = self.parts()
        return QSize(self.wide, round((told if told.height() else name).bottom() + 8))

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on, hot = self.isChecked(), self.underMouse() and self.isEnabled()
        p.setPen(QPen(QColor(ASK if on else look.EDGE_STRONG if hot else look.LINE), 1.0))
        p.setBrush(QColor(look.LIFTED if on or hot else look.RAISED))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS_SMALL, look.RADIUS_SMALL)
        name, told = self.parts()
        mark = QRectF(10, name.center().y() - 7, 14, 14)
        if self.multi:  # a box to tick, else its number: the key that picks it
            p.setPen(QPen(QColor(ASK if on else look.DIM), 1.2))
            p.setBrush(QColor(ASK) if on else Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(mark.adjusted(1, 1, -1, -1), 2, 2)
            if on:
                p.setPen(QPen(QColor(look.GROUND), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                x, y = mark.center().x(), mark.center().y()
                p.drawPolyline([QPoint(round(x - 3), round(y)), QPoint(round(x - 1), round(y + 3)), QPoint(round(x + 3), round(y - 3))])
        else:
            p.setFont(look.font(8.4))
            p.setPen(QColor(ASK if on or hot else look.DIM))
            p.drawText(mark, Qt.AlignmentFlag.AlignCenter, str(self.number))
        dim = not self.isEnabled() and not on  # sent: the one picked stays lit
        p.setFont(look.ui_font(9.2, bold=True))
        p.setPen(QColor(look.DIM if dim else look.TEXT))
        p.drawText(name, Qt.TextFlag.TextWordWrap, self.label)
        if self.best:
            p.setFont(look.ui_font(8.0))
            p.setPen(QColor(look.DIM if dim else look.GREEN))
            p.drawText(QRectF(self.wide - 110, name.top(), 100, name.height()), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "recommended")
        if self.description:
            p.setFont(look.ui_font(8.4))
            p.setPen(QColor(look.DIM if dim else look.MUTED))
            p.drawText(told, Qt.TextFlag.TextWordWrap, self.description)
        p.end()


class PlanText(QTextBrowser):
    """A plan, read only: it loads nothing and opens nothing."""

    def calm_headings(self) -> None:
        """Its headings in the card's own sizes: Markdown's are a page's."""
        block = self.document().begin()
        while block.isValid():
            if level := block.blockFormat().headingLevel():
                at = QTextCursor(block)
                at.select(QTextCursor.SelectionType.BlockUnderCursor)
                form = QTextCharFormat()
                form.setFontPointSize(HEADINGS.get(level, 9.4))
                form.setProperty(QTextFormat.Property.FontSizeAdjustment, 0)
                at.mergeCharFormat(form)
                around = block.blockFormat()
                around.setTopMargin(0 if block == self.document().begin() else 10)
                around.setBottomMargin(3)
                QTextCursor(block).setBlockFormat(around)
            block = block.next()

    def loadResource(self, kind, name):
        return None


def gap_of(a: QRect, b: QRect) -> float:
    """Pixels between two boxes; 0 where they touch."""
    return math.hypot(max(a.left() - b.right(), b.left() - a.right(), 0), max(a.top() - b.bottom(), b.top() - a.bottom(), 0))


class BesideCard(GlassCard):
    """A card that opens at a head, or at a row (anchor), and stands beside it, inside bounds: what it holds is its body."""

    closed = Signal()

    def __init__(self, name: str, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(border_colour=QColor("#6f6d66"), bit_perch=False, parent=parent)
        self.setObjectName(name)
        self.accent, self.team, self.session = accent, "", ""
        self.anchor, self.bounds = QRect(), QRect()
        self.fitted = QSize()  # the room it was laid out for
        self.tallest = 0  # pixels, of all it shows one after another
        self.side, self.drift = "", QPoint()  # of its head, kept while it is open; and how far off that place its head left it
        self.since = 0.0  # when it opened
        self.body: QWidget | None = None
        self.opening = QVariantAnimation(self)
        self.opening.setDuration(OPENS)
        self.opening.setStartValue(0.0)
        self.opening.setEndValue(1.0)
        self.opening.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.opening.valueChanged.connect(self.place)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.hide()

    def come(self, lively: bool) -> None:
        """Seen from now on: it grows out of its anchor, or is there at once."""
        self.since, self.fitted = time.monotonic(), self.bounds.size()
        self.side, self.drift = "", QPoint()
        self.show()
        self.raise_()
        if lively:
            self.opening.start()
        else:
            self.opening.stop()
            self.place()

    def new_body(self) -> QVBoxLayout:
        if self.body is not None:
            self.body.hide()
            self.body.deleteLater()
        self.body = QWidget(self)
        col = QVBoxLayout(self.body)
        col.setContentsMargins(12, 9, 12, 10)
        col.setSpacing(7)
        return col

    def follow(self, anchor: QRect | None, bounds: QRect, along: bool = True) -> None:
        """Its head stands elsewhere on the screen now; None: it is not in Space any more. along: you moved the view, and it goes
        with it; else its head walked, and it stays where it is while that is still beside it."""
        if self.isVisible() and anchor is not None and (anchor, bounds) != (self.anchor, self.bounds):
            if not along and self.side and self.body is not None:
                before = self.spot_at(self.side)
                self.anchor = anchor
                self.drift += before - self.spot_at(self.side)
            self.anchor, self.bounds = anchor, bounds
            self.fit_anew()
            self.raise_()

    def fit_anew(self) -> None:
        """In its place; laid out again where the room is another: the keys and what is typed stay where they were."""
        if self.bounds.size() == self.fitted:
            self.place()
            return
        self.fitted = self.bounds.size()
        keys, box = QApplication.focusWidget(), getattr(self, "box", None)
        mine, typing = keys is not None and (keys is self or self.isAncestorOf(keys)), keys is not None and keys is box
        at = box.cursorPosition() if box is not None else 0
        self.lay_anew()
        self.since = time.monotonic()  # nothing is where it was: deaf for a moment
        self.box.setCursorPosition(at)
        if mine:
            (self.box if typing else self.keys_at()).setFocus()

    def lay_anew(self) -> None:
        """The same again, for the room there is now."""

    def keys_at(self) -> QWidget:
        """What has the keys while nothing is typed."""
        return self

    def label(self, words: str, size: float, colour: str, *, bold: bool = False, wrap: int = 0) -> QLabel:
        out = QLabel(words)
        out.setTextFormat(Qt.TextFormat.PlainText)
        out.setFont(look.ui_font(size, bold=bold))
        out.setStyleSheet(f"QLabel {{ color: {colour}; background: transparent; border: none; }}")
        if wrap:
            out.setWordWrap(True)
            out.setFixedWidth(wrap)
        return out

    def button(self, words: str, tip: str, slot, kind: str = "secondary") -> QPushButton:
        out = QPushButton(words)
        out.setCursor(Qt.CursorShape.PointingHandCursor)
        out.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        out.setFont(look.ui_font(8.6, bold=kind == "primary"))
        out.setToolTip(tip)
        out.setStyleSheet(look.button_qss(kind, self.accent, pad="4px 11px"))
        out.clicked.connect(slot)
        return out

    def spot_at(self, side: str) -> QPoint:
        """Its corner on this side of its head."""
        wide, tall, b, a = self.body.width(), self.body.sizeHint().height(), self.bounds, self.anchor
        most = max(self.tallest, tall)
        if side in ("right", "left"):
            x = a.right() + GAP if side == "right" else a.left() - GAP - wide
        else:
            x = max(b.left(), min(b.right() - wide, a.center().x() - wide // 4))
        if side == "above":
            return QPoint(x, a.top() - GAP - tall)
        return QPoint(x, a.bottom() + UNDER if side == "below" else max(b.top(), min(b.bottom() - most, a.center().y() - most // 2)))

    def pick_side(self) -> str:
        """Over its head, or under it, wherever it fits; beside it, or over it when there is no room there either."""
        b, a, wide = self.bounds, self.anchor, self.body.width()
        room = {"above": a.top() - GAP - self.tallest >= b.top(), "below": a.bottom() + UNDER + self.tallest <= b.bottom(),
                "right": a.right() + GAP + wide <= b.right(), "left": a.left() - GAP - wide >= b.left()}
        if room.get(self.side):
            return self.side
        return next((side for side, fits in room.items() if fits), "on")

    def place(self, _share: object = None) -> None:
        """On its side of its head; never on the head while there is room beside it. Open, it stays there."""
        if self.body is None:
            return
        size, a = self.body.sizeHint(), self.anchor
        self.body.setFixedHeight(size.height())
        wide, tall = self.body.width(), size.height()
        self.tallest = max(self.tallest, tall)
        at = QRect(self.spot_at(self.side) + self.drift, QSize(wide, tall)) if self.side else QRect()
        if at.isEmpty() or self.drift.isNull() or at.intersects(a) or not self.bounds.contains(at) or gap_of(at, a) > STRAYS:
            self.side, self.drift = self.pick_side(), QPoint()
            at = QRect(self.spot_at(self.side), QSize(wide, tall))
        x, y, above = at.x(), at.y(), self.side == "above"
        share = self.opening.currentValue() if self.opening.state() != QVariantAnimation.State.Stopped else 1.0
        w, h = round(wide * (0.55 + 0.45 * share)), round(tall * (0.12 + 0.88 * share))
        self.setGeometry(x + round((wide - w) * 0.25), y + (tall - h if above else 0), w, h)  # it grows out of the bubble
        self.body.move(0, 0)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(self._border_colour, 1.0))
        p.setBrush(QColor(look.CARD))  # nothing of the space through its words
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS, look.RADIUS)
        p.end()

    def wheelEvent(self, event) -> None:
        event.accept()

    def mousePressEvent(self, event) -> None:
        event.accept()  # never through it to the space


class NoteCard(BesideCard):
    """What a session's turn ended by asking, beside its head: the note whole, with its answer line (inboxnotes)."""

    gone = Signal()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if not event.spontaneous():
            self.gone.emit()

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__("note-card", accent, parent)
        self.note = NoteOpen(accent, faced=False)
        self.note.head.folded.connect(self.hide)
        self.col: QVBoxLayout | None = None
        self.taken: list[QRect] = []  # the other heads: better not on them
        self.panels: list[QRect] = []  # still less on these
        self.by = QRect()  # the bubble that was clicked

    def place(self, _share: object = None) -> None:
        """Out of the bubble that was clicked, where it covers the fewest of the others, near its own head; there at once."""
        if self.body is None:
            return
        a, b, wide = self.anchor, self.bounds, self.body.width()
        self.col.activate()  # its words get their width, and with it as many lines as they need
        self.note.said.fit()
        self.col.activate()
        tall = max(self.body.sizeHint().height(), self.col.totalHeightForWidth(wide))
        self.body.setFixedHeight(tall)

        own = a.adjusted(-60, -8, 60, 32)  # its head and name

        kinds = (self.taken, 1), ((own,), 1), (self.panels, ON_PANEL), ((a.adjusted(-6, -6, 6, 6),), ON_ASKER)

        def cost(spot: QRect) -> int:
            """What it covers of the others, and how long the tail to it is beyond a short one: near by all the same."""
            covered = sum(much * hit.width() * hit.height() for others, much in kinds for other in others
                          if not (hit := spot & other).isEmpty())
            away = round(gap_of(spot, a))
            return (covered + FAR * max(0, away - SHORT_TAIL) + TOO_FAR * max(0, away - LONG_TAIL)
                    + (0 if self.by.isEmpty() else BY_BUBBLE * round(gap_of(spot, self.by))
                       + BY_MIDDLE * round(math.dist(spot.center().toTuple(), self.by.center().toTuple()))))

        def along(low: int, high: int, long: int, edges: list[tuple[int, int]]) -> set[int]:
            """Where it may begin one way: here and there, and right beside each of these."""
            return {*range(low, max(low, high - long) + 1, 24),
                    *(at for start, end in edges for at in (start - long - 8, end + 8) if low <= at <= high - long)}

        beside = [box for box in (*self.panels, a, self.by) if not box.isEmpty()]
        spots = [QRect(x, y, wide, tall) for x in along(b.left(), b.right(), wide, [(box.left(), box.right()) for box in beside])
                 for y in along(b.top(), b.bottom(), tall, [(box.top(), box.bottom()) for box in beside])]
        self.setGeometry(min(spots, key=cost))
        self.body.move(0, 0)

    def show_for(self, slip, anchor: QRect, bounds: QRect, lively: bool, taken: list[QRect] | None = None,
                 by: QRect | None = None, panels: list[QRect] | None = None) -> None:
        self.taken, self.by, self.panels = taken or [], by or QRect(), panels or []
        if self.col is None:
            self.col = self.new_body()
            self.col.setContentsMargins(0, 0, 0, 0)
            self.col.addWidget(self.note)
        self.body.setFixedWidth(NOTE_WIDE)
        self.anchor, self.bounds = anchor, bounds
        self.note.set(slip, time.time())
        self.body.show()
        self.note.said.fit()
        self.come(lively)
        self.opening.stop()  # there at once: its tail is drawn to where it stands
        self.place()


class AnswerCard(BesideCard):
    """The open question. show_for() with what it was asked and where its head is; it lets go by itself."""

    answered = Signal(str, str, str)  # the session has your answer: its team, itself, the words for its bubble
    tab_asked = Signal(str, str)  # to its tab: team, session
    failed = Signal(str, str)  # the session did not take it (told while the card is closed): team, session
    opened = Signal(str)  # its session: the small bubble gives its place to it

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__("canvas-answer-card", accent, parent)
        self.asking: Asking | None = None
        self.drafts: dict[str, dict[str, Draft]] = {}  # by token: a card closed half way opens as it was
        self.step, self.state, self.said = 0, "waiting", ""
        self.lively = True
        self.rows: list[OptionRow] = []
        self.box: QLineEdit | None = None
        self.plan: PlanText | None = None
        self.looks = QTimer(self)
        self.looks.setInterval(LOOKS)
        self.looks.timeout.connect(self.look_again)
        self.leaves = QTimer(self)
        self.leaves.setSingleShot(True)
        self.leaves.timeout.connect(self.leave)

    # --- opening and closing

    def show_for(self, asked: Asking, team: str, session: str, who: str, colour: str, anchor: QRect, bounds: QRect,
                 *, lively: bool = True) -> None:
        """This question, beside its head (anchor, in the canvas's pixels), inside bounds."""
        again = self.asking is not None and self.asking.token == asked.token and self.isVisible()
        self.asking, self.team, self.session, self.who, self.colour = asked, team, session, who, colour
        self.anchor, self.bounds, self.lively = anchor, bounds, lively
        if again:
            self.fit_anew()
            return
        kept = self.drafts.pop(asked.token, None) or {q.text: Draft() for q in asked.questions} or {"": Draft()}
        self.drafts = {**dict(list(self.drafts.items())[-KEPT:]), asked.token: kept}
        self.state, self.said, self.tallest = "waiting", "", 0
        self.leaves.stop()
        self.opening.stop()
        for self.step in reversed(range(max(1, len(asked.questions)))):  # its place fits the tallest: it stays there
            self.build()
        self.looks.start()
        self.opened.emit(session)
        self.come(lively)
        self.setFocus()

    def leave(self) -> None:
        """Closed: what you picked and typed is kept while the question stands."""
        if not self.isVisible():
            return
        if self.state != "sent":  # one on its way is watched till the session has it
            self.looks.stop()
        self.opening.stop()
        self.hide()
        self.closed.emit()

    def lay_anew(self) -> None:
        bar = self.plan.verticalScrollBar() if self.plan is not None else None
        read = bar.value() / max(1, bar.maximum()) if bar is not None else 0.0
        here, self.tallest = self.step, 0
        for step in (*(k for k in range(len(self.asking.questions)) if k != here), here):  # its place fits the tallest
            self.step = step
            self.build()
        if self.plan is not None:
            self.plan.verticalScrollBar().setValue(round(read * self.plan.verticalScrollBar().maximum()))

    # --- what is in it

    def question(self) -> Question | None:
        return self.asking.questions[self.step] if self.asking is not None and self.asking.questions else None

    def draft(self) -> Draft:
        q = self.question()
        return self.drafts[self.asking.token][q.text if q is not None else ""]

    def answers(self) -> dict[str, str | list[str]]:
        return {q.text: self.drafts[self.asking.token][q.text].said(q) for q in self.asking.questions}

    def build(self) -> None:
        """The question at hand, drawn anew."""
        asked, q = self.asking, self.question()
        draft, over = self.draft(), self.state in OVER
        previews = q is not None and any(o.preview for o in q.options)
        wide = min(WIDE_PLAN if asked.plan or previews else WIDE, max(260, self.bounds.width() - 24))
        inner = wide - 24
        col = self.new_body()
        self.rows, self.plan, self.shown = [], None, None
        head = QHBoxLayout()
        head.setSpacing(7)
        head.addWidget(self.label("?", 10.5, ASK, bold=True))
        name = self.label(self.who, 8.6, self.colour, bold=True)
        head.addWidget(name)
        about = "Plan" if asked.plan else q.header
        if about:
            head.addWidget(self.label(about, 8.4, look.MUTED))
        head.addStretch(1)
        if len(asked.questions) > 1:
            head.addWidget(self.label(f"{self.step + 1} of {len(asked.questions)}", 8.4, look.MUTED))
        shut = self.button("×", "Close; what you typed is kept (Esc)", self.leave, "ghost")
        shut.setFixedSize(24, 22)
        shut.setStyleSheet(look.button_qss("ghost", self.accent, pad="0px"))
        head.addWidget(shut)
        col.addLayout(head)
        if asked.plan:
            self.plan = PlanText()
            self.plan.setOpenLinks(False)
            self.plan.setFont(look.ui_font(9.2))
            self.plan.setMarkdown(asked.plan)
            self.plan.calm_headings()
            self.plan.setStyleSheet(f"QTextBrowser {{ background: #101014; color: {look.TEXT}; border: 1px solid {look.LINE};"
                                    f" border-radius: {look.RADIUS_SMALL}px; padding: 6px 8px; }}")
            self.plan.document().setTextWidth(inner - 34)
            tall = round(self.plan.document().size().height()) + 18
            self.plan.setFixedSize(inner, max(80, min(tall, TALL_PLAN, self.bounds.height() - 190)))
            self.plan.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
            col.addWidget(self.plan)
        else:
            col.addWidget(self.label(q.text, 10.0, look.TEXT, bold=True, wrap=inner))
            if not over:
                for i, option in enumerate(q.options):
                    row = OptionRow(i + 1, option.label, option.description, q.multi, inner)
                    row.setChecked(option.label in draft.picked)
                    row.clicked.connect(lambda _=False, label=option.label: self.pick(label))
                    row.installEventFilter(self)
                    row.setEnabled(self.state == "waiting")
                    self.rows.append(row)
                    col.addWidget(row)
                if previews:
                    self.shown = QPlainTextEdit()
                    self.shown.setReadOnly(True)
                    self.shown.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
                    self.shown.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
                    self.shown.setFont(look.font(8.6))
                    self.shown.setStyleSheet(f"QPlainTextEdit {{ background: #101014; color: {look.TEXT}; border: 1px solid {look.LINE};"
                                             f" border-radius: {look.RADIUS_SMALL}px; padding: 4px; }}")
                    lines = max(o.preview.count("\n") + 1 for o in q.options)
                    self.shown.setFixedSize(inner, min(220, round(lines * QFontMetricsF(look.font(8.6)).lineSpacing()) + 22))
                    self.preview(next((i for i, o in enumerate(q.options) if o.label in draft.picked), 0))
                    col.addWidget(self.shown)
        self.box = QLineEdit(draft.words)
        self.box.setPlaceholderText("What to change, to send it back…" if asked.plan else "Something else as well, in your own words…"
                                    if q.multi else "Or in your own words…")
        self.box.setFont(look.ui_font(9.0))
        self.box.setFixedHeight(28)
        self.box.setReadOnly(self.state != "waiting")
        self.box.setStyleSheet(f"QLineEdit {{ background: #101014; color: {look.TEXT}; border: 1px solid {look.LINE};"
                               f" border-radius: {look.RADIUS_SMALL}px; padding: 0px 8px; }} QLineEdit:focus {{ border-color: {ASK}; }}")
        self.box.textEdited.connect(self.typed)
        self.box.installEventFilter(self)
        if not over or draft.words:
            col.addWidget(self.box)
        foot = QHBoxLayout()
        foot.setSpacing(6)
        self.line = self.label("", 8.4, look.MUTED)
        self.line.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        foot.addWidget(self.line, 1)
        self.tab = self.button("Go to tab", "Answer it in its own tab", self.to_tab, "secondary" if self.state != "failed" else "primary")
        self.go = self.back = None
        if not over:
            if self.step:
                self.back = self.button("Back", "The question before", self.step_back)
                foot.addWidget(self.back)
            foot.addWidget(self.tab)
            if asked.plan:
                self.back = self.button("Send back", "Turn the plan down with what you wrote (Enter in the box)", self.send_back)
                foot.addWidget(self.back)
                self.go = self.button("OK, go on", "Approve the plan: the session starts on it", self.approve, "primary")
            else:
                last = self.step == len(asked.questions) - 1
                self.go = self.button("Send" if last else "Next", "Send the answer (Enter)" if last else "The next question (Enter)",
                                      self.forth, "primary")
            foot.addWidget(self.go)
        elif self.state == "failed":
            foot.addWidget(self.tab)
        col.addLayout(foot)
        self.body.setFixedWidth(wide)
        self.body.show()
        self.refresh()

    def refresh(self) -> None:
        """What can be pressed now, and the line at the foot."""
        waits, q, asked = self.state == "waiting", self.question(), self.asking
        words = self.said or OVER.get(self.state) or ("Sending…" if self.state == "sent" else "")
        self.line.setText(words)
        self.line.setToolTip(look.tip(words))
        if self.go is not None:
            if asked.plan:  # words of yours never go lost in an OK
                change = bool(self.draft().words.strip())
                self.go.setEnabled(waits and not change)
                self.go.setToolTip("You wrote what to change: send it back, or empty the box to OK it as it is" if change
                                   else "Approve the plan: the session starts on it")
                self.back.setEnabled(waits and change)
            else:
                last = self.step == len(asked.questions) - 1
                self.go.setEnabled(waits and (not asking.wrong(asked, self.answers()) if last else bool(self.draft().said(q))))
        for row, option in zip(self.rows, q.options if q is not None else (), strict=False):
            row.setChecked(option.label in self.draft().picked)
            row.setEnabled(waits)
            row.update()
        self.body.layout().activate()
        self.place()

    def preview(self, at: int) -> None:
        if self.shown is not None:
            self.shown.setPlainText(self.question().options[at].preview or "No preview of this one.")

    # --- your answer

    def ready(self) -> bool:
        return self.state == "waiting" and time.monotonic() - self.since >= DEAF

    def pick(self, label: str) -> None:
        """An option clicked: the only question's is the answer, one of several goes on to the next."""
        if not self.ready() or (q := self.question()) is None:
            self.refresh()
            return
        draft = self.draft()
        if q.multi:
            draft.picked = [x for x in draft.picked if x != label] if label in draft.picked else [*draft.picked, label]
            self.refresh()
            return
        draft.picked, draft.words = [label], ""
        self.box.clear()
        self.refresh()
        self.forth()

    def typed(self, words: str) -> None:
        draft, q = self.draft(), self.question()
        draft.words = words
        if q is not None and not q.multi and words.strip():
            draft.picked = []
        self.said = ""
        self.refresh()

    def forth(self) -> None:
        """The next question, or all the answers sent."""
        if not self.ready():
            return
        if self.asking.plan:
            self.send_back()
        elif self.step < len(self.asking.questions) - 1:
            if self.draft().said(self.question()):
                self.step += 1
                self.build()
                self.setFocus()
        else:
            self.sent(asking.answer(self.asking, self.answers()))

    def step_back(self) -> None:
        self.step -= 1
        self.build()
        self.setFocus()

    def approve(self) -> None:
        if self.ready():
            self.sent(asking.approve(self.asking))

    def send_back(self) -> None:
        if self.ready():
            self.sent(asking.send_back(self.asking, self.draft().words))

    def sent(self, why_not: str) -> None:
        """On its way, or why it is not."""
        self.said = why_not
        if not why_not:
            self.state = "sent"
        elif why_not == asking.GONE:
            self.said = ""
            self.look_again()
            return
        self.refresh()

    def words(self) -> str:
        """The answer as its bubble says it: the first one."""
        if self.asking.plan:
            return self.draft().words.strip() or "OK"
        said = self.answers()[self.asking.questions[0].text]
        return (", ".join(said) if isinstance(said, list) else said).removesuffix(RECOMMENDED)

    def look_again(self) -> None:
        """Whether the question still waits, and whether the session has the answer."""
        if self.asking is None or self.state in OVER:
            self.looks.stop()
            return
        now = asking.state(self.asking)
        if now == self.state:
            return
        self.state = now
        if now == "taken":
            self.looks.stop()
            team, session, words = self.team, self.session, self.words()
            self.leave()
            self.answered.emit(team, session, words)
        elif now in OVER:
            self.looks.stop()
            if not self.isVisible():
                if now == "failed":
                    self.failed.emit(self.team, self.session)
                return
            typed = any(d.words.strip() for d in self.drafts[self.asking.token].values())
            self.build()
            if now != "failed" and not typed:
                self.leaves.start(LINGERS)
        elif self.isVisible():
            self.refresh()

    def to_tab(self) -> None:
        team, session = self.team, self.session
        self.leave()
        self.tab_asked.emit(team, session)

    # --- keys

    def eventFilter(self, watched, event) -> bool:
        if watched is self.box:
            if keeps_key(event, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape):
                return True
            if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
                self.leave()
                return True
            if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if self.box.text().strip() or self.asking.questions:
                    self.forth()
                return True
        elif event.type() == QEvent.Type.Enter and watched in self.rows:
            self.preview(self.rows.index(watched))
        return super().eventFilter(watched, event)

    def number(self, event) -> int:
        """The option a key picks, from 0; -1: none."""
        at = event.key() - Qt.Key.Key_1
        plain = not event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        return at if plain and 0 <= at < len(self.rows) else -1

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ShortcutOverride and (
                self.number(event) >= 0 or event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter)):
            event.accept()  # the window has keys of its own for these
            return True
        return super().event(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.leave()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.go is not None and self.go.isEnabled() and not self.asking.plan:
                self.forth()
        elif (at := self.number(event)) >= 0:
            self.rows[at].click()
        else:
            super().keyPressEvent(event)
