"""The inbox in the window, all of it that does not depend on where it stands: a note's row, the note opened with its
answer box, the list of them, and what you do with them (over inbox.py).

A note's words are plain text: nothing in them is run, opened or fetched. Nothing here sends an answer: Notes.answered
says one is wanted, and whoever sends it says sent() or refused() back; till then the words stay in the box."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QTextLayout, QTextOption
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import asks, inbox
from ..inbox import NEEDS, Note
from . import look
from .inboxteams import (
    ASKED,
    ASKING,
    DECIDING,
    FACE,
    GOING,
    INDENT,
    NAME,
    OPEN,
    SMALL,
    SQUARE,
    TOLD,
    WORDS,
    Bundle,
    Crew,
    TeamRow,
)
from .panelparts import Act, Face, Painted, draw_face, lines_of, write

SAYS = {NEEDS: "needs something", inbox.TELLS: "tells you"}
INK = {NEEDS: look.RED, inbox.TELLS: look.BLUE}
DEALT_WITH = "Dealt with meanwhile, in its tab or in another window."
INSET = 12  # how far in the notes of an unfolded team stand
TEAM = "team:"  # how the id of a team's row begins: no note's has a colon


@dataclass(frozen=True)
class Slip:
    """A note as the window shows it: with whose it is today."""

    note: Note
    face: Face
    who: str
    why_not: str = ""  # why it cannot be answered from here
    account: str = ""  # which of your accounts its session is under, where there are several
    tab: str = "Its tab"  # the button that goes to its session; "": there is none any more
    crew: str = ""  # with whose others it stands in one row (Crew.key); "": it only tells, or is put away


def owner(note: Note) -> str:
    """Whose it is: its session, or the member it named itself."""
    return note.session_id or f"{note.team}/{note.who}"


def there(notes: Iterable[Note]) -> list[Note]:
    return [note for note in notes if not note.away]


def unread(notes: Iterable[Note]) -> int:
    return sum(not note.read for note in there(notes))


def calling(notes: Iterable[Note]) -> set[str]:
    """The sessions that need something of you in a note you have not read: for the counts, which are of sessions, so
    one that is up next already is not counted twice."""
    return {owner(note) for note in notes if note.waits and not note.read}


def grouped(slips: Iterable[Slip]) -> dict[str, list[Slip]]:
    """Those that stand in one row, by crew: two or more, or asked for already."""
    crews: dict[str, list[Slip]] = {}
    for slip in slips:
        if slip.crew:
            crews.setdefault(slip.crew, []).append(slip)
    return {key: own for key, own in crews.items() if len(own) > 1 or own[0].note.asked}


def bundle_of(crew: Crew, slips: list[Slip], now: float) -> Bundle:
    """A crew's row: what still waits for you of these (newest first), else what was asked for."""
    waits = [slip.note for slip in slips if slip.note.waits]
    notes = waits or [slip.note for slip in slips]
    state = (GOING if crew.going else DECIDING if crew.left else OPEN if waits else ASKING if crew.asking
             else TOLD if notes[0].press.endswith(" decide") else ASKED)
    return Bundle(crew.key, crew.name, crew.face, len(notes), ago(min(note.at for note in notes), now), notes[0].words,
                  not all(asks.yours_alone(note.words) for note in notes), any(not note.read for note in notes), state, crew.left,
                  bool(waits) and crew.rest >= {note.id for note in waits}, crew.why_not, crew.opens)


def rows_waiting(slips: Iterable[Slip], crews: Mapping[str, Crew]) -> int:
    """How many rows want something of you: a team's is one, however many notes it holds."""
    slips = list(slips)
    rows = grouped(slips)
    return (sum(slip.note.waits and slip.crew not in rows for slip in slips)
            + sum(any(slip.note.waits for slip in own) or key in crews and crews[key].asking for key, own in rows.items()))


def ago(at: float, now: float) -> str:
    seconds = max(0.0, now - at)
    return next((f"{int(seconds // size)}{unit}" for size, unit in ((86_400, "d"), (3_600, "h"), (60, "m")) if seconds >= size), "now")


def where_from(slip: Slip, now: float) -> str:
    """Under an opened note: its team, its account, how it came, when; how many came before it in the same hour."""
    note, when = slip.note, ago(slip.note.at, now)
    came = "left while it works" if note.left else "read from its last reply"
    return " · ".join(part for part in (note.team, slip.account, came, "just now" if when == "now" else f"{when} ago",
                                        f"and {note.more} more this hour" if note.more else "") if part)


# --- What you do with them ---------------------------------------------------------------------------------


class Inbox(QObject):
    """The notes as they are now, and what you do with them. look_again() at each reading of the sessions."""

    changed = Signal()
    came = Signal(list)  # the notes among them that are new, or have newer words, since the first look
    failed = Signal(str)  # what could not be kept, for the line that says such things

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.notes: list[Note] = []
        self.known: dict[str, int] | None = None  # a note's id -> how many it stood for when it was last seen

    def look_again(self) -> bool:
        """Whether they are others than before."""
        notes = inbox.notes()
        before, self.known = self.known, {note.id: note.more for note in notes}
        if notes == self.notes and before is not None:
            return False
        self.notes = notes
        self.changed.emit()
        if before is not None:
            new = [note for note in there(notes) if not note.read and before.get(note.id, -1) < note.more]
            if new:
                self.came.emit(new)
        return True

    def _do(self, act: Callable[[Iterable[str]], bool], ids: Iterable[str], what: str) -> bool:
        done = act(list(ids))
        self.look_again()
        if not done:
            self.failed.emit(f"The note could not be {what}: tabmancer's folder cannot be written to just now.")
        return done

    def read(self, *ids: str) -> bool:
        fresh = {note.id for note in self.notes if not note.read}
        return self._do(inbox.mark_read, wanted, "marked as read") if (wanted := [i for i in ids if i in fresh]) else True

    def put_away(self, *ids: str) -> bool:
        return self._do(inbox.put_away, ids, "put away")

    def asked(self, press: inbox.Press) -> None:
        """It went out, and its notes are marked: they wait for its session now."""
        self.look_again()
        if any(note.waits and note.mark in press.numbers for note in self.notes):
            self.failed.emit("It was sent, but the notes could not be marked: tabmancer's folder cannot be written to just now.")

    def bring_back(self, *ids: str) -> bool:
        return self._do(inbox.bring_back, ids, "brought back")


class Order:
    """In what order notes stand: the newest first, but nothing moves while it is held (the pointer on them, or words
    being typed to one): those that came since wait, and are counted."""

    def __init__(self) -> None:
        self.ids: list[str] = []
        self.waiting = 0

    def take(self, notes: list, held: bool) -> list:
        by_id = {note.id: note for note in notes}
        if held and self.ids:
            out = [by_id[one] for one in self.ids if one in by_id]
            self.waiting = len(notes) - len(out)
        else:
            out, self.waiting = list(notes), 0
        self.ids = [note.id for note in out]
        return out


# --- A note's row ------------------------------------------------------------------------------------------


class NoteRow(Painted):
    """A note in the list: whose it is, whether it needs something or tells you something, how long ago, and the first
    two lines of it. low: all of that in one line. A square at the end: not read yet."""

    opened = Signal(str)
    seen = Signal(str)  # the pointer has been over one that only tells: that is reading it
    LOW, TOP, LINES = 25, 7, 2

    def __init__(self) -> None:
        super().__init__()
        self.slip: Slip | None = None
        self.low, self.when, self.over = False, "", False
        self.inset = 0
        self.lines: tuple[str, dict[int, list[str]]] = "", {}  # of these words, by width: asked for over and over
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def set(self, slip: Slip, low: bool, now: float, inset: int = 0) -> None:
        self.slip, self.low, self.when, self.inset = slip, low, ago(slip.note.at, now), inset
        if self.told((slip, low, self.when, inset)):
            fresh = "" if slip.note.read else ", not read"
            self.setAccessibleName(f"{slip.who} {SAYS[slip.note.kind]}, {self.when}{fresh}: {slip.note.words}")

    def tall(self, width: int) -> float:
        if self.low or self.slip is None:
            return self.LOW
        return self.TOP + 18 + len(self.lines_at(width - self.inset)) * QFontMetricsF(look.ui_font(WORDS)).lineSpacing() + 8

    def lines_at(self, width: int) -> list[str]:
        words = self.slip.note.words
        if self.lines[0] != words or len(self.lines[1]) > 12:  # a window being drawn wider goes through many
            self.lines = words, {}
        known = self.lines[1]
        if width not in known:
            known[width] = lines_of(words, look.ui_font(WORDS), width - INDENT - 8, self.LINES)[0]
        return known[width]

    def tip_at(self, at: QPointF) -> str:
        return self.slip.note.words if self.slip is not None else ""

    def draw(self, p: QPainter, width: int) -> None:
        if self.slip is None:
            return
        note, tall = self.slip.note, self.tall(width)
        p.translate(self.inset, 0)
        width -= self.inset
        if self.over:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(look.HOVER))
            p.drawRoundedRect(QRectF(0, 0, width, tall), look.RADIUS_SMALL, look.RADIUS_SMALL)
        name_ink, ink = (look.MUTED, look.MUTED) if note.read else (look.TEXT, look.TEXT)
        if note.kind == NEEDS:  # an edge of its own, not the colour of a word alone
            p.fillRect(QRectF(0, 3, 3, tall - 6), QColor(look.RED))
        end, small = width - 8 - SQUARE, look.font(8.0)
        metrics = QFontMetricsF(small)
        middle = tall / 2 if self.low else self.TOP + 9
        if not note.read:
            p.fillRect(QRectF(end, round(middle - SQUARE / 2), SQUARE, SQUARE), QColor(INK[note.kind]))
        when = metrics.horizontalAdvance(self.when)
        write(p, self.when, small, look.DIM, end - 6 - when, middle - metrics.height() / 2, when)
        room = end - 6 - when - 8
        if self.low:
            draw_face(p, self.slip.face, QPointF(17, middle), 8.5, ring=False, badge=False)
            x = write(p, self.slip.who, look.ui_font(WORDS, True), name_ink, 32, 4, min(150.0, room - 32))
            write(p, " ".join(note.words.split()), look.ui_font(WORDS), ink if note.read else look.TEXT, x + 8, 4, room - x - 8)
            return
        draw_face(p, self.slip.face, QPointF(20, 21), FACE, ring=False, badge=False)
        write(p, self.slip.who, look.ui_font(NAME, True), name_ink, INDENT, self.TOP, max(60.0, room - INDENT))
        font = look.ui_font(WORDS)
        for k, words in enumerate(self.lines_at(width)):
            write(p, words, font, ink, INDENT, self.TOP + 18 + k * QFontMetricsF(font).lineSpacing(), width - INDENT - 8)

    def _hover(self, over: bool) -> None:
        if over != self.over:
            self.over = over
            self.update()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hover(True)
        if self.slip is not None and self.slip.note.kind != NEEDS and not self.slip.note.read:
            self.seen.emit(self.slip.note.id)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover(False)

    def mouseReleaseEvent(self, event) -> None:
        if self.slip is not None and event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.opened.emit(self.slip.note.id)


class Section(QWidget):
    """A part of the inbox: what needs you, or what is only to know, with a button to clear that."""

    cleared = Signal()

    def __init__(self, title: str, ink: str, button: str = "") -> None:
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 6, 2, 3)
        row.setSpacing(6)
        self.title = QLabel(title)
        self.title.setFont(look.font(8.0, bold=True))
        self.title.setStyleSheet(f"color: {ink}; letter-spacing: 0.7px; background: transparent;")
        row.addWidget(self.title)
        row.addStretch(1)
        if button:
            clear = Act(button, slim=True, quiet=True)
            clear.clicked.connect(self.cleared)
            row.addWidget(clear)
        self.setFixedHeight(28)


# --- A note opened -----------------------------------------------------------------------------------------


class Said(QPlainTextEdit):
    """A note's words, all of them and nothing but text: to be read and copied. Long ones scroll at `most` pixels."""

    def __init__(self) -> None:
        super().__init__()
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFont(look.ui_font(NAME))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the keys are the window's
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(0)
        self.setStyleSheet(
            f"QPlainTextEdit {{ background: transparent; color: {look.TEXT}; border: none; }}"
            "QScrollBar:vertical { background: transparent; width: 5px; margin: 0; }"
            f"QScrollBar::handle:vertical {{ background: {look.BAR_MUTED}; border-radius: 2px; min-height: 24px; }}"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }")
        self.most, self.fitted = 190, 0
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def say(self, words: str) -> None:
        if words != self.toPlainText():
            self.setPlainText(words)
            self.fit()

    def tall_at(self, width: int) -> int:
        """How high it will be at a width it does not have yet."""
        lines = 0
        for words in self.toPlainText().split("\n"):
            laid = QTextLayout(words, self.font())
            option = QTextOption()
            option.setWrapMode(self.wordWrapMode())
            laid.setTextOption(option)
            laid.beginLayout()
            while (line := laid.createLine()).isValid():
                line.setLineWidth(max(1, width))
                lines += 1
            laid.endLayout()
        return min(self.most, lines * self.fontMetrics().lineSpacing() + 2)

    def fit(self) -> None:
        """As high as its lines are, `most` at most. Its scroll bar comes by our word alone: one that Qt brings as the
        height changes leaves the lines as wide as before, their ends under it (measured)."""
        off, on = Qt.ScrollBarPolicy.ScrollBarAlwaysOff, Qt.ScrollBarPolicy.ScrollBarAlwaysOn
        self.setVerticalScrollBarPolicy(off)
        need = int(self.document().size().height()) * self.fontMetrics().lineSpacing() + 2  # a plain text's height is in lines
        if need > self.most:
            self.setVerticalScrollBarPolicy(on)
        for wrap in (QPlainTextEdit.LineWrapMode.NoWrap, QPlainTextEdit.LineWrapMode.WidgetWidth):
            self.setLineWrapMode(wrap)  # lays its lines anew: it does not do so for a width it got inside a resize
        self.setFixedHeight(min(self.most, need))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.width() != self.fitted:  # its own, not the viewport's, which the scroll bar changes
            self.fitted = self.width()
            self.fit()


class AnswerBox(QFrame):
    """One line to write to a note's session, and Send."""

    sent = Signal(str)
    written = Signal(str)
    left = Signal()  # the keys have gone elsewhere in the window

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.setObjectName("note-answer")
        self.setStyleSheet(f"QFrame#note-answer {{ background: {look.GROUND}; border: 1px solid {look.LIFTED};"
                           f" border-radius: {look.RADIUS_SMALL}px; }}")
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 3, 3, 3)
        row.setSpacing(5)
        self.line = QLineEdit()
        self.line.setFont(look.ui_font(WORDS))
        self._ink(look.TEXT)
        self.button = QPushButton("Send")
        self.button.setFont(look.ui_font(8.6))
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.accent, self.lit, self.going, self.off = accent, None, False, False
        row.addWidget(self.line, 1)
        row.addWidget(self.button)
        self.line.textChanged.connect(self._typed)
        self.line.returnPressed.connect(self.send)
        self.button.clicked.connect(self.send)
        self.line.installEventFilter(self)
        self._light()

    def _typed(self, words: str) -> None:
        self._light()
        self.written.emit(words)

    def _light(self) -> None:
        """Send is lit once there are words."""
        lit = bool(self.line.text().strip()) and not (self.going or self.off)
        if lit != self.lit:
            self.lit = lit
            quiet = "" if lit else f"QPushButton {{ color: {look.MUTED}; }}"
            self.button.setStyleSheet(look.button_qss("primary" if lit else "secondary", self.accent, pad="3px 10px") + quiet)

    def set_going(self, going: bool) -> None:
        """Its words are on their way: not a second time."""
        self.going = going
        self.line.setReadOnly(going)
        self.button.setEnabled(not (going or self.off))
        self.button.setText("Sending…" if going else "Send")
        self._light()

    def _ink(self, colour: str) -> None:
        self.line.setStyleSheet(f"QLineEdit {{ background: transparent; color: {colour}; border: none; padding: 2px; }}")

    def set_off(self, off: bool) -> None:
        """It cannot go out just now: the words stay there and can be written on, and nothing sends them."""
        if off != self.off:
            self.off = off
            self._ink(look.MUTED if off else look.TEXT)
            self.set_going(self.going)

    def has_keys(self) -> bool:
        """Whether what is typed goes here, once the window is in front."""
        return self.window().focusWidget() is self.line

    def send(self) -> None:
        words = self.line.text().strip()
        if words and not (self.going or self.off) and self.isVisible():
            self.set_going(True)
            self.sent.emit(words)

    def eventFilter(self, watched, event) -> bool:
        if watched is self.line and event.type() == QEvent.Type.ShortcutOverride and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()  # Enter is this line's, not the window's that opens the picked session
            return True
        if watched is self.line and event.type() == QEvent.Type.FocusOut and event.reason() not in (
                Qt.FocusReason.ActiveWindowFocusReason, Qt.FocusReason.PopupFocusReason):
            self.left.emit()
        return super().eventFilter(watched, event)


class NoteHead(Painted):
    """An opened note's first line: a click on it folds the note again."""

    folded = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.slip: Slip | None = None
        self.when = ""
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set(self, slip: Slip, now: float) -> None:
        self.slip, self.when = slip, ago(slip.note.at, now)
        self.told((slip.who, slip.note.kind, self.when))

    def tall(self, width: int) -> float:
        return 20

    def draw(self, p: QPainter, width: int) -> None:
        if self.slip is None:
            return
        small = look.font(8.0)
        when = QFontMetricsF(small).horizontalAdvance(self.when)
        write(p, self.when, small, look.DIM, width - when, 2, when)
        kind = SAYS[self.slip.note.kind]
        says = look.ui_font(SMALL)
        room = width - when - 8
        x = write(p, self.slip.who, look.ui_font(NAME, True), look.TEXT, 0, 0, max(60.0, room - 7 - QFontMetricsF(says).horizontalAdvance(kind)))
        write(p, kind, says, look.MUTED, x + 7, 1, room - x - 7)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.folded.emit()


class NoteOpen(QWidget):
    """A note whole: its words, where it is from, a line to answer in, its session's tab, away with it or back."""

    folded = Signal(str)
    answered = Signal(str, str)  # id, words
    tab_wanted = Signal(str)
    away_wanted = Signal(str)
    back_wanted = Signal(str)
    written = Signal(str, str)
    freed = Signal()  # the line that had the keys goes: they are the window's again

    def __init__(self, accent: str, *, faced: bool = True) -> None:
        """faced: with its face at the left (a list); else its face stands beside it already."""
        super().__init__()
        self.slip: Slip | None = None
        self.faced, self.inset = faced, 0
        policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        col = QVBoxLayout(self)
        col.setContentsMargins(INDENT if faced else 10, 7, 8, 9)
        col.setSpacing(0)
        self.head, self.said = NoteHead(), Said()
        self.source, self.why = Quiet(), Quiet()
        self.box = AnswerBox(accent)
        self.tab, self.away, self.back = Act("Its tab"), Act("Put away"), Act("Bring back")
        acts = QHBoxLayout()
        acts.setContentsMargins(0, 7, 0, 0)
        acts.setSpacing(5)
        for button in (self.tab, self.away, self.back):
            acts.addWidget(button)
        acts.addStretch(1)
        for part, air in ((self.head, 0), (self.said, 3), (self.source, 6), (self.why, 0), (self.box, 0)):
            col.addWidget(part)
            col.addSpacing(air)
        col.addLayout(acts)
        self.head.folded.connect(lambda: self._say(self.folded))
        self.tab.clicked.connect(lambda: self._say(self.tab_wanted))
        self.away.clicked.connect(lambda: self._say(self.away_wanted))
        self.back.clicked.connect(lambda: self._say(self.back_wanted))
        self.box.sent.connect(lambda words: self._say(self.answered, words))
        self.box.written.connect(lambda words: self._say(self.written, words))

    def set_inset(self, inset: int) -> None:
        if inset != self.inset:
            self.inset = inset
            self.layout().setContentsMargins(INDENT + inset, 7, 8, 9)

    def _say(self, signal, *more: str) -> None:
        if self.slip is not None:
            signal.emit(self.slip.note.id, *more)

    def set(self, slip: Slip, now: float, draft: str = "") -> None:
        """draft: for another note than before; one that is only read again keeps the words in its box."""
        another = self.slip is None or self.slip.note.id != slip.note.id
        self.slip = slip
        note = slip.note
        self.head.set(slip, now)
        self.said.say(note.words)
        self.source.say(where_from(slip, now))
        self.why.say("" if note.away else slip.why_not)
        if another:
            self.box.set_going(False)
            self.box.line.setText(draft)
        begun = bool(self.box.line.text().strip()) or not another and self.writing()
        self.box.set_off(bool(slip.why_not))
        stays = not note.away and (not slip.why_not or begun)  # what you have begun to write does not go from under your hands
        if not stays:
            self.let_go()
        self.box.setVisible(stays)
        self.box.line.setPlaceholderText(f"Answer {slip.who}…")
        self.box.line.setAccessibleName(f"Answer {slip.who}")
        self.tab.setVisible(bool(slip.tab))
        if slip.tab and slip.tab != self.tab.words:
            self.tab.words = slip.tab
            self.tab.setText(slip.tab)
            self.tab.updateGeometry()
        self.away.setVisible(not note.away)
        self.back.setVisible(note.away)
        self.update()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if not event.spontaneous():  # else the whole window is only put away for a while
            self.let_go()

    def let_go(self) -> None:
        """Before its line hides: Qt would leave the keys in it, or give them to the next one."""
        if self.box.has_keys():
            self.box.line.clearFocus()
            self.freed.emit()

    def set_most(self, most: int) -> None:
        """How high its words may be before they scroll."""
        if most != self.said.most:
            self.said.most = most
            self.said.fit()

    def writing(self) -> bool:
        return self.box.isVisibleTo(self) and self.box.has_keys()

    def paintEvent(self, event) -> None:
        if not self.faced or self.slip is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(look.RAISED))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(self.inset, 0, 0, 0), look.RADIUS_SMALL, look.RADIUS_SMALL)
        draw_face(p, self.slip.face, QPointF(20 + self.inset, 21), FACE, ring=False, badge=False)
        p.end()


class Quiet(Painted):
    """Small quiet words in as many lines as they need."""

    AIR = 7

    def say(self, words: str) -> None:
        self.told(words)
        self.setVisible(bool(words))

    def lines(self, width: int) -> list[str]:
        return lines_of(str(self.shown or ""), look.ui_font(SMALL), width, 4)[0]

    def tall(self, width: int) -> float:
        return len(self.lines(width)) * QFontMetricsF(look.ui_font(SMALL)).lineSpacing() + self.AIR

    def draw(self, p: QPainter, width: int) -> None:
        font = look.ui_font(SMALL)
        for k, words in enumerate(self.lines(width)):
            write(p, words, font, look.MUTED, 0, k * QFontMetricsF(font).lineSpacing(), width)


# --- The list ----------------------------------------------------------------------------------------------


@dataclass
class Place:
    """A row of the list: a note, or a crew's."""

    id: str
    at: float
    slips: list[Slip]
    crew: Crew | None = None
    shown: list[str] = field(default_factory=list)  # the notes of it that are in sight


class Notes(QWidget):
    """Notes under each other, one of them open. A note keeps its widget, its place while the pointer is on the list or
    an answer is being written, and the words written to it, whatever comes in meanwhile."""

    opened = Signal(str)  # to be marked as read
    answered = Signal(str, str)  # id, words: say sent(id) or refused(id) back
    tab_wanted = Signal(str)
    away_wanted = Signal(str)
    back_wanted = Signal(str)
    resized = Signal()  # it is as high as another number of pixels now
    waits = Signal(int)  # so many came in that are not shown yet
    freed = Signal()  # the keys were in its line and are nowhere now
    ask_wanted = Signal(str)  # a crew's key, as in the next three
    decide_wanted = Signal(str)
    undo_wanted = Signal(str)
    crew_wanted = Signal(str)  # its tab, its question, or it opened again

    def __init__(self, accent: str, *, now: Callable[[], float] = time.time) -> None:
        super().__init__()
        self.accent, self.now, self.low = accent, now, False
        self.slips: list[Slip] = []
        self.open_id = ""
        self.crews: dict[str, Crew] = {}
        self.order = Order()
        self.inside: dict[str, Order] = {}  # the notes of the crews that are unfolded
        self.placed: dict[str, float] = {}  # where a crew's row stands: as its newest note did when the row came
        self.teams: dict[str, TeamRow] = {}
        self.rows: dict[str, NoteRow] = {}
        self.drafts: dict[str, str] = {}
        self.going: set[str] = set()  # answers on their way
        self.pointed = False
        self.lost = False  # the one written to is no longer among them
        self.col = QVBoxLayout(self)
        self.col.setContentsMargins(0, 0, 0, 0)
        self.col.setSpacing(1)
        self.needs = Section("NEEDS YOU", look.RED)
        self.tells = Section("TO KNOW", look.MUTED, "Clear")
        self.tells.cleared.connect(self._clear)
        self.needs.hide()
        self.tells.hide()
        self.col.addWidget(self.needs)
        self.col.addWidget(self.tells)
        self.whole = NoteOpen(accent)
        self.whole.hide()
        self.col.addWidget(self.whole)
        self.none = Quiet()
        self.none.say("Nothing left for you.")
        self.none.setContentsMargins(6, 0, 0, 0)
        self.col.addWidget(self.none)
        policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.whole.folded.connect(self.open)
        self.whole.answered.connect(self._answer)
        self.whole.written.connect(self._keep_draft)
        self.whole.tab_wanted.connect(self.tab_wanted)
        self.whole.away_wanted.connect(self._away)
        self.whole.freed.connect(self.freed)
        self.whole.box.left.connect(self._left)
        self.whole.back_wanted.connect(self.back_wanted)

    @property
    def held(self) -> bool:
        return self.pointed or self.whole.writing()

    @property
    def waiting(self) -> int:
        """How many came that are not shown yet."""
        return self.order.waiting + sum(order.waiting for order in self.inside.values())

    def anew(self) -> None:
        """What is shown next stands in its own order, held or not."""
        for order in (self.order, *self.inside.values()):
            order.ids.clear()

    def set(self, slips: list[Slip], crews: Mapping[str, Crew] | None = None) -> None:
        """The notes there are now, newest first. One you are writing to stays till you leave it, whoever dealt with it."""
        self.slips, self.lost = list(slips), False
        self.crews = {**self.crews, **(crews or {})}
        open_one = self.whole.slip
        if (self.open_id and open_one is not None and self.open_id not in {slip.note.id for slip in slips}
                and self.whole.writing() and self.whole.box.line.text().strip()):
            self.lost = True
            at = sum(slip.note.at > open_one.note.at for slip in slips)
            self.slips.insert(at, replace(open_one, why_not=DEALT_WITH))
        self.show_them()

    def _left(self) -> None:
        if self.lost:
            self.lost = False
            gone = self.whole.slip.note.id
            self.slips = [slip for slip in self.slips if slip.note.id != gone]
            QTimer.singleShot(0, self, self.show_them)

    def _away(self, one: str) -> None:
        self.whole.let_go()
        if one in {slip.note.id for slip in self.slips}:  # else it had gone already, and only its words stood there
            self.away_wanted.emit(one)

    def _clear(self) -> None:
        for slip in self.slips:
            if slip.note.kind != NEEDS:
                self.away_wanted.emit(slip.note.id)

    def set_low(self, low: bool) -> None:
        if low != self.low:
            self.low = low
            self.show_them()

    def places(self) -> list[Place]:
        """The rows there are, newest first. Held, what stood alone goes on doing so, and a crew's row stays one."""
        known, rows = set(self.order.ids) if self.held else set(), grouped(self.slips)
        together: dict[str, list[Slip]] = {}
        for slip in self.slips:
            key = slip.crew
            if key in self.crews and (TEAM + key in known or key in rows and not any(one.note.id in known for one in rows[key])):
                together.setdefault(key, []).append(slip)
        self.placed = {key: self.placed.get(key, own[0].note.at) for key, own in together.items()}
        self.crews = {key: crew for key, crew in self.crews.items() if any(slip.crew == key for slip in self.slips)}
        out = [Place(slip.note.id, slip.note.at, [slip]) for slip in self.slips if slip.crew not in together]
        out += [Place(TEAM + key, self.placed[key], own, self.crews[key]) for key, own in together.items()]
        return sorted(out, key=lambda place: -place.at)

    def show_them(self) -> None:
        by_id, now, held = {slip.note.id: slip for slip in self.slips}, self.now(), self.held
        waited = self.waiting
        places = self.order.take(self.places(), held)
        places.sort(key=lambda place: place.slips[0].note.kind != NEEDS)
        crews = {place.crew.key: place for place in places if place.crew is not None}
        for key, place in crews.items():
            if any(slip.note.id == self.open_id for slip in place.slips):
                self.inside.setdefault(key, Order())
            if key in self.inside:
                place.shown = [note.id for note in self.inside[key].take([slip.note for slip in place.slips], held)]
        self.inside = {key: order for key, order in self.inside.items() if key in crews}
        for gone in self.teams.keys() - crews.keys():
            row = self.teams.pop(gone)
            self.col.removeWidget(row)
            row.hide()
            row.deleteLater()
        shown = [one for place in places for one in (place.shown if place.crew is not None else [place.id])]
        for gone in self.rows.keys() - set(shown):
            row = self.rows.pop(gone)
            self.col.removeWidget(row)
            row.hide()
            row.deleteLater()
        if self.open_id not in shown:
            self.open_id = ""
        stand: list[QWidget] = []
        for place in places:
            if place.crew is not None:
                stand.append(self.team_row(place, now))
            for one in place.shown if place.crew is not None else [place.id]:
                stand += self.note_row(by_id[one], now, INSET if place.crew is not None else 0)
        waits = sum(any(slip.note.waits for slip in place.slips) or place.crew is not None and place.crew.asking for place in places)
        kinds = [place.slips[0].note.kind == NEEDS for place in places]
        self.needs.title.setText(f"NEEDS YOU  {waits}" if waits else "NEEDS YOU")
        self.needs.setVisible(any(kinds))
        self.tells.setVisible(not all(kinds))
        first = next((stand.index(self.rows[one]) for one in shown if one in self.rows and by_id[one].note.kind != NEEDS), len(stand))
        stand.insert(first, self.tells)
        stand.insert(0, self.needs)
        if self.open_id:
            self.whole.set(by_id[self.open_id], now, self.drafts.get(self.open_id, ""))
            if (going := self.open_id in self.going) != self.whole.box.going:
                self.whole.box.set_going(going)
        self.col.setEnabled(False)  # laid out once, not at each row that shows (200 of them: a second)
        self._stand(stand)
        for one in shown:
            self.rows[one].setVisible(one != self.open_id)  # said now: a new child counts as hidden till the next turn of the loop
        if not self.open_id:
            self.whole.let_go()
        self.whole.setVisible(bool(self.open_id))
        self.none.setVisible(not places)
        for row in self.teams.values():
            row.setVisible(True)
        self.col.setEnabled(True)
        self.col.invalidate()
        self.updateGeometry()
        self.resized.emit()
        if self.waiting != waited:
            self.waits.emit(self.waiting)

    def team_row(self, place: Place, now: float) -> TeamRow:
        key = place.crew.key
        row = self.teams.get(key)
        if row is None:
            row = self.teams[key] = TeamRow()
            for signal, wanted in ((row.folded, self.unfold), (row.ask_wanted, self.ask_wanted), (row.decide_wanted, self.decide_wanted),
                                   (row.undo_wanted, self.undo_wanted), (row.tab_wanted, self.crew_wanted)):
                signal.connect(wanted)
        row.set(bundle_of(place.crew, place.slips, now), key in self.inside)
        return row

    def note_row(self, slip: Slip, now: float, inset: int) -> list[QWidget]:
        """Its row, and behind it the note whole where it is the open one."""
        row = self.rows.get(slip.note.id)
        if row is None:
            row = self.rows[slip.note.id] = NoteRow()
            row.opened.connect(self.open)
            row.seen.connect(self.opened)
        row.set(slip, self.low or slip.note.kind != NEEDS, now, inset)  # what is only to know: one line
        if slip.note.id != self.open_id:
            return [row]
        self.whole.set_inset(inset)
        return [row, self.whole]

    def unfold(self, key: str) -> None:
        """A crew's notes under its row; again: folded."""
        if key in self.inside:
            if any(slip.crew == key and slip.note.id == self.open_id for slip in self.slips):
                self.whole.let_go()
                self._left()
                self.open_id = ""
            del self.inside[key]
        else:
            self.inside[key] = Order()
        self.show_them()

    def _stand(self, parts: list[QWidget]) -> None:
        """These in this order, first in the column; the opened note behind its row, which is hidden."""
        for at, part in enumerate(parts):
            if self.col.indexOf(part) != at:
                self.col.removeWidget(part)
                self.col.insertWidget(at, part)

    def open(self, one: str) -> None:
        """This one whole; it again: folded. What was being written to another is left."""
        self.whole.let_go()
        self._left()
        self.open_id = "" if one == self.open_id else one
        self.show_them()
        if self.open_id:
            self.opened.emit(self.open_id)

    def _keep_draft(self, one: str, words: str) -> None:
        if words:
            self.drafts[one] = words
        else:
            self.drafts.pop(one, None)

    def _answer(self, one: str, words: str) -> None:
        self.going.add(one)
        self.answered.emit(one, words)

    def sent(self, one: str) -> None:
        """Its answer has gone: its words are not needed any more."""
        self.going.discard(one)
        self.drafts.pop(one, None)
        if one == self.open_id:
            self.whole.box.line.clear()
            self.whole.box.set_going(False)

    def refused(self, one: str) -> None:
        """Its answer did not go: the words are still there."""
        self.going.discard(one)
        if one == self.open_id:
            self.whole.box.set_going(False)

    def hold(self, on: bool) -> None:
        """The pointer is on it (or on what stands round it): nothing moves."""
        if on != self.pointed:
            self.pointed = on
            if not on and self.regroups():
                self.show_them()

    def regroups(self) -> bool:
        """Whether it would stand otherwise now that nothing holds it."""
        return bool(self.waiting) or [place.id for place in self.places()] != self.order.ids

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self.hold(True)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self.hold(False)

    def tall(self, width: int) -> int:
        """How high all of it is at this width."""
        whole = self.col.totalHeightForWidth(width)
        if self.open_id:  # its words are as high as at the width they have now
            whole += self.whole.said.tall_at(width - INDENT - self.whole.inset - 8) - self.whole.said.height()
        return whole
