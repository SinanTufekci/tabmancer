"""The rail beside the board: the projects, each with how its sessions stand and where its folder is
in git, and a click narrows every lane to one of them; under it the Tokens panel, the week's tokens; beside them,
the Teams panel: the teams, each as a small live picture (TeamsPanel).

The lines are the terminal dashboard's sidebar (viewmodel.project_rows): All projects first, then one
per project in a stable alphabetical order, marked by its most urgent session (over Space in Space's colours, project_ways: red
needs you, green your turn, blue at work, a ring open, amber to continue; beside the table in the table's: red waiting
for you, green open, amber to continue), ± changes not committed and ↑ commits not pushed, and the small faces of its
open sessions as Space has them (a click on one picks that session; '+2' where not all fit), or, with none open, how
many sessions it has in sight (with X, the hidden ones too). The project the list is narrowed to is lit; a click on it
again (or on All projects) shows every project. Tab puts the keys on the list, as on the terminal's
sidebar: ↑ ↓ narrow to the project above or below, Enter or → go back to the sessions, and x hides the
project (main.py).

A team is split across the lanes, a card for each member's state; the Teams panel holds it together: its
name, how many members are open and how many need you, and the team's picture drawn small
(teamgraph, compact). A click picks its card on the board and eases the Teams panel onto it. A panel of its own
over Preview (look 2, Sinan's pick C 2026-12-02), so the projects keep the left column's height as teams come.

The Tokens panel's chart is the terminal's sidebar chart over the last seven days, its bars made of the projects in
the colours Stats gives them (statshues.week_of), and
follows the project picked as that one does (viewmodel.token_ids); today's tokens are its head's count. A panel of
its own under Projects (Sinan, 2026-12-02), not part of the projects' list: it stays when Projects is closed, keeps
its height as the list grows, and moves and closes as the other panels do.
"""

from __future__ import annotations

import html
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QSizePolicy, QToolTip, QVBoxLayout, QWidget

from .. import teams, teamwords, tokens
from .. import viewmodel as VM
from ..sessions import Exit, Session, folder_key
from ..store import DashSnapshot
from . import faces, look, signs
from .teamgraph import TeamGraph, calls
from .widgets import text_label

if TYPE_CHECKING:
    from . import statshues

ROW = 28  # a project's line
RULE = 8  # the room under All projects
TABLE_MARKS = {"waiting": ("●", look.RED, "one waiting for you"), "open": ("●", look.GREEN, "open"),
               "continue": ("▲", look.AMBER, "one to continue")}  # beside the table
MARKS = {"needs": ("●", look.RED, "one needs you"), "waiting": ("●", look.GREEN, "one waiting for you"),
         "working": ("●", look.BLUE, "one at work"), "open": ("○", look.QUIET, "open"),
         "continue": ("▲", look.AMBER, "one to continue")}
WAYS = {"your-turn!": "needs", "your-turn": "waiting", "working": "working"}  # an open session's tone -> its mark
SIGNS = {"±": (look.AMBER, "changes not committed"), "↑": (look.CYAN, "commits not pushed")}
LEGEND = ((("needs", "needs you"), ("waiting", "your turn")),
          (("working", "at work"), ("continue", "to continue")))  # MARKS (an open one at rest says so in its tip), then git
GIT_WORDS = "not committed"  # ±; ↑ is said in its line's tip
TABLE_LEGEND = (("waiting", "your turn"), ("open", "open")), (("continue", "to continue"),)
TEAM_HINT = "a click: its card on the board"
NO_TEAMS = "No teams yet: T makes one."
WEEK_DAYS = 7
FACE, FACE_STEP = 7.5, 18.0  # a small face's radius, and from one to the next
SEEN = 8.0  # drawn as one of that size in Space: with its eyes, and as clear
PRESSING = ("needs", "asks", "stopped", "waiting", "working")  # where not all fit, these have their face first
LETTERS = 15  # the room of the days' letters under the bars
COUNTING = "counting…"  # the Tokens panel's count till the first count is in


@dataclass(frozen=True)
class Face:
    """An open session as Space has it now (graphspace.TeamsSpace.faces), small in its project's line."""

    session: str
    team: str
    name: str
    cli: str
    state: str
    tint: str

    @property
    def key(self) -> str:
        """Whose face it is (facemarks)."""
        return f"{self.team}/{self.name}" if self.team else self.session


FACE_WORDS = {"needs": "needs your OK", "asks": "asks you something", "waiting": "your turn", "working": "at work",
              "aside": "a command in the background", "stopped": "stopped"}


def tab_tip(view: VM.TeamView) -> str:
    """A team's tip: its goal, how many of its members are open, who wants something of you, and what."""
    lines = [view.goal] if view.goal else []
    lines.append(f"{view.open} of {len(view.members)} open")
    lines += [f"{words}: {', '.join(names)}" for _, words, _, names in calls(view)]
    return "\n".join(lines)


def project_rows(snap: DashSnapshot, show_hidden: bool = False) -> list[VM.ProjectRow]:
    """The rail's lines over the sessions in sight (show_hidden: the hidden ones too, as X lists them),
    as the terminal dashboard's sidebar has them."""
    shown = VM.in_sight(snap.sessions.values(), lambda s: s.session_id in snap.hidden, show_hidden)
    return VM.project_rows(shown, None, VM.project_signs(snap.view.projects))


def project_ways(sessions: Iterable[Session]) -> dict[str, str]:
    """Folder key -> its most urgent open session's mark (MARKS), as Space colours it: one that needs you or asks you
    something, one whose turn is over, one at work; else open."""
    order = list(MARKS)
    out: dict[str, str] = {}
    for session in sessions:
        if session.exit is Exit.RUNNING:
            way = "needs" if session.asks and not VM.at_limit(session) else WAYS.get(VM.state_of(session)[1], "open")
            key = folder_key(session.cwd) or "?"
            out[key] = min(out.get(key, way), way, key=order.index)
    return out


class ProjectList(QWidget):
    """The projects' lines, one picked: a click picks another, or every project again; with the keys
    (Tab), ↑ ↓ Home End pick the line above or below, and Enter or → go back to the sessions (left)."""

    picked = Signal(str)  # a project's folder key, or VM.ALL_PROJECTS
    left = Signal()
    face_picked = Signal(str, str)  # a face clicked: its team ('' for a lone one) and its session

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.accent = accent
        self.rows: list[VM.ProjectRow] = []
        self.faces: dict[str, list[Face]] = {}  # folder key -> its open sessions' faces, a team's together, its lead first
        self.open: dict[str, int] = {}  # folder key -> its open sessions in sight, those without a face too
        self._face: Face | None = None  # under the pointer
        self.ways: dict[str, str] = {}
        self.in_space = False  # it lies over Space, not beside the table
        self.pick = VM.ALL_PROJECTS
        self._hovered: int | None = None
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)  # Tab comes here as the window's key, never by itself
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def set(self, rows: list[VM.ProjectRow], pick: str, ways: dict[str, str] | None = None) -> None:
        """ways: project_ways, how the open ones among them stand."""
        ways = ways or {}
        if (rows, pick, ways) == (self.rows, self.pick, self.ways):
            return  # read again, the same: nothing is drawn
        self.rows, self.pick, self.ways = rows, pick, ways
        self.setFixedHeight(int(self.top_of(len(rows))))
        self.update()

    def set_faces(self, worn: dict[str, list[Face]], open_: dict[str, int]) -> None:
        if (worn, open_) != (self.faces, self.open):
            self.faces, self.open, self._face = worn, open_, None
            self.update()

    def counted(self) -> list[tuple[str, str, int]]:
        """How many projects have each mark: (sign, colour, how many), the most urgent first."""
        marks = [mark[:2] for row in self.rows if row.key != VM.ALL_PROJECTS and (mark := self.mark(row))]
        order = [mark[:2] for mark in (MARKS if self.in_space else TABLE_MARKS).values()]
        return [(*mark, marks.count(mark)) for mark in order if mark in marks]

    def mark(self, row: VM.ProjectRow) -> tuple[str, str, str] | None:
        """The sign before it, its colour and what it says; None for none."""
        if not self.in_space:
            return TABLE_MARKS.get(row.mark)
        return MARKS.get(self.ways.get(row.key, row.mark) if row.mark in ("waiting", "open") else row.mark)

    def top_of(self, index: int) -> float:
        return index * ROW + (RULE if index >= 1 else 0)

    def row_at(self, y: float) -> int | None:
        for index in range(len(self.rows)):
            if self.top_of(index) <= y < self.top_of(index) + ROW:
                return index
        return None

    def mousePressEvent(self, event) -> None:
        index = self.row_at(event.position().y())
        if one := self.face_at(event.position()):
            self.face_picked.emit(one.team, one.session)
        elif index is not None:
            key = self.rows[index].key
            self.picked.emit(VM.ALL_PROJECTS if key == self.pick else key)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        nxt, one = self.row_at(event.position().y()), self.face_at(event.position())
        if (nxt, one) != (self._hovered, self._face):
            self._hovered, self._face = nxt, one
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        if self._hovered is not None:
            self._hovered = self._face = None
            self.update()
        super().leaveEvent(event)

    def keyPressEvent(self, event) -> None:
        key = event.key()
        keys = [row.key for row in self.rows]
        at = keys.index(self.pick) if self.pick in keys else 0
        moves = {Qt.Key.Key_Down: at + 1, Qt.Key.Key_Up: at - 1, Qt.Key.Key_Home: 0, Qt.Key.Key_End: len(keys) - 1}
        if key in moves and keys:
            to = keys[max(0, min(moves[key], len(keys) - 1))]
            if to != self.pick:
                self.picked.emit(to)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Right):
            self.left.emit()
        else:
            super().keyPressEvent(event)

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self.update()

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ToolTip:
            index = self.row_at(event.pos().y())
            if one := self.face_at(QPointF(event.pos())):
                QToolTip.showText(event.globalPos(), self.face_tip(one), self)
            elif index is not None:
                QToolTip.showText(event.globalPos(), self.tip(self.rows[index]), self)
            else:
                QToolTip.hideText()
            return True
        return super().event(event)

    def face_tip(self, one: Face) -> str:
        whose = f"{one.name} of team {one.team}" if one.team else one.name
        return f"{whose}: {FACE_WORDS.get(one.state, 'open')}. A click picks this session"

    def tip(self, row: VM.ProjectRow) -> str:
        words = [f"{row.count} session{'s' if row.count != 1 else ''} in sight"]
        if mark := self.mark(row):
            words.append(mark[2])
        words += [SIGNS[sign][1] for sign in row.git if sign in SIGNS]
        if row.key == VM.ALL_PROJECTS:
            return f"{row.name}: {words[0]}"
        what = "a click shows every project again" if row.key == self.pick else "a click shows only its sessions"
        return f"{row.name}: {' · '.join(words)}. {what}"

    def places(self, index: int) -> tuple[list[tuple[QPointF, Face]], int, float]:
        """A line's faces (each with its middle), how many more there are than fit, and where its words must end."""
        row = self.rows[index]
        faces_, middle = self.faces.get(row.key, []), self.top_of(index) + ROW / 2
        right = self.width() - 10.0
        plain = QFontMetricsF(look.ui_font(9))
        git = sum(plain.horizontalAdvance(sign) + 4 for sign in row.git) + (4 if row.git else 0)
        some = self.open.get(row.key, 0)
        if not faces_:
            return [], 0, right - QFontMetricsF(look.font(8.2)).horizontalAdvance(str(row.count)) - 4 - git
        name = QFontMetricsF(look.ui_font(9, True)).horizontalAdvance(row.name) + 10
        left = 12.0 + signs.room_for(plain)
        room = right - left - git - min(name, max(56.0, (right - left - git) * 0.5))  # a long name gives up half at most
        more_w = QFontMetricsF(look.font(8.2)).horizontalAdvance(f"+{some}") + 3
        fit = max(1, int(room / FACE_STEP))
        if some > min(fit, len(faces_)):
            fit = max(1, min(len(faces_), int((room - more_w) / FACE_STEP)))
        shown = faces_[:fit]
        if len(shown) < len(faces_):  # no room for all: those that want something of you first, in the same order still
            first = sorted(faces_, key=lambda one: PRESSING.index(one.state) if one.state in PRESSING else len(PRESSING))[:fit]
            shown = [one for one in faces_ if one in first]
        more = max(0, some - len(shown))
        end = right - (more_w if more else 0)
        spots = [(QPointF(end - FACE - (len(shown) - 1 - k) * FACE_STEP, middle), one) for k, one in enumerate(shown)]
        return spots, more, spots[0][0].x() - FACE - 5 - git

    def face_at(self, at: QPointF) -> Face | None:
        index = self.row_at(at.y())
        if index is None:
            return None
        return next((one for spot, one in self.places(index)[0] if abs(at.x() - spot.x()) <= FACE_STEP / 2), None)

    def paintEvent(self, event) -> None:
        """A line a project: its mark, its name, git's signs, and the faces of its open sessions as Space has them; one
        with none open has its number of sessions, quiet. The picked line is a band with the accent's edge."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        plain, bold, mono = look.ui_font(9), look.ui_font(9, True), look.font(8.2)
        fm = QFontMetricsF(plain)
        width = self.width()
        for index, row in enumerate(self.rows):
            top = self.top_of(index)
            box = QRectF(0, top, width, ROW)
            picked = row.key == self.pick
            first = row.key == VM.ALL_PROJECTS
            loud = first or picked or row.mark in ("waiting", "open")
            if picked:
                band = QColor(self.accent)
                p.setPen(QPen(QColor(self.accent), 1.0) if self.hasFocus() else Qt.PenStyle.NoPen)
                band.setAlpha(28)
                p.setBrush(band)
                p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS_SMALL, look.RADIUS_SMALL)
                p.fillRect(QRectF(0, top + 5, 2, ROW - 10), QColor(self.accent))
            elif index == self._hovered:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(look.HOVER))
                p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS_SMALL, look.RADIUS_SMALL)
            spots, more, end = self.places(index)
            p.setFont(mono)
            numbers = QRectF(0, top, width - 10, ROW)
            right = int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if not spots:
                p.setPen(QColor(look.TEXT if picked or first else look.DIM))
                p.drawText(numbers, right, str(row.count))
            elif more:
                p.setPen(QColor(look.QUIET))
                p.drawText(numbers, right, f"+{more}")
            for spot, one in spots:
                faces.head(p, spot, FACE, one.cli, one.tint, one.state, seen=SEEN, key=one.key)
                faces.eyes(p, spot, FACE, one.state, seen=SEEN, key=one.key)
                if one == self._face:
                    faces.edge(p, spot, FACE + 1.6, one.cli, look.TEXT, 255.0, 1.2)
            p.setFont(plain)
            x = end + 4
            for sign in row.git:
                p.setPen(QColor(SIGNS.get(sign, (look.MUTED, ""))[0]))
                p.drawText(QRectF(x, top, fm.horizontalAdvance(sign) + 1, ROW), Qt.AlignmentFlag.AlignVCenter, sign)
                x += fm.horizontalAdvance(sign) + 4
            left = 12.0
            if mark := self.mark(row):
                glyph, colour, _ = mark
                s = signs.size_for(fm)
                signs.draw(p, glyph, left + s / 2, top + ROW / 2, s, colour)
            if not first:
                left += signs.room_for(fm)
            p.setFont(bold if loud else plain)
            p.setPen(QColor(self.accent if picked and not first
                            else look.TEXT if loud or row.mark == "continue" or index == self._hovered else look.MUTED))
            room = max(0.0, end - left - 2)
            p.drawText(QRectF(left, top, room, ROW), Qt.AlignmentFlag.AlignVCenter,
                       QFontMetricsF(p.font()).elidedText(row.name, Qt.TextElideMode.ElideRight, room))
        p.end()


class Legend(QWidget):
    """The key to the projects' marks, in the same painted signs: your turn, open; to continue, and git's."""

    SIZE = 8.2
    LINE = 20  # a line's height

    def __init__(self) -> None:
        super().__init__()
        self.in_space = False
        self.room = 0  # the width its words wrap at, 0: its own
        self._sync_height(220)

    def set_in_space(self, on: bool) -> None:
        if on != self.in_space:
            self.in_space = on
            self._sync_height(self.width())
            self.update()

    def set_room(self, width: int) -> None:
        if width != self.room:
            self.room = width
            self._sync_height(self.width())
            self.update()

    def _flow_lines(self, fm: QFontMetricsF, width: int) -> list[list[tuple[str, float, object]]]:
        """Lay out mark items + atomic git suffix into rows that wrap instead of clipping off the right."""
        max_x = max(80.0, float(width) - 8.0)
        mark_pad = signs.room_for(fm) - 2
        git_w = fm.horizontalAdvance("±") + 4 + fm.horizontalAdvance(GIT_WORDS)
        groups: list[list[tuple[str, float, object]]] = [
            [("mark", mark_pad + fm.horizontalAdvance(words), (mark, words)) for mark, words in items]
            for items in (LEGEND if self.in_space else TABLE_LEGEND)
        ]
        groups[-1].append(("git", git_w, None))
        if self.in_space:  # flowing: a line takes as many as fit
            groups = [[item for group in groups for item in group]]
        rows: list[list[tuple[str, float, object]]] = []
        for group in groups:
            x = 12.0
            row: list[tuple[str, float, object]] = []
            for kind, item_w, payload in group:
                if row and x + item_w > max_x:
                    rows.append(row)
                    row = []
                    x = 12.0
                row.append((kind, x, payload))
                x += item_w + 11.0
            if row:
                rows.append(row)
        return rows

    def height_at(self, width: int) -> int:
        return self.LINE * max(2, len(self._flow_lines(QFontMetricsF(look.ui_font(self.SIZE)), width))) + 6

    def _sync_height(self, width: int) -> None:
        target = self.height_at(self.room or width)
        if self.minimumHeight() != target or self.maximumHeight() != target:
            self.setFixedHeight(target)

    def resizeEvent(self, event) -> None:
        self._sync_height(event.size().width())
        super().resizeEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        made = look.ui_font(self.SIZE)
        fm = QFontMetricsF(made)
        p.setFont(made)
        s = signs.size_for(fm)
        for line, row in enumerate(self._flow_lines(fm, self.room or self.width())):
            y = self.LINE * line + self.LINE / 2 + 2
            baseline = y - fm.height() / 2 + fm.ascent()
            for kind, x, payload in row:
                if kind == "mark":
                    mark, words = payload  # type: ignore[misc]
                    glyph, colour, _ = (MARKS if self.in_space else TABLE_MARKS)[mark]
                    signs.draw(p, glyph, x + s / 2, y, s, colour)
                    p.setPen(QColor(look.QUIET))
                    p.drawText(QPointF(x + signs.room_for(fm) - 2, baseline), words)
                else:
                    p.setPen(QColor(SIGNS["±"][0]))
                    p.drawText(QPointF(x, baseline), "±")
                    p.setPen(QColor(look.QUIET))
                    p.drawText(QPointF(x + fm.horizontalAdvance("±") + 4, baseline), GIT_WORDS)
        p.end()


def team_counts(view: VM.TeamView) -> tuple[str, str]:
    """A team's line on the rail: how many are open, ask you ('1 ?'), need your OK ('1 !'), wait for you; and its
    colour: red for the first two, green while one only waits."""
    counts = {way: len(names) for way, _, _, names in calls(view)}
    said = [f"{counts[way]} {sign}" for way, sign in (("asks", "?"), ("needs", "!"), ("waiting", "waiting")) if way in counts]
    colour = look.RED if "asks" in counts or "needs" in counts else look.GREEN if counts else look.MUTED
    return " · ".join([f"{view.open} open", *said]), colour


class TeamCard(QFrame):
    """A team on the rail: its name, how many are open and need you, the team as a small live picture."""

    picked = Signal(str)  # its name

    def __init__(self, name: str, accent: str) -> None:
        super().__init__()
        self.name, self.accent = name, accent
        self.setObjectName("railteam")
        self.setStyleSheet(f"QFrame#railteam {{ background: {look.CARD}; border: 1px solid {look.LINE};"
                           f" border-radius: {look.RADIUS}px; }}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.colours: dict[str, str] = {}
        self.coloured: list[str] = []  # the members the colours were picked for
        column = QVBoxLayout(self)
        column.setContentsMargins(8, 5, 8, 4)
        column.setSpacing(0)
        top = QHBoxLayout()
        top.setSpacing(6)
        self.title = text_label(name, accent, 9, bold=True)
        self.counts = text_label("", look.MUTED, 8)
        top.addWidget(self.title)
        top.addStretch(1)
        top.addWidget(self.counts)
        column.addLayout(top)
        self.graph = TeamGraph(panel=True)  # measured as the Preview's: the Orbit where it fits, else the Rows
        self.graph.hint = TEAM_HINT  # its clicks go on to the card (mouseReleaseEvent)
        column.addWidget(self.graph)

    def set(self, view: VM.TeamView, state: teams.TeamState | None) -> None:
        words, colour = team_counts(view)
        if words != self.counts.text():
            self.counts.setText(words)
            self.counts.setStyleSheet(f"color:{colour}; background:transparent;")
        self.setToolTip(f"{tab_tip(view)}\n{TEAM_HINT}")
        if state is None:
            return
        names = [member.name for member in state.team.members]
        if names != self.coloured:  # a member joined or left: the colours picked again, as the monitor does
            self.colours, self.coloured = teamwords.colours(state.team, self.accent), names
        self.graph.set(view, state.said, self.colours)

    def mousePressEvent(self, event) -> None:
        event.accept()  # the release comes here too (from the picture, which passes its clicks on)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.picked.emit(self.name)
        super().mouseReleaseEvent(event)


class TeamList(QWidget):
    """A TeamCard a team, in the view's order."""

    picked = Signal(str)

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.accent = accent
        self.cards: list[TeamCard] = []
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(6)

    def set(self, snap: DashSnapshot) -> None:
        views = snap.view.teams
        if [view.name for view in views] != [card.name for card in self.cards]:
            for card in self.cards:
                card.hide()
                card.setParent(None)
                card.deleteLater()
            self.cards = []
            for view in views:
                card = TeamCard(view.name, self.accent)
                card.picked.connect(self.picked)
                self.column.addWidget(card)
                self.cards.append(card)
        for card, view in zip(self.cards, views, strict=True):
            card.set(view, snap.team_states.get(view.name))

    def set_motion(self, mode: str) -> None:
        for card in self.cards:
            card.graph.set_motion(mode)


class TeamsPanel(QScrollArea):
    """The Teams panel: a TeamCard a team, scrolled when they are taller than the panel; a quiet line while
    there are none."""

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.setObjectName("teams")
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("QScrollArea { background: transparent; } QScrollArea > QWidget > QWidget"
                           " { background: transparent; }")
        inside = QWidget()
        column = QVBoxLayout(inside)
        column.setContentsMargins(0, 0, 0, 8)
        column.setSpacing(0)
        self.none = text_label(NO_TEAMS, look.MUTED, 8.5)
        column.addWidget(self.none)
        self.teams = TeamList(accent)
        column.addWidget(self.teams)
        column.addStretch(1)
        self.setWidget(inside)

    def set(self, snap: DashSnapshot) -> None:
        self.teams.set(snap)
        self.none.setVisible(not self.teams.cards)


@dataclass(frozen=True)
class TokenSummary:
    """7-day token summary computed from the active report and project scope."""

    today: int = 0
    week: int = 0
    avg: int = 0
    delta_pct: int | None = None
    output: int = 0
    cache_pct: int | None = None
    peak_day: date | None = None
    peak_total: int = 0
    where: str = ""
    counting: bool = True


def _build_summary(days: list[VM.DayTokens], details: list[tokens.Tokens], where: str) -> TokenSummary:
    today_total = days[-1].total if days else 0
    week_total = sum(d.total for d in days)
    avg_total = round(week_total / len(days)) if days else 0
    prior = [d.total for d in days[:-1]]
    prior_avg = (sum(prior) / len(prior)) if prior else 0.0
    delta_pct = round(((today_total - prior_avg) / prior_avg) * 100) if prior_avg > 0 else None
    output_total = sum(det.output for det in details)
    cache_read = sum(det.cache_read for det in details)
    cache_pct = round(100 * cache_read / week_total) if week_total > 0 and cache_read > 0 else None
    peak = max(days, key=lambda d: d.total) if days else None
    return TokenSummary(
        today=today_total,
        week=week_total,
        avg=avg_total,
        delta_pct=delta_pct,
        output=output_total,
        cache_pct=cache_pct,
        peak_day=peak.day if peak and peak.total > 0 else None,
        peak_total=peak.total if peak else 0,
        where=where,
        counting=False,
    )


class WeekChart(QWidget):
    """Tokens a day over the week, a bar a day, made of its projects in Stats' colours (statshues.week_of), the small
    ones together in grey; the days' letters under them, today's bright. With the pointer on a part its project stays
    lit in every day and the rest goes quiet; what it is goes to `pointed` and into the tip."""

    pointed = Signal(str, str)  # a part's colour and words; '' and '' off them

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.accent = accent
        self.days: list[VM.DayTokens] = []
        self.parts: list[list[tuple[str, str, int]]] = []  # by day: (colour, project, tokens), from the bottom up
        self._details: list[tokens.Tokens] = []
        self.where = ""  # the project counted, when one is picked
        self._hovered: int | None = None
        self._part: tuple[str, str] | None = None  # the colour and project under the pointer
        self.setMinimumHeight(64)  # taller in a taller Tokens panel
        self.setMouseTracking(True)

    def set(self, days: list[VM.DayTokens], where: str = "", details: list[tokens.Tokens] | None = None,
            parts: list[list[tuple[str, str, int]]] | None = None) -> None:
        next_details = list(details) if details is not None else []
        parts = parts or []
        if (days, where, next_details, parts) != (self.days, self.where, self._details, self.parts):
            self.days, self.where, self._details, self.parts = days, where, next_details, parts
            self._point(None, None)
            self.update()

    def bar_at(self, x: float) -> int | None:
        if not self.days or self.width() <= 0:
            return None
        index = int(x / (self.width() / len(self.days)))
        return index if 0 <= index < len(self.days) else None

    def boxes(self, index: int) -> list[tuple[QRectF, str, str, int]]:
        """A day's parts as they are drawn: (where, colour, project, tokens), from the bottom up."""
        most = max((entry.total for entry in self.days), default=0)
        entry = self.days[index]
        if entry.total <= 0:
            return []
        step, base = self.width() / len(self.days), self.height() - LETTERS
        high = max(3.0, (base - 2.0) * entry.total / most)
        parts = (self.parts[index] if index < len(self.parts) else []) or [(look.BAR_MUTED, self.where, entry.total)]
        out, y = [], base
        for k, (colour, name, much) in enumerate(parts):
            part = high * much / entry.total
            gap = 1.0 if k < len(parts) - 1 and part > 2.0 else 0.0
            out.append((QRectF(index * step + step * 0.18, y - part + gap, step * 0.64, part - gap), colour, name, much))
            y -= part
        return out

    def part_at(self, at: QPointF) -> tuple[int, str, str, int] | None:
        """(day, colour, project, tokens) under the pointer; a thin part is found a little beside it too."""
        index = self.bar_at(at.x())
        if index is None:
            return None
        near = [(abs(at.y() - box.center().y()) - box.height() / 2, k) for k, (box, *_) in enumerate(self.boxes(index))
                if box.left() - 2 <= at.x() <= box.right() + 2]
        if not near or min(near)[0] > 3.0:
            return None
        _, colour, name, much = self.boxes(index)[min(near)[1]]
        return index, colour, name, much

    def _point(self, index: int | None, found: tuple[int, str, str, int] | None) -> None:
        part = None if found is None else (found[1], found[2])
        if (index, part) == (self._hovered, self._part):
            return
        self._hovered, self._part = index, part
        if index is None:
            self.pointed.emit("", "")
        elif found is None or not found[2]:
            self.pointed.emit("", f"{self.day_words(index)} · {tokens.human(self.days[index].total)}")
        else:
            self.pointed.emit(found[1], f"{found[2]} · {tokens.human(found[3])} · {self.day_words(index)}")
        self.update()

    def mouseMoveEvent(self, event) -> None:
        self._point(self.bar_at(event.position().x()), self.part_at(event.position()))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self._point(None, None)
        super().leaveEvent(event)

    def day_words(self, index: int) -> str:
        day = self.days[index].day
        return "today" if day == date.today() else f"{day:%a} {day.day} {day:%b}"

    def tip(self, index: int) -> str:
        entry = self.days[index]
        where = f" in {self.where}" if self.where else ""
        week_total = sum(d.total for d in self.days)
        extras: list[str] = []
        if week_total > 0 and entry.total > 0:
            extras.append(f"{round(100 * entry.total / week_total)}% of 7d")
        if index < len(self._details):
            det = self._details[index]
            if det.output > 0:
                extras.append(f"{tokens.human(det.output)} out")
            if det.cache_read > 0 and det.total > 0:
                extras.append(f"{round(100 * det.cache_read / det.total)}% cache")
        detail = f" ({' · '.join(extras)})" if extras else ""
        return f"{self.day_words(index)}{detail}: {tokens.human(entry.total)} tokens{where}"

    def tip_at(self, at: QPointF) -> str:
        """The part under the pointer, its day, and how the days are: the average and the most."""
        index = self.bar_at(at.x())
        if index is None:
            return ""
        lines = [self.tip(index)]
        found = self.part_at(at)
        if found is not None and found[2] and not self.where:
            lines.insert(0, f"{found[2]}: {tokens.human(found[3])} tokens, {round(100 * found[3] / self.days[index].total)}% of the day")
        most = max(self.days, key=lambda entry: entry.total)
        if most.total > 0:
            average = round(sum(entry.total for entry in self.days) / len(self.days))
            lines.append(f"average {tokens.human(average)} a day · peak {tokens.human(most.total)}, {self.day_words(self.days.index(most))}")
        return "\n".join(lines)

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ToolTip:
            if words := self.tip_at(QPointF(event.pos())):
                QToolTip.showText(event.globalPos(), words, self)
            else:
                QToolTip.hideText()
            return True
        return super().event(event)

    def paintEvent(self, event) -> None:
        if not self.days:
            return
        p = QPainter(self)
        step, base = self.width() / len(self.days), self.height() - LETTERS
        letters = look.font(7), look.font(7, True)
        for index, entry in enumerate(self.days):
            last, hovered = index == len(self.days) - 1, index == self._hovered
            boxes = self.boxes(index)
            if not boxes:
                p.fillRect(QRectF(index * step + step * 0.18, base - 1.0, step * 0.64, 1.0), QColor(look.LINE))
            for box, colour, name, _ in boxes:
                ink = QColor(colour)
                if self._part is not None and self._part != (colour, name):
                    ink.setAlpha(80)
                p.fillRect(box, ink)
            p.setFont(letters[last])
            p.setPen(QColor(look.TEXT if last or hovered else look.DIM))
            p.drawText(QRectF(index * step, base + 2, step, LETTERS - 2), Qt.AlignmentFlag.AlignCenter, f"{entry.day:%a}"[:2])
        p.end()


class Rail(QScrollArea):
    """The rail's sections, scrolled as one when they are taller than the window."""

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.setObjectName("rail")
        self._open: dict[str, str] = {}  # an open session in sight -> its project's folder key
        self._faces: list[Face] = []
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("QScrollArea { background: transparent; } QScrollArea > QWidget > QWidget"
                           " { background: transparent; }")
        inside = QWidget()
        inside.setObjectName("railinside")
        column = QVBoxLayout(inside)
        column.setContentsMargins(4, 8, 6, 8)
        column.setSpacing(6)
        self.projects = ProjectList(accent)
        column.addWidget(self.projects)
        self.legend = Legend()
        column.addWidget(self.legend)
        column.addStretch(1)
        self.setWidget(inside)

    def set(self, snap: DashSnapshot, project: str, show_hidden: bool = False) -> None:
        shown = VM.in_sight(snap.sessions.values(), lambda s: s.session_id in snap.hidden, show_hidden)
        self.projects.set(project_rows(snap, show_hidden), project, project_ways(shown))
        self._open = {s.session_id: folder_key(s.cwd) or "?" for s in shown if s.exit is Exit.RUNNING}
        self._share_faces()

    def set_faces(self, worn: list[Face]) -> None:
        """Space's faces as they are now: each goes to its session's project."""
        self._faces = worn
        self._share_faces()

    def _share_faces(self) -> None:
        by_project: dict[str, list[Face]] = {}
        for one in self._faces:
            if key := self._open.get(one.session):
                by_project.setdefault(key, []).append(one)
        self.projects.set_faces(by_project, dict(Counter(self._open.values())))

    def set_in_space(self, on: bool) -> None:
        """Over Space the marks are Space's colours, beside the table the table's."""
        self.legend.set_in_space(on)
        if on != self.projects.in_space:
            self.projects.in_space = on
            self.projects.update()

    def key_room(self, width: int) -> int:
        """The width the key's words wrap at in a rail that wide: beside the scroll bar, in sight or not. Else the bar
        could make them a line longer, and that line keep the bar."""
        sides = self.widget().layout().contentsMargins()
        return width - sides.left() - sides.right() - self.verticalScrollBar().sizeHint().width()

    def resizeEvent(self, event) -> None:
        self.legend.set_room(self.key_room(self.width()))
        super().resizeEvent(event)

    def height_in(self, most: int, width: int) -> int:
        """As tall as all its lines are at that width, or, where most is less, as the projects that fit whole are."""
        column = self.widget().layout()
        sides = column.contentsMargins()  # counted, not asked of the layout: it may still have an older width's height
        whole = (sides.top() + int(self.projects.top_of(len(self.projects.rows))) + column.spacing()
                 + self.legend.height_at(self.key_room(width)) + sides.bottom())
        if whole <= most:
            return whole
        fit = [end for n in range(1, len(self.projects.rows) + 1) if (end := sides.top() + int(self.projects.top_of(n - 1)) + ROW) <= most]
        return fit[-1] if len(fit) > 2 else most

    def project_name(self, project: str) -> str:
        """The project picked, by its name in the list ('' for all of them)."""
        if project == VM.ALL_PROJECTS:
            return ""
        return next((row.name for row in self.projects.rows if row.key == project), "")


class TokensPanel(QWidget):
    """The Tokens panel's inside: the week's chart and a compact 7-day summary strip when height allows.
    Its head's count (count) is today's tokens, of the project picked when one is; 'counting…' till the
    first count is in."""

    stats_requested = Signal()

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.setObjectName("tokenspanel")
        column = QVBoxLayout(self)
        column.setContentsMargins(4, 6, 6, 2)
        column.setSpacing(3)
        self.week = WeekChart(accent)
        column.addWidget(self.week, 1)
        self.summary_lbl = text_label("", look.MUTED, 7.6)
        self.summary_lbl.setObjectName("tokens-summary")
        self.summary_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.summary_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.usual_lbl = text_label("", look.MUTED, 7.6)  # today against the days before it
        self.usual_lbl.setObjectName("tokens-usual")
        foot = QHBoxLayout()
        foot.setContentsMargins(0, 0, 0, 0)
        foot.setSpacing(6)
        foot.addWidget(self.summary_lbl, 1)
        foot.addWidget(self.usual_lbl)
        self.summary_lbl.hide()
        self.usual_lbl.hide()
        column.addLayout(foot)
        self.week.pointed.connect(self._say_part)
        self._said = ("", "")  # what the pointer is on, in the footer's place
        self.had: dict[str, str] = {}  # a project's hue once given, the same in the window's stats (statshues.tints_of)
        self._hues: tuple[tokens.Report, tuple, statshues.Week] | None = None  # what it was made of, the week by project
        self.count = COUNTING
        self.summary = TokenSummary()
        self._summary_full = ""
        self._last_key: tuple | None = None
        self.setToolTip(f"Tokens a day, the last {WEEK_DAYS}")

    def _sync_footer_visibility(self) -> None:
        show = bool(self._summary_full) and self.height() >= 86
        if self.summary_lbl.isVisible() != show:
            self.summary_lbl.setVisible(show)
        colour, said = self._said
        words = said or self._summary_full
        fm, avail = QFontMetricsF(self.summary_lbl.font()), max(40.0, float(self.width() - 12))
        delta = self.summary.delta_pct
        usual = f"{delta:+d}% to usual" if delta is not None and not said else ""
        if usual and fm.horizontalAdvance(words) + fm.horizontalAdvance(usual) + 12 > avail:
            usual = f"{delta:+d}%"  # narrow: its tip says to what
        self.usual_lbl.setText(usual)
        self.usual_lbl.setToolTip("Today against the average of the six days before it")
        self.usual_lbl.setVisible(show and bool(usual))
        if show:
            avail -= fm.horizontalAdvance(usual) + 8 if usual else 0
            words = html.escape(fm.elidedText(words, Qt.TextElideMode.ElideRight, avail - (12 if colour else 0)))
            text = f"<span style='color:{colour}'>■</span> <span style='color:{look.TEXT}'>{words}</span>" if colour else words
            if text != self.summary_lbl.text():
                self.summary_lbl.setText(text)

    def _say_part(self, colour: str, words: str) -> None:
        self._said = colour, words
        self._sync_footer_visibility()

    def minimumSizeHint(self) -> QSize:
        base = super().minimumSizeHint()
        return QSize(base.width(), self.week.minimumHeight() + 8)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._sync_footer_visibility()

    def mouseDoubleClickEvent(self, event) -> None:
        self.stats_requested.emit()
        super().mouseDoubleClickEvent(event)

    def _by_project(self, snap: DashSnapshot, tints: Mapping[str, str]) -> statshues.Week:
        """The week by project in Stats' colours; made again only for a new count, or when a team's tint changed."""
        from . import statshues  # not at the top: it needs graphspace, which needs this file

        report, made_of = snap.report, (len(snap.sessions), dict(tints))
        if self._hues is None or self._hues[0] is not report or self._hues[1] != made_of:
            crews = [(team.name, team.folder, team.tokens) for team in snap.view.teams if team.folder]
            self._hues = report, made_of, statshues.week_of(report, snap.sessions, crews, tints, self.had, WEEK_DAYS)
        return self._hues[2]

    def set(self, snap: DashSnapshot, project: str, where: str = "", tints: Mapping[str, str] | None = None) -> None:
        """tints: a team's name -> its colour in Space."""
        report = snap.report
        if report is None:
            if self._last_key != (None, "", ""):
                self._last_key = (None, "", "")
                self.week.set([])
                self.count = COUNTING
                self.summary = TokenSummary(where=where, counting=True)
                self._summary_full = ""
                self.summary_lbl.setText("")
                self._sync_footer_visibility()
                self.setToolTip(f"Tokens a day, the last {WEEK_DAYS}")
            return
        key = (id(report), project, where, len(snap.sessions), tuple(sorted((tints or {}).items())))
        if key == self._last_key:
            return
        self._last_key = key
        ids = VM.token_ids(report, snap.sessions, project)
        daily_uses = report.daily(ids)[-WEEK_DAYS:]
        days = VM.week_tokens(report, ids, WEEK_DAYS)
        week = self._by_project(snap, tints or {})
        parts = week.days
        if ids is not None:  # one project's: all in its colour
            hue = week.hues.get(project, look.BAR_MUTED)
            parts = [[(hue, where, entry.total)] if entry.total else [] for entry in days]
        self.week.set(days, where, daily_uses, parts)
        summary = _build_summary(days, daily_uses, where)
        self.summary = summary
        self.count = f"today {tokens.human(summary.today)}" + (f" · {where}" if where else "")
        parts = [f"7d {tokens.human(summary.week)}"]
        if summary.cache_pct is not None:
            parts.append(f"{summary.cache_pct}% cache")
        elif summary.output > 0:
            parts.append(f"{tokens.human(summary.output)} out")
        if where:
            parts.append(where)
        self._summary_full = " · ".join(parts)
        self._sync_footer_visibility()
        tip_lines = [
            f"Today: {tokens.human(summary.today)} tokens" + (f" in {where}" if where else " across all projects"),
            f"Last {WEEK_DAYS} days: {tokens.human(summary.week)} · avg {tokens.human(summary.avg)}/d",
        ]
        if summary.delta_pct is not None:
            sign = "+" if summary.delta_pct >= 0 else ""
            tip_lines.append(f"Vs prior 6d avg: {sign}{summary.delta_pct}%")
        if summary.output > 0 or summary.cache_pct is not None:
            extra = []
            if summary.output > 0:
                extra.append(f"output {tokens.human(summary.output)}")
            if summary.cache_pct is not None:
                extra.append(f"cache read {summary.cache_pct}%")
            tip_lines.append(" · ".join(extra))
        tip_lines.append("Double-click or press u for full stats")
        self.setToolTip("\n".join(tip_lines))
