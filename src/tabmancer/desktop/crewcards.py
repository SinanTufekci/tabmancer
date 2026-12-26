"""The team of the New team window as cards: each member's head, what it does, and what it runs on, a click or a key
from another. The line-up's text (a QPlainTextEdit) stays the truth: the cards read it, and a change on one is written
into it at that member's own place (lineup.py), as one step its Ctrl+Z takes back.

Four members have large cards, more have small ones, four to a row. The arrows go from card to card; Enter goes into
one, up and down there from place to place, left and right turn what is there, Enter opens it, Esc comes out.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFocusEvent,
    QKeyEvent,
    QKeySequence,
    QPainter,
    QPen,
    QResizeEvent,
    QTextCursor,
)
from PySide6.QtWidgets import QFrame, QLineEdit, QPlainTextEdit, QScrollArea, QWidget

from .. import agy, clis, facemarks, lineup, picks, teams
from . import look
from .crewmoves import TURNED, Moves, turned
from .crewparts import (
    CUT,
    FIELD,
    GREY_HEAD,
    Painted,
    PickList,
    box,
    chevron,
    cross,
    face,
    grown,
    lines,
    say,
    small_head,
    width,
    wrap,
)
from .paint import clamp, mixed, tinted

LARGE = 4  # so many members have large cards
HIGH, LEAST = 268, 214  # a large card, and the least one that shows all of it
SMALL, SMALL_LEAST = 96, 78
SLIM, GAP = 40, 8
DEALT, APART = .22, .09  # seconds: a card comes; from one to the next
OTHER = "\n"  # the list's last line: a model by its name
PLACES = ("name", "area", "cli", "model", "effort", "last")  # up and down inside a card


def model_rows(member: teams.Member) -> list[tuple[str, str, str]]:
    """The models a member can have on its CLI: (its @word, how it is called, what it is for)."""
    if member.cli == "agy":
        rows = [("", "chain", agy.chain_line())]
        rows += [(mid, agy.label(mid) or agy.name(mid), agy.chain_words(mid))
                 for family in agy.model_families()
                 for mid in ([m for _, m in family["efforts"]] or [family["default"]])]
    elif member.cli == "codex":
        rows = [("", "default", "Codex's own settings pick it")]
    else:
        rows = [("", "default", picks.MODEL_WORDS[picks.DEFAULT])]
        rows += [(m, m, picks.MODEL_WORDS[m]) for m in picks.MODELS]
    if member.model and all(value != member.model for value, _, _ in rows):
        rows.append((member.model, model_called(member), "as it is written in the line-up"))
    return rows if member.cli == "agy" else [*rows, (OTHER, "another…", "by its full name")]


def model_called(member: teams.Member) -> str:
    """A member's model as its card says it; for Antigravity's chain, the one it would be now."""
    if member.cli == "agy":
        now = agy.resolve(member.model)[0]
        return agy.label(now) or agy.name(now) or "none now"
    return member.model or "default"


@dataclass(frozen=True)
class Head:
    """A member's head as it stands on its card."""

    name: str
    cli: str
    at: QPointF  # its middle on the screen
    r: float
    lead: bool


class MemberCard(Painted):
    """One member. The crew hears what is asked of it: asked(what, value)."""

    asked = Signal(str, str)

    def __init__(self, crew: Crew) -> None:
        super().__init__(crew.ground)
        self.crew = crew
        self.member = teams.Member("member")
        self.note = ""
        self.model = "default"
        self.large = True
        self.inside = ""  # the place the keys are at, '' for the card as a whole
        self.open = ""  # the place whose list is open
        self.here = 1.0  # how far it has come when it is dealt
        self.turn, self.before, self.glad = 1.0, "", 0.0  # its head turning, the CLI it had till then, its smile
        self.away = False  # its head is on its way elsewhere
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.clicked.connect(self.pressed)
        self.tips = {"told": "What it is told: Ctrl+G", "out": "Out of the team: Del", "cli": "The CLI it runs on",
                     "last": "The folder that is its own: the others ask before they change it"}

    def show_member(self, member: teams.Member, note: str, model: str) -> None:
        self.member, self.note, self.model = member, note, model
        self.tips["last"] = (self.crew.advisor_tip if member.lead else
                             "The folder that is its own: the others ask before they change it")
        self.tips["card"] = "\n".join(part for part in (member.focus, note) if part)
        self.tell()
        self.update()

    def tell(self) -> None:
        """What a screen reader says of it: the member, or the place the keys are at."""
        m = self.member
        words = {"": ", ".join(part for part in (m.name, clis.label(m.cli), self.model, m.effort, m.focus, self.note)
                               if part),
                 "name": f"Name: {m.name}. Enter changes it", "area": f"What it does: {m.focus}. Enter changes it",
                 "cli": f"Runs on {clis.label(m.cli)}. Left and right change it",
                 "model": f"Model: {self.model}. Left and right change it, Enter lists them",
                 "effort": f"Effort: {m.effort or 'default'}. Left and right change it, Enter lists them",
                 "last": (f"Advisor: {self.crew.advisor}. Left and right change it" if m.lead else
                          f"Works in {m.owns or 'all of it'}. Enter changes it")}
        self.setAccessibleName(words[self.inside])

    # --- the keys and the pointer ---------------------------------------------------------------------------

    def pressed(self, key: str) -> None:
        """A click on a place: the place itself, or a value of it (cli=codex)."""
        self.setFocus()
        what, _, value = key.partition("=")
        if what in PLACES:
            self.go(what)
        if value:
            if what == "effort" and value == self.member.effort:
                value = ""  # the step it is on: your default again
            self.asked.emit(what, value)
        elif what != "card":
            self.asked.emit("open", what)

    def go(self, place: str) -> None:
        self.inside = place
        self.tell()
        self.update()

    def places(self) -> list[str]:
        """Up and down go through these: none that has nothing to turn."""
        return [p for p in PLACES if not (p == "effort" and self.member.cli != "claude")
                and not (p == "name" and self.member.lead)]

    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        self.crew.show_card(self)
        self.update()

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        if event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason):
            self.go("")
        self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key == Qt.Key.Key_Delete:
            if not event.isAutoRepeat():  # held down: this one alone
                self.asked.emit("open", "out")
        elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Insert):
            self.asked.emit("open", "add")
        elif event.matches(QKeySequence.StandardKey.Undo):
            self.crew.text.undo()
        elif event.matches(QKeySequence.StandardKey.Redo):
            self.crew.text.redo()
        elif key == Qt.Key.Key_F2:
            self.asked.emit("open", "name")
        elif not self.inside:
            ways = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
            if key in ways:
                self.crew.step(self, *ways[key])
            elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                self.go("area")
            else:
                super().keyPressEvent(event)
        elif key == Qt.Key.Key_Escape:
            self.go("")
        elif key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            there = self.places()
            self.go(there[(there.index(self.inside) + (1 if key == Qt.Key.Key_Down else -1)) % len(there)])
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self.asked.emit("turn", f"{self.inside}{'>' if key == Qt.Key.Key_Right else '<'}")
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.asked.emit("open", self.inside)
        else:
            super().keyPressEvent(event)

    # --- the picture ----------------------------------------------------------------------------------------

    def draw(self, p: QPainter) -> None:
        r, tint = QRectF(self.rect()), self.crew.tint
        if self.here <= 0:
            box(p, r, "", mixed(look.LINE, tint, .12).name(), 4, .7)
            return
        on = self.hasFocus() or self.open or self.crew.writes_on(self)
        lit = bool(on or self.underMouse())
        come = grown(self.here)
        alpha = clamp(self.here * 1.6)
        p.translate(0, 14 * (1 - come))
        box(p, r, mixed(look.CARD, tint, .13 if lit else .10).name(),
            self.crew.accent if on and not self.inside else mixed(look.LINE, tint, .55 if on else .30).name(), 4, alpha,
            1.4 if on else 1.0)
        self.spots["card"] = r
        (self.draw_large if self.large else self.draw_small)(p, r, tint, alpha, come, lit)
        if on and self.inside and self.inside in self.spots:
            box(p, self.spots[self.inside], "", self.crew.accent, 3, alpha, 1.4)

    def draw_head(self, p: QPainter, at: QPointF, r: float, tint: str, alpha: float, come: float) -> None:
        if not self.away:
            face(p, at, r * (.4 + .6 * come), self.before or self.member.cli, tint, f"{self.crew.team}/{self.member.name}",
                 self.crew.now, own=self.crew.owns.get(self.member.name), lead=self.member.lead, alpha=alpha, wide=self.turn, glad=self.glad)

    def draw_tools(self, p: QPainter, right: float, y: float, alpha: float) -> None:
        for key, x, sign in (("told", right - 36, lines), ("out", right - 16, cross)):
            spot = QRectF(x - 9, y - 9, 18, 18)
            self.spots[key] = spot
            if self.hot == key:
                box(p, spot, look.LIFTED, "", 3)
            sign(p, spot.center(), look.TEXT if self.hot == key else look.QUIET, alpha)

    def draw_name(self, p: QPainter, x: float, y: float, room: float, size: float, tint: str, alpha: float) -> None:
        wide = say(p, x, y, self.member.name, tint, size, True, room=room, alpha=alpha, cut=CUT.ElideMiddle)
        if not self.member.lead:
            self.spots["name"] = QRectF(x - 4, y - 10, wide + 8, 20)

    def last(self) -> tuple[str, str, bool]:
        """The place under the effort: the lead's advisor, or the folder a member has as its own."""
        if self.member.lead:
            return "Advisor", self.crew.advisor, self.crew.advisor == picks.NO_ADVISOR
        return "Works in", self.member.owns or "all of it", not self.member.owns

    def draw_large(self, p: QPainter, r: QRectF, tint: str, alpha: float, come: float, lit: bool) -> None:
        m = self.member
        self.draw_head(p, QPointF(33, 39), 20, tint, alpha, come)
        x, right, roomy = 62.0, r.right() - 10, r.height() > 246
        self.draw_name(p, x, 30, right - x - (40 if lit else 0), 11.4, tint, alpha)
        cli = clis.label(m.cli)
        say(p, x, 48, f"leads · {cli.split()[0]}" if m.lead else cli, look.QUIET, 8.8, alpha=alpha, room=right - x)
        if lit:
            self.draw_tools(p, r.right(), 18, alpha)
        y, most = (82, 2) if roomy else (70, 1)
        self.spots["area"] = QRectF(8, y - 11, r.width() - 16, 20 if most == 1 else 39)
        if self.hot == "area":
            box(p, self.spots["area"], mixed(look.CARD, tint, .2).name(), "", 3, alpha)
        for line in wrap(m.focus or "what is it to do?", 9.4, r.width() - 24, most):
            say(p, 12, y, line, look.TEXT if m.focus else look.QUIET, 9.4, alpha=alpha)
            y += 17
        y = r.bottom() - 132
        if self.note and roomy:
            say(p, 12, y - 13, f"▲ {self.note}", look.AMBER, 8.8, room=r.width() - 24, alpha=alpha)
        elif self.note:
            say(p, right - (40 if lit else 0), 48, "▲", look.AMBER, 8.8, right=True, alpha=alpha)
        among = self.crew.clis_for(m)
        wide = (r.width() - 24 - 4 * (len(among) - 1)) / len(among)
        self.spots["cli"] = QRectF(12, y, r.width() - 24, 28)
        for k, c in enumerate(among):
            b = QRectF(12 + k * (wide + 4), y, wide, 28)
            self.segment(p, f"cli={c}", b, c == m.cli, alpha)
            small_head(p, b.center(), 8, c, tint if c == m.cli else GREY_HEAD, alpha * (1 if c == m.cli else .8))
        line = QRectF(12, y + 33, r.width() - 24, 26)
        self.field(p, "model", line, "Model", self.model, alpha=alpha, quiet=not m.model and m.cli != "agy",
                   lit=self.open == "model")
        line = line.translated(0, 31)
        said = "med" if m.effort == "medium" and r.width() < 180 else m.effort or "default"
        bars = m.cli == "claude" and (8 + width("Effort", 9) + 10 + width(said, 9.4, bool(m.effort)) + 66
                                      <= line.width())  # no room for them: the word alone, and its list
        self.field(p, "effort", line, "Effort", "" if bars else said if m.cli == "claude" else "its own", alpha=alpha,
                   quiet=not m.effort or m.cli != "claude", arrow=m.cli == "claude" and not bars,
                   lit=self.open == "effort")
        if bars:
            middle = line.center().y()
            self.bars(p, "effort", line.right() - 60, middle, m.effort, tint, alpha=alpha)
            say(p, line.right() - 66, middle, said, look.TEXT if m.effort else look.QUIET, 9.4, bool(m.effort),
                alpha=alpha, right=True)
        name, value, quiet = self.last()
        self.field(p, "last", line.translated(0, 31), name, value, alpha=alpha, quiet=quiet, arrow=m.lead,
                   lit=self.open == "last")

    def draw_small(self, p: QPainter, r: QRectF, tint: str, alpha: float, come: float, lit: bool) -> None:
        m = self.member
        self.draw_head(p, QPointF(23, 26), 14, tint, alpha, come)
        x, right = 45.0, r.right() - 10
        self.draw_name(p, x, 17, right - x - (36 if lit else 16 if self.note else 0), 10.2, tint, alpha)
        if lit:
            self.draw_tools(p, r.right(), 11, alpha)
        elif self.note:
            say(p, right, 17, "▲", look.AMBER, 8.8, right=True, alpha=alpha)
        name, value, quiet = self.last()
        tail = "" if quiet and not lit else name.lower() + "…" if quiet else f"asks {value}" if m.lead else value
        wide = min(width(tail, 8.6), (right - x) * .45) if tail else 0.0
        if tail:
            spot = QRectF(right - wide - 5, 26, wide + 10, 18)
            self.spots["last"] = spot
            say(p, right, 35, tail, look.TEXT if self.hot == "last" else look.QUIET, 8.6, room=wide + 1, right=True,
                alpha=alpha, cut=CUT.ElideMiddle)
        self.spots["area"] = QRectF(x - 4, 26, right - x - wide - (6 if wide else 0) + 4, 18)
        if self.hot == "area":
            box(p, self.spots["area"], mixed(look.CARD, tint, .2).name(), "", 3, alpha)
        say(p, x, 35, m.focus or "what is it to do?", look.TEXT if m.focus else look.QUIET, 9,
            room=right - x - wide - (8 if wide else 0), alpha=alpha)
        y = r.bottom() - 32
        b = QRectF(8, y, 36, 24)
        self.spots["cli"] = b
        box(p, b, look.LIFTED if self.hot == "cli" or self.open == "cli" else FIELD, look.LINE, 3, alpha)
        small_head(p, QPointF(b.x() + 12, b.center().y()), 7, m.cli, tint, alpha)
        chevron(p, b.right() - 9, b.center().y())
        tight = r.width() < 196
        steps = 52 if tight else 62
        b = QRectF(b.right() + 4, y, r.right() - 12 - steps - b.right() - 4, 24)
        self.field(p, "model", b, "", self.model.partition(" (")[0], alpha=alpha, quiet=not m.model and m.cli != "agy",
                   lit=self.open == "model")
        b = QRectF(r.right() - 8 - steps, y, steps, 24)
        self.spots["effort"] = b
        box(p, b, FIELD, look.LINE, 3, alpha)
        self.bars(p, "effort", b.x() + 5, b.center().y(), m.effort, tint, alpha=alpha, tall=13,
                  step=9 if tight else 11, off=m.cli != "claude")


class AddCard(Painted):
    """The way in for one more."""

    def __init__(self, crew: Crew) -> None:
        super().__init__(crew.ground)
        self.crew = crew
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Add a member")
        self.tips = {"add": "One more: +"}

    def draw(self, p: QPainter) -> None:
        r, on = QRectF(self.rect()), self.hasFocus()
        self.spots["add"] = r
        lit = on or self.hot == "add"
        edge = self.crew.accent if on else mixed(look.LINE, self.crew.tint, .6 if lit else .35).name()
        p.setPen(QPen(QColor(edge), 1.2, Qt.PenStyle.DashLine))
        p.setBrush(tinted(self.crew.tint, 14 if lit else 0))
        p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 4, 4)
        c = r.center()
        p.setPen(QPen(QColor(look.TEXT if lit else look.QUIET), 1.6))
        p.drawLine(c + QPointF(-6, 0), c + QPointF(6, 0))
        p.drawLine(c + QPointF(0, -6), c + QPointF(0, 6))

    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        self.crew.show_card(self)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        ways = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        if event.key() in ways:
            self.crew.step(self, *ways[event.key()])
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space, Qt.Key.Key_Plus, Qt.Key.Key_Insert):
            self.clicked.emit("add")
        else:
            super().keyPressEvent(event)


class LaterCard(Painted):
    """Where the lead picks the members itself: how many at the most (1 to 9), left and right or - and +."""

    changed = Signal(int)

    def __init__(self, crew: Crew) -> None:
        super().__init__(crew.ground)
        self.crew, self.most = crew, teams.DECIDE_MOST
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.clicked.connect(lambda key: self.turn({"less": -1, "more": 1}.get(key, 0)))
        self.show_most(self.most)

    def show_most(self, most: int) -> None:
        self.most = most
        self.setAccessibleName(f"The lead picks the members: at most {most}. Left and right change it")
        self.update()

    def turn(self, by: int) -> None:
        self.setFocus()
        most = max(1, min(9, self.most + by))
        if most != self.most:
            self.show_most(most)
            self.changed.emit(most)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Minus) and not (key == Qt.Key.Key_Left and self.most <= 1):
            self.turn(-1)
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_Plus):
            self.turn(1)
        elif Qt.Key.Key_1 <= key <= Qt.Key.Key_9:
            self.turn(key - Qt.Key.Key_0 - self.most)
        elif key == Qt.Key.Key_Left:
            self.crew.step(self, -1, 0)
        else:
            super().keyPressEvent(event)

    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        self.crew.show_card(self)

    def draw(self, p: QPainter) -> None:
        r, tint = QRectF(self.rect()), self.crew.tint
        p.setPen(QPen(QColor(self.crew.accent if self.hasFocus() else mixed(look.LINE, tint, .35).name()), 1.2,
                      Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 4, 4)
        c, y = r.center(), r.center().y() - 34
        step = min(46.0, (r.width() - 40) / 9)
        for i in range(self.most):
            small_head(p, QPointF(c.x() + (i - (self.most - 1) / 2) * step, y), min(16.0, step * .38), "claude", tint, .45)
        y += 42
        words = f"at most {self.most}"
        wide = width(words, 11.4, True)
        say(p, c.x(), y, words, look.TEXT, 11.4, True, centre=True)
        for key, x, sign in (("less", c.x() - wide / 2 - 26, "−"), ("more", c.x() + wide / 2 + 26, "+")):
            b = QRectF(x - 13, y - 13, 26, 26)
            say(p, x, y, sign, self.segment(p, key, b, False), 11, True, centre=True)
        say(p, c.x(), y + 28, "the lead reads the goal and picks them itself", look.QUIET, 9.2, centre=True,
            room=r.width() - 24)


class Crew(QScrollArea):
    """The cards over a line-up's text. text: the box that holds it, shown or not."""

    told = Signal(str)  # what this member is told is asked for (Ctrl+G)
    said = Signal(str)  # a word for the window's foot
    read = Signal()  # the text was read anew
    advisor_changed = Signal(str)
    most_changed = Signal(int)

    def __init__(self, text: QPlainTextEdit, accent: str, tint: str) -> None:
        super().__init__()
        self.text, self.accent, self.tint = text, accent, tint
        self.now: float | None = None  # the clock of what moves; None: it all stands still
        self.moves: Moves | None = None  # the window's
        self.team, self.joins = "", False  # its name, and whether they join one at work
        self.owns: dict[str, facemarks.Own] = {}  # each one's marks, as it will have them in Space
        self.by_hand = False  # the text is being written from a card: nothing is dealt anew
        self.lead_ok = True
        self.deciding = False
        self.advisor, self.advisor_tip = picks.NO_ADVISOR, "A stronger model the lead asks at the turns that matter"
        self.kept: dict[tuple[str, str], tuple[str, str]] = {}  # a member's model and effort on a CLI it left
        self.parts: list[lineup.Piece] = []
        self.cards: list[MemberCard] = []
        self.writing: QLineEdit | QPlainTextEdit | None = None
        self.writes: MemberCard | None = None
        self.listed: PickList | None = None
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet(
            "QScrollArea { background:transparent; } QScrollBar:vertical { background:transparent; width:6px; }"
            f" QScrollBar::handle:vertical {{ background:{look.EDGE_STRONG}; border-radius:2px; min-height:24px; }}"
            " QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }")
        self.ground = QWidget()
        self.ground.setObjectName("crew-ground")
        self.ground.setStyleSheet("QWidget#crew-ground { background:transparent; }")
        self.setWidget(self.ground)
        self.viewport().setAutoFillBackground(False)
        self.add_card = AddCard(self)
        self.add_card.clicked.connect(lambda _key: self.add())
        self.later = LaterCard(self)
        self.later.changed.connect(self.most_changed)
        self.later.hide()
        text.textChanged.connect(self.read_text)
        self.read_text()

    # --- the text, read and written -------------------------------------------------------------------------

    def read_text(self) -> None:
        """The text into the cards: each keeps its place, and the keys stay where they are."""
        ran_on = {card.member.name: card.member.cli for card in self.cards}
        writes, listed = self.writes, self.listed
        written, lists = writes.member.name if writes else "", listed.back.member if listed else None
        self.parts = lineup.pieces(self.text.toPlainText(), self.lead_ok)
        shown = sorted((part for part in self.parts if part.member), key=lambda part: not part.member.lead)
        while len(self.cards) < len(shown):
            card = MemberCard(self)
            card.asked.connect(lambda what, value, card=card: self.asked(card, what, value))
            self.cards.append(card)
            card.show()
        gone = self.cards[len(shown):]
        del self.cards[len(shown):]
        had = any(card.hasFocus() for card in gone)
        for card, part in zip(self.cards, shown, strict=True):
            card.large = len(shown) <= LARGE
            card.show_member(part.member, part.note, model_called(part.member))
        # What is being typed or picked on a card is for the member it had: never for another that has it now.
        if writes is not None and writes is self.writes and (writes in gone or writes.member.name != written):
            self.stop_writing(keep=False)
        if listed is not None and listed is self.listed and (listed.back in gone or listed.back.member != lists):
            listed.shut()
        for card in gone:
            if self.moves is not None:
                self.moves.settle(card)  # it is not there to be moved any further
            card.hide()
            card.deleteLater()
        if had:
            (self.cards[-1] if self.cards else self.add_card).setFocus()
        self.hand_marks()
        self.arrange()
        self.show_changes(ran_on)
        self.read.emit()

    def set_team(self, name: str, joins: bool = False) -> None:
        if (name, joins) != (self.team, self.joins):
            self.team, self.joins = name, joins
            self.hand_marks()

    def hand_marks(self) -> None:
        """Every head's marks, by the order they join in: those of a team at work were there before."""
        there = facemarks.BOOK.teams.get(self.team, ("", []))[1] if self.joins else []
        names = [card.member.name for card in self.cards]
        given = facemarks.handed(f"{self.team}/{who}" for who in [*there, *(n for n in names if n not in there)])
        self.owns = {name: given[f"{self.team}/{name}"] for name in names}
        for card in self.cards:
            card.update()

    def heads(self) -> list[Head]:
        """The heads in sight, where they stand on the screen."""
        out = []
        for card in self.cards:
            at, r = (QPointF(33, 39), 20.0) if card.large else (QPointF(23, 26), 14.0)
            if card.visibleRegion().contains(at.toPoint()):
                out.append(Head(card.member.name, card.member.cli, card.mapToGlobal(at), r, card.member.lead))
        return out

    def show_changes(self, ran_on: dict[str, str]) -> None:
        """New members are dealt, one after the other, and one on another CLI turns its head to it."""
        if self.moves is None or not self.isVisible():
            return
        late = 0.0
        for card in self.cards:
            before = ran_on.get(card.member.name)
            if before is None and not self.by_hand:
                self.deal(card, late)
            elif before is not None and before != card.member.cli:
                self.turn_over(card, before, late)
            else:
                continue
            late += APART

    def deal(self, card: MemberCard, late: float = 0.0) -> None:
        def step(u: float) -> None:
            card.here = u
            card.update()

        if self.moves is not None:
            self.moves.run(card, DEALT, step, late)

    def deal_all(self) -> None:
        for i, card in enumerate(self.cards):
            self.deal(card, i * APART / 2)

    def turn_over(self, card: MemberCard, before: str, late: float = 0.0) -> None:
        def step(u: float) -> None:
            turned(card, before, u)

        if self.moves is not None:
            self.moves.run(card, TURNED, step, late)

    def set_lead_ok(self, ok: bool) -> None:
        if ok != self.lead_ok:
            self.lead_ok = ok
            self.read_text()

    def set_deciding(self, on: bool, most: int) -> None:
        """The line-up the lead makes itself: how many it may add stands beside it."""
        self.later.show_most(max(1, min(9, most)))
        if on != self.deciding:
            self.deciding = on
            self.arrange()

    def set_advisor(self, advisor: str, tip: str) -> None:
        self.advisor, self.advisor_tip = advisor, tip
        for card in self.cards:
            if card.member.lead:
                card.tips["last"] = tip
                card.tell()
                card.update()

    def aside(self) -> str:
        """What the text holds that no card shows, '' for nothing."""
        without = [part.note for part in self.parts if part.member is None]
        if not without:
            return ""
        return f"{len(without)} line{'s' * (len(without) != 1)} without a card: {', '.join(dict.fromkeys(without))}"

    def part_of(self, card: MemberCard) -> lineup.Piece | None:
        return next((part for part in self.parts if part.member and part.member.name == card.member.name), None)

    def write(self, edit: lineup.Edit) -> None:
        """An edit into the box, as one step of its undo."""
        cursor = QTextCursor(self.text.document())
        cursor.setPosition(edit.start)
        cursor.setPosition(edit.end, QTextCursor.MoveMode.KeepAnchor)
        self.by_hand = True
        cursor.insertText(edit.new)
        self.by_hand = False

    def change(self, card: MemberCard, **what: str) -> None:
        part = self.part_of(card)
        if part is not None:
            edit = lineup.changed(self.text.toPlainText(), part, **what)
            if edit.new != self.text.toPlainText()[edit.start:edit.end]:
                self.write(edit)

    # --- what a card asks -----------------------------------------------------------------------------------

    def clis_for(self, member: teams.Member) -> list[str]:
        """The CLIs to pick from: those in use, and the one it has."""
        return [cli for cli in clis.CLIS if cli in teams.TEAM_CLIS and (cli in clis.enabled() or cli == member.cli)]

    def asked(self, card: MemberCard, what: str, value: str) -> None:
        if what == "open":
            self.opened(card, value)
        elif what == "turn":
            self.turned(card, value[:-1], 1 if value.endswith(">") else -1)
        elif what == "cli":
            self.put_on(card, value)
        else:
            self.change(card, **{what: value})

    def put_on(self, card: MemberCard, cli: str) -> None:
        """Another CLI: its own model and effort there when it had them, else that CLI's default."""
        m = card.member
        if cli == m.cli:
            return
        self.kept[m.name, m.cli] = m.model, m.effort
        model, effort = self.kept.get((m.name, cli), ("", ""))
        self.change(card, **lineup.on_cli(m, cli), model=model, effort=effort)

    def turned(self, card: MemberCard, place: str, by: int) -> None:
        """Left and right on a place of a card."""
        m = card.member

        def after(values: list[str], now: str) -> str:
            return values[(values.index(now) + by) % len(values)] if now in values else values[0]

        if place == "cli":
            self.put_on(card, after(self.clis_for(m), m.cli))
        elif place == "model":
            self.change(card, model=after([value for value, _, _ in model_rows(m) if value != OTHER], m.model))
        elif place == "effort":
            values = ["", *picks.EFFORTS]
            self.change(card, effort=values[max(0, min(len(values) - 1, values.index(m.effort) + by))])
        elif place == "last" and m.lead:
            self.advisor_changed.emit(after([picks.NO_ADVISOR, *picks.ADVISORS], self.advisor))

    def opened(self, card: MemberCard, place: str) -> None:
        """Enter, or a click, on a place of a card."""
        m = card.member
        if place == "out":
            self.take_out(card)
        elif place == "add":
            self.add()
        elif place == "told":
            self.told.emit(m.name)
        elif place == "area":
            self.write_in(card, place, m.focus, "what is it to do?", lambda words: self.change(card, area=words))
        elif place == "name" and not m.lead:
            self.write_in(card, place, m.name, "its name", lambda words: self.rename(card, words))
        elif place == "last" and not m.lead:
            self.write_in(card, place, m.owns, "a folder, as src/api", lambda words: self.change(card, owns=words))
        elif place == "last":
            self.list_under(card, place, [(value, value, picks.ADVISOR_WORDS[value])
                                          for value in (picks.NO_ADVISOR, *picks.ADVISORS)], self.advisor,
                            self.advisor_changed.emit)
        elif place == "cli" and not card.large:
            self.list_under(card, place, [(cli, clis.label(cli), "") for cli in self.clis_for(m)], m.cli,
                            lambda cli: self.put_on(card, cli))
        elif place == "model":
            self.list_under(card, place, model_rows(m), m.model, lambda model: self.pick_model(card, model))
        elif place == "effort" and m.cli == "claude":
            self.list_under(card, place, [("", "default", picks.EFFORT_WORDS[picks.DEFAULT]),
                                          *((value, value, picks.EFFORT_WORDS[value]) for value in picks.EFFORTS)],
                            m.effort, lambda effort: self.change(card, effort=effort))

    def pick_model(self, card: MemberCard, model: str) -> None:
        if model != OTHER:
            self.change(card, model=model)
            return

        def named(words: str) -> None:
            word = words.strip().lstrip("@")
            if word and not (picks.TAG.fullmatch(f"@{word}") and lineup.kind_of(word) == "model"):
                self.said.emit(f"{word} is no model's name.")
            else:
                self.change(card, model=word)

        self.write_in(card, "model", card.member.model, "claude-opus-5-6, say" if card.member.cli == "claude" else
                      "a model Codex runs", named)

    def rename(self, card: MemberCard, words: str) -> None:
        part = self.part_of(card)
        wrong = lineup.problem(self.text.toPlainText(), part, words, self.lead_ok) if part else ""
        if wrong:
            self.said.emit(f"It keeps its name: {wrong}.")
            return
        new = teams.clean(words)
        for (name, cli), pick in list(self.kept.items()):
            if name == card.member.name:
                self.kept[new, cli] = pick
        self.change(card, name=new)

    def take_out(self, card: MemberCard) -> None:
        part = self.part_of(card)
        if part is not None:
            self.write(lineup.without(self.text.toPlainText(), part))
            self.said.emit(f"{part.member.name} is out. Ctrl+Z on a card brings it back.")

    def add(self) -> None:
        """One more, its name to be written over at once."""
        edit, name = lineup.added(self.text.toPlainText(), self.lead_ok)
        self.write(edit)
        card = next((card for card in self.cards if card.member.name == name), None)
        if card is not None:
            card.setFocus()
            self.opened(card, "name")

    # --- a line to type in, and a list, over a card ---------------------------------------------------------

    def writes_on(self, card: MemberCard) -> bool:
        return self.writes is card

    def write_in(self, card: MemberCard, place: str, words: str, hint: str, then: Callable[[str], None]) -> None:
        """The place as a line to type in: Enter, or going elsewhere, keeps it; Esc leaves it as it was."""
        self.stop_writing(keep=True)
        if self.moves is not None:
            self.moves.settle(card)
        if place not in card.spots:
            card.grab()  # not painted yet: its places are known once it is
        spot = card.spots.get(place) or card.spots["area"]
        at = QRectF(spot)
        if place == "area":  # over what stands under it, for room
            at = QRectF(8, spot.y() - 3, card.width() - 16, 62 if card.large else min(46, card.height() - 30))
        elif place in ("name", "last") and not card.large:
            at = QRectF(card.spots["area"].x(), spot.y() - 3, card.width() - card.spots["area"].x() - 8, 24)
        elif place == "name":
            at = QRectF(spot.x(), spot.y() - 3, card.width() - spot.x() - 8, 26)
        box_: QLineEdit | QPlainTextEdit = QPlainTextEdit(card) if place == "area" else QLineEdit(card)
        if isinstance(box_, QPlainTextEdit):
            box_.setPlainText(words)
            box_.selectAll()
            box_.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            box_.document().setDocumentMargin(3)
        else:
            box_.setText(words)
            box_.selectAll()
        box_.setPlaceholderText(hint)
        box_.setAccessibleName({"area": "What it does", "name": "Its name", "last": "Its folder"}.get(place, "Its model"))
        box_.setFont(look.ui_font(9.4))
        box_.setStyleSheet(f"color:{look.TEXT}; background:{look.GROUND}; border:1px solid {self.accent};"
                           f" border-radius:{look.RADIUS_SMALL}px; padding:{'0' if place == 'area' else '0 5px'};")
        box_.setGeometry(at.toRect())
        self.writing, self.writes, self._then = box_, card, then
        card.go(place)
        box_.installEventFilter(self)
        box_.show()
        box_.setFocus()

    def stop_writing(self, keep: bool) -> None:
        box_, card = self.writing, self.writes
        if box_ is None or card is None:
            return
        self.writing = self.writes = None
        box_.removeEventFilter(self)
        words = box_.toPlainText() if isinstance(box_, QPlainTextEdit) else box_.text()
        had = box_.hasFocus()
        box_.hide()
        box_.deleteLater()
        if had:
            card.setFocus()
        card.update()
        if keep:
            self._then(words)

    def eventFilter(self, watched: Any, event: QEvent) -> bool:
        if watched is self.writing:
            if event.type() == QEvent.Type.FocusOut:
                if event.reason() not in (Qt.FocusReason.PopupFocusReason, Qt.FocusReason.ActiveWindowFocusReason):
                    self.stop_writing(keep=True)
            elif event.type() == QEvent.Type.ShortcutOverride and event.key() == Qt.Key.Key_Escape:
                event.accept()
                return True
            elif event.type() == QEvent.Type.KeyPress:
                if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    self.stop_writing(keep=True)
                    return True
                if event.key() == Qt.Key.Key_Escape:
                    self.stop_writing(keep=False)
                    return True
                if event.key() == Qt.Key.Key_Tab:  # on to the next thing to say of it
                    card, place = self.writes, self.writes.inside
                    self.stop_writing(keep=True)
                    if place == "name":
                        self.opened(card, "area")
                    return True
        return super().eventFilter(watched, event)

    def list_under(self, card: MemberCard, place: str, rows: list[tuple[str, str, str]], now: str,
                   then: Callable[[str], None]) -> None:
        self.stop_writing(keep=True)
        if self.moves is not None:
            self.moves.settle(card)
        if place not in card.spots:
            card.grab()
        over = self.window()
        spot = card.spots.get(place) or card.spots["area"]
        corner = card.mapTo(over, QPoint(0, 0))
        card.go(place)
        card.open = place
        self.listed = PickList(over, spot.translated(QPointF(corner)), rows, now, self.accent, back=card)
        self.listed.gone.connect(lambda: self.list_gone(card))
        self.listed.picked.connect(then)

    def list_gone(self, card: MemberCard) -> None:
        self.listed = None
        card.open = ""
        card.update()

    # --- where the cards stand ------------------------------------------------------------------------------

    def row(self) -> list[Painted]:
        """The cards the arrows go over, in their order."""
        return [*self.cards, *([self.later] if self.deciding else []), self.add_card]

    def step(self, card: Painted, dx: int, dy: int) -> None:
        cards = self.row()
        large = len(self.cards) <= LARGE
        at = cards.index(card) + dx + dy * (1 if large else 4)
        if 0 <= at < len(cards):
            cards[at].setFocus()
        elif dy > 0 and not large and cards.index(card) // 4 < (len(cards) - 1) // 4:
            cards[-1].setFocus()

    def show_card(self, card: Painted) -> None:
        self.ensureWidgetVisible(card, 0, GAP)

    def tick(self, now: float) -> None:
        """The faces' clock: they breathe and look about."""
        self.now = now
        for card in self.cards:
            card.update()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.arrange()

    def arrange(self) -> None:
        """Four large cards at the most beside each other, or small ones four to a row, and the way in for one more."""
        room, tall, n = self.width(), self.height(), len(self.cards)
        large = n <= LARGE
        rows = 1 if large else math.ceil(n / 4)

        def fits(least: float, most: float) -> float:
            return min(most, max(least, (tall - GAP * (rows - 1)) / rows))

        high = math.floor(fits(LEAST, HIGH) if large else fits(SMALL_LEAST, SMALL))
        below = not large and n % 4 == 0  # a whole row: one more stands beside it, slim
        whole = rows * high + GAP * (rows - 1)
        room -= 8 if whole > tall else 0
        wide = (room - SLIM - 4 * GAP) / 4 if large or below else (room - 3 * GAP) / 4

        def put(card: QWidget, i: int, width_: float, x: float | None = None) -> None:
            left = i % 4 * (wide + GAP) if x is None else x
            card.setGeometry(round(left), i // 4 * (high + GAP), round(left + width_) - round(left), high)

        for i, card in enumerate(self.cards):
            put(card, i, wide)
        self.later.setVisible(self.deciding)
        if self.deciding:
            put(self.later, n, 2 * wide + GAP)
            self.add_card.setGeometry(round((n + 2) * (wide + GAP)), 0, SLIM, high)
        elif large:
            self.add_card.setGeometry(round(n * (wide + GAP)), 0, SLIM, high)
        elif below:
            put(self.add_card, n - 1, SLIM, room - SLIM)
        else:
            put(self.add_card, n, wide)
        self.ground.resize(self.width(), max(whole, 1))
        for one, two in pairwise(self.row()):
            QWidget.setTabOrder(one, two)
