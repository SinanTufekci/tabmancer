"""The Sessions panel's List and Live views: the terminal dashboard's rows and their order (rowwords, one copy with it),
drawn as Space draws its sessions: a session by its face, a team as one block with its members' faces in a row, a second
line where there is something to say (Sinan's pick, 2026-12-26: "1 + 2 together"). What a row says is listrows, how it is
drawn listdraw; this is the widget: the rows' places, the pick, the pointer, ticks, folding, and the beat of the faces.

It stays a tree over a model of a row a session: the keys, scrolling, what is under the pointer and what a screen reader
is told are the tree's own; only a row's height and the painting are ours. What stands still is kept as a picture, made
again row by row where a row changed; a beat paints the faces that move, no more.

The pick is shared with the Board's: it goes out (picked) in the drawer's words, a session's id or a
team's card (viewmodel.TEAM_CARD + its name). A team's row unfolds its members under it (e, a click on
its arrow, a double-click; E every team), as in the terminal, where Enter on it opens the team's view (in
the window, the Teams panel eased onto it); the cursor never rests on a heading. A row ticked (Space, or a click
on its box) shows it, as there; the Open as column says how m left it.

Sorted by state (Sinan, 2026-12-02): OPEN NOW goes by what is going on (viewmodel.group, by_state_too), a team
one block at its most urgent member's place."""

from __future__ import annotations

import math
import time
import zlib
from bisect import bisect_right
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from functools import partial
from itertools import accumulate

from PySide6.QtCore import QEvent, QModelIndex, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QContextMenuEvent,
    QHelpEvent,
    QPainter,
    QPixmap,
    QRegion,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QStyledItemDelegate, QToolTip, QTreeView

from .. import picks, rowwords
from .. import viewmodel as VM
from ..asking import Asking, Permit
from ..inbox import Note
from ..launch import Mode
from ..sessions import Exit, Session
from ..store import DashSnapshot
from . import listdraw, listmotion, listrows, look, poses
from .facemotion import Drawn, FaceMotion
from .graphspace import LONE_TINT, LONE_TINTS, TINTS

KEY, PARTS, KIND = (Qt.ItemDataRole.UserRole + n for n in range(1, 4))
COLUMN = {name: index for index, name in enumerate(rowwords.COLUMNS)}
SCROLL = 27  # pixels a step of the wheel's three
FRAME_MS = 25  # between two pictures while something is on its way (listmotion); else the window's own beat
DEAF = 0.4  # seconds a question's buttons take no click after they came to stand where they are
COMES = 0.3  # and a second line that says something new
TIPS = {listdraw.ALLOW: "This one time, as it stands here", listdraw.REFUSE: "No: its turn stops, as with No in its tab",
        listdraw.LOOK: "All of it, to allow or refuse it there"}


def in_hidden(hidden: set[str], session: Session) -> bool:
    return session.session_id in hidden


def bright(words: rowwords.RowWords) -> rowwords.RowWords:
    """An open session's row with its Project and Title in the plain ink: the terminal list dims them (no box to
    tick there), which in the window made the sessions at work look like the finished ones."""
    cells = list(words.cells)
    for name in ("project", "title"):
        at = COLUMN[name]
        cells[at] = [(part, "" if style == "dim" else style) for part, style in cells[at]]
    return rowwords.RowWords(tuple(cells), words.motion)


def drawer_key(key: str) -> str:
    """A row's key as the drawer and the Board know it: a team's row is the team's card."""
    return VM.TEAM_CARD + key[len(rowwords.TEAM_ROW):] if key.startswith(rowwords.TEAM_ROW) else key


def counted(row: listrows.Row) -> rowwords.Cell:
    """A team's Status as it is drawn: how many of its open members need you, wait, work or rest."""
    if not row.counts:
        return row.cell("status")
    return [("  " * (at > 0) + listrows.count_words(state, many), listdraw.HUE[state])
            for at, (state, many) in enumerate(row.counts)]


class Heights(QStyledItemDelegate):
    """A row's height, of listrows. The rest of a delegate is not asked: the table paints its rows itself."""

    def __init__(self, table: Table) -> None:
        super().__init__(table)
        self.table = table

    def sizeHint(self, option, index: QModelIndex) -> QSize:
        return QSize(1, self.table.drawn[index.row()].height if index.row() < len(self.table.drawn) else 1)


def wanted(row: listrows.Row) -> Permit | None:
    """What stands in it that your OK can be given for from here."""
    return row.second.wants if row.second is not None else None


def project_tint(session: Session | None) -> str:
    """A lone session's colour: its project's, as in Space."""
    if session is None or not session.project:
        return LONE_TINT
    return LONE_TINTS[zlib.crc32(session.project.encode("utf-8", "surrogatepass")) % len(LONE_TINTS)]


@dataclass(frozen=True)
class TurnAsk:
    """What Answer in a row is about: the note of what a turn ended by asking."""

    token: str


class Table(FaceMotion, QTreeView):
    """The list: rowwords' rows over the sessions shown (the window's filters), picker's columns or
    the live view's. picked: the row picked now, in the drawer's words ('' for none); ticking: a click on a
    session's box, or a closed team's (its key in the drawer's words, for the window to tick); menu: the
    picked row's menu asked for (a right-click on a row picks it; the menu key), where on the screen."""

    picked = Signal(str)
    open_requested = Signal(str)  # a session row double-clicked: its drawer key
    ticking = Signal(str)
    menu = Signal(QPoint)
    answer = Signal(object, int)  # a question's button clicked: its Asking, which option
    decided = Signal(object, bool)  # Allow once or Refuse clicked: its Permit, whether it is allowed
    look_asked = Signal(str, QRect)  # Look clicked, where not all of what a session wants stands in its row: its id, the button on the screen

    def __init__(self, accent: str, clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self.accent = accent
        self.clock = clock  # when a lit row goes out
        self.flash: dict[str, float] = {}  # session id -> when its row's light goes out
        self.snap: DashSnapshot | None = None
        self.shown: list[Session] = []
        self.live = self.read_live = False  # now, and when the rows were last given
        self.unfolded: set[str] = set()  # teams whose members are listed under them
        self.ticked: frozenset[str] = frozenset()  # the sessions ticked (Space), by id
        self.modes: Mapping[str, Mode] = {}  # how a session opens, where m changed it (the window's)
        self.tint_of_team: Callable[[str], str] | None = None  # Space's own (main): a team has one colour everywhere
        self.asks: Callable[[], Mapping[str, Asking]] = dict  # the questions that can be answered here (listanswers)...
        self.given: Callable[[str], int] = lambda _session: -1  # ...and which option one was given, on its way
        self.asked: dict[str, Asking] = {}  # as the rows were last made
        self.wants: Callable[[], Mapping[str, Permit]] = dict  # what your OK can be given for here
        self.questions: Callable[[], Mapping[str, Note]] = dict  # what turns ended by asking, by session
        self.over: tuple[str, int] | None = None  # the button under the pointer: whose, which
        self.down: tuple[str, int] | None = None  # the one pressed...
        self.down_for: Asking | Permit | None = None  # ...what it was about then...
        self.down_says = ""  # ...and what stood on it
        self.settled = 0.0  # when the buttons last came to stand where they are: a click before it was not for them
        self.stood = 0.0  # the same for what your OK is wanted for, which a scroll or another width moves too
        self.ticks: list[listmotion.Tick] = []  # your answers on their way to their faces
        self.listing: rowwords.Listing | None = None
        self.keys: list[str] = []
        self.sessions: list[Session | None] = []
        self.drawn: list[listrows.Row] = []
        self.tops: list[int] = [0]  # where each row begins, and where the last one ends
        self.by_state = True  # OPEN NOW by what is going on (VM.group's by_state_too); off, the terminal's order
        self.pick: str | None = None  # the key of the row picked
        self.hovered = ""  # the key of the one under the pointer...
        self.pointer: QPoint | None = None  # ...which is here
        self.row = 0
        self.width_now, self.model_shown = listrows.WHOLE, True  # letters of a title: all, cut only as it is drawn
        self.places = listrows.columns(800)
        self.motion = "full"  # the window's View ▸ Reduce motion
        self.now = 0.0  # the beat's moment, for the faces
        self.beat = 0
        self.still = QPixmap()  # all that stands still, as last drawn...
        self.still_of: tuple = ()  # ...of this size and scrolled so far
        self.stale: set[str] | None = None  # the rows to draw in it anew (None: all)
        self.lights: set[str] = set()  # the rows drawn lit
        self.moving: list[tuple[listdraw.Seat, str]] = []  # the faces in sight that move, and their colours
        self.spots: dict[str, tuple[listdraw.Seat, str]] = {}  # the same, by session
        self.tick_ground = QRegion()  # where their squares were drawn last
        self.glide: listmotion.Glide | None = None  # the rows under way, after a change
        self.notes: list[listmotion.Note] = []  # the messages on their way
        self.states: dict[str, str] = {}  # what each face showed at the last reading...
        self.shots: dict[tuple, Drawn] = {}
        self.due: set[str] = set()
        self.turns: dict[str, tuple[str, float]] = {}  # ...and what one that changed did before, and when
        self.news: dict[str, float] = {}  # the rows whose second line says something new, and since when
        self.runs = QTimer(self)  # while something is on its way
        self.runs.setInterval(FRAME_MS)
        self.runs.timeout.connect(self.go_on)
        self.setItemDelegate(Heights(self))
        self.grid = QStandardItemModel(0, len(rowwords.COLUMNS), self)
        self.setModel(self.grid)
        self.setRootIsDecorated(False)
        self.setItemsExpandable(False)
        self.setIndentation(0)
        self.setUniformRowHeights(False)
        self.setMouseTracking(True)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(SCROLL)
        header = self.header()
        header.setSectionsMovable(False)
        header.setMinimumSectionSize(1)
        header.setStretchLastSection(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setFont(look.ui_font(8.6))
        header.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.setStyleSheet(
            f"QTreeView {{ background:{look.GROUND}; border:none; outline:none; }}"
            f"QHeaderView, QHeaderView::section {{ background:{look.GROUND}; color:{look.QUIET}; border:none; }}"
            "QHeaderView::section { padding:9px 4px 9px 0; }")
        self.doubleClicked.connect(self._on_double_clicked)
        self.label_columns()

    # --- what it shows ----------------------------------------------------------------------------

    def set(self, snap: DashSnapshot, shown: list[Session], ticked: Collection[str] | None = None) -> None:
        """The list as the store read it, over the sessions shown (VM.visible with the window's filters,
        live when the live view is shown); ticked: the sessions ticked now (None: as they were)."""
        self.snap, self.shown = snap, shown
        if ticked is not None:
            self.ticked = frozenset(ticked)
        self.show_rows()
        if self.live != self.read_live:  # the first rows of the other view: there at once
            self.read_live, self.glide = self.live, None
            self.redraw()

    def set_ticked(self, ids: Collection[str]) -> None:
        if frozenset(ids) != self.ticked:
            self.ticked = frozenset(ids)
            self.show_rows()

    def set_live(self, live: bool) -> None:
        if live != self.live:
            self.live = live
            self.fit(force=True)
            self.glide = None

    def set_motion(self, motion: str) -> None:
        self.motion, self.shots = motion, {}
        if motion != "full":
            self.glide, self.notes, self.turns, self.news, self.ticks = None, [], {}, {}, []
            self.runs.stop()
        self.redraw()  # still now, or not any more

    def light(self, ids: Iterable[str]) -> None:
        """These sessions' rows lit (their state changed since the last reading), for FLASH_SECONDS: drawn
        at the next tick."""
        until = self.clock() + rowwords.FLASH_SECONDS
        self.flash.update(dict.fromkeys(ids, until))

    def label_columns(self) -> None:
        self.grid.setHorizontalHeaderLabels(list(rowwords.labels(self.live, self.model_shown)))

    def listing_now(self) -> rowwords.Listing | None:
        snap = self.snap
        if snap is None:
            return None
        grouped = VM.group(self.shown, snap.pinned, snap.team_states, teams_too=not self.live,
                           by_state_too=self.by_state)
        if self.live:  # no team has a row there, but who is in which says a member's cap (its context's share) and effort
            grouped = replace(grouped, members=VM.group(self.shown, snap.pinned, snap.team_states).members)
        return rowwords.Listing(
            grouped, snap.sessions, snap.team_states, self.accent, self.width_now, model_shown=self.model_shown,
            live=self.live, unfolded=frozenset(self.unfolded), selected=self.ticked, pinned=snap.pinned,
            is_hidden=partial(in_hidden, snap.hidden), armed=snap.armed, queued=snap.queued, tokens=snap.session_tokens,
            default_cap=picks.cap_tokens(picks.default_cap()), modes=dict(self.modes), star=rowwords.STILL_STAR)

    def show_rows(self) -> None:
        """The rows again: in place where they are the same rows, else made anew; the pick kept on its row,
        or on the one that took its place (VM.kept_row). What is read stays where it is: the list follows the pick
        only while that is in sight."""
        self.listing = listing = self.listing_now()
        if listing is None:
            return
        listed = rowwords.keys(listing)

        def words(key: str, session: Session | None) -> rowwords.RowWords:
            said = rowwords.row(listing, key, session)
            return bright(said) if self.by_state and session is not None and session.exit is Exit.RUNNING else said

        was = {row.key: (row, self.top_now(row.key, self.tops[at])) for at, row in enumerate(self.drawn)}
        offset, read = self.verticalOffset(), {self.keys[at]: self.tops[at] for at in self.in_sight()}
        follows = self.pick in read or not read
        asked = dict(self.asks())
        if asked.keys() - self.asked.keys() or any(asked[key].token != one.token for key, one in self.asked.items() if key in asked):
            self.settled = self.clock() + DEAF
        self.asked = asked
        with picks.read_once():  # not once a row
            before, self.drawn = self.drawn, listrows.rows(listing, words, asked, wants=self.wants())
            self.drawn = listrows.with_questions(self.drawn, self.questions())
        if {wants.token for wants in map(wanted, self.drawn) if wants} - {wants.token for wants in map(wanted, before) if wants}:
            self.moved()
        keys = [key for key, _ in listed]
        same, high = keys == self.keys, [row.height for row in self.drawn]
        moved = not same or high != [row.height for row in before]
        self.keys, self.sessions = keys, [session for _, session in listed]
        self.tops = [0, *accumulate(high)]
        if same:
            self.redraw({row.key for row, was in zip(self.drawn, before, strict=True) if row != was})
            for at, row in enumerate(self.drawn):
                if row != before[at]:
                    self.tell(at, row)
            if moved:
                self.scheduleDelayedItemsLayout()
                self.redraw()
        else:
            self.grid.removeRows(0, self.grid.rowCount())
            for at, row in enumerate(self.drawn):
                items = [QStandardItem() for _ in rowwords.COLUMNS]
                kind = "heading" if row.kind == "group" else "team" if row.kind.endswith("team") else "session"
                for item in items:
                    item.setData(kind, KIND)
                    item.setData(row.key, KEY)
                    if kind == "heading":
                        item.setFlags(Qt.ItemFlag.ItemIsEnabled)  # never picked
                self.grid.appendRow(items)
                self.tell(at, row)
            self.redraw()
        place = VM.kept_row(keys, self.pick, self.row, True)
        place = self.off_heading(place if place is not None else 0, 1)
        picked = self.pick
        if place is None:
            self.pick, self.row = None, 0
            self.clearSelection()
        else:
            self.pick, self.row = keys[place], place
            if self.currentIndex().row() != place:
                self.setAutoScroll(follows)
                self.setCurrentIndex(self.grid.index(place, 0))
                self.setAutoScroll(True)
        if moved and self.isVisible():
            self.executeDelayedItemsLayout()
            if not follows and offset:
                went = sorted(top - read[key] for key, top in zip(keys, self.tops, strict=False) if key in read)
                self.verticalScrollBar().setValue(offset + (went[len(went) // 2] if went else 0))
            self.point_again()
            self.settled = max(self.settled, self.clock() + DEAF)
        self.see_changes(was, self.verticalOffset() - offset)
        if self.pick != picked:
            self.redraw({picked or "", self.pick or ""})
            self.picked.emit(drawer_key(self.pick or ""))

    def moved(self) -> None:
        """What your OK is wanted for has come, or stands elsewhere: for a moment no click is meant for it."""
        self.stood = self.clock() + DEAF

    def tell(self, at: int, row: listrows.Row) -> None:
        """A row's words into the model: what a screen reader is told, whole, whatever is cut in its drawing."""
        for name, column in COLUMN.items():
            team = name == "status" and self.by_state and row.kind in ("team", "open_team")
            parts = counted(row) if team else row.cell(name)
            item = self.grid.item(at, column)
            if item.data(PARTS) != parts:
                item.setData(parts, PARTS)
            words = row.status if name == "status" and row.status else "".join(part for part, _style in parts)
            if name == "title" and row.second is not None:
                said = row.second
                parts = (said.who, said.what, said.words) if said.wants is not None else (said.who, said.words, said.what)
                words = ". ".join(filter(None, (words, " ".join(filter(None, parts)),
                                                " or ".join(said.options))))
            if item.data(Qt.ItemDataRole.AccessibleTextRole) != words:
                item.setData(words, Qt.ItemDataRole.AccessibleTextRole)

    def off_heading(self, row: int, step: int) -> int | None:
        """The nearest row from this one that is not a heading, this way first, then the other."""
        for direction in (step, -step):
            at = row
            while 0 <= at < len(self.keys) and self.keys[at].startswith(rowwords.HEADING):
                at += direction
            if 0 <= at < len(self.keys):
                return at
        return None

    # --- its colours ------------------------------------------------------------------------------

    def team_tint(self, name: str) -> str:
        if self.tint_of_team is not None:
            return self.tint_of_team(name)
        return TINTS[zlib.crc32(name.encode("utf-8")) % len(TINTS)]

    def lone_tint(self, key: str) -> str:
        """A lone session's: its project's hue, as in Space; in the live view, where no team has a row, a member's is its
        team's."""
        team = self.listing.grouped.members.get(key, ("",))[0] if self.listing is not None else ""
        if team:
            return self.team_tint(team)
        session = self.snap.sessions.get(key) if self.snap is not None else None
        return project_tint(session)

    def lit(self, key: str) -> float:
        """How much light is left on a row whose state just changed: fading, or held till it goes out (less motion)."""
        left = self.flash.get(key, 0.0) - self.clock()
        return 0.0 if left <= 0 else min(1.0, left / rowwords.FLASH_SECONDS) if self.motion == "full" else 1.0

    def see(self) -> listdraw.See:
        return listdraw.See(self.places, self.team_tint, self.lone_tint, self.pick or "", self.hovered, self.live, self.lit, self.stands,
                            self.come)

    def stands(self, second: listrows.Second, option: int) -> str:
        """How an answer's button stands (listdraw.See)."""
        given, here = self.given(second.session), (second.session, option)
        if given >= 0:
            return "down" if given == option else "off"
        return "down" if self.down == here == self.over else "on" if self.over == here and self.down is None else ""

    def come(self, key: str) -> float:
        """How far a second line that says something new has come."""
        return poses.smooth((self.clock() - self.news[key]) / COMES) if key in self.news else 1.0

    # --- painting ---------------------------------------------------------------------------------

    def redraw(self, keys: Collection[str] | None = None) -> None:
        """These rows are to be drawn anew (None: all)."""
        if keys is None:
            self.stale = None
            self.viewport().update()
            return
        if self.stale is not None:
            self.stale |= set(keys)
        for at in self.in_sight():
            if self.keys[at] in keys:
                self.viewport().update(self.box(at).toRect())

    def in_sight(self) -> range:
        """The rows in the viewport."""
        top = self.verticalOffset()
        first = max(0, bisect_right(self.tops, top) - 1)
        last = bisect_right(self.tops, top + self.viewport().height() - 1)
        return range(min(first, len(self.drawn)), min(last, len(self.drawn)))

    def box(self, at: int) -> QRectF:
        """A row's place in the viewport, across all of it."""
        return QRectF(0, self.tops[at] - self.verticalOffset(), self.viewport().width(), self.drawn[at].height)

    def keep_still(self) -> None:
        """The picture of all that stands still: made anew, or its stale rows alone."""
        port, ratio = self.viewport(), self.devicePixelRatioF()
        made_of = (port.size(), ratio, self.verticalOffset(), self.places)
        if made_of != self.still_of or self.stale is None:
            self.still = QPixmap(max(1, math.ceil(port.width() * ratio)), max(1, math.ceil(port.height() * ratio)))
            self.still.setDevicePixelRatio(ratio)
            self.still.fill(QColor(look.GROUND))
            self.still_of, self.stale = made_of, None
        elif not self.stale:
            return
        see, painter, moving = self.see(), QPainter(self.still), []
        try:
            for at in self.in_sight():
                row, box = self.drawn[at], self.box(at)
                anew = self.stale is None or row.key in self.stale
                if anew and self.stale is not None:
                    painter.fillRect(box, QColor(look.GROUND))
                if anew:
                    listdraw.draw_row(painter, row, box, see)
                awake = row.text("sel") == "[x]"
                painter.save()
                painter.setClipRect(box)  # a face's edge does not reach into its neighbour's row
                for seat in listdraw.seats(row, box, see.columns):
                    tint = see.tint(row)
                    if seat.head.opened and self.motion != "off":
                        moving.append((seat, tint))
                    if not anew:
                        continue
                    painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
                    listdraw.draw_round(painter, seat)
                    if not seat.head.opened or self.motion == "off":
                        listdraw.draw_face(painter, seat, tint, awake=awake)
                painter.restore()
        finally:  # left open, it would end the program with the picture
            painter.end()
        self.moving, self.stale = moving, set()
        self.spots = {seat.key: (seat, tint) for seat, tint in moving}
        self.forget_faces()

    def paintEvent(self, event) -> None:
        self.executeDelayedItemsLayout()
        if self.glide is not None:
            self.paint_glide()
            return
        self.keep_still()
        painter = QPainter(self.viewport())
        painter.drawPixmap(0, 0, self.still)  # all of it, Qt paints only where it was asked: taken out part by part, rounded
        # to whole pixels, a beat shifted the letters round a face on a screen of 125 or 150 %
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        for seat, tint in self.moving:
            if event.region().intersects(self.round_of(seat)):
                self.show_face(painter, seat, tint)
        self.due.clear()
        self.draw_notes(painter)
        painter.end()

    def paint_glide(self) -> None:
        """All of it, with its rows on their way."""
        assert self.glide is not None
        painter, spots, see = QPainter(self.viewport()), {}, self.see()
        painter.fillRect(self.viewport().rect(), QColor(look.GROUND))

        def face(p: QPainter, seat: listdraw.Seat, row: listrows.Row, share: float) -> None:
            p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
            tint = see.tint(row)
            listdraw.draw_round(p, seat, share)
            if seat.head.opened:
                spots[seat.key] = (seat, tint)
                self.draw_face(p, seat, tint, share)
            else:
                listdraw.draw_face(p, seat, tint, awake=row.text("sel") == "[x]", alpha=share)

        listmotion.draw_glide(painter, self.glide, self.clock(), self.drawn, self.tops, self.verticalOffset(),
                              self.viewport().height(), see, face)
        self.spots = spots
        self.draw_notes(painter)
        painter.end()

    # --- room -------------------------------------------------------------------------------------

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fit()

    def fit(self, force: bool = False) -> None:
        """The columns in the width there is; the model's goes first (listrows.columns)."""
        places = listrows.columns(max(1, self.viewport().width()), self.live, listdraw.scale())
        if places == self.places and not force:
            return
        self.places = places
        self.moved()
        shown = bool(places["model"].width)
        header = self.header()
        header.setSectionHidden(COLUMN["model"], not shown)
        for name, column in list(COLUMN.items())[:-1]:
            if places[name].width and header.sectionSize(column) != places[name].width:
                header.resizeSection(column, places[name].width)
        if force or shown != self.model_shown:
            self.model_shown = shown
            self.label_columns()
            self.show_rows()
        self.redraw()

    # --- picking ----------------------------------------------------------------------------------

    def currentChanged(self, current: QModelIndex, previous: QModelIndex) -> None:
        super().currentChanged(current, previous)
        row = current.row()
        if not 0 <= row < len(self.keys):
            return
        if self.keys[row].startswith(rowwords.HEADING):  # on past it, the way the cursor went
            place = self.off_heading(row, 1 if row >= previous.row() else -1)
            if place is not None:
                self.setCurrentIndex(self.grid.index(place, 0))
            return
        if self.keys[row] != self.pick:
            self.redraw({self.pick or "", self.keys[row]})
            self.pick, self.row = self.keys[row], row
            self.picked.emit(drawer_key(self.pick))

    def show_key(self, key: str) -> bool:
        """Pick this row (a session's id or a team's card), unfolding its team for a member; False when
        it is not in the list."""
        if key.startswith(VM.TEAM_CARD):
            key = rowwords.TEAM_ROW + key[len(VM.TEAM_CARD):]
        listing = self.listing
        if key not in self.keys and listing is not None and key in listing.grouped.members:
            self.unfolded.add(listing.grouped.members[key][0])
            self.show_rows()
        if key not in self.keys:
            return False
        self.setCurrentIndex(self.grid.index(self.keys.index(key), 0))
        return True

    def fold(self, name: str) -> None:
        """A team's members listed under its row, or folded into it again."""
        self.unfolded ^= {name}
        self.show_rows()

    def fold_teams(self) -> bool:
        """E: every team in the list unfolded, or every one folded again when all of them were (one that
        came in since makes the next press unfold); the pick on its team's row when it folded away. False
        when the list has no team."""
        names = {key[len(rowwords.TEAM_ROW):] for key in self.keys if key.startswith(rowwords.TEAM_ROW)}
        if not names:
            return False
        pick = self.pick
        self.unfolded = self.unfolded - names if names <= self.unfolded else self.unfolded | names
        self.show_rows()
        listing = self.listing
        if pick is not None and pick not in self.keys and listing is not None and pick in listing.grouped.members:
            self.show_key(VM.TEAM_CARD + listing.grouped.members[pick][0])
        return True

    def step(self, by: int) -> None:
        """The pick a row down (by 1) or up (-1), past the headings, as the arrows move it."""
        if self.keys:
            place = self.off_heading(max(0, min(self.row + by, len(self.keys) - 1)), by)
            if place is not None:
                self.setCurrentIndex(self.grid.index(place, 0))

    def _on_double_clicked(self, index: QModelIndex) -> None:
        key = index.data(KEY) or ""
        if key.startswith(rowwords.TEAM_ROW):
            self.fold(key[len(rowwords.TEAM_ROW):])
            return
        if key and not key.startswith(rowwords.HEADING):
            self.open_requested.emit(drawer_key(key))

    def fold_at(self, index: QModelIndex) -> None:
        key = index.data(KEY) or ""
        if key.startswith(rowwords.TEAM_ROW):
            self.fold(key[len(rowwords.TEAM_ROW):])

    def mousePressEvent(self, event) -> None:
        if self.press_button(event):
            return
        index = self.indexAt(event.position().toPoint())
        super().mousePressEvent(event)
        if index.isValid() and index.column() == COLUMN["sel"] and event.button() == Qt.MouseButton.LeftButton:
            box = "".join(words for words, _ in index.data(PARTS) or [])
            if box.startswith("["):  # a box: a session's, or a closed team's
                self.ticking.emit(drawer_key(index.data(KEY) or ""))
            else:
                self.fold_at(index)  # the ▸ of an open team's row

    def contextMenuEvent(self, event) -> None:
        """A right-click on a row: picked, then its menu (on a heading: nothing); the menu key: the picked
        row's, at the row."""
        if event.reason() == QContextMenuEvent.Reason.Keyboard:
            index = self.currentIndex()
            if self.pick is None or not index.isValid():
                event.ignore()
                return
            rect = self.visualRect(self.grid.index(index.row(), COLUMN["title"]))
            at = self.viewport().mapToGlobal(QPoint(rect.left() + 24, rect.center().y()))
        else:
            index = self.indexAt(event.pos())
            if not index.isValid() or self.keys[index.row()].startswith(rowwords.HEADING):
                event.ignore()
                return
            self.setCurrentIndex(self.grid.index(index.row(), 0))
            at = event.globalPos()
        self.setFocus()
        self.menu.emit(at)

    # --- answers ----------------------------------------------------------------------------------

    def button_at(self, spot: QPoint) -> tuple[str, int] | None:
        """The button there: whose question or wish, which of its buttons."""
        index = self.indexAt(spot)
        if self.glide is not None or not index.isValid() or index.row() >= len(self.drawn):
            return None
        row = self.drawn[index.row()]
        if row.second is None or (row.second.wants is None and not row.second.turn and row.second.session not in self.asked):
            return None
        for n, (_words, box) in enumerate(listdraw.answers(row, self.box(index.row()), self.places)):
            if box.contains(QPointF(spot)):
                return row.second.session, n
        return None

    def about(self, spot: QPoint) -> tuple[Asking | Permit | None, str, QRectF]:
        """What the button there is about, what stands on it, and its place."""
        there, at = self.button_at(spot), self.indexAt(spot).row()
        if there is None:
            return None, "", QRectF()
        row = self.drawn[at]
        words, box = listdraw.answers(row, self.box(at), self.places)[there[1]]
        if row.second.turn:
            return TurnAsk(row.second.turn), words, box
        return row.second.wants or self.asked[there[0]], words, box

    def redraw_question(self, session: str) -> None:
        self.redraw({row.key for row in self.drawn if row.second is not None and row.second.session == session})

    def point_button(self, spot: QPoint | None) -> None:
        over = self.button_at(spot) if spot is not None else None
        if over == self.over:
            return
        was, self.over = self.over, over
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)
        for one in {one[0] for one in (was, over) if one is not None}:
            self.redraw_question(one)

    def press_button(self, event) -> bool:
        """A press on an answer's button is its alone: the row is not picked, nothing opens."""
        spot = event.position().toPoint()
        if event.button() != Qt.MouseButton.LeftButton or (there := self.button_at(spot)) is None:
            return False
        about, says, _box = self.about(spot)
        if self.given(there[0]) < 0 and self.clock() >= max(self.settled, self.stood if isinstance(about, Permit) else 0.0):
            self.down, self.down_for, self.down_says = there, about, says
            self.point_button(spot)
            self.redraw_question(there[0])
        event.accept()
        return True

    def mouseReleaseEvent(self, event) -> None:
        if self.down is None or event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return
        (session, option), self.down = self.down, None
        asked, self.down_for = self.down_for, None
        self.redraw_question(session)
        spot = event.position().toPoint()
        now, says, box = self.about(spot)
        if self.button_at(spot) == (session, option) and asked is not None and now is not None and now.token == asked.token \
                and says == self.down_says:  # not another one by now
            if isinstance(asked, Asking):
                self.answer.emit(asked, option)
            elif isinstance(asked, TurnAsk) or says == listdraw.LOOK:
                port = self.viewport()
                self.look_asked.emit(session, QRect(port.mapToGlobal(box.topLeft().toPoint()), box.size().toSize()))
            else:
                self.decided.emit(asked, says == listdraw.ALLOW)
        event.accept()

    def mouseDoubleClickEvent(self, event) -> None:
        if not self.press_button(event):
            super().mouseDoubleClickEvent(event)

    def answered(self, session: str, refused: bool = False) -> None:
        """A session has your answer: the tick goes from its button to its face. refused: what it wanted, a cross over it."""
        if self.motion == "off" or not self.isVisible() or session not in self.spots:
            return
        face, option = self.spots[session][0], max(0, self.given(session))  # none: from Look, on its card
        for at in self.in_sight():
            row = self.drawn[at]
            if row.second is None or row.second.session != session:
                continue
            boxes = listdraw.answers(row, self.box(at), self.places)
            if 0 <= option < len(boxes):
                self.ticks.append(listmotion.Tick(self.clock(), session, boxes[option][1].center() - face.at, refused))
                self.runs.start()

    # --- the pointer ------------------------------------------------------------------------------

    def point_at(self, key: str) -> None:
        if key != self.hovered:
            was, self.hovered = self.hovered, key
            self.redraw({was, key})

    def mouseMoveEvent(self, event) -> None:
        super().mouseMoveEvent(event)
        self.pointer = event.position().toPoint()
        self.point_again()

    def point_again(self) -> None:
        """Another row, or button, may have come under the pointer."""
        self.point_button(self.pointer)
        index = self.indexAt(self.pointer) if self.pointer is not None else QModelIndex()
        self.point_at(self.keys[index.row()] if index.isValid() and index.row() < len(self.keys) else "")

    def scrollTo(self, index: QModelIndex, hint=QAbstractItemView.ScrollHint.EnsureVisible) -> None:
        super().scrollTo(index, hint)
        below = self.visualRect(index).bottom() + 1 - self.viewport().height()
        if 0 < below <= 2:  # the tree's own reckoning leaves a row's last line under the edge
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() + below)

    def scrollContentsBy(self, dx: int, dy: int) -> None:
        super().scrollContentsBy(dx, dy)
        self.moved()
        self.point_again()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.moved()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self.pointer = None
        self.point_again()

    def viewportEvent(self, event) -> bool:
        if event.type() == QEvent.Type.ToolTip and isinstance(event, QHelpEvent):
            index = self.indexAt(event.pos())
            words, place = "", QRect()
            if (button := self.button_at(event.pos())) is not None:
                about, says, _box = self.about(event.pos())
                words = TIPS[says] if isinstance(about, Permit) else about.questions[0].options[button[1]].description
            elif index.isValid() and index.row() < len(self.drawn):
                words, place = listdraw.hint(self.drawn[index.row()], self.box(index.row()), self.see(), QPointF(event.pos()))
            if words:
                QToolTip.showText(event.globalPos(), look.tip(words), self.viewport(), place)
            else:
                QToolTip.hideText()
            return True
        return super().viewportEvent(event)

    # --- what is on its way -----------------------------------------------------------------------

    def top_now(self, key: str, top: float) -> float:
        return top if self.glide is None else self.glide.top(key, top, self.clock())

    def see_changes(self, was: Mapping[str, tuple[listrows.Row, float]], scrolled: float) -> None:
        """The rows were made again: those that belong elsewhere go there from where they were seen (the list may have
        been scrolled meanwhile), a face in another state turns to it."""
        was = {key: (row, top + scrolled) for key, (row, top) in was.items()} if scrolled else was
        states = {}
        for row in self.drawn:
            states.update({head.session or f"{row.team}/{head.name}": head.state for head in row.heads if head.opened})
            if row.opened and row.kind in ("session", "member"):
                states[row.key] = row.state
        now, before, self.states = self.clock(), self.states, states
        if self.motion != "full" or not self.isVisible():
            self.glide = None
            return
        self.turns = {key: turn for key, turn in self.turns.items() if now - turn[1] < poses.TURN and key in states}
        self.turns.update({key: (before[key], now) for key, state in states.items() if before.get(key, state) != state})
        self.news.update({row.key: now for row in self.drawn if row.second is not None and row.key in was
                          and was[row.key][0].kind == row.kind and was[row.key][0].second != row.second})
        on = listmotion.glide(was, self.drawn, self.tops, now)
        if on is not None:
            self.glide = on
            self.settled = now + listmotion.MOVE + DEAF
            self.redraw()
        elif was.keys() != set(self.keys):  # another list altogether: what was under way in the old one is over
            self.glide = None
        if on is not None or self.turns or self.news:
            self.runs.start()

    def go_on(self) -> None:
        """One picture more of what is on its way: all of the list while rows move, else round the faces it is about."""
        now = self.now = self.clock()
        if self.glide is not None:
            if self.glide.part(now) >= 1:
                self.glide = None
                self.redraw()
            self.viewport().update()
        busy = {key for key, (_, when) in self.turns.items() if now - when < poses.TURN + FRAME_MS / 1000}
        room = QRegion()
        for note in self.notes:
            busy |= {note.a, note.b}
            if note.flies and note.a in self.spots and note.b in self.spots:
                room += listmotion.reach_of(self.spots[note.a][0].at, self.spots[note.b][0].at).toAlignedRect()
        for tick in self.ticks:
            busy.add(tick.key)
            if tick.key in self.spots:
                here = QRegion()
                for square in self.squares_of(tick):
                    here += QRectF(square.x, square.y, 0, 0).adjusted(-6, -6, 6, 6).toAlignedRect()
                room += here + self.tick_ground
                self.tick_ground = here
        self.ticks = [tick for tick in self.ticks if not tick.over_with(now)]
        for key in busy & self.spots.keys():
            room += self.round_of(self.spots[key][0]).adjusted(-3, -3, 3, 3)
        self.viewport().update(room)
        if self.news:
            self.redraw(self.news)
            self.news = {key: when for key, when in self.news.items() if now - when < COMES}
        self.notes = [note for note in self.notes if not note.over(now)]
        if self.glide is None and not busy and not self.news:
            self.runs.stop()

    # --- motion -----------------------------------------------------------------------------------

    def tick(self, seconds: float) -> None:
        """A beat: the faces in sight that move at this one (poses.beats: one that rests or waits seldom does), each
        painted alone, and a row lit after a change fading. Calm: a lit row is held till it goes out. No motion: the
        faces stand still, a lit row is held too."""
        if self.listing is None or not self.isVisible():
            return
        if self.flash:
            lit, now = set(self.flash), self.clock()
            if self.motion == "full" or any(until <= now for until in self.flash.values()) or not lit <= self.lights:
                self.redraw(lit)
            self.flash = {sid: until for sid, until in self.flash.items() if until > now}
            self.lights = set(self.flash)
        self.now = seconds
        if self.motion == "off" or not self.moving or self.glide is not None:
            return
        self.beat += 1
        resting = sum(seat.head.state == "idle" for seat, _ in self.moving)
        for at, (seat, _tint) in enumerate(self.moving):
            state = seat.head.state
            if state == "idle" and not poses.in_turn(seat.key, seconds, resting):
                continue
            if (at + self.beat) % poses.beats(state, seat.key, seconds, seat.r) == 0:
                self.due.add(seat.key)
                self.viewport().update(self.round_of(seat))
