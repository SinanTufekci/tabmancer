"""The Board as bands (banddraw): its widget. Each team is one band across WAITING FOR YOU and OPEN NOW, its members' faces
on the side of their own state; beside them what is to be continued, and what is done, folded to a shelf.

What stands still is one picture, drawn again only where it changes; at a beat only the faces that move are painted over
it, as in the List (table.py). What the keys, the menu and the Preview are about is the Board's (board.py): the card
picked, a team being one, and the one member of it that is meant."""

from __future__ import annotations

import math
import time
from bisect import bisect_right
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, replace
from functools import partial

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QContextMenuEvent, QHelpEvent, QPainter, QPixmap, QRegion
from PySide6.QtWidgets import QAbstractScrollArea, QBoxLayout, QHBoxLayout, QToolTip, QVBoxLayout, QWidget

from .. import picks, rowwords
from .. import viewmodel as VM
from ..asking import Asking
from ..launch import Mode
from ..sessions import Exit, Session
from ..store import DashSnapshot
from . import banddraw as D
from . import board, listdraw, listmotion, listrows, look, poses, signs
from .banddraw import Band, Places
from .facemotion import Drawn, FaceMotion
from .listdraw import Seat
from .table import DEAF, FRAME_MS, in_hidden, project_tint

STEP = 40  # what one step of the wheel's three scrolls
HEAD_H, SHELF_W, EMPTY = 62, 46, 8
NARROW = 760  # narrower than this, what is to be continued stands under the bands
TITLES = {"waiting": "Waiting for you", "open": "Open now", "continue": "To continue", "done": "Done"}
INKS = (("need", look.RED), ("your turn", look.GREEN), ("working", look.BLUE))  # a heading's words that have a colour


def in_turn(one: tuple[listrows.Head, Session]) -> tuple[int, float]:
    """Sorts those that wait: what wants the most of you first, and of those that want the same the one that has longest."""
    return listrows.RANK[one[0].state], VM.in_turn(one[1])[1]


def after(since: str) -> str:
    return f" · {since}" if since else ""


def made(listing: rowwords.Listing, lane: VM.Lane, snap: DashSnapshot, asked: Mapping[str, Asking],
         team_tint: Callable[[str], str], ticked: Collection[str]) -> list[Band]:
    """A lane's bands, in its order."""
    views, teams = {view.id: view for view in snap.view.sessions}, {team.name: team for team in snap.view.teams}
    out = []
    for item in lane.items:
        if item.startswith(VM.TEAM_CARD):
            team, state = teams.get(item.removeprefix(VM.TEAM_CARD)), snap.team_states.get(item.removeprefix(VM.TEAM_CARD))
            if team is None or state is None:
                continue
            key = rowwords.TEAM_ROW + team.name
            row = listrows.team_row(listing, key, rowwords.row(listing, key, None).cells, asked)
            calls = sorted(((head, session) for head, session in listrows.crew_of(listing, team.name)
                            if session is not None and head.opened and head.state in D.CALLS), key=in_turn)
            says = {head.session: second for head, session in calls
                    if (second := listrows.second_of(session, head.state, asked.get(head.session))) is not None}
            since = {head.session: VM.waited(session) for head, session in calls}
            first = tuple(head for head, _ in calls)
            row = replace(row, heads=(*first, *(head for head in row.heads if head not in first)))
            goal = team.goal or "no goal written"
            of = f"{team.open} of {len(team.members)} open"
            tip = "\n".join([f"team {team.name}: {goal}", f"{team.project} · {of}", *(f"{'★ ' if m.lead else ''}{m.name}: {m.label}{after(since.get(m.session or '', ''))}" for m in team.members)])
            out.append(Band(item, row, goal, team.project, team_tint(team.name), of,
                            pinned=any(m.session in snap.pinned for m in team.members), says=says,
                            since=since, began=in_turn(calls[0])[1] if calls else 0.0,
                            tick=board.tick_mark(VM.members_closed(state, snap.sessions), ticked), tip=tip))
            continue
        view, session = views.get(item), snap.sessions.get(item)
        if view is None or session is None:
            continue
        git, title = view.git or {}, view.title or "(no title yet)"
        row = listrows.session_row(listing, item, session, rowwords.row(listing, item, session).cells, asked.get(item))
        out.append(Band(item, row, f"hidden · {title}" if view.hidden else title, view.project, project_tint(session),
                        marks=("±" if git.get("changed") else "") + ("↑" if git.get("ahead") else ""), pinned=view.pinned,
                        tick="✓" if item in ticked else "", began=VM.in_turn(session)[1],
                        armed=f"▶ at {VM.lifts(view.armed)}" if view.armed is not None else "▶ hand over" if view.queued else "",
                        tip="\n".join(part for part in (title, f"{row.status}{after(row.since)} · {view.project}", row.text("model"), view.folder) if part)))
    return out


@dataclass(frozen=True)
class Glide:
    """The bands changed: where each began and each face was (from the top of them all), since when."""

    start: float
    tops: Mapping[str, float]
    faces: Mapping[str, QPointF]

    def part(self, now: float) -> float:
        return poses.smooth((now - self.start) / listmotion.MOVE)


class Pane(FaceMotion, QAbstractScrollArea):
    """A column of bands, or of cards, scrolled."""

    clicked = Signal(str, str)  # a band's key, and the member of it whose face was clicked ("" for none)
    twice = Signal(str)
    menu = Signal(str, str, QPoint)
    answer = Signal(str, int)  # whose question, which option

    def __init__(self, cards: bool = False, clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self.cards, self.motion, self.clock = cards, "full", clock
        self.bands: list[Band] = []
        self.none = ""  # said on its ground while it has no band
        self.tops: list[float] = [0.0]
        self.at: Places = D.places(800)
        self.pick = self.member = self.hovered = ""
        self.given: Callable[[str], int] = lambda _session: -1  # which option a question was given, on its way
        self.over: tuple[str, int] | None = None  # the answer pointed at...
        self.down: tuple[str, int] | None = None  # ...and the one pressed
        self.settled = 0.0  # before this a press on an answer is not taken: it has only just come under the pointer
        self.still, self.still_of = QPixmap(), ()
        self.stale: set[str] | None = None  # the bands to draw in it anew (None: all)
        self.moving: list[tuple[Seat, str]] = []
        self.spots: dict[str, tuple[Seat, str]] = {}
        self.states: dict[str, str] = {}
        self.shots: dict[tuple, Drawn] = {}
        self.due: set[str] = set()
        self.turns: dict[str, tuple[str, float]] = {}
        self.notes: list[listmotion.Note] = []
        self.ticks: list[listmotion.Tick] = []
        self.glide: Glide | None = None
        self.now, self.beat = 0.0, 0
        self.runs = QTimer(self)  # while something is on its way
        self.runs.setInterval(FRAME_MS)
        self.runs.timeout.connect(self.go_on)
        self.setFrameShape(QAbstractScrollArea.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the arrows move the pick, not the scroll
        self.setStyleSheet(f"QAbstractScrollArea {{ background:{look.GROUND}; border:none; }}")
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.viewport().setMouseTracking(True)
        self.verticalScrollBar().setSingleStep(STEP)

    # --- what it shows ----------------------------------------------------------------------------

    def say_none(self, words: str) -> None:
        if words != self.none:
            self.none = words
            self.setAccessibleDescription(words)
            self.redraw()

    def set(self, bands: list[Band]) -> None:
        if bands == self.bands:
            return  # a reading that says nothing new draws nothing
        before, tops, faces = self.bands, self.tops, self.face_places()
        was = {band.key: band for band in before}
        self.bands = bands
        self.place()
        same = [band.key for band in before] == [band.key for band in bands] and tops == self.tops
        self.redraw({band.key for band in bands if was.get(band.key) != band} if same else None)
        self.see_changes(dict(zip((band.key for band in before), tops, strict=False)), faces)

    def place(self) -> None:
        room = self.viewport().width() - (2.0 if self.cards else 2 * D.SIDE)
        self.at = D.places(max(120.0, room))
        self.tops = [0.0]
        for band in self.bands:
            high = D.card_height(band, room) + 7 if self.cards else D.height(band, self.at) + D.BETWEEN
            self.tops.append(self.tops[-1] + high)
        bar = self.verticalScrollBar()
        bar.setPageStep(max(1, self.viewport().height()))
        bar.setRange(0, max(0, math.ceil(self.tops[-1]) - self.viewport().height()))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.glide = None
        self.place()
        self.redraw()

    def scrollContentsBy(self, _dx: int, _dy: int) -> None:
        self.redraw()
        self.point_again()

    def set_motion(self, motion: str) -> None:
        self.motion, self.shots = motion, {}
        if motion != "full":
            self.glide, self.notes, self.turns, self.ticks = None, [], {}, []
            self.runs.stop()
        self.redraw()

    # --- where it all is --------------------------------------------------------------------------

    def in_sight(self) -> range:
        top = self.verticalScrollBar().value()
        first = max(0, bisect_right(self.tops, top) - 1)
        last = bisect_right(self.tops, top + self.viewport().height() - 1)
        return range(min(first, len(self.bands)), min(last, len(self.bands)))

    def box(self, at: int, top: float | None = None) -> QRectF:
        x, room = (1.0, self.viewport().width() - 2.0) if self.cards else self.at.band
        top = self.tops[at] if top is None else top
        return QRectF(x, round(top - self.verticalScrollBar().value()), room,
                      self.tops[at + 1] - self.tops[at] - (7.0 if self.cards else D.BETWEEN))

    def rect_of(self, key: str) -> QRectF | None:
        """A band's place in the viewport, in sight or not; None where there is none."""
        return next((self.box(at) for at, band in enumerate(self.bands) if band.key == key), None)

    def seats(self, band: Band, box: QRectF) -> list[Seat]:
        return D.card_seats(band, box) if self.cards else D.seats(band, box, self.at)

    def face_places(self) -> dict[str, QPointF]:
        """Every living face's place, from the top of them all."""
        down = QPointF(0, self.verticalScrollBar().value())
        return {seat.key: seat.at + down for at, band in enumerate(self.bands) for seat in self.seats(band, self.box(at))
                if seat.head.opened} if self.isVisible() else {}

    def band_at(self, spot: QPointF) -> Band | None:
        at = bisect_right(self.tops, spot.y() + self.verticalScrollBar().value()) - 1
        return self.bands[at] if 0 <= at < len(self.bands) and self.box(at).contains(spot) else None

    def member_at(self, spot: QPointF) -> str:
        """The member of a team whose face, or its name under it, is there."""
        band = self.band_at(spot)
        if band is None or not band.team or self.cards:
            return ""
        for seat in self.seats(band, self.rect_of(band.key) or QRectF()):
            if seat.head.session and QRectF(seat.at.x() - 18, seat.at.y() - 18, 36, 36 + (12 if seat.name else 0)).contains(spot):
                return seat.head.session
        return ""

    def button_at(self, spot: QPointF) -> tuple[str, int] | None:
        """The answer's button there: whose question, which option."""
        band = self.band_at(spot)
        if self.cards or self.glide is not None or band is None:
            return None
        return next(((session, n) for session, n, box in D.buttons(band, self.rect_of(band.key) or QRectF(), self.at)
                     if box.contains(spot)), None)

    def show_band(self, key: str) -> None:
        """Scrolled so it is in sight."""
        box, high, bar = self.rect_of(key), self.viewport().height(), self.verticalScrollBar()
        if box is None:
            return
        if box.top() < 0 or box.height() > high:
            bar.setValue(bar.value() + math.floor(box.top()))
        elif box.bottom() > high:
            bar.setValue(bar.value() + math.ceil(box.bottom() - high))

    # --- painting ---------------------------------------------------------------------------------

    def redraw(self, keys: Collection[str] | None = None) -> None:
        """These bands are to be drawn anew (None: all)."""
        if keys is None:
            self.stale = None
            self.viewport().update()
            return
        if self.stale is not None:
            self.stale |= set(keys)
        for at in self.in_sight():
            if self.bands[at].key in keys:
                self.viewport().update(self.box(at).toAlignedRect())

    def stands(self, session: str, option: int) -> str:
        """How an answer's button stands (banddraw.Stands)."""
        given, here = self.given(session), (session, option)
        if given >= 0:
            return "down" if given == option else "off"
        return "down" if self.down == here == self.over else "on" if self.over == here and self.down is None else ""

    def draw_words(self, p: QPainter, band: Band, box: QRectF) -> None:
        picked, hovered = band.key == self.pick, band.key == self.hovered
        if self.cards:
            D.draw_card(p, band, box, picked=picked, hovered=hovered)
        else:
            D.draw_band(p, band, box, self.at, picked=picked, hovered=hovered, member=self.member if picked else "",
                        stands=self.stands)

    def keep_still(self) -> None:
        """The picture of all that stands still: made anew, or its stale bands alone."""
        port, ratio = self.viewport(), self.devicePixelRatioF()
        of = (port.size(), ratio, self.verticalScrollBar().value())
        if of != self.still_of or self.stale is None:
            self.still = QPixmap(max(1, math.ceil(port.width() * ratio)), max(1, math.ceil(port.height() * ratio)))
            self.still.setDevicePixelRatio(ratio)
            self.still.fill(QColor(look.GROUND))
            self.still_of, self.stale = of, None
        elif not self.stale:
            return
        p, moving = QPainter(self.still), []
        if not self.bands and self.none:  # as Space says it
            p.setFont(listdraw.font((9.4, False, False))[0])
            p.setPen(QColor(look.MUTED))
            p.drawText(QRectF(port.rect()).adjusted(12, 0, -12, 0), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.none)
        for at in self.in_sight():
            band, box = self.bands[at], self.box(at)
            anew = self.stale is None or band.key in self.stale
            if anew:
                p.fillRect(box, QColor(look.GROUND))
                self.draw_words(p, band, box)
            for seat in self.seats(band, box):
                if seat.head.opened and self.motion != "off":
                    moving.append((seat, band.tint))
                if anew:
                    self.draw_standing(p, seat, band)
        p.end()
        self.moving, self.stale = moving, set()
        self.spots = {seat.key: (seat, tint) for seat, tint in moving}
        self.forget_faces()

    def draw_standing(self, p: QPainter, seat: Seat, band: Band) -> None:
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        listdraw.draw_round(p, seat)
        if not seat.head.opened or self.motion == "off":
            listdraw.draw_face(p, seat, band.tint, awake=bool(band.tick))

    def paintEvent(self, event) -> None:
        if self.glide is not None:
            self.paint_glide()
            return
        self.keep_still()
        p = QPainter(self.viewport())
        p.drawPixmap(0, 0, self.still)  # whole, as in the List: Qt paints only where it was asked
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        for seat, tint in self.moving:
            if event.region().intersects(self.round_of(seat)):
                self.show_face(p, seat, tint)
        self.due.clear()
        self.draw_notes(p)
        p.end()

    def paint_glide(self) -> None:
        """All of it on its way: each band to its place, each face from where it was, one that changed over to its other side."""
        assert self.glide is not None
        u, scrolled = self.glide.part(self.clock()), self.verticalScrollBar().value()
        p, port, spots = QPainter(self.viewport()), QRectF(self.viewport().rect()), {}
        walking: list[tuple[Seat, Band, float]] = []
        p.fillRect(port, QColor(look.GROUND))
        for at, band in enumerate(self.bands):
            here, came = self.tops[at], band.key not in self.glide.tops
            box = self.box(at, here if came else listmotion.between(self.glide.tops[band.key], here, u))
            if not box.intersects(port):
                continue
            p.setOpacity(u if came else 1.0)
            self.draw_words(p, band, box)
            for seat in self.seats(band, box):
                before = self.glide.faces.get(seat.key)
                if before is not None:
                    down = seat.at.y() - box.top() + here  # where it belongs, from the top of them all
                    seat = replace(seat, at=QPointF(listmotion.between(before.x(), seat.at.x(), u),
                                                    listmotion.between(before.y(), down, u) - scrolled))
                walking.append((seat, band, p.opacity()))
        for seat, band, much in walking:  # over every band: one may come from another
            p.setOpacity(much)
            self.draw_standing(p, seat, band)
            if seat.head.opened:
                self.draw_face(p, seat, band.tint)
                spots[seat.key] = (seat, band.tint)
        p.setOpacity(1.0)
        self.spots = spots
        self.draw_notes(p)
        p.end()

    # --- what is on its way -----------------------------------------------------------------------

    def see_changes(self, tops: Mapping[str, float], places: Mapping[str, QPointF]) -> None:
        """The bands were made again: those that belong elsewhere go there, a face in another state turns to it."""
        states = {head.session: head.state for band in self.bands for head in band.row.heads if head.opened and head.session}
        states.update({band.key: band.row.state for band in self.bands if not band.team and band.row.opened})
        now, before, self.states = self.clock(), self.states, states
        self.glide = None
        if self.motion != "full" or not self.isVisible():
            return
        self.turns = {key: turn for key, turn in self.turns.items() if now - turn[1] < poses.TURN and key in states}
        self.turns.update({key: (before[key], now) for key, state in states.items() if before.get(key, state) != state})
        here = {band.key: top for band, top in zip(self.bands, self.tops, strict=False)}
        others = len(here.keys() ^ tops.keys())
        if tops and others <= listmotion.FEW:
            at = self.face_places()
            moved = any(abs(tops[key] - top) >= 1 for key, top in here.items() if key in tops)
            walked = any((at[key] - spot).manhattanLength() >= 1 for key, spot in places.items() if key in at)
            if moved or walked or others:
                self.glide, self.settled = Glide(now, tops, places), now + listmotion.MOVE + DEAF
                self.viewport().update()
        if self.glide is not None or self.turns:
            self.runs.start()

    def answered(self, session: str) -> None:
        """A session has your answer: the tick goes from its button to its face."""
        if self.motion == "off" or not self.isVisible() or session not in self.spots:
            return
        face, option = self.spots[session][0], self.given(session)
        for at in self.in_sight():
            for whose, n, box in D.buttons(self.bands[at], self.box(at), self.at):
                if (whose, n) == (session, option):
                    self.ticks.append(listmotion.Tick(self.clock(), session, box.center() - face.at))
                    self.runs.start()

    def go_on(self) -> None:
        """One picture more of what is on its way: all while bands move, else round the faces it is about."""
        now = self.now = self.clock()
        self.ticks = [tick for tick in self.ticks if not tick.over_with(now)]
        self.notes = [note for note in self.notes if not note.over(now)]
        busy = {key for key, (_, when) in self.turns.items() if now - when < poses.TURN + FRAME_MS / 1000}
        if self.glide is not None:
            if self.glide.part(now) >= 1:
                self.glide = None
                self.redraw()
            self.viewport().update()
        elif self.notes or self.ticks:
            self.viewport().update()  # their ways cross half of it
        else:
            room = QRegion()
            for key in busy & self.spots.keys():
                room += self.round_of(self.spots[key][0]).adjusted(-3, -3, 3, 3)
            self.viewport().update(room)
            if not busy:
                self.viewport().update()  # nothing is left of the last note
                self.runs.stop()

    def tick(self, seconds: float) -> None:
        """A beat, as the List's (table.Table.tick)."""
        self.now = seconds
        if self.motion == "off" or not self.moving or self.glide is not None or not self.isVisible():
            return
        self.beat += 1
        resting = sum(seat.head.state == "idle" for seat, _ in self.moving)
        for n, (seat, _tint) in enumerate(self.moving):
            state = seat.head.state
            if state == "idle" and not poses.in_turn(seat.key, seconds, resting):
                continue
            if (n + self.beat) % poses.beats(state, seat.key, seconds, seat.r) == 0:
                self.due.add(seat.key)
                self.viewport().update(self.round_of(seat))

    # --- the pointer ------------------------------------------------------------------------------

    def set_pick(self, key: str, member: str = "") -> None:
        if (key, member) != (self.pick, self.member):
            was, self.pick, self.member = self.pick, key, member
            self.redraw({was, key})

    def point_at(self, key: str) -> None:
        if key != self.hovered:
            was, self.hovered = self.hovered, key
            self.redraw({was, key})

    def point_button(self, over: tuple[str, int] | None) -> None:
        if over == self.over:
            return
        was, self.over = self.over, over
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)
        self.redraw_questions({one[0] for one in (was, over) if one is not None})

    def redraw_questions(self, sessions: Collection[str]) -> None:
        self.redraw({band.key for band in self.bands if band.key in sessions or band.says.keys() & set(sessions)})

    def point_again(self) -> None:
        """Another band, or button, may have come under the pointer."""
        spot = QPointF(self.viewport().mapFromGlobal(self.cursor().pos()))
        self.point(spot if self.viewport().underMouse() else None)

    def point(self, spot: QPointF | None) -> None:
        self.point_button(self.button_at(spot) if spot is not None else None)
        band = self.band_at(spot) if spot is not None else None
        self.point_at(band.key if band is not None else "")

    def mouseMoveEvent(self, event) -> None:
        self.point(event.position())

    def leaveEvent(self, _event) -> None:
        self.point(None)

    def mousePressEvent(self, event) -> None:
        spot, band = event.position(), self.band_at(event.position())
        if event.button() == Qt.MouseButton.LeftButton and (there := self.button_at(spot)) is not None:
            if self.given(there[0]) < 0 and self.clock() >= self.settled:  # a press on an answer is its alone
                self.down = there
                self.point_button(there)
                self.redraw_questions({there[0]})
        elif event.button() == Qt.MouseButton.LeftButton and band is not None:
            self.clicked.emit(band.key, self.member_at(spot))

    def mouseReleaseEvent(self, event) -> None:
        if self.down is None:
            return
        (session, option), self.down = self.down, None
        self.redraw_questions({session})
        if self.button_at(event.position()) == (session, option):
            self.answer.emit(session, option)

    def mouseDoubleClickEvent(self, event) -> None:
        band = self.band_at(event.position())
        if self.button_at(event.position()) is not None:
            self.mousePressEvent(event)
        elif band is not None and event.button() == Qt.MouseButton.LeftButton:
            self.twice.emit(self.member_at(event.position()) or band.key)

    def contextMenuEvent(self, event) -> None:
        band = self.band_at(QPointF(event.pos()))
        if event.reason() == QContextMenuEvent.Reason.Keyboard or band is None:
            event.ignore()  # the Board's, or nothing
            return
        self.menu.emit(band.key, self.member_at(QPointF(event.pos())), event.globalPos())

    def viewportEvent(self, event) -> bool:
        if event.type() == QEvent.Type.ToolTip and isinstance(event, QHelpEvent):
            words = self.tip_at(QPointF(event.pos()))
            if words:
                QToolTip.showText(event.globalPos(), look.tip(words), self.viewport())
            else:
                QToolTip.hideText()
            return True
        return super().viewportEvent(event)

    def tip_at(self, spot: QPointF) -> str:
        band, member = self.band_at(spot), self.member_at(spot)
        if band is None or self.button_at(spot) is not None:
            return ""
        name = next((head.name for head in band.row.heads if member and head.session == member), "")
        lines = band.tip.split("\n")
        return next((line for line in lines[1:] if line.removeprefix("★ ").startswith(f"{name}: ")), band.tip) if name else band.tip


@dataclass(frozen=True)
class Title:
    """A heading: over what, from where, how wide; lit: the list is narrowed to its card."""

    lane: VM.Lane
    x: float
    wide: float
    lit: bool = False
    folds: bool = False

    @property
    def words(self) -> list[str]:
        return self.lane.words or [self.lane.caption]

    @property
    def tip(self) -> str:
        name, card = TITLES[self.lane.key], VM.CARDS.get(self.lane.key)
        if self.folds:
            return "a click folds it"
        if card is None:
            return ""
        return (f"only what {name} counts: a click (or {card[0]}) shows every lane again" if self.lit
                else f"a click (or {card[0]}): only what {name} counts")


class Titles(QWidget):
    """The headings over a pane: each lane's name and number, what they are under it. A click narrows the list to what it
    counts, or folds it."""

    clicked = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.titles: list[Title] = []
        self.setFixedHeight(HEAD_H)
        self.setMouseTracking(True)

    def set(self, titles: list[Title]) -> None:
        if titles != self.titles:
            self.titles = titles
            self.update()

    def at(self, x: float) -> Title | None:
        return next((one for one in self.titles if one.x - 6 <= x < one.x + one.wide), None)

    def mouseMoveEvent(self, event) -> None:
        one = self.at(event.position().x())
        self.setToolTip(look.tip(one.tip) if one is not None else "")
        self.setCursor(Qt.CursorShape.PointingHandCursor if one is not None and one.tip else Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event) -> None:
        one = self.at(event.position().x())
        if one is not None and one.tip and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(one.lane.key)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        for one in self.titles:
            lane, x, end = one.lane, one.x, one.x + one.wide - 4
            long = listdraw.say(p, x, 18, TITLES[lane.key], look.TEXT if lane.count else look.QUIET, (12.0, True, False), one.wide - 34)
            much = listdraw.say(p, x + long + 9, 19, str(lane.count), look.QUIET, (9.4, False, True))
            if one.folds:
                signs.draw(p, "▾", x + long + much + 20, 19, 11, look.QUIET)
            if one.lit:
                p.fillRect(QRectF(x, 29, long, 2), QColor(look.ACCENT))
            at = x
            for words in one.words:
                if at + 20 > end:
                    break
                ink = next((colour for said, colour in INKS if said in words), look.QUIET)
                at += listdraw.say(p, at, 40, words, ink, D.SMALL, end - at) + 11
            if lane.away and lane.key in ("continue", "done"):
                listdraw.say(p, x, 55, " · ".join(f"{n} in {team}" for team, n in lane.away.items()), look.DIM, D.TINY, end - x)
        p.end()


class Shelf(QWidget):
    """DONE folded: its sleepers on a shelf. A click opens it."""

    clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.lane: VM.Lane | None = None
        self.bands: list[Band] = []
        self.setFixedWidth(SHELF_W + 6)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set(self, lane: VM.Lane, bands: list[Band]) -> None:
        if (lane, bands) != (self.lane, self.bands):
            self.lane, self.bands = lane, bands
            self.setToolTip(f"{TITLES[lane.key]}: {lane.count} · {lane.caption}. A click opens it.")
            self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, _event) -> None:
        if self.lane is None:
            return
        p, box = QPainter(self), QRectF(0, 6, SHELF_W, self.height() - 12)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        listdraw.plate(p, box, look.CARD, look.LINE)
        x, y = box.center().x(), box.top() + 62
        listdraw.say(p, x, box.top() + 18, TITLES[self.lane.key], look.QUIET, (8.6, True, False), middle=True)
        listdraw.say(p, x, box.top() + 35, str(self.lane.count), look.QUIET, listdraw.MONO, middle=True)
        for band in self.bands:
            if y > box.bottom() - 34:
                break
            seat = D.card_seats(band, QRectF())[0]
            listdraw.draw_face(p, replace(seat, at=QPointF(x, y), r=8.0), band.tint, awake=bool(band.tick), sign=False)
            y += 25
        signs.draw(p, "▸", x, box.bottom() - 16, 12, look.QUIET)
        p.end()


class Bands(board.Board):
    """The Board, its cards as bands. asks, given: the questions a click answers, and the option one was given."""

    answer = Signal(object, int)  # a question's button clicked: its Asking, which option

    def build(self) -> None:
        self.asks: Callable[[], Mapping[str, Asking]] = dict
        self.tint_of_team: Callable[[str], str] = lambda _team: look.TEXT
        self.modes: Mapping[str, Mode] = {}
        self.shown: list[Session] = []
        self.asked: dict[str, Asking] = {}
        self.across, self.later, self.over_with = Pane(), Pane(cards=True), Pane(cards=True)
        self.panes = {"across": self.across, "continue": self.later, "done": self.over_with}
        self.heads = {name: Titles() for name in self.panes}
        self.shelf = Shelf()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 4, 0, 4)
        row.setSpacing(4)
        self.parts = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.parts.setSpacing(round(D.GAP - D.SIDE))
        right = QVBoxLayout()
        right.setSpacing(6)
        self.boxes: dict[str, QWidget] = {}
        for name, pane in self.panes.items():
            box = self.boxes[name] = QWidget()
            column = QVBoxLayout(box)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(0)
            column.addWidget(self.heads[name])
            column.addWidget(pane, 1)
            pane.clicked.connect(self.click_on)
            pane.twice.connect(self.open_requested)
            pane.menu.connect(self.menu_on)
            pane.answer.connect(self.give)
            self.heads[name].clicked.connect(self.title_clicked)
            if name != "across":
                right.addWidget(box, 1)
        self.parts.addWidget(self.boxes["across"], 70)
        self.parts.addLayout(right, 30)
        row.addLayout(self.parts, 1)
        row.addWidget(self.shelf)
        self.shelf.clicked.connect(partial(self.fold, "done", False))
        self.across.viewport().installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.Resize and watched is self.across.viewport():
            QTimer.singleShot(0, self, self.show_titles)  # its sides are elsewhere now
        return super().eventFilter(watched, event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        narrow = self.width() < NARROW
        way = QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight
        if self.parts.direction() != way:
            self.parts.setDirection(way)
            self.parts.setStretch(0, 62 if narrow else 70)
            self.parts.setStretch(1, 38 if narrow else 30)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(look.GROUND))
        p.end()

    # --- what it shows ----------------------------------------------------------------------------

    def set(self, snap: DashSnapshot, shown: list[Session] | None = None, on: str | None = None,
            ticked: Collection[str] | None = None) -> None:
        self.shown = VM.visible(snap.sessions.values(), lambda s: s.session_id in snap.hidden) if shown is None else shown
        super().set(snap, self.shown, on, ticked)

    def show_again(self) -> None:
        """A question can be answered now, or not any more, or was given an answer."""
        self.show_lanes()
        self.across.redraw_questions(set(self.asked))

    def listing(self, snap: DashSnapshot) -> rowwords.Listing:
        grouped = VM.group(self.shown, snap.pinned, snap.team_states, teams_too=True)
        return rowwords.Listing(
            grouped, snap.sessions, snap.team_states, self.accent, 200, model_shown=True, live=False, selected=self.ticked,
            pinned=snap.pinned, is_hidden=partial(in_hidden, snap.hidden), armed=snap.armed, queued=snap.queued,
            tokens=snap.session_tokens, default_cap=picks.cap_tokens(picks.default_cap()), modes=dict(self.modes),
            star=rowwords.STILL_STAR)

    def show_lanes(self) -> None:
        snap = self.snap
        if snap is None:
            return
        was, self.asked, listing = self.asked, dict(self.asks()), self.listing(snap)
        if any(session not in was or was[session].token != asked.token for session, asked in self.asked.items()):
            self.across.settled = max(self.across.settled, self.across.clock() + DEAF)  # its buttons have only just come
        by_lane: dict[str, list[Band]] = {}
        for lane in self.lanes:
            lane.folded = lane.folded and lane.key not in self.opened
            bands = made(listing, lane, snap, self.asked, self.tint_of_team, self.ticked)
            if lane.key == "waiting":  # what needs an OK or an answer before a turn that is over, the longest first; pinned before all
                bands.sort(key=lambda band: (not band.pinned, listrows.RANK[band.row.state], band.began))
            by_lane[lane.key] = bands
        self.cards = {band.key: band for bands in by_lane.values() for band in bands}
        for pane in self.panes.values():
            pane.given = self.given
        self.keep_pick()
        done = next(lane for lane in self.lanes if lane.key == "done")
        self.boxes["done"].setVisible(not done.folded)
        self.shelf.setVisible(done.folded)
        self.shelf.set(done, by_lane["done"] if done.folded else [])
        self.across.say_none(self.nobody(snap, bool(self.cards)))
        self.across.set([*by_lane["waiting"], *by_lane["open"]])
        self.later.set(by_lane["continue"])
        self.over_with.set([] if done.folded else by_lane["done"])
        self.show_picked()
        self.show_titles()

    def nobody(self, snap: DashSnapshot, closed: bool) -> str:
        """What stands where the bands would, with none: closed: there are cards of closed ones to pick."""
        if any(session.exit is Exit.RUNNING for session in snap.sessions.values()):
            return "Nobody open in what is shown."  # filtered, or hidden
        enter = ", Enter opens the one you pick" if closed else ""
        return f"Nobody is open. n opens a new session, T goes to the teams{enter}."

    given: Callable[[str], int] = staticmethod(lambda _session: -1)

    def show_titles(self) -> None:
        lanes = {lane.key: lane for lane in self.lanes}
        if not lanes:
            return
        at = self.across.at
        sides = [Title(lanes[key], x, wide, key == self.on) for key, (x, wide) in (("waiting", at.waiting), ("open", at.open))]
        self.heads["across"].set(sides)
        for name in ("continue", "done"):
            self.heads[name].set([Title(lanes[name], 4, self.heads[name].width() - 8, name == self.on, name == "done")])

    def set_motion(self, motion: str) -> None:
        for pane in self.panes.values():
            pane.set_motion(motion)

    def tick(self, seconds: float) -> None:
        for pane in self.panes.values():
            pane.tick(seconds)

    def tell_of(self, a: str, b: str) -> None:
        self.across.tell_of(a, b)

    def answered(self, session: str) -> None:
        self.across.answered(session)

    def give(self, session: str, option: int) -> None:
        if session in self.asked:
            self.answer.emit(self.asked[session], option)

    # --- picking ----------------------------------------------------------------------------------

    def lane_keys(self, lane: VM.Lane) -> list[str]:
        """In the order the bands are drawn in."""
        keys = super().lane_keys(lane)
        return sorted(keys, key=list(self.cards).index) if lane.key == "waiting" else keys

    def show_picked(self) -> None:
        for pane in self.panes.values():
            pane.set_pick(self.pick or "", self.member)

    def mean(self, session: str) -> None:
        super().mean(session)
        self.show_picked()

    def move(self, key: str | None) -> None:
        super().move(key)
        if key is not None:
            for pane in self.panes.values():
                pane.show_band(key)
            self.show_picked()

    def click_on(self, key: str, member: str) -> None:
        """A band clicked: picked; on a member's face that one of it is meant."""
        self.setFocus()
        if member and key == self.pick:
            self.mean(member)
            return
        self.move(key)
        if member:
            self.mean(member)

    def menu_on(self, key: str, member: str, at: QPoint) -> None:
        self.click_on(key, member)
        self.menu.emit(at)

    def title_clicked(self, lane: str) -> None:
        if lane == "done":
            self.fold(lane, True)
        else:
            self.card.emit(lane)

    def columns(self) -> list[Pane]:
        """The panes with something to pick, left to right."""
        return [pane for name, pane in self.panes.items() if pane.bands and not self.boxes[name].isHidden()]

    def column(self) -> Pane | None:
        return next((pane for pane in self.columns() if any(band.key == self.pick for band in pane.bands)), None)

    def step(self, by: int) -> None:
        pane = self.column() or next(iter(self.columns()), None)
        if pane is None:
            return
        keys = [band.key for band in pane.bands]
        row = keys.index(self.pick) if self.pick in keys else 0
        self.move(keys[max(0, min(row + by, len(keys) - 1))])

    def keyPressEvent(self, event) -> None:
        key, pane, panes = event.key(), self.column(), self.columns()
        if pane is None:
            QWidget.keyPressEvent(self, event)
        elif key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            self.step(1 if key == Qt.Key.Key_Down else -1)
        elif key in (Qt.Key.Key_Home, Qt.Key.Key_End):
            self.move(pane.bands[0 if key == Qt.Key.Key_Home else -1].key)
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            to = panes.index(pane) + (1 if key == Qt.Key.Key_Right else -1)
            if 0 <= to < len(panes):
                self.move(self.beside(pane, panes[to]))
        else:
            QWidget.keyPressEvent(self, event)

    def beside(self, pane: Pane, other: Pane) -> str:
        """The one of another pane that is in sight nearest to the height of the pick."""
        box = pane.rect_of(self.pick or "") or QRectF()
        high = min(max(box.center().y(), 0.0), pane.viewport().height())
        seen = [other.bands[at].key for at in other.in_sight()] or [band.key for band in other.bands]
        return min(seen, key=lambda key: abs((other.rect_of(key) or QRectF()).center().y() - high))

    def contextMenuEvent(self, event) -> None:
        """The menu key (or Shift+F10): the picked one's menu, at it."""
        if event.reason() != QContextMenuEvent.Reason.Keyboard or self.pick is None:
            event.ignore()
            return
        pane = self.column()
        box = pane.rect_of(self.pick) if pane is not None else None
        spot = QPoint(round(box.left()) + 24, round(box.center().y())) if box is not None else self.rect().center()
        self.menu.emit((pane.viewport() if pane is not None and box is not None else self).mapToGlobal(spot))

    # --- Bit's places -----------------------------------------------------------------------------

    def pane_of(self, card: str | None) -> Pane | None:
        if card is None or not self.isVisible():
            return None
        return next((pane for pane in self.columns() if pane.rect_of(card) is not None), None)

    def place_of(self, card: str | None) -> QRect | None:
        """Where a card's column is on the screen, for a band its side; the shelf for one that is folded away."""
        pane = self.pane_of(card)
        if pane is not None and card is not None:
            x, wide = self.side_of(card, pane)
            return QRect(pane.mapToGlobal(QPoint(round(x), 0)), QSize(round(wide), pane.height()))
        folded = card is not None and self.isVisible() and self.shelf.isVisible() and any(band.key == card for band in self.shelf.bands)
        return QRect(self.shelf.mapToGlobal(QPoint(0, 0)), self.shelf.size()) if folded else None

    def side_of(self, card: str, pane: Pane) -> tuple[float, float]:
        """From where, how wide: of a band, the side its lane is."""
        if pane is not self.across:
            return 0.0, float(pane.width())
        waits = any(lane.key == "waiting" and card in lane.items for lane in self.lanes)
        return pane.at.waiting if waits else pane.at.open

    def tops(self) -> QRect | None:
        if not self.isVisible():
            return None
        return QRect(self.mapToGlobal(QPoint(8, 4)), QSize(max(1, self.width() - 16), 1))

    def edge_of(self, card: str | None) -> int | None:
        pane = self.pane_of(card)
        box = pane.rect_of(card) if pane is not None and card is not None else None
        if pane is None or box is None or not 0 <= box.top() < pane.viewport().height():
            return None
        return pane.viewport().mapToGlobal(QPoint(0, round(box.top()))).y()

    def picture_of(self, card: str | None) -> QPixmap | None:
        pane = self.pane_of(card)
        box = pane.rect_of(card) if pane is not None and card is not None else None
        if pane is None or card is None or box is None or not box.intersects(QRectF(pane.viewport().rect())):
            return None
        x, wide = self.side_of(card, pane)
        box = box.intersected(QRectF(x, box.top(), wide, box.height()))
        return pane.viewport().grab(box.toAlignedRect())
