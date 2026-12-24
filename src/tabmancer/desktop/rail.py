"""The rail beside the board: the projects, each with how its sessions stand and where its folder is
in git, and a click narrows every lane to one of them; under it the Tokens panel, the week's tokens; beside them,
the Teams panel: the teams, each as a small live picture (TeamsPanel).

The lines are the terminal dashboard's sidebar (viewmodel.project_rows): All projects first, then one
per project in a stable alphabetical order, marked by its most urgent session (over Space in Space's colours, project_ways: red
needs you, green your turn, blue at work, a ring open, amber to continue; beside the table in the table's: red waiting
for you, green open, amber to continue), ± changes not committed and ↑ commits not pushed, and how many sessions
it has in sight (with X, the hidden ones too). The project the list is narrowed to is lit; a click on it
again (or on All projects) shows every project. Tab puts the keys on the list, as on the terminal's
sidebar: ↑ ↓ narrow to the project above or below, Enter or → go back to the sessions, and x hides the
project (main.py).

A team is split across the lanes, a card for each member's state; the Teams panel holds it together: its
name, how many members are open and how many need you, and the team's picture drawn small
(teamgraph, compact). A click picks its card on the board and eases the Teams panel onto it. A panel of its own
over Preview (look 2, Sinan's pick C 2026-12-02), so the projects keep the left column's height as teams come.

The Tokens panel's chart is the terminal's sidebar chart over the last seven days, today's bar in the accent, and
follows the project picked as that one does (viewmodel.token_ids); today's tokens are its head's count. A panel of
its own under Projects (Sinan, 2026-12-02), not part of the projects' list: it stays when Projects is closed, keeps
its height as the list grows, and moves and closes as the other panels do.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QSizePolicy, QToolTip, QVBoxLayout, QWidget

from .. import teams, teamwords, tokens
from .. import viewmodel as VM
from ..sessions import Exit, Session, folder_key
from ..store import DashSnapshot
from . import look, signs
from .teamgraph import TeamGraph, calls
from .widgets import text_label

ROW = 28  # a project's line
RULE = 10  # the room of the rule under All projects
TABLE_MARKS = {"waiting": ("●", look.RED, "one waiting for you"), "open": ("●", look.GREEN, "open"),
               "continue": ("▲", look.AMBER, "one to continue")}  # beside the table
MARKS = {"needs": ("●", look.RED, "one needs you"), "waiting": ("●", look.GREEN, "one waiting for you"),
         "working": ("●", look.BLUE, "one at work"), "open": ("○", look.QUIET, "open"),
         "continue": ("▲", look.AMBER, "one to continue")}
WAYS = {"your-turn!": "needs", "your-turn": "waiting", "working": "working"}  # an open session's tone -> its mark
SIGNS = {"±": (look.AMBER, "changes not committed"), "↑": (look.CYAN, "commits not pushed")}
LEGEND = ((("needs", "needs you"), ("waiting", "your turn")),
          (("working", "at work"), ("continue", "to continue")))  # its lines: MARKS (an open one at rest says so in its tip), then git
TABLE_LEGEND = (("waiting", "your turn"), ("open", "open")), (("continue", "to continue"),)
TEAM_HINT = "a click: its card on the board"
NO_TEAMS = "No teams yet: T makes one."
WEEK_DAYS = 7
PAST_BAR = look.BAR_MUTED  # the days before today; today's is the accent
COUNTING = "counting…"  # the Tokens panel's count till the first count is in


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

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.accent = accent
        self.rows: list[VM.ProjectRow] = []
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
        if index is not None:
            key = self.rows[index].key
            self.picked.emit(VM.ALL_PROJECTS if key == self.pick else key)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        nxt = self.row_at(event.position().y())
        if nxt != self._hovered:
            self._hovered = nxt
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        if self._hovered is not None:
            self._hovered = None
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
            if index is not None:
                QToolTip.showText(event.globalPos(), self.tip(self.rows[index]), self)
            else:
                QToolTip.hideText()
            return True
        return super().event(event)

    def tip(self, row: VM.ProjectRow) -> str:
        words = [f"{row.count} session{'s' if row.count != 1 else ''} in sight"]
        if mark := self.mark(row):
            words.append(mark[2])
        words += [SIGNS[sign][1] for sign in row.git if sign in SIGNS]
        if row.key == VM.ALL_PROJECTS:
            return f"{row.name}: {words[0]}"
        what = "a click shows every project again" if row.key == self.pick else "a click shows only its sessions"
        return f"{row.name}: {' · '.join(words)}. {what}"

    def paintEvent(self, event) -> None:
        """Obsidian Hairline project list: active/urgent projects stand out, quiet ones recede,
        picked row gets a warm subtle tint and accent edge."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        plain, bold, mono = look.ui_font(9), look.ui_font(9, True), look.font(8.2)
        fm, mm = QFontMetricsF(plain), QFontMetricsF(mono)
        width = self.width()
        accent_col = QColor(self.accent)
        tint_fill = QColor(accent_col.red(), accent_col.green(), accent_col.blue(), 26)
        tint_edge = QColor(accent_col.red(), accent_col.green(), accent_col.blue(), 90)
        for index, row in enumerate(self.rows):
            top = self.top_of(index)
            box = QRectF(0, top, width, ROW)
            picked = row.key == self.pick
            first = row.key == VM.ALL_PROJECTS
            active = row.mark in ("waiting", "open")
            if picked:
                p.setPen(QPen(accent_col if self.hasFocus() else tint_edge, 1.0))
                p.setBrush(tint_fill)
                p.drawRoundedRect(box.adjusted(0.5, 1.5, -2.5, -1.5), look.RADIUS_SMALL, look.RADIUS_SMALL)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(accent_col)
                p.drawRoundedRect(QRectF(4, top + 6.5, 2.5, ROW - 13), 1.25, 1.25)
            elif index == self._hovered:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(look.HOVER))
                p.drawRoundedRect(box.adjusted(0.5, 1.5, -2.5, -1.5), look.RADIUS_SMALL, look.RADIUS_SMALL)
            right = box.right() - 8
            p.setFont(mono)
            count = str(row.count)
            count_w = mm.horizontalAdvance(count)
            if picked or active or first:
                pill_w = max(20.0, count_w + 10.0)
                pill_h = 16.0
                pill_rect = QRectF(right - pill_w, top + (ROW - pill_h) / 2, pill_w, pill_h)
                p.setPen(QPen(QColor(look.LINE), 1.0))
                p.setBrush(QColor(look.RAISED if picked else look.GLASS))
                p.drawRoundedRect(pill_rect, look.RADIUS_SMALL, look.RADIUS_SMALL)
                p.setPen(QColor(look.TEXT if (picked or row.mark == "waiting") else look.QUIET))
                p.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, count)
                right -= pill_w + (6 if row.git else 0)
            else:
                p.setPen(QColor(look.DIM))
                p.drawText(QRectF(right - count_w, top, count_w + 1, ROW), Qt.AlignmentFlag.AlignVCenter, count)
                right -= count_w + (6 if row.git else 0)
            p.setFont(plain)
            for sign in reversed(row.git):
                colour = SIGNS.get(sign, (look.MUTED, ""))[0]
                sign_w = fm.horizontalAdvance(sign)
                p.setPen(QColor(colour))
                p.drawText(QRectF(right - sign_w, top, sign_w + 1, ROW), Qt.AlignmentFlag.AlignVCenter, sign)
                right -= sign_w + 2
            left = 12.0
            if mark := self.mark(row):
                glyph, colour, _ = mark
                s = signs.size_for(fm)
                signs.draw(p, glyph, left + s / 2, top + ROW / 2, s, colour)
            if not first:
                left += signs.room_for(fm)
            p.setFont(bold if (first or picked or row.mark == "waiting") else plain)
            name_colour = (
                self.accent if (picked and not first)
                else look.TEXT if (first or active or row.mark == "continue" or index == self._hovered)
                else look.MUTED
            )
            p.setPen(QColor(name_colour))
            room = right - left - 8
            p.drawText(QRectF(left, top, max(0.0, room), ROW), Qt.AlignmentFlag.AlignVCenter,
                       QFontMetricsF(p.font()).elidedText(row.name, Qt.TextElideMode.ElideRight, max(0.0, room)))
            if first and len(self.rows) > 1:
                p.fillRect(QRectF(8, top + ROW + RULE / 2 - 0.5, width - 16, 1), QColor(look.SUBLINE))
        p.end()


class Legend(QWidget):
    """The key to the projects' marks, in the same painted signs: your turn, open; to continue, and git's."""

    SIZE = 8.2
    LINE = 20  # a line's height

    def __init__(self) -> None:
        super().__init__()
        self.in_space = False
        self._sync_height(220)

    def set_in_space(self, on: bool) -> None:
        if on != self.in_space:
            self.in_space = on
            self._sync_height(self.width())
            self.update()

    def _flow_lines(self, fm: QFontMetricsF, width: int) -> list[list[tuple[str, float, object]]]:
        """Lay out mark items + atomic git suffix into rows that wrap instead of clipping off the right."""
        max_x = max(80.0, float(width) - 8.0)
        mark_pad = signs.room_for(fm) - 2
        git_w = sum(fm.horizontalAdvance(sign) + 4 for sign in SIGNS) + 2 + fm.horizontalAdvance("git")
        groups: list[list[tuple[str, float, object]]] = [
            [("mark", mark_pad + fm.horizontalAdvance(words), (mark, words)) for mark, words in items]
            for items in (LEGEND if self.in_space else TABLE_LEGEND)
        ]
        groups[-1].append(("git", git_w, None))
        rows: list[list[tuple[str, float, object]]] = []
        for group in groups:
            x = 8.0
            row: list[tuple[str, float, object]] = []
            for kind, item_w, payload in group:
                if row and x + item_w > max_x:
                    rows.append(row)
                    row = []
                    x = 8.0
                row.append((kind, x, payload))
                x += item_w + 14.0
            if row:
                rows.append(row)
        return rows

    def height_at(self, width: int) -> int:
        return self.LINE * max(2, len(self._flow_lines(QFontMetricsF(look.ui_font(self.SIZE)), width))) + 6

    def _sync_height(self, width: int) -> None:
        target = self.height_at(width)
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
        for line, row in enumerate(self._flow_lines(fm, self.width())):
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
                    gx = x
                    for sign, (colour, _) in SIGNS.items():
                        p.setPen(QColor(colour))
                        p.drawText(QPointF(gx, baseline), sign)
                        gx += fm.horizontalAdvance(sign) + 4
                    p.setPen(QColor(look.QUIET))
                    p.drawText(QPointF(gx + 2, baseline), "git")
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
    """Tokens a day over the week, a bar a day, today's in the accent, the day's letters under them."""

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.accent = accent
        self.days: list[VM.DayTokens] = []
        self._details: list[tokens.Tokens] = []
        self.where = ""  # the project counted, when one is picked
        self._hovered: int | None = None
        self.setMinimumHeight(64)  # taller in a taller Tokens panel
        self.setMouseTracking(True)

    def set(self, days: list[VM.DayTokens], where: str = "",
            details: list[tokens.Tokens] | None = None) -> None:
        next_details = list(details) if details is not None else []
        if (days, where, next_details) != (self.days, self.where, self._details):
            self.days, self.where, self._details = days, where, next_details
            if self._hovered is not None and not (0 <= self._hovered < len(days)):
                self._hovered = None
            self.update()

    def bar_at(self, x: float) -> int | None:
        if not self.days or self.width() <= 0:
            return None
        index = int(x / (self.width() / len(self.days)))
        return index if 0 <= index < len(self.days) else None

    def mouseMoveEvent(self, event) -> None:
        hovered = self.bar_at(event.position().x())
        if hovered != self._hovered:
            self._hovered = hovered
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        if self._hovered is not None:
            self._hovered = None
            self.update()
        super().leaveEvent(event)

    def tip(self, index: int) -> str:
        entry = self.days[index]
        when = "today" if entry.day == date.today() else f"{entry.day:%a} {entry.day.day} {entry.day:%b}"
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
        return f"{when}{detail}: {tokens.human(entry.total)} tokens{where}"

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ToolTip:
            index = self.bar_at(event.pos().x())
            if index is not None:
                QToolTip.showText(event.globalPos(), self.tip(index), self)
            else:
                QToolTip.hideText()
            return True
        return super().event(event)

    def paintEvent(self, event) -> None:
        if not self.days:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = float(self.width())
        h = float(self.height())
        most = max(entry.total for entry in self.days)
        avg_val = sum(entry.total for entry in self.days) / len(self.days)
        top_pad = 14.0 if h >= 64 else 2.0
        room = h - 16.0
        bar_area = max(8.0, room - top_pad)

        # Compact top readout: hovered day & count, or 7d daily avg + peak
        if top_pad >= 12.0:
            small = look.font(7.0)
            p.setFont(small)
            fm_s = QFontMetricsF(small)
            left_txt = ""
            left_col = look.MUTED
            if self._hovered is not None and 0 <= self._hovered < len(self.days):
                hovered = self.days[self._hovered]
                day_lbl = "today" if hovered.day == date.today() else f"{hovered.day:%a}"
                left_txt = f"{day_lbl} · {tokens.human(hovered.total)}"
                left_col = self.accent if self._hovered == len(self.days) - 1 else look.TEXT
            elif avg_val > 0:
                left_txt = f"avg {tokens.human(round(avg_val))}/d"
            right_txt = f"peak {tokens.human(most)}" if most > 0 else ""
            left_w = fm_s.horizontalAdvance(left_txt) if left_txt else 0.0
            right_w = fm_s.horizontalAdvance(right_txt) if right_txt else 0.0
            if left_txt:
                p.setPen(QColor(left_col))
                p.drawText(QRectF(2.0, 0.0, w - 4.0, top_pad), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, left_txt)
            if right_txt and (not left_txt or left_w + right_w + 10.0 < w):
                p.setPen(QColor(look.MUTED))
                p.drawText(QRectF(2.0, 0.0, w - 4.0, top_pad), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, right_txt)

        # Subtle baseline and 7-day average guide
        p.fillRect(QRectF(2.0, room, max(0.0, w - 4.0), 1.0), QColor(look.LINE))
        if most > 0 and avg_val > 0 and bar_area >= 22.0:
            avg_y = room - (bar_area * avg_val / most)
            p.setPen(QPen(QColor(look.TRACK), 1.0, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(2.0, avg_y), QPointF(max(2.0, w - 2.0), avg_y))

        p.setFont(look.font(7))
        step = w / len(self.days)
        for index, entry in enumerate(self.days):
            last = index == len(self.days) - 1
            hovered = index == self._hovered
            bar_x = index * step + step * 0.20
            bar_w = max(4.0, step * 0.60)
            # Subtle recessed column track for clean architectural rhythm
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 9 if hovered else 5))
            p.drawRoundedRect(QRectF(bar_x, top_pad + 2.0, bar_w, max(4.0, bar_area - 2.0)), 2.5, 2.5)
            if entry.total > 0 and most > 0:
                high = max(bar_area * entry.total / most, 3.0)
                bar_rect = QRectF(bar_x, room - high, bar_w, high)
                grad = QLinearGradient(bar_rect.topLeft(), bar_rect.bottomLeft())
                if last:
                    top_c = QColor(self.accent).lighter(122 if hovered else 112)
                    bot_c = QColor(self.accent).darker(118)
                elif hovered:
                    top_c = QColor(look.TEXT)
                    bot_c = QColor(look.QUIET)
                else:
                    top_c = QColor("#585866")
                    bot_c = QColor("#363640")
                grad.setColorAt(0.0, top_c)
                grad.setColorAt(1.0, bot_c)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(grad)
                p.drawRoundedRect(bar_rect, 2.5, 2.5)
            else:
                p.setBrush(QColor(look.MUTED if hovered else look.LINE))
                p.drawRoundedRect(QRectF(bar_x, room - 2.0, bar_w, 2.0), 1.0, 1.0)
            p.setPen(QColor(self.accent if last else look.TEXT if hovered else look.DIM))
            p.drawText(QRectF(index * step, room + 2, step, 14), Qt.AlignmentFlag.AlignCenter, f"{entry.day:%a}"[:2])
        p.end()


class Rail(QScrollArea):
    """The rail's sections, scrolled as one when they are taller than the window."""

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.setObjectName("rail")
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

    def set_in_space(self, on: bool) -> None:
        """Over Space the marks are Space's colours, beside the table the table's."""
        self.legend.set_in_space(on)
        if on != self.projects.in_space:
            self.projects.in_space = on
            self.projects.update()

    def height_in(self, most: int, width: int) -> int:
        """As tall as all its lines are at that width, or, where most is less, as the projects that fit whole are."""
        column = self.widget().layout()
        sides = column.contentsMargins()  # counted, not asked of the layout: it may still have an older width's height
        whole = (sides.top() + int(self.projects.top_of(len(self.projects.rows))) + column.spacing()
                 + self.legend.height_at(width - sides.left() - sides.right()) + sides.bottom())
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
        self.summary_lbl.hide()
        column.addWidget(self.summary_lbl)
        self.count = COUNTING
        self.summary = TokenSummary()
        self._summary_full = ""
        self._last_key: tuple | None = None
        self.setToolTip(f"Tokens a day, the last {WEEK_DAYS}")

    def _sync_footer_visibility(self) -> None:
        show = bool(self._summary_full) and self.height() >= 86
        if self.summary_lbl.isVisible() != show:
            self.summary_lbl.setVisible(show)
        if show:
            avail = max(40.0, float(self.width() - 12))
            elided = QFontMetricsF(self.summary_lbl.font()).elidedText(
                self._summary_full, Qt.TextElideMode.ElideRight, avail,
            )
            if elided != self.summary_lbl.text():
                self.summary_lbl.setText(elided)

    def minimumSizeHint(self) -> QSize:
        base = super().minimumSizeHint()
        return QSize(base.width(), self.week.minimumHeight() + 8)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._sync_footer_visibility()

    def mouseDoubleClickEvent(self, event) -> None:
        self.stats_requested.emit()
        super().mouseDoubleClickEvent(event)

    def set(self, snap: DashSnapshot, project: str, where: str = "") -> None:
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
        key = (id(report), project, where, len(snap.sessions))
        if key == self._last_key:
            return
        self._last_key = key
        ids = VM.token_ids(report, snap.sessions, project)
        daily_uses = report.daily(ids)[-WEEK_DAYS:]
        days = VM.week_tokens(report, ids, WEEK_DAYS)
        self.week.set(days, where, daily_uses)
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
