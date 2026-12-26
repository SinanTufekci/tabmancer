"""h in the window: how a session's handover is written, asked as the terminal dashboard's h dialog asks it
(handoverview), in the same words (handoverwords: the ways and what handing over does; sessionwords: how
full its context is). Over the ways the handover is drawn as it goes: the session, the box on its way, the fresh one.
The dialog only asks: the answer goes to the window's engine (Engine.start_handover), which hands it over now, or
once it finishes when it is working."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QLabel, QWidget

from .. import context, handoverwords, sessionwords
from ..sessions import Exit, Session
from . import look, teamgraph
from .house import Card, Cell, Col, Face, House, Line, Rows, box, face_of, head, say, words
from .paint import clamp

FRAME_MS = 33


def parts_html(parts: list[tuple[str, str]]) -> str:
    """(words, style) parts, as sessionwords gives them, as HTML for a QLabel."""
    return "".join(look.span(words, style, mono=look.an_email(words)) for words, style in parts)


def label(html: str, wrap: bool = False, mono: bool = False) -> QLabel:
    """A dialog's words in the window's font (look 2); mono for what lines up in columns (stats' tables)."""
    made = QLabel(html)
    made.setTextFormat(Qt.TextFormat.RichText)
    made.setFont(look.font(9.5) if mono else look.ui_font(9.5))
    made.setWordWrap(wrap)
    made.setStyleSheet("background:transparent;")
    return made


class Passing(QWidget):
    """The handover as a small scene: the session with its full context, the box on its way, the fresh one that wakes as
    it comes. It goes over again and again; with less motion the box stands half way."""

    HIGH, R = 66, 19
    ROUND, WAY = 4.2, 1.7  # seconds: from one box to the next; how long one is on its way

    def __init__(self, session: Session, old: Face) -> None:
        super().__init__()
        self.session, self.old, self.fresh = session, old, replace(old, state="working", key="", lead=old.lead)
        self.facts = sessionwords.fill_parts(session)
        self.setFixedHeight(self.HIGH)
        self.setToolTip(session.title)
        self.setAccessibleName(f"{session.project}, {session.title}, {''.join(part for part, _ in self.facts)}")
        self.began, self.clock = time.monotonic(), QTimer(self)
        self.clock.setInterval(FRAME_MS)
        self.clock.timeout.connect(self.update)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if teamgraph.motion() == "full":
            self.began = time.monotonic()
            self.clock.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.clock.stop()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box(p, QRectF(self.rect()), look.CARD, look.LINE)
        way = ((time.monotonic() - self.began) % self.ROUND) / self.WAY if self.clock.isActive() else 0.5
        y, right = 32.0, self.width() - 178.0  # where the fresh one stands
        head(p, QPointF(38, y), self.R, self.old)
        room = right - 190
        name = say(p, 70, y - 10, self.session.project, look.TEXT, 10, True, room=room * 0.45)
        say(p, 70 + name + 10, y - 10, self.session.title, look.QUIET, 9.6, room=room - name - 10)
        x = 70.0
        if self.session.context:
            share = context.share(self.session)
            ink = look.GREEN if share < context.WARN_SHARE else look.AMBER if share < 0.85 else look.RED
            p.fillRect(QRectF(x, y + 8, 60, 4), QColor(look.TRACK))
            p.fillRect(QRectF(x, y + 8, 60 * clamp(share), 4), QColor(ink))
            x += 68
        say(p, x, y + 10, "".join(part for part, _ in self.facts), look.QUIET, 9, room=70 + room - x)
        start, end = right - 96, right - 34
        for dot in range(8):
            at = start + dot * (end - start) / 7
            passed = way < 1.25 and at <= start + (end - start) * clamp(way)
            p.fillRect(QRectF(round(at) - 1, y - 1, 3, 3), QColor(look.QUIET if passed else look.TRACK))
        there = way >= 1 or not self.clock.isActive()
        head(p, QPointF(right, y), self.R, self.fresh if there else replace(self.fresh, state="idle"))
        say(p, right + 30, y - 10, "a fresh one", look.TEXT, 10, True)
        say(p, right + 30, y + 10, "in the same folder", look.QUIET, 9)
        if way < 1:
            u = way * way * (3 - 2 * way)
            p.setOpacity(min(1.0, 6 * way, 6 * (1 - way)))
            at = QPointF(start + (end - start) * u, y - 9 * 4 * u * (1 - u))
            box(p, QRectF(at.x() - 10, at.y() - 9, 20, 18), "#c79a62", "#7d5b33", 2)
            p.fillRect(QRectF(at.x() - 2, at.y() - 8.5, 4, 17), QColor("#e6c48f"))
        p.end()


class HandoverDialog(House):
    """Enter (or a double click) on a way closes it and calls then with the way's id ("self": the session
    writes it; "transcript": Claude writes it from the transcript); Esc closes it, then never called.
    Window-modal and never waited on (open(), not exec()): the window goes on reading meanwhile."""

    def __init__(self, parent: QWidget, session: Session, then: Callable[[str], None], accent: str,
                 face: Face | None = None) -> None:
        super().__init__(parent, "Hand over", "a fresh session takes over, with all it has to know", bit="carry", wide=720,
                         accent=accent)
        self.setWindowTitle(f"Hand over · {session.project}")
        self.session, self.then, self.answered = session, then, False
        self.scene = self.add(Passing(session, face or face_of(session)))
        written = self.add(Card("Who writes it", handoverwords.CARRIES))
        self.offered = handoverwords.ways(session)
        self.way = self.offered[0].id
        self.ways = written.add(Rows((Col(wide=230), Col()), accent, one=True))
        self.draw()
        self.ways.picked.connect(self.pick)
        self.ways.chosen.connect(self.choose)
        if session.exit is Exit.RUNNING:
            self.add(words(handoverwords.COMPACT, look.DIM, 9)).setContentsMargins(4, 0, 4, 0)
        closes = handoverwords.closes_words(session)
        self.tell(closes or "It opens in a tab once the handover is written.", keys="↑↓ the other way" if len(self.offered) > 1 else "")
        self.cancel_btn = self.act("Cancel", "Esc", do=self.reject)
        self.confirm_btn = self.act("Hand over", "Enter", "start", self.choose_current)
        self.finished.connect(self.deleteLater)
        self.ways.setFocus()  # ↑↓ and Enter go to the ways at once

    def draw(self) -> None:
        self.ways.fill(Line(way.id, (Cell(way.title, bold=True), Cell(way.why, look.QUIET)), way.how, on=way.id == self.way)
                       for way in self.offered)

    def pick(self, way: str) -> None:
        if way != self.way:
            self.way = way
            self.draw()

    def choose_current(self) -> None:
        """Confirm the currently highlighted way (for the clickable Hand over button)."""
        self.choose(self.way)

    def ids(self) -> list[str]:
        return [way.id for way in self.offered]

    def choose(self, way: str) -> None:
        """A way picked: the dialog closes, then the answer goes on (once, however it was picked)."""
        if self.answered:
            return
        self.answered = True
        self.accept()
        self.then(way)
