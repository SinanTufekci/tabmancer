"""A team's messages in the Preview, under its members (and on a member's card, those to and from it): newest
first, drawn as lanes (msglanes: each message an arrow from the sender's lane to the receiver's, its words under
it; Sinan's pick, 2026-12-02), PAGE at first and PAGE more each time the Preview is scrolled to its end.

A message says its summary when the sender gave one, else its words, cut to MOST characters; one still on its way
(not read yet) says so, quieter. plain() gives one line each (when, who to whom, the words), as line() has it."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget

from .. import teams
from . import look
from .msglanes import Lanes, is_broadcast
from .panelparts import Face
from .widgets import cut, text_label

PAGE = 20  # lines shown at first, and more each time the Preview is scrolled to its end
MOST = 110  # a line's words, in characters
HEADING = "MESSAGES"
NONE_YET = "Nothing said in the team yet."
NONE_WITH = "Nothing said to or by {} yet."  # a member's card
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
    """The heading and the lanes; more() when the Preview reaches its end."""

    def __init__(self) -> None:
        super().__init__()
        self.said: list[teams.Message] = []
        self.colours: dict[str, str] = {}
        self.team = ""
        self.me: str | None = None  # on a member's card, the member
        self.shown = PAGE
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 8, 0, 0)
        box.setSpacing(6)
        self.heading = text_label(HEADING, look.MUTED, 7.6, bold=True, mono=True)
        box.addWidget(self.heading)
        self.lanes = Lanes()
        box.addWidget(self.lanes)
        self.nothing = text_label("", look.DIM, 9, wrap=True)
        box.addWidget(self.nothing)

    def set(self, team: str, said: list[teams.Message], colours: dict[str, str],
            now: datetime | None = None, me: str | None = None, faces: dict[str, Face] | None = None) -> None:
        """A team's messages, oldest first as the team keeps them; with me, only those to or from that member
        (a broadcast by another too). Another team or member starts at PAGE again."""
        if (team, me) != (self.team, self.me):
            self.team, self.me, self.shown = team, me, PAGE
            self.lanes.mail.forget()
        self.said = [m for m in said if me is None or mine(m, me)]
        self.colours = dict(colours)
        self.lanes.set_faces(faces or {})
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
        self.lanes.set(newest, self.colours, self.me, count - len(newest), now)
        self.lanes.setVisible(bool(newest))
        self.nothing.setText(NONE_YET if self.me is None else NONE_WITH.format(self.me))
        self.nothing.setVisible(not newest)

    def least(self, width: int) -> int:
        """Its height down to the end of its newest message."""
        box = self.layout()
        top = box.contentsMargins().top() + self.heading.sizeHint().height() + box.spacing()
        rows = self.lanes.layout_for(width).rows if not self.lanes.isHidden() else []
        first = next((row for row in rows if row.message is not None), None)
        return top + (int(first.top + first.height) + 1 if first is not None else self.nothing.heightForWidth(width))

    def follow(self, scroll: QScrollArea) -> None:
        """More lines each time that scroll area is scrolled to its end while this shows."""
        bar = scroll.verticalScrollBar()
        bar.valueChanged.connect(lambda value: self.isVisible() and value >= bar.maximum() > 0 and self.more())

    def plain(self) -> str:
        """What it says, as plain text (the tests read it)."""
        from PySide6.QtGui import QTextDocument

        if not self.said:
            return self.heading.text() + "\n" + self.nothing.text()
        document = QTextDocument()
        document.setHtml("<br>".join(line(m, self.colours, self.lanes.now) for m in self.lanes.said))
        return self.heading.text() + "\n" + document.toPlainText()


def mine(message: teams.Message, me: str) -> bool:
    """To or from that member, or a broadcast by another."""
    return me in (message.sender, message.receiver) or (is_broadcast(message.receiver) and message.sender != me)

