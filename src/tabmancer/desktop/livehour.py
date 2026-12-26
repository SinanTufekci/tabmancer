"""Live, the last hour: a lane for each open session, its face at "now", what it did behind it (livelanes draws them).

The one view that says what went on while you were not here: who waited how long, who has been on one thing for an
hour, who told whom. It holds a pick as the List and the Board do, in the drawer's words, and every key of a session
works on it. The most urgent come first when the view is opened; from then on nothing jumps.

What stands still is kept as a picture, made anew when something changed or the time went on by a pixel; a beat paints
the faces that move, and Bit, no more."""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Collection, Mapping
from dataclasses import replace
from functools import partial

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAccessible,
    QAccessibleEvent,
    QColor,
    QContextMenuEvent,
    QPainter,
    QPixmap,
    QRegion,
)
from PySide6.QtWidgets import QAbstractScrollArea, QFrame, QToolTip

from .. import bitmoves, picks, rowwords
from .. import viewmodel as VM
from ..asking import Asking
from ..lasthour import Away, Hour
from ..sessions import Exit, Session
from ..store import DashSnapshot
from . import bitfine, listdraw, listmotion, listrows, livelanes, look, poses
from .facemotion import FaceMotion
from .livelanes import NOTHING, SPANS, Block, Lane, Plan, Spot
from .table import DEAF, FRAME_MS, SCROLL, Table, bright, in_hidden

CALM_STEP = 60.0  # seconds from one picture to the next with less motion
TELLS = 300  # milliseconds the pointer rests before it is told something
AWAY_LEAST = 5 * 60  # seconds: a shorter while away is none
BIT, BIT_ROOM = 0.62, 62  # how large Bit is beside what it tells, and its room there
WAVES = 90  # beats it waves for when it comes with news
OPENS = 0.5  # seconds from its coming in sight to what the window then hands in
SETTLES = 12.0  # seconds a message seen on its way takes to be in the data too
NONE_OPEN = "No session is open. Enter in the Table opens one, New Session starts one."
NONE_HERE = "No open session among these: another project, or other words to find, show the others."
CROWD = 60  # so many lines between lanes can still be read; Today can have a thousand
LANDED = listmotion.FLIES + listmotion.FADES


class LiveHour(FaceMotion, QAbstractScrollArea):
    """picked: the session picked now ('' for none); open_requested: one double-clicked; menu: the picked one's menu
    asked for, where on the screen; answer: a question's button clicked; spanned: another time to look back over;
    away_closed: the line of what you missed put away; bit_here: Bit stands in that line, or not any more."""

    picked = Signal(str)
    open_requested = Signal(str)
    menu = Signal(QPoint)
    answer = Signal(object, int)
    spanned = Signal(str)
    away_closed = Signal()
    bit_here = Signal(bool)
    opened = Signal()  # it came in sight

    # Whose colour is whose, and which row has just changed, is as in the List: the same few lines.
    team_tint = Table.team_tint
    lone_tint = Table.lone_tint
    lit = Table.lit
    light = Table.light

    def __init__(self, accent: str, clock: Callable[[], float] = time.monotonic, wall: Callable[[], float] = time.time) -> None:
        super().__init__()
        self.accent, self.clock, self.wall = accent, clock, wall
        self.snap: DashSnapshot | None = None
        self.shown: list[Session] = []
        self.listing: rowwords.Listing | None = None
        self.ticked: frozenset[str] = frozenset()
        self.tint_of_team: Callable[[str], str] | None = None
        self.asks: Callable[[], Mapping[str, Asking]] = dict
        self.given: Callable[[str], int] = lambda _session: -1
        self.asked: dict[str, Asking] = {}
        self.span = SPANS[1]
        self.hour = Hour()  # the time behind them
        self.put: float = 0.0  # the while away whose line you put away, by when it began
        self.missed: tuple[list[livelanes.News], str] = ([], "")
        self.at = wall()  # the moment drawn as "now"
        self.lanes: dict[str, Lane] = {}
        self.names: dict[str, str] = {}
        self.order: list[str] = []  # the blocks, as they came to stand when the view was opened
        self.sorts = 0.0  # till when what is handed in sorts them anew
        self.plan = Plan()
        self.goal = Plan()  # where all of it belongs, while it is on its way
        self.was: dict[str, float] = {}
        self.began = 0.0
        self.pick: str | None = None
        self.row = 0
        self.over: tuple[str, str, int] | None = None  # what is under the pointer: its kind, whose, which
        self.down: tuple[str, str, int] | None = None
        self.down_for: Asking | None = None
        self.settled = 0.0
        self.pointer: QPoint | None = None
        self.telling = False  # the pointer rested: it is told what is there
        self.told_box = QRect()
        self.motion = "full"
        self.now, self.beat = 0.0, 0
        self.flash: dict[str, float] = {}
        self.states: dict[str, str] = {}
        self.turns: dict[str, tuple[str, float]] = {}
        self.notes: list[listmotion.Note] = []
        self.ticks: list[listmotion.Tick] = []
        self.tick_ground = QRegion()
        self.spots: dict[str, tuple[listdraw.Seat, str]] = {}  # the faces in sight, by session
        self.moving: list[tuple[listdraw.Seat, str]] = []
        self.faces: dict[str, tuple[tuple, QPoint, QPixmap]] = {}  # each as it was drawn last: of what, where, the picture
        self.due: set[str] = set()  # whose turn it is to be drawn anew
        self.still = QPixmap()
        self.still_of: tuple = ()
        self.stale: QRegion | None = None  # what of it is to be drawn anew (None: all)
        self.pills: list[tuple[livelanes.Span, QRectF]] = []
        self.told: list[tuple[str, QRectF]] = []  # whose news stands where in the line
        self.cross = QRectF()
        self.calls: list[tuple[str, QRectF]] = []  # who needs you out of sight, at the edges
        self.crowded = False  # more messages than lines can show
        self.bit_beat, self.bit_stands = 0, False
        self.bit_free: Callable[[], bool] = lambda: True  # nothing else shows Bit now (Loading, a small window)
        self.bit_seen = True
        self.bit_stood = QRect()  # where it stood last: it goes from there
        self.runs = QTimer(self)
        self.runs.setInterval(FRAME_MS)
        self.runs.timeout.connect(self.go_on)
        self.rests = QTimer(self)
        self.rests.setSingleShot(True)
        self.rests.setInterval(TELLS)
        self.rests.timeout.connect(self.tell_now)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.verticalScrollBar().setSingleStep(SCROLL)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.viewport().setMouseTracking(True)
        self.setAccessibleName("Live: the open sessions and what each did")
        self.setStyleSheet(f"LiveHour, QAbstractScrollArea {{ background:{look.GROUND}; border:none; }}")

    # --- what it shows ----------------------------------------------------------------------------

    @property
    def keys(self) -> list[str]:
        return list(self.goal.order)

    def set(self, snap: DashSnapshot, shown: list[Session], ticked: Collection[str] | None = None) -> None:
        """The open sessions among these, as the store read them; ticked: None as they were."""
        if self.clock() < self.sorts:  # it was opened this moment, with what was read when it was last in sight
            self.order, self.sorts = [], 0.0
        self.snap = snap
        self.shown = [session for session in shown if session.exit is Exit.RUNNING]
        if ticked is not None:
            self.ticked = frozenset(ticked)
        self.show_rows()

    def set_hour(self, hour: Hour) -> None:
        """The time behind them: what each did, the messages between them, when you were not here."""
        same = replace(hour, at=self.hour.at) == self.hour
        self.hour = hour
        if not same:
            self.show_rows()

    @property
    def away(self) -> Away | None:
        """When you were not here, till you put its line away."""
        away = self.hour.away
        if away is None or away.end is None or away.start == self.put or away.end - away.start < AWAY_LEAST:
            return None
        return away

    def set_ticked(self, ids: Collection[str]) -> None:
        if frozenset(ids) != self.ticked:
            self.ticked = frozenset(ids)
            self.redraw()

    def set_span(self, key: str) -> None:
        span = next((one for one in SPANS if one.key == key), self.span)
        if span is self.span:
            return
        self.span, self.telling = span, False
        self.show_rows()
        self.spanned.emit(span.key)

    def longer(self, by: int) -> None:
        """A longer time in sight (by 1) or a shorter one (-1)."""
        self.set_span(SPANS[max(0, min(SPANS.index(self.span) + by, len(SPANS) - 1))].key)

    def set_motion(self, motion: str) -> None:
        self.motion, self.faces = motion, {}
        if motion != "full":
            self.was, self.notes, self.turns, self.ticks = {}, [], {}, []
            self.plan = self.goal
            self.runs.stop()
        self.redraw()

    def start(self) -> float:
        """From when on the lanes tell."""
        first = min((past.stretches[0].start for key, past in self.hour.lanes.items() if key in self.lanes and past.stretches),
                    default=None)
        return livelanes.begins(self.span, self.at, first)

    def listing_now(self) -> rowwords.Listing | None:
        snap = self.snap
        if snap is None:
            return None
        grouped = replace(VM.group(self.shown, snap.pinned, snap.team_states, teams_too=False),
                          members=VM.group(self.shown, snap.pinned, snap.team_states).members)
        return rowwords.Listing(
            grouped, snap.sessions, snap.team_states, self.accent, listrows.WHOLE, model_shown=True, live=True,
            unfolded=frozenset(), selected=self.ticked, pinned=snap.pinned, is_hidden=partial(in_hidden, snap.hidden),
            armed=snap.armed, queued=snap.queued, tokens=snap.session_tokens,
            default_cap=picks.cap_tokens(picks.default_cap()), modes={}, star=rowwords.STILL_STAR)

    def show_rows(self) -> None:
        """All of it again: who is open and how each stands; the pick stays on its session, or goes to the one that took
        its place; what is read stays where it is."""
        self.listing = listing = self.listing_now()
        if listing is None:
            return
        asked = dict(self.asks())
        if asked.keys() - self.asked.keys() or any(asked[key].token != one.token for key, one in self.asked.items() if key in asked):
            self.settled = self.clock() + DEAF
        self.asked = asked

        def words(key: str, session: Session | None) -> rowwords.RowWords:
            said = rowwords.row(listing, key, session)
            return bright(said) if session is not None else said

        with picks.read_once():
            rows = {row.key: row for row in listrows.rows(listing, words, asked) if row.kind == "session"}
        self.make_lanes(rows)
        keys = self.lay_out(new=True)
        place = VM.kept_row(keys, self.pick, self.row, True)
        picked, self.pick = self.pick, keys[place] if place is not None else keys[0] if keys else None
        self.row = keys.index(self.pick) if self.pick is not None else 0
        if self.pick != picked:
            self.lay_out()  # among those that rested the one picked is always shown
            self.redraw()
            self.say_pick()
            self.picked.emit(self.pick or "")

    def make_lanes(self, rows: Mapping[str, listrows.Row]) -> None:
        assert self.listing is not None and self.snap is not None
        members, sessions = self.listing.grouped.members, self.snap.sessions
        places = [sessions[key].project for key in rows if key not in members]
        self.lanes, self.names = {}, {}
        for key, row in rows.items():
            session = sessions[key]
            team, name = members.get(key, ("", ""))
            state = self.snap.team_states.get(team)
            lead = state is not None and state.team.lead is not None and state.team.lead.name == name
            if not team:
                name = session.project if session.project and places.count(session.project) == 1 else session.title or session.project
            self.lanes[key] = Lane(replace(row, team=team, member=name if team else "", lead=lead),
                                   self.hour.lanes.get(key, NOTHING), name, self.team_tint(team) if team else self.lone_tint(key))
            self.names[key] = f"{team} {name}" if team else name

    def blocks(self) -> list[Block]:
        """The teams and the lone ones, each where it came to stand when the view was opened; one that is new before the
        first that is less urgent."""
        assert self.snap is not None
        start, sessions = self.start(), self.snap.sessions
        crews: dict[str, list[Lane]] = {}
        for lane in self.lanes.values():
            crews.setdefault(lane.row.team or f"one:{lane.key}", []).append(lane)

        def rests(lane: Lane) -> bool:
            return lane.row.state == "idle" and not livelanes.in_span(lane.past, start, self.at)

        def urgent(key: str) -> tuple:
            return min((listrows.RANK[lane.row.state], VM.in_turn(sessions[lane.key]), rests(lane)) for lane in crews[key])

        kept = [key for key in self.order if key in crews]
        for key in sorted(crews.keys() - set(kept), key=lambda k: (urgent(k), k)):
            at = next((n for n, other in enumerate(kept) if urgent(other) > urgent(key)), len(kept))
            kept.insert(at, key)
        self.order = kept
        out, alone = [], []
        long = [crews[key][0] for key in kept if key.startswith("one:") and crews[key][0].row.state == "waiting"
                and livelanes.turned_long(crews[key][0].past, start)]
        long = long if len(long) >= livelanes.MANY else []  # as many equal lanes would say nothing
        for key in kept:
            lanes = crews[key]
            if key.startswith("one:"):
                if lanes[0] in long:
                    if lanes[0] is long[0]:
                        out.append(Block(livelanes.LONG, rested=tuple(long)))
                elif rests(lanes[0]):
                    alone.append(lanes[0])
                else:
                    out.append(Block(key, (lanes[0],), tint=lanes[0].tint))
                continue
            state = self.snap.team_states.get(key)
            places = {member.name: at for at, member in enumerate(state.team.ordered)} if state is not None else {}
            lanes.sort(key=lambda lane: places.get(lane.row.member, len(places)))
            out.append(Block(f"team:{key}", tuple(lane for lane in lanes if not rests(lane)),
                             tuple(lane for lane in lanes if rests(lane)), key,
                             state.team.goal if state is not None else "", lanes[0].tint))
        if alone:
            out.append(Block(livelanes.REST, rested=tuple(alone)))
        return out

    def room(self) -> livelanes.Room:
        return livelanes.room(max(1, self.viewport().width()), listdraw.scale())

    def lay_out(self, new: bool = False) -> list[str]:
        """Where everything belongs. new: what was read anew: a lane that belongs elsewhere now goes there."""
        if self.snap is None:
            return []
        now = self.clock()
        was = self.tops_now()
        self.goal = livelanes.plan(self.blocks(), self.room(), self.pick or "")
        tops = self.tops_of(self.goal)
        if new:
            before, self.states = self.states, {key: lane.row.state for key, lane in self.lanes.items()}
            full = self.motion == "full" and self.isVisible()
            changed = len(was.keys() ^ tops.keys())
            if full and was and changed <= 2 * listmotion.FEW and any(abs(was[key] - top) >= 1 for key, top in tops.items() if key in was):
                self.was, self.began = was, now
                self.settled = now + listmotion.MOVE + DEAF
                self.runs.start()
            elif was.keys() != tops.keys():
                self.was = {}
            if full:
                self.turns = {key: turn for key, turn in self.turns.items() if now - turn[1] < poses.TURN and key in self.states}
                self.turns.update({key: (before[key], now) for key, state in self.states.items() if before.get(key, state) != state})
                if self.turns:
                    self.runs.start()
            away = self.away
            self.missed = (livelanes.news_of(away, self.lanes, self.at), livelanes.went_round(self.hour.said, away)) if away else ([], "")
        self.plan = self.plan_now()
        self.fit_bar()
        self.place_top()
        self.redraw()
        self.stand_bit()
        return list(self.goal.order)

    @staticmethod
    def tops_of(plan: Plan) -> dict[str, float]:
        tops = {f"block:{block.key}": box.top() for block, box in plan.blocks}
        return tops | {key: spot.box.top() for key, spot in plan.spots.items()}

    def tops_now(self) -> dict[str, float]:
        return self.tops_of(self.plan_now())

    def plan_now(self) -> Plan:
        """The plan as it is at this moment, on its way or there."""
        return livelanes.moved(self.goal, self.was, poses.smooth((self.clock() - self.began) / listmotion.MOVE)) if self.was else self.goal

    def fit_bar(self) -> None:
        port = max(1, self.viewport().height() - self.room().top)
        bar = self.verticalScrollBar()
        bar.setPageStep(port)
        bar.setRange(0, max(0, math.ceil(self.goal.high) - port))

    def place_top(self) -> None:
        """What stands over the lanes: the spans to pick from, and the line of what you missed."""
        here = self.room()
        self.pills = livelanes.pills(8 + listdraw.wide(self.span.title, livelanes.TITLE) + 14, 18)
        self.told, self.cross = [], QRectF()
        line = self.away_box(here)
        if line.isEmpty():
            return
        self.cross = QRectF(line.right() - 30, line.top() + 5, 24, 24)
        x, end = line.left() + BIT_ROOM + listdraw.wide(self.away_words(line), listdraw.SECOND_BOLD) + 14, line.right() - 34
        more = listdraw.wide("+99 more", listdraw.SECOND) + 6

        def long(one: livelanes.News) -> float:
            return 24 + listdraw.wide(self.names.get(one.key, ""), listdraw.SECOND_BOLD) + 6 + listdraw.wide(one.words, listdraw.SECOND) + 18

        done = next((one for one in self.missed[0] if livelanes.ends_well(one)), None)  # it has room in any case
        shown: list[livelanes.News] = [] if done is None else [done]
        for one in self.missed[0]:
            if one is done:
                continue
            if x + sum(map(long, (*shown, one))) - 18 > (end if len(shown) + 1 == len(self.missed[0]) else end - more):
                break
            shown.append(one)
        for one in sorted(shown, key=self.missed[0].index):
            if x + long(one) - 18 <= end:
                self.told.append((one.key, QRectF(x, line.center().y() - 12, long(one) - 18, 24)))
                x += long(one)

    def away_box(self, here: livelanes.Room) -> QRectF:
        if self.away is None or not (self.missed[0] or self.missed[1]):
            return QRectF()
        if here.small:
            return QRectF(8, 37, here.wide - 16, 34)
        left = self.pills[-1][1].right() + 18
        return QRectF(left, 1, here.wide - 4 - left, 34)

    def away_words(self, line: QRectF) -> str:
        assert self.away is not None
        lasted = livelanes.lasted((self.away.end or 0.0) - self.away.start)
        return f"While you were away, {lasted}" if line.width() > 620 else f"Away {lasted}"

    # --- painting ---------------------------------------------------------------------------------

    def redraw(self, where: QRect | QRegion | None = None) -> None:
        """That much of what stands still is to be drawn anew (None: all)."""
        if where is None:
            self.stale = None
            self.viewport().update()
        else:
            if self.stale is not None:
                self.stale += where
            self.viewport().update(where)

    def redraw_lane(self, key: str) -> None:
        spot = self.plan.spots.get(key)
        if spot is not None:
            self.redraw(self.seen(spot.box).toAlignedRect())

    def redraw_letters(self, key: str) -> None:
        """The messages of this one that go over other lanes: they are clear while the pointer is on it."""
        if self.crowded:  # they come and go with it
            self.redraw(self.lanes_port().toAlignedRect())
            return
        times, spots, down = self.times(), self.plan.spots, self.room().top - self.verticalOffset()
        for one in self.hour.said:
            if key in (one.sender, one.receiver) and one.sender in spots and one.receiver in spots and one.at > times.start:
                a, b = spots[one.sender], spots[one.receiver]
                if not a.lane.row.team or a.lane.row.team != b.lane.row.team:
                    top, bottom = sorted((a.at.y() + down, b.at.y() + down))
                    self.redraw(QRectF(times.at(one.at) - 8, top - 4, 14, bottom - top + 8).toAlignedRect())

    def seen(self, box: QRectF) -> QRectF:
        """A place among the lanes, in the viewport."""
        return box.translated(0, self.room().top - self.verticalOffset())

    def verticalOffset(self) -> int:
        return self.verticalScrollBar().value()

    def lanes_port(self) -> QRectF:
        top = self.room().top - 6
        return QRectF(0, top, self.viewport().width(), max(0, self.viewport().height() - top))

    def times(self) -> livelanes.Times:
        here = self.room()
        return livelanes.Times(self.start(), self.at, here.left, here.now)

    def keep_still(self) -> None:
        port, ratio = self.viewport(), self.devicePixelRatioF()
        made_of = (port.size(), ratio, self.verticalOffset())
        if made_of != self.still_of or self.stale is None:
            self.still = QPixmap(max(1, math.ceil(port.width() * ratio)), max(1, math.ceil(port.height() * ratio)))
            self.still.setDevicePixelRatio(ratio)
            self.still_of, self.stale = made_of, QRegion(port.rect())
        elif self.stale.isEmpty():
            return
        painter = QPainter(self.still)
        try:
            painter.setClipRegion(self.stale)
            self.draw_still(painter, QRectF(self.stale.boundingRect()))
        finally:  # left open, it would end the program with the picture
            painter.end()
        self.stale = QRegion()

    def draw_still(self, p: QPainter, clip: QRectF) -> None:
        """All that stands still, as far as it is in clip."""
        here, times = self.room(), self.times()
        down = here.top - self.verticalOffset()
        port = self.lanes_port()
        foot = min(port.bottom(), self.plan.high + down - livelanes.GAP)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(clip, QColor(look.GROUND))
        self.draw_top(p, here, times)
        p.setClipRect(port, Qt.ClipOperation.IntersectClip)
        reach = clip.intersected(port)
        see = livelanes.See(self.pick or "", self.over[1] if self.over is not None and self.over[0] in ("lane", "button") else "",
                            self.ticked, self.stands, self.lit)
        shown: list[tuple[Spot, QRectF, QColor]] = []
        moving, spots = [], {}
        for block, box in self.plan.blocks:
            box = box.translated(0, down)
            if box.bottom() < port.top() or box.top() > port.bottom():
                continue
            if box.intersects(reach):
                livelanes.draw_block(p, block, box, here, self.span, self.plan.more.get(block.key, 0))
            for lane in (*block.lanes, *block.rested):
                spot = self.plan.spots[lane.key]
                place = spot.box.translated(0, down)
                if place.bottom() < port.top() or place.top() > port.bottom():
                    continue
                if spot.r:
                    seat = livelanes.seat_of(spot, down)
                    spots[lane.key] = (seat, lane.tint)
                    if self.motion != "off":
                        moving.append((seat, lane.tint))
                if not place.intersects(reach):
                    continue
                ground = livelanes.under_lane(lane, see, livelanes.ground_of(block).name())
                livelanes.draw_ground(p, spot, place, see)
                shown.append((spot, place, ground))
        if not self.plan.blocks:
            some = self.snap is not None and any(session.exit is Exit.RUNNING for session in self.snap.sessions.values())
            listdraw.say(p, here.left, here.top + 24, NONE_HERE if some else NONE_OPEN, look.MUTED, listdraw.SECOND)
        livelanes.draw_lines(p, times, port.top(), foot)
        lanes = [one for one in shown if not one[0].rests]
        for spot, place, _ground in lanes:
            livelanes.draw_past(p, spot.lane, place.top() + livelanes.ROW / 2, times)
        self.draw_letters(p, times, down, reach)
        for spot, place, ground in lanes:
            livelanes.draw_said(p, spot.lane, place.top() + livelanes.ROW / 2, times, ground)
            livelanes.draw_now(p, spot.lane, place, here, see, ground, times)
        for spot, place, _ground in shown:
            if spot.rests and self.is_alone(spot.lane):
                chosen = spot.lane.key in (see.picked, see.hovered)
                listdraw.say(p, spot.at.x() + 15, place.center().y(), spot.lane.name, look.TEXT if chosen else look.QUIET, livelanes.NAME,
                             here.wide - spot.at.x() - 24)
            if spot.r:
                p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
                seat = livelanes.seat_of(spot, down)
                listdraw.draw_round(p, seat, spot.lane.row.mark)
                if self.motion == "off":
                    listdraw.draw_face(p, seat, spot.lane.tint)
        self.spots, self.moving = spots, moving
        self.faces = {key: kept for key, kept in self.faces.items() if key in spots}

    def is_quiet(self, a: Lane, b: Lane) -> bool:
        """Whether the line of a message between them goes over the lanes of others, and the pointer is on neither."""
        return (not a.row.team or a.row.team != b.row.team) and (self.over is None or self.over[1] not in (a.key, b.key))

    def is_alone(self, lane: Lane) -> bool:
        return not lane.row.team

    def stands(self, session: str, option: int) -> str:
        """How an answer's button stands, as in the List."""
        given, here = self.given(session), ("button", session, option)
        if given >= 0:
            return "down" if given == option else "off"
        return "down" if self.down == here == self.over else "on" if self.over == here and self.down is None else ""

    def draw_top(self, p: QPainter, here: livelanes.Room, times: livelanes.Times) -> None:
        listdraw.say(p, 8, 18, self.span.title, look.TEXT, livelanes.TITLE)
        over = self.over or ("", "", 0)
        livelanes.draw_pills(p, self.pills, self.span.key, over[1] if over[0] == "span" else "")
        line = self.away_box(here)
        if not line.isEmpty():
            listdraw.plate(p, line, look.CARD, look.LINE)
            mid = line.center().y()
            x = line.left() + BIT_ROOM
            x += listdraw.say(p, x, mid, self.away_words(line), look.TEXT, listdraw.SECOND_BOLD) + 14
            news = {one.key: one for one in self.missed[0]}
            for key, box in self.told:
                lane, one = self.lanes[key], news[key]
                if over == ("news", key, 0):
                    listdraw.plate(p, box.adjusted(-5, 0, 5, 0), look.HOVER)
                p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
                seat = replace(livelanes.seat_of(self.plan.spots[key], 0), at=QPointF(box.left() + 9, mid), r=livelanes.REST_R)
                listdraw.draw_round(p, seat, lane.row.mark)
                listdraw.draw_face(p, seat, lane.tint)
                name = listdraw.say(p, box.left() + 24, mid, self.names[key], look.TEXT, listdraw.SECOND_BOLD)
                listdraw.say(p, box.left() + 24 + name + 6, mid, one.words, one.ink, listdraw.SECOND)
                x = box.right() + 18
            rest = len(self.missed[0]) - len(self.told)
            words = " · ".join(filter(None, (f"+{rest} more" if rest else "", self.missed[1])))
            room = line.right() - 38 - x
            if listdraw.wide(words, listdraw.SECOND) > room:
                words = f"+{rest} more" if rest else ""
            listdraw.say(p, x, mid, words, look.QUIET, listdraw.SECOND, room)
            livelanes.draw_cross(p, self.cross.center(), over[0] == "cross")
        livelanes.draw_clock(p, times, here.top - 18, self.away)

    def letters(self, times: livelanes.Times) -> list[tuple[float, str, str]]:
        """The messages there is a line for: where, from whom, to whom. Many in one minute are one: they would only lie on
        each other. One still seen on its way is not there yet."""
        now, spots = self.clock(), self.plan.spots
        flying = {(note.a, note.b) for note in self.notes if note.flies and now - note.start < LANDED}
        out: dict[tuple[str, str, int], float] = {}
        for one in self.hour.said:
            if one.sender not in spots or one.receiver not in spots or not times.start < one.at <= times.now:
                continue
            if (one.sender, one.receiver) in flying and self.wall() - one.at < SETTLES:
                continue
            x = min(times.at(one.at), times.right - 4)
            out.setdefault((one.sender, one.receiver, round(x / 6)), x)
        return [(x, a, b) for (a, b, _), x in out.items()]

    def draw_letters(self, p: QPainter, times: livelanes.Times, down: float, reach: QRectF) -> None:
        """The messages, from lane to lane at their minute. Where they are so many that no lane could be read behind them,
        only those of the one picked and of the one under the pointer; of the others a notch in the sender's lane."""
        spots, letters = self.plan.spots, self.letters(times)
        self.crowded = len(letters) > CROWD
        meant = {self.pick, self.over[1] if self.over is not None else ""}
        for x, sender, receiver in letters:
            if not reach.left() - 8 <= x <= reach.right() + 8:
                continue
            one, other = spots[sender], spots[receiver]
            a, b = one.at.y() + down, other.at.y() + down
            if max(a, b) + 14 < reach.top() or min(a, b) - 14 > reach.bottom():
                continue
            if self.crowded and not {sender, receiver} & meant:
                if not one.rests:
                    livelanes.draw_notch(p, x, a, one.lane.tint)
            elif abs(a - b) > 4:
                livelanes.draw_letter(p, x, a, b, one.lane.tint, self.is_quiet(one.lane, other.lane))

    def paintEvent(self, event) -> None:
        self.keep_still()
        painter = QPainter(self.viewport())
        painter.drawPixmap(0, 0, self.still)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        painter.save()
        painter.setClipRect(self.lanes_port(), Qt.ClipOperation.IntersectClip)
        for seat, tint in self.moving:
            if event.region().intersects(self.round_of(seat)):
                self.show_face(painter, seat, tint)
        self.due.clear()
        self.draw_notes(painter)
        self.draw_calls(painter)
        painter.restore()
        self.draw_bit(painter)
        self.draw_told(painter)
        painter.end()

    def show_face(self, p: QPainter, seat: listdraw.Seat, tint: str) -> None:
        """A face: drawn anew when it is its turn, else as it was. With what they wear two neighbours overlap, so one
        that moves has both of them painted again."""
        ratio, moves = self.devicePixelRatioF(), seat.key in self.turns or any(seat.key in (n.a, n.b) for n in self.notes)
        kept, made_of = self.faces.get(seat.key), (seat, tint, ratio)
        if kept is None or kept[0] != made_of or seat.key in self.due or moves:
            box = self.round_of(seat).adjusted(-2, -2, 2, 2)
            picture = QPixmap(math.ceil(box.width() * ratio), math.ceil(box.height() * ratio))
            picture.setDevicePixelRatio(ratio)
            picture.fill(Qt.GlobalColor.transparent)
            painter = QPainter(picture)
            try:
                painter.setRenderHints(p.renderHints())
                painter.translate(-box.topLeft())
                self.draw_face(painter, seat, tint)
            finally:  # left open, it would end the program with the picture
                painter.end()
            kept = self.faces[seat.key] = made_of, box.topLeft(), picture.copy()  # without what it was drawn with
        p.drawPixmap(kept[1], kept[2])

    # --- Bit ---------------------------------------------------------------------------------------

    def bit_box(self) -> QRect:
        line = self.away_box(self.room())
        if line.isEmpty():
            return QRect()
        return QRectF(line.left() + 2, line.top() - 6, BIT_ROOM - 6, line.height() + 6).toAlignedRect()

    def stand_bit(self) -> None:
        """Bit comes to the line with what you missed, or goes from it."""
        box = self.bit_box()
        stands = self.isVisible() and not box.isEmpty()
        if stands:
            self.bit_stood = box
        if stands != self.bit_stands:
            self.bit_stands, self.bit_beat = stands, 0
            self.bit_here.emit(stands)

    def draw_bit(self, p: QPainter) -> None:
        box = self.bit_box()
        if box.isEmpty() or not self.bit_free():
            return
        moves = self.motion == "full"
        action = "wave" if moves and self.bit_beat < WAVES else "idle"
        context = bitmoves.Context(beat=self.bit_beat, frame=self.bit_beat) if moves else bitmoves.Context()
        p.save()
        p.translate(box.left() + BIT_ROOM / 2 - 2, box.bottom() + 1)
        bitfine.paint(p, bitmoves.frame(action, context), BIT, shadow=False)
        p.restore()

    # --- who needs you out of sight -----------------------------------------------------------------

    def place_calls(self) -> None:
        """At the edge beyond which one needs you: the nearest there, and how many more."""
        port, down = self.lanes_port(), self.room().top - self.verticalOffset()
        over: list[tuple[float, str]] = []
        under: list[tuple[float, str]] = []
        for key, spot in self.plan.spots.items():
            if spot.lane.row.state in ("needs", "asks"):
                y = spot.at.y() + down
                if y < port.top() + 4:
                    over.append((-y, key))
                elif y > port.bottom() - 6:
                    under.append((y, key))
        self.calls = []
        for beyond, top in ((over, True), (under, False)):
            if beyond:
                key = min(beyond)[1]
                long = 62 + listdraw.wide(self.call_words(key, len(beyond) - 1), listdraw.SECOND_BOLD)
                self.calls.append((key, QRectF(round(port.center().x() - long / 2), port.top() + 8 if top else port.bottom() - 36, round(long), 28)))

    def call_words(self, key: str, more: int) -> str:
        lane = self.lanes[key]
        return f"{self.names[key]} {lane.row.status}" + (f", {more} more" if more else "")

    def draw_calls(self, p: QPainter) -> None:
        self.place_calls()
        for key, box in self.calls:
            lane, up = self.lanes[key], box.top() < self.lanes_port().center().y()
            more = sum(one.lane.row.state in ("needs", "asks") and self.beyond(one) == (-1 if up else 1) for one in self.plan.spots.values()) - 1
            hot = self.over == ("call", key, 0)
            listdraw.plate(p, box, look.HOVER if hot else look.LIFTED, livelanes.LINE[lane.row.state][0])
            seat = listdraw.Seat(key, listrows.Head(lane.name, lane.row.state, lane.row.cli, key, lane.row.lead, True),
                                 QPointF(box.left() + 18, box.center().y()), livelanes.REST_R)
            listdraw.draw_round(p, seat, "")
            listdraw.draw_face(p, seat, lane.tint)
            x = box.left() + 34
            x += listdraw.say(p, x, box.center().y(), self.call_words(key, more), look.TEXT, listdraw.SECOND_BOLD) + 12
            for n in range(4):  # an arrow of squares, that way
                p.fillRect(QRectF(x - 4 + n, box.center().y() + ((n - 2) * 2 if not up else (1 - n) * 2), 8 - 2 * n, 2), QColor(look.TEXT))

    def beyond(self, spot: Spot) -> int:
        """-1: over the edge, 1: under it, 0: in sight."""
        port, y = self.lanes_port(), spot.at.y() + self.room().top - self.verticalOffset()
        return -1 if y < port.top() + 4 else 1 if y > port.bottom() - 6 else 0

    # --- what the pointer is told -------------------------------------------------------------------

    def tell_now(self) -> None:
        self.telling = True
        self.viewport().update(self.box_told())

    def saying(self) -> tuple[livelanes.Told, QPointF, bool] | None:
        """What is told at the pointer, where, and whether it is of a minute."""
        if not self.telling or self.pointer is None or self.over is None or self.over[0] != "lane" or self.was:
            return None
        spot, here = self.plan.spots.get(self.over[1]), self.room()
        if spot is None:
            return None
        lane, x = spot.lane, float(self.pointer.x())
        place = self.seen(spot.box)
        mid = QPointF(x, place.top() + (livelanes.ROW / 2 if not spot.rests else place.height() / 2))
        if spot.rests or not here.left <= x <= here.now or self.pointer.y() > place.top() + livelanes.ROW:
            return livelanes.about(lane, self.names[lane.key]), mid, False
        said = livelanes.told(lane, self.hour.said, self.names, self.times(), x, self.names[lane.key])
        return (said, mid, True) if said is not None else None

    def box_told(self) -> QRect:
        """The room of the card at the pointer, and of its line."""
        said = self.saying()
        if said is None:
            return QRect()
        card = livelanes.told_box(said[0], said[1], QRectF(self.viewport().rect()))
        return card.united(QRectF(said[1].x() - 2, said[1].y() - 12, 4, 24)).toAlignedRect().adjusted(-1, -1, 1, 1)

    def draw_told(self, p: QPainter) -> None:
        said = self.saying()
        if said is not None:
            livelanes.draw_told(p, *said[:2], QRectF(self.viewport().rect()), said[2])

    # --- where things are ---------------------------------------------------------------------------

    def hit(self, at: QPoint) -> tuple[str, str, int] | None:
        spot = QPointF(at)
        for key, box in self.calls:
            if box.contains(spot):
                return "call", key, 0
        here = self.room()
        if at.y() < here.top - 6:
            for span, box in self.pills:
                if box.contains(spot):
                    return "span", span.key, 0
            if self.cross.contains(spot):
                return "cross", "", 0
            return next((("news", key, 0) for key, box in self.told if box.contains(spot)), None)
        within = QPointF(spot.x(), spot.y() - here.top + self.verticalOffset())
        for key, one in self.plan.spots.items():
            if one.box.contains(within):
                if not self.was and key in self.asked:
                    for n, box in enumerate(livelanes.answers(one.lane, one.box, here)):
                        if box.contains(within):
                            return "button", key, n
                return "lane", key, 0
        return None

    def point_again(self) -> None:
        """Something else may have come under the pointer."""
        before, over = self.over, self.hit(self.pointer) if self.pointer is not None else None
        was = self.told_box
        if over != before:
            self.over = over
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor if over is None or over[0] == "lane" else Qt.CursorShape.PointingHandCursor)
            for one in (before, over):
                if one is None:
                    continue
                if one[0] in ("lane", "button"):
                    self.redraw_lane(one[1])
                    self.redraw_letters(one[1])
                elif one[0] == "call":
                    self.viewport().update()
                else:
                    self.redraw(QRect(0, 0, self.viewport().width(), self.room().top))
        if over is None or over[0] != "lane":
            self.telling = False
            self.rests.stop()
        elif not self.telling:
            self.rests.start()
        self.told_box = self.box_told()
        self.viewport().update(was.united(self.told_box) if not was.isEmpty() else self.told_box)

    def mouseMoveEvent(self, event) -> None:
        self.pointer = event.position().toPoint()
        self.point_again()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self.pointer = None
        self.point_again()

    def viewportEvent(self, event) -> bool:
        if event.type() == QEvent.Type.Leave:
            self.pointer = None
            self.point_again()
        if event.type() == QEvent.Type.ToolTip:
            over, words = self.over, ""
            if over is not None and over[0] == "button":
                words = self.asked[over[1]].questions[0].options[over[2]].description
            elif over is not None and over[0] == "cross":
                words = "Put away"
            elif over is not None and over[0] == "news":
                words = next((one.of.words for one in self.missed[0] if one.key == over[1]), "")
            elif over is not None and over[0] == "span":
                words = "− a longer time, + a shorter one, or the wheel with Ctrl"
            if words:
                QToolTip.showText(event.globalPos(), look.tip(words), self.viewport())
            else:
                QToolTip.hideText()
            return True
        return super().viewportEvent(event)

    # --- picking ------------------------------------------------------------------------------------

    def move(self, key: str) -> None:
        """This one picked, and in sight."""
        if key not in self.goal.spots:
            return
        if key != self.pick:
            before, self.pick = self.pick, key
            self.row = self.goal.order.index(key)
            if self.goal.spots[key].r == 0 or (before in self.goal.spots and self.goal.spots[before or ""].rests):
                self.lay_out()  # it had no room among those that rested
            self.redraw_lane(before or "")
            self.redraw_lane(key)
            if self.crowded:
                self.redraw_letters(key)
            self.say_pick()
            self.picked.emit(key)
        self.show_lane(key)

    def show_lane(self, key: str) -> None:
        box, bar = self.goal.spots[key].box, self.verticalScrollBar()
        page = self.viewport().height() - self.room().top
        top = box.top() - (livelanes.HEAD if key == self.goal.order[0] or self.first_of_team(key) else 0)
        if top < bar.value():
            bar.setValue(math.floor(top))
        elif box.bottom() + livelanes.FOOT > bar.value() + page:
            bar.setValue(math.ceil(box.bottom() + livelanes.FOOT - page))

    def first_of_team(self, key: str) -> bool:
        return any(block.lanes and block.lanes[0].key == key for block, _ in self.goal.blocks)

    def show_key(self, key: str) -> bool:
        """Pick this session, or a team's most urgent member; False when none is here."""
        if key.startswith(VM.TEAM_CARD):
            team = key[len(VM.TEAM_CARD):]
            crew = [lane for lane in self.lanes.values() if lane.row.team == team]
            key = min(crew, key=lambda lane: listrows.RANK[lane.row.state]).key if crew else ""
        if key not in self.goal.spots:
            return False
        self.move(key)
        return True

    def step(self, by: int) -> None:
        keys = self.goal.order
        if keys:
            self.move(keys[max(0, min(self.row + by, len(keys) - 1))])

    def say_pick(self) -> None:
        """The picked one, for a screen reader."""
        lane = self.lanes.get(self.pick or "")
        words = ""
        if lane is not None:
            second = lane.row.second
            words = ", ".join(filter(None, (self.names[lane.key], lane.row.status, lane.row.since,
                                            (second.words or second.what) if second is not None else "",
                                            " or ".join(second.options) if second is not None else "")))
        self.setAccessibleDescription(words)
        QAccessible.updateAccessibility(QAccessibleEvent(self, QAccessible.Event.DescriptionChanged))

    def keyPressEvent(self, event) -> None:
        key, plain = event.key(), not event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier & ~Qt.KeyboardModifier.ShiftModifier
        page = max(1, (self.viewport().height() - self.room().top) // livelanes.ROW - 1)
        steps = {Qt.Key.Key_Down: 1, Qt.Key.Key_Up: -1, Qt.Key.Key_PageDown: page, Qt.Key.Key_PageUp: -page,
                 Qt.Key.Key_End: len(self.goal.order), Qt.Key.Key_Home: -len(self.goal.order)}
        if plain and key in steps:
            self.step(steps[key])
        elif plain and key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_Minus):
            self.longer(1 if key == Qt.Key.Key_Minus else -1)
        else:
            event.ignore()  # the window's

    def wheelEvent(self, event) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if turned := event.angleDelta().y():
                self.longer(-1 if turned > 0 else 1)
            event.accept()
            return
        super().wheelEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self.pointer = event.position().toPoint()
        self.point_again()
        over = self.over
        if over is None:
            return
        self.setFocus()
        if over[0] == "button":
            if self.given(over[1]) < 0 and self.clock() >= self.settled:
                self.down, self.down_for = over, self.asked[over[1]]
                self.redraw_lane(over[1])
        elif over[0] in ("lane", "news", "call"):
            self.move(over[1])
        elif over[0] == "span":
            self.set_span(over[1])
        elif over[0] == "cross":
            self.put_away()

    def put_away(self) -> None:
        if self.away is not None:
            self.put = self.away.start
        self.missed = ([], "")
        self.lay_out()
        self.point_again()
        self.away_closed.emit()

    def mouseReleaseEvent(self, event) -> None:
        if self.down is None or event.button() != Qt.MouseButton.LeftButton:
            return
        (_, session, option), self.down = self.down, None
        asked, self.down_for = self.down_for, None
        self.redraw_lane(session)
        if self.hit(event.position().toPoint()) == ("button", session, option) and asked is not None \
                and (now := self.asked.get(session)) is not None and now.token == asked.token:  # not another one by now
            self.answer.emit(asked, option)

    def mouseDoubleClickEvent(self, event) -> None:
        over = self.hit(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and over is not None and over[0] == "lane":
            self.open_requested.emit(over[1])
        else:
            self.mousePressEvent(event)

    def contextMenuEvent(self, event) -> None:
        """A right-click: that one picked, then its menu; the menu key: the picked one's, at its face."""
        if event.reason() == QContextMenuEvent.Reason.Keyboard:
            spot = self.plan.spots.get(self.pick or "")
            if spot is None:
                event.ignore()
                return
            self.menu.emit(self.viewport().mapToGlobal(self.seen(spot.box).topLeft().toPoint() + QPoint(self.room().face, livelanes.ROW)))
            return
        over = self.hit(event.pos())
        if over is None or over[0] not in ("lane", "button", "news"):
            event.ignore()
            return
        self.telling = False
        self.setFocus()
        self.move(over[1])
        self.menu.emit(event.globalPos())

    def answered(self, session: str) -> None:
        """A session has your answer: the tick goes from its button to its face."""
        spot, option = self.plan.spots.get(session), self.given(session)
        if self.motion == "off" or not self.isVisible() or session not in self.spots or spot is None:
            return
        boxes = livelanes.answers(spot.lane, self.seen(spot.box), self.room())
        if 0 <= option < len(boxes):
            self.ticks.append(listmotion.Tick(self.clock(), session, boxes[option].center() - self.spots[session][0].at))
            self.runs.start()

    # --- the room it has ------------------------------------------------------------------------------

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.was = {}
        self.lay_out()

    def scrollContentsBy(self, dx: int, dy: int) -> None:
        self.telling = False
        self.redraw()
        self.keep_still()
        self.point_again()

    def showEvent(self, event) -> None:
        """Opened: the most urgent first, and time is where it is by now."""
        super().showEvent(event)
        self.order, self.was, self.at = [], {}, self.wall()
        self.sorts = self.clock() + OPENS
        if self.snap is not None:
            self.lay_out()
            if self.pick in self.goal.order:
                self.row = self.goal.order.index(self.pick or "")
        self.opened.emit()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.stand_bit()

    # --- what moves -----------------------------------------------------------------------------------

    def place_of(self, session: str) -> QRect | None:
        """Where a session's face is on the screen (Bit stands under it); None out of sight."""
        if not self.isVisible() or session not in self.spots:
            return None
        spot, port = self.plan.spots[session], self.viewport()
        if self.beyond(spot):
            return None
        box = self.seen(spot.box)
        return QRect(port.mapToGlobal(QPoint(round(self.spots[session][0].at.x()) - 40, round(box.top()))), QRectF(0, 0, 80, box.height()).toRect().size())

    def go_on(self) -> None:
        """One picture more of what is on its way."""
        now = self.now = self.clock()
        if self.was:
            if now - self.began >= listmotion.MOVE:
                self.was = {}
            self.plan = self.plan_now()
            self.redraw()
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
        self.due |= busy
        for key in busy & self.spots.keys():
            room += self.round_of(self.spots[key][0]).adjusted(-3, -3, 3, 3)
        self.viewport().update(room)
        landed = [note for note in self.notes if note.flies and now - note.start >= LANDED - FRAME_MS / 1000]
        if any(now - note.start < LANDED + FRAME_MS / 500 for note in landed):
            self.redraw()  # its line stays, from here on
        self.notes = [note for note in self.notes if not note.over(now)]
        if not self.was and not busy:
            self.runs.stop()

    def tick(self, seconds: float) -> None:
        """A beat: the faces in sight that move at this one, Bit, and the time where it went on by a pixel."""
        if self.listing is None or not self.isVisible():
            return
        wall = self.wall()
        step = self.times().step if self.motion == "full" else CALM_STEP
        if not self.at <= wall < self.at + step and not self.was:
            self.at = wall
            self.redraw()
        if self.flash:
            for session in self.flash:
                self.redraw_lane(session)
            self.flash = {sid: until for sid, until in self.flash.items() if until > self.clock()}
        self.now = seconds
        if self.bit_stands and self.bit_seen != self.bit_free():  # it comes to the line, or is lent elsewhere
            self.bit_seen, self.bit_beat = not self.bit_seen, 0
            self.viewport().update(self.bit_box())
        if self.motion == "off":
            return
        self.beat += 1
        if self.bit_stands and self.motion == "full":
            self.bit_beat += 1
            self.viewport().update(self.bit_box())
        if self.was:
            return
        resting = sum(seat.head.state == "idle" for seat, _ in self.moving)
        for at, (seat, _tint) in enumerate(self.moving):
            state = seat.head.state
            if state == "idle" and not poses.in_turn(seat.key, seconds, resting):
                continue
            if (at + self.beat) % poses.beats(state, seat.key, seconds, seat.r) == 0:
                self.due.add(seat.key)
                self.viewport().update(self.round_of(seat))
