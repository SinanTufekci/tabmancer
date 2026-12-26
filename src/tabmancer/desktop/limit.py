"""c in the window: the sessions stopped at a usage limit, and what becomes of the ticked ones. The plan and the other
accounts are drawn as bars, the stopped ones stand under them with their faces, the biggest context first, and below
are the ways on; the foot says what the picked one does. The rules are limitwords.py's, one copy with the terminal's
(limitwords.ask, ways, first_way, pick_refusal), and so are the words.

acts: whether this window holds the actor lock. The one that acts offers every way, as the terminal's does; a
window that only watches (another dashboard acts) offers no "when the limit lifts" and no "do not continue
them by themselves": only the dashboard that acts carries those out, and the dialog says where
(limitwords.NOT_HERE). What the answer does is the engine's (Engine.choose), as in the terminal."""

from __future__ import annotations

import re
from collections.abc import Callable

from PySide6.QtCore import QRectF, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter
from PySide6.QtWidgets import QWidget

from .. import limitwords
from ..sessions import Session
from ..tokens import human
from . import look
from .house import FACE_WIDE, TICK_WIDE, Card, Cell, Col, Face, House, Line, Rows, face_of, say, words

DOES = {"lift": "Continue {}when it lifts", "now": "Continue {}now", "handover": "Hand {}over", "off": "Leave {}waiting"}
KEYS = "Space ticks · Tab: the sessions or the ways"
PART = re.compile(r"^(?P<name>.*?)\s*(?P<percent>\d+)%(?P<rest>.*)$")  # 'session 12%' of a plan's line
PLAN = "Your plan now"
FULL = 1_000_000  # tokens: a context that fills its bar


class Plans(QWidget):
    """The plan as last read, and the other accounts' (Ask.plan), a line each: whose, then a bar for each limit."""

    HIGH, BLOCKS, STEP = 24, 10, 6

    def __init__(self, plan: str) -> None:
        super().__init__()
        self.lines = [self.parted(line) for line in plan.splitlines()]
        self.setFixedHeight(self.HIGH * len(self.lines))
        self.setAccessibleName(plan)
        self.setToolTip(plan)
        wide = QFontMetricsF(look.ui_font(9.6))
        self.names = min(300.0, max((wide.horizontalAdvance(who) for who, _ in self.lines), default=0.0))

    @staticmethod
    def parted(line: str) -> tuple[str, list[str]]:
        who, colon, rest = line.partition(": ")
        return (who, rest.split(" · ")) if colon else (line, [])

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        for at, (who, parts) in enumerate(self.lines):
            middle = self.HIGH * (at + 0.5)
            say(p, 9, middle, who, look.TEXT if who == PLAN else look.QUIET, room=self.names)
            x = 9 + self.names + 18
            for part in parts:
                found = PART.match(part)
                if found is None:
                    x += say(p, x, middle, part, look.DIM, 9.2, room=self.width() - x - 9) + 18
                    continue
                percent = int(found["percent"])
                ink = look.RED if percent >= 85 else look.AMBER if percent >= 60 else look.GREEN
                if found["name"]:
                    x += say(p, x, middle, found["name"], look.QUIET) + 8
                for block in range(self.BLOCKS):
                    full = block < round(percent / 100 * self.BLOCKS)
                    p.fillRect(QRectF(x + block * self.STEP, round(middle) - 4, self.STEP - 1, 8), QColor(ink if full else look.TRACK))
                x += self.BLOCKS * self.STEP + 7
                x += say(p, x, middle, f"{percent}%", ink, 9.2, mono=True)
                x += say(p, x, middle, found["rest"], look.QUIET, 9.2) + 18
        p.end()


class LimitDialog(House):
    """↑↓ pick a session or a way, Space (or a click on a session) ticks it, Tab moves between the sessions and
    the ways, Enter (or a double click on a way) chooses the picked way for the ticked ones (chosen: the way's
    id and the ticked ids, once), Esc chooses nothing. Every session starts ticked; the picked way starts as
    limitwords.first_way has it. Window-modal and never waited on (open(), not exec())."""

    chosen = Signal(str, list)

    def __init__(self, parent: QWidget, asked: limitwords.Ask, accent: str, acts: bool = False,
                 types: bool = False, face: Callable[[Session], Face] = face_of) -> None:
        title, *about = limitwords.title_words(len(asked.stopped), asked.when)
        super().__init__(parent, title, " · ".join(about), bit="coffee", wide=800, accent=accent)
        self.asked, self.types, self.face = asked, types, face
        self.answered = False
        self.sessions = limitwords.biggest(asked.stopped)
        self.ticked = [s.session_id for s in self.sessions]
        self.ways = [way for way, _ in limitwords.ways(asked.when, asked.room, asked.armed, bool(asked.away), acts, types)]
        self.way = self.ways[limitwords.first_way(self.ways, bool(asked.away))]
        if asked.plan:
            self.add(Card()).add(Plans(asked.plan))
        stopped = self.add(Card("Stopped", "the biggest context first"))
        self.session_rows = stopped.rows(Rows((Col("project", 140), Col("what it was doing"), Col("context", 110)), accent,
                                              whole=True, most=8), TICK_WIDE + FACE_WIDE)
        self.cost = stopped.add(words("", look.QUIET, 9.2))
        self.away = stopped.add(words("", look.AMBER, 9.2))
        for quiet in (self.cost, self.away):
            quiet.setContentsMargins(14, 2, 10, 4)
        ways = self.add(Card("What becomes of the ticked"))
        self.way_rows = ways.add(Rows((Col(),), accent, one=True))
        self.not_here = ways.add(words(limitwords.NOT_HERE, look.DIM, 9))
        self.not_here.setContentsMargins(14, 2, 10, 4)
        self.not_here.setVisible(not acts)
        self.cancel_btn = self.act("Cancel", "Esc", do=self.reject)
        self.confirm_btn = self.act("", "Enter", "start", self.choose_way)
        self.session_rows.ticked.connect(self.tick)
        self.session_rows.chosen.connect(lambda _key: self.choose_way())
        self.way_rows.chosen.connect(self.choose_way)
        self.finished.connect(self.deleteLater)
        self.draw()
        self.way_rows.go_to(self.way)
        self.way_rows.picked.connect(self.pick_way)
        self.way_rows.setFocus()

    def draw(self) -> None:
        """The rows as they are ticked and picked, what going on costs, and what the button does."""
        self.session_rows.fill(self.line(s) for s in self.sessions)
        self.way_rows.fill(Line(way, (Cell(title, bold=True),), why, on=way == self.way)
                           for way in self.ways for title, why in [limitwords.way_words(way, self.asked.when)])
        cost = limitwords.cost_parts(limitwords.ticked_total(self.asked.stopped, self.ticked))
        self.cost.setText("".join(part for part, _ in cost))
        self.cost.setVisible(bool(cost))
        away = limitwords.away_parts(self.ticked, self.asked.away, self.asked.where)
        self.away.setText("".join(part for part, _ in away))
        self.away.setVisible(bool(away))
        self.say_way()
        if self.isVisible():
            self.fit()

    def line(self, session: Session) -> Line:
        big = session.context >= limitwords.BIG_CONTEXT
        size = Cell(human(session.context) if session.context else "", look.AMBER if big else look.QUIET, mono=True,
                    share=session.context / FULL if session.context else None)
        return Line(session.session_id, (Cell(session.project, bold=True), session.title, size),
                    on=session.session_id in self.ticked, face=self.face(session))

    def say_way(self) -> None:
        """The foot: what the picked way does with the ticked ones; the button names it and how many."""
        many = len(self.ticked)
        self.confirm_btn.setText(DOES[self.way].format(f"{many} " if many else ""))
        refused = limitwords.pick_refusal(self.ticked, self.way)
        if refused is not None:
            self.tell(refused.words, look.AMBER, KEYS)
        elif self.way == "handover" and self.asked.away:
            self.tell(f"{limitwords.does_words(self.way, many, self.asked.when, self.types)} {limitwords.DIGEST}", look.AMBER, KEYS)
        else:
            self.tell(limitwords.does_words(self.way, many, self.asked.when, self.types), keys=KEYS)

    def tick(self, sid: str) -> None:
        self.ticked = [s for s in self.ticked if s != sid] if sid in self.ticked else \
            [s.session_id for s in self.sessions if s.session_id in {*self.ticked, sid}]
        self.draw()

    def pick_way(self, way: str) -> None:
        if way != self.way:
            self.way = way
            self.draw()

    def choose_way(self, way: str = "") -> None:
        """The picked way (or the one double-clicked) for the ticked ones; with none ticked, the foot says to tick one
        first and it stays open (limitwords.pick_refusal)."""
        if self.answered:
            return
        if way:
            self.pick_way(way)
        if limitwords.pick_refusal(self.ticked, self.way) is not None:
            return
        self.answered = True
        self.accept()
        self.chosen.emit(self.way, list(self.ticked))
