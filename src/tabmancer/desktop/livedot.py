"""The top bar's live dot: '● live', the dot breathing slowly between dim and bright green.

It was a rich-text label given new words ten times a second, and each time the label, the bars under it
and the whole window were drawn and put on the screen again, twice (2026-12-02: 20 of the window's flushes
a second with nothing else moving, about 1.5 % of a core). Here the widget is as wide as its words always,
so nothing is laid out again, and a breath asks only for the dot's own few pixels, and only when its colour
has moved on a step (LEVELS of them)."""

from __future__ import annotations

import math

from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..palette import mix
from . import look

DIM = "#163d1f"  # the dot at the bottom of its breath (the terminal dashboard's too: widgets.TopBar)
LEVELS = 10  # the dot's colours from dim to green: a step at most each tick, fewer where the breath turns
DOT, WORD = "● ", "live"


class LiveDot(QWidget):
    def __init__(self, size: float = 9.5) -> None:
        super().__init__()
        self.setFont(look.ui_font(size))
        self.level = 0
        metrics = QFontMetricsF(self.font())
        self.dot_width = math.ceil(metrics.horizontalAdvance(DOT))
        self.setFixedSize(QSize(math.ceil(metrics.horizontalAdvance(DOT + WORD)), math.ceil(metrics.height())))
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:  # the top bar counts it in its room (MainWindow.fit_accounts)
        return self.minimumSize()

    def colour(self) -> str:
        return mix(DIM, look.GREEN, self.level / LEVELS)

    def breathe(self, phase: float) -> None:
        """The breath at this phase (0 dim, 1 bright): the dot drawn again only when its colour moved a step."""
        level = round(min(1.0, max(0.0, phase)) * LEVELS)
        if level != self.level:
            self.level = level
            self.update(self.dot_rect())

    def dot_rect(self) -> QRect:
        return QRect(0, 0, self.dot_width, self.height())

    def text(self) -> str:
        """As the label said it (HTML in its colours)."""
        return look.span(DOT, self.colour()) + look.span(WORD, look.MUTED)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setFont(self.font())
        middle = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        p.setPen(QColor(self.colour()))
        p.drawText(QRectF(self.rect()), middle, DOT)
        p.setPen(QColor(look.MUTED))  # (on a breath clipped to the dot's pixels: an edge of the word's first letter)
        p.drawText(QRectF(self.rect()).adjusted(QFontMetricsF(self.font()).horizontalAdvance(DOT), 0, 0, 0), middle, WORD)
