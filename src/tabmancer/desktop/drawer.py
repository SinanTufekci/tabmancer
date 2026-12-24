"""The drawer beside the board: the picked card, as the terminal dashboard's preview says it.

A session: how it stands (sessionwords.status_row), whose it is and its title, what Enter does with it,
the buttons for what acts on it, what was said in it (said_rows: a member's messages, where the
filter's words were found, its summary, the first and last prompt, the last reply, the files edited)
and its facts (fact_rows): sessionwords.detail, as the terminal's preview says it, its inputs read off
the snapshot (sessionwords.read_inputs): its team and member, its effort, its folder's git, its tokens,
its context cap, how it opens (as m in the window changed it: modes), and what Enter does with the
sessions ticked in the window (ticked).

A team's card: no picture of the team (Sinan's call, 2026-12-02: the Teams panel's space shows it, Enter
eases it onto the team), but its head, goal and closed note as the terminal's preview says them
(teamwords.team_detail, counting its members open as the list has them), who needs you, a line a member, and
under them the team's messages, newest first (history.History: more as the Preview is scrolled to its end);
a member's session as any other's, with its own messages, to and from it, as lanes under what it said
(history.History with me: msglanes).

The buttons are the keys the terminal's footer offers on that row (footer.allowed), worded as its
footer words them; each runs the window's own action for its key, and is greyed, saying why, while
the window does not do that key yet. Three a row, fewer where the panel is too narrow for them
(fitting): never wider than the panel, the lines under them cut off at its right edge.
"""

from __future__ import annotations

import functools
from collections.abc import Collection, Mapping
from html import escape

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap, QTextDocument
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .. import footer, picks, sessionwords, teamkeys, teams, teamwords
from .. import viewmodel as VM
from ..launch import Mode
from ..sessions import Exit, Session, Status
from ..store import DashSnapshot
from . import look
from .history import History
from .summaries import Summarizer
from .teamgraph import calls, state_line
from .widgets import facts_html, last_words, text_label, tone_colour

ROOM = 60  # the preview's room in characters, as the terminal's beside the list (said_rows clips to it)
MORE = 3  # as much of each as the terminal's preview beside the list shows
NOTHING = "Pick a card: how it stands, what was said in it, and its facts."
# The buttons: (key, the dashboard action, its words where the footer gives none). Shown when the
# footer offers the key on this row (footer.allowed is True); s on a team's is Start rest or Start team,
# on a session the terminal's Summary.
BUTTONS = (("Enter", "open", "Open"), ("s", "summarize", "Summary"), ("p", "prompt", "Tell it…"),
           ("h", "handover", "Hand over"),
           ("c", "continue_at_reset", "Continue"), ("f", "pin", "Pin"),
           ("x", "hide", "Hide"))
# A team card's own, after the footer's: add members, edit goal, or delete the team (d twice; main.delete_team_key).
TEAM_BUTTONS = (("a", "toggle_all", "Add members"), ("g", "goal", "Edit goal"),
                ("Del", "delete_team", teamkeys.DELETE_BUTTON))
TEAM_ENTER = "focus it in Teams"  # what Enter does on a team's card: the Teams panel eases onto it
TEAM_ENTER_BUTTON = "Focus in Teams"  # its button (the terminal's footer still says Team view: its own)
PER_ROW = 3  # at most
# The buttons' pictures, left of their words: Segoe Fluent Icons' glyphs (Windows 11; Segoe MDL2 Assets, Windows
# 10's, has the same codes), by key. Where neither font is installed (Linux, macOS) a button is its words alone.
ICON_FAMILIES = ("Segoe Fluent Icons", "Segoe MDL2 Assets")
ICONS = {"Enter": "", "s": "", "p": "", "h": "", "c": "",
         "f": "", "x": "", "a": "", "g": "", "Del": ""}
UNPIN = ""  # f's picture while the card is pinned
GLYPH = 16  # a picture's size in pixels
AIR = 4  # and the clear pixels after it, between it and the words


@functools.cache
def icon_family() -> str:
    """The first of ICON_FAMILIES installed, '' where none is. Looked up once, as look.mono_family."""
    families = set(QFontDatabase.families())
    return next((family for family in ICON_FAMILIES if family in families), "")


def glyph_icon(glyph: str, colour: str, dim: str) -> QIcon:
    """A glyph drawn in colour, and in dim for a disabled button, with AIR clear after it; two pixels to a pixel,
    so it stays sharp."""
    out = QIcon()
    for mode, tone in ((QIcon.Mode.Normal, colour), (QIcon.Mode.Disabled, dim)):
        picture = QPixmap((GLYPH + AIR) * 2, GLYPH * 2)
        picture.setDevicePixelRatio(2)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        face = QFont(icon_family())
        face.setPixelSize(GLYPH)
        painter.setFont(face)
        painter.setPen(QColor(tone))
        painter.drawText(QRectF(0, 0, GLYPH, GLYPH), Qt.AlignmentFlag.AlignCenter, glyph)
        painter.end()
        out.addPixmap(picture, mode)
    return out


def fitting(widths: list[int], room: int, spacing: int, most: int = PER_ROW) -> int:
    """How many buttons a row fit in room: the most (up to most) whose columns, each as wide as its widest
    button, and the spacing between them are no wider; 1 when not even two fit."""
    for count in range(most, 1, -1):
        columns = [max(widths[at::count]) for at in range(min(count, len(widths)))]
        if sum(columns) + spacing * max(0, len(columns) - 1) <= room:
            return count
    return 1


def _wrappable(text: str, *, limit: int = 16, chunk: int = 12) -> str:
    """Insert zero-width break points inside unusually long unbroken tokens (paths, URLs, branches) so Qt's
    RichText QLabel wraps instead of pushing Drawer wider than its viewport."""
    parts: list[str] = []
    for piece in text.split(" "):
        if len(piece) <= limit:
            parts.append(piece)
            continue
        for sep in ("/", "\\", "?", "&", "=", ":", "_"):
            piece = piece.replace(sep, sep + "\u200b")
        broken: list[str] = []
        for seg in piece.split("\u200b"):
            while len(seg) > chunk:
                broken.append(seg[:chunk])
                seg = seg[chunk:]
            broken.append(seg)
        parts.append("\u200b".join(broken))
    return " ".join(parts)


def cell_html(cell: sessionwords.Cell) -> str:
    """A row's words as HTML: a str as it is, parts each in its style."""
    if isinstance(cell, str):
        return look.styled(_wrappable(cell), look.TEXT)
    return "".join(look.styled(_wrappable(words), style) for words, style in cell)


def rows_html(rows: list[sessionwords.Row]) -> str:
    """Rows as a clean table: muted label left, values right with crisp spacing."""
    out = []
    for label, cell in rows:
        out.append(f'<tr><td style="color:{look.MUTED};padding:2px 12px 2px 0;" valign="top">'
                   f'{escape(label)}</td><td style="padding:2px 0;word-wrap:break-word;overflow-wrap:anywhere;">'
                   f"{cell_html(cell)}</td></tr>")
    return f'<table cellspacing="0" cellpadding="0">{"".join(out)}</table>'


def _status_badge_html(cell: sessionwords.Cell, tone: str = "") -> str:
    """Render a session status cell as a refined semantic tinted pill badge. tone: the session's, over
    Space: there one whose turn is over is green, and red is one that needs you."""
    if isinstance(cell, str):
        words, colour = cell, look.TEXT
    else:
        words = "".join(w for w, _ in cell)
        colour = next((look.colour_of(s, look.TEXT)[0] for _, s in cell if s), look.TEXT)
    if tone == "your-turn":
        colour = look.GREEN
    tone_bg = {
        look.RED: look.BADGE_DANGER_BG,
        look.BLUE: look.BADGE_INFO_BG,
        look.GREEN: look.BADGE_OK_BG,
        look.AMBER: look.BADGE_WARN_BG,
        look.CYAN: look.TINT_CYAN,
    }.get(colour, look.RAISED)
    return (
        f'<span style="background:{tone_bg}; color:{colour}; font-weight:600;">'
        f'&nbsp;●&nbsp;{escape(words.strip())}&nbsp;</span>'
    )


def member_ids(team_states: dict[str, teams.TeamState]) -> dict[str, tuple[str, str]]:
    """The team members' sessions: session id -> (team, member)."""
    return {session.session_id: (name, member) for name, state in team_states.items()
            for member, session in state.sessions.items() if session is not None}


def detail_of(snap: DashSnapshot, session: Session, members: dict[str, tuple[str, str]], *, accent: str,
              default_cap: int, summaries: dict[str, dict],
              found: tuple[str, int, int] | None, modes: Mapping[str, Mode] | None = None,
              selected: Collection[str] = frozenset(),
              summarizing: Collection[str] = frozenset()) -> sessionwords.DetailView:
    """A session's preview as the terminal's says it (sessionwords.detail), its inputs read off the
    snapshot this window holds as the terminal reads them off its own state (app.detail_inputs); modes:
    how a session opens, where m changed it; selected: the sessions ticked, which Enter opens;
    summarizing: the sessions whose summary s is writing."""
    inputs = sessionwords.read_inputs(
        session, members=members, team_states=snap.team_states, git=snap.git, session_tokens=snap.session_tokens,
        background=snap.background, armed=snap.armed, queued=snap.queued, modes=dict(modes or {}),
        selected=selected, default_cap=default_cap,
        accent=accent, summaries=summaries, summarizing=summarizing, found=found, room=ROOM, more=MORE)
    return sessionwords.detail(session, inputs)


def _divider() -> QFrame:
    rule = QFrame()
    rule.setFixedHeight(1)
    rule.setFrameShape(QFrame.Shape.NoFrame)
    rule.setStyleSheet(f"background: {look.LINE}; border: none;")
    return rule


def _micro_heading(words: str) -> QLabel:
    lbl = text_label(words, look.DIM, 7.8, bold=True)
    lbl.setStyleSheet(f"color: {look.DIM}; background: transparent; letter-spacing: 0.7px;")
    return lbl


class Drawer(QScrollArea):
    """The picked card's preview, and buttons for what acts on it."""

    act = Signal(str)  # a button's key: the window runs its action
    extra_action = Signal(str)  # an extra contextual action button's action_id

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.accent = accent
        self.in_space = False
        self.why: dict[str, str | None] = {}  # a key -> None when the window does it, else why not
        self.default_cap = picks.cap_tokens(picks.default_cap())  # as the terminal reads it, once
        self.summarizer: Summarizer | None = None  # the window's: the summaries shown, the ones being written
        self.key: str | None = None  # the card shown: a session id, or VM.TEAM_CARD + a team's name
        self.modes: Mapping[str, Mode] = {}  # how a session opens, where m changed it (the window's)
        self.ticked: frozenset[str] = frozenset()  # the sessions ticked in the window: Enter opens them
        self.offered: list[tuple[str, str]] = []  # the buttons shown: (key, words)
        self._primary_key = "Enter"
        self.made: list[QPushButton] = []  # their buttons, in that order
        self._extra_actions: list[tuple[str, str, str]] = []
        self._builtin_extras: list[tuple[str, str, str]] = []
        self._rendered_extras: list[tuple[str, str, str]] = []
        self.extra_made: list[QPushButton] = []
        self.extra_per_row = 0
        self.per_row = 0  # how many a row they are placed (fitting), 0 before they are
        self.pictures: dict[QPushButton, QIcon] = {}  # the buttons' pictures; none shown where one is too wide
        self.pictured = True  # the pictures are on the buttons (not while a panel is too narrow for the widest)
        self.rows: tuple[list[sessionwords.Row], list[sessionwords.Row]] = ([], [])  # a session's: said, facts
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        inside = QWidget()
        inside.setObjectName("drawerinside")
        inside.setStyleSheet(
            "QWidget#drawerinside { background: transparent; }"
            f" QLabel#drawercard {{ background: {look.GLASS}; border: 1px solid {look.SUBLINE};"
            f" border-radius: {look.RADIUS}px; padding: 7px 9px; }}"
            f" QPushButton#drawerbutton {{ background: {look.RAISED}; color: {look.TEXT}; border: 1px solid {look.LINE};"
            f" border-radius: {look.RADIUS_SMALL}px; padding: 5px 8px; }}"
            f" QPushButton#drawerbutton:hover {{ background: {look.LIFTED}; }}"
            f" QPushButton#drawerbutton[primary=\"true\"] {{ background: {accent}; color: {look.CARD}; }}"
            f" QPushButton#drawerbutton:disabled {{ color: {look.DIM}; background: {look.HOVER}; border-color: {look.SUBLINE}; }}"
            f" QPushButton#drawerextra {{ background: {look.CARD}; color: {look.TEXT}; border: 1px solid {look.LINE};"
            f" border-radius: {look.RADIUS_SMALL}px; padding: 5px 10px; text-align: left; }}"
            f" QPushButton#drawerextra:hover {{ background: {look.RAISED}; border-color: {accent}; }}"
            f" QPushButton#drawerextra:pressed {{ background: {look.HOVER}; }}")
        column = QVBoxLayout(inside)
        column.setContentsMargins(2, 2, 6, 8)
        column.setSpacing(7)
        self.status = self.label(column, 8.8)
        self.name = self.label(column, 11.5, bold=True)
        self.title = self.label(column, 9.2)
        self.enter = self.label(column, 8.3)
        self.actions_divider = _divider()
        column.addWidget(self.actions_divider)
        self.actions_heading = _micro_heading("ACTIONS")
        column.addWidget(self.actions_heading)
        self.buttons = QWidget()
        self.grid = QGridLayout(self.buttons)
        self.grid.setContentsMargins(0, 2, 0, 2)
        self.grid.setSpacing(6)
        column.addWidget(self.buttons)
        self.extra_box = QWidget()
        self.extra_layout = QGridLayout(self.extra_box)
        self.extra_layout.setContentsMargins(0, 2, 0, 2)
        self.extra_layout.setSpacing(6)
        self.extra_box.hide()
        column.addWidget(self.extra_box)
        self.activity_divider = _divider()
        column.addWidget(self.activity_divider)
        self.activity_heading = _micro_heading("ACTIVITY")
        column.addWidget(self.activity_heading)
        self.said = self.label(column, 8.8)
        self.said.setObjectName("drawercard")
        self.history = History()  # a team's messages, under its members
        self.history.follow(self)
        self.history.hide()
        column.addWidget(self.history)
        self.details_divider = _divider()
        column.addWidget(self.details_divider)
        self.facts_heading = _micro_heading("DETAILS")
        column.addWidget(self.facts_heading)
        self.facts = self.label(column, 8.8)
        self.facts.setObjectName("drawercard")
        column.addStretch(1)
        self.setWidget(inside)
        self.show_nothing()

    @staticmethod
    def label(column: QVBoxLayout, size: float, bold: bool = False) -> QLabel:
        made = text_label("", look.TEXT, size, bold=bold, wrap=True)
        made.setTextFormat(Qt.TextFormat.RichText)
        made.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        column.addWidget(made)
        return made

    # --- what it shows ------------------------------------------------------------------------------

    def set_in_space(self, in_space: bool) -> None:
        self.in_space = bool(in_space)

    def set_extra_actions(self, actions: list[tuple[str, str, str]]) -> None:
        """Render optional contextual actions (e.g. cross-CLI handover, resume on account) without altering offered."""
        self._extra_actions = list(actions)
        self._render_extra_actions()

    def _render_extra_actions(self) -> None:
        items = [*self._builtin_extras, *self._extra_actions]
        if items != self._rendered_extras:
            while self.extra_layout.count():
                gone = self.extra_layout.takeAt(0).widget()
                if gone is not None:
                    gone.hide()
                    gone.setParent(None)
                    gone.deleteLater()
            self.extra_made = []
            for action_id, label_text, tip in items:
                made = QPushButton(label_text)
                made.setObjectName("drawerextra")
                made.setFont(look.ui_font(8.4))
                made.setCursor(Qt.CursorShape.PointingHandCursor)
                made.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                made.setProperty("action_id", action_id)
                if tip:
                    made.setToolTip(tip)
                if action_id.startswith("key:"):
                    key = action_id[4:]
                    made.clicked.connect(lambda _=False, k=key: self.act.emit(k))
                else:
                    made.clicked.connect(lambda _=False, aid=action_id: self.extra_action.emit(aid))
                self.extra_made.append(made)
            self._rendered_extras = items
            self.extra_per_row = 0
        self.extra_box.setVisible(bool(items))
        self.place_extras()
        has_actions = bool(self.offered or items)
        self.actions_divider.setVisible(has_actions)
        self.actions_heading.setVisible(has_actions)

    def place_extras(self) -> None:
        if not self.extra_made:
            return
        inside = self.widget().layout()
        margins = inside.contentsMargins() if inside is not None else None
        room = self.viewport().width() - (margins.left() + margins.right() if margins is not None else 0)
        count = fitting([b.sizeHint().width() for b in self.extra_made], room, self.extra_layout.horizontalSpacing())
        if count == self.extra_per_row:
            return
        for made in self.extra_made:
            self.extra_layout.removeWidget(made)
        for index, made in enumerate(self.extra_made):
            self.extra_layout.addWidget(made, index // count, index % count)
        self.extra_per_row = count

    def set(self, snap: DashSnapshot | None, key: str | None, found: tuple[str, int, int] | None = None,
            why: dict[str, str | None] | None = None, *, in_space: bool | None = None) -> None:
        """The card picked on the board (key), as the snapshot has it; found: the filter's words where they
        were said in it (search.Index.snippet), when they were; why: each button's key -> None when the
        window does it, else why not (greyed, saying so; a key left out is greyed)."""
        if in_space is not None:
            self.in_space = bool(in_space)
        self.key, self.why = key, dict(why or {})
        if snap is None or not key:
            self.show_nothing()
        elif key.startswith(VM.TEAM_CARD):
            self.show_team(snap, key[len(VM.TEAM_CARD):], in_space=in_space)
        elif key in snap.sessions:
            self.show_session(snap, snap.sessions[key], found)
        else:
            self.show_nothing()

    def show_nothing(self) -> None:
        self.rows = ([], [])
        for made in (self.name, self.title, self.enter, self.said, self.facts):
            made.setText("")
        self.status.setText(look.span(NOTHING, look.MUTED))
        self.offer([])
        self._builtin_extras = []
        self.set_extra_actions([])
        self.place_buttons()
        self.actions_divider.hide()
        self.actions_heading.hide()
        self.activity_divider.hide()
        self.activity_heading.hide()
        self.details_divider.hide()
        self.facts_heading.hide()
        self.facts.hide()
        self.said.hide()
        self.history.hide()

    def show_session(self, snap: DashSnapshot, session: Session, found: tuple[str, int, int] | None) -> None:
        members = member_ids(snap.team_states)
        summarizer = self.summarizer
        if summarizer is not None:
            summarizer.reread()  # summaries.json changed by another process (the terminal's s): read again
        view = detail_of(snap, session, members, accent=self.accent, default_cap=self.default_cap,
                         summaries=summarizer.summaries if summarizer is not None else {},
                         summarizing=summarizer.summarizing if summarizer is not None else frozenset(),
                         found=found, modes=self.modes, selected=self.ticked)
        tone = VM.state_of(session)[1] if self.in_space and session.exit is Exit.RUNNING else ""
        self.status.setText(_status_badge_html(view.status, tone) + look.span("   " + view.means, look.MUTED))
        member = members.get(session.session_id)
        whose = f"{member[0]} · {member[1]}" if member else session.project
        self.name.setText(look.span(whose, f"bold {look.TEXT}"))
        redundant_title = member is not None and view.head.strip() == f"{member[0]}-{member[1]}"
        self.title.setText("" if redundant_title else look.styled(view.head, look.MUTED))
        self.title.setVisible(bool(view.head) and not redundant_title)
        self.enter.setText(cell_html(view.enter))
        self.enter.setVisible(bool(view.enter))
        row = footer.row(snap.sessions.values(), None, session, len(self.ticked), members)
        self.offer(self.offered_for(snap, row, pinned=session.session_id in snap.pinned, at_limit=VM.at_limit(session)))
        can_rename = (
            member is None
            and session.cli == "claude"
            and session.status is not Status.BACKGROUND
            and self.why.get("r") is None
        )
        self._builtin_extras = [("key:r", "Rename  r", "Rename this session (r)")] if can_rename else []
        self.set_extra_actions([])
        self.place_buttons()
        state = snap.team_states.get(member[0]) if member else None
        self.rows = (view.said, view.facts)
        # When the Messages lane timeline is shown below, omit the duplicate "Messages" summary row visually.
        said_rows = [r for r in view.said if r[0] != "Messages"] if (state is not None and state.said) else view.said
        self.said.setText(rows_html(said_rows))
        self.said.setVisible(bool(said_rows))
        if state is not None:  # a member's card: its messages, to and from it, under what it said
            self.history.set(member[0], state.said, teamwords.colours(state.team, self.accent), me=member[1])
        self.history.setVisible(state is not None)
        has_activity = bool(said_rows or state is not None)
        self.activity_divider.setVisible(has_activity)
        self.activity_heading.setVisible(has_activity)
        has_details = bool(view.facts)
        self.details_divider.setVisible(has_details)
        self.facts_heading.setVisible(has_details)
        self.facts.setText(rows_html(self.rows[1]))
        self.facts.setVisible(has_details)

    def show_team(self, snap: DashSnapshot, name: str, *, in_space: bool | None = None) -> None:
        view = next((team for team in snap.view.teams if team.name == name), None)
        state = snap.team_states.get(name)
        if view is None or state is None:
            self.show_nothing()
            return
        space_mode = self.in_space if in_space is None else bool(in_space)
        colours = teamwords.colours(state.team, self.accent)
        open_now = VM.members_open(state, snap.sessions)  # as the list has them, the count its row goes by
        words = teamwords.team_detail(state, state.tokens(snap.session_tokens), self.accent, open_now)
        self.status.setText(cell_html(words.head))
        self.name.setText(look.span("  ·  ", look.DIM).join(
            look.span(f"{said}: {', '.join(names)}", f"bold {colour}") for _, said, colour, names in calls(view)))
        self.title.setText(cell_html(words.goal))
        self.title.setVisible(bool(words.goal))
        if words.closed:
            self.enter.setText(cell_html(words.closed))
            self.enter.setVisible(True)
        elif space_mode:
            self.enter.setText("")
            self.enter.setVisible(False)
        else:
            self.enter.setText(look.span("⏎ ", f"bold {self.accent}") + look.span(TEAM_ENTER, self.accent))
            self.enter.setVisible(True)
        at_work = bool(open_now)
        has_stopped = any(
            (sess := snap.sessions.get(m.session) if m.session else None) is None or sess.exit is not Exit.RUNNING
            for m in view.members
        )
        promote_start = (not at_work) or (space_mode and has_stopped)
        row = footer.row(snap.sessions.values(), (name, at_work, False), None, 0, member_ids(snap.team_states))
        stopped = any(session is not None and VM.at_limit(session) for session in state.sessions.values())
        offered = (self.offered_for(snap, row, pinned=False, at_limit=stopped)
                   + [(key, words) for key, _action, words in TEAM_BUTTONS])
        if space_mode:
            offered = [item for item in offered if item[0] != "Enter"]
        self.offer(offered, primary_key="s" if promote_start else "Enter")
        self._builtin_extras = []
        self.set_extra_actions([])
        self.place_buttons()
        lines = []
        for member in view.members:
            lines.append(look.span(member.name, f"bold {colours.get(member.name, look.TEXT)}")
                         + look.span("  ·  ", look.DIM)
                         + look.span(*(state_line(member) if space_mode else
                                       (teamwords.member_status_words(member), tone_colour(member.tone))))
                         + look.span("  ·  ", look.DIM) + facts_html(member, leave_out_model=False)
                         + "<br>" + last_words(member, colours))
        self.said.setText("<br><br>".join(lines))
        self.said.setVisible(bool(lines))
        self.history.set(name, state.said, colours)
        self.history.show()
        self.activity_divider.show()
        self.activity_heading.show()
        self.rows = ([], [])
        self.details_divider.hide()
        self.facts_heading.hide()
        self.facts.setText("")
        self.facts.hide()

    # --- the buttons --------------------------------------------------------------------------------

    def offered_for(self, snap: DashSnapshot, row: footer.Row, pinned: bool, at_limit: bool) -> list[tuple[str, str]]:
        """The keys the terminal's footer offers on this row, as it words them; Continue only for what a
        limit stopped (the footer shows c while anything is: here it is this card's button)."""
        out = []
        for key, action, words in BUTTONS:
            if action == "continue_at_reset" and not at_limit:
                continue
            if footer.allowed(action, on_top=False, monitor=False, projects_focused=False, live_mode=False,
                              own=(), sessions=snap.sessions.values(), at=lambda: row) is not True:
                continue
            said = footer.words(action, row, 0) or ("Unpin" if action == "pin" and pinned else words)
            if action == "open" and row[0] in ("team", "team-closed"):
                said = TEAM_ENTER_BUTTON
            out.append((key, said))
        return out

    def offer(self, offered: list[tuple[str, str]], *, primary_key: str = "Enter") -> None:
        if (offered, primary_key) != (self.offered, self._primary_key):
            while self.grid.count():
                gone = self.grid.takeAt(0).widget()
                if gone is not None:
                    gone.hide()
                    gone.setParent(None)
                    gone.deleteLater()
            self.made = []
            self.pictures = {}
            for key, words in offered:
                made = QPushButton(f"{words}  {key}")
                made.setObjectName("drawerbutton")
                is_primary = key == primary_key
                glyph = UNPIN if key == "f" and words == "Unpin" else ICONS.get(key, "")
                if glyph and icon_family():
                    self.pictures[made] = glyph_icon(glyph, look.CARD if is_primary else look.TEXT, look.DIM)
                    made.setIcon(self.pictures[made])
                    made.setIconSize(QSize(GLYPH + AIR, GLYPH))
                made.setFont(look.ui_font(8.6))
                made.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                made.setProperty("key", key)
                made.setProperty("primary", is_primary)  # primary CTA in the accent
                made.clicked.connect(self.clicked)
                self.made.append(made)
            self.offered = offered
            self._primary_key = primary_key
            self.per_row = 0
            self.place_buttons()
        self.buttons.setVisible(bool(offered))
        for index in range(self.grid.count()):
            made = self.grid.itemAt(index).widget()
            key = str(made.property("key"))
            made.setEnabled(key in self.why and self.why[key] is None)
            made.setToolTip(self.why.get(key) or "")

    def place_buttons(self) -> None:
        """The buttons in rows of as many as fit beside each other in the panel as it is now (PER_ROW at
        most); placed again only when that changes."""
        inside = self.widget().layout()
        margins = inside.contentsMargins() if inside is not None else None
        room = self.viewport().width() - (margins.left() + margins.right() if margins is not None else 0)
        self.show_pictures(True)  # measured with them
        widths = [made.sizeHint().width() for made in self.made]
        count = fitting(widths, room, self.grid.horizontalSpacing())
        if count == 1 and max(widths, default=0) > room:  # the widest does not fit alone: its words, no picture
            self.show_pictures(False)
        if count == self.per_row:
            return
        for made in self.made:
            self.grid.removeWidget(made)
        primary_idx = next((i for i, m in enumerate(self.made) if m.property("primary")), None)
        if count >= 2 and primary_idx is not None and len(self.made) > 1:
            primary_btn = self.made[primary_idx]
            rest = [m for i, m in enumerate(self.made) if i != primary_idx]
            sec_cols = min(count, 2) if len(rest) <= 4 else count
            self.grid.addWidget(primary_btn, 0, 0, 1, sec_cols)
            for index, made in enumerate(rest):
                self.grid.addWidget(made, 1 + index // sec_cols, index % sec_cols)
        else:
            for index, made in enumerate(self.made):
                self.grid.addWidget(made, index // count, index % count)
        self.per_row = count

    def show_pictures(self, shown: bool) -> None:
        if shown != self.pictured:
            for made, picture in self.pictures.items():
                made.setIcon(picture if shown else QIcon())
            self.pictured = shown

    def viewportEvent(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Resize:  # the panel, or its scroll bar come or gone
            self.place_buttons()
            self.place_extras()
        return super().viewportEvent(event)

    def clicked(self) -> None:
        made = self.sender()
        if made is not None:
            self.act.emit(str(made.property("key")))

    def plain(self) -> str:
        """What it says, as plain text (the tests read it)."""
        parts = []
        for made in (self.status, self.name, self.title, self.enter, self.said, self.facts):
            document = QTextDocument()
            document.setHtml(made.text())
            parts.append(document.toPlainText())
            if made is self.said and not self.history.isHidden():
                parts.append(self.history.plain())
        return "\n".join(part for part in parts if part)

