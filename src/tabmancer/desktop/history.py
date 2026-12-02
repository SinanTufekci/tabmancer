"""A team's messages in the Preview, under its members: newest first, one plain line each (when, who to whom,
the words), PAGE at first and PAGE more each time the Preview is scrolled to its end (Sinan, 2026-12-02: the
Preview is the team's detail place; its conversation's lanes stay the monitor's, M).

A line says the message's summary when the sender gave one, else its words, cut to MOST characters; one still on
its way (not read yet) says so, quieter."""

from __future__ import annotations

from datetime import datetime
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget

from .. import teams
from . import look
from .widgets import cut, text_label

PAGE = 20  # lines shown at first, and more each time the Preview is scrolled to its end
MOST = 110  # a line's words, in characters
HEADING = "MESSAGES"
NONE_YET = "Nothing said in the team yet."
ON_ITS_WAY = "  · on its way"


def when(at: datetime, now: datetime) -> str:
    """'14:02' today, '1 Dec 14:02' before."""
    return f"{at:%H:%M}" if at.date() == now.date() else f"{at.day} {at:%b %H:%M}"


def line(message: teams.Message, colours: dict[str, str], now: datetime) -> str:
    """One message as one line of HTML."""
    words = " ".join((message.summary or message.text).split())
    out = (look.span(f"{when(message.at, now)}  ", look.DIM)
           + look.span(message.sender, f"bold {colours.get(message.sender, look.MUTED)}")
           + look.span(" → ", look.MUTED)
           + look.span(message.receiver, f"bold {colours.get(message.receiver, look.MUTED)}")
           + look.span(f"  {cut(words, MOST)}", look.TEXT if message.delivered else look.MUTED))
    return out + (look.span(ON_ITS_WAY, look.DIM) if not message.delivered else "")


class History(QWidget):
    """The heading and the lines; more() when the Preview reaches its end."""

    def __init__(self) -> None:
        super().__init__()
        self.said: list[teams.Message] = []
        self.colours: dict[str, str] = {}
        self.team = ""
        self.shown = PAGE
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 6, 0, 0)
        box.setSpacing(6)
        self.heading = text_label(HEADING, look.MUTED, 8.5, bold=True)
        box.addWidget(self.heading)
        self.lines = text_label("", look.TEXT, 9, wrap=True)
        self.lines.setTextFormat(Qt.TextFormat.RichText)
        self.lines.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.addWidget(self.lines)

    def set(self, team: str, said: list[teams.Message], colours: dict[str, str],
            now: datetime | None = None) -> None:
        """A team's messages, oldest first as the team keeps them; another team starts at PAGE again."""
        if team != self.team:
            self.team, self.shown = team, PAGE
        self.said, self.colours = list(said), dict(colours)
        self.draw(now)

    def more(self, now: datetime | None = None) -> bool:
        """PAGE more lines, when there are more: whether any came."""
        if self.shown >= len(self.said):
            return False
        self.shown += PAGE
        self.draw(now)
        return True

    def draw(self, now: datetime | None = None) -> None:
        now = now or datetime.now()
        newest = self.said[::-1][:self.shown]
        count = len(self.said)
        self.heading.setText(HEADING + (f"  ·  {len(newest)} of {count}" if count > len(newest) else
                                        f"  ·  {count}" if count else ""))
        self.lines.setText("<br>".join(line(m, self.colours, now) for m in newest) if newest
                           else look.span(escape(NONE_YET), look.DIM))

    def follow(self, scroll: QScrollArea) -> None:
        """More lines each time that scroll area is scrolled to its end while this shows."""
        bar = scroll.verticalScrollBar()
        bar.valueChanged.connect(lambda value: self.isVisible() and value >= bar.maximum() > 0 and self.more())

    def plain(self) -> str:
        """What it says, as plain text (the tests read it)."""
        from PySide6.QtGui import QTextDocument

        document = QTextDocument()
        document.setHtml(self.lines.text())
        return self.heading.text() + "\n" + document.toPlainText()

