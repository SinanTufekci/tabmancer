"""A team's notes as one row of the inbox: its lead's face, how many, since when, the newest words, and two buttons:
Ask me (the lead asks you all that is still open in one go) and You decide (it goes on by its own recommendations).
A click elsewhere on the row unfolds its notes. The row only shows and says what was pressed."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter

from . import look, signs
from .panelparts import Act, Face, Painted, draw_face, write

NAME, WORDS, SMALL = 9.4, 9.0, 8.5  # points
FACE, SQUARE = 13.0, 7  # a face's half, pixels; the square of one you have not read
INDENT = 42  # where words begin, right of the face
# GOING: on its way; TOLD: "You decide" has gone out; ASKING: its question is there
OPEN, DECIDING, GOING, ASKED, TOLD, ASKING = "", "deciding", "going", "asked", "told", "asking"


@dataclass(frozen=True)
class Crew:
    """Who answers for a team's notes, or for those of a session on its own, as it is now."""

    key: str  # the team, or the session's id
    name: str
    face: Face
    why_not: str = ""  # why nothing can be sent to it, in a few words
    opens: str = ""  # the button that helps there
    asking: bool = False  # what you asked for is there: its question
    left: int = 0  # seconds till "You decide" goes out
    going: bool = False
    rest: frozenset[str] = frozenset()  # the notes that came back when the others were settled


@dataclass(frozen=True)
class Bundle:
    """The open notes of one team, or of one session that left some."""

    key: str  # the team, or the session's id
    name: str
    face: Face
    count: int
    since: str  # how long the oldest has waited
    words: str  # the newest one's
    decides: bool = True  # some of them are not for you alone
    fresh: bool = False  # one of them is not read yet
    state: str = OPEN
    left: int = 0  # DECIDING: seconds till it goes out
    rest: bool = False  # what came back: the others of them are settled
    why_not: str = ""
    opens: str = ""  # the button that brings its session, where it cannot be asked


class TeamRow(Painted):
    folded = Signal(str)
    ask_wanted = Signal(str)
    decide_wanted = Signal(str)
    undo_wanted = Signal(str)
    tab_wanted = Signal(str)
    TOP, BUTTONS = 7, 24

    def __init__(self) -> None:
        super().__init__()
        self.bundle: Bundle | None = None
        self.opened = self.over = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ask, self.decide = Act("Ask me", slim=True, primary=True), Act("You decide", slim=True)
        self.undo, self.tab = Act("undo", slim=True), Act("Answer", slim=True, primary=True)
        for button, signal in ((self.ask, self.ask_wanted), (self.decide, self.decide_wanted),
                               (self.undo, self.undo_wanted), (self.tab, self.tab_wanted)):
            button.setParent(self)
            button.hide()
            button.clicked.connect(lambda _=False, signal=signal: signal.emit(self.bundle.key))

    def set(self, bundle: Bundle, opened: bool = False) -> None:
        self.bundle, self.opened = bundle, opened
        self.tab.words = "Answer" if bundle.state == ASKING else bundle.opens
        if self.told((bundle, opened)):
            self.setAccessibleName(f"{bundle.name}: {self.counted()}, the oldest {bundle.since}: {self.says()}")
        self.place()

    def counted(self) -> str:
        one = self.bundle
        return f"{one.count} left" if one.rest else f"{one.count} question{'s' if one.count != 1 else ''}"

    def says(self) -> str:
        one = self.bundle
        return {DECIDING: f"It decides in {one.left} s", GOING: "Sending…", ASKED: "Asked. Its questions come in one go.",
                TOLD: "It decides. What is yours comes back.",
                ASKING: "It asks you now, all in one go."}.get(one.state, " ".join(one.words.split()))

    def says_why(self) -> bool:
        return self.bundle is not None and self.bundle.state == OPEN and bool(self.bundle.why_not)

    def buttons(self) -> list[Act]:
        one = self.bundle
        if one is None or one.state in (ASKED, TOLD, GOING):
            return []
        if one.state == DECIDING:
            return [self.undo]
        if one.state == ASKING:
            return [self.tab]
        return [self.tab] if one.why_not and one.opens else [] if one.why_not else [self.ask, self.decide] if one.decides else [self.ask]

    def place(self) -> None:
        shown, x = self.buttons(), INDENT
        for button in (self.ask, self.decide, self.undo, self.tab):
            button.setVisible(button in shown)
        for button in shown:
            wide = button.sizeHint().width()
            button.setGeometry(x, self.TOP + 41 + (17 if self.says_why() else 0), wide, self.BUTTONS)
            x += wide + 6

    def tall(self, width: int) -> float:
        extra = 17 if self.says_why() else 0
        return self.TOP + 38 + extra + (self.BUTTONS + 11 if self.buttons() else 4)

    def tip_at(self, at: QPointF) -> str:
        return self.bundle.words if self.bundle is not None else ""

    def draw(self, p: QPainter, width: int) -> None:
        one = self.bundle
        if one is None:
            return
        tall, calm = self.tall(width), one.state in (ASKED, TOLD, GOING)
        if self.over or self.opened:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(look.HOVER))
            p.drawRoundedRect(QRectF(0, 0, width, tall), look.RADIUS_SMALL, look.RADIUS_SMALL)
        p.fillRect(QRectF(0, 3, 3, tall - 6), QColor(look.LIFTED if calm else look.RED))
        draw_face(p, one.face, QPointF(20, 21), FACE, ring=False, badge=False)
        small, middle, end = look.font(8.0), self.TOP + 9, width - 8 - SQUARE
        if one.fresh and not calm:
            p.fillRect(QRectF(end, round(middle - SQUARE / 2), SQUARE, SQUARE), QColor(look.RED))
        metrics = QFontMetricsF(small)
        when = metrics.horizontalAdvance(one.since)
        write(p, one.since, small, look.DIM, end - 6 - when, middle - metrics.height() / 2, when)
        count = self.counted()
        says, room = look.ui_font(8.5), end - 6 - when - 8
        needs = QFontMetricsF(says).horizontalAdvance(count) + 22
        x = write(p, one.name, look.ui_font(NAME, True), look.MUTED if calm else look.TEXT, INDENT, self.TOP, max(50.0, room - INDENT - needs))
        x = write(p, count, says, look.MUTED, x + 7, self.TOP + 1, room - x - 7)
        signs.draw(p, "▾" if self.opened else "▸", x + 9, middle, 10, look.MUTED)
        ink = look.TEXT if one.state in (DECIDING, ASKING) or one.fresh and not calm else look.MUTED
        write(p, self.says(), look.ui_font(WORDS), ink, INDENT, self.TOP + 18, width - INDENT - 8)
        if self.says_why():
            write(p, one.why_not, look.ui_font(8.5), look.DIM, INDENT, self.TOP + 36, width - INDENT - 8)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.place()

    def _hover(self, over: bool) -> None:
        self.over = over
        self.update()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hover(True)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover(False)

    def mouseReleaseEvent(self, event) -> None:
        if self.bundle is not None and event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.folded.emit(self.bundle.key)
