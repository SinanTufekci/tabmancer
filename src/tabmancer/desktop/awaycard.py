"""The card that tells what happened while you were away (awaysum): over the whole window, the rest dimmed behind it, Bit
on its upper edge. Who waits for you comes first, with the answers that can be given from here; then what was finished, a
line for each team; then what is stuck. At the top a square for each session that finished something, in the hour it did.

It only shows and asks: awaydesk decides when it opens, gives the answers and goes where a row is clicked."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPointF, QRect, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .. import awaysum
from ..awaysum import Item, Summary
from . import look
from .inboxnotes import AnswerBox
from .panelparts import CutLabel, Face, Painted, draw_face

NAME = "away-card"  # its floor's name for Bit
TITLE = "While you were away"
NOTHING = "Nothing was finished while you were away, and nobody waits for you."
NOT_AWAY = "You have not been away for an hour yet, so there is nothing to tell."
BY_ITSELF = "Opens by itself after 4 hours away."
KEY_ONLY = "It does not open by itself: y shows it, and Settings turns it on again."
NOT_SAVED = "That could not be saved: it is as it was."
WIDE, EDGE = 600, 16  # pixels: the card, and what stays free round it
BIT_ROOM = 84  # over it, for Bit
PAD, INDENT = 26, 46  # a row's words begin so far right of its face's edge
RISES_MS, GOES_MS, RISE = 260, 130, 30
CALM_MS = 350  # a click sooner than this was meant for what was there before the card
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
EDGE = 2  # of the open square
SQUARE, STEP = 11, 13  # the strip's
WHOLE = 14  # lines of what your OK is wanted for: all of it
MOST_HIGH = 6  # squares over one another
HEADS = {awaysum.WAITS: "WAITS FOR YOU", awaysum.DONE: "FINISHED", awaysum.STUCK: "STUCK"}
OPTIONS, PERMIT, LOOK, WRITE, TAB, NONE = "options", "permit", "look", "write", "tab", ""


@dataclass(frozen=True)
class Way:
    """How one that waits can be answered from here."""

    kind: str = NONE  # OPTIONS: a button each; PERMIT: Allow once and Refuse; LOOK: too long for a row; WRITE: a line
    words: str = ""  # what it wants, where that is known better than the summary tells it
    note: str = ""  # in plain words over that: what a command is for
    code: bool = False  # words is a command
    options: tuple[str, ...] = ()
    asked: object = None  # asking.Asking, asking.Permit, or a note's id: what was seen is what is answered
    picked: int = -1  # the button that is down: its answer is on its way
    over: str = ""  # dealt with: what to say of it
    tab: bool = True  # there is a tab to go to


def length(seconds: float) -> str:
    """9h 12m"""
    minutes = max(1, round(seconds / 60))
    days, hours, minutes = minutes // 1440, minutes // 60 % 24, minutes % 60
    return " ".join(part for part in (f"{days}d" if days else "", f"{hours}h" if hours else "",
                                      f"{minutes}m" if minutes and not days else "") if part)


def many(count: int, what: str) -> str:
    return f"{count} {what}" + ("" if count == 1 else "s")


def under_title(told: Summary) -> str:
    commits = sum(item.commits for item in told.items)
    parts = [length(told.back - told.start) if told.back else "", f"{told.finished} finished" if told.finished else "",
             many(commits, "commit") if commits else ""]
    return " · ".join(part for part in parts if part)


def line_of(told: Summary) -> str:
    """Bit's line, after an hour or more away."""
    waits, stuck = (sum(item.what == what for item in told.items) for what in (awaysum.WAITS, awaysum.STUCK))
    parts = [f"{told.finished} done" if told.finished else "", f"{waits} wait{'s' if waits == 1 else ''} for you" if waits else "",
             f"{stuck} stuck" if stuck else ""]
    return ", ".join(part for part in parts if part)


def ago(at: float, now: float) -> str:
    return "now" if now - at < 60 else length(now - at).split()[0]


class Strip(Painted):
    """The time away in columns: a square for each session that finished something then, in its team's colour; an open
    amber one for one that got stuck."""

    def __init__(self, strip: awaysum.Strip, tints: dict[str, str]) -> None:
        super().__init__()
        self.days, self.columns, self.tints = strip.step >= 24, strip.columns, tints
        self.most = min(MOST_HIGH, max((len(column.marks) for column in self.columns), default=0))
        self.setMouseTracking(True)
        self.setAccessibleName(", ".join(self.words(mark) for column in self.columns for mark in column.marks))

    def tall(self, width: int) -> float:
        return self.most * STEP + 5 + QFontMetricsF(look.font(8)).height() + 2

    def boxes(self, width: int) -> list[tuple[QRectF, awaysum.Mark]]:
        """Each square there is room for, and what it is of; the ones past that are in the tip of the top one."""
        wide = width / max(1, len(self.columns))
        return [(QRectF(round(n * wide + (wide - 4 - SQUARE) / 2), (self.most - k - 1) * STEP, SQUARE, SQUARE), mark)
                for n, column in enumerate(self.columns) for k, mark in enumerate(column.marks[:MOST_HIGH])]

    def words(self, mark: awaysum.Mark) -> str:
        whose = f"{mark.name} · {mark.team}" if mark.team and mark.team != mark.name else mark.name
        return f"{whose}, {'stuck' if mark.what == awaysum.STUCK else 'finished'} {'on ' if self.days else 'at '}{self.clock(mark.at)}"

    def clock(self, at: float) -> str:
        when = datetime.fromtimestamp(at)
        return f"{DAYS[when.weekday()]} {when:%H:%M}" if self.days else f"{when:%H:%M}"

    def tip_at(self, at: QPointF) -> str:
        for box, mark in self.boxes(self.width()):
            if box.adjusted(-1, -1, 1, 1).contains(at):
                column = next(column for column in self.columns if mark in column.marks)
                rest = column.marks[MOST_HIGH:] if column.marks.index(mark) == MOST_HIGH - 1 else ()
                return "\n".join(self.words(one) for one in (mark, *rest))
        return ""

    def draw(self, p: QPainter, width: int) -> None:
        wide, ground = width / max(1, len(self.columns)), self.most * STEP + 1
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for box, mark in self.boxes(width):
            if mark.what == awaysum.STUCK:  # open inside: told from the full ones by more than its colour
                x, y, side = box.x(), box.y(), SQUARE - 2 * EDGE
                for edge in (QRectF(x, y, SQUARE, EDGE), QRectF(x, y + SQUARE - EDGE, SQUARE, EDGE), QRectF(x, y + EDGE, EDGE, side),
                             QRectF(x + SQUARE - EDGE, y + EDGE, EDGE, side)):
                    p.fillRect(edge, QColor(look.AMBER))
                continue
            colour = QColor(self.tints.get(mark.session, look.MUTED))
            p.fillRect(box, colour)
            p.fillRect(QRectF(box.x(), box.y(), SQUARE, 2), colour.lighter(130))
        for n in range(len(self.columns)):
            p.fillRect(QRectF(round(n * wide), ground, round(wide) - 4, 2), QColor(look.TRACK))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = look.font(8)
        p.setFont(font)
        p.setPen(QColor(look.MUTED))
        metrics, free = QFontMetricsF(font), 0.0
        for n, column in enumerate(self.columns):
            said = self.clock(column.start).split()[0]
            x = round(n * wide)
            if x >= free and x + metrics.horizontalAdvance(said) <= width:
                p.drawText(QPointF(x, ground + 4 + metrics.ascent()), said)
                free = x + max(metrics.horizontalAdvance(said) + 12, 3 * wide - 1)


class Commits(QWidget):
    """How many commits: a square each, and the number."""

    def __init__(self, count: int, tint: str) -> None:
        super().__init__()
        self.count, self.tint, self.said = count, tint, many(count, "commit")
        self.squares = count if count <= 12 else 0  # more are only counted
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        metrics = QFontMetricsF(look.font(8.5))
        self.setFixedSize(int(self.squares * 9 + 6 + metrics.horizontalAdvance(self.said)) + 2, int(metrics.height()) + 1)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        top = (self.height() - 7) // 2
        for k in range(self.squares):
            p.fillRect(k * 9, top, 7, 7, QColor(self.tint))
            p.fillRect(k * 9, top, 7, 2, QColor(self.tint).lighter(130))
        p.setFont(look.font(8.5))
        p.setPen(QColor(look.MUTED))
        p.drawText(self.rect(), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), self.said)
        p.end()


def tall(widget: QWidget, width: int) -> int:
    layout = widget.layout()
    return layout.totalHeightForWidth(width) if layout.hasHeightForWidth() else layout.totalSizeHint().height()


def still(words: str, font, colour: str, most: int) -> CutLabel:
    """Words that let the mouse through to their row."""
    label = CutLabel(font, colour, most)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
    label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    label.say(words)
    return label


def plain(words: str, font, colour: str) -> QLabel:
    label = QLabel(words)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setFont(font)
    label.setStyleSheet(f"color: {colour}; background: transparent;")
    label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    return label


class Row(QWidget):
    """One line of the summary: a click on it goes there."""

    opened = Signal(object)  # its Item
    answered = Signal(object, object, int)  # Item, Way, which button
    written = Signal(object, object, str)  # Item, Way, the words
    tab_wanted = Signal(object)

    def __init__(self, item: Item, face: Face, now: float, accent: str) -> None:
        super().__init__()
        self.item, self.face, self.accent, self.over = item, face, accent, False
        self.way: Way | None = None
        self.box: AnswerBox | None = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(PAD + INDENT, 7, PAD, 8)
        self.column.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(7)
        waits = item.what == awaysum.WAITS
        self.name = still(item.name, look.ui_font(10.5 if waits else 10, True), look.TEXT, 1)
        top.addWidget(self.name, 1)
        beside = item.team if item.team and item.team != item.name else "still working" if item.working else ""
        if beside:
            top.addWidget(plain(beside, look.ui_font(9), look.MUTED))
        if item.commits:
            top.addWidget(Commits(item.commits, face.tint))
        if waits:
            top.addWidget(plain(ago(item.at, now), look.font(8.5), look.MUTED))
        self.column.addLayout(top)
        colour = {awaysum.WAITS: look.TEXT, awaysum.STUCK: look.AMBER}.get(item.what, look.QUIET)
        self.words = still(item.words, look.ui_font(10 if waits else 9.5), colour, 6 if waits else 2)
        self.note = still("", look.ui_font(10), look.TEXT, 3)
        self.note.hide()
        self.column.addWidget(self.note)
        self.column.addWidget(self.words)
        self.under: QWidget | None = None
        self.setToolTip("" if waits else item.words if len(item.words) > 60 else "")
        self.setAccessibleName(f"{item.name}: {item.words}")

    def set_way(self, way: Way) -> None:
        """What can be done with it now: its buttons anew, only where something changed (a line being written stays)."""
        if way == self.way:
            return
        before, self.way = self.way, way
        if self.box is not None and before is not None and (way.kind, way.asked, way.over) == (WRITE, before.asked, ""):
            return
        if self.under is not None:
            self.under.hide()
            self.under.deleteLater()
        self.under = self.box = None
        self.note.say(way.note)
        if way.words:
            self.words.setFont(look.font(9) if way.code else look.ui_font(10))
            self.words.say(way.words, most=WHOLE if way.kind == PERMIT else 6)
            self.words.fit()
            self.setAccessibleName(f"{self.item.name}: {way.words}")
        self.under = under = QWidget()
        row = QHBoxLayout(under)
        row.setContentsMargins(0, 5, 0, 2)
        row.setSpacing(7)
        if way.over:
            row.addWidget(plain(way.over, look.ui_font(9.5), look.GREEN))
        elif way.kind == WRITE:
            self.box = AnswerBox(self.accent)
            self.box.sent.connect(lambda words: self.written.emit(self.item, self.way, words))
            row.addWidget(self.box, 1)
        elif way.kind in (OPTIONS, PERMIT):
            for n, option in enumerate(way.options):
                button = self.button(option, "active" if way.picked == n else "secondary")
                button.setEnabled(way.picked < 0)
                button.clicked.connect(lambda _=False, n=n: self.press(n))
                row.addWidget(button)
        elif way.kind == LOOK:
            button = self.button("Look")
            button.setToolTip("All of it, to allow or refuse")
            button.clicked.connect(lambda: self.answered.emit(self.item, self.way, 0))
            row.addWidget(button)
        if not way.over and way.tab:
            button = self.button("Its tab", "ghost")
            button.clicked.connect(lambda: self.tab_wanted.emit(self.item))
            row.addWidget(button)
        if way.kind != WRITE:
            row.addStretch(1)
        self.column.addWidget(under)
        under.setVisible(row.count() > 1 or way.kind == WRITE)

    def button(self, words: str, kind: str = "secondary") -> QPushButton:
        button = QPushButton(words.replace("&", "&&"))
        button.setFont(look.ui_font(9.5))
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # only the mouse answers
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setStyleSheet(look.button_qss(kind, self.accent, pad="3px 11px"))
        return button

    def seen_whole(self) -> bool:
        """Whether all of what it wants can be read now, none of it scrolled out."""
        return not self.words.is_cut and self.words.visibleRegion().boundingRect().height() >= self.words.height()

    def press(self, option: int) -> None:
        if self.way.kind == PERMIT and option == 0 and not self.seen_whole():
            self.window_card().bring(self)  # to be read first
            return
        self.answered.emit(self.item, self.way, option)

    def window_card(self) -> AwayCard:
        up = self.parentWidget()
        while not isinstance(up, AwayCard):
            up = up.parentWidget()
        return up

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.over:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(look.HOVER))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(PAD - 10, 0, 10 - PAD, 0), look.RADIUS_SMALL, look.RADIUS_SMALL)
        big = self.item.what == awaysum.WAITS
        draw_face(p, self.face, QPointF(PAD + 16, 27 if big else 25), 15 if big else 12, ring=False, badge=False)
        p.end()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self.over = True
        self.update()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self.over = False
        self.update()

    def mousePressEvent(self, event) -> None:
        event.accept()  # its release is wanted

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.opened.emit(self.item)


class Panel(QFrame):
    """The card itself, on the dimmed window."""

    def mousePressEvent(self, event) -> None:
        event.accept()  # beside its rows: nothing, and it stays open

    def mouseReleaseEvent(self, event) -> None:
        event.accept()


class AwayCard(QWidget):
    """window: it lies over all of it. faces: each item's; tints: each session's colour, for the strip."""

    closed = Signal()
    moved = Signal()  # its upper edge is somewhere else
    risen = Signal()
    opened = Signal(object)
    answered = Signal(object, object, int)
    written = Signal(object, object, str)
    tab_wanted = Signal(object)
    switched = Signal(bool)  # whether it is to open by itself

    def __init__(self, window: QWidget, told: Summary, faces: dict[Item, Face], tints: dict[str, str], accent: str, *,
                 strip: awaysum.Strip | None = None, moves: bool = True, bit: bool = True, by_itself: bool = True, now: float | None = None) -> None:
        super().__init__(window)
        self.setObjectName("away-cover")  # Bit does no tricks by itself while something named so is up (bitpet.FRONT)
        self.told, self.accent, self.moves, self.bit = told, accent, moves, bit
        self.share, self.going, self.since = 1.0, False, time.monotonic()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(TITLE)
        self.panel = Panel(self)
        self.panel.setObjectName(NAME)
        self.panel.setStyleSheet(look.card_qss(NAME, border=look.EDGE_STRONG))
        whole = QVBoxLayout(self.panel)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(0)
        self.head = QWidget()
        head = QVBoxLayout(self.head)
        head.setContentsMargins(PAD, 20, PAD, 10)
        head.setSpacing(3)
        head.addWidget(plain(TITLE, look.ui_font(15, True), look.TEXT))
        if said := under_title(told):
            head.addWidget(plain(said, look.ui_font(10), look.MUTED))
        self.strip = Strip(strip, tints) if strip is not None and any(column.marks for column in strip.columns) else None
        if self.strip is not None:
            head.addSpacing(10)
            head.addWidget(self.strip)
        whole.addWidget(self.head)
        self.list = QWidget()
        self.list.setObjectName("away-list")
        self.list.setStyleSheet("QWidget#away-list { background: transparent; }")
        lines = QVBoxLayout(self.list)
        lines.setContentsMargins(0, 0, 0, 6)
        lines.setSpacing(0)
        self.rows: list[Row] = []
        now = time.time() if now is None else now
        before = ""
        for item in told.items:
            if item.what != before:
                if before:
                    lines.addWidget(self.rule())
                heading = look.font(8.5, True)
                heading.setLetterSpacing(heading.SpacingType.AbsoluteSpacing, 1)
                label = plain(HEADS[item.what], heading, look.MUTED)
                label.setContentsMargins(PAD, 8, PAD, 3)
                lines.addWidget(label)
                before = item.what
            row = Row(item, faces[item], now, accent)
            row.opened.connect(self.opened)
            row.answered.connect(self.give)
            row.written.connect(self.written)
            row.tab_wanted.connect(self.tab_wanted)
            self.rows.append(row)
            lines.addWidget(row)
        if not told.items:
            empty = still(NOTHING if told.back else NOT_AWAY, look.ui_font(10), look.QUIET, 3)
            holder = QVBoxLayout()
            holder.setContentsMargins(PAD, 18, PAD, 4)  # not on the strip's hours
            holder.addWidget(empty)
            lines.addLayout(holder)
        lines.addStretch(1)
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; }")
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.setWidget(self.list)
        whole.addWidget(self.scroll, 1)
        self.foot = QWidget()
        foot = QHBoxLayout(self.foot)
        foot.setContentsMargins(PAD, 7, PAD - 6, 9)
        self.rule_said = plain("", look.ui_font(9), look.DIM)
        self.switch = QPushButton()
        self.switch.setFont(look.ui_font(9))
        self.switch.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.switch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.switch.setStyleSheet(f"QPushButton {{ background: transparent; border: none; color: {look.MUTED}; padding: 2px 6px; }}"
                                  f"QPushButton:hover {{ color: {look.TEXT}; }}")
        self.switch.clicked.connect(lambda: self.switched.emit(False))
        shut = QPushButton("Esc")
        shut.setFont(look.font(8.5))
        shut.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        shut.setCursor(Qt.CursorShape.PointingHandCursor)
        shut.setStyleSheet(self.switch.styleSheet())
        shut.setAccessibleName("Close")
        shut.clicked.connect(self.close_it)
        foot.addWidget(self.rule_said)
        foot.addWidget(self.switch)
        foot.addStretch(1)
        foot.addWidget(shut)
        whole.addWidget(self.foot)
        self.set_by_itself(by_itself)
        self.anim = QVariantAnimation(self)
        self.anim.valueChanged.connect(self.go_to)
        self.anim.finished.connect(self.there)
        self.hide()

    def rule(self) -> QWidget:
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(PAD, 8, PAD, 4)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {look.LINE}; border: none;")
        row.addWidget(line)
        return holder

    def set_by_itself(self, on: bool, failed: bool = False) -> None:
        self.rule_said.setText(NOT_SAVED if failed else BY_ITSELF if on else KEY_ONLY)
        self.switch.setText("Turn off")
        self.switch.setVisible(on)

    # --- where it is ------------------------------------------------------------------------------------------------

    def place(self) -> None:
        """Over all of the window; the card in its middle, as high as it needs or there is room for."""
        self.setGeometry(self.parentWidget().rect())
        for part in (self.head, self.list):
            part.layout().invalidate()  # measured anew: the fonts may have come since
        wide = min(WIDE, self.width() - 2 * EDGE)
        over = BIT_ROOM if self.bit and self.height() >= 480 else EDGE
        inside = wide - 2
        need = 2 + tall(self.head, inside) + tall(self.list, inside) + self.foot.sizeHint().height()
        self.head.setFixedHeight(tall(self.head, inside))  # only the rows give way
        self.foot.setFixedHeight(self.foot.sizeHint().height())
        high = min(need, self.height() - over - EDGE)
        y = max(over, (self.height() - high) // 2)
        self.at = QRect((self.width() - wide) // 2, y, wide, high)
        self.panel.setGeometry(self.at.translated(0, round((1 - self.share) * RISE)))
        self.moved.emit()

    def open_up(self) -> None:
        self.share = 0.0 if self.moves else 1.0
        self.place()
        self.show()
        self.place()  # its words have their fonts now
        self.raise_()
        self.setFocus()
        if self.moves:
            self.run(0.0, 1.0, RISES_MS)
        else:
            self.risen.emit()

    def run(self, start: float, end: float, ms: int) -> None:
        self.anim.stop()
        self.anim.setStartValue(start)
        self.anim.setEndValue(end)
        self.anim.setDuration(ms)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.start()

    def go_to(self, share: float) -> None:
        self.share = share
        self.panel.move(self.at.topLeft() + QPoint(0, round((1 - share) * RISE)))
        self.update()

    def there(self) -> None:
        if self.going:
            self.gone()
        else:
            self.risen.emit()

    def close_it(self) -> None:
        """It goes: a short way down, or at once."""
        if self.going:
            return
        self.going = True
        self.closed.emit()
        if self.moves and self.isVisible():
            self.panel.hide()
            self.run(self.share, 0.0, GOES_MS)
        else:
            self.gone()

    def gone(self) -> None:
        self.hide()
        self.deleteLater()

    def bring(self, row: Row) -> None:
        self.scroll.ensureWidgetVisible(row, 0, 12)

    def laid_again(self) -> None:
        """A row has other buttons now: as high as that needs, and what was in sight stays there."""
        bar = self.scroll.verticalScrollBar()
        stood = bar.value()
        self.list.layout().activate()
        self.place()
        bar.setValue(stood)

    def writing(self) -> bool:
        return any(row.box is not None and row.box.line.text().strip() for row in self.rows)

    # --- what is done with it -----------------------------------------------------------------------------------------

    def fresh(self) -> bool:
        """Only just there: a click now was meant for what was under it."""
        return time.monotonic() - self.since < CALM_MS / 1000

    def give(self, item: Item, way: Way, option: int) -> None:
        if not self.fresh():
            self.answered.emit(item, way, option)

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ShortcutOverride and not event.modifiers() & (
                Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            event.accept()  # the window's one-letter keys act on what is behind the card: not while it is open
            return True
        return super().event(event)

    def keyPressEvent(self, event) -> None:
        bar, key = self.scroll.verticalScrollBar(), event.key()
        if key == Qt.Key.Key_Escape and any(row.box is not None and row.box.has_keys() for row in self.rows):
            self.setFocus()  # out of the line; what is written stays
        elif key == Qt.Key.Key_Escape or event.text() == "y":
            self.close_it()
        elif key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            bar.setValue(bar.value() + (48 if key == Qt.Key.Key_Down else -48))
        elif key in (Qt.Key.Key_PageDown, Qt.Key.Key_PageUp, Qt.Key.Key_Space):
            bar.setValue(bar.value() + (-1 if key == Qt.Key.Key_PageUp else 1) * bar.pageStep())
        elif key in (Qt.Key.Key_Home, Qt.Key.Key_End):
            bar.setValue(bar.minimum() if key == Qt.Key.Key_Home else bar.maximum())
        event.accept()

    def mousePressEvent(self, event) -> None:
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if not self.fresh() and not self.writing():
            self.close_it()

    def wheelEvent(self, event) -> None:
        event.accept()  # not the space behind it

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(9, 9, 11, round(170 * max(0.0, min(1.0, self.share)))))
        p.end()
