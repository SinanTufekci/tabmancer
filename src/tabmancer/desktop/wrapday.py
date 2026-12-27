"""The card that asks, once, on which day of the week your Wrapped shall come (DayCard): Bit with a present, a button for
each day, and Not at all. It stands where an update's card stands, in the empty part of the right column; nothing waits
for it. Closed without a word, it stays Friday. Settings ▸ Your Wrapped has the same days."""

from __future__ import annotations

import time

from PySide6.QtCore import QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QLabel, QPushButton, QWidget

from ..wrapdays import FRIDAY
from ..wrapstory import DAYS
from . import look
from .shows import gamebit
from .shows.waiting import guards
from .statslook import INK, SEMI, SOFT, font
from .updatecard import BUTTON_H, PAD, WIDE, button_style

ASKS = "Which day for your Wrapped?"
WHAT = "Your week as a little film. With every fourth week, your month too."
NOT = "Not at all"
BIT = 58  # pixels its place is wide
TICK_MS = 33
GAP = 4


class DayCard(QWidget):
    """picked: a day (0: Monday), or None for not at all; closed: put away without a word."""

    picked = Signal(object)
    closed = Signal()

    def __init__(self, window: QWidget, *, moves: bool = True, bit: bool = True) -> None:
        super().__init__(window)
        self.wide, self.bit, self.since = WIDE, bit, time.monotonic()
        left = PAD + (BIT + 10 if bit else 0)
        room = WIDE - left - PAD
        title = self.label(ASKS, 14, INK, SEMI)
        title.setWordWrap(True)
        high = title.heightForWidth(room - 16)
        title.setGeometry(left, 13, room - 16, high)
        what = self.label(WHAT, 12, SOFT)
        what.setWordWrap(True)
        what.setGeometry(left, 16 + high, room, what.heightForWidth(room))
        y = max(what.geometry().bottom() + 1, 16 + BIT + 8 if bit else 0) + 12
        size = (WIDE - 2 * PAD - 6 * GAP) / 7
        self.days = []
        for k, name in enumerate(DAYS):
            button = self.button(name[:2], "raised", lambda k=k: self.picked.emit(k))
            button.setStyleSheet(button_style("raised").replace("padding:0 12px", "padding:0"))
            button.setToolTip(f"On {name}s, from noon")
            button.setAccessibleName(name)
            button.setGeometry(round(PAD + k * (size + GAP)), y, round(size), BUTTON_H)
            self.days.append(button)
        self.none = self.button(NOT, "", lambda: self.picked.emit(None))
        self.none.setToolTip("W shows your week all the same, whenever you like")
        self.none.setGeometry(PAD - 6, y + BUTTON_H + 7, self.none.sizeHint().width(), BUTTON_H)
        self.shut = self.button("×", "", self.closed.emit)
        self.shut.setToolTip(f"Close: it stays {DAYS[FRIDAY]}")
        self.shut.setGeometry(WIDE - 30, 6, 24, 24)
        self.high = y + 2 * BUTTON_H + 16
        self.resize(WIDE, self.high)
        self.timer = QTimer(self)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(lambda: self.update(self.place_of_bit()))
        self.moves = moves and bit

    def label(self, words: str, px: int, colour: str, weight=None) -> QLabel:
        label = QLabel(words, self)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setFont(font(px, weight) if weight is not None else font(px))
        label.setStyleSheet(f"color:{colour}; background:transparent;")
        return label

    def button(self, words: str, kind: str, slot) -> QPushButton:
        button = QPushButton(words, self)
        button.setFont(font(12.5))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the window's keys stay the window's
        button.setStyleSheet(button_style(kind))
        button.clicked.connect(lambda _=False: slot())
        return button

    def place(self, right: int, floor: int, _top: int) -> None:
        self.move(right - self.wide, floor - self.high)

    def bit_at(self) -> QRect:
        """Bit's place, in the window."""
        return self.place_of_bit().translated(self.pos())

    def place_of_bit(self) -> QRect:
        return QRect(PAD - 8, 8, BIT + 16, BIT + 16)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.moves:
            self.timer.start()

    def hideEvent(self, event) -> None:
        self.timer.stop()
        super().hideEvent(event)

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(look.LINE), 1))
        p.setBrush(QColor(look.CARD))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS, look.RADIUS)
        if self.bit:
            now = time.monotonic() - self.since if self.moves else 0.0
            gamebit.draw(p, PAD + BIT / 2, 14 + BIT, guards(now), 1.0, 0.9, shadow=False)
        p.end()
