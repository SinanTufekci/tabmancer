"""The Sessions panel's Table and Live views: the terminal dashboard's list, row for row and word for
word. The rows, their order, every cell's words and colours, a team's chips and its tree come from
rowwords (one copy with the terminal's list); this draws them: each cell's parts in their colours
(a badge's background behind its words), the headings over the groups, the turning star, its sweep
of light and the red pulse as the window's motion allows, and a row's Status lit for a moment after its
state changed (rowwords.changed), as in the terminal: fading, or held then put out with less motion.

The pick is shared with the Board's: it goes out (picked) in the drawer's words, a session's id or a
team's card (viewmodel.TEAM_CARD + its name). A team's row unfolds its members under it (e, a click on
its ▸, a double-click; E every team), as in the terminal, where Enter on it opens the team's view (in
the window, the Teams panel eased onto it); the cursor never rests on a heading. A row ticked (Space, or a click
on its [ ]) shows [x], as there; the Open as column says how m left it.

Look 2 (Sinan's pick, 2026-11-30): the same words, drawn as an app draws them: the window's font (mono for ids,
models and numbers), the signs painted (signs), a context bar as one bar, the picked row a raised band with the
accent bar. A Status is its sign and words in its colour, on no box: only what needs you keeps a filled red pill
(Sinan's pick 2, 2026-12-02), and a state just changed lights a pill for a moment (rowwords.lit). What moves is calm: one at work has an arc going round (never the
star's frames), what needs you breathes. A faint line (look.LINE) parts the columns from Project's right on,
the panel's full height, its head too (Sinan's pick A, 2026-12-02); none between the tick box and Project.

Sorted by state (Sinan, 2026-12-02): OPEN NOW goes by what is going on (viewmodel.group, by_state_too), a team
as one block at its most urgent member's place, the lead first in it; a team's row says that member's state on
its Status (head_status), the others counted beside it. The terminal's list keeps its order."""

from __future__ import annotations

import math
import re
import time
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import replace
from functools import partial

from PySide6.QtCore import QModelIndex, QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QContextMenuEvent,
    QFont,
    QFontMetricsF,
    QPainter,
    QPen,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QStyle, QStyledItemDelegate, QTreeView

from .. import picks, rowwords
from .. import viewmodel as VM
from ..launch import Mode
from ..palette import mix
from ..sessions import Exit, Session
from ..store import DashSnapshot
from . import look, signs

KEY, PARTS, KIND, MOTION = (Qt.ItemDataRole.UserRole + n for n in range(1, 5))
SIZE = 9.5  # the table's words, in points
PAD = 10  # pixels of room either side of a column's words
LINE = 2.2  # a row's height, in lines of its words: room around its pills
HEAD_LINES = 1.6  # a heading's row, in rows: room over it, as the terminal sets it apart
FIRST = 5  # the first column's own room: its sign clear of the picked row's accent bar
RULED = 2  # the first column with a line at its left: Title (the tick box and Project go together)
BAND_IN = 6  # the picked (or hovered) row's band: in this far from the panel's sides
PILL_PAD, PILL_V, CHIP_PAD = 8, 3, 5  # a Status pill's room beside and over its words; a badge's beside them
BAR_CELL, BAR_HIGH, BAR_EMPTY = 0.75, 4.0, look.TRACK  # a context bar: a ▰'s share of a sign, its height, the empty
MONO_COLUMNS = frozenset({"sel", "model", "exit", "active"})  # models and numbers: mono; the rest the window's font
SAMPLE = "Rate limiting for the public API, abcdefghijklmnopqrstuvwxyz"  # a title's letters: how wide one is
COLUMN = {name: index for index, name in enumerate(rowwords.COLUMNS)}


def in_hidden(hidden: set[str], session: Session) -> bool:
    return session.session_id in hidden


def still_star(parts: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """A Status cell as rowwords.moving turned it, its star back on the still one: the window turns an arc
    instead (signs.WORKING at Table.phase)."""
    if parts and parts[0][0][:1] in rowwords.STAR and parts[0][0][1:] == " ":
        return [(f"{signs.WORKING} ", parts[0][1]), *parts[1:]]
    return parts


def head_status(listing: rowwords.Listing, key: str, words: rowwords.RowWords) -> tuple[rowwords.RowWords, int]:
    """A team's row with its most urgent open member's Status (its own row's words: the pill) first and the other
    open members counted beside it, as the terminal's team row counts them; how many parts the pill takes. A team
    with nobody open as it was, no pill."""
    open_now = [s for _, s in rowwords.team_members(listing, key.removeprefix(rowwords.TEAM_ROW))
                if s.exit is Exit.RUNNING]
    if not open_now:
        return words, 0
    urgent = min(open_now, key=VM.urgency)  # the lead first among equals (the block's order)
    column = COLUMN["status"]
    pill = still_star(rowwords.row(listing, urgent.session_id, urgent).cells[column])
    doing = Counter(VM.state_id(s) for s in open_now if s is not urgent)
    order = list(rowwords.TEAM_GLYPHS)
    counted = []
    for what in sorted(doing, key=lambda state: order.index(state) if state in order else len(order)):
        glyph, style = rowwords.TEAM_GLYPHS.get(what, ("●", rowwords.MUTED))
        counted.append((f"  {glyph} {doing[what]}", style))
    cells = list(words.cells)
    cells[column] = [*pill, *counted]
    return rowwords.RowWords(tuple(cells), words.motion), len(pill)


SQUEEZES = 3  # how many times the title is cut more, at most, till the columns fit the room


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


class Cells(QStyledItemDelegate):
    """Draws a cell's parts (rowwords), each in its style (look.ink): a BASED column's first part's style under
    the rest; a heading's words on its row's last line. Look 2: words in the window's own font, mono where they
    are ids, models and numbers (MONO_COLUMNS); signs painted (signs), a session's Status as a pill, a context bar
    as one bar, a badge with small corners; the picked row a raised band with the accent bar at its left, the
    one under the mouse a lighter one."""

    def __init__(self, table: Table) -> None:
        super().__init__(table)
        self.table = table
        self.font = look.ui_font(SIZE)
        self.bold = look.ui_font(SIZE, bold=True)
        self.metrics = QFontMetricsF(self.font)
        self.bold_metrics = QFontMetricsF(self.bold)
        self.accent = table.accent
        self.by_column = []  # each column's (font, bold font, their metrics)
        for name in rowwords.COLUMNS:
            plain, bold = (look.font(SIZE), look.font(SIZE, bold=True)) if name in MONO_COLUMNS else (self.font,
                                                                                                    self.bold)
            self.by_column.append((plain, bold, QFontMetricsF(plain), QFontMetricsF(bold)))

    def line(self) -> float:
        return round(self.metrics.height() * LINE)

    def cell(self) -> float:
        """One of the terminal's cells, as the title's letters are drawn here (a little over their mean): the
        room rowwords sizes the title in."""
        return self.metrics.horizontalAdvance(SAMPLE) / len(SAMPLE) * 1.04

    def fonts(self, column: int | None) -> tuple[QFont, QFont, QFontMetricsF, QFontMetricsF]:
        return (self.by_column[column] if column is not None
                else (self.font, self.bold, self.metrics, self.bold_metrics))

    def measured(self, parts: list[tuple[str, str]], column: int | None = None) -> float:
        """How wide the parts are drawn, signs and chips and all, without the cell's padding."""
        _plain, _bold, plain_metrics, bold_metrics = self.fonts(column)
        pill = column is not None and rowwords.COLUMNS[column] == "status"
        total = 0.0
        for words, style in parts:
            ink = look.ink(style)
            metrics = bold_metrics if ink.bold else plain_metrics
            total += sum(piece_width(kind, value, metrics) for kind, value in signs.pieces(words))
            if ink.background and not pill:
                total += 2 * CHIP_PAD
        return total

    def wide(self, parts: list[tuple[str, str]], column: int | None = None) -> float:
        """How wide the cell is drawn, padding and all, in the fonts it is drawn in: a Status on a pill its room
        either side, one on none the room before a team's counts."""
        drawn = self.measured(parts, column)
        if column is not None and rowwords.COLUMNS[column] == "status" and parts:
            drawn += (2 if pill_fill([(words, *look.ink(style).drawn()) for words, style in parts]) else 1) * PILL_PAD
        return drawn + 2 * PAD + (FIRST if column == 0 else 0)

    def sizeHint(self, option, index: QModelIndex) -> QSize:
        lines = HEAD_LINES if index.data(KIND) == "heading" else 1
        return QSize(int(self.wide(index.data(PARTS) or [], index.column())) + 1, int(self.line() * lines))

    def paint(self, painter: QPainter, option, index: QModelIndex) -> None:
        painter.save()
        rect = QRectF(option.rect)
        painter.setClipRect(rect)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        kind, column = index.data(KIND), index.column()
        name = rowwords.COLUMNS[column]
        line = self.line()
        top = rect.bottom() + 1 - line
        row = QRectF(rect.left(), top, rect.width(), line)
        if kind != "heading":
            picked = bool(option.state & QStyle.StateFlag.State_Selected)
            if picked or option.state & QStyle.StateFlag.State_MouseOver:
                view = option.widget
                width = view.viewport().width() if view is not None else rect.right() + 1
                band(painter, QRectF(BAND_IN, rect.top() + 2, width - 2 * BAND_IN, rect.height() - 4), picked,
                     self.accent)
        parts = index.data(PARTS) or []
        if kind == "heading" and name == "exit" and len(parts) == 1 and parts[0][0] == "process":
            painter.restore()
            return
        arcs = self.table.arcs[(index.row(), column)] = []  # where its arcs are, for a tick to paint them alone
        under = look.ink(parts[0][1]) if parts and name in rowwords.BASED else look.Ink()
        plain, bold, plain_metrics, bold_metrics = self.by_column[column]
        mid = top + line / 2
        x = rect.left() + PAD + (FIRST if column == 0 else 0)
        drawn = [(words, *look.ink(style).over(under).drawn()) for words, style in parts]
        sign_colour = None
        pilled = 0  # the parts on the Status pill: a session's all, a team's its most urgent member's (head_status)
        if name == "status":
            pilled = len(drawn) if kind == "session" else self.table.pills.get(index.row(), 0) if kind == "team" else 0
        pad = 0.0  # the pill's room either side of its words (none: no pill)
        if pilled:  # its sign and words in their colour; on a pill only when needs you (or just lit)
            inside = drawn[:pilled]
            sign_colour = main_colour(inside)
            fill = pill_fill(inside)
            if fill is not None:
                pad = PILL_PAD
                high = plain_metrics.height() + 2 * PILL_V
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(fill))
                painter.drawRoundedRect(QRectF(x, mid - high / 2, self.measured(parts[:pilled], column) + 2 * pad,
                                               high), look.RADIUS_SMALL, look.RADIUS_SMALL)
            x += pad
            drawn = [(words, colour, None, is_bold, italic) for words, colour, _bg, is_bold, italic in inside] +                 drawn[pilled:]
        bars = [words for words, *_rest in drawn if words and set(words) <= signs.BAR]
        share = next((int(found.group(1)) / 100 for words, *_rest in drawn
                      if (found := re.search(r"(\d+)%", words))), None)
        bar_done = False
        for at, (words, colour, background, is_bold, italic) in enumerate(drawn):
            if at == pilled and pilled:  # past the Status: the pill's room on its right or a gap, the counts after
                x += PILL_PAD
                sign_colour = None
            font, metrics = (bold, bold_metrics) if is_bold else (plain, plain_metrics)
            if italic:
                font = QFont(font)
                font.setItalic(True)
                metrics = QFontMetricsF(font)
            painter.setFont(font)
            s = signs.size_for(metrics)
            baseline = mid - metrics.height() / 2 + metrics.ascent()
            if background:  # a badge: its words on a chip with small corners
                high = metrics.height() + 2 * PILL_V
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(background))
                painter.drawRoundedRect(QRectF(x, mid - high / 2, sum(piece_width(kind_, value, metrics) for
                                                                      kind_, value in signs.pieces(words))
                                               + 2 * CHIP_PAD, high), look.RADIUS_SMALL, look.RADIUS_SMALL)
                x += CHIP_PAD
            for piece, value in signs.pieces(words):
                room = piece_width(piece, value, metrics)
                if piece == "sign":
                    signs.draw(painter, value, x + s / 2, mid, s, sign_colour or colour, self.table.phase)
                    if value == signs.WORKING:
                        arcs.append(QRectF(x, mid - s / 2, s, s).translated(-rect.topLeft()))
                elif piece == "box":
                    signs.draw_box(painter, value, x + s / 2, mid, s, colour, look.CARD)
                elif piece == "tree":
                    signs.draw_tree(painter, value, x, row, s)
                elif piece == "bar" and not bar_done:  # one bar, its share filled (the % beside it says it)
                    cells = sum(len(found) for found in bars)
                    length = cells * s * BAR_CELL - 4
                    filled = share if share is not None else "".join(bars).count("▰") / max(1, cells)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor(BAR_EMPTY))
                    painter.drawRoundedRect(QRectF(x, mid - BAR_HIGH / 2, length, BAR_HIGH), 2, 2)
                    painter.setBrush(QColor(drawn[-1][1]))
                    painter.drawRoundedRect(QRectF(x, mid - BAR_HIGH / 2, max(BAR_HIGH, length * min(1.0, filled)),
                                                   BAR_HIGH), 2, 2)
                    bar_done = True
                elif piece == "counter":  # '+2': the members not named, on a chip
                    high = metrics.height() + 2 * PILL_V - 2
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor(look.RAISED))
                    painter.drawRoundedRect(QRectF(x, mid - high / 2, room, high), look.RADIUS_SMALL,
                                            look.RADIUS_SMALL)
                    painter.setPen(QColor(colour))
                    painter.drawText(QPointF(x + CHIP_PAD, baseline), value)
                elif piece == "text":
                    avail = rect.right() - PAD - x
                    if avail <= 0:
                        break
                    painter.setPen(QColor(colour))
                    shown_text = (metrics.elidedText(value, Qt.TextElideMode.ElideRight, avail)
                                  if x + room > rect.right() - PAD else value)
                    painter.drawText(QPointF(x, baseline), shown_text)
                x += room
            if background:
                x += CHIP_PAD
        painter.restore()


def piece_width(kind: str, value: str, metrics: QFontMetricsF) -> float:
    """How wide a piece (signs.pieces) is drawn in these metrics."""
    if kind in ("sign", "box", "tree"):
        return signs.room_for(metrics)
    if kind == "bar":
        return len(value) * signs.size_for(metrics) * BAR_CELL
    if kind == "counter":
        return metrics.horizontalAdvance(value) + 2 * CHIP_PAD
    return metrics.horizontalAdvance(value)


def pill_fill(drawn: list) -> str | None:
    """The fill a Status's pill is drawn in, or None for no pill: a badge's own tint (its words' colour over black,
    rowwords.badge) is none in the window, so cut off or a limit is its sign and words in their colour; white words
    on red (needs you) keep theirs, and a state just changed is lit on one for a moment (rowwords.lit)."""
    for _words, colour, background, *_rest in reversed(drawn):
        if background and background.lower() != mix("#000000", colour, rowwords.BADGE).lower():
            return background
    return None


def main_colour(drawn: list) -> str:
    """The colour most of a cell's words are in, its signs left out (a sweep of light lights a letter at a time:
    a tie goes to the later words, never to the sign's glow)."""
    count: dict[str, tuple[int, int]] = {}
    for at, (words, colour, *_rest) in enumerate(drawn):
        written = "".join(value for kind, value in signs.pieces(words) if kind == "text")
        if written.strip():
            count[colour] = (count.get(colour, (0, 0))[0] + len(written.strip()), at)
    return max(count, key=count.__getitem__) if count else drawn[-1][1]


def band(painter: QPainter, whole: QRectF, picked: bool, accent: str) -> None:
    """A picked (or hovered) row: a band with small corners across the whole row, the picked one raised with a
    thin accent bar at its left."""
    painter.setPen(Qt.PenStyle.NoPen if picked else QPen(QColor(look.LINE), 1.0))
    painter.setBrush(QColor(look.RAISED if picked else look.HOVER))
    painter.drawRoundedRect(whole if picked else whole.adjusted(0.5, 0.5, -0.5, -0.5),
                            look.RADIUS_SMALL, look.RADIUS_SMALL)
    if picked:
        high = whole.height() - 14
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(accent))
        painter.drawRoundedRect(QRectF(whole.left() + 3, whole.center().y() - high / 2, 3, high), 1.5, 1.5)


class Table(QTreeView):
    """The list: rowwords' rows over the sessions shown (the window's filters), picker's columns or
    the live view's. picked: the row picked now, in the drawer's words ('' for none); ticking: a click on a
    session's [ ], or a closed team's (its key in the drawer's words, for the window to tick); menu: the
    picked row's menu asked for (a right-click on a row picks it; the menu key), where on the screen."""

    picked = Signal(str)
    open_requested = Signal(str)  # a session row double-clicked: its drawer key
    ticking = Signal(str)
    menu = Signal(QPoint)

    def __init__(self, accent: str, clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self.accent = accent
        self.clock = clock  # when a lit row goes out
        self.flash: dict[str, float] = {}  # session id -> when its row's light goes out
        self.snap: DashSnapshot | None = None
        self.shown: list[Session] = []
        self.live = False
        self.unfolded: set[str] = set()  # teams whose members are listed under them
        self.ticked: frozenset[str] = frozenset()  # the sessions ticked (Space), by id
        self.modes: Mapping[str, Mode] = {}  # how a session opens, where m changed it (the window's)
        self.listing: rowwords.Listing | None = None
        self.keys: list[str] = []
        self.sessions: list[Session | None] = []
        self.motions: dict[int, str] = {}  # row -> how it moves
        self.pills: dict[int, int] = {}  # a team's row -> the parts of its Status on the pill (head_status)
        self.by_state = True  # OPEN NOW by what is going on (VM.group's by_state_too); off, the terminal's order
        self.pick: str | None = None  # the key of the row picked
        self.row = 0
        self.width_now, self.model_shown = rowwords.TITLE_WIDEST, True
        self.squeeze = 0  # cells the title gives up when the columns as drawn come out wider than the room (show_rows)
        self.motion = "full"  # the window's View ▸ Reduce motion
        self.phase = signs.STILL  # where the arc of one at work is (tick)
        self.arcs: dict[tuple[int, int], list[QRectF]] = {}  # (row, column): its arcs as last painted, in the cell
        self.cells = Cells(self)
        self.setItemDelegate(self.cells)
        self.grid = QStandardItemModel(0, len(rowwords.COLUMNS), self)
        self.setModel(self.grid)
        self.setRootIsDecorated(False)
        self.setItemsExpandable(False)
        self.setIndentation(0)
        self.setUniformRowHeights(False)
        self.setAllColumnsShowFocus(False)  # the picked row says it (band): no focus frame tinting it over
        self.setMouseTracking(True)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFont(look.ui_font(SIZE))
        header = self.header()
        header.setSectionsMovable(False)
        header.setStretchLastSection(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setFont(look.ui_font(9))
        self.setStyleSheet(
            f"QTreeView {{ background:{look.CARD}; border:none; outline:none; }}"
            f"QHeaderView::section {{ background:{look.CARD}; color:{look.QUIET}; border:none;"
            f" border-right:1px solid {look.LINE}; padding:6px 0 6px {PAD}px; }}"
            "QHeaderView::section:first, QHeaderView::section:last { border-right:none; }")  # as the rows' lines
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

    def set_ticked(self, ids: Collection[str]) -> None:
        if frozenset(ids) != self.ticked:
            self.ticked = frozenset(ids)
            self.show_rows()

    def set_live(self, live: bool) -> None:
        if live != self.live:
            self.live = live
            self.fit(force=True)

    def set_motion(self, motion: str) -> None:
        self.motion = motion
        if motion == "off":
            self.tick(0.0)  # still now

    def light(self, ids: Iterable[str]) -> None:
        """These sessions' rows lit (their state changed since the last reading), for FLASH_SECONDS: drawn
        at the next tick."""
        until = self.clock() + rowwords.FLASH_SECONDS
        self.flash.update(dict.fromkeys(ids, until))

    def label_columns(self) -> None:
        self.grid.setHorizontalHeaderLabels(list(rowwords.labels(self.live, self.model_shown)))

    def listing_now(self, star: str = rowwords.STILL_STAR) -> rowwords.Listing | None:
        snap = self.snap
        if snap is None:
            return None
        grouped = VM.group(self.shown, snap.pinned, snap.team_states, teams_too=not self.live,
                           by_state_too=self.by_state)
        if self.live:  # no team has a row there, but who is in which says a member's cap (its context's share) and effort
            grouped = replace(grouped, members=VM.group(self.shown, snap.pinned, snap.team_states).members)
        return rowwords.Listing(
            grouped, snap.sessions, snap.team_states, self.accent, max(rowwords.TITLE_MIN, self.width_now - self.squeeze),
            model_shown=self.model_shown,
            live=self.live, unfolded=frozenset(self.unfolded), selected=self.ticked, pinned=snap.pinned,
            is_hidden=partial(in_hidden, snap.hidden), armed=snap.armed, queued=snap.queued, tokens=snap.session_tokens,
            default_cap=picks.cap_tokens(picks.default_cap()), modes=dict(self.modes), star=star)

    def show_rows(self) -> None:
        """The rows again: in place where they are the same rows, else made anew; the pick kept on its row,
        or on the one that took its place (VM.kept_row)."""
        self.squeeze = 0
        self.listing = listing = self.listing_now()
        if listing is None:
            return
        listed, said = self.said_now(listing)
        widths = self.widths(said)
        over = max(0.0, sum(widths) - self.viewport().width()) if self.isVisible() else 0.0
        cell = self.cells.cell()  # a guess: in a wider family (DejaVu on Linux) one cut by it left 7 px over
        for _ in range(SQUEEZES):  # a wide Status (a pill, its counts): the title cut more, measured again
            if over <= 0 or listing.width <= rowwords.TITLE_MIN:
                break
            cut = math.ceil(over / cell) + 1
            self.squeeze += cut
            self.listing = listing = self.listing_now()
            listed, said = self.said_now(listing)
            widths = self.widths(said)
            over, before = max(0.0, sum(widths) - self.viewport().width()), over
            if before > over:  # what a cell came to as drawn: the next cut by that
                cell = min(cell, (before - over) / cut)
        keys = [key for key, _ in listed]
        same = keys == self.keys
        self.keys, self.sessions = keys, [session for _, session in listed]
        self.motions = {row: words.motion for row, words in enumerate(said) if words.motion}
        if same:
            for row, words in enumerate(said):
                for column, parts in enumerate(words.cells):
                    item = self.grid.item(row, column)
                    if item.data(PARTS) != parts:
                        item.setData(parts, PARTS)
        else:
            self.grid.removeRows(0, self.grid.rowCount())
            for key, words in zip(keys, said, strict=True):
                kind = ("heading" if key.startswith(rowwords.HEADING) else
                        "team" if key.startswith(rowwords.TEAM_ROW) else "session")
                items = []
                for parts in words.cells:
                    item = QStandardItem()
                    item.setData(parts, PARTS)
                    item.setData(kind, KIND)
                    item.setData(key, KEY)
                    if kind == "heading":
                        item.setFlags(Qt.ItemFlag.ItemIsEnabled)  # never picked
                    items.append(item)
                self.grid.appendRow(items)
        self.size_columns(said, widths)
        place = VM.kept_row(keys, self.pick, self.row, True)
        place = self.off_heading(place if place is not None else 0, 1)
        before = self.pick
        if place is None:
            self.pick, self.row = None, 0
            self.clearSelection()
        else:
            self.pick, self.row = keys[place], place
            if self.currentIndex().row() != place:
                self.setCurrentIndex(self.grid.index(place, 0))
        if self.pick != before:
            self.picked.emit(drawer_key(self.pick or ""))

    def said_now(self, listing: rowwords.Listing) -> tuple[list[tuple[str, Session | None]], list[rowwords.RowWords]]:
        """The rows (key, session) and their words; a team's row with its most urgent member's pill when by_state."""
        listed = rowwords.keys(listing)
        said = [rowwords.row(listing, key, session) for key, session in listed]
        if self.by_state:  # the window's own look; without it the rows are the terminal's, to the word
            said = [bright(words) if session is not None and session.exit is Exit.RUNNING else words
                    for words, (_key, session) in zip(said, listed, strict=True)]
        heads = {row: head_status(listing, key, said[row]) for row, (key, _session) in enumerate(listed)
                 if self.by_state and key.startswith(rowwords.TEAM_ROW)}
        self.pills = {row: pilled for row, (_words, pilled) in heads.items() if pilled}
        return listed, [heads[row][0] if row in heads else words for row, words in enumerate(said)]

    def widths(self, said: list[rowwords.RowWords]) -> list[float]:
        """Each column's room as its widest words are drawn, its heading's too (size_columns)."""
        labels = rowwords.labels(self.live, self.model_shown)
        heading = QFontMetricsF(self.header().font())
        return [max([heading.horizontalAdvance(labels[column]) + 2 * PAD + 4] + [
            self.cells.wide(words.cells[column], column) for words in said]) for column in range(len(rowwords.COLUMNS))]

    def over(self, said: list[rowwords.RowWords]) -> float:
        """How much wider than the room the columns come out, as drawn (0: they fit)."""
        return max(0.0, sum(self.widths(said)) - self.viewport().width())

    def size_columns(self, said: list[rowwords.RowWords], widths: list[float] | None = None) -> None:
        """Each column as wide as its widest words with their padding (the terminal's table does the same),
        as they are drawn; the last takes what is left."""
        header = self.header()
        for column, widest in enumerate((widths if widths is not None else self.widths(said))[:-1]):
            want = math.ceil(widest)
            if header.sectionSize(column) != want:
                header.resizeSection(column, want)

    def off_heading(self, row: int, step: int) -> int | None:
        """The nearest row from this one that is not a heading, this way first, then the other."""
        for direction in (step, -step):
            at = row
            while 0 <= at < len(self.keys) and self.keys[at].startswith(rowwords.HEADING):
                at += direction
            if 0 <= at < len(self.keys):
                return at
        return None

    def paintEvent(self, event) -> None:
        """The rows, then the columns' lines over them, down to the panel's bottom: painted only where Qt paints
        anyway (the painter keeps to the event's region), so a tick paints no more than before."""
        super().paintEvent(event)
        header = self.header()
        painter = QPainter(self.viewport())
        painter.setPen(QColor(look.LINE))
        bottom = self.viewport().height()
        for column in range(RULED, header.count()):
            if not header.isSectionHidden(column):
                x = header.sectionViewportPosition(column) - 1  # the last pixel of the column before, as the head's
                painter.drawLine(x, 0, x, bottom)
        painter.end()

    # --- room -------------------------------------------------------------------------------------

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fit()

    def fit(self, force: bool = False) -> None:
        """The title's room and the model's in the width there is (rowwords.title_room, in the
        terminal's cells: Cells.cell, past the room the columns take here beyond the terminal's one cell either
        side): the rows again where it changed."""
        cell = self.cells.cell()
        spare = len(rowwords.COLUMNS) * 2 * (PAD - cell) + 2 * PILL_PAD + FIRST + 2 * BAND_IN
        cells = int((self.viewport().width() - spare) // cell)
        room = rowwords.title_room(cells, self.live)
        if force or room != (self.width_now, self.model_shown):
            self.width_now, self.model_shown = room
            self.label_columns()
            self.show_rows()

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

    # --- motion -----------------------------------------------------------------------------------

    def turn(self, row: int, column: int) -> None:
        """A cell's arcs painted again, they alone (a folded team's Title cell is the table's widest: painting it
        whole ten times a second for its chips' arcs was most of the table's cost); a cell not painted yet,
        whole."""
        cell = self.visualRect(self.grid.index(row, column))
        arcs = self.arcs.get((row, column))
        if not arcs:
            self.viewport().update(cell)
            return
        for arc in arcs:  # a pixel round it for the antialiasing
            self.viewport().update(arc.translated(cell.topLeft()).adjusted(-1, -1, 1, 1).toAlignedRect())

    def tick(self, seconds: float) -> None:
        """What moves, at this moment: a session at work's arc and the light across its words, the red
        of one that needs you, a folded team's members at work (their arcs), a row lit after a change (not one
        that needs you: its red says it) fading. Calm: the arcs turn, a lit row is held till it goes out,
        nothing else; no motion: all still, a lit row held too. The star's frames are the terminal's: here
        one at work is an arc going round (signs.WORKING), its words stay as they are."""
        listing = self.listing
        if listing is None or not (self.motions or self.flash) or not self.isVisible():
            return
        now = self.clock()
        still = self.motion == "off"
        self.phase = signs.STILL if still else signs.phase_at(seconds)
        rows = dict(self.motions)
        if self.flash:  # a lit row's light fades, and one that went out is drawn once more without it
            rows.update({row: self.motions.get(row, "") for row, session in enumerate(self.sessions)
                         if session is not None and session.session_id in self.flash})
        for row, motion in rows.items():
            if row >= len(self.keys):
                continue
            key, session = self.keys[row], self.sessions[row]
            if session is None:  # a folded team's row: its members' arcs, in the chips
                column = COLUMN["title"]
                parts = rowwords.row(listing, key, None).cells[column]
            else:
                column = COLUMN["status"]
                parts = rowwords.row(listing, key, session).cells[column]
                if motion and self.motion == "full":  # calm: its words held (a Status draws its sign in its
                    # words' colour, so the star's glow never showed): only its arc turns, painted alone
                    parts = still_star(rowwords.moving(parts, motion, self.accent, seconds,
                                                       sweep=self.motion == "full"))
                if motion != "pulse":
                    parts = rowwords.lit(parts, rowwords.flash_background(
                        self.accent, self.flash.get(session.session_id, now) - now, fade=self.motion == "full"))
            item = self.grid.item(row, column)
            if item is not None and item.data(PARTS) != parts:
                item.setData(parts, PARTS)
            if item is not None and motion == "spin" and not still:  # its arc turns, its words changed or not
                self.turn(row, column)
                if session is None and row in self.pills:  # a team's Status: its most urgent member's arc too
                    self.turn(row, COLUMN["status"])
        self.flash = {sid: until for sid, until in self.flash.items() if until > now}
