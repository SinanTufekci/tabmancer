"""a, g and Delete team… on a team in the window, each in the small windows' frame (house.House); the answer goes to the
team keys (teamkeys.TeamKeys, the terminal's one copy). a asks for new members, one a line, and shows them as they would
come (AddMembersDialog); g shows the team's goal in a box of several lines, its lines kept (GoalDialog). In both Ctrl+S
does it, Enter is a new line and Esc leaves the team as it is.

d (twice) and H ask nothing: the window calls TeamKeys.remove / changed and TeamKeys.hand_over itself.

Delete team… (a team card's menu, the drawer's button, the palette) lists the saved teams, the picked one first in view:
d (or Delete) twice deletes the one picked (TeamKeys.delete), its sessions kept (DeleteTeamDialog).

The team keys come from a callable (the window's front builds a TeamKeys on each call, its presses kept in the engine's
state), and the members as they are when the answer comes: a dialog stays open while the window reads the sessions again."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QFontMetricsF, QKeyEvent, QPainter, QShowEvent, QTextCursor
from PySide6.QtWidgets import QAbstractItemView, QWidget

from .. import clis, teamforms, teamkeys, teams
from ..config import UI_TRIES
from ..sessions import Session
from . import look, panelparts
from .crewcards import model_called
from .house import Card, Cell, Col, Face, House, Line, Rows, Twice, box, page, say, words

Members = Callable[[], dict[str, Session | None]]
Keys = Callable[[], teamkeys.TeamKeys]
Crew = Iterable[panelparts.Face]  # a team's faces, as Space has them (panelpeople.faces_for)
HOW = "name: what it does [its folder] @CLI @model @effort"
GREY = "#8d8d98"  # a team's faces where Space has no colour for it


def together(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def short(name: str) -> str:
    """A name, short enough for a button."""
    return name if len(name) <= 22 else name[:21] + "…"


def runs_with(member: teams.Member) -> str:
    """'Antigravity · Neon', 'Claude Code · sonnet · high'."""
    model = model_called(member)
    return " · ".join([clis.label(member.cli), "its own default" if model == "default" else model,
                       *([member.effort] if member.effort else [])])


class CrewRow(QWidget):
    """A team's faces side by side with their names, those who join now on a raised tile."""

    HIGH, DOWN, WIDE = 59, 62, 74.0

    def __init__(self, crew: Crew) -> None:
        super().__init__()
        self.crew, self.new = list(crew), list[panelparts.Face]()
        self.fit()

    def join(self, new: Crew) -> None:
        self.new = list(new)
        self.fit()
        self.update()

    def places(self) -> list[tuple[panelparts.Face, QRectF, bool]]:
        everyone = [*((face, False) for face in self.crew), *((face, True) for face in self.new)]
        per = max(1, int(self.width() // self.WIDE))
        wide = self.width() / per if len(everyone) > per else self.WIDE
        return [(face, QRectF(i % per * wide, i // per * self.DOWN, wide - 3, self.HIGH), new)
                for i, (face, new) in enumerate(everyone)]

    def fit(self) -> None:
        places = self.places()
        self.setFixedHeight(round(places[-1][1].bottom()) + 2 if places else 0)

    def resizeEvent(self, _event) -> None:
        self.fit()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for face, r, new in self.places():
            if new:
                box(p, r, look.LIFTED, look.EDGE_STRONG, look.RADIUS_SMALL)
            panelparts.draw_face(p, face, QPointF(r.center().x(), r.y() + 25), 12.5, ring=not new)
            name = QFontMetricsF(look.ui_font(9)).horizontalAdvance(face.name)
            say(p, r.center().x() - min(r.width() - 4, name) / 2, r.bottom() - 10, face.name,
                look.TEXT if new else look.QUIET, 9, room=r.width() - 4)
        p.end()


class TeamHouse(House):
    """A window about one team: its faces under the title, a box to type in, Ctrl+S to do it (go)."""

    def __init__(self, parent: QWidget, title: str, team: str, crew: Crew, accent: str, bit: str) -> None:
        super().__init__(parent, title, team, bit=bit, wide=680, accent=accent)
        self.setWindowTitle(teamforms.team_title(title, team))
        self.answered = False
        self.crew = CrewRow(crew)
        if self.crew.crew:
            self.add(Card()).add(self.crew)
        self.finished.connect(self.deleteLater)

    def buttons(self, start: str) -> None:
        self.act("Cancel", "Esc", do=self.reject)
        self.go = self.act(start, "Ctrl+S", "start", do=self.answer)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_S and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            self.answer()
        else:
            super().keyPressEvent(event)

    def answer(self) -> None:
        """The answer given, once."""
        if self.answered or not self.go.isEnabled():
            return
        self.answered = True
        self.accept()
        self.give()

    def give(self) -> None:
        raise NotImplementedError


class AddMembersDialog(TeamHouse):
    """a: new members, one a line (several on one with ;), and under them how each comes: its face, its part, what it
    runs with; one that is on the team already, or for whom the team has no room, is shown as left out. Says them (named)."""

    named = Signal(str)

    def __init__(self, parent: QWidget, accent: str, team: teams.Team, at_work: bool = True, crew: Crew = ()) -> None:
        super().__init__(parent, teamforms.ADD_TITLE, team.name, crew, accent, "wave")
        self.team, self.at_work = team, at_work
        self.tint = self.crew.crew[0].tint if self.crew.crew else GREY
        who = self.add(Card("Who joins", "one a line"))
        self.line = who.add(page(edit=True, high=92, mono=True, accent=accent))
        self.line.setPlaceholderText(teamforms.ADD_EXAMPLE)
        self.line.setAccessibleName(HOW)
        how = who.add(words(HOW, look.QUIET, 9))
        how.setContentsMargins(9, 1, 9, 3)
        self.coming = self.add(Card("So they come"))
        self.rows = self.coming.rows(Rows((Col("name", 100), Col("its part"), Col("runs with", 200)), accent, most=4), 32)
        self.rows.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # to read: nothing in it is picked
        self.rows.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.buttons("Add")
        self.line.textChanged.connect(self.draw)
        self.draw()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.line.setFocus()

    def sorted_out(self) -> tuple[list[teams.Member], dict[str, str]]:
        """Who would join, and why the others typed would not (teams.add_members' rules)."""
        there = {member.name for member in self.team.members}
        room = self.team.decide - sum(not m.lead for m in self.team.members) if self.team.decide else None
        new, out = [], {}
        for member in teams.parse_members(self.line.toPlainText()):
            if member.name in there:
                out[member.name] = "on the team already: left out"
            elif room is not None and len(new) >= room:
                out[member.name] = f"left out: the team has room for {self.team.decide}"
            else:
                new.append(member)
        return new, out

    def draw(self) -> None:
        new, out = self.sorted_out()
        typed = teams.parse_members(self.line.toPlainText())
        self.rows.fill([Line(
            m.name, (Cell(m.name, bold=True), Cell(out[m.name], look.AMBER) if m.name in out else
                     m.focus or ("what the lead gives it" if self.team.lead else "nothing said yet"), Cell(runs_with(m), look.QUIET)),
            off=m.name in out, face=Face(m.cli, self.tint, "idle" if m.name in out else "waiting", key=f"{self.team.name}/{m.name}"))
            for m in typed])
        self.coming.setVisible(bool(typed))
        if self.crew.crew:
            self.crew.join(panelparts.Face(m.name, m.cli, "waiting", tint=self.tint, key=f"{self.team.name}/{m.name}") for m in new)
        self.go.setEnabled(bool(new))
        self.go.setText(f"Add {len(new)}" if new else "Add")
        self.tell(self.outcome(new, out), look.GREEN if new else look.QUIET, "Enter a new line")
        if self.isVisible():
            self.fit()

    def outcome(self, new: list[teams.Member], out: dict[str, str]) -> str:
        if not new:
            return "Still needed: a name." if not out else f"Nobody new: {together(list(out))} left out."
        names, many = together([m.name for m in new]), len(new) > 1
        if not self.at_work:
            return f"{names} join{'' if many else 's'} {self.team.name} and start{'' if many else 's'} with it."
        told = self.team.lead.name if self.team.lead else "the others"
        return (f"Opens {len(new)} tab{'s' * many}: {names} tell{'' if many else 's'} {told} "
                f"{'they are' if many else 'it is'} here.")

    def give(self) -> None:
        self.named.emit(self.line.toPlainText().strip())


class GoalDialog(TeamHouse):
    """g: the team's goal in a box of several lines, the cursor at its end. Ctrl+S says it (saved, once) when it is
    another one; Esc closes it with nothing said. Window-modal and never waited on (open(), not exec())."""

    saved = Signal(str)

    def __init__(self, parent: QWidget, goal: str, accent: str, team: str = "", lead: str = "", crew: Crew = ()) -> None:
        super().__init__(parent, teamforms.GOAL_TITLE, team, crew, accent, "idea")
        self.was, self.lead = teamforms.answer(goal), lead
        self.goal = self.add(Card("What they work for", "the whole team starts from it")).add(
            page(goal, edit=True, high=132, accent=accent))
        self.goal.setAccessibleName(teamforms.GOAL_TITLE)
        self.buttons("Save")
        self.goal.textChanged.connect(self.draw)
        self.draw()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.goal.setFocus()
        self.goal.moveCursor(QTextCursor.MoveOperation.End)

    def draw(self) -> None:
        now = teamforms.answer(self.goal.toPlainText())
        new = now is not None and now != self.was
        self.go.setEnabled(new)
        told = f"{self.lead} is told: the lead passes it on" if self.lead else "the others are told"
        self.tell("A team needs a goal: Esc keeps the one it has." if now is None else
                  f"Saves it, and {told}." if new else "As it is. Nothing to save yet.",
                  look.AMBER if now is None else look.GREEN if new else look.QUIET, "Enter a new line")

    def give(self) -> None:
        goal = teamforms.answer(self.goal.toPlainText())
        if goal is not None:
            self.saved.emit(goal)


def ask_add(parent: QWidget, accent: str, keys: Keys, team: teams.Team, members: Members, crew: Crew = ()) -> AddMembersDialog:
    """a on a team: its new members asked for, then added (TeamKeys.add). At work when it was asked, each
    opens and introduces itself to the lead; closed, they join it and start with it (s), as in the terminal."""
    at_work = teamkeys.at_work(members())
    dialog = AddMembersDialog(parent, accent, team, at_work, crew)
    dialog.named.connect(lambda text: keys().add(team, text, at_work))
    dialog.open()
    return dialog


def ask_goal(parent: QWidget, accent: str, keys: Keys, team: teams.Team, members: Members, crew: Crew = ()) -> GoalDialog:
    """g on a team: its goal shown to change, then saved and the lead told (TeamKeys.change_goal); the same
    goal, or none, changes nothing."""
    dialog = GoalDialog(parent, team.goal, accent, team.name, team.lead.name if team.lead else "", crew)
    dialog.saved.connect(lambda goal: keys().change_goal(team, goal, members()))
    dialog.open()
    return dialog


class DeleteTeamDialog(House):
    """Delete team…: the saved teams, the picked one first in view; d (or Delete) asks, again deletes the one picked
    (TeamKeys.delete, its first press said on the window's line too), and it leaves the list. Another team, or a few
    seconds, take the question back. Esc closes it. Window-modal and never waited on (open(), not exec())."""

    def __init__(self, parent: QWidget, accent: str, keys: Keys, saved: Iterable[teams.Team], picked: str | None = None,
                 tint: Callable[[str], str] = lambda _team: GREY) -> None:
        super().__init__(parent, teamkeys.DELETE_TITLE, "its sessions stay", bit="worried", wide=680, accent=accent)
        self.keys_of, self.saved, self.tint = keys, {team.name: team for team in saved}, tint
        self.teams = self.add(Card()).rows(Rows((Col("team", 150), Col("its goal"), Col("members", 70, True)), accent), 32)
        self.act("Close", "Esc", do=self.reject)
        self.go = self.act("Delete", "D", "danger")
        self.asks = Twice(self, self.go, self.ask, lambda: teamkeys.DELETE_LOSES, self.delete, self.rest)
        self.fill()
        if picked:
            self.teams.go_to(picked)
        self.teams.picked.connect(self.another)
        self.rest()
        self.finished.connect(self.deleteLater)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.teams.setFocus()

    def fill(self) -> None:
        self.teams.fill([Line(team.name, (Cell(team.name, bold=True), Cell(" ".join(team.goal.split()), look.QUIET),
                                          str(len(team.members))), face=self.face(team)) for team in self.saved.values()])

    def face(self, team: teams.Team) -> Face:
        first = team.lead or next(iter(team.members), None)
        return Face(first.cli if first else "claude", self.tint(team.name), "idle", first is not None and first.lead,
                    f"{team.name}/{first.name}" if first else team.name)

    def picked(self) -> str | None:
        line = self.teams.line()
        return line.key if line is not None else None

    def rest(self) -> None:
        name = self.picked()
        self.go.setText(f"Delete {short(name)}" if name else "Delete")
        self.go.setEnabled(name is not None)
        self.tell("" if name else teamkeys.NO_TEAM_TO_DELETE, look.QUIET, "↑↓ pick")

    def another(self, _name: str) -> None:
        self.asks.disarm()
        self.rest()

    def ask(self) -> str:
        """The first press, on this team and no older one (a question taken back leaves its press held)."""
        name = self.picked()
        if name is None:
            return ""
        keys = self.keys_of()
        keys.presses.pop("delete", None)
        keys.delete(name)
        return f"Really delete {short(name)}?"

    def delete(self) -> None:
        name = self.picked()
        if name is None:
            return
        gone = self.keys_of().delete(name)
        if gone:
            del self.saved[name]
            self.fill()
        self.rest()
        self.tell(teamkeys.deleted(name) if gone else f"{name} is not deleted: the teams are being saved elsewhere. Try again.",
                  look.GREEN if gone else look.AMBER)
        self.fit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_D, Qt.Key.Key_Delete) and not event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if not event.isAutoRepeat():  # a key held down is one press
                self.go.click()
        else:
            super().keyPressEvent(event)


def ask_delete(parent: QWidget, accent: str, keys: Keys, picked: str | None = None,
               tint: Callable[[str], str] = lambda _team: GREY) -> DeleteTeamDialog:
    """Delete team…: the saved teams listed (teams.load, UI_TRIES: a teams.json held past them, or unreadable,
    lists none), the picked one first in view; d twice deletes one (DeleteTeamDialog)."""
    saved = teams.load(UI_TRIES)
    dialog = DeleteTeamDialog(parent, accent, keys, (saved[name] for name in sorted(saved)), picked, tint)
    dialog.open()
    return dialog
