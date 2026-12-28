"""The card that lets you read what a session wants to do before you allow it: the whole command, or the file's change, as
its hook was given it, never a summary. What does not show in letters (hidden characters, long gaps, line ends) is drawn as a
mark. 'Allow once' wakes when the end has been in sight, and only a press and release of the mouse on it allows: no key does.
The focus is on 'Refuse'. With words of yours the session gets them and goes on; without, its turn stops, as with No in its tab.

What you looked at is what is allowed: the card keeps its request and never fetches another."""

from __future__ import annotations

import time
import unicodedata
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QAbstractScrollArea, QHBoxLayout, QLineEdit, QPushButton, QSizePolicy, QWidget

from .. import asking
from ..asking import Permit
from ..permits import Line, written
from . import look, spacebubble
from .spacebubble import KEPT, LINGERS, LOOKS, OVER, BesideCard
from .spacecanvas import SCROLLBAR_CSS

NARROW, WIDE = 440, 640  # pixels
TALLEST = 380  # the text at the most: it scrolls
SIZE = 9.0  # points, the command's letters
PAD, GUTTER = 8.0, 14.0
BACK = 24  # so many letters a line may end short of its room, to break at a space
AS_IT_IS = "\u202d"  # before what is drawn: left to right, in the order in which it runs
INK = {"-": "#f0a8a4", "+": "#a8dcb0"}
UNDER = {"-": "#2a1618", "+": "#14241a"}
SIDES = {"-": look.RED, "+": look.GREEN}
MARK, MARK_UNDER = look.AMBER, "#2c2412"


@dataclass(frozen=True)
class Row:
    """One line as it is drawn: a long one takes several."""

    number: int  # of its line, 0 where it goes on from the row above
    side: str
    runs: tuple[tuple[str, bool], ...]  # (text, whether it is a mark)
    ends: str  # whose line end stands behind it (Line.ends), "" without one, or where its line goes on


class CommandText(QAbstractScrollArea):
    """All of it, wrapped to the width, so that nothing stands out of sight to the side. read: the end has been in sight."""

    read = Signal()

    def __init__(self, lines: tuple[Line, ...], wide: int, tallest: int) -> None:
        super().__init__()
        self.lines, self.seen, self.bare, self.ink = lines, False, False, look.TEXT
        self.letters = look.font(SIZE)
        self.metrics, self.small = QFontMetricsF(self.letters), QFontMetricsF(look.font(7.8))
        self.step = round(self.metrics.lineSpacing()) + 2
        self.several = len(lines) > 1
        self.sided = any(line.side for line in lines)
        digits = QFontMetricsF(look.font(7.8)).horizontalAdvance(str(len(lines))) if self.several and not self.sided else 0.0
        self.left = PAD + (GUTTER if self.sided else digits + 10 if digits else 0.0)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.rows = self.laid(wide - self.left - PAD - 24)
        self.setFixedWidth(wide)
        self.stand(tallest)
        self.verticalScrollBar().setSingleStep(self.step)
        self.verticalScrollBar().valueChanged.connect(self.moved)
        self.setStyleSheet(f"CommandText {{ background: transparent; border: none; }} {SCROLLBAR_CSS}")
        self.viewport().setAutoFillBackground(False)
        self.setAccessibleName("What it wants to do")
        self.setAccessibleDescription("\n".join(line.side + "".join(text for text, _ in line.runs) for line in lines))

    # --- its rows

    @property
    def pad(self) -> float:
        return 0.0 if self.bare else PAD

    def stand(self, tallest: float) -> None:
        """No taller than this: what is more is scrolled to."""
        tall = len(self.rows) * self.step + 2 * self.pad
        self.setFixedHeight(round(min(tall, tallest)))
        self.verticalScrollBar().setRange(0, max(0, round(tall - self.height())))
        self.verticalScrollBar().setPageStep(max(self.step, self.height() - 2 * self.step))

    def plate(self, words: str) -> float:
        return self.small.horizontalAdvance(words) + 8

    def laid(self, room: float) -> list[Row]:
        out: list[Row] = []
        for number, line in enumerate(self.lines, 1):
            row: list[tuple[str, bool]] = []
            used, first = 0.0, True

            def end(ends: str = "", number: int = number, side: str = line.side) -> None:
                nonlocal row, used, first
                out.append(Row(number if first else 0, side, tuple(row), ends))
                row, used, first = [], 0.0, False

            for text, mark in line.runs:
                if mark:
                    if used and used + self.plate(text) + 2 > room:
                        end()
                    row.append((text, True))
                    used += self.plate(text) + 2
                    continue
                while text:
                    fits = self.fits(text, room - used)
                    if fits < len(text):
                        at = text.rfind(" ", max(0, fits - BACK), fits) + 1
                        fits = at or fits
                    if not fits and not used:
                        fits = 1  # wider than the room by itself
                    if fits:
                        row.append((text[:fits], False))
                        used += self.metrics.horizontalAdvance(AS_IT_IS + text[:fits])
                        text = text[fits:]
                    if text:
                        end()
            end(line.ends)
        return out

    def fits(self, text: str, room: float) -> int:
        """How many of its letters stand in the room; what belongs to a letter is not cut from it."""
        low, high = 0, min(len(text), int(room / max(1.0, self.metrics.horizontalAdvance("i"))) * 4 + 4) if room > 0 else 0
        while low < high:
            mid = (low + high + 1) // 2
            if self.metrics.horizontalAdvance(AS_IT_IS + text[:mid]) <= room:
                low = mid
            else:
                high = mid - 1
        while 0 < low < len(text) and unicodedata.combining(text[low]):
            low -= 1
        return low

    # --- how far it was read

    def under(self) -> int:
        """How many rows are still under what is in sight."""
        bottom = self.verticalScrollBar().value() + self.height() - self.pad
        return max(0, len(self.rows) - int((bottom + 1) // self.step))

    def look_down(self) -> None:
        """In sight now: the end too, perhaps."""
        if not self.seen and self.isVisible() and self.verticalScrollBar().value() >= self.verticalScrollBar().maximum() - 1:
            self.seen = True
            self.read.emit()

    def moved(self) -> None:
        self.viewport().update()
        self.look_down()

    # --- drawn

    def paintEvent(self, event) -> None:
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        whole = QRectF(self.viewport().rect())
        if not self.bare:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#101014"))
            p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), look.RADIUS_SMALL, look.RADIUS_SMALL)
        top = self.pad - self.verticalScrollBar().value()
        for k in range(max(0, int(-top // self.step)), len(self.rows)):
            y = top + k * self.step
            if y > whole.bottom():
                break
            self.draw_row(p, self.rows[k], QRectF(0, y, whole.width(), self.step))
        p.end()

    def draw_row(self, p: QPainter, row: Row, box: QRectF) -> None:
        if row.side in UNDER:
            p.fillRect(box, QColor(UNDER[row.side]))
        base = box.center().y() + (self.metrics.ascent() - self.metrics.descent()) / 2
        if row.number and (self.sided or self.several):
            p.setFont(self.letters if self.sided else look.font(7.8))
            p.setPen(QColor(SIDES.get(row.side, look.DIM)))
            words = row.side if self.sided else str(row.number)
            p.drawText(QRectF(0, box.top(), self.left - (6 if self.sided else 8), box.height()), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, words)
        x = self.left
        for text, mark in row.runs:
            if mark:
                plate = QRectF(x + 1, box.top() + 1.5, self.plate(text), box.height() - 3)
                p.setPen(QPen(QColor(MARK), 1.0))
                p.setBrush(QColor(MARK_UNDER))
                p.drawRoundedRect(plate, 2, 2)
                p.setFont(look.font(7.8))
                p.drawText(plate, Qt.AlignmentFlag.AlignCenter, text)
                x += plate.width() + 2
                continue
            p.setFont(self.letters)
            p.setPen(QColor(INK.get(row.side, self.ink if row.side != " " else look.MUTED)))
            p.drawText(QPointF(x, base), AS_IT_IS + text)
            x += self.metrics.horizontalAdvance(AS_IT_IS + text)
        if row.ends:  # what comes behind it is a line of its own; red or green, where only the old or the new text has it
            y = box.center().y() + 1
            p.setPen(QPen(QColor(SIDES.get(row.ends, look.DIM)), 1.1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolyline(QPolygonF([QPointF(x + 13, y - 4), QPointF(x + 13, y), QPointF(x + 5, y)]))
            p.drawPolyline(QPolygonF([QPointF(x + 8, y - 3), QPointF(x + 5, y), QPointF(x + 8, y + 3)]))


class Words(CommandText):
    """What stands round it (where, and what the session says of it), whole and with its marks too, on no ground. More than
    a few rows are scrolled."""

    MOST = 4

    def __init__(self, runs: tuple, wide: int, letters: QFont) -> None:
        super().__init__((Line("", runs),), wide, 9999)
        self.letters, self.metrics = letters, QFontMetricsF(letters)
        self.bare, self.ink, self.left = True, look.MUTED, 0.0
        self.step = round(self.metrics.lineSpacing()) + 1
        self.rows = self.laid(wide - 14)
        self.stand(self.MOST * self.step)
        self.setAccessibleName("")


class AllowButton(QPushButton):
    """Only the mouse presses it."""

    def keyPressEvent(self, event) -> None:
        event.ignore()


class PermitCard(BesideCard):
    """The open request. show_for() with what is asked (asking.Permit), and that written out; it lets go by itself."""

    settled = Signal(str, str, bool, str)  # the session has it: its team, itself, whether you allowed it, your words
    tab_asked = Signal(str, str)  # to its tab: team, session
    failed = Signal(str, str)  # the session did not take it (told while the card is closed): team, session
    opened = Signal(str)  # its session

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__("canvas-permit-card", accent, parent)
        self.permit: Permit | None = None
        self.written = None  # it, as it is to be read (permits)
        self.state, self.said, self.words, self.chose = "waiting", "", "", ""
        self.drafts: dict[str, str] = {}  # by token: your words, where you closed it half way
        self.read: set[str] = set()  # the tokens whose end has been in sight
        self.pressed = ""  # the token 'Allow once' went down on
        self.text: CommandText | None = None
        self.where: Words | None = None
        self.box: QLineEdit | None = None
        self.looks = QTimer(self)
        self.looks.setInterval(LOOKS)
        self.looks.timeout.connect(self.look_again)
        self.leaves = QTimer(self)
        self.leaves.setSingleShot(True)
        self.leaves.timeout.connect(self.leave)
        self.opening.finished.connect(self.look_down)

    # --- opening and closing

    def show_for(self, permit: Permit, team: str, session: str, who: str, colour: str, anchor: QRect, bounds: QRect,
                 *, lively: bool = True) -> None:
        again = self.permit is not None and self.permit.token == permit.token and self.isVisible()
        self.anchor, self.bounds = anchor, bounds
        if again:
            self.fit_anew()
            return
        self.permit, self.team, self.session, self.who, self.colour = permit, team, session, who, colour
        self.written = written(permit)
        self.words = self.drafts.pop(permit.token, "")
        self.state, self.said, self.chose, self.pressed, self.tallest = "waiting", "", "", "", 0
        self.leaves.stop()
        self.opening.stop()
        self.build()
        self.looks.start()
        self.opened.emit(session)
        self.come(lively)
        self.no.setFocus()
        self.look_down()

    def lay_anew(self) -> None:
        """The same request, with your words, what was read of it and where you were."""
        texts = [text for text in (self.text, self.where) if text is not None]
        were = [(text.verticalScrollBar().value(), text.verticalScrollBar().maximum(), text.seen) for text in texts]
        self.pressed, self.tallest = "", 0
        self.build()
        for text, (value, end, seen) in zip([text for text in (self.text, self.where) if text is not None], were, strict=True):
            text.seen = seen
            bar = text.verticalScrollBar()
            bar.setValue(bar.maximum() if value >= end > 0 else value * bar.maximum() // max(1, end))  # one that stood there whole: its beginning
        self.look_down()
        self.refresh()

    def leave(self) -> None:
        """Closed, nothing answered: your words are kept while the request stands."""
        if not self.isVisible():
            return
        if self.words.strip() and self.state == "waiting":
            self.drafts = {**dict(list(self.drafts.items())[-KEPT:]), self.permit.token: self.words}
        if self.state != "sent":
            self.looks.stop()
        self.opening.stop()
        self.hide()
        self.closed.emit()

    def keys_at(self) -> QWidget:
        return self.no

    def look_down(self) -> None:
        if self.opening.state() != self.opening.State.Running:
            for text in (self.text, self.where):
                if text is not None:
                    text.look_down()

    def place(self, _share: object = None) -> None:
        """As it stands elsewhere, what was under the pointer is not any more: deaf for a moment again."""
        before = self.pos()
        super().place(_share)
        if self.pos() != before:
            self.since = time.monotonic()

    # --- what is in it

    def build(self) -> None:
        over, it = self.state in OVER, self.written
        most = min(WIDE, max(300, self.bounds.width() - 24))
        inner = most - 24
        text = CommandText(it.lines, inner, max(90, min(TALLEST, self.bounds.height() - 230)))
        if len(text.rows) == len(it.lines) and (widest := max(self.row_wide(text, row) for row in text.rows)) < inner:
            inner = round(max(min(NARROW, most) - 24, widest))  # no wider than it has to be
            text = CommandText(it.lines, inner, max(90, min(TALLEST, self.bounds.height() - 230)))
        col = self.new_body()
        self.text = text
        head = QHBoxLayout()
        head.setSpacing(7)
        head.addWidget(self.label("!", 10.5, look.RED, bold=True))
        head.addWidget(self.label(self.who, 8.6, self.colour, bold=True))
        head.addWidget(self.label(f"wants to {it.verb}", 9.2, look.TEXT))
        head.addStretch(1)
        shut = self.button("×", "Close; it goes on waiting (Esc)", self.leave, "ghost")
        shut.setFixedSize(24, 22)
        shut.setStyleSheet(look.button_qss("ghost", self.accent, pad="0px"))
        head.addWidget(shut)
        col.addLayout(head)
        self.where = Words(it.where, inner, look.font(8.2)) if it.where else None
        if self.where is not None:
            self.where.read.connect(self.whole_read)
            col.addWidget(self.where)
        col.addWidget(text)
        for told in it.also:
            col.addWidget(self.label(told, 8.6, look.AMBER, wrap=inner))
        marks = [run for runs in (it.where, *(line.runs for line in it.lines)) for run, mark in runs if mark]
        if marks:
            many = "A mark" if len(marks) == 1 else f"{len(marks)} marks"
            col.addWidget(self.label(f"{many} in it: something that does not show by itself, or looks like something else.", 8.4, look.AMBER, wrap=inner))
        if it.note:
            col.addWidget(Words((("It says: ", False), *it.note), inner, look.ui_font(8.6)))
        self.box = QLineEdit(self.words)
        self.box.setPlaceholderText("Or refuse with words: it gets them and goes on…")
        self.box.setFont(look.ui_font(9.0))
        self.box.setFixedHeight(28)
        self.box.setReadOnly(self.state != "waiting")
        self.box.setStyleSheet(f"QLineEdit {{ background: #101014; color: {look.TEXT}; border: 1px solid {look.LINE};"
                               f" border-radius: {look.RADIUS_SMALL}px; padding: 0px 8px; }} QLineEdit:focus {{ border-color: {look.MUTED}; }}")
        self.box.textEdited.connect(self.typed)
        self.box.installEventFilter(self)
        if not over or self.words:
            col.addWidget(self.box)
        foot = QHBoxLayout()
        foot.setSpacing(6)
        self.line = self.label("", 8.4, look.MUTED)
        self.line.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        foot.addWidget(self.line, 1)
        self.tab = self.button("Go to tab", "Answer it in its own tab", self.to_tab)
        self.no = self.button("Refuse", "", self.refuse)
        self.no.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.no.setStyleSheet(look.button_qss("secondary", self.accent, pad="4px 11px") + f"QPushButton:focus {{ border-color: {look.TEXT}; }}")
        self.no.installEventFilter(self)
        self.yes = AllowButton("Allow once")
        self.yes.setCursor(Qt.CursorShape.PointingHandCursor)
        self.yes.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.yes.setFont(look.ui_font(8.6))
        self.yes.setStyleSheet(look.button_qss("secondary", self.accent, pad="4px 11px"))
        self.yes.pressed.connect(self.press)
        self.yes.clicked.connect(self.allow)
        for one in (self.tab, self.no, self.yes):
            if not over or (one is self.tab and self.state == "failed"):
                foot.addWidget(one)
            else:
                one.setParent(self.body)
                one.hide()
        col.addLayout(foot)
        text.read.connect(self.whole_read)
        text.verticalScrollBar().valueChanged.connect(self.refresh)
        self.body.setFixedWidth(inner + 24)
        if (more := self.body.sizeHint().height() - self.bounds.height()) > 0:  # little room: the command gives way
            text.stand(max(3 * text.step + 2 * PAD, text.height() - more))
        self.body.show()
        self.refresh()

    @staticmethod
    def row_wide(text: CommandText, row: Row) -> float:
        """With room for its scroll bar and the mark of its end."""
        return text.left + PAD + 24 + sum(text.plate(run) + 2 if mark else text.metrics.horizontalAdvance(AS_IT_IS + run) for run, mark in row.runs)

    def whole_read(self) -> None:
        """The end of the command has been in sight, and of the file's name."""
        if self.text.seen and (self.where is None or self.where.seen):
            self.read.add(self.permit.token)
        self.refresh()

    def refresh(self, _value: int = 0) -> None:
        """What can be pressed now, and the line at the foot."""
        waits, own, read = self.state == "waiting", bool(self.words.strip()), self.permit.token in self.read
        below, hint = self.text.under(), ""
        if waits and not read and not self.text.seen and below:
            hint = f"{below} more line{'s' * (below != 1)} below: read {'them' if below != 1 else 'it'} first"
        elif waits and not read and self.where is not None and not self.where.seen and self.where.under():
            hint = "The name above goes on: read it first"
        self.line.setText(self.said or OVER.get(self.state) or ("Sending…" if self.state == "sent" else hint))
        self.line.setToolTip(look.tip(self.line.text()))
        self.yes.setEnabled(waits and read and not own)
        self.yes.setToolTip("You wrote what it should do instead: refuse with it, or empty the box" if own
                            else "This one time, as it stands here" if read else "Read it to the end first")
        self.no.setEnabled(waits)
        self.no.setText("Refuse with this" if own else "Refuse")
        self.no.setToolTip("It gets your words and goes on" if own else "No: its turn stops, as with No in its tab")
        self.body.layout().activate()
        self.place()

    # --- your answer

    def ready(self) -> bool:
        return self.state == "waiting" and time.monotonic() - self.since >= spacebubble.DEAF

    def typed(self, words: str) -> None:
        self.words, self.said = words, ""
        self.refresh()

    def press(self) -> None:
        self.pressed = self.permit.token if self.ready() else ""

    def allow(self) -> None:
        """Pressed and let go on the same button of the same request, its end having been in sight."""
        pressed, self.pressed = self.pressed, ""
        if pressed == self.permit.token and self.ready() and pressed in self.read and not self.words.strip():
            self.chose = "allow"
            self.sent(asking.allow(self.permit))

    def refuse(self) -> None:
        if self.ready():
            self.chose = "refuse"
            self.sent(asking.refuse(self.permit, self.words.strip()))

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

    def look_again(self) -> None:
        """Whether it still waits, and whether the session has your answer."""
        if self.permit is None or self.state in OVER:
            self.looks.stop()
            return
        now = asking.state(self.permit)
        if now == self.state:
            return
        self.state = now
        if now == "taken":
            self.looks.stop()
            told = self.team, self.session, self.chose == "allow", self.words.strip()
            self.leave()
            self.settled.emit(*told)
        elif now in OVER:
            self.looks.stop()
            if not self.isVisible():
                if now == "failed":
                    self.failed.emit(self.team, self.session)
                return
            self.build()
            if now != "failed" and not self.words.strip():
                self.leaves.start(LINGERS)
        elif self.isVisible():
            self.refresh()

    def to_tab(self) -> None:
        team, session = self.team, self.session
        self.leave()
        self.tab_asked.emit(team, session)

    # --- keys: Esc closes it, Enter refuses, the arrows and pages read on; none allows

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.ShortcutOverride and self.mine(event):
            event.accept()  # the window has keys of its own
            return True
        if event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Escape:
                self.leave()
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if not event.isAutoRepeat() and (watched is self.no or self.words.strip()):
                    self.refuse()
                return True
            if watched is self.no and self.read_on(key):
                return True
        return super().eventFilter(watched, event)

    @staticmethod
    def mine(event) -> bool:
        return not event.modifiers() & ~(Qt.KeyboardModifier.KeypadModifier | Qt.KeyboardModifier.ShiftModifier) and event.key() != Qt.Key.Key_Tab

    def read_on(self, key: int) -> bool:
        bar = self.text.verticalScrollBar()
        steps = {Qt.Key.Key_Down: bar.singleStep(), Qt.Key.Key_Up: -bar.singleStep(), Qt.Key.Key_PageDown: bar.pageStep(),
                 Qt.Key.Key_PageUp: -bar.pageStep(), Qt.Key.Key_End: bar.maximum(), Qt.Key.Key_Home: -bar.maximum()}
        if key not in steps:
            return False
        bar.setValue(bar.value() + steps[key])
        return True

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ShortcutOverride and self.mine(event):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.leave()
        elif not self.read_on(event.key()):
            event.accept()  # nothing of it goes on to the window
