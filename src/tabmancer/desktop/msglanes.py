"""A team's messages in the Preview as lanes (Sinan's pick, 2026-12-02: "her yerde A"): each member a lane under
its dot and name, in the team's colours; each message an arrow from the sender's lane to the receiver's, its time
at the left and its words under it; a broadcast ('*' or 'all', as teambus has it) one line with a head at each
other lane; one still on its way dashed, its head hollow, its words quieter. 'you' is Sinan (a lane of its own
when he said something or was told something). On a member's card only those it talked with have a lane, and its
own is ringed and brighter.

Drawn, not laid out in labels: one paint of what is shown. Nothing runs between readings but a message that has just
come: a small body of squares goes along its row and leaves the arrow (lanemail). Many lanes in the
Preview's width: the names take two staggered rows when they do not fit side by side, and are cut beyond that
(the whole name on hover). A day other than today starts with its date; what is older than the page is said
under the last message (history.History brings it as the Preview is scrolled to its end).

Its words are copied with a right click (they were selectable when the messages were text): the message under
the pointer, or all those shown, one line each."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from itertools import pairwise

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QFontMetricsF, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QMenu, QSizePolicy, QToolTip, QWidget

from .. import teams
from . import look
from .lanemail import Mail
from .panelparts import Face, draw_face
from .teamgraph import mixed
from .widgets import cut

BROADCAST = ("*", "all")  # teambus's words for everyone in the team
MOST = 110  # a message's words, in characters (the whole on hover)
ON_ITS_WAY = "  · on its way"
COPY = "Copy message"
COPY_ALL = "Copy all shown"
EDGE = 14.0  # the outer lanes from the sides
DOT = 5.0  # a lane's dot, its radius
FACE = 8.0  # its member's face in its place, over Space
GAP = 10.0  # between two messages
BAND = 16.0  # a message's arrow row, its words under it
DAY_ROW = 22.0
NAME_SPACE = 6.0  # the least room between two names side by side


def is_broadcast(receiver: str) -> bool:
    return receiver in BROADCAST


def lane_names(said: list[teams.Message], colours: dict[str, str], me: str | None = None) -> list[str]:
    """The lanes, left to right: you (Sinan) first when you are in what is shown, then the team as its colours
    have it (the lead first), then anyone else in the messages as they come. On a member's card, only those it
    talked with and itself."""
    present: list[str] = []
    for m in said:
        for name in (m.sender, m.receiver):
            if not is_broadcast(name) and name not in present:
                present.append(name)
    if me is not None and me not in present:
        present.append(me)
    team = [] if me is not None else [n for n in colours if n not in (teams.YOU, teams.TABMANCER)]
    known = [n for n in colours if n in present or n in team]
    return known + [n for n in present if n not in known]


def words_of(m: teams.Message) -> str:
    return " ".join((m.summary or m.text).split())


def copied_line(m: teams.Message, now: datetime) -> str:
    """A message as one line of plain text: when, who to whom, its whole words."""
    when = f"{m.at:%H:%M}" if m.at.date() == now.date() else f"{m.at.day} {m.at:%b %H:%M}"
    return f"{when}  {m.sender} → {m.receiver}  {' '.join(m.text.split())}" + ("" if m.delivered else ON_ITS_WAY)


@dataclass
class Row:
    """A message's place, or a day's (message None)."""

    top: float
    height: float
    message: teams.Message | None = None
    words: str = ""  # cut to MOST
    words_box: QRectF = field(default_factory=QRectF)
    day: str = ""


@dataclass
class Layout:
    width: int
    lanes: dict[str, float]  # name -> x
    labels: dict[str, tuple[str, QRectF]]  # name -> (as shown, where)
    heads: float  # the heads' height: the lanes start under it
    rows: list[Row]
    height: float
    older: QRectF | None = None  # where 'N older' is said


class Lanes(QWidget):
    """The messages shown (newest first), drawn as lanes; set() with new ones: those run along their rows, once."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self.mail = Mail(self, clock, self.ends_of, self.colour, self.update, self.sees)
        self.said: list[teams.Message] = []
        self.colours: dict[str, str] = {}
        self.me: str | None = None
        self.faces: dict[str, Face] = {}  # the members' faces, over Space: at their lanes in place of the dots
        self.older = 0
        self.now = datetime.now()
        self.laid: Layout | None = None
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setMouseTracking(False)

    def set(self, said: list[teams.Message], colours: dict[str, str], me: str | None = None, older: int = 0,
            now: datetime | None = None) -> None:
        now = now or datetime.now()
        if (list(said), dict(colours), me, older, now.date()) == (self.said, self.colours, self.me, self.older,
                                                                   self.now.date()):
            return  # each reading tells it again: drawn again only when something changed
        self.said, self.colours, self.me, self.older, self.now = list(said), dict(colours), me, older, now
        self.laid = None
        new = self.mail.heard(self.said)
        if self.isVisible():
            self.mail.come(new)
        self.updateGeometry()
        self.update()

    def set_faces(self, faces: dict[str, Face]) -> None:
        if faces != self.faces:
            self.faces, self.laid = dict(faces), None
            self.updateGeometry()
            self.update()

    @property
    def dot(self) -> float:
        """A lane's head, its radius."""
        return FACE if self.faces else DOT

    # --- fonts and colours ----------------------------------------------------------------------------------

    @staticmethod
    def words_font():
        return look.ui_font(9)

    @staticmethod
    def name_font(bold: bool):
        return look.ui_font(8.5, bold)

    @staticmethod
    def time_font():
        return look.font(8)

    def colour(self, name: str) -> str:
        return look.TEXT if name == teams.YOU else self.colours.get(name, look.MUTED)

    # --- where everything goes ------------------------------------------------------------------------------

    def layout_for(self, width: int) -> Layout:
        if self.laid is not None and self.laid.width == width:
            return self.laid
        names = lane_names(self.said, self.colours, self.me)
        times = QFontMetricsF(self.time_font())
        gutter = times.horizontalAdvance("00:00") + 10
        left, right = gutter + EDGE, max(gutter + EDGE, width - EDGE)
        if len(names) == 1:
            lanes = {names[0]: (left + right) / 2}
        else:
            step = (right - left) / max(1, len(names) - 1)
            lanes = {n: left + k * step for k, n in enumerate(names)}
        lanes = {n: int(x) + 0.5 for n, x in lanes.items()}  # on a pixel's middle: a thin lane stays sharp
        labels, heads = self.place_names(names, lanes, width)
        words = QFontMetricsF(self.words_font())
        rows: list[Row] = []
        y, day = heads + 4, self.now.date()
        for m in self.said:  # newest first
            if m.at.date() != day:
                day = m.at.date()
                rows.append(Row(y, DAY_ROW, day=f"{m.at.day} {m.at:%b}"))
                y += DAY_ROW
            said = cut(words_of(m), MOST) + ("" if m.delivered else ON_ITS_WAY)
            box = words.boundingRect(QRectF(gutter, 0, max(40.0, width - gutter), 10000),
                                     int(Qt.TextFlag.TextWordWrap), said)
            box = QRectF(gutter, y + BAND, max(40.0, width - gutter), box.height())
            rows.append(Row(y, BAND + box.height(), m, said, box))
            y += BAND + box.height() + GAP
        older = None
        if self.older:
            older = QRectF(gutter, y, width - gutter, 18)
            y += 18
        self.laid = Layout(width, lanes, labels, heads, rows, y + 2, older)
        return self.laid

    def place_names(self, names: list[str], lanes: dict[str, float], width: int
                    ) -> tuple[dict[str, tuple[str, QRectF]], float]:
        """Each lane's name under its dot: one row when they fit side by side, else two staggered rows (each
        name then has its neighbours' room), cut where even that is too little."""
        sizes = {n: QFontMetricsF(self.name_font(self.bold(n))).horizontalAdvance(n) for n in names}
        xs = [lanes[n] for n in names]
        step = min((b - a for a, b in pairwise(xs)), default=float(width))  # the closest two
        one_row = all((sizes[a] + sizes[b]) / 2 + NAME_SPACE <= step for a, b in pairwise(names))
        room = step - NAME_SPACE if one_row else 2 * step - NAME_SPACE
        line = QFontMetricsF(self.name_font(False)).height()
        out = {}
        for k, n in enumerate(names):
            shown = n
            if sizes[n] > room:
                shown = QFontMetricsF(self.name_font(self.bold(n))).elidedText(n, Qt.TextElideMode.ElideRight, room)
            w = QFontMetricsF(self.name_font(self.bold(n))).horizontalAdvance(shown)
            x = min(max(0.0, lanes[n] - w / 2), width - w)
            top = 2 * self.dot + 5 + (0 if one_row or k % 2 == 0 else line)
            out[n] = (shown, QRectF(x, top, w, line))
        return out, 2 * self.dot + 8 + line * (1 if one_row else 2)

    def bold(self, name: str) -> bool:
        """The card's own member's name, or on the team's card its lead's (first in its colours)."""
        lead = next((n for n in self.colours if n not in (teams.YOU, teams.TABMANCER)), None)
        return name == self.me if self.me is not None else name == lead

    # --- a message on its way -------------------------------------------------------------------------------

    def ends_of(self, message: teams.Message) -> tuple[float, list[float], float] | None:
        """From which lane to which its arrow goes (to everyone: to the farthest on either side), and at what height."""
        laid = self.layout_for(self.width())
        row = next((row for row in laid.rows if row.message is message or row.message == message), None)
        x = laid.lanes.get(message.sender)
        if row is None or x is None:
            return None
        if is_broadcast(message.receiver):
            others = self.others(message, laid)
            tos = [end(others) for end, some in ((min, min(others, default=x) < x), (max, max(others, default=x) > x)) if some]
        else:
            tos = [to for n, to in laid.lanes.items() if n == message.receiver and to != x]
        return (x, tos, row.top + 7) if tos else None

    def sees(self, y: float) -> bool:
        """Whether that height is in sight, and not scrolled away."""
        part = self.visibleRegion().boundingRect()
        return part.top() <= y <= part.bottom()

    @staticmethod
    def others(message: teams.Message, laid: Layout) -> list[float]:
        return [x for n, x in laid.lanes.items() if n not in (message.sender, teams.YOU)]

    def hideEvent(self, event) -> None:
        self.mail.stop()
        super().hideEvent(event)

    # --- Qt's -----------------------------------------------------------------------------------------------

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return int(self.layout_for(width).height + 0.999)

    def sizeHint(self) -> QSize:
        width = self.width() if self.width() > 50 else 380
        return QSize(width, self.heightForWidth(width))

    def minimumSizeHint(self) -> QSize:
        return QSize(120, 0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.updateGeometry()

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ToolTip:
            tip = self.tip_at(event.position() if hasattr(event, "position") else QPointF(event.pos()))
            if tip:
                QToolTip.showText(event.globalPos(), look.tip(tip), self)
            else:
                QToolTip.hideText()
                event.ignore()
            return True
        return super().event(event)

    def tip_at(self, at: QPointF) -> str:
        """A lane's whole name over its name; a message's whole words, who to whom, over it."""
        laid = self.layout_for(self.width())
        for name, (_shown, box) in laid.labels.items():
            if box.adjusted(-3, -2 * self.dot - 4, 3, 2).contains(at):
                return name
        m = self.message_at(at)
        if m is None:
            return ""
        return f"{m.at:%H:%M}  {m.sender} → {m.receiver}\n{words_of(m)}" + (
            "" if m.delivered else f"\n{ON_ITS_WAY.strip(' ·')}")

    def message_at(self, at: QPointF) -> teams.Message | None:
        """The message whose row (its arrow, its words, the room under them) is at that point."""
        for row in self.layout_for(self.width()).rows:
            if row.message is not None and row.top <= at.y() < row.top + row.height + GAP:
                return row.message
        return None

    def menu_at(self, at: QPointF) -> QMenu:
        """The right click's: the message there (its words as it said them), and all those shown."""
        menu = QMenu(self)
        m = self.message_at(at)
        if m is not None:
            menu.addAction(COPY, lambda: copy(m.text.strip()))
        menu.addAction(COPY_ALL, lambda: copy("\n".join(copied_line(said, self.now) for said in self.said)))
        return menu

    def contextMenuEvent(self, event) -> None:
        menu = self.menu_at(QPointF(event.pos()))
        menu.exec(event.globalPos())
        menu.deleteLater()

    def paintEvent(self, event) -> None:
        laid = self.layout_for(self.width())
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        bottom = (laid.rows[-1].top + laid.rows[-1].height) if laid.rows else laid.heads
        for name, x in laid.lanes.items():  # the lanes, faint; the card's own brighter
            own = name == self.me
            p.setPen(QPen(mixed(self.colour(name), look.CARD, 0.55) if own else look.qcolor(look.LIFTED),
                          1.6 if own else 1.0))
            p.drawLine(QPointF(x, laid.heads), QPointF(x, bottom))
        seen = [row for row in laid.rows if row.top - GAP <= event.rect().bottom() and row.top + row.height + GAP >= event.rect().top()]
        for row in seen:
            if row.message is not None:
                self.paint_arrow(p, row, laid)
        self.mail.draw(p)  # over the arrows, under every word
        for name, x in laid.lanes.items():  # their heads
            own = name == self.me
            p.setPen(QPen(look.qcolor(look.TEXT), 1.6) if own else Qt.PenStyle.NoPen)
            p.setBrush(look.qcolor(self.colour(name)))
            face = self.faces.get(name)
            if face is not None:
                draw_face(p, face, QPointF(x, FACE + 1), FACE - 0.5, ring=False, badge=False)
            else:
                p.drawEllipse(QPointF(x, self.dot + 1), DOT, DOT)
            shown, box = laid.labels[name]
            p.setFont(self.name_font(self.bold(name)))
            p.setPen(look.qcolor(self.colour(name)))
            p.drawText(box, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop), shown)
        for row in seen:
            if row.message is None:
                self.paint_day(p, row, laid)
            else:
                self.paint_words(p, row)
        if laid.older is not None:
            p.setFont(look.ui_font(8.5))
            p.setPen(look.qcolor(look.DIM))
            p.drawText(laid.older, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       f"{self.older} older: scroll down for more")
        p.end()

    def paint_day(self, p: QPainter, row: Row, laid: Layout) -> None:
        p.setFont(look.ui_font(8, True))
        metrics = QFontMetricsF(p.font())
        w = metrics.horizontalAdvance(row.day) + 12
        mid = row.top + row.height / 2
        p.setPen(QPen(look.qcolor(look.LINE), 1.0))
        p.drawLine(QPointF(0, mid), QPointF(laid.width, mid))
        box = QRectF((laid.width - w) / 2, mid - metrics.height() / 2, w, metrics.height())
        p.fillRect(box, look.qcolor(look.CARD))
        p.setPen(look.qcolor(look.DIM))
        p.drawText(box, int(Qt.AlignmentFlag.AlignCenter), row.day)

    def paint_words(self, p: QPainter, row: Row) -> None:
        m = row.message
        assert m is not None
        p.setFont(self.time_font())
        p.setPen(look.qcolor(look.DIM))
        p.drawText(QRectF(0, row.top, 60, BAND), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop),
                   f"{m.at:%H:%M}")
        p.setFont(self.words_font())
        p.setPen(look.qcolor(look.TEXT if m.delivered else look.MUTED))
        p.drawText(row.words_box, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                   | int(Qt.TextFlag.TextWordWrap), row.words)

    def paint_arrow(self, p: QPainter, row: Row, laid: Layout) -> None:
        m = row.message
        assert m is not None
        tone = self.colour(m.sender)
        y = row.top + 7
        sx = laid.lanes.get(m.sender, next(iter(laid.lanes.values())))
        pen = QPen(look.qcolor(tone), 1.8, Qt.PenStyle.SolidLine if m.delivered else Qt.PenStyle.DashLine,
                   Qt.PenCapStyle.RoundCap)
        part = self.mail.drawn(m)
        if part is not None:  # its squares are still on the way: so far, and the heads they went by
            p.setPen(pen)
            for right, x in part.items():
                p.drawLine(QPointF(sx, y), QPointF(x, y))
                if is_broadcast(m.receiver):
                    for to in self.others(m, laid):
                        if sx < to <= x if right else x <= to < sx:
                            head(p, QPointF(to, y), right, tone, hollow=not m.delivered, size=5.0)
                    p.setPen(pen)
        elif is_broadcast(m.receiver):
            targets = self.others(m, laid)
            if targets:
                p.setPen(pen)
                p.drawLine(QPointF(min([sx, *targets]), y), QPointF(max([sx, *targets]), y))
                for x in targets:
                    head(p, QPointF(x, y), x > sx, tone, hollow=not m.delivered, size=5.0)
        elif m.receiver == m.sender:  # to itself: a small loop
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(sx + 7, y), 6, 4)
        else:
            rx = laid.lanes.get(m.receiver, sx)
            p.setPen(pen)
            p.drawLine(QPointF(sx, y), QPointF(rx - (5 if rx > sx else -5), y))
            head(p, QPointF(rx, y), rx > sx, tone, hollow=not m.delivered)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(look.qcolor(tone))
        p.drawEllipse(QPointF(sx, y), 3.2, 3.2)


def copy(words: str) -> None:
    QApplication.clipboard().setText(words)


def head(p: QPainter, tip: QPointF, rightwards: bool, tone: str, hollow: bool = False, size: float = 6.0) -> None:
    d = 1 if rightwards else -1
    p.setPen(QPen(look.qcolor(tone), 1.3))
    p.setBrush(look.qcolor(look.CARD) if hollow else look.qcolor(tone))
    p.drawPolygon(QPolygonF([tip, QPointF(tip.x() - d * size, tip.y() - size * 0.6),
                             QPointF(tip.x() - d * size, tip.y() + size * 0.6)]))
