"""Ctrl+G in the New window: what a member is told when it starts, its role word for word and its first message, parted
where a new matter begins (rolewords); and the same for any other of its team, by a click on its face or ← →."""

from __future__ import annotations

from html import escape

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QKeySequence, QMouseEvent, QPainter, QShortcut
from PySide6.QtWidgets import QApplication, QWidget

from .. import facemarks, rolewords, teamforms, teams
from . import look
from .crewparts import face, width
from .graphspace import TINTS
from .house import Card, House, box, page, say

KEYS = "←→ another member · ↑↓ read on"
READ = "#d6d6dc"  # the role's words


class Heads(QWidget):
    """The team, the lead first: faces with their names, the one this is about on a raised tile; a click takes another."""

    picked = Signal(str)
    WIDE, TALL, MOST = 74.0, 62, 11  # a face's place; so many in a line at the most

    def __init__(self, team: teams.Team, who: str, tint: str, accent: str) -> None:
        super().__init__()
        self.members = sorted(team.members, key=lambda m: not m.lead)
        self.marks = facemarks.crew_of(team.name, team.members, facemarks.BOOK.teams.get(team.name, ("", []))[1])
        self.team, self.who, self.tint, self.accent, self.hot = team, who, tint, accent, ""
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(self.TALL)
        self.take(who)

    def take(self, who: str) -> None:
        self.who = who
        self.setAccessibleName(f"{who}, one of {', '.join(m.name for m in self.members)}")
        self.update()

    def places(self) -> list[tuple[teams.Member, QRectF]]:
        wide = min(self.WIDE, self.width() / min(len(self.members), self.MOST))
        in_line = max(1, int(self.width() / wide + .001))
        return [(m, QRectF(i % in_line * wide, i // in_line * self.TALL, wide - 3, self.TALL - 3))
                for i, m in enumerate(self.members)]

    def resizeEvent(self, _event) -> None:
        self.setFixedHeight(round(self.places()[-1][1].bottom()) + 2)

    def at(self, event: QMouseEvent) -> str:
        return next((m.name for m, r in self.places() if r.contains(event.position())), "")

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self.hot = self.at(event)
        self.update()

    def leaveEvent(self, _event) -> None:
        self.hot = ""
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        name = self.at(event)
        if name:
            self.picked.emit(name)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for m, r in self.places():
            on = m.name == self.who
            if on or m.name == self.hot:
                box(p, r, look.LIFTED if on else look.HOVER, self.accent if on else "", 3)
            key, x = f"{self.team.name}/{m.name}", r.center().x()
            face(p, QPointF(x, r.y() + 25), 12.5, m.cli, self.tint, key, lead=m.lead, own=self.marks[m.name])
            room = r.width() - 6
            say(p, x - min(room, width(m.name, 8.8, on)) / 2, r.bottom() - 10, m.name, look.TEXT if on else look.QUIET,
                8.8, on, room=room, cut=Qt.TextElideMode.ElideMiddle)
        p.end()


class Who(QWidget):
    """The one this is about: its face, its name, what it runs on and what it does."""

    def __init__(self, heads: Heads) -> None:
        super().__init__()
        self.heads = heads
        self.name = self.about = self.does = ""
        self.member = heads.members[0]
        self.setFixedHeight(62)

    def show_one(self, team: teams.Team, member: teams.Member, said: teamforms.RoleWords) -> None:
        kind = [part for part in said.about if part.startswith(("a ", "the ", "owns "))]
        self.name, self.member = team.session_name(member), member
        self.about = "  ·  ".join([rolewords.runs_on(member), *kind])
        self.does = "hands out the work, and checks it" if member.lead else member.focus or "what the lead gives it"
        self.setAccessibleName(f"{self.name}, {self.about}, {self.does}")
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        m, heads, x = self.member, self.heads, 74.0
        key = f"{heads.team.name}/{m.name}"
        face(p, QPointF(38, 34 if m.lead else 31), 21, m.cli, heads.tint, key, lead=m.lead, own=heads.marks[m.name])
        wide = say(p, x, 20, self.name, look.TEXT, 13, True, room=self.width() * .5)
        say(p, x + wide + 12, 21, self.about, look.QUIET, 9.6, room=self.width() - x - wide - 20)
        say(p, x, 43, self.does, READ, 10, room=self.width() - x - 10)
        p.end()


class RoleDialog(House):
    """Its role and its first message, to read and to take (Ctrl+C: all of it, or what is marked). Esc, Enter or
    Ctrl+G closes it."""

    def __init__(self, parent: QWidget, team: teams.Team, member: teams.Member, tint: str = TINTS[3],
                 accent: str = look.ACCENT) -> None:
        super().__init__(parent, "What a member is told", f"{team.name} · word for word, as it starts", bit="read",
                         wide=880, accent=accent)
        self.team = team
        self.heads = Heads(team, member.name, tint, accent)
        card = self.add(Card())
        self.one = card.add(Who(self.heads))
        crew = self.add(Card("Its team", "click a face to read what that one is told"))
        crew.add(self.heads)
        crew.setVisible(len(team.members) > 1)
        whole = self.add(Card("The whole text"), 1)
        self.role = whole.add(page(), 1)
        self.role.setMinimumHeight(310)  # on a low screen less (give_way)
        self.copy_btn = self.act("Copy", "Ctrl+C", do=self.copy)
        self.act("Close", "Esc", do=self.reject)
        for keys, do in (("Left", lambda: self.step(-1)), ("Right", lambda: self.step(1)), ("Ctrl+C", self.copy),
                         ("Ctrl+G", self.reject), ("Return", self.reject), ("Enter", self.reject)):
            QShortcut(QKeySequence(keys), self, do)
        self.heads.picked.connect(self.show_one)
        self.finished.connect(self.deleteLater)
        self.show_one(member.name)
        self.role.setFocus()

    def give_way(self) -> bool:
        """The text a little lower, where the screen is too low for all of it: it scrolls."""
        high = self.role.minimumHeight()
        self.role.setMinimumHeight(max(90, high - 20))
        return high > 90

    def show_one(self, name: str) -> None:
        member = next(m for m in self.team.members if m.name == name)
        self.said = teamforms.role_words(self.team, member)
        self.setWindowTitle(self.said.head)
        self.heads.take(name)
        self.one.show_one(self.team, member, self.said)
        parts = rolewords.in_parts(self.said.role)
        if self.said.first:
            parts.append(("its first message", self.said.first))
        self.role.setHtml('<table width="100%" cellspacing="0" cellpadding="0">' + "".join(
            f'<tr><td width="132" style="padding:0 12px 11px 0; color:{look.QUIET};">{about}</td>'
            f'<td style="padding:0 6px 11px 0; color:{READ};">{escape(part).replace(chr(10), "<br>")}</td></tr>'
            for about, part in parts) + "</table>")
        self.show_foot()

    def show_foot(self) -> None:
        if self.said.first:
            self.tell("It starts at once, with a first message.", look.GREEN, KEYS)
        else:
            self.tell(self.said.instead, look.QUIET, KEYS)

    def step(self, by: int) -> None:
        names = [m.name for m in self.heads.members]
        self.show_one(names[(names.index(self.heads.who) + by) % len(names)])

    def copy(self) -> None:
        """What is marked, else the whole role."""
        marked = self.role.textCursor().selection().toPlainText()
        QApplication.clipboard().setText(marked or self.said.role)
        self.tell("Copied what is marked." if marked else "Copied the whole role.", look.GREEN)
