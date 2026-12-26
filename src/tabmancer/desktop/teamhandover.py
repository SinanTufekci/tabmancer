"""h twice on a team in the window: the handover its lead wrote, and the line-up it suggests for the team's next
generation, both in sight, and who goes on with what as that line-up is changed. In the small windows' frame (house);
what the line-up still needs and the cap's words are the terminal dashboard's (handoverwords). The dialog only asks:
Ctrl+S answers (the line-up, the cap) and the window's engine starts the new generation (Engine.team_start); Esc
answers None and the team stays closed (h again shows this again)."""

from __future__ import annotations

from collections.abc import Callable
from html import escape
from pathlib import PureWindowsPath

from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from .. import handoverwords, picks, teams
from ..newforms import CAP_SHORT
from ..rolewords import runs_on
from . import look
from .graphspace import TINTS
from .house import FACE_WIDE, GAP, Card, Cell, Col, Face, Field, House, Line, Pick, Rows, page, words

KEYS = "Tab next box · ←→ context · not now: h shows this again"
SHAPE = "name: what it does [its folder] @CLI @model @effort"  # a line of the line-up (teams.parse_members)
LINEUP_LINES, LINES_MOST = 6, 9  # of the line-up in sight, at the least and at the most: it is the part to change
ROWS, ROWS_LEAST = 4, 3  # who goes on in sight; on a small screen
READ = "#c9c9d0"  # the handover's words


def as_page(text: str) -> str:
    """The lead's words as a page: its headings bold, its points with a dot, a line as a line; never markup of theirs."""
    out, apart = [], False
    for line in text.split("\n"):
        said = line.strip()
        inset = 12 * ((len(line) - len(line.lstrip())) // 2)
        if not said:
            apart = bool(out)
        elif said.startswith("#") and said.lstrip("#").startswith(" "):
            out.append(f'<p style="margin:{10 if out else 0}px 0 3px 0; font-weight:600; color:{look.TEXT};">'
                       f'{escape(said.lstrip("#").strip())}</p>')
            apart = False
        else:
            point = said[:2] in ("- ", "* ")
            hang = f"margin:{6 if apart else 0}px 0 3px {inset + (12 if point else 0)}px;"
            hang += " text-indent:-10px;" if point else ""
            out.append(f'<p style="{hang} color:{READ}; white-space:pre-wrap;">'
                       f'{"·&nbsp;&nbsp;" + escape(said[2:]) if point else escape(said)}</p>')
            apart = False
    return "".join(out)


class Going(Rows):
    """Who goes on: with the same room however many they are, so that nothing moves while the line-up is written."""

    def show_most(self, most: int) -> None:
        self.setFixedHeight(most * self.TWO_LINES + 2)
        self.scrollTo(self.currentIndex())


class TeamHandoverDialog(House):
    """The handover (to read), the line-up (one member a line, as `tabmancer team new` takes them: yours to change),
    who goes on by it, and the context cap the members start under. Ctrl+S calls then with (the line-up, the cap),
    unless the line-up still needs something (said at the foot; the dialog stays); Esc, or closing it, calls then with
    None. Once, however it closes."""

    def __init__(self, parent: QWidget, team: teams.Team, written: str, lineup: str, suggested: bool,
                 then: Callable[[tuple[str, str] | None], None], accent: str, tint: str = TINTS[3]) -> None:
        super().__init__(parent, "Hand the team over",
                         f"{team.name} starts again under its name: a fresh lead with this handover, fresh members",
                         bit="carry", wide=1060, accent=accent)
        self.team, self.then, self.tint, self.answered, self.syncing = team, then, tint, False, False
        self.setWindowTitle(f"Hand the team over · {team.name}")
        body = QHBoxLayout()
        body.setSpacing(GAP)
        self.body.addLayout(body, 1)
        handed = Card("The handover", "the lead wrote it for the next one")
        self.text = handed.add(page(as_page(written), html=True), 1)
        self.text.setMinimumHeight(200)
        body.addWidget(handed, 9)
        side = QVBoxLayout()
        side.setSpacing(GAP)
        body.addLayout(side, 11)
        lined = Card("Line-up", "the lead's suggestion, yours to change" if suggested
                     else "as it was: the lead suggested none; yours to change")
        self.lineup = lined.add(page(lineup, edit=True, mono=True, accent=accent), 1)
        line = self.lineup.fontMetrics().lineSpacing()
        shown = min(max(LINEUP_LINES, lineup.count("\n") + 2), LINES_MOST)
        self.lineup.setMinimumHeight(LINEUP_LINES * line + 20)  # and its edges
        self.lineup.setMaximumHeight(shown * line + 20)
        shape = lined.add(words(SHAPE, look.DIM, 9))
        shape.setContentsMargins(9, 1, 9, 3)
        side.addWidget(lined)
        going = Card("Who goes on")
        self.rows = going.rows(Going((Col(), Col("runs with", 190)), accent, most=ROWS), FACE_WIDE)
        going.box.addStretch(1)  # what is over goes under its rows
        side.addWidget(going, 1)
        under = Card()
        own = [team.cap] if team.cap and team.cap not in (*picks.CAPS, picks.NO_CAP) else []
        self.cap = Pick([(cap, CAP_SHORT.get(cap, cap)) for cap in (*own, *picks.CAPS, picks.NO_CAP)],
                        team.cap or picks.default_cap(), accent)
        self.under = under.add(Field("Context", self.cap, wide=70))
        side.addWidget(under)
        self.cancel_btn = self.act("Not now", "Esc", do=self.reject)
        self.start_btn = self.act("Start the new team", "Ctrl+S", "start", do=self.start)
        QWidget.setTabOrder(self.lineup, self.rows)
        QWidget.setTabOrder(self.rows, self.cap)
        QWidget.setTabOrder(self.cap, self.text)
        self.lineup.textChanged.connect(self.show_who)
        self.lineup.cursorPositionChanged.connect(self.to_row)
        self.rows.picked.connect(self.to_line)
        self.cap.changed.connect(self.show_who)
        QShortcut(QKeySequence("Ctrl+S"), self, self.start)
        self.finished.connect(self.closed)
        self.finished.connect(self.deleteLater)
        self.show_who()
        self.lineup.setFocus()  # the line-up is the part to change

    def give_way(self) -> bool:
        """On a small screen a row less in sight."""
        if self.rows.most <= ROWS_LEAST:
            return False
        self.rows.most -= 1
        self.rows.show_most(self.rows.most)
        return True

    def members(self) -> list[teams.Member]:
        """The line-up's members, the lead left out (it goes on as it was)."""
        return [m for m in teams.parse_members(self.lineup.toPlainText()) if m.name != self.lead_name()]

    def lead_name(self) -> str:
        return self.team.lead.name if self.team.lead is not None else teams.LEAD

    def problems(self) -> list[str]:
        return handoverwords.lineup_problems(self.team, self.members())

    def show_who(self) -> None:
        """Who goes on by the line-up as it is now, under what, and what Ctrl+S does."""
        others, problems = self.members(), self.problems()
        lead = self.team.lead or teams.Member(teams.LEAD, lead=True)
        lines = [self.line(lead, "goes on as it was: starts with the handover, hands out the work")]
        lines += [self.line(m, m.focus or "what the lead gives it") for m in others]
        self.syncing = True  # rows filled anew pick by themselves: that is no wish to go to a line
        self.rows.fill(lines)
        self.syncing = False
        self.to_row()
        self.under.say(handoverwords.cap_words(self.cap.value))
        if problems:
            self.tell(f"Still needed: {'; '.join(problems)}.", look.AMBER, KEYS)
        else:
            self.tell(f"{self.opens(len(others))} The old sessions stay, and can be opened again.", look.GREEN, KEYS)

    def line(self, m: teams.Member, does: str) -> Line:
        face = Face(m.cli, self.tint, "working" if m.lead else "idle", m.lead, f"{self.team.name}/{m.name}")
        return Line(m.name, (Cell(m.name, bold=True), Cell(runs_on(m), look.QUIET)), sub=does, face=face)

    def opens(self, others: int) -> str:
        where = PureWindowsPath(self.team.cwd).name or self.team.cwd
        if others and self.team.background:
            return f"Opens the lead's tab in {where}, and starts {others} in the background."
        return f"Opens {others + 1} tab{'s' if others else ''} in {where}."

    def named(self, line: str) -> str:
        return next((m.name for m in teams.parse_members(line, lead_ok=True)), "")

    def to_row(self) -> None:
        """The line being written is that member's row."""
        if not self.syncing:
            self.syncing = True
            self.rows.go_to(self.named(self.lineup.textCursor().block().text()))
            self.syncing = False

    def to_line(self, name: str) -> None:
        """A row picked: the line that says it, to change."""
        block = self.lineup.document().begin()
        while not self.syncing and block.isValid():
            if self.named(block.text()) == name:
                self.syncing = True
                self.lineup.setTextCursor(QTextCursor(block))
                self.syncing = False
                return
            block = block.next()

    def start(self) -> None:
        """Ctrl+S: the new generation, unless its line-up still needs something (the foot says what; it stays)."""
        if self.problems():
            self.lineup.setFocus()
            return
        self.answer(("\n".join(m.line() for m in self.members()), self.cap.value))

    def answer(self, given: tuple[str, str] | None) -> None:
        if self.answered:
            return
        self.answered = True
        if given is not None:
            self.accept()
        self.then(given)

    def closed(self) -> None:
        """Esc, or closed another way: not now (then with None), unless it was answered."""
        self.answer(None)
