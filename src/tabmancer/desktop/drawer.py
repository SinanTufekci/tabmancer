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
import time
from collections.abc import Callable, Collection, Mapping
from datetime import datetime
from html import escape
from itertools import takewhile

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap, QTextDocument
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from .. import footer, palette, picks, sessionwords, teamkeys, teams, teamwords
from .. import viewmodel as VM
from ..launch import Mode
from ..sessions import Exit, Session, Status
from ..store import DashSnapshot
from ..tokens import human
from . import look
from .history import History, when
from .paint import ASK
from .panelparts import (
    Act,
    Askers,
    Crew,
    CrewLine,
    CutLabel,
    Face,
    FaceBox,
    Fact,
    Facts,
    Fold,
    Full,
    Run,
    lines_of,
)
from .spacetalk import TALK_CARD, Line, TalkList
from .summaries import Summarizer
from .teamgraph import NO_WORDS, calls, counted, question, standing, state_line
from .widgets import cut, text_label, tone_colour

ROOM = 60  # the preview's room in characters, as the terminal's beside the list (said_rows clips to it)
MORE = 3  # as much of each as the terminal's preview beside the list shows
NOT_HERE = "one of them is no longer here"  # of a talk's two; what they said stays till another card is picked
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
QUIET_KEYS = frozenset({"Del"})  # apart from the others and quiet: not a thing done by the way
PLAIN_NEEDS = frozenset({"", "needs you", "needs your OK"})  # what the block's own heading says already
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


def _rule() -> QFrame:
    rule = QFrame()
    rule.setFixedHeight(1)
    rule.setFrameShape(QFrame.Shape.NoFrame)
    rule.setStyleSheet(f"background: {look.LINE}; border: none;")
    return rule


def _micro_heading(words: str) -> QLabel:
    lbl = QLabel(words)
    lbl.setFont(look.font(7.6, True))
    lbl.setStyleSheet(f"color: {look.MUTED}; background: transparent;")
    return lbl


def plain_words(cell: sessionwords.Cell) -> str:
    return cell if isinstance(cell, str) else "".join(words for words, _ in cell)


def bare(label: str) -> str:
    """A state's words without the table's sign before them: here the face, or the colour, says it."""
    return label.lstrip("●▲◐✓‖○×!? ").strip()


# What the block under the head is called, by how the session stands (graphspace.Member.state); LAST for any other
WANTS = {"needs": "NEEDS YOUR OK", "asks": "ASKS YOU", "waiting": "IT SAID, AND WAITS", "working": "DOES NOW",
         "aside": "IN THE BACKGROUND"}
LAST = "LAST WORDS"
SAID_AS = {"First prompt": "You asked", "Last prompt": "Then you"}  # what was said before, in the panel's words
LINES, FEW_LINES = 5, 2  # of its last words; in a low panel
LOW = 430  # a panel lower than this, in pixels, is a low one
LEAST_TALK = 110  # the room the messages keep before the details fold to their line
SOME_TALK = 100  # with less than this left for them (or than the first message whole) the whole panel scrolls as one
# The one picked goes on working while you look: what comes and goes there keeps its place this long (seconds) after it
# last needed it, and what gave way for want of room is back only with so many pixels to spare. So nothing jumps.
HOLD = 120.0
FOLDED = 26  # the details' line
ROOM_TO_GROW = 24  # left over for the messages' first one, which may be a longer one next
MARGIN = 40


class Drawer(QScrollArea):
    """The picked card's preview, and buttons for what acts on it. In this order: whose it is and how it stands, what
    it wants or said last, the acts, the messages (they scroll by themselves), the details (in a low panel folded to
    their line)."""

    act = Signal(str)  # a button's key: the window runs its action
    extra_action = Signal(str)  # an extra contextual action button's action_id

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.accent = accent
        self.in_space = False
        self.why: dict[str, str | None] = {}  # a key -> None when the window does it, else why not
        self.default_cap = picks.cap_tokens(picks.default_cap())  # as the terminal reads it, once
        self.summarizer: Summarizer | None = None  # the window's: the summaries shown, the ones being written
        self.faces: Callable[[DashSnapshot, str], list[Face]] | None = None  # a card's faces, as Space has them (the window's)
        self.talk_lines: Callable[[DashSnapshot, str], tuple[list[Face], str, list[tuple[str, str]], list[Line], int]] | None = None  # (the window's)
        self.key: str | None = None  # the card shown: a session id, or VM.TEAM_CARD + a team's name
        self.modes: Mapping[str, Mode] = {}  # how a session opens, where m changed it (the window's)
        self.ticked: frozenset[str] = frozenset()  # the sessions ticked in the window: Enter opens them
        self.marked: frozenset[str] = frozenset()  # those Pin and Hide are for: not the ones ticked after a restart
        self.offered: list[tuple[str, str]] = []  # the buttons shown: (key, words)
        self.alone: list[tuple[str, str]] = []  # the same with nothing ticked: what its row's menu offers
        self._primary_key = "Enter"
        self.made: list[Act] = []  # their buttons, in that order
        self._extra_actions: list[tuple[str, str, str]] = []
        self._builtin_extras: list[tuple[str, str, str]] = []
        self._rendered_extras: list[tuple[str, str, str]] = []
        self.extra_made: list[Act] = []
        self.extra_per_row = 0
        self.per_row = 0  # how many a row they are placed (fitting), 0 before they are
        self.pictures: dict[Act, QIcon] = {}  # the buttons' pictures; none shown where one is too wide
        self.pictured = True  # the pictures are on the buttons (not while a panel is too narrow for the widest)
        self.rows: tuple[list[sessionwords.Row], list[sessionwords.Row]] = ([], [])  # a session's: said, facts
        self.now, self.ends = "", ""  # what it does or wants now; the question its last reply ends with
        self.reply: sessionwords.Row | None = None  # its last reply, said again among what came before where it is cut above
        self.before_rows: list[sessionwords.Row] = []
        self.wanting: list[CrewLine] = []  # a team's: who wants something of you
        self.head_told = ""  # a team's first line, as the terminal says it (plain)
        self.opened: bool | None = None  # the details opened or folded by hand; None: by the room there is
        self.clock: Callable[[], float] = time.monotonic
        self.kept: dict[QWidget, tuple[int, float, int]] = {}  # a part -> how high it is held, when it last needed that, what it needs
        self.kept_for: tuple[str | None, int, int] | None = None  # whose they are, and in what room
        self.lines = LINES  # of its last words, at most: as many as leave the messages theirs
        self.folded = self.as_one = False  # for want of room: the details to their line; all of it scrolling as one
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        inside = QWidget()
        inside.setObjectName("drawerinside")
        inside.setStyleSheet("QWidget#drawerinside, QWidget#drawertalk { background: transparent; }")
        column = QVBoxLayout(inside)
        column.setContentsMargins(2, 2, 2, 2)
        column.setSpacing(0)
        self.make_top(column)
        self.make_talk(column)
        self.make_foot(column)
        column.addStretch(1)
        self.setWidget(inside)
        self.show_nothing()

    # --- its parts, from the top ----------------------------------------------------------------------

    def make_top(self, column: QVBoxLayout) -> None:
        """Whose it is and how it stands, what it wants or said last, and the acts."""
        self.top = QWidget()
        box = QVBoxLayout(self.top)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        column.addWidget(self.top)
        self.nothing = text_label(NOTHING, look.MUTED, 8.8, wrap=True)
        box.addWidget(self.nothing)
        person = QHBoxLayout()
        person.setSpacing(12)
        self.face = FaceBox()
        person.addWidget(self.face, 0, Qt.AlignmentFlag.AlignTop)
        self.who = QVBoxLayout()
        self.who.setContentsMargins(0, 0, 0, 0)
        self.who.setSpacing(1)
        self.name = CutLabel(look.ui_font(12.5, True))
        self.status = Run()
        self.title = CutLabel(look.ui_font(9.0), look.MUTED)
        for part in (self.name, self.status, self.title):
            self.who.addWidget(part)
        self.who.addStretch(1)
        person.addLayout(self.who, 1)
        box.addLayout(person)
        self.goal = CutLabel(look.ui_font(9.4), look.TEXT, most=2)
        self.counts = CutLabel(look.ui_font(8.4), look.MUTED)
        self.line = QWidget()  # its model, and at the other end how full its context is
        line = QHBoxLayout(self.line)
        line.setContentsMargins(0, 4, 0, 4)
        line.setSpacing(8)
        self.model = CutLabel(look.ui_font(8.4), look.MUTED)
        self.context = QLabel()
        self.context.setFont(look.ui_font(8.4))
        self.context.setStyleSheet(f"color: {look.MUTED}; background: transparent;")
        line.addWidget(self.model, 1)
        line.addWidget(self.context)
        self.full = Full()
        self.hint = CutLabel(look.ui_font(8.4), look.AMBER)
        for part, gap in ((self.goal, 6), (self.counts, 2), (self.line, 0), (self.full, 0), (self.hint, 5)):
            box.addWidget(Under(part, gap) if gap else part)
        self.want_rule = Under(_rule(), 10)
        box.addWidget(self.want_rule)
        self.want = QFrame()  # its state's colour down its left side
        self.want.setObjectName("drawerwant")
        want = QVBoxLayout(self.want)
        want.setContentsMargins(10, 0, 0, 0)
        want.setSpacing(2)
        self.want_head = _micro_heading("")
        self.want_to = CutLabel(look.ui_font(8.4), look.MUTED)
        self.want_now = CutLabel(look.ui_font(10.0, True), look.TEXT, most=2)
        self.want_last = CutLabel(look.ui_font(9.4), look.TEXT, most=LINES)
        for part in (self.want_head, self.want_now, self.want_to, self.want_last):
            want.addWidget(part)
        want.addStretch(1)
        self.want_box = Under(self.want, 11)
        box.addWidget(self.want_box)
        self.askers = Askers()
        self.askers_box = Under(self.askers, 11)
        box.addWidget(self.askers_box)
        self.buttons = QWidget()
        self.grid = QGridLayout(self.buttons)
        self.grid.setContentsMargins(0, 12, 0, 0)
        self.grid.setSpacing(6)
        box.addWidget(self.buttons)
        self.enter = CutLabel(look.ui_font(8.2), look.MUTED)
        self.enter_box = Under(self.enter, 6)
        box.addWidget(self.enter_box)
        self.extra_box = QWidget()
        self.extra_layout = QGridLayout(self.extra_box)
        self.extra_layout.setContentsMargins(0, 7, 0, 0)
        self.extra_layout.setSpacing(6)
        self.extra_box.hide()
        box.addWidget(self.extra_box)

    def make_talk(self, column: QVBoxLayout) -> None:
        """What was said: it scrolls by itself, so the head and the acts over it stay in sight."""
        self.talk_rule = Under(_rule(), 11)
        column.addWidget(self.talk_rule)
        self.talk = QScrollArea()
        self.talk.setWidgetResizable(True)
        self.talk.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.talk.setFrameShape(QFrame.Shape.NoFrame)
        self.talk.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.talking = QWidget()
        self.talking.setObjectName("drawertalk")
        box = QVBoxLayout(self.talking)
        box.setContentsMargins(0, 2, 6, 6)  # each part has its air over it; at the right, the scroll bar's room
        box.setSpacing(5)
        self.said = self.label(box, 8.8)  # where the filter's words were said, its summary
        self.said.setContentsMargins(0, 8, 0, 0)
        self.crew_heading = _micro_heading("MEMBERS")
        self.crew_heading.setContentsMargins(0, 8, 0, 0)
        box.addWidget(self.crew_heading)
        self.crew = Crew()
        box.addWidget(self.crew)
        self.history = History()  # a team's messages, under its members; on a member's card those to and from it
        self.history.follow(self.talk)
        self.history.follow(self)  # in a panel so low that all of it scrolls as one
        self.history.hide()
        box.addWidget(self.history)
        self.talk_list = TalkList()  # what two said to each other: a link clicked in Space
        self.talk_list.hide()
        box.addWidget(self.talk_list)
        self.before_heading = _micro_heading("BEFORE THAT")
        self.before_heading.setContentsMargins(0, 8, 0, 0)
        box.addWidget(self.before_heading)
        self.before = self.label(box, 8.8)
        box.addStretch(1)
        self.talk.setWidget(self.talking)
        self.talking.installEventFilter(self)
        self.top.installEventFilter(self)
        column.addWidget(self.talk)

    def make_foot(self, column: QVBoxLayout) -> None:
        self.foot = QWidget()
        box = QVBoxLayout(self.foot)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(_rule())
        self.facts_heading = Fold("DETAILS")
        self.facts_heading.setToolTip("Open or fold the details")
        self.facts_heading.clicked.connect(self.fold_details)
        box.addWidget(Under(self.facts_heading, 5))
        self.facts = Facts()
        box.addWidget(Under(self.facts, 2))
        column.addWidget(self.foot)

    @staticmethod
    def label(column: QVBoxLayout, size: float, bold: bool = False) -> QLabel:
        made = text_label("", look.TEXT, size, bold=bold, wrap=True)
        made.setTextFormat(Qt.TextFormat.RichText)
        made.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        column.addWidget(made)
        return made

    # --- the room there is ----------------------------------------------------------------------------

    def fold_details(self) -> None:
        """Opened, or folded to their line, by hand: so they stay, whatever the room."""
        self.opened = not self.facts_heading.opened
        self.fit()

    def fit(self) -> None:
        """The room shared out: the head, what it wants and the acts have theirs; the messages have what is left, and
        scroll; the details fold to their line first."""
        margins = self.widget().layout().contentsMargins()
        width = self.wide()
        height = self.viewport().height() - margins.top() - margins.bottom()
        few = self.viewport().height() < LOW
        for part, air in ((self.want_rule, 10), (self.want_box, 11), (self.askers_box, 11), (self.talk_rule, 11)):
            part.layout().setContentsMargins(0, air - 4 if few else air, 0, 0)
        self.grid.setContentsMargins(0, 8 if few else 12, 0, 0)
        if (now_for := (self.key, width, self.viewport().height())) != self.kept_for:
            self.kept_for, self.lines, self.folded, self.as_one = now_for, FEW_LINES if few else LINES, False, False
            for part in self.kept:
                part.setMinimumHeight(0)
            self.kept.clear()
        if self.wanting:
            self.askers.set(self.wanting, self.in_space, most=1 if few else Askers.WORDS)
        for part in (self.goal.parentWidget(), self.counts.parentWidget(), self.hint.parentWidget(), self.askers_box, self.buttons,
                     self.enter_box, self.extra_box):
            self.keep(part, self.need(part, self.room()))  # with its scroll bar or without: words wrap sooner beside it
        if not self.want_box.isHidden():
            if not few:
                self.lines = self.lines_for(width, height)
            if self.fit_last(self.lines):
                self.measure_anew(self.want)
        self.keep(self.want_box, self.need(self.want_box, self.room()), self.want_whole(self.lines))
        self.say_before(self.room())
        said = self.talking.layout().heightForWidth(width) if not self.talk.isHidden() else 0
        rule = self.talk_rule.sizeHint().height() if said else 0
        left = height - self.top.layout().heightForWidth(width) - rule
        has_facts = bool(self.facts.facts)
        folded, whole = FOLDED, 28 + self.facts.heightForWidth(width)
        fits = left - whole >= min(said, LEAST_TALK) + (MARGIN if self.folded else 0)
        self.folded = not fits
        opened = self.opened if self.opened is not None else fits
        self.facts_heading.set_open(opened)
        self.facts.parentWidget().setVisible(opened)
        if said:
            room = left - (0 if not has_facts else whole if opened else folded)
            self.as_one = room < min(said, self.least_talk(width) + (MARGIN if self.as_one else 0))
            if not self.as_one:
                self.talk.setFixedHeight(min(said, room))
            else:  # a window onto nothing: the whole panel scrolls instead
                self.talk.setFixedHeight(self.talking.layout().heightForWidth(self.across()))

    @staticmethod
    def measure_anew(*parts: QWidget) -> None:
        """Other words in them: a layout round theirs hears of that only in the next turn of the event loop."""
        for part in parts:
            part.updateGeometry()
            part.parentWidget().updateGeometry()

    @staticmethod
    def need(part: QWidget, width: int) -> int:
        """How high a part has to be for what is in it now (measure_anew: its layout may still know what was)."""
        if part.isHidden():
            return 0
        inside = part.layout()
        return inside.totalHeightForWidth(width) if inside.hasHeightForWidth() else inside.totalSizeHint().height()

    def keep(self, part: QWidget, need: int, whole: int = 0) -> None:
        """A part as high as it needs, and no lower than it was for the same one a moment ago, empty or not. whole: what
        one that needs more than it had goes to at once, so that it grows only the once."""
        now = self.clock()
        had, last, before = self.kept.get(part, (-1, now, need))
        if need > had >= 0:
            had = max(need, whole)
        elif need != before and now - last > HOLD:  # lower only as its words change: never by the clock alone
            had = need
        had = max(had, need)
        self.kept[part] = had, now if need == had else last, need
        part.setMinimumHeight(had)
        if had and part.isHidden():
            part.show()

    def want_whole(self, lines: int) -> int:
        """How high its last words are in so many lines, with whom they are to and a line of what it does over them."""
        def tall(label: CutLabel, count: int) -> int:
            metrics = label.fontMetrics()
            return metrics.height() + (count - 1) * metrics.lineSpacing()

        inside, spacing = self.want_box.layout().contentsMargins(), self.want.layout().spacing()
        return inside.top() + self.want_head.sizeHint().height() + tall(self.want_to, 1) + tall(self.want_now, 1) + tall(
            self.want_last, lines) + 3 * spacing

    def lines_for(self, width: int, height: int) -> int:
        """How many lines of its last words leave the messages room to scroll by themselves; all where none would."""
        if self.talk.isHidden():
            return self.lines
        rest = self.top.layout().heightForWidth(width) - max(self.need(self.want_box, self.room()), self.want_box.minimumHeight())
        spare = height - rest - self.talk_rule.sizeHint().height() - FOLDED - self.least_talk(width) - ROOM_TO_GROW
        return next((n for n in range(self.lines, FEW_LINES - 1, -1) if self.want_whole(n) <= spare), self.lines)

    def least_talk(self, width: int) -> int:
        """The least room the messages are worth scrolling in by themselves: their first one whole."""
        margins = self.talking.layout().contentsMargins()
        if self.history.isHidden() or not (self.said.isHidden() and self.crew.isHidden()):
            return SOME_TALK
        return max(SOME_TALK, margins.top() + self.history.least(width - margins.left() - margins.right()))

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.LayoutRequest and watched in (self.talking, self.top):
            # more messages, a longer summary; or the head's own height, known only now that its parts are laid out
            self.fit()
        return super().eventFilter(watched, event)

    def viewportEvent(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Resize:  # the panel, or its scroll bar come or gone
            self.place_buttons()
            self.place_extras()
            self.fit()
        return super().viewportEvent(event)

    def set_corner(self, room: int) -> None:
        """The room its first line leaves at its right end, for the panel's own ×."""
        self.who.setContentsMargins(0, 0, room, 0)

    # --- what it shows ------------------------------------------------------------------------------

    def set_in_space(self, in_space: bool) -> None:
        self.in_space = bool(in_space)

    def faces_of(self, snap: DashSnapshot, key: str) -> list[Face]:
        return self.faces(snap, key) if self.faces is not None else []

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
                words, _, key = label_text.partition("  ")
                made = Act(words, key, slim=True)
                made.setObjectName("drawerextra")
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
        self.measure_anew(self.goal, self.counts, self.hint, self.want, self.askers, self.enter)
        self.fit()

    def across(self) -> int:
        """The width its parts have now."""
        margins = self.widget().layout().contentsMargins()
        return self.viewport().width() - margins.left() - margins.right()

    def wide(self) -> int:
        """The width its parts have without its scroll bar, there or not: what fits is decided on it, so a bar that
        comes does not undo what brought it."""
        bar = self.verticalScrollBar()
        return self.across() + (bar.width() if bar.isVisibleTo(self) else 0)

    def room(self) -> int:
        """The width its parts have with its scroll bar, there or not."""
        return self.wide() - self.verticalScrollBar().sizeHint().width()

    def place_extras(self) -> None:
        if not self.extra_made:
            return
        count = fitting([b.sizeHint().width() for b in self.extra_made], self.room(), self.extra_layout.horizontalSpacing())
        if count == self.extra_per_row:
            return
        for made in self.extra_made:
            self.extra_layout.removeWidget(made)
        for index in range(PER_ROW + 1):  # as wide as their words, from the left
            self.extra_layout.setColumnStretch(index, 1 if index == count else 0)
        for index, made in enumerate(self.extra_made):
            self.extra_layout.addWidget(made, index // count, index % count)
            made.show()  # now: a new one counts as hidden till the next turn of the event loop, and all under it would jump
        self.extra_per_row = count

    def set(self, snap: DashSnapshot | None, key: str | None, found: tuple[str, int, int] | None = None,
            why: dict[str, str | None] | None = None, *, in_space: bool | None = None) -> None:
        """The card picked on the board (key), as the snapshot has it; found: the filter's words where they
        were said in it (search.Index.snippet), when they were; why: each button's key -> None when the
        window does it, else why not (greyed, saying so; a key left out is greyed)."""
        if in_space is not None:
            self.in_space = bool(in_space)
        self.another = key != self.key
        if self.another:
            self.talk.verticalScrollBar().setValue(0)
            self.verticalScrollBar().setValue(0)  # who it is and what it wants first
        self.key, self.why = key, dict(why or {})
        if snap is None or not key:
            self.show_nothing()
        elif key.startswith(TALK_CARD):
            self.show_talk(snap, key)
        elif key.startswith(VM.TEAM_CARD):
            self.show_team(snap, key[len(VM.TEAM_CARD):], in_space=in_space)
        elif key in snap.sessions:
            self.show_session(snap, snap.sessions[key], found)
        else:
            self.show_nothing()

    def show_nothing(self) -> None:
        self.rows, self.before_rows, self.reply, self.wanting, self.head_told = ([], []), [], None, [], ""
        self.kept_for = None  # no place is held for one that is gone
        for made in (self.name, self.title, self.goal, self.counts, self.model, self.hint, self.enter):
            made.say("")
        self.status.say([])
        self.said.setText("")
        self.before.setText("")
        self.facts.set([])
        self.face.set([])
        self.askers.set([], True)
        self.crew.set([], True)
        for made in (self.line, self.full, self.want_rule, self.want_box, self.askers_box, self.enter_box, self.talk_rule,
                     self.talk, self.said, self.crew_heading, self.history, self.talk_list, self.before_heading, self.before, self.foot):
            made.hide()
        self.nothing.show()
        self.offer([])
        self._builtin_extras = []
        self.set_extra_actions([])

    def show_talk(self, snap: DashSnapshot, key: str) -> None:
        """What two said to each other, newest first and that one whole."""
        crew, name, where, lines, count = self.talk_lines(snap, key) if self.talk_lines is not None else ([], "", [], [], 0)
        if not lines and self.talk_list.whose == key and not self.talk_list.isHidden():  # one of them renamed, or taken off
            self.status.say([(NOT_HERE, look.MUTED)])
            return
        self.show_nothing()
        if not lines:
            return
        self.nothing.hide()
        self.face.set(crew, rings=False)
        self.name.say(name, look.TEXT)
        self.status.say(where)
        self.talk_list.set(key, lines, count)
        self.talk_list.show()
        self.fit()

    def show_session(self, snap: DashSnapshot, session: Session, found: tuple[str, int, int] | None) -> None:
        members = member_ids(snap.team_states)
        summarizer = self.summarizer
        if summarizer is not None:
            summarizer.reread()  # summaries.json changed by another process (the terminal's s): read again
        view = detail_of(snap, session, members, accent=self.accent, default_cap=self.default_cap,
                         summaries=summarizer.summaries if summarizer is not None else {},
                         summarizing=summarizer.summarizing if summarizer is not None else frozenset(),
                         found=found, modes=self.modes, selected=self.ticked)
        self.rows = (view.said, view.facts)
        member = members.get(session.session_id)
        live = session.exit is Exit.RUNNING
        face = next(iter(self.faces_of(snap, session.session_id)), None) or Face(
            member[1] if member else "", session.cli, live=live, key=session.session_id)
        state = snap.team_states.get(member[0]) if member else None
        self.nothing.hide()
        self.talk_list.hide()
        # whose it is, and how it stands
        self.face.set([face], rings=self.in_space)
        self.name.say(member[1] if member else session.project or view.head, look.TEXT)
        redundant_title = (view.head.strip() == f"{member[0]}-{member[1]}") if member else not session.project
        self.title.say("" if redundant_title else view.head)
        self.goal.say("")
        self.counts.say("")
        words, colour = self.standing(session, view, face)
        parts = [(words, colour)]
        if member:
            parts += [("  ·  ", look.DIM), (member[0], face.tint if self.in_space else look.TEXT)]
        parts.append((f"  ·  {VM.ago(session.last_active)} ago", look.DIM))
        self.status.say(parts, tip=view.means)
        self.say_context(session, view.facts, face, snap)
        # what it wants of you, or said last
        self.askers.set([], True)
        self.askers_box.hide()
        self.wanting = []
        self.say_want(session, view.said, face, colour, [m for m in state.said if m.sender == member[1]] if state else [])
        # what acts on it
        self.enter.say(plain_words(view.enter), next((c for _, c in ((w, look.colour_of(s)[0]) for w, s in view.enter)
                                                      if c == look.AMBER), look.MUTED))
        self.enter_box.setVisible(bool(self.enter.words))
        row = footer.row(snap.sessions.values(), None, session, 0, members)
        alone = self.offered_for(snap, row, pinned=session.session_id in snap.pinned, at_limit=VM.at_limit(session))
        said = dict(self.offered_ticked(snap)) if self.ticked else {}
        if said and session.session_id not in self.marked:  # Pin and Hide are for the one it is about
            said = {"Enter": said["Enter"]}
        self.offer([(key, said.get(key, words)) for key, words in alone])
        self.alone = alone
        can_rename = (
            member is None
            and session.cli == "claude"
            and session.status is not Status.BACKGROUND
            and self.why.get("r") is None
        )
        self._builtin_extras = [("key:r", "Rename  r", "Rename this session (r)")] if can_rename else []
        # what was said, and the facts
        first = [row for row in view.said if row[0] in ("Found", "Summary")]
        self.said.setText(rows_html(first))
        self.said.setVisible(bool(first))
        self.crew.set([], True)
        self.crew_heading.hide()
        if state is not None:  # a member's card: its messages, to and from it, under what it said
            self.say_messages(snap, member[0], state, me=member[1])
        self.history.setVisible(state is not None)
        self.before_rows = [row for row in view.said if row[0] not in ("Found", "Summary", "Messages", sessionwords.agent(session))]
        self.facts.set(facts_of(view.facts))
        self.foot.setVisible(bool(self.facts.facts))
        self.set_extra_actions([] if self.another else self._extra_actions)  # the window says them right after

    def standing(self, session: Session, view: sessionwords.DetailView, face: Face) -> tuple[str, str]:
        """How it stands, in words and their colour, Space's: one whose turn is over is green, red is one that needs you."""
        words = bare(plain_words(view.status))
        colour = next((look.colour_of(style, look.TEXT)[0] for _, style in view.status if style), look.TEXT)
        if face.live:
            if session.asks and not VM.at_limit(session):
                words, colour = NO_WORDS, ASK
            elif VM.state_of(session)[1] == "your-turn":
                colour = tone_colour("your-turn")
        return words, colour

    def say_context(self, session: Session, facts: list[sessionwords.Row], face: Face, snap: DashSnapshot) -> None:
        """Its model, how full its context is, and what a full or a cold one costs."""
        told = {name: plain_words(cell) for name, cell in facts if name}
        self.model.say(told.get("Model", ""))
        context = told.get("Context", "").replace(" (", "  ·  ").removesuffix(")")
        self.context.setText(context)
        self.line.setVisible(bool(self.model.words or context))
        member = member_ids(snap.team_states).get(session.session_id)
        cap = teams.cap_of(session.session_id, snap.team_states[member[0]].team if member else None) if session.cli == "claude" else 0
        self.full.set(VM.context_share(session, cap) if context else None, face.tint)
        at = next((k for k, row in enumerate(facts) if row[0] == "Context"), None)
        hints = [] if at is None else [plain_words(cell) for _, cell in takewhile(lambda row: not row[0], facts[at + 1:])]
        self.hint.say("  ·  ".join(hints))
        self.hint.parentWidget().setVisible(bool(hints))

    def say_want(self, session: Session, said: list[sessionwords.Row], face: Face, colour: str,
                 sent: list[teams.Message]) -> None:
        """What it wants of you or does now, and its last words: a member's to its team where that is whom it talks to."""
        # Imported late: it reads graphspace, whose settings (spacetune) read this file.
        from .listrows import second_of

        state = face.state if face.live else ""
        self.reply = next((row for row in said if row[0] == sessionwords.agent(session)), None)
        last, to = plain_words(self.reply[1]) if self.reply else "", ""
        if sent and state != "waiting" and (face.live or not last):
            message = sent[-1]
            last, to = " ".join(message.text.split()), f"to {message.receiver}, {when(message.at, datetime.now())}"
        now = question(session.asks) if state == "asks" else session.last_action if state == "working" else (
            "" if face.activity in PLAIN_NEEDS else face.activity)
        if state == "needs" and not now and (wanted := second_of(session, state)) is not None:  # as its row in the Table has it
            now = ": ".join(words for words in (wanted.words, wanted.what) if words)
        self.want_head.setText(WANTS.get(state, LAST))
        self.want_head.setStyleSheet(f"color: {colour}; background: transparent;")
        self.want.setStyleSheet(f"QFrame#drawerwant {{ background: transparent; border: none; border-left: 2px solid {colour}; }}")
        self.want_to.say(to)
        self.now = " ".join((now or "").split())
        self.ends = session.closing if state == "waiting" and session.closing.rstrip(")]").endswith("?") else ""
        self.want_now.say(self.now)  # fit says that question there where its last words are cut before it
        self.want_last.say(last)
        shown = bool(last or self.want_now.words or state in ("needs", "asks"))
        self.want_box.setVisible(shown)
        self.want_rule.show()

    def fit_last(self, most: int) -> bool:
        """Its last words in so many lines; the question they end with over them where those lines do not reach it. A
        second line over them is one less of them. Whether that changed anything."""
        was = self.want_now.words, self.want_last.most
        lines, _cut = lines_of(self.want_last.words, self.want_last.font(), self.room() - 12, most)
        ends = "" if self.ends.strip("…") in " ".join(lines) else self.ends
        self.want_now.say(ends or self.now)
        over = len(lines_of(self.want_now.words, self.want_now.font(), self.room() - 12, self.want_now.most)[0]) if self.want_now.words else 0
        self.want_last.say(self.want_last.words, most=max(1, most - max(0, over - 1)))
        return was != (self.want_now.words, self.want_last.most)

    def say_before(self, width: int) -> None:
        """What was said before its last words; these too, whole, where the lines over the acts do not say all of them."""
        rows = list(self.before_rows)
        if self.reply is not None:
            words = plain_words(self.reply[1])
            most = self.want_last.most
            if self.want_last.words != " ".join(words.split()) and self.want_last.words != words or (
                    lines_of(words, self.want_last.font(), width - 12, most)[1]):
                files = next((k for k, row in enumerate(rows) if row[0] == "Files edited"), len(rows))
                rows.insert(files, self.reply)
        html = rows_html([(SAID_AS.get(name, name), cell) for name, cell in rows]) if rows else ""
        if html != self.before.text():
            self.before.setText(html)
        for part in (self.before, self.before_heading):
            part.setVisible(bool(rows))
        some = bool(rows) or not (self.talk_list.isHidden() and self.said.isHidden() and self.history.isHidden() and self.crew.isHidden())
        self.talk.setVisible(some)
        self.talk_rule.setVisible(some)

    def say_messages(self, snap: DashSnapshot, name: str, state: teams.TeamState, me: str | None = None) -> None:
        """Over Space the lanes are its members' faces, in the team's one colour; beside the table, the table's."""
        faces = {face.name: face for face in self.faces_of(snap, VM.TEAM_CARD + name)}
        # the lead's the team's own, as its face: the window's is for what is picked
        lead = faces.get(state.team.lead.name) if state.team.lead is not None else None
        colours, crew = teamwords.colours(state.team, lead.tint if lead is not None else look.TEXT), faces if self.in_space else {}
        if crew:
            colours = {who: crew[who].tint if who in crew else colour for who, colour in colours.items()}
        self.history.set(name, state.said, colours, me=me, faces=crew)

    def show_team(self, snap: DashSnapshot, name: str, *, in_space: bool | None = None) -> None:
        view = next((team for team in snap.view.teams if team.name == name), None)
        state = snap.team_states.get(name)
        if view is None or state is None:
            self.show_nothing()
            return
        space_mode = self.in_space if in_space is None else bool(in_space)
        crew = {face.name: face for face in self.faces_of(snap, VM.TEAM_CARD + name)}
        for member in view.members:
            crew.setdefault(member.name, Face(member.name, member.cli, live=member.state not in ("closed", "not-started"),
                                               key=f"{name}/{member.name}"))
        open_now = VM.members_open(state, snap.sessions)  # as the list has them, the count its row goes by
        words = teamwords.team_detail(state, state.tokens(snap.session_tokens), self.accent, open_now)
        self.nothing.hide()
        self.talk_list.hide()
        # whose it is, how it stands, what for
        self.face.set(list(crew.values()), rings=space_mode)
        self.name.say(name, next(iter(crew.values())).tint if space_mode and crew else look.TEXT)
        parts, names = [], []
        for _, said, colour, who in calls(view):
            parts += [(counted(who, said), colour), ("  ·  ", look.DIM)]
            names.append(f"{said}: {', '.join(who)}")
        busy = sum(1 for member in view.members if member.tone == "working")
        parts += [(f"{busy} at work", look.BLUE)] if busy else []
        self.status.say(parts[:-1] if parts and not busy else parts, tip="\n".join(names))
        self.title.say("")
        self.goal.say(" ".join((state.team.goal or "").split()))
        self.goal.parentWidget().setVisible(bool(self.goal.words))
        self.head_told = plain_words(words.head)
        self.counts.say(self.head_told.partition("  ·  ")[2])
        self.counts.parentWidget().show()
        for made in (self.line, self.full, self.hint.parentWidget(), self.want_box):
            made.hide()
        self.model.say("")
        self.context.setText("")
        self.reply, self.before_rows = None, []
        # who wants something of you
        lines = [self.crew_line(member, crew[member.name], space_mode) for member in view.members]
        self.wanting = [line for line in lines if line.wants]
        self.askers.set(self.wanting, space_mode)
        self.askers_box.setVisible(bool(self.wanting))
        self.want_rule.show()
        # what acts on it
        if words.closed:
            said = plain_words(words.closed)  # the terminal's words, where one Enter does it
            self.enter.say(said.replace("Enter starts", "Enter twice starts"), look.AMBER)
        else:
            self.enter.say("" if space_mode else f"⏎ {TEAM_ENTER}", look.MUTED)
        self.enter_box.setVisible(bool(self.enter.words))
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
        # its members, and what they said
        self.said.setText("")
        self.said.hide()
        self.crew.set(lines, space_mode)
        self.crew_heading.setVisible(bool(lines))
        self.say_messages(snap, name, state)
        self.history.show()
        self.rows = ([], [])
        self.facts.set([])
        self.foot.hide()
        self.set_extra_actions([])

    def crew_line(self, member: VM.MemberView, face: Face, space_mode: bool) -> CrewLine:
        """A member's line: its state in Space's colour and as Space or the table says it, its model and tokens, the rest of its facts as far as
        they fit; whole on hover, with the last that was said to or by it."""
        state, colour = state_line(member)
        if not space_mode:
            state = teamwords.member_status_words(member)
        told = [words for words, _ in teamwords.facts(member)]
        brief = [VM.model_words(member), *([human(member.tokens)] if member.tokens else []),
                 *(words for words in told[1:] if not words.startswith("context ") and not words.endswith(" tokens"))]
        way, last, wants = standing(member), member.last, ""
        if way in ("asks", "needs"):
            said = " ".join(last.text.split()) if last is not None and last.sender == member.name else ""
            wants = question(member.asks) if way == "asks" else said
            state_short = NO_WORDS if way == "asks" else bare(member.label)
            wants = wants or state_short
            if space_mode:
                state = state_short
        whole = [f"{member.name}  ·  {teamwords.member_status_words(member)}", "  ·  ".join(told),
                 f"{last.at:%H:%M}  {last.sender} → {last.receiver}: {cut(last.text, 220)}" if last is not None
                 else f"Nothing said to or by {member.name} yet."]
        return CrewLine(face, look.TEXT, bare(state), colour,
                        "  ·  ".join(brief), "\n".join(whole), wants)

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

    def offered_ticked(self, snap: DashSnapshot) -> list[tuple[str, str]]:
        """What can be done to all the ticked at once, and to how many."""
        many = len(self.ticked)
        return [("Enter", f"Open {many}"), ("f", f"{'Unpin' if self.ticked <= set(snap.pinned) else 'Pin'} {many}"),
                ("x", f"Hide {many}")]

    def offer(self, offered: list[tuple[str, str]], *, primary_key: str = "Enter") -> None:
        self.alone = offered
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
                quiet = key in QUIET_KEYS
                made = Act(words, key, primary=key == primary_key, quiet=quiet)
                made.setObjectName("drawerbutton")
                glyph = UNPIN if key == "f" and words.startswith("Unpin") else ICONS.get(key, "")
                if glyph and icon_family() and not quiet:
                    self.pictures[made] = glyph_icon(glyph, look.TEXT, look.DIM)
                    made.setIcon(self.pictures[made])
                    made.setIconSize(QSize(GLYPH + AIR, GLYPH))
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
        most), a quiet one under them by itself; placed again only when that changes."""
        room = self.room()
        self.show_pictures(True)  # measured with them
        acts = [made for made in self.made if not made.quiet]
        widths = [made.sizeHint().width() for made in acts]
        count = fitting(widths, room, self.grid.horizontalSpacing())
        if count == 1 and max(widths, default=0) > room:  # the widest does not fit alone: its words, no picture
            self.show_pictures(False)
        if count == self.per_row:
            return
        for made in self.made:
            self.grid.removeWidget(made)
        for index in range(PER_ROW):
            self.grid.setColumnStretch(index, 1 if index < count else 0)
        for index, made in enumerate(acts):
            self.grid.addWidget(made, index // count, index % count)
        under = (len(acts) + count - 1) // count
        for index, made in enumerate(made for made in self.made if made.quiet):
            self.grid.addWidget(made, under + index, 0, 1, count, Qt.AlignmentFlag.AlignRight)
        for made in self.made:
            made.show()  # now, as those of the extra row
        self.per_row = count

    def show_pictures(self, shown: bool) -> None:
        if shown != self.pictured:
            for made, picture in self.pictures.items():
                made.setIcon(picture if shown else QIcon())
            self.pictured = shown

    def clicked(self) -> None:
        made = self.sender()
        if made is not None:
            self.act.emit(str(made.property("key")))

    def plain(self) -> str:
        """What it says, as plain text (the tests read it)."""
        if not self.nothing.isHidden():
            return NOTHING

        def rich(label: QLabel) -> str:
            document = QTextDocument()
            document.setHtml(label.text())
            return document.toPlainText()

        parts = [self.head_told if self.crew.lines else self.name.words, self.status.words(), self.status.more,
                 self.title.words, self.goal.words, self.model.words, self.context.text(), self.hint.words]
        if not self.want_box.isHidden():
            parts += [self.want_head.text(), self.want_to.words, self.want_now.words, self.want_last.words]
        parts += [self.enter.words, rich(self.said), *(line.whole for line in self.crew.lines)]
        if not self.history.isHidden():
            parts.append(self.history.plain())
        if not self.talk_list.isHidden():
            parts.append(self.talk_list.plain())
        parts += [rich(self.before), self.facts.plain()]
        return "\n".join(part for part in parts if part)


class Under(QWidget):
    """A part with some air over it; hidden, neither is there."""

    def __init__(self, part: QWidget, air: int) -> None:
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, air, 0, 0)
        box.setSpacing(0)
        box.addWidget(part)


def facts_of(rows: list[sessionwords.Row]) -> list[Fact]:
    """The facts the head does not say: not its team, its model or its context (with what follows on from that)."""
    out, over = [], ""
    quiet = {look.MUTED, palette.MUTED}  # words that say less there: here their small name says less
    for name, cell in rows:
        over = name or over
        if over in ("Team", "Model", "Context"):
            continue
        parts = [("", "")] if not cell else [(cell, "")] if isinstance(cell, str) else [part for part in cell if part[0]]
        inks = {look.colour_of(style, look.TEXT)[0] for words, style in parts if words.strip()}
        ink = inks.pop() if len(inks) == 1 else look.TEXT
        out.append(Fact(name, " ".join(plain_words(parts).split()),
                        look.MUTED if not name and ink in quiet else look.TEXT if ink in quiet else ink))
    return out
