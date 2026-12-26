"""Live drawn: the last hour (or 15 minutes, or today) as a lane for each open session, its face at "now", behind it what it
did and when. A bar in its own colour is work, bright while it goes on; a red line waits for your OK, a white one for an
answer, a green one is your turn; nothing is rest. Messages go from lane to lane at their minute, a small heart is you,
writing to it. Here is where everything stands and how it is drawn, given the moment; the widget is livehour."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from PySide6.QtCore import QLineF, QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen

from ..lasthour import (
    ASKS,
    FAILED,
    LIMIT,
    NEEDS,
    OK,
    TURNED_DOWN,
    WAITING,
    WORKING,
    Away,
    Missed,
    Said,
    Stretch,
)
from ..lasthour import Lane as Past
from . import listdraw as D
from . import look, spaceacts, spacepixels
from .listdraw import Seat
from .listrows import Head, Row
from .paint import ASK, clamp, mixed, tinted

ROW, HEAD, GAP, LONE_GAP, FOOT = 25, 25, 8, 4, 4  # a lane, a team's name over its lanes, between two teams, two lone ones
ASKED = 26  # a question's own line under its lane
FACE_R, REST_R, REST_STEP = 9.0, 7.5, 20.0  # the faces; those that rested, side by side
CHIP_H = 24  # a line of lone ones that rested, by name
TOP_WIDE, TOP_SMALL = 78, 114  # what stands over the lanes: the title, Bit's line, the clock
SMALL = 1000  # a narrower view than this has Bit's line under its title
BAR_H, BAR_LEAST = 15, 2  # a bar's height; the shortest one is seen all the same
LETTERS = "Read pla"  # words cut to fewer letters than these say nothing: the bar is left without, the pointer tells
LONG_WAIT = 6 * 60  # seconds: from here on the line itself says how long
WORDS, TIME, NOW, TITLE = (8.6, False, False), (8.2, False, True), (8.6, True, False), (12.0, True, False)
TEAM, NAME, NAME_BOLD = (10.6, True, False), (9.4, False, False), (9.4, True, False)
LINE = {NEEDS: (look.RED, 5), ASKS: (ASK, 5), WAITING: (look.GREEN, 3), LIMIT: (look.AMBER, 3)}  # what is no work is
# a line: its colour, how thick
WAITED = {NEEDS: "for your OK", ASKS: "for your answer", WAITING: "for you", LIMIT: "for its limit to end"}
CALLS = ("needs", "asks", "waiting")  # how a face stands that wants you
NOTHING = Past("")


# --- the time in sight ------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Span:
    """The time in sight: from start to now, and how it is called."""

    key: str
    name: str
    title: str
    rested: str  # said of those that did nothing in it
    seconds: float = 0.0  # 0: from this morning


SPANS = (Span("15", "15 min", "The last 15 minutes", "rested all the while", 900.0),
         Span("hour", "1 hour", "The last hour", "rested all the hour", 3600.0),
         Span("today", "Today", "Today", "rested all day"))


def begins(span: Span, now: float, first: float | None = None) -> float:
    """From when on a span is: today from the hour in which the first thing was done, an hour back at the least."""
    if span.seconds:
        return now - span.seconds
    here = datetime.fromtimestamp(now)
    morning = here.replace(hour=0, minute=0, second=0, microsecond=0)
    if first is not None:
        morning = max(morning, datetime.fromtimestamp(first).replace(minute=0, second=0, microsecond=0))
    return min(morning.timestamp(), now - 3600.0)


def in_span(past: Past, start: float, now: float) -> bool:
    """Whether it did anything in that time."""
    return any((one.end is None or one.end > start) and one.start < now for one in past.stretches)


def turned_long(past: Past, start: float) -> bool:
    """Whether it has been your turn since before that."""
    last = past.stretches[-1] if past.stretches else None
    return last is not None and last.end is None and last.state == WAITING and last.start <= start


def lasted(seconds: float) -> str:
    minutes = int(seconds // 60)
    if minutes < 1:
        return "under a minute"
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60}h {minutes % 60:02d}m"


def short(seconds: float) -> str:
    minutes = int(seconds // 60)
    return f"{minutes}m" if minutes < 60 else f"{minutes // 60}h{minutes % 60:02d}m"


def clock(when: float) -> str:
    return datetime.fromtimestamp(when).strftime("%H:%M")


# --- where everything stands ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Lane:
    """An open session as it is drawn: its row as the List has it, the time behind it, how it is called."""

    row: Row
    past: Past
    name: str
    tint: str

    @property
    def key(self) -> str:
        return self.row.key

    @property
    def high(self) -> int:
        return ROW + (ASKED if self.row.state == "asks" and self.row.second is not None else 0)


@dataclass(frozen=True)
class Block:
    """A team with its lanes, a lone session (no name), or lone ones that did nothing in this time side by side (key: REST,
    or LONG where all that time it was your turn)."""

    key: str
    lanes: tuple[Lane, ...] = ()
    rested: tuple[Lane, ...] = ()
    name: str = ""
    goal: str = ""
    tint: str = look.QUIET


REST, LONG = "rest", "long"
MANY = 4  # so many lone ones whose turn was yours all the time stand side by side, not as so many equal lanes


@dataclass(frozen=True)
class Room:
    """The view's columns: where the names end and the lanes begin, where now is, where the faces stand."""

    wide: int
    left: int
    now: int
    face: int
    top: int

    @property
    def small(self) -> bool:
        return self.wide < SMALL


def room(wide: int, scale: float = 1.0, lined: bool = True, longest: float = 0.0) -> Room:
    """lined: there is a line of what you missed: in a narrow view it has a row of its own. longest: the widest name; there
    its column grows for it, to a fifth of the view."""
    names = max(84.0, min(128.0, 104.0 if wide < SMALL else wide * 0.095)) * scale
    if wide < SMALL:
        names = max(names, min(longest + 20, wide * 0.2))
    right = (330.0 if wide >= SMALL else max(150.0, min(232.0, wide * 0.27))) * scale
    left = min(names + 8, wide * 0.3)
    now = max(left + 40, wide - right)
    return Room(wide, round(left), round(now), round(now) + 18, TOP_SMALL if wide < SMALL and lined else TOP_WIDE)


@dataclass(frozen=True)
class Spot:
    """A session's place, from the top of all lanes: its own lane, or its face among those that rested."""

    lane: Lane
    box: QRectF
    at: QPointF  # its face's middle
    r: float
    rests: bool = False


@dataclass(frozen=True)
class Plan:
    """Every block's box and every session's place; the order the arrows go."""

    blocks: tuple[tuple[Block, QRectF], ...] = ()
    spots: Mapping[str, Spot] = field(default_factory=dict)
    order: tuple[str, ...] = ()
    high: float = 0.0
    more: Mapping[str, int] = field(default_factory=dict)  # how many that rested had no room at their team's name


def plan(blocks: Iterable[Block], here: Room, meant: str = "") -> Plan:
    """meant: the one picked: it is always among the faces shown."""
    y, boxes, spots, order, more = 0.0, [], {}, [], {}
    for block in blocks:
        top = y
        if block.key in (REST, LONG):
            y += HEAD
            x = 12.0
            for lane in block.rested:
                long = 24 + D.wide(lane.name, NAME) + 18
                if x + long > here.wide - 14 and x > 12:
                    x, y = 12.0, y + CHIP_H
                spots[lane.key] = Spot(lane, QRectF(x - 4, y, long - 6, CHIP_H), QPointF(x + 7, y + CHIP_H / 2), REST_R, True)
                order.append(lane.key)
                x += long
            y += CHIP_H + FOOT
        elif block.name:
            fits = max(1, int((here.wide - 30 - here.face) // REST_STEP) + 1)
            shown = list(block.rested)
            if len(shown) > fits:
                fits -= 1  # room for how many more there are
                shown = shown[:fits]
                late = next((one for one in block.rested[fits:] if one.key == meant), None)
                if late is not None and shown:
                    shown[-1] = late
                more[block.key] = len(block.rested) - len(shown)
            for n, lane in enumerate(shown):
                at = QPointF(here.face + 2 + REST_STEP * n, y + 14)
                spots[lane.key] = Spot(lane, QRectF(at.x() - REST_STEP / 2, y + 3, REST_STEP, HEAD - 4), at, REST_R, True)
            hidden = [one for one in block.rested if one.key not in spots]
            for lane in hidden:  # its place is that of the count
                at = QPointF(here.face + 2 + REST_STEP * len(shown), y + 14)
                spots[lane.key] = Spot(lane, QRectF(at.x() - REST_STEP / 2, y + 3, REST_STEP, HEAD - 4), at, 0.0, True)
            order += [lane.key for lane in block.rested]
            y += HEAD
        for lane in block.lanes:
            spots[lane.key] = Spot(lane, QRectF(0, y, here.wide, lane.high), QPointF(here.face, y + ROW / 2), FACE_R)
            order.append(lane.key)
            y += lane.high
        if block.name:
            y += FOOT
        boxes.append((block, QRectF(0, top, here.wide - 4, y - top)))
        y += GAP if block.name or block.key in (REST, LONG) else LONE_GAP
    return Plan(tuple(boxes), spots, tuple(order), y, more)


@dataclass(frozen=True)
class Times:
    """Where a moment stands between the lanes' two ends."""

    start: float
    now: float
    left: float
    right: float

    def at(self, when: float) -> float:
        part = (when - self.start) / max(1.0, self.now - self.start)
        return self.left + (self.right - self.left) * clamp(part)

    def when(self, x: float) -> float:
        return self.start + (self.now - self.start) * clamp((x - self.left) / max(1.0, self.right - self.left))

    @property
    def step(self) -> float:
        """Seconds a pixel."""
        return max(1.0, self.now - self.start) / max(1.0, self.right - self.left)


STEPS = (300, 900, 1800, 3600, 7200, 10800, 14400, 21600)  # seconds between two times on the clock


def marks(times: Times) -> list[float]:
    """The round times over the lanes, as many as have room."""
    apart = max(D.wide("00:00", TIME) * 2.4, 88.0)
    step = next((s for s in STEPS if s / times.step >= apart), STEPS[-1])
    day = datetime.fromtimestamp(times.start).replace(hour=0, minute=0, second=0, microsecond=0)
    n = int((times.start - day.timestamp()) // step) + 1
    out = []
    while (when := (day + timedelta(seconds=n * step)).timestamp()) < times.now:
        out.append(when)
        n += 1
    return out


# --- how it is seen -------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class See:
    """What is picked, pointed at and pressed."""

    picked: str = ""
    hovered: str = ""
    ticked: Collection[str] = ()
    stands: Callable[[str, int], str] = lambda _session, _option: ""  # an answer's button, as in the List
    lit: Callable[[str], float] = lambda _key: 0.0


def ground_of(block: Block) -> QColor:
    return mixed(look.GROUND, block.tint, 0.06) if block.name else QColor(look.GROUND)


def draw_block(p: QPainter, block: Block, box: QRectF, here: Room, span: Span, more: int = 0) -> None:
    """A team's plate with its name, or the line over those that rested."""
    if block.name:
        D.plate(p, box, ground_of(block).name(), mixed(look.LINE, block.tint, 0.16).name())
        long = D.say(p, 12, box.top() + 14, block.name, mixed(block.tint, "#ffffff", 0.18).name(), TEAM, here.now - 24)
        D.say(p, 12 + long + 10, box.top() + 14, block.goal, look.QUIET, D.SECOND, here.now - long - 40)
        many = len(block.rested)
        if not many:
            return
        shown = many - more
        x = here.face + REST_STEP * shown
        if more:
            x += D.say(p, x - 6, box.top() + 14, f"+{more}", look.QUIET, D.SECOND) + 4
        if not here.small:
            words = span.rested if many > 1 else f"{block.rested[0].name} {span.rested}"
            D.say(p, x, box.top() + 14, words, look.QUIET, D.SECOND, here.wide - 14 - x)
    elif block.key in (REST, LONG):
        words = span.rested if block.key == REST else span.rested.replace("rested", "your turn")
        D.say(p, 12, box.top() + 14, words[0].upper() + words[1:], look.QUIET if block.key == REST else look.GREEN, D.SECOND_BOLD)


def under_lane(lane: Lane, see: See, block: str) -> QColor:
    """The colour words with a ground of their own stand on in a lane; block: its team's plate."""
    if see.picked == lane.key:
        return QColor(look.RAISED)
    return mixed(look.HOVER, lane.tint, 0.05) if see.hovered == lane.key else QColor(block)


def draw_ground(p: QPainter, spot: Spot, place: QRectF, see: See) -> None:
    """What is under a lane that is picked or pointed at. place: its box, in the viewport."""
    key, box = spot.lane.key, place if spot.rests else place.adjusted(4, 0, -8, 0)
    if see.picked == key:
        D.plate(p, box, look.RAISED)
        if spot.rests:
            p.fillRect(QRectF(box.left() + 2, box.bottom() - 2, box.width() - 4, 2), QColor(look.ACCENT))
        else:
            p.fillRect(QRectF(box.left(), box.top() + 4, 3, box.height() - 8), QColor(look.ACCENT))
    elif see.hovered == key:
        D.plate(p, box, under_lane(spot.lane, see, look.QUIET).name())


def draw_past(p: QPainter, lane: Lane, mid: float, times: Times) -> None:
    """What it did: whole pixels, no soft edges."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    p.setPen(QColor("#34353d"))
    p.drawPoints([QPoint(x, round(mid)) for x in range(round(times.left), round(times.right), 6)])
    done, began, last = mixed(look.CARD, lane.tint, 0.27), QColor(lane.tint), ()
    for one in lane.past.stretches:  # a day can have hundreds
        if (one.end is not None and one.end <= times.start) or one.start >= times.now:
            continue
        a, b = round(times.at(one.start)), round(times.at(times.now if one.end is None else one.end))
        live, b = one.end is None, max(b, a + BAR_LEAST)
        if last == (last := (a, b, one.state, live, one.start > times.start)):
            continue  # on the very pixels of the one before
        if one.state == WORKING:
            top = round(mid) - BAR_H // 2
            p.fillRect(QRectF(a, top, b - a - (0 if live or b - a <= BAR_LEAST else 1), BAR_H),
                       mixed(look.CARD, lane.tint, 0.50) if live else done)
            if one.start > times.start:  # it began in sight
                p.fillRect(QRectF(a, top, 2, BAR_H), began)
        elif one.state in LINE and (live or one.state != WAITING):  # your turn that is over is no news
            ink, thick = LINE[one.state]
            p.fillRect(QRectF(a, round(mid) - (thick if live else 3) // 2, b - a, thick if live else 3),
                       QColor(ink) if live else mixed(look.CARD, ink, 0.45))
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)


def draw_said(p: QPainter, lane: Lane, mid: float, times: Times, ground: QColor) -> None:
    """The words in its bars, how long it waited, and where you wrote: over the messages."""
    letters = D.wide(LETTERS, WORDS)
    for one in lane.past.stretches:
        end = times.now if one.end is None else one.end
        if end <= times.start or one.start >= times.now:
            continue
        a, b = times.at(one.start), times.at(end)
        room = b - a - 14
        if one.state == WORKING and one.words and room >= 8 and (room >= letters or room >= D.wide(one.words, WORDS)):
            D.say(p, a + 8, mid, one.words, "#f4f4f6" if one.end is None else "#b9bac4", WORDS, room)
    if says_long(lane, times):
        last_one = lane.past.stretches[-1]
        said, b = waits(last_one.start, times.now), times.right
        long = D.wide(said, WORDS)
        p.fillRect(QRectF(round(b - long - 20), round(mid) - 8, round(long + 12), 17), ground)
        D.say(p, b - long - 14, mid, said, LINE[last_one.state][0], WORDS)
    last = -99.0
    for when in lane.past.you:
        x = times.at(when)
        if when > times.start and x > times.left + 3 and x - last > 9:
            draw_heart(p, x, mid - 7)
            last = x


def draw_heart(p: QPainter, x: float, y: float, cell: float = 1.6) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#ffffff"))
    p.drawRects([QRectF(x + (across - 2.5) * cell, y + (down - 2.5) * cell, cell, cell)
                 for down, line in enumerate(spacepixels.HEART) for across, mark in enumerate(line) if mark == "#"])


def draw_letter(p: QPainter, x: float, a: float, b: float, tint: str, quiet: bool = False) -> None:
    """A message from one lane to another: a line of dots from a square on its bar's edge, clear of the words in it, with a
    head where it went. quiet: it crosses the
    lanes of others: its line is dim till the pointer is on one of its two."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    x, ink = round(x), mixed(tint, "#ffffff", 0.35).name()
    down = 1 if b > a else -1
    first, last = int(min(a, b)) + (12 if down > 0 else 9), int(max(a, b)) - (8 if down > 0 else 11)
    top, dots = first, len(range(first, last, 4))
    if dots:  # one line with gaps: Today can have a thousand of them
        pen = QPen(tinted(ink, 60 if quiet else 150), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap)
        pen.setDashPattern([1, 1])
        p.setPen(pen)
        p.drawLine(QLineF(x + 1, top, x + 1, top + 4 * dots - 2))
    p.fillRect(QRectF(x - 1, round(a) + (6 if down > 0 else -10), 4, 4), QColor(ink))
    end = round(b) - 8 * down
    for k in range(3):
        p.fillRect(QRectF(x - 2 + k, end - (3 - k) * 2 * down - (2 if down < 0 else 0), 6 - 2 * k, 2), QColor(ink))
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)


def draw_notch(p: QPainter, x: float, mid: float, tint: str) -> None:
    """A message that has no line, where they are too many: a notch at its lane's foot."""
    p.fillRect(QRectF(round(x), round(mid) + 9, 2, 3), mixed(tint, "#ffffff", 0.35))


def answers(lane: Lane, box: QRectF, here: Room) -> list[QRectF]:
    """A question's buttons on its own line: from under its face, or as far left as they need."""
    second = lane.row.second
    if lane.row.state != "asks" or second is None:
        return []
    longs = [D.wide(option, D.SECOND_BOLD) + 18 for option in second.options]
    x = max(here.left, min(here.face + 19, here.wide - 14 - sum(longs) - 6 * (len(longs) - 1)))
    out = []
    for long in longs:
        out.append(QRectF(round(x), round(box.top() + ROW + 3), round(long), 20))
        x += long + 6
    return out


def says_long(lane: Lane, times: Times) -> bool:
    """Whether its line itself says how long it waits."""
    last = lane.past.stretches[-1] if lane.past.stretches else None
    if last is None or last.end is not None or last.state not in (NEEDS, ASKS) or times.now - last.start <= LONG_WAIT:
        return False
    return D.wide(waits(last.start, times.now), WORDS) + 24 < times.right - times.at(last.start)


def waits(start: float, now: float) -> str:
    return f"waits {short(now - start)} for you"


def draw_now(p: QPainter, lane: Lane, box: QRectF, here: Room, see: See, ground: QColor, times: Times) -> None:
    """Its name, and at the right how it stands now."""
    row, mid = lane.row, box.top() + ROW / 2
    loud = row.state in CALLS
    ink = look.TEXT if loud or see.picked == row.key else D.READ if row.state != "idle" else look.QUIET
    x = 12.0
    if row.key in see.ticked:
        p.fillRect(QRectF(x - 1, mid - 3, 6, 6), QColor(look.ACCENT))
        x += 10
    D.say(p, x, mid, lane.name, ink, NAME_BOLD if loud or row.lead else NAME, here.left - x - 8, name=bool(row.team))
    x, end = here.face + 19.0, here.wide - 14.0
    full = f"{row.share:.0%}" if row.share is not None else ""
    calls = D.wide(row.status, D.STATUS_BOLD) + 24 if row.state in ("needs", "asks") else 0.0
    if full and (row.crowded or not here.small) and x + calls + D.wide(full, D.MONO) <= end:
        long = D.wide(full, D.MONO)
        D.say(p, end - long, mid, full, look.AMBER if row.crowded else look.DIM, D.MONO)
        end -= long + 10
    second = row.second
    if row.state in ("needs", "asks"):
        long = D.wide(row.status, D.STATUS_BOLD) + 16
        D.plate(p, QRectF(round(x), D.under(mid, D.STATUS_BOLD, 20), round(long), 20), D.ALARM if row.state == "needs" else ASK)
        D.say(p, x + 8, mid, row.status, "#ffffff" if row.state == "needs" else "#1a1a1f", D.STATUS_BOLD, long)
        x += long + 9
        if row.since and not says_long(lane, times) and x + D.wide(row.since, D.SECOND) < end:
            x += D.say(p, x, mid, row.since, look.QUIET, D.SECOND) + 9
        if second is not None and row.state == "needs" and end - x > 40:
            D.say(p, x, mid, second.what or second.words, look.QUIET, D.MONO if second.what else D.SECOND, end - x)
    else:
        kind = D.STATUS_BOLD if row.state in ("working", "waiting") else D.STATUS
        lit = see.lit(row.key)
        if lit > 0.02:
            D.plate(p, QRectF(x - 6, D.under(mid, kind, 20), min(end - x, D.wide(row.status, kind)) + 12, 20),
                    mixed(ground.name(), D.HUE[row.state], 0.42 * lit).name())
        x += D.say(p, x, mid, row.status, D.HUE[row.state], kind, end - x) + 9
        if second is not None and second.kind == "said":
            D.say(p, x, mid, f"“{second.words}”", D.SOFT, D.SECOND, end - x)
        elif second is not None:
            D.say(p, x, mid, second.what or second.words, look.QUIET, D.MONO if second.what else D.SECOND, end - x)
    if row.state == "asks" and second is not None:
        buttons, mid = answers(lane, box, here), box.top() + ROW + 13
        edge = min(buttons[0].left() - 12 if buttons else here.wide - 14, here.now - 12 if buttons else here.wide - 14)
        room_ = max(40.0, edge - here.left - 8)
        words = second.words if D.wide(second.words, D.SECOND) <= room_ or not second.short else (
            second.words if room_ >= D.QUESTION_LEAST else second.short)
        long = min(room_, D.wide(words, D.SECOND))
        p.fillRect(QRectF(edge - long - 4, mid - 9, long + 8, 18), ground)
        D.say(p, edge - long, mid, words, "#e2ded6", D.SECOND, room_)
        for n, (option, button) in enumerate(zip(second.options, buttons, strict=True)):
            way = see.stands(row.key, n)
            D.plate(p, button, spaceacts.MAIN_ON if way in ("on", "down") else spaceacts.MAIN,
                    spaceacts.EDGE_ON if way == "down" else spaceacts.MAIN_EDGE)
            D.say(p, button.left() + 9, button.center().y(), option, look.QUIET if way == "off" else look.TEXT, D.SECOND_BOLD)


def seat_of(spot: Spot, down: float) -> Seat:
    """Its face, so far down."""
    row = spot.lane.row
    return Seat(row.key, Head(spot.lane.name, row.state, row.cli, row.key, row.lead, row.opened),
                QPointF(spot.at.x(), spot.at.y() + down), spot.r, mark=row.mark)


def draw_clock(p: QPainter, times: Times, y: float, away: Away | None) -> None:
    """The times over the lanes, and while you were away."""
    for when in marks(times):
        x = round(times.at(when))
        if times.right - x > 44:
            D.say(p, x, y, clock(when), look.QUIET, TIME, middle=True)
    if away is not None and away.end is not None and away.end > times.start:
        a, b = times.at(away.start), times.at(away.end)
        if b - a >= 4:
            p.fillRect(QRectF(round(a), y + 9, round(b - a), 2), QColor("#8d8e99"))
            half = D.wide("you were away", TIME) / 2 + 26
            taken = [times.at(when) for when in marks(times)]
            free = [x for x in range(int(a + half - 20), int(b - half + 20), 6) if all(abs(x - t) > half for t in taken)]
            if free:
                D.say(p, min(free, key=lambda x: abs(x - (a + b) / 2)), y, "you were away", "#a5a6b0", TIME, middle=True)
    D.say(p, times.right, y, "now", look.TEXT, NOW, middle=True)


def draw_lines(p: QPainter, times: Times, top: float, foot: float) -> None:
    """A thin line down from each time, a clearer one from now."""
    for when in marks(times):
        p.fillRect(QRectF(round(times.at(when)), top, 1, foot - top), QColor(255, 255, 255, 14))
    p.fillRect(QRectF(round(times.right), top, 1, foot - top), QColor("#4a4b55"))


# --- over the lanes -------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class News:
    """One thing that was so while you were away: whose, its words, their colour."""

    key: str
    words: str
    ink: str
    of: Missed


def news_of(away: Away, keys: Collection[str], now: float) -> list[News]:
    """What happened while you were away to those that are open, as it was handed out: the most urgent first."""
    out = []
    kinds = [one.what for one in away.missed]
    for one in sorted(away.missed, key=lambda m: (kinds.index(m.what), m.at)):  # of one kind the longest wait first
        if one.session not in keys:
            continue
        if one.what in (NEEDS, ASKS):
            words = f"waits {WAITED[one.what]}" if one.still else f"waited {WAITED[one.what]}"
            if one.still and now - one.at >= 60:
                words += f", {short(now - one.at)}"
        else:
            words = "at its limit" if one.what == LIMIT else "is done"
        out.append(News(one.session, words, LINE.get(one.what, LINE[WAITING])[0] if one.still else look.QUIET, one))
    return out


def went_round(letters: Iterable[Said], away: Away) -> str:
    count = sum(away.start <= letter.at < (away.end or away.start) for letter in letters)
    return f"{count} message{'' if count == 1 else 's'}" if count else ""


def pills(x: float, mid: float) -> list[tuple[Span, QRectF]]:
    """The spans to pick from."""
    out = []
    for span in SPANS:
        long = D.wide(span.name, D.SECOND_BOLD) + 18
        out.append((span, QRectF(round(x), mid - 11, round(long), 22)))
        x += long + 4
    return out


def draw_pills(p: QPainter, places: list[tuple[Span, QRectF]], on: str, over: str) -> None:
    for span, box in places:
        chosen = span.key == on
        D.plate(p, box, look.LIFTED if chosen else look.HOVER if span.key == over else look.CARD,
                look.EDGE_STRONG if chosen else look.LINE)
        D.say(p, box.center().x(), box.center().y(), span.name, look.TEXT if chosen else look.QUIET,
              D.SECOND_BOLD if chosen else D.SECOND, middle=True)


def draw_cross(p: QPainter, at: QPointF, hot: bool) -> None:
    p.setPen(QPen(QColor(look.TEXT if hot else look.QUIET), 1.4))
    p.drawLine(at + QPointF(-4, -4), at + QPointF(4, 4))
    p.drawLine(at + QPointF(-4, 4), at + QPointF(4, -4))


# --- what the pointer is told ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Told:
    """A small card at the pointer: a title in the session's colour, when, and lines (mono or not)."""

    title: str
    when: str
    lines: tuple[tuple[str, bool], ...]
    tint: str


NEAR = 5.0  # pixels: so near a message or a heart it is meant


def told(lane: Lane, letters: Iterable[Said], names: Mapping[str, str], times: Times, x: float, whose: str) -> Told | None:
    """What a session did at the pointer's minute: a message or your own words where it is on one, else the bar there."""
    when, near = times.when(x), times.step * NEAR
    if x >= times.right - 1:
        when = times.now
    mail = [one for one in letters if lane.key in (one.sender, one.receiver) and abs(times.at(one.at) - x) <= NEAR]
    if mail:
        one = min(mail, key=lambda m: abs(m.at - when))
        a, b = names.get(one.sender, "someone"), names.get(one.receiver, "someone")
        return Told(f"{a} to {b}", clock(one.at), ((one.gist, False),) if one.gist else (), lane.tint)
    if any(abs(times.at(w) - x) <= NEAR for w in lane.past.you):
        there = min(lane.past.you, key=lambda w: abs(w - when))
        return Told(whose, clock(there), (("you wrote to it", False),), lane.tint)
    here = next((one for one in reversed(lane.past.stretches)
                 if one.start - near / 3 <= when <= (times.now if one.end is None else one.end) + near / 3), None)
    if here is None:
        return None
    end = times.now if one_goes_on(here) else here.end
    assert end is not None
    span = f"{clock(here.start)} to {'now' if one_goes_on(here) else clock(end)}, {lasted(end - here.start)}"
    if here.state in WAITED:
        waits = "waits" if here.end is None else "waited"
        lines = [(f"{waits} {WAITED[here.state]}" + ("" if here.known else ", maybe for longer"), False)]
        if here.words:
            lines.append((here.words, False))
        return Told(whose, span, tuple(lines), lane.tint)
    acts = [act for act in lane.past.acts if here.start - 1 <= act.at <= min(end, when + near)][-3:]
    lines = []
    for act in reversed(acts):
        how = {OK: "  ✓", FAILED: "  failed", TURNED_DOWN: "  you said no"}.get(act.ended, "")
        lines.append((f"{clock(act.at)}  {act.ran or act.words}{how}", bool(act.ran)))
    if not lines and here.words:
        lines.append((here.words, False))
    if not here.known:
        lines.append(("a long one: it may have waited for your OK", False))
    return Told(whose, span, tuple(lines), lane.tint)


def one_goes_on(stretch: Stretch) -> bool:
    return stretch.end is None


def about(lane: Lane, whose: str) -> Told:
    """Who it is: what its row in the List says in columns."""
    row = lane.row
    second = row.second
    title = "".join(part for part, _ in row.cell("title")[-1:])
    lines = [(title, False)] if title and title.replace("-", " ") != whose.replace("-", " ") else []
    if second is not None and second.what:
        lines.append((second.what, True))
    if second is not None and second.words and second.kind != "asks":
        lines.append((f"“{second.words}”" if second.kind == "said" else second.words, False))
    facts = [row.text("project").strip(), row.text("model").strip().replace("·", " · "),
             f"context {row.share:.0%}" if row.share is not None else "", row.text("exit").strip(),
             f"wrote {age} ago" if (age := row.text("active").strip()) else ""]
    lines.append((" · ".join(filter(None, facts)), False))
    return Told(whose, row.status + (f" · {row.since}" if row.since else ""), tuple(lines), lane.tint)


CARD_WIDE = 460.0


def told_box(said: Told, at: QPointF, port: QRectF, asks: bool = False) -> QRectF:
    """Where the card is: under the pointer, over it where there is no room. asks: its question and its answers are under
    it, so the card goes over it, or under them."""
    long = max(D.wide(said.title, D.STATUS_BOLD) + 14 + D.wide(said.when, TIME),
               *(D.wide(words, D.MONO if mono else D.SECOND) for words, mono in said.lines), 0.0) + 26
    long, tall = min(long, CARD_WIDE, port.width() - 16), 30 + 18 * len(said.lines) + (4 if said.lines else 0)
    x = min(max(port.left() + 8, at.x() - long / 2), port.right() - long - 8)
    under, over = at.y() + 20 + (ROW if asks else 0), at.y() - 18 - tall
    y = under
    if asks and over >= port.top() + 4 or under + tall > port.bottom() - 4:
        y = over
    return QRectF(round(x), round(y), round(long), tall)


def draw_told(p: QPainter, said: Told, at: QPointF, box: QRectF, line: bool) -> None:
    """The card at the pointer, and the minute it is about."""
    if line:
        p.fillRect(QRectF(round(at.x()), round(at.y()) - 11, 1, 22), QColor("#ffffff"))
    D.plate(p, box, look.LIFTED, look.EDGE_STRONG)
    title = D.say(p, box.left() + 12, box.top() + 16, said.title, mixed(said.tint, "#ffffff", 0.25).name(), D.STATUS_BOLD,
                  box.width() - 36 - D.wide(said.when, TIME))
    D.say(p, box.left() + 12 + title + 12, box.top() + 16, said.when, look.QUIET, TIME)
    for n, (words, mono) in enumerate(said.lines):
        D.say(p, box.left() + 12, box.top() + 36 + 18 * n, words, D.READ if n else look.TEXT, D.MONO if mono else D.SECOND,
              box.width() - 24)


def moved(plan_: Plan, was: Mapping[str, float], part: float) -> Plan:
    """The plan on its way from where the lanes stood (their tops), part of the way there."""
    if part >= 1 or not was:
        return plan_

    def off(key: str, top: float) -> float:
        return (was[key] - top) * (1 - part) if key in was else 0.0

    blocks = tuple((block, box.translated(0, off(f"block:{block.key}", box.top()))) for block, box in plan_.blocks)
    spots = {}
    for key, spot in plan_.spots.items():
        down = off(key, spot.box.top())
        spots[key] = replace(spot, box=spot.box.translated(0, down), at=spot.at + QPointF(0, down)) if down else spot
    return replace(plan_, blocks=blocks, spots=spots)
