"""Bit in the window, alive: the terminal's mascot (bitart draws it, bitmoves moves it) as a pet that walks on the
window's floors, and says what there is to say in a bubble at it. It has no panel of its own.

Its floors (Ledge; Sinan's pick, 2026-11-30): each panel in sight in the window, in front of its tabs and not
floating, has one along the top of its content, so Bit stands in the panel's title strip and never over what the
panel shows (a panel's strip may say where the feet go and the room it leaves free: FLOOR_PROPERTY, ROOM_LEFT,
ROOM_RIGHT); and the window's bottom, over the key bar, all across, is always one. A room narrower than Bit's
picture but wide enough for the columns the slim moves draw on (SLIM_FROM to SLIM_TO) is a slim floor: Bit stands
there and does only the slim moves (a call or a cheer, it hops to a floor with room first); narrower still, none.
The floors follow the panels
as they move, resize, close, float or come back (Stage.moved): Bit keeps its place along its floor, and falls to
the next one below when its floor goes.

Its life (Life) is the terminal's (mascot.Mascot), timed the window's way: still between moves, a move now and
then (a stroll, a sit, a stretch; at the laptop while sessions work), a call while a session needs you, and in the
end a doze when nothing happens. A stroll goes along the floor Bit is on, side-on, and now and then hops onto a
neighbouring panel's floor (never in calm). A click: a hop (three quick ones make it dizzy), or awake again.

It is drawn over the panels (Stage) and takes a click only on its own pixels (its mask), so it never blocks the
table, the board or anything else under it. Dragged with the mouse, it goes anywhere in the window; let go, it
falls (gravity) onto the floor below where it was dropped (the window's bottom is always below), and the floor
and how far along it are kept (config.json "bit_on"), so the next window puts it there again.

The sessions' news (the window tells it: needs_you, done): a session needing you, Bit walks (hopping onto the
panel's floor when it stands on another) to its card on the board or its row in the table and calls there,
standing on the floor of the panel holding it, its right side by the card's or row's right end (the card or row
itself stays readable). A session done, it walks to it and cheers; on the board, when the card
moved to another lane, a picture of the card comes up into its hands at the card's old place and Bit carries it to
the new one, puts it down there and cheers. Where the session is not in sight, it calls or cheers where it
stands. While the window is away (minimised or in the tray), Bit peeks over the taskbar's edge by the clock
instead (desktop.peek), told what this Bit is told.

Cheap when nothing happens: a still Bit is one picture, made once (Sprites keeps it). The 20 fps timer runs only
while Bit moves, and is a precise one (Windows' coarse timers round to 15.6 ms, which made motion choppy); a
blink, the next move, a call or a doze is a single-shot timer, and asleep it breathes twice a second. Nothing runs
while the window is out of sight (minimised, hidden or in the tray).

b picks how it lives, as in the terminal (config.json "mascot", one choice for both): lively ("pixels"; the
terminal's "blocks" reads so too), calm (bitmoves.CALM: no hops or spins, fewer moves) or away (no Bit; its line
stays: its words are in the bubble at the window's bottom). View ▸ Reduce motion on top: calm, or off (a still Bit, its pose changing with the news alone; it can
still be dragged)."""

from __future__ import annotations

import dataclasses
import inspect
import math
import random
import time
import weakref
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFontMetrics,
    QHideEvent,
    QHoverEvent,
    QImage,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
    QRegion,
    QShowEvent,
    qRgba,
)
from PySide6.QtWidgets import QApplication, QDockWidget, QWidget

from .. import bitart, bitmoves
from ..config import merge_json, read_json
from ..rowwords import SPINNING
from ..sessions import Exit, Session
from ..viewmodel import state_of
from . import look

if TYPE_CHECKING:
    from .peek import Peek

FPS = 30
FRAME_MS = 1000 // FPS
CELL = (6, 12)  # the window's Bit, 66x48 logical (bitart.size), rendered at 2x HiDPI for crispness
RENDER_SCALE = 2
RENDER_CELL = (CELL[0] * RENDER_SCALE, CELL[1] * RENDER_SCALE)
SPRITE_W, SPRITE_H = bitart.size(CELL)
LAND_FRAMES = 7  # frames of landing squash & rebound after a hop or drop (not in calm / motion off)
OCTANT = CELL[0] / 2  # screen pixels a terminal octant pixel, which bitmoves' speeds go in
BUBBLE_MOST = 320  # pixels a speech bubble is across at most: longer words wrap
BUBBLE_PAD = (10, 6)
BUBBLE_TAIL = 6  # the bubble's point towards Bit
BUBBLE_GAP = 2  # between the point and Bit's picture
BUBBLE_EDGE = 6  # the bubble stays this far in from the window's edges
BLINK_MS = (3500, 8000)
MOVE_MS = (6_000, 16_000)  # a lively move this often, standing about...
WORK_MOVE_MS = (5_000, 14_000)  # ...and at the laptop this often while sessions work
CALL_FOR = 48  # frames of a call (bitmoves' call: the arms up, waved and down again)
CALL_GAP_MS = 8_000  # between two calls while a session needs you
CALL_HELD = 20  # motion off: a call held still at this frame, its arms up
LEAST_ROOM = 10  # octant pixels a stroll goes at least: a place picked nearer, and Bit looks about instead
DOZE_MS = 90_000  # this long without news, nothing at work and nobody waiting: Bit dozes off (the terminal's)
SLEEP_MS = 500  # asleep: a breath this often (bitmoves' sleep SLEEP_STEP frames on)
SLEEP_STEP = 8
BLEND = 6  # frames, at least, a new move takes to come out of the last one's pose (mascot's)...
BLEND_PACE = 6.0  # ...and design pixels a hand goes a frame on its way
JUMP_SPEED = 0.45
DIZZY_CLICKS = 3  # clicks this close together (CLICK_S) make Bit dizzy
CLICK_S = 1.5
TRIP = {"hurry": 2.4, "walk": 1.2, "carry": 1.6}  # octant pixels a frame on a run to a place (calm: walking)
RUN = 10 ** 6  # a run's frames: it ends where it goes, not by count
CATCH = 10  # frames a card's picture takes to come up into Bit's hands...
DROP = 8  # ...and to go down into its card's place
DRAWN = {"catch": "carry", "drop": "carry", "held": "jump", "hop": "jump", "fall": "jump"}  # the window's own
HELD = (40, 22)  # the most a carried card's picture is across and down
SAME = 4.0  # octant pixels: a card's place this near where it was is the same place (no carry)
RISE = 36  # pixels a card's picture comes up from below Bit into its hands, and goes down at the next place
EDGE = 8  # pixels in from a card's or row's right end Bit's right side stands, on its panel's floor
FLOOR_LINES = ("top", "content", "bottom")  # a panel's floor: its top edge, its content's top, its bottom edge
FLOOR = "content"  # Sinan's pick (2026-11-30): in the panel's title strip, its feet on the strip's foot
FLOOR_PROPERTY = "bitFloor"  # a panel's own floor, when it says (a dock property: y in the dock)
ROOM_LEFT, ROOM_RIGHT = "bitLeft", "bitRight"  # the room its title strip leaves Bit (dock properties: x in the dock)
WINDOW_FLOOR = "window"  # the window's bottom, over the key bar, all across: always a floor
HOME = ("dock-sessions", 0.0)  # where Bit is before it was ever dropped: the Sessions panel's floor, at its left end
SLIM_FROM, SLIM_TO = 11, 55  # the columns of its 66 px picture a slim move draws on (measured over every pose)
SLIM = frozenset(("idle", "look", "tap", "coffee", "sit", "walk", "carry", "work", "think", "read", "fix", "spin",
                  "worried", "nod", "sleep"))  # the moves that stay in those columns: the others reach out past them
SLIM_INSTEAD = {"yawn": "nod", "wake": "look", "jump": "look", "dizzy": "worried", "stretch": "idle",
                "whistle": "idle", "wave": "look", "skip": "walk", "hurry": "walk", "idea": "look", "alarm": "look",
                "dance": "spin", "cheer": "spin", "call": "look"}  # what a slim floor does instead of a wide move
HOP_REACH = 24.0  # octant pixels: a floor whose end is this near the end Bit strolls to is one it may hop onto...
HOP_UP_MOST = 32.0  # ...if it is no higher than this above
HOP_CHANCE = 0.5
HOP_ARC = 8.0  # octant pixels a hop rises over the straight way, and more for a climb (HOP_CLIMB of it)
HOP_CLIMB = 0.35
HOP_PACE = 2.5  # octant pixels a frame on a hop, between HOP_FRAMES
HOP_FRAMES = (8, 30)
JET_DIST = 26.0  # octant pixels: a cross-panel hop this far (or climbing up) fires the jetpack (not in calm)
JET_CLIMB = 10.0
JET_ARC = 18.0
JET_PACE = 0.80  # graceful cruise speed (~1.6 to 3.2 s at 30 fps)
JET_FRAMES = (48, 96)
JET_CHANCE = 0.28  # lively idle chance to take a varied jetpack flight across the window
JET_STYLES = ("arc", "swoop", "hover", "loop")
GRAVITY = 0.18  # octant pixels a frame, a frame: a drop falls slow at first and faster on (no faster than FALL_MOST)
FALL_MOST = 4.0
FALL_SLIDE = 1.5  # octant pixels a frame it drifts across while falling, onto its floor's span
AIR = ("held", "hop", "fall")  # off its floor
REST = "rest"  # standing still: the idle pose at its first frame, the same picture until something happens
STILL = (REST, "sleep")
DROWSY = ("yawn", "nod", "sleep")
SLIM_OK = SLIM | {REST, "catch", "drop"}  # what a slim floor lets it do (a carry's catch and drop draw as a carry)
WAYS = ("pixels", "calm", "away")  # b, in turn: lively, calm, away
SAID = {"pixels": "Bit, lively.", "calm": "Bit, calm: fewer moves, no hops.", "away": "Bit is away: b brings it back."}

Spot = tuple[float, float]  # a place for Bit's top left, in octant pixels from its area's top left


def saved_way() -> str:
    """b's choice (config.json "mascot", bitart.way_of): lively ("pixels", the terminal's blocks too), calm or
    away."""
    saved = read_json("config.json")
    way = bitart.way_of(saved.get("mascot") if isinstance(saved, dict) else None)
    return "pixels" if way == "blocks" else way


def next_way(way: str) -> str:
    return WAYS[(WAYS.index(way) + 1) % len(WAYS)] if way in WAYS else WAYS[0]


def save_way(way: str) -> bool:
    return merge_json("config.json", mascot=way)


def saved_place() -> tuple[str, float]:
    """Where Bit was last dropped (config.json "bit_on"): the panel whose floor it fell on (its dock's object
    name) and how far along that floor, 0 to 1; HOME when it was never dropped, or what is saved is not such a
    pair. The 2D place of the windows before floors ("bit_at") is left in the file, unread."""
    saved = read_json("config.json")
    place = saved.get("bit_on") if isinstance(saved, dict) else None
    if (isinstance(place, list) and len(place) == 2 and isinstance(place[0], str) and place[0]
            and isinstance(place[1], (int, float)) and not isinstance(place[1], bool) and 0 <= place[1] <= 1):
        return place[0], float(place[1])
    return HOME


def save_place(name: str, along: float) -> bool:
    return merge_json("config.json", bit_on=[name, round(min(1.0, max(0.0, along)), 4)])


def mood(sessions: Iterable[Session], hidden: Iterable[str] = ()) -> tuple[int, int]:
    """(at work, needing you) among the open sessions in sight, as the terminal's Bit counts them."""
    out_of_sight = set(hidden)
    open_now = [s for s in sessions if s.exit is Exit.RUNNING and s.session_id not in out_of_sight]
    return (sum(s.live_state.lower() in SPINNING for s in open_now),
            sum(state_of(s)[2] == 0 for s in open_now))


def rgb(colour: str) -> bitart.Colour:
    return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)


def clamp(value: float, most: float) -> float:
    return max(0.0, min(value, max(0.0, most)))


def number(value: object) -> int | None:
    """A whole number a panel says (a Qt property), or None for none or anything else."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


@dataclasses.dataclass(frozen=True)
class Ledge:
    """A floor Bit walks: a panel's edge (FLOOR) as Bit's area has it, in octant pixels for Bit's top left;
    standing on it, Bit's top is at y (above the area for a panel right under the top bar), and its top left goes
    from left to right along it (all of Bit over the panel). A slim one is a room narrower than Bit's picture but
    wide enough for the columns the slim moves draw on (SLIM): its left and right are for those, and Bit does
    only the slim moves there."""

    name: str
    y: float
    left: float
    right: float
    slim: bool = False

    def holds(self, x: float) -> float:
        """x, or the end of the floor nearest it."""
        return max(self.left, min(x, self.right))

    def along(self, x: float) -> float:
        """How far along the floor x is, 0 to 1."""
        return (self.holds(x) - self.left) / (self.right - self.left) if self.right > self.left else 0.0

    def at(self, along: float) -> float:
        return self.left + max(0.0, min(1.0, along)) * (self.right - self.left)


class Life:
    """Bit's life, a frame at a time while it moves (advance), still between: the terminal's Mascot without its
    strip. x and y are Bit's top left in the terminal's octant pixels from its area's top left (bitmoves' speeds
    go in them); it faces left or right (direction), side-on whichever way it goes."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.action = REST
        self.left = 0  # frames the move has still to go
        self.beat = 0  # frames into it
        self.frame = 0  # frames lived
        self.x = 0.0
        self.y = 0.0
        self.direction = 1
        self.heading = (1.0, 0.0)  # a stroll's way (a unit step across and down)
        self.distance = 0.0
        self.gait = 0.0
        self.height = 0.0
        self.velocity = 0.0
        self.jumps_left = 0
        self.eyes = "normal"
        self.eyes_left = 0
        self.antenna = 0.0
        self.antenna_speed = 0.0
        self.calm = False
        self.working = 0
        self.waiting = 0
        self.calls = 0
        self.clicks: list[float] = []
        self.posed: bitart.Pose | None = None
        self.blend_from: bitart.Pose | None = None
        self.blend_for: int | None = None
        self.goal: Spot | None = None  # a run to a place: where to...
        self.then = REST  # ...and what Bit does there (arrive)
        self.to: Spot | None = None  # a card's picture caught: where its card is now
        self.carrying = False
        self.planned = False  # a run on its way (Pet.plan): no call where it stands first
        self.pace = "hurry"
        self.ledges: tuple[Ledge, ...] = ()  # the floors it walks (set_ledges)...
        self.on: str | None = None  # ...the one it stands on (none in the air or held)
        self.hop: tuple[Spot, Spot, str] | None = None  # a hop: from, to, onto which floor...
        self.hop_for = 0  # ...in this many frames
        self.jetpack = False  # this hop flies with Bit's twin-nozzle jetpack
        self.jet_style = "arc"  # arc, swoop, hover, or loop
        self.flights = 0  # cycles through JET_STYLES so consecutive flights stay varied
        self.last_flight_from = ""  # avoids ping-ponging right back to the previous panel
        self.ahead: Spot | None = None  # a run's place past a hop onto another floor
        self.fall_to: str | None = None  # the floor a drop falls onto
        self.fall_speed = 0.0
        self.land_bounce = 0  # frames left of landing squash & dust after a drop or hop
        self.drag_swing = 0.0  # smoothed horizontal pendulum swing while dragged
        self.walk_turn = 0.0  # smooth 3/4 walk pivot (-24..+24 deg) so turn-arounds never snap
        self.gaze: tuple[float, float] = (0.0, 0.0)  # whole-window 2D cursor gaze (-1..1, -1..1)

    # --- its floors ------------------------------------------------------------------------------

    def ledge(self) -> Ledge | None:
        """The floor it stands on (none in the air, or it is gone)."""
        return next((ledge for ledge in self.ledges if ledge.name == self.on), None) if self.on is not None else None

    def ledge_at(self, spot: Spot) -> Ledge | None:
        """The floor a place is on: the one at its height whose span holds it."""
        return next((ledge for ledge in self.ledges if abs(ledge.y - spot[1]) < 1e-6
                     and ledge.left - 1e-6 <= spot[0] <= ledge.right + 1e-6), None)

    def under(self, x: float, y: float) -> Ledge | None:
        """The floor Bit falls onto from x, y: the nearest under it whose span is under Bit (half Bit over its
        end will do); none under it, the nearest at all."""
        reach = SPRITE_W / 2 / OCTANT
        below = [ledge for ledge in self.ledges
                 if ledge.left - reach <= x <= ledge.right + reach and ledge.y >= y - 1e-6]
        if below:
            return min(below, key=lambda ledge: ledge.y - y)
        return min(self.ledges, key=lambda ledge: math.dist((ledge.holds(x), ledge.y), (x, y)), default=None)

    def set_ledges(self, ledges: Iterable[Ledge]) -> None:
        """The floors now (the window resized, panels moved, closed, raised): on one still there, Bit stays as far
        along it, at its height; its floor gone, it falls onto the one under it; on none yet, it stands on that
        one at once. Held in the hand, hopping or falling: on as it is (a hop or a fall finds its floor again
        where it ends)."""
        was = self.ledge()
        self.ledges = tuple(ledges)
        if self.action in AIR or not self.ledges:
            return
        now = self.ledge()
        if now is None and self.on is not None:
            self.drop_down()
        elif now is None:
            put = self.under(self.x, self.y)
            if put is not None:
                self.x, self.y, self.on = put.holds(self.x), put.y, put.name
        elif was is not None and now != was:
            self.x, self.y = now.at(was.along(self.x)), now.y
            if self.goal is not None and abs(self.goal[1] - was.y) < 1e-6:
                self.goal = (now.at(was.along(self.goal[0])), now.y)

    def slim(self) -> bool:
        """Whether it stands on a slim floor: it does only the slim moves there."""
        ledge = self.ledge()
        return ledge is not None and ledge.slim

    def put_on(self, name: str, along: float) -> bool:
        """Standing on a floor this far along (where it was dropped last); whether that floor is there."""
        ledge = next((ledge for ledge in self.ledges if ledge.name == name), None)
        if ledge is None:
            return False
        self.x, self.y, self.on = ledge.at(along), ledge.y, ledge.name
        return True

    def neighbour(self, here: Ledge, across: float) -> Ledge | None:
        """A floor going on past this one's end the way Bit goes: its near end within HOP_REACH, no more than
        HOP_UP_MOST above."""
        wide = SPRITE_W / OCTANT  # the floors' spans are for Bit's top left: a panel's right end is that further
        if across > 0:
            near = [(ledge.left - (here.right + wide), ledge) for ledge in self.ledges]
        else:
            near = [((here.left - wide) - ledge.right, ledge) for ledge in self.ledges]
        near = [(gap, ledge) for gap, ledge in near if ledge.name != here.name and -wide <= gap <= HOP_REACH
                and here.y - ledge.y <= HOP_UP_MOST]
        return min(near, key=lambda found: (abs(found[1].y - here.y), found[0]))[1] if near else None

    def hop_to(self, to: Spot, name: str, jetpack: bool | None = None, style: str = "") -> None:
        """A hop (or graceful multi-style jetpack flight across wider gaps/climbs) onto a floor (to: where it
        lands there); a run goes on from where it lands."""
        start = (self.x, self.y)
        dist = math.dist(start, to)
        use_jet = (not self.calm) and (
            jetpack if jetpack is not None else (dist >= JET_DIST or (start[1] - to[1]) >= JET_CLIMB)
        )
        if use_jet:
            chosen = style if style in JET_STYLES else JET_STYLES[self.flights % len(JET_STYLES)]
            self.flights += 1
            extra = 16 if chosen == "hover" else (10 if chosen == "loop" else 0)
            frames = round(dist / JET_PACE) + extra
            count = max(JET_FRAMES[0], min(JET_FRAMES[1], frames))
        else:
            chosen = "arc"
            frames = round(dist / HOP_PACE)
            count = max(HOP_FRAMES[0], min(HOP_FRAMES[1], frames))
        origin = self.on or ""
        self.face(to[0] - self.x)
        self.start("hop", count)
        self.hop, self.hop_for, self.jetpack, self.jet_style, self.on = (start, to, name), self.left, use_jet, chosen, None
        if use_jet and origin:
            self.last_flight_from = origin

    def landed(self) -> None:
        """A hop down where it went: on that floor (gone meanwhile: falling to the one under it); a run past the
        hop goes on."""
        hop, self.hop, self.jetpack = self.hop, None, False
        if hop is None:
            return
        _, (self.x, self.y), name = hop
        self.on = name
        if self.ledge() is None:
            self.drop_down()
            return
        ahead, self.ahead = self.ahead, None
        if ahead is not None:
            self.run_to(ahead, self.then, self.pace)
        elif self.goal is None:
            self.rest()
            if not self.calm:
                self.land_bounce = LAND_FRAMES
                self.antenna_speed += 5 * self.rng.choice((-1, 1))

    def drop_down(self) -> None:
        """Let go in the air (dropped, or its floor gone): it falls onto the floor under it, slow at first, faster
        on; that floor above, it hops up onto it; no floor at all, it stands where it is."""
        target = self.under(self.x, self.y)
        if target is None:
            self.on = None
            self.land()
            return
        if target.y < self.y - 1e-6:
            self.hop_to((target.holds(self.x), target.y), target.name)
            return
        self.start("fall", RUN)
        self.on, self.fall_to, self.fall_speed = None, target.name, 0.0

    def fall_now(self) -> str | None:
        """Motion off: a drop is on its floor at once, standing. The floor it went onto."""
        target = self.under(self.x, self.y)
        if target is not None:
            self.x, self.y, self.on = target.holds(self.x), target.y, target.name
        self.land()
        self.land_bounce = 0
        return self.on

    # --- what it is doing ------------------------------------------------------------------------

    def resting(self) -> bool:
        return self.action == REST

    def drowsy(self) -> bool:
        return self.action in DROWSY

    def blending(self) -> bool:
        return self.blend_from is not None and (self.blend_for is None or self.beat < self.blend_for)

    def moving(self) -> bool:
        """Whether the next frame can differ: a move under way, on its way out of the last one's pose, off the
        ground, a blink, landing bounce, or the antenna still swinging."""
        return (self.action not in STILL or self.blending() or self.height > 0 or self.velocity != 0
                or self.eyes_left > 0 or self.land_bounce > 0
                or abs(self.antenna) > 0.5 or abs(self.antenna_speed) > 0.5)

    def holding(self) -> bool:
        """A card's picture in its hands, coming up into them or going down at its card's place."""
        return self.carrying or self.action in ("catch", "drop")

    def speed(self) -> float:
        if self.goal is not None:
            return TRIP.get(self.action, 0.0)
        if self.action == "walk" and self.working:
            return 0.6
        trait = bitmoves.TRAITS.get(self.action)
        return trait.speed if trait else 0.0

    # --- what starts a move ----------------------------------------------------------------------

    def start(self, action: str, frames: int) -> None:
        if self.calm:
            action = bitmoves.CALM.get(action, action)
        if self.slim() and action not in SLIM_OK and action not in AIR:
            action = SLIM_INSTEAD.get(action, "look")  # no room for it on this floor
        if action not in TRIP and action != "hop":  # a hop on a run's way keeps it on
            self.goal, self.then, self.ahead = None, REST, None  # another move: the run is off...
            if action != "catch":
                self.to = None
        if action not in ("carry", "catch", "drop", "hop"):
            self.carrying = False  # ...and a card's picture it held let go
        if action != "hop":
            self.hop = None
            self.jetpack = False
        self.action, self.left, self.beat = action, frames, 0
        self.land_bounce = 0
        self.gaze = (0.0, 0.0)
        self.blend_from, self.blend_for = self.posed, None

    def rest(self) -> None:
        """Back to standing still, out of the move's pose (on a slim floor, not out of a wide one: it would reach
        out past the room for the frames the blend takes)."""
        wide = self.action not in SLIM_OK
        self.start(REST, 0)
        if wide and self.slim():
            self.blend_from, self.blend_for = None, None

    def look(self, eyes: str, frames: int) -> None:
        self.eyes, self.eyes_left = eyes, frames

    def blink(self) -> None:
        self.look("blink", 3)

    def face(self, across: float) -> None:
        """Facing the way it goes across (left or right; straight up or down, as it was)."""
        if abs(across) > 1e-3:
            self.direction = 1 if across > 0 else -1

    def set_mood(self, working: int, waiting: int) -> bool:
        """working: sessions at work; waiting: sessions that need you. A first one waiting: a call at once (not
        while held in the hand); none any more: the call ends, and a run to call is off (Bit stands, and wanders
        on from there). Whether anything changed (news: it wakes Bit)."""
        news = (working, waiting) != (self.working, self.waiting)
        first = waiting and not self.waiting
        self.working, self.waiting = working, waiting
        if first and not self.planned and self.action != "held":  # planned: it calls where it walks to
            self.call()
        elif not waiting and (self.action == "call" or self.then == "call"):
            self.rest()
        return news

    def go_wide(self, then: str) -> bool:
        """On a slim floor, a wide move (a call, a cheer) has no room: off to the nearest floor with room for it,
        a hop from where it stands, and there it does it. Whether it set off."""
        if not self.slim():
            return False
        wide = [ledge for ledge in self.ledges if not ledge.slim]
        if not wide:
            return False
        here = (self.x, self.y)
        self.run_to(min(((ledge.holds(self.x), ledge.y) for ledge in wide), key=lambda spot: math.dist(spot, here)),
                    then)
        return True

    def call(self) -> None:
        """A call: its arms up, waved (pointing, bouncing: each call another way) and down, eyes wide."""
        if self.go_wide("call"):
            return
        self.start("call", CALL_FOR)
        self.look("alarm", CALL_FOR)

    def floor_for(self, wide: float, high: float) -> Ledge | None:
        """The floor it stands on, the area's bottom (the whole of it) standing in while it was told of none."""
        if not self.ledges:
            self.set_ledges((Ledge("", max(0.0, high), 0.0, max(0.0, wide)),))
        return self.ledge()

    def next_move(self, wide: float, high: float = 0.0) -> None:
        """A move now and then: the terminal's choices (fewer while calm), at the laptop while sessions work. A
        stroll heads for a place picked along the floor it stands on (wide by high octant pixels: its area, whose
        bottom is its floor while it knows of no other); one picked too near, and Bit looks about instead."""
        if self.calm:
            choices = bitmoves.CALM_WORK_CHOICES if self.working else bitmoves.CALM_IDLE_CHOICES
        else:
            choices = bitmoves.WORK_CHOICES if self.working else bitmoves.IDLE_CHOICES
        here = self.floor_for(wide, high)
        # Occasional joyful jetpack patrol flight to a varied floor/spot (weighted by roomy width, avoiding corners)
        if not self.calm and HOP_CHANCE > 0 and here is not None and here.name and not self.slim():
            others = [ledge for ledge in self.ledges if ledge.name != here.name and not ledge.slim]
            same_wide = bool(others) and (here.right - here.left >= 55.0)
            if others and self.rng.random() < JET_CHANCE:
                candidates: list[tuple[Ledge, float]] = []
                for ledge in others:
                    weight = max(12.0, ledge.right - ledge.left)
                    if ledge.name == self.last_flight_from and len(others) > 1:
                        weight *= 0.25  # strongly prefer exploring a fresh panel rather than ping-ponging
                    candidates.append((ledge, weight))
                if same_wide:
                    candidates.append((here, (here.right - here.left) * 0.45))
                total_w = sum(w for _, w in candidates)
                pick_w = self.rng.uniform(0.0, total_w)
                dest = candidates[-1][0]
                acc = 0.0
                for ledge, w in candidates:
                    acc += w
                    if pick_w <= acc:
                        dest = ledge
                        break
                if dest.name == here.name:
                    # Fly to the opposite side of the same roomy floor!
                    on_left = here.along(self.x) < 0.5
                    target_x = dest.at(self.rng.uniform(0.65, 0.90) if on_left else self.rng.uniform(0.10, 0.35))
                else:
                    target_x = dest.at(self.rng.uniform(0.15, 0.85))
                if math.dist((self.x, self.y), (target_x, dest.y)) >= 20.0:
                    self.hop_to((target_x, dest.y), dest.name, jetpack=True)
                    return
        action = self.rng.choice(choices)
        way = (self.rng.uniform(here.left, here.right) - self.x) if here is not None else 0.0
        if bitmoves.TRAITS[action].speed and abs(way) < LEAST_ROOM:
            action = "look"  # no room to stroll
        self.start(action, self.rng.randint(*bitmoves.TRAITS[action].frames))
        if self.speed():
            self.heading = (1.0 if way > 0 else -1.0, 0.0)
            self.face(way)
        if self.action == "look":
            self.look(self.rng.choice(("left", "right")), 20)
        elif self.action == "wave":
            self.look("happy", 36)
        elif self.action == "jump":
            self.jumps_left = 1

    def run_to(self, goal: Spot, then: str, pace: str = "hurry") -> None:
        """Off to goal at a run's pace (calm: walking), with the card's picture if it holds one; there, what then
        says (arrive). A goal on another floor: along this one to where that one is nearest, a hop onto it, and on
        along it."""
        if self.drowsy():
            self.eyes, self.eyes_left = "normal", 0
        here, there = self.ledge(), self.ledge_at(goal)
        ahead = None
        if here is not None and there is not None and here.name != there.name:
            if here.slim:  # no room to run along a slim floor: a hop from where it stands
                self.goal, self.then, self.ahead, self.pace = None, then, goal, pace
                self.hop_to((there.holds(self.x), there.y), there.name)
                return
            ahead, goal = goal, (here.holds(goal[0]), here.y)
        if math.dist(goal, (self.x, self.y)) < 0.5:
            self.then, self.ahead, self.pace = then, ahead, pace
            self.arrive()
            return
        self.face(goal[0] - self.x)
        self.start("carry" if self.carrying else pace, RUN)
        self.goal, self.then, self.ahead, self.pace = goal, then, ahead, pace

    def arrive(self) -> None:
        """Where a run went: a call (a session needs you), a card's picture caught, put down at its card, a
        cheer; or standing. On its way to another floor: the hop onto it."""
        there = self.ledge_at(self.ahead) if self.ahead is not None else None
        if there is not None:
            self.goal = None
            self.hop_to((there.holds(self.x), there.y), there.name)
            return
        then, self.goal, self.then, self.ahead = self.then, None, REST, None
        if then == "call":
            self.call()
        elif then == "catch":
            self.start("catch", CATCH)
            self.look("happy", CATCH)
        elif then == "drop":
            self.start("drop", DROP)
            self.carrying = True
        elif then == "cheer":
            self.cheer()
        else:
            self.rest()

    def cheer(self) -> None:
        """A session done: a cheer (two hops), a dance or a spin, as the terminal's Bit (calm: a wave)."""
        if self.go_wide("cheer"):
            return
        if self.drowsy():
            self.eyes, self.eyes_left = "normal", 0
        how = self.rng.choice(bitmoves.CHEERS)
        frames = bitmoves.TRAITS[how].frames[0]
        self.start(how, frames)
        self.jumps_left = 2 if self.action == "cheer" else 0
        self.look("happy", frames)

    def fetch(self, at: Spot, to: Spot) -> None:
        """A card gone to another lane: off to it (at), its picture into Bit's hands, carried to where the card is
        now (to)."""
        self.run_to(at, "catch")
        self.to = to

    def lift(self) -> None:
        """Picked up with the mouse: held, legs tucked, whatever it was doing let go."""
        self.start("held", RUN)
        self.on = None
        self.height = self.velocity = 0.0
        self.jumps_left = 0
        self.drag_swing = 0.0
        self.look("happy", 0)

    def pull(self, dx: float) -> None:
        """Horizontal drag motion in octant pixels: feeds the pendulum dangle while held."""
        if self.action == "held" and not self.calm:
            target = max(-18.0, min(18.0, -dx * 2.4))
            self.drag_swing = self.drag_swing * 0.55 + target * 0.45

    def land(self) -> None:
        """Down on its floor: standing, landing squash & antenna wobble, eyes open."""
        self.rest()
        self.eyes, self.eyes_left = "normal", 0
        self.drag_swing = 0.0
        self.land_bounce = 0 if self.calm else LAND_FRAMES
        self.antenna_speed += 6 * self.rng.choice((-1, 1))

    def doze(self) -> None:
        self.start("yawn", bitmoves.TRAITS["yawn"].frames[0])

    def rouse(self) -> None:
        """Woken from a doze: a start, and up."""
        self.start("wake", bitmoves.TRAITS["wake"].frames[0])
        self.jumps_left = 1
        self.look("alarm", 8)

    def click(self, now: float) -> None:
        """Clicked: awake if drowsy, else a hop, or dizzy after a few quick clicks."""
        if self.drowsy():
            self.rouse()
            return
        self.clicks = [t for t in self.clicks if now - t < CLICK_S] + [now]
        if len(self.clicks) >= DIZZY_CLICKS:
            self.clicks = []
            self.start("dizzy", 40)
            return
        self.start("jump", 20)
        self.jumps_left = 1
        self.look("happy", 20)

    # --- a frame ---------------------------------------------------------------------------------

    def ended(self) -> None:
        """A move done: a yawn nods off, a nod falls asleep; anything else stands still again."""
        if self.action == "yawn":
            self.start("nod", bitmoves.TRAITS["nod"].frames[0])
        elif self.action == "nod":
            self.start("sleep", 0)
            self.eyes, self.eyes_left = "sleep", 0
        elif self.action == "catch":
            to, self.to = self.to, None
            self.carrying = True
            self.run_to((self.x, self.y) if to is None else to, "drop")
        elif self.action == "drop":
            self.cheer()  # the picture let go at its card
        elif self.action == "hop":
            self.landed()
        else:
            if self.action == "call":
                self.calls += 1  # the next call goes another way (bitmoves.CALLS)
            self.rest()

    def advance(self, wide: float, high: float = 0.0) -> None:
        """One frame in an area of wide by high octant pixels (for Bit's top left), on its floor (the area's bottom
        while it knows of none): a run goes along it to its place, a stroll its way, turning back at its ends or
        hopping onto a floor going on past one; a hop arcs, a drop falls onto its floor."""
        self.frame += 1
        self.beat += 1
        if self.land_bounce:
            self.land_bounce -= 1
        here = self.floor_for(wide, high) if self.action not in AIR else None
        if self.action not in STILL:
            self.left -= 1
            if self.left <= 0:
                self.ended()
        speed = self.speed()
        if self.action == "hop" and self.hop is not None:
            (x0, y0), (x1, y1), _ = self.hop
            raw = min(1.0, self.beat / max(1, self.hop_for))
            if self.jetpack:
                # 0..0.14: ignition on pad; 0.14..0.90: styled flight curve; 0.90..1.0: soft retro touchdown
                if raw < 0.14:
                    u = 0.0
                else:
                    u = min(1.0, (raw - 0.14) / 0.86)
                if self.jet_style == "hover":
                    # Smoothly fly halfway (0..0.38), pause & hover (0.38..0.62), then zoom to target (0.62..1.0)
                    if u < 0.38:
                        prog = 0.5 * bitmoves.ease(u / 0.38)
                    elif u < 0.62:
                        prog = 0.5
                    else:
                        prog = 0.5 + 0.5 * bitmoves.ease((u - 0.62) / 0.38)
                    hover_bob = math.sin((u - 0.38) * 18.0) * 1.4 if 0.38 <= u <= 0.62 else 0.0
                    rise = JET_ARC + max(0.0, y0 - y1) * HOP_CLIMB
                    self.x = x0 + (x1 - x0) * prog
                    self.y = y0 + (y1 - y0) * prog - math.sin(math.pi * u) * rise + hover_bob
                elif self.jet_style == "swoop":
                    prog = bitmoves.ease(u)
                    rise = JET_ARC * 0.85 + max(0.0, y0 - y1) * HOP_CLIMB
                    wave = math.sin(2 * math.pi * u) * 5.5 * math.sin(math.pi * u)
                    self.x = x0 + (x1 - x0) * prog
                    self.y = y0 + (y1 - y0) * prog - math.sin(math.pi * u) * rise - wave
                else:  # "arc" or "loop"
                    prog = bitmoves.ease(u)
                    rise = (JET_ARC * 1.15 if self.jet_style == "loop" else JET_ARC) + max(0.0, y0 - y1) * HOP_CLIMB
                    self.x = x0 + (x1 - x0) * prog
                    self.y = y0 + (y1 - y0) * prog - math.sin(math.pi * u) * rise
            else:
                rise = HOP_ARC * (0.5 if self.calm else 1.0) + max(0.0, y0 - y1) * HOP_CLIMB
                self.x = x0 + (x1 - x0) * raw
                self.y = y0 + (y1 - y0) * raw - 4 * rise * raw * (1 - raw)
        elif self.action == "fall":
            self.fall()
        elif speed and self.goal is not None:
            if here is not None:
                self.goal = (here.holds(self.goal[0]), here.y)  # along its floor
            across, down = self.goal[0] - self.x, self.goal[1] - self.y
            length = math.hypot(across, down)
            step = min(speed, length)
            if length:
                self.x += across / length * step
                self.y += down / length * step
            self.face(across)
            self.distance += step
            self.gait += step / bitmoves.stride_length(speed)
        elif speed and here is not None:
            across = self.heading[0] if self.heading[0] else float(self.direction)
            self.x += speed * across
            self.distance += speed
            self.gait += speed / bitmoves.stride_length(speed)
            if (self.x <= here.left and across < 0) or (self.x >= here.right and across > 0):
                self.x = here.holds(self.x)
                onto = None if self.calm else self.neighbour(here, across)
                if onto is not None and self.rng.random() < HOP_CHANCE:
                    self.hop_to((onto.holds(onto.left + 4 if across > 0 else onto.right - 4), onto.y),
                                onto.name, jetpack=False)
                else:
                    across = -across
            self.heading = (across, 0.0)
            self.face(across)
        here = self.ledge() if self.action not in AIR else None
        if here is not None:
            self.x, self.y = here.holds(self.x), here.y
        elif self.action == "held":
            self.x, self.y = clamp(self.x, wide), clamp(self.y, high)
        if self.goal is not None and math.dist(self.goal, (self.x, self.y)) < 1e-6:
            self.arrive()
        if self.calm:
            self.jumps_left = 0
        if self.jumps_left and self.height == 0 and self.velocity == 0:
            self.velocity = JUMP_SPEED
            self.jumps_left -= 1
            self.antenna_speed -= 3  # it lags behind as Bit takes off...
        if self.velocity or self.height:
            self.height += self.velocity
            self.velocity -= 0.1
            if self.height <= 0:
                self.height, self.velocity = 0.0, 0.0
                self.antenna_speed += 6 * self.rng.choice((-1, 1))  # ...and wobbles on landing
        lean = -self.direction * min(12.0, speed * 18)  # the antenna on a spring: it trails, and settles
        self.antenna_speed += (lean - self.antenna) * 0.25 - self.antenna_speed * 0.3
        self.antenna = max(-30.0, min(30.0, self.antenna + self.antenna_speed))
        if abs(self.antenna) <= 0.5 and abs(self.antenna_speed) <= 0.5 and not speed:
            self.antenna = self.antenna_speed = 0.0  # settled: the still picture again
        if self.eyes_left:
            self.eyes_left -= 1
            if not self.eyes_left:
                self.eyes = "normal"
        if self.action == "held":
            self.drag_swing *= 0.84
            if abs(self.drag_swing) < 0.2:
                self.drag_swing = 0.0
        target_turn = (
            self.direction * (18.0 if self.action == "carry" else 24.0)
            if self.action in ("walk", "hurry", "skip", "carry") and not self.calm else 0.0
        )
        if abs(target_turn - self.walk_turn) <= 6.0:
            self.walk_turn = target_turn
        else:
            self.walk_turn += 6.0 if target_turn > self.walk_turn else -6.0

    def fall(self) -> None:
        """A frame of a drop: down faster each frame (no faster than FALL_MOST), drifting across onto its floor's
        span; there, standing on it. Its floor gone meanwhile: the one under it now."""
        target = next((ledge for ledge in self.ledges if ledge.name == self.fall_to), None)
        if target is None:
            target = self.under(self.x, self.y)
            if target is None:
                self.land()
                return
            self.fall_to = target.name
        self.fall_speed = min(FALL_MOST, self.fall_speed + GRAVITY)
        across = target.holds(self.x) - self.x
        self.x += max(-FALL_SLIDE, min(FALL_SLIDE, across))
        self.y += self.fall_speed
        if self.y >= target.y:
            self.x, self.y, self.on = target.holds(self.x), target.y, target.name
            self.fall_to, self.fall_speed = None, 0.0
            self.land()

    def jetpack_state(self) -> tuple[float, int, int] | None:
        """(thrust, flame_phase_bucket, direction) while flying with the jetpack, else None."""
        if self.action != "hop" or not self.jetpack:
            return None
        done = min(1.0, self.beat / max(1, self.hop_for))
        thrust = 0.7 if done < 0.14 else (1.1 if done < 0.80 else 0.9)
        return (thrust, self.beat % 4, self.direction)

    def picture(self, accent: bitart.Colour) -> bitart.Frame:
        """Bit this frame: the action's pose with what the life knows, out of the last move's pose."""
        red = bool(self.waiting)
        still = self.resting()
        height = 0.4 if self.action in AIR else self.height  # held up, hopping, falling: legs tucked
        context = bitmoves.Context(
            beat=0 if still else self.beat, frame=0 if still else self.frame, direction=self.direction,
            distance=self.distance, gait=self.gait, height=height,
            eyes="normal" if self.eyes == "down" and self.action != "work" else self.eyes, antenna=self.antenna,
            beacon=(1.0 if self.frame % 10 < 5 or still else 0.15) if red else 0.6, beacon_red=red,
            working=bool(self.working),
            call="wave" if self.calm else bitmoves.CALLS[self.calls % len(bitmoves.CALLS)])
        made = bitmoves.frame("idle" if still else DRAWN.get(self.action, self.action), context)
        pose, effects = bitart.themed(made.pose, accent), list(made.effects)
        if self.action == "held" and not self.calm:
            swing = self.drag_swing
            kick = math.sin(self.beat * 0.55)
            moving_fast = abs(swing) > 3.5
            pose = bitmoves.steady(dataclasses.replace(
                pose,
                lift=4.0,
                squash=1.07,
                lean=swing * 0.72,
                tilt=swing * 0.6,
                turn=swing * 0.75,
                tucked=not moving_fast,
                left_foot=2.5 + kick * 2.4 if moving_fast else 0.0,
                right_foot=2.5 - kick * 2.4 if moving_fast else 0.0,
                left=bitart.Arm("raise", -16 + kick * 10 + swing * 0.45),
                right=bitart.Arm("raise", 16 + kick * 10 + swing * 0.45),
                eyes="surprised" if moving_fast else "wide",
                look=(max(-3.0, min(3.0, -swing * 0.18)), 1.5),
                antenna=max(-28.0, min(28.0, swing * 1.25 + self.antenna)),
                beacon=0.9,
            ))
        elif still and self.land_bounce > 0:
            step = LAND_FRAMES - self.land_bounce
            t = step / max(1, LAND_FRAMES - 1)
            sq = 0.84 + 0.20 * bitmoves.ease(t / 0.55) if t < 0.55 else 1.04 - 0.04 * bitmoves.ease((t - 0.55) / 0.45)
            dip = 2.2 * max(0.0, 1.0 - t * 2.2)
            pose = bitmoves.steady(dataclasses.replace(pose, squash=sq, head_y=dip))
            if step < 3 and not self.slim():
                spread = 11.0 + step * 2.5
                effects.extend((
                    bitart.Effect("dust", 55 - spread, 76, size=0.85 - step * 0.2, alpha=0.85 - step * 0.25),
                    bitart.Effect("dust", 55 + spread, 76, size=0.85 - step * 0.2, alpha=0.85 - step * 0.25),
                ))
        elif self.action == "hop" and self.jetpack and not self.calm:
            raw = min(1.0, self.beat / max(1, self.hop_for))
            u = 0.0 if raw < 0.14 else min(1.0, (raw - 0.14) / 0.86)
            direc = self.direction
            bob = math.sin((self.beat % 8) * (math.pi / 4.0))
            if raw < 0.14:
                pose = bitmoves.steady(dataclasses.replace(
                    pose,
                    lift=1.5,
                    squash=0.86,
                    head_y=1.8,
                    turn=direc * 14.0,
                    lean=direc * 6.0,
                    tucked=False,
                    left=bitart.Arm("hang", 26),
                    right=bitart.Arm("hang", 26),
                    eyes="focused",
                    look=(direc * 2.0, -1.5),
                    antenna=-direc * 10.0,
                    beacon=1.0,
                    chest=1.0,
                ))
                effects.extend((
                    bitart.Effect("dust", 43, 76, 0.8, 0.8),
                    bitart.Effect("dust", 67, 76, 0.8, 0.8),
                ))
            elif self.jet_style == "hover" and 0.36 <= u <= 0.64:
                # Mid-air scout hover: gentle bob, curious glance left & right!
                glance = round(math.sin((u - 0.36) / 0.28 * 2 * math.pi) * 4) / 4
                pose = bitmoves.steady(dataclasses.replace(
                    pose,
                    lift=9.5 + bob * 1.3,
                    squash=1.02,
                    turn=glance * 20.0,
                    lean=glance * 4.0,
                    tilt=glance * 5.0,
                    tucked=True,
                    left=bitart.Arm("hang", 24 + bob * 6),
                    right=bitart.Arm("hang", 24 - bob * 6),
                    eyes="open",
                    look=(glance * 3.0, 1.0),
                    antenna=glance * 10.0,
                    beacon=0.95,
                    chest=0.9,
                ))
            elif self.jet_style == "loop" and 0.32 <= u <= 0.68:
                # Joyful 360-degree mid-air spin with star eyes!
                spin_t = (u - 0.32) / 0.36
                spin_deg = round(360.0 * bitmoves.ease(spin_t) / 20.0) * 20.0
                pose = bitmoves.steady(dataclasses.replace(
                    pose,
                    lift=10.5,
                    squash=1.05,
                    turn=(direc * 28.0 + direc * spin_deg) % 360.0,
                    lean=direc * 10.0,
                    tucked=True,
                    left=bitart.Arm("hang", 54),
                    right=bitart.Arm("hang", 54),
                    eyes="star",
                    antenna=-direc * 16.0,
                    beacon=1.0,
                    chest=1.0,
                ))
                if self.beat % 4 < 2:
                    effects.append(bitart.Effect("spark", 55 - direc * 22, 26, size=0.9))
            elif raw < 0.86:
                wave_pitch = round(math.cos(2 * math.pi * u) * 2) * 2.5 if self.jet_style == "swoop" else 0.0
                pose = bitmoves.steady(dataclasses.replace(
                    pose,
                    lift=10.0 + bob * 1.2,
                    squash=1.05,
                    turn=direc * 28.0,
                    lean=direc * (18.0 + wave_pitch),
                    tilt=-direc * 6.0,
                    tucked=False,
                    left_foot=3.2 + bob * 0.8,
                    right_foot=1.8 - bob * 0.8,
                    left=bitart.Arm("hang", 32 - direc * 8),
                    right=bitart.Arm("hang", 32 + direc * 8),
                    eyes="star" if (self.beat // 8) % 3 == 0 else "happy",
                    look=(direc * 3.0, -0.5),
                    antenna=-direc * (22.0 + bob * 3.0),
                    beacon=1.0,
                    chest=0.95,
                ))
            else:
                pose = bitmoves.steady(dataclasses.replace(
                    pose,
                    lift=5.5,
                    squash=1.03,
                    turn=direc * 12.0,
                    lean=-direc * 10.0,
                    tilt=direc * 4.0,
                    tucked=False,
                    left_foot=1.5,
                    right_foot=0.5,
                    left=bitart.Arm("hang", 36),
                    right=bitart.Arm("hang", 36),
                    eyes="wide",
                    look=(direc * 1.5, 2.0),
                    antenna=direc * 14.0,
                    beacon=1.0,
                    chest=1.0,
                ))
        elif self.action in ("walk", "hurry", "skip", "carry") and not self.calm and abs(self.walk_turn) >= 3.0:
            s = math.sin(2 * math.pi * bitmoves.stride(context))
            bob = abs(s)
            lean_extra = self.direction * (2.5 if self.action == "walk" else 0.0)
            pose = bitmoves.steady(dataclasses.replace(
                pose,
                turn=self.walk_turn,
                lean=pose.lean + lean_extra,
                squash=pose.squash + (bob - 0.5) * 0.04,
                head_y=pose.head_y - bob * 0.3,
            ))
        elif ((still or self.action in ("idle", "sit"))
              and (abs(self.gaze[0]) > 0.05 or abs(self.gaze[1]) > 0.05)
              and not self.calm and self.eyes == "normal"):
            gx = max(-1.0, min(1.0, self.gaze[0]))
            gy = max(-1.0, min(1.0, self.gaze[1]))
            pose = bitmoves.steady(dataclasses.replace(
                pose,
                tilt=gx * 5.0,
                turn=gx * 16.0,
                look=(gx * 3.5, gy * 2.5),
                head_y=-0.5 if gy < -0.2 else (0.5 if gy > 0.35 else 0.0),
                antenna=pose.antenna + gx * 4.5,
                beacon=0.85,
            ))
        if self.holding():
            pose = dataclasses.replace(pose, prop=None)  # the card's picture in its hands, not the box
        if self.blend_from is not None:
            if self.blend_for is None:
                way = bitart.travel(self.blend_from, pose)
                self.blend_for = max(BLEND, min(BLEND * 3, round(way / BLEND_PACE)))
            if self.beat < self.blend_for:
                pose = bitmoves.steady(bitart.between(self.blend_from, pose, bitmoves.ease((self.beat + 1)
                                                                                          / (self.blend_for + 1))))
            else:
                self.blend_from = None
        self.posed = pose
        return bitart.Frame(pose, effects)


def effects_key(frame: bitart.Frame) -> tuple:
    return tuple((e.kind, round(e.x * 2) / 2, round(e.y * 2) / 2, e.size, round(e.alpha, 1), e.colour)
                 for e in frame.effects)


class Sprites:
    """Bit's pictures, each made once: a still Bit, a blink and the poses a move comes round to are drawn again
    from here (bitmoves.steady makes poses repeat). Base figures (with rim, glows and hit-mask) are kept apart
    from jetpack flame overlays so flame phases reuse the base render with zero extra SDF or mask work."""

    def __init__(self, most: int = 900) -> None:
        self.most = most
        self.kept: dict[tuple, QPixmap] = {}
        self.masks: dict[tuple, QRegion] = {}
        self.bases: dict[tuple, tuple[QImage, QRegion]] = {}

    def get(self, frame: bitart.Frame, jetpack: tuple[float, int, int] | None = None) -> tuple[tuple, QPixmap]:
        ekey = effects_key(frame)
        key = (frame.pose, ekey, jetpack)
        pixmap = self.kept.get(key)
        if pixmap is not None:
            return key, pixmap
        hide_shadow = jetpack is not None and frame.pose.lift >= 5.0
        bkey = (frame.pose, ekey, hide_shadow)
        base = self.bases.get(bkey)
        if base is None:
            if len(self.bases) >= self.most:
                del self.bases[next(iter(self.bases))]
            base = self.bases[bkey] = _base_sprite(frame, hide_shadow)
        base_image, base_mask = base
        if jetpack is not None:
            image = base_image.copy()
            _paint_jetpack(image, frame.pose, jetpack)
        else:
            image = base_image
        pixmap = QPixmap.fromImage(image)
        pixmap.setDevicePixelRatio(float(RENDER_SCALE))
        if len(self.kept) >= self.most:
            old = next(iter(self.kept))
            del self.kept[old]
            self.masks.pop(old, None)
        self.kept[key] = pixmap
        self.masks[key] = base_mask
        return key, pixmap

    def mask(self, key: tuple) -> QRegion:
        """Bit's own pixels in a picture made here, in logical sprite pixels (a click beside them goes to what is
        under it)."""
        made = self.masks.get(key)
        if made is None:
            pixmap = self.kept.get(key)
            made = self.masks[key] = _logical_mask(pixmap) if pixmap is not None else QRegion()
        return made


def _inv_affine(m: tuple[float, float, float, float, float, float], u: float, v: float) -> tuple[float, float]:
    """Invert a bitart._Space affine map (screen -> design) to get exact screen coords under tilt & lean."""
    ax, bx, cx, ay, by, cy = m
    det = ax * by - bx * ay
    du, dv = u - cx, v - cy
    return (by * du - bx * dv) / det, (-ay * du + ax * dv) / det


def _face_screen(space: bitart._Space, fx: float, fy: float) -> tuple[float, float] | None:
    """Exact screen coords of a point (fx, fy) on Bit's curved front visor."""
    u = max(-1.0, min(1.0, (fx - 55.0) / 35.0))
    at = math.asin(u)
    if math.cos(at + space.head_round) < 0.05:
        return None
    hx = 55.0 + 35.0 * math.sin(at + space.head_round) * space.head_across
    return _inv_affine(space._head, hx, fy)


def _paint_glows(image: QImage, pose: bitart.Pose) -> None:
    """Soft additive glows on the 2x HiDPI desktop sprite: beacon orb, chest LED, visor eye halo, and laptop
    screen reflection on the lower visor."""
    space = bitart._Space(pose, RENDER_CELL)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    painter.setPen(Qt.PenStyle.NoPen)

    facing_front = abs(pose.turn % 360) < 82 or abs(pose.turn % 360) > 278

    # Soft eye halo inside the visor
    if facing_front and pose.eyes not in ("closed", "blink", "x"):
        lx, ly = pose.look
        shift = {"left": (-3, 0), "right": (3, 0), "up": (0, -3), "down": (0, 4)}.get(pose.eyes, (0, 0))
        kind = {"left": "open", "right": "open", "up": "open", "down": "open"}.get(pose.eyes, pose.eyes)
        eye_col = (244, 112, 148) if kind == "heart" else (255, 214, 88) if kind == "star" else (110, 210, 255)
        rad = 8.0 if kind in ("wide", "star", "heart") else 6.5
        for ex in (45.0, 65.0):
            pt = _face_screen(space, ex + lx + shift[0], 41.0 + ly + shift[1])
            if pt is None:
                continue
            grad = QRadialGradient(QPointF(*pt), rad)
            grad.setColorAt(0.0, QColor(*eye_col, 48))
            grad.setColorAt(0.55, QColor(*eye_col, 16))
            grad.setColorAt(1.0, QColor(*eye_col, 0))
            painter.setBrush(grad)
            painter.drawEllipse(QPointF(*pt), rad, rad)

    # Soft cyan laptop screen glow on lower visor
    if facing_front and pose.prop == "laptop":
        vp = _face_screen(space, 55.0, 50.5)
        if vp is not None:
            pulse = 0.72 + 0.28 * pose.chest
            grad = QRadialGradient(QPointF(vp[0], vp[1] + 2.0), 17.0)
            grad.setColorAt(0.0, QColor(110, 210, 255, round(64 * pulse)))
            grad.setColorAt(0.55, QColor(80, 185, 240, round(24 * pulse)))
            grad.setColorAt(1.0, QColor(80, 185, 240, 0))
            painter.setBrush(grad)
            painter.drawEllipse(QPointF(*vp), 18.0, 9.0)

    # Antenna beacon halo
    tip = bitart._antenna_tip(pose)
    tip = (55 + space.turned(tip[0] - 55)[0], tip[1])
    bx, by = _inv_affine(space._head, tip[0], tip[1])
    if pose.beacon > 0.15:
        rad = 13.0 * (0.65 + 0.5 * pose.beacon)
        grad = QRadialGradient(QPointF(bx, by), rad)
        grad.setColorAt(0.0, QColor(*pose.beacon_colour, round(125 * pose.beacon)))
        grad.setColorAt(0.45, QColor(*pose.beacon_colour, round(48 * pose.beacon)))
        grad.setColorAt(1.0, QColor(*pose.beacon_colour, 0))
        painter.setBrush(grad)
        painter.drawEllipse(QPointF(bx, by), rad, rad)

    # Chest LED halo
    if pose.chest > 0.2 and facing_front:
        cx_d = 55.0 + 17.5 * math.sin(space.body_round) * space.body_across
        cx, cy = _inv_affine(space._body, cx_d, 66.0)
        rad = 9.5 * (0.6 + 0.45 * pose.chest)
        grad = QRadialGradient(QPointF(cx, cy), rad)
        grad.setColorAt(0.0, QColor(*pose.chest_colour, round(85 * pose.chest)))
        grad.setColorAt(0.5, QColor(*pose.chest_colour, round(30 * pose.chest)))
        grad.setColorAt(1.0, QColor(*pose.chest_colour, 0))
        painter.setBrush(grad)
        painter.drawEllipse(QPointF(cx, cy), rad, rad)

    painter.end()


def _logical_mask(pixmap: QPixmap) -> QRegion:
    """Hit-test mask in logical sprite coords (SPRITE_W x SPRITE_H), ignoring faint outer glow halos."""
    image = pixmap.toImage().convertToFormat(QImage.Format.Format_Alpha8)
    dpr = max(1, round(pixmap.devicePixelRatio()))
    w, h = image.width() // dpr, image.height() // dpr
    stride = image.bytesPerLine()
    raw = bytes(image.constBits())
    mask_data = bytearray(w * h)
    for ly in range(h):
        for lx in range(w):
            y0, x0 = ly * dpr, lx * dpr
            hit = False
            for dy in range(dpr):
                off = (y0 + dy) * stride + x0
                for dx in range(dpr):
                    if raw[off + dx] >= 150:
                        hit = True
                        break
                if hit:
                    break
            if hit:
                mask_data[ly * w + lx] = 1
    mask_img = QImage(bytes(mask_data), w, h, w, QImage.Format.Format_Indexed8)
    mask_img.setColorTable([qRgba(0, 0, 0, 0), qRgba(255, 255, 255, 255)])
    return QRegion(QPixmap.fromImage(mask_img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)).mask())


def _paint_jetpack(image: QImage, pose: bitart.Pose, jetpack: tuple[float, int, int]) -> None:
    """Draw Bit's twin-nozzle metallic jetpack and flickering orange/yellow/white-hot flame cones behind Bit."""
    thrust, phase_i, direction = jetpack
    phase = phase_i * 1.4
    space = bitart._Space(pose, RENDER_CELL)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOver)

    lean_rad = math.radians(pose.lean)
    down_x, down_y = -math.sin(lean_rad), math.cos(lean_rad)
    right_x, right_y = math.cos(lean_rad), math.sin(lean_rad)
    bx_off, _ = space.turned(0.0, -18.0)
    pack_cx, pack_cy = _inv_affine(space._body, 55.0 + bx_off, 64.5)

    pod_offsets = (-15.0, 15.0) if abs(pose.turn) < 10 else (-13.5 * direction, -3.5 * direction)
    accent = pose.chest_colour
    nozzles: list[tuple[float, float]] = []
    for off in pod_offsets:
        px, py = pack_cx + right_x * off, pack_cy + right_y * off
        painter.save()
        painter.translate(px, py)
        painter.rotate(pose.lean)
        painter.setPen(QColor(14, 17, 23, 240))
        painter.setBrush(QColor(138, 149, 164))
        painter.drawRoundedRect(QRectF(-4.6, -7.8, 9.2, 14.0), 3.0, 3.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(*accent))
        painter.drawRect(QRectF(-3.6, -2.0, 7.2, 2.8))
        painter.setBrush(QColor(220, 229, 240, 185))
        painter.drawRect(QRectF(-3.0, -6.5, 1.8, 10.6))
        painter.setPen(QColor(14, 17, 23, 245))
        painter.setBrush(QColor(64, 72, 86))
        bell = QPolygonF([QPointF(-2.8, 5.8), QPointF(2.8, 5.8), QPointF(4.2, 9.2), QPointF(-4.2, 9.2)])
        painter.drawPolygon(bell)
        painter.restore()
        nozzles.append((px + down_x * 9.2, py + down_y * 9.2))

    if thrust > 0.05:
        for idx, (nx, ny) in enumerate(nozzles):
            flicker = 0.84 + 0.24 * math.sin(phase * 3.1 + idx * 2.1)
            flame_len = (10.5 + 12.5 * thrust) * flicker
            flame_w = (3.6 + 2.2 * thrust) * (0.92 + 0.1 * math.cos(phase * 2.3 + idx))
            tip_x, tip_y = nx + down_x * flame_len, ny + down_y * flame_len
            mid_x, mid_y = nx + down_x * (flame_len * 0.45), ny + down_y * (flame_len * 0.45)

            rad = 10.5 + 8.5 * thrust
            glow = QRadialGradient(QPointF(mid_x, mid_y), rad)
            glow.setColorAt(0.0, QColor(255, 165, 85, round(155 * min(1.0, thrust))))
            glow.setColorAt(0.5, QColor(235, 105, 55, round(75 * min(1.0, thrust))))
            glow.setColorAt(1.0, QColor(90, 195, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(glow)
            painter.drawEllipse(QPointF(mid_x, mid_y), rad, rad)

            outer = QPolygonF([
                QPointF(nx - right_x * flame_w, ny - right_y * flame_w),
                QPointF(nx + right_x * flame_w, ny + right_y * flame_w),
                QPointF(tip_x + right_x * math.sin(phase * 4 + idx) * 1.4,
                        tip_y + right_y * math.sin(phase * 4 + idx) * 1.4),
            ])
            painter.setBrush(QColor(255, 128, 56, 240))
            painter.drawPolygon(outer)

            iw = flame_w * 0.64
            mid_poly = QPolygonF([
                QPointF(nx - right_x * iw, ny - right_y * iw),
                QPointF(nx + right_x * iw, ny + right_y * iw),
                QPointF(nx + down_x * (flame_len * 0.68), ny + down_y * (flame_len * 0.68)),
            ])
            painter.setBrush(QColor(255, 224, 118, 250))
            painter.drawPolygon(mid_poly)

            cw = flame_w * 0.36
            core_poly = QPolygonF([
                QPointF(nx - right_x * cw, ny - right_y * cw),
                QPointF(nx + right_x * cw, ny + right_y * cw),
                QPointF(nx + down_x * (flame_len * 0.36), ny + down_y * (flame_len * 0.36)),
            ])
            painter.setBrush(QColor(230, 250, 255, 255))
            painter.drawPolygon(core_poly)
    painter.end()


def _rows_mask(out_rows: list[bytearray], shadow_idx: int, w: int, h: int, y0: int, y1: int) -> QRegion:
    """Fast logical hit-test mask (SPRITE_W x SPRITE_H) built directly from rimmed palette rows (skips
    QPixmap->QImage Alpha8 roundtrip and ignores ground shadow & faint outer glow halos)."""
    dpr = RENDER_SCALE
    lw, lh = w // dpr, h // dpr
    mask_data = bytearray(lw * lh)
    ly0, ly1 = max(0, y0 // dpr), min(lh, (y1 + dpr - 1) // dpr)
    for ly in range(ly0, ly1):
        r0 = out_rows[ly * dpr]
        r1 = out_rows[ly * dpr + 1] if ly * dpr + 1 < h else r0
        row_off = ly * lw
        for lx in range(lw):
            x0 = lx * dpr
            p0 = r0[x0]
            p1 = r0[x0 + 1]
            p2 = r1[x0]
            p3 = r1[x0 + 1]
            if ((p0 and p0 != shadow_idx) or (p1 and p1 != shadow_idx)
                    or (p2 and p2 != shadow_idx) or (p3 and p3 != shadow_idx)):
                mask_data[row_off + lx] = 1
    mask_img = QImage(bytes(mask_data), lw, lh, lw, QImage.Format.Format_Indexed8)
    mask_img.setColorTable([qRgba(0, 0, 0, 0), qRgba(255, 255, 255, 255)])
    return QRegion(QPixmap.fromImage(mask_img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)).mask())


def _base_sprite(frame: bitart.Frame, hide_shadow: bool) -> tuple[QImage, QRegion]:
    """Base 2x HiDPI image (silhouette rim, ground shadow, additive glows) and its logical hit-test mask."""
    palette, rows = bitart.indexed(frame, RENDER_CELL)
    w, h = len(rows[0]), len(rows)
    shadow_idx = next((i for i, colour in enumerate(palette) if colour == bitart.SHADOW), -1)
    rim_idx = len(palette)
    blank = bytes(w)

    non_empty = [y for y, row in enumerate(rows) if row != blank]
    out_rows = [bytearray(row) for row in rows]
    if non_empty:
        y_first, y_last = max(0, non_empty[0] - 1), min(h - 1, non_empty[-1] + 1)
        x_bounds: list[tuple[int, int]] = []
        for row in rows:
            if row == blank:
                x_bounds.append((w, 0))
            else:
                x_bounds.append((len(row) - len(row.lstrip(b"\x00")), len(row.rstrip(b"\x00"))))
        for y in range(y_first, y_last + 1):
            row = rows[y]
            out = out_rows[y]
            prev_row = rows[y - 1] if y > 0 else None
            next_row = rows[y + 1] if y + 1 < h else None
            lo, hi = x_bounds[y]
            if prev_row is not None:
                plo, phi = x_bounds[y - 1]
                lo, hi = min(lo, plo), max(hi, phi)
            if next_row is not None:
                nlo, nhi = x_bounds[y + 1]
                lo, hi = min(lo, nlo), max(hi, nhi)
            if lo >= hi:
                continue
            xa, xb = max(0, lo - 1), min(w, hi + 1)
            for x in range(xa, xb):
                if row[x] == 0 and (
                    (x > 0 and (nb := row[x - 1]) != 0 and nb != shadow_idx)
                    or (x + 1 < w and (nb := row[x + 1]) != 0 and nb != shadow_idx)
                    or (prev_row is not None and (nb := prev_row[x]) != 0 and nb != shadow_idx)
                    or (next_row is not None and (nb := next_row[x]) != 0 and nb != shadow_idx)
                ):
                    out[x] = rim_idx
        hit_mask = _rows_mask(out_rows, shadow_idx, w, h, y_first, y_last + 1)
    else:
        hit_mask = QRegion()

    shadow_rgba = 0 if hide_shadow else qRgba(4, 6, 10, 105)
    table = [
        qRgba(0, 0, 0, 0) if colour is None else (shadow_rgba if i == shadow_idx else qRgba(*colour, 255))
        for i, colour in enumerate(palette)
    ]
    table.append(qRgba(14, 17, 23, 185))
    indexed = QImage(b"".join(out_rows), w, h, w, QImage.Format.Format_Indexed8)
    indexed.setColorTable(table)
    image = indexed.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    _paint_glows(image, frame.pose)
    return image, hit_mask


def sprite(frame: bitart.Frame, jetpack: tuple[float, int, int] | None = None) -> QPixmap:
    """A frame as a 2x HiDPI picture (66x48 logical, 132x96 physical), clear where nothing is drawn: crisp
    silhouette rim, soft translucent ground shadow, subtle beacon/chest/visor glows, and optional jetpack."""
    hide_shadow = jetpack is not None and frame.pose.lift >= 5.0
    image, _ = _base_sprite(frame, hide_shadow)
    if jetpack is not None:
        _paint_jetpack(image, frame.pose, jetpack)
    pixmap = QPixmap.fromImage(image)
    pixmap.setDevicePixelRatio(float(RENDER_SCALE))
    return pixmap


def held_picture(card: QPixmap) -> QPixmap:
    """A card's picture as small as Bit carries it (HELD at most, its shape kept), edged in a light line: a dark
    card that small would vanish on the dark window."""
    ratio = card.devicePixelRatio()
    made = card.scaled(round(HELD[0] * ratio), round(HELD[1] * ratio), Qt.AspectRatioMode.KeepAspectRatio,
                       Qt.TransformationMode.SmoothTransformation)
    made.setDevicePixelRatio(ratio)
    painter = QPainter(made)
    painter.setPen(look.qcolor(look.MUTED))
    size = made.deviceIndependentSize()
    painter.drawRect(QRectF(0.5, 0.5, size.width() - 1, size.height() - 1))
    painter.end()
    return made


class Speech(QWidget):
    """What Bit says: a bubble over it (under it when there is no room above in the window), its point at Bit, on
    the window over everything and never taking a click. A tone colours its border (neutral words: a quiet one)."""

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFont(look.ui_font(9.5))
        self.words = ""
        self.colour = look.TEXT
        self.text = QRect()  # the words' room in the bubble
        self.point = 0  # where the point is across the bubble
        self.below = False  # the bubble under Bit, its point up
        self._last: tuple[str, str, QRect, int, bool] | None = None
        self.hide()

    def say(self, words: str, colour: str, over: QRect, top_bound: int = 0) -> None:
        """words, at over (Bit's picture in the window, or where it would stand), staying below top_bound."""
        window = self.parentWidget()
        if words != self.words:
            self.words = words
            room = QFontMetrics(self.font()).boundingRect(QRect(0, 0, BUBBLE_MOST - 2 * BUBBLE_PAD[0], 10_000),
                                                          int(Qt.TextFlag.TextWordWrap), words)
            self.text = QRect(BUBBLE_PAD[0], BUBBLE_PAD[1], room.width(), room.height())
        self.colour = colour
        wide, high = self.text.width() + 2 * BUBBLE_PAD[0], self.text.height() + 2 * BUBBLE_PAD[1] + BUBBLE_TAIL
        most = max(BUBBLE_EDGE, window.width() - wide - BUBBLE_EDGE)
        if over.top() - BUBBLE_GAP - high < 0:
            x = max(BUBBLE_EDGE, min(over.center().x() - wide // 2, most))
            self.below = True
            y = over.bottom() + 1 + BUBBLE_GAP
            self.point = max(look.RADIUS + BUBBLE_TAIL, min(over.center().x() - x, wide - look.RADIUS - BUBBLE_TAIL))
        elif over.top() - BUBBLE_GAP - high < top_bound:
            # Beside Bit in the open sky so the bubble never covers the window's top bar or logo
            self.below = False
            if over.center().x() < window.width() // 2:
                x = min(most, over.right() + BUBBLE_GAP + 4)
            else:
                x = max(BUBBLE_EDGE, over.left() - wide - BUBBLE_GAP - 4)
            y = max(top_bound + 4, over.center().y() - high // 2)
            self.point = max(look.RADIUS + BUBBLE_TAIL, min(over.center().x() - x, wide - look.RADIUS - BUBBLE_TAIL))
        else:
            x = max(BUBBLE_EDGE, min(over.center().x() - wide // 2, most))
            self.below = False
            y = over.top() - BUBBLE_GAP - high
            self.point = max(look.RADIUS + BUBBLE_TAIL, min(over.center().x() - x, wide - look.RADIUS - BUBBLE_TAIL))
        shape = QRect(x, y, wide, high)
        state = (words, colour, shape, self.point, self.below)
        if self.isVisible() and state == self._last:
            return
        self._last = state
        if self.geometry() != shape:
            self.setGeometry(shape)
        self.update()
        self.show()

    def paintEvent(self, event: QPaintEvent) -> None:
        if not self.words:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        neutral = self.colour in (look.TEXT, look.MUTED)
        body = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        top = BUBBLE_TAIL if self.below else 0
        body.setTop(body.top() + top)
        body.setHeight(body.height() - (0 if self.below else BUBBLE_TAIL))
        path = QPainterPath()
        path.addRoundedRect(body, look.RADIUS, look.RADIUS)
        tip = QPolygonF()
        edge = body.top() if self.below else body.bottom()
        tip.append(QPointF(self.point - BUBBLE_TAIL, edge))
        tip.append(QPointF(self.point, edge + (-BUBBLE_TAIL if self.below else BUBBLE_TAIL)))
        tip.append(QPointF(self.point + BUBBLE_TAIL, edge))
        path.addPolygon(tip)
        painter.setPen(look.qcolor(look.LIFTED if neutral else self.colour))
        painter.setBrush(look.qcolor(look.PANEL))
        painter.drawPath(path.simplified())
        painter.setPen(look.qcolor(self.colour if neutral else look.TEXT))
        painter.drawText(self.text.translated(0, top), int(Qt.TextFlag.TextWordWrap), self.words)
        painter.end()


class Said:
    """What Bit's bubble says now (none showing: what it said at rest), as text() and styleSheet(): for whatever
    wants to know what Bit said and in which tone, as a label would tell (the window's tests do)."""

    def __init__(self, pet: Pet, rest: str) -> None:
        self.words, self.colour = pet.speech if pet.speech is not None else (rest, look.MUTED)

    def text(self) -> str:
        return self.words

    def styleSheet(self) -> str:
        return f"color:{self.colour};"


def single(owner: QObject, then) -> QTimer:
    made = QTimer(owner)
    made.setSingleShot(True)
    made.timeout.connect(then)
    return made


class BitSprite(QWidget):
    """Bit over the window: as big as its picture, and there only on Bit's own pixels (its mask), so a click
    beside Bit goes to what is under it. Pressed, dragged and let go with the left button (where on the screen):
    the pet tells a click from a drag."""

    pressed = Signal(QPoint)
    dragged = Signal(QPoint)
    released = Signal(QPoint)
    hovered = Signal(float)
    unhovered = Signal()

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self.pixmap: QPixmap | None = None
        self.shown: tuple | None = None
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.hide()

    def show_at(self, at: QRect, pixmap: QPixmap, key: tuple, mask: QRegion) -> None:
        if key != self.shown:
            self.shown, self.pixmap = key, pixmap
            self.setMask(mask)
            self.update()
        if self.geometry() != at:
            self.setGeometry(at)
        self.show()

    def paintEvent(self, event: QPaintEvent) -> None:
        if self.pixmap is not None:
            painter = QPainter(self)
            painter.drawPixmap(0, 0, self.pixmap)
            painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.pressed.emit(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.dragged.emit(event.globalPosition().toPoint())
        else:
            offset = (event.position().x() / max(1, self.width()) - 0.5) * 2.0
            self.hovered.emit(max(-1.0, min(1.0, offset)))
            event.ignore()

    def leaveEvent(self, event: QEvent) -> None:
        self.unhovered.emit()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.released.emit(event.globalPosition().toPoint())


class CardPicture(QWidget):
    """The card's picture Bit carries: drawn over the window, never taking a click."""

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.picture: QPixmap | None = None
        self.clear = 1.0
        self.hide()

    def show_at(self, at: QRect, picture: QPixmap, clear: float) -> None:
        if picture is not self.picture or clear != self.clear:
            self.picture, self.clear = picture, clear
            self.update()
        if self.geometry() != at:
            self.setGeometry(at)
        self.show()

    def paintEvent(self, event: QPaintEvent) -> None:
        if self.picture is not None:
            painter = QPainter(self)
            painter.setOpacity(self.clear)
            painter.drawPixmap(0, 0, self.picture)
            painter.end()


GLOW_MS = {"full": 160, "calm": 280}  # the floors' light fades in and out this long (motion off: at once)
GLOW_REACH = 16  # pixels the soft edge goes up from the line Bit's feet would go on
GLOW_SIDE = 12  # ...and out to each side of where they would go
GLOW_TONES = {"strip": (20, 28), "line": (120, 130), "feet": 240, "edge": 150}  # alphas: the floors, the one it lands on


@dataclasses.dataclass(frozen=True)
class Light:
    """A floor to light: its name, its panel's title strip in the window (none for the window's bottom), the
    height the feet go on, and from where to where across the window Bit may stand there."""

    name: str
    strip: QRect
    feet: int
    left: int
    right: int


class Glow(QWidget):
    """What Bit may stand on, lit while it is held: every floor's title strip and the line its feet go on,
    quietly, and the one it would land on if let go now brighter, with a soft edge over the exact line (a little
    glow at where the feet would be, in the accent). Over the panels, under Bit, never taking a click; hidden, and
    nothing running, whenever Bit is not in the hand."""

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.lights: tuple[Light, ...] = ()
        self.target = ""  # the floor it would land on
        self.landing = QRect()  # where its feet would go: Bit's picture's width, on the line
        self.colour = QColor(look.ACCENT)
        self.level = 0.0
        self.puffs: list[list[float]] = []  # world-space jetpack smoke & sparks: [x, y, r, alpha, vx, vy, spark]
        self._puff_rect = QRect()
        self._lights_rect = QRect()
        self.fader = QVariantAnimation(self)
        self.fader.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fader.valueChanged.connect(self.fade_to)
        self.fader.finished.connect(self.faded)
        self.hide()

    @staticmethod
    def _puff_box(px: float, py: float, rad: float) -> QRect:
        pad = math.ceil(rad) + 3
        return QRect(math.floor(px) - pad, math.floor(py) - pad, pad * 2 + 1, pad * 2 + 1)

    def _puffs_bounds(self) -> QRect:
        if not self.puffs:
            return QRect()
        x0 = min(p[0] - p[2] for p in self.puffs)
        y0 = min(p[1] - p[2] for p in self.puffs)
        x1 = max(p[0] + p[2] for p in self.puffs)
        y1 = max(p[1] + p[2] for p in self.puffs)
        left, top = math.floor(x0) - 3, math.floor(y0) - 3
        right, bottom = math.ceil(x1) + 3, math.ceil(y1) + 3
        return QRect(left, top, max(1, right - left + 1), max(1, bottom - top + 1))

    @staticmethod
    def _light_box(light: Light, landing: QRect | None = None) -> QRect:
        box = QRect(light.left - 2, light.feet - GLOW_REACH - 2,
                    max(4, light.right - light.left + 4), GLOW_REACH + 6)
        if not light.strip.isNull():
            box = box.united(light.strip.adjusted(-1, -1, 1, 1))
        if landing is not None and not landing.isNull():
            side = GLOW_SIDE + 3
            box = box.united(QRect(landing.left() - side, light.feet - GLOW_REACH - 2,
                                   landing.width() + 2 * side, GLOW_REACH + 6))
        return box

    def _dirty_target(self, target: str, landing: QRect) -> QRect:
        for light in self.lights:
            if light.name == target:
                return self._light_box(light, landing)
        return QRect()

    def puff(self, x: float, y: float, vx: float, vy: float, spark: bool = False) -> None:
        """Spawn a world-space exhaust smoke puff or glowing orange spark behind Bit's jetpack."""
        window = self.parentWidget()
        if window is not None and self.geometry() != window.rect():
            self.setGeometry(window.rect())
        if len(self.puffs) >= 36:
            del self.puffs[0]
        rad = 2.0 if spark else 3.2
        self.puffs.append([x, y, rad, 210.0 if spark else 120.0, vx, vy, 1.0 if spark else 0.0])
        box = self._puff_box(x, y, rad)
        self._puff_rect = box if self._puff_rect.isNull() else self._puff_rect.united(box)
        if not self.isVisible():
            self.show()
        self.update(box)

    def tick_puffs(self) -> bool:
        """Advance and fade exhaust puffs one frame; hides the overlay once empty & unlit."""
        if not self.puffs:
            return False
        alive: list[list[float]] = []
        for puff in self.puffs:
            puff[0] += puff[4]
            puff[1] += puff[5]
            spark = puff[6] > 0.5
            puff[2] += -0.05 if spark else 0.16
            puff[3] -= 13.0 if spark else 5.2
            if puff[3] > 6.0 and puff[2] > 0.5:
                alive.append(puff)
        self.puffs = alive
        now_box = self._puffs_bounds()
        dirty = now_box if self._puff_rect.isNull() else (self._puff_rect if now_box.isNull() else self._puff_rect.united(now_box))
        self._puff_rect = now_box
        if self.puffs:
            if not dirty.isNull():
                self.update(dirty)
            return True
        if self.level <= 0.0 and not self.lights:
            self.hide()
        elif not dirty.isNull():
            self.update(dirty)
        return False

    def clear_puffs(self) -> None:
        if self.puffs:
            self.puffs.clear()
            dirty, self._puff_rect = self._puff_rect, QRect()
            if self.level <= 0.0 and not self.lights:
                self.hide()
            elif not dirty.isNull():
                self.update(dirty)

    def light(self, lights: Iterable[Light], colour: QColor, ms: int) -> None:
        """Every one of lights on, fading in over ms (0: at once)."""
        self.lights, self.colour = tuple(lights), colour
        bounds = QRect()
        for light in self.lights:
            box = self._light_box(light)
            bounds = box if bounds.isNull() else bounds.united(box)
        self._lights_rect = bounds
        window = self.parentWidget()
        if window is not None and self.geometry() != window.rect():
            self.setGeometry(window.rect())
        self.show()
        self.fade(1.0, ms)

    def aim(self, target: str, landing: QRect) -> None:
        """The floor it would land on now, and where on it."""
        if (target, landing) != (self.target, self.landing):
            old_box = self._dirty_target(self.target, self.landing)
            self.target, self.landing = target, landing
            new_box = self._dirty_target(target, landing)
            dirty = new_box if old_box.isNull() else (old_box if new_box.isNull() else old_box.united(new_box))
            if not dirty.isNull():
                self.update(dirty)
            else:
                self.update()

    def dim(self, ms: int) -> None:
        """Out, fading over ms (0: at once). Nothing to do when it is not lit."""
        if self.isVisible():
            self.fade(0.0, ms)

    def fade(self, to: float, ms: int) -> None:
        self.fader.stop()
        if ms <= 0:
            self.fade_to(to)
            self.faded()
            return
        self.fader.setDuration(ms)
        self.fader.setStartValue(self.level)
        self.fader.setEndValue(to)
        self.fader.start()

    def fade_to(self, level: float) -> None:
        self.level = float(level)
        if not self._lights_rect.isNull():
            self.update(self._lights_rect)
        else:
            self.update()

    def faded(self) -> None:
        if self.level <= 0.0:
            self.lights, self.target, self.landing, self._lights_rect = (), "", QRect(), QRect()
            if not self.puffs:
                self.hide()

    def paintEvent(self, event: QPaintEvent) -> None:
        has_lights = bool(self.lights and self.level > 0.0)
        if not has_lights and not self.puffs:
            return
        clip = event.rect()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.puffs:
            painter.setPen(Qt.PenStyle.NoPen)
            c_left, c_top, c_right, c_bottom = clip.left(), clip.top(), clip.right(), clip.bottom()
            for px, py, rad, alpha, _vx, _vy, spark in self.puffs:
                if px + rad + 2 < c_left or px - rad - 2 > c_right or py + rad + 2 < c_top or py - rad - 2 > c_bottom:
                    continue
                a = max(0, min(255, round(alpha)))
                if spark > 0.5:
                    painter.setBrush(QColor(255, 192, 92, a))
                else:
                    painter.setBrush(QColor(186, 198, 214, a))
                painter.drawEllipse(QPointF(px, py), rad, rad)
        if has_lights:
            painter.setOpacity(self.level)
            quiet = look.qcolor(look.TEXT)
            for light in self.lights:
                if light.name != self.target:
                    self.floor(painter, light, quiet, GLOW_TONES["strip"][0], GLOW_TONES["line"][0])
            for light in self.lights:  # the one it lands on over the others
                if light.name == self.target:
                    self.floor(painter, light, self.colour, GLOW_TONES["strip"][1], GLOW_TONES["line"][1])
                    self.edge(painter, light)
        painter.end()

    @staticmethod
    def floor(painter: QPainter, light: Light, colour: QColor, strip: int, line: int) -> None:
        """A floor lit: its title strip washed, the line the feet go on drawn along the room Bit has there."""
        tone = QColor(colour)
        if not light.strip.isNull():
            tone.setAlpha(strip)
            painter.fillRect(QRectF(light.strip), tone)
        tone.setAlpha(line)
        painter.setPen(QPen(tone, 1.0))
        painter.drawLine(QPointF(light.left, light.feet - 0.5), QPointF(light.right, light.feet - 0.5))

    def edge(self, painter: QPainter, light: Light) -> None:
        """Where the feet would go: a soft edge of light over the line (up from it, fading out to each side) and the
        line itself strong under Bit's width."""
        if self.landing.isNull():
            return
        across = self.landing.width() / 2 + GLOW_SIDE
        centre = self.landing.center().x() + 0.5
        painter.save()
        painter.setClipRect(QRectF(centre - across, light.feet - GLOW_REACH, 2 * across, GLOW_REACH))
        painter.translate(centre, light.feet)
        painter.scale(1.0, GLOW_REACH / across)
        soft = QRadialGradient(0.0, 0.0, across)
        tone = QColor(self.colour)
        tone.setAlpha(GLOW_TONES["edge"])
        soft.setColorAt(0.0, tone)
        tone.setAlpha(0)
        soft.setColorAt(1.0, tone)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(soft)
        painter.drawEllipse(QPointF(0.0, 0.0), across, across)
        painter.restore()
        tone = QColor(self.colour)
        tone.setAlpha(GLOW_TONES["feet"])
        pen = QPen(tone, 2.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(QPointF(self.landing.left() + 1, light.feet - 1.0),
                         QPointF(self.landing.right(), light.feet - 1.0))


class Stage(QObject):
    """Where Bit lives: the window's area under its top bar (area: in the window, read each frame), Bit and the
    card's picture it carries drawn over the panels there. The window or a panel (watched) moved, resized, shown,
    hidden or raised: moved, so a still Bit is drawn where it is now (in a window resized, as far across and down
    it as before) and raised over a panel raised over it."""

    moved = Signal()

    def __init__(self, window: QWidget, area: Callable[[], QRect], watched: Iterable[QWidget] = (),
                 line: str = FLOOR, extra_floors: Callable[[], list[tuple[str, QRect, int, tuple[int, int]]]] | None = None) -> None:
        super().__init__(window)
        # A window's own method held weakly: nothing here holds the window (closed, it goes at once).
        self.asked = weakref.WeakMethod(area) if inspect.ismethod(area) else (lambda: area)
        self.extra_asked = (
            (weakref.WeakMethod(extra_floors) if inspect.ismethod(extra_floors) else (lambda: extra_floors))
            if extra_floors is not None else None
        )
        self.bit = BitSprite(window)
        self.card = CardPicture(window)
        self.speech = Speech(window)
        self.glow = Glow(window)  # the floors lit while Bit is in the hand
        self.line = line if line in FLOOR_LINES else FLOOR
        self.later = QTimer(self)  # after Qt's own handling: a panel raised checks it is on top (its tab to front)
        self.later.setSingleShot(True)
        self.later.setInterval(0)
        self.later.timeout.connect(self.moved.emit)
        watched = tuple(watched)
        self.docks: list[weakref.ref[QWidget]] = [
            weakref.ref(widget) for widget in watched
            if isinstance(widget, QDockWidget) or widget.property(FLOOR_PROPERTY) is not None
        ]
        for widget in (window, *watched):
            widget.installEventFilter(self)

    def area(self) -> QRect:
        """Where Bit lives, in the window (none once the window that says it is gone)."""
        asked = self.asked()
        return asked() if asked is not None else QRect()

    def floors(self) -> list[tuple[str, QRect, int, tuple[int, int]]]:
        """The panels Bit walks on: (its name, where it is in the window, the height in the window Bit's feet go
        on it, from where to where across the window Bit may stand on it), for each one in sight in the window:
        shown, in front of its tabs, not floating (a floating panel is a window of its own). The feet go on the
        panel's line (FLOOR), or where the panel says (FLOOR_PROPERTY); Bit stands all across it, or in the room
        its title strip leaves free (ROOM_LEFT to ROOM_RIGHT, clear of its title and buttons). The window's bottom
        is not one of these (Pet.ledges adds it)."""
        window = self.window()
        found = []
        for held in self.docks:
            dock = held()
            # a floating panel is a window of its own: its window() is itself, so it is out here
            if dock is None or not dock.isVisible() or dock.visibleRegion().isEmpty() or dock.window() is not window:
                continue
            box = QRect(dock.mapTo(window, QPoint(0, 0)), dock.size())
            said = number(dock.property(FLOOR_PROPERTY))
            inner = dock.widget() if isinstance(dock, QDockWidget) else None
            if said is not None:
                feet = box.top() + said
            elif self.line == "content" and inner is not None:
                feet = inner.mapTo(window, QPoint(0, 0)).y()
            elif self.line == "bottom":
                feet = box.bottom() + 1
            else:
                feet = box.top()
            left, right = number(dock.property(ROOM_LEFT)), number(dock.property(ROOM_RIGHT))
            span = (box.left(), box.right() + 1) if left is None or right is None else (box.left() + left,
                                                                                         box.left() + right)
            found.append((dock.objectName() or dock.windowTitle(), box, feet, span))
        if self.extra_asked is not None:
            fn = self.extra_asked()
            if fn is not None:
                found.extend(fn())
        return found

    def window(self) -> QWidget:
        window = self.bit.parentWidget()
        assert window is not None  # made on it: never kept here (a window held by its own Bit outlives its close)
        return window

    def local(self, place: QPoint) -> QPoint:
        """A place on the screen, in the window."""
        return self.window().mapFromGlobal(place)

    def show(self, at: QRect, pixmap: QPixmap, key: tuple, mask: QRegion,
             held: tuple[QRect, float] | None, carried: QPixmap | None) -> None:
        self.bit.show_at(at, pixmap, key, mask)
        if held is not None and carried is not None:
            self.card.show_at(held[0], carried, held[1])
        else:
            self.card.hide()
        self.raise_all()

    def raise_all(self) -> None:
        """Over the panels: the floors' light, Bit over it, the picture in front of Bit, its words in front of all."""
        widgets = [kid for kid in self.window().children() if isinstance(kid, QWidget)]
        if widgets[-4:] != [self.glow, self.bit, self.card, self.speech]:
            self.glow.raise_()
            self.bit.raise_()
            self.card.raise_()
            self.speech.raise_()

    def hide(self) -> None:
        self.bit.hide()
        self.card.hide()

    def speak(self, words: str, colour: str, over: QRect) -> None:
        self.speech.say(words, colour, over, top_bound=self.area().top())
        self.raise_all()

    def hush(self) -> None:
        self.speech.hide()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.Hide,
                            QEvent.Type.ZOrderChange):
            self.later.start()  # many at once in a layout's change: one draw
        elif (event.type() == QEvent.Type.DynamicPropertyChange and isinstance(watched, QDockWidget)
              and bytes(event.propertyName().data()).decode() in (FLOOR_PROPERTY, ROOM_LEFT, ROOM_RIGHT)):
            self.later.start()  # a panel says its floor or room anew (its title strip changed): floors read again
        return super().eventFilter(watched, event)


class Pet(QWidget):
    """Bit: its life on the window (set_stage) and what it says there (a bubble: say), alive while the window is
    in sight. A widget only to be in the window's tree (a child of it, no size): it is in sight as the window is,
    and a minimised or hidden window stops it."""

    asked = Signal()  # Bit clicked: it is asked what it has said last

    def __init__(self, accent: str, seed: int | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(0, 0)
        self.accent = rgb(accent)
        self.life = Life(random.Random(seed))
        self.sprites = Sprites()
        self.way = "pixels"
        self.motion = "full"
        self.at = QRect()  # where Bit is drawn on the window: none away, out of sight or with no stage
        self.shown: tuple | None = None
        self.carried: QPixmap | None = None  # a card's picture Bit carries
        self.held: tuple[QRect, float] | None = None  # where it is drawn, and how clear
        self.planned: tuple | None = None  # a run for the news, aimed on the event loop's next turn
        self.stage: Stage | None = None  # the window Bit lives on
        self.placed = False  # put where it was dropped last, once its floors are known...
        self.awaited: tuple[tuple[str, float], ...] | None = None  # ...or those floors (dropped on, home), not laid out yet
        self.boxes: dict[str, QRect] = {}  # the panels with floors, in the window (ledges)
        self.hand: QPoint | None = None  # pressed: where on Bit the mouse took it...
        self.pressed_at = QPoint()  # ...and where on the screen
        self.dragging = False
        self._last_gaze_t = 0.0
        self.peek: Peek | None = None  # Bit by the clock while the window is away, told what this one is told
        self.speech: tuple[str, str] | None = None  # what it says now: words, and the colour they come in
        self.hush_timer = single(self, self.hush)
        self.ticker = QTimer(self)
        self.ticker.setTimerType(Qt.TimerType.PreciseTimer)  # a coarse one rounds to 15.6 ms on Windows: choppy
        self.ticker.setInterval(FRAME_MS)
        self.ticker.timeout.connect(self.step)
        self.blinker = single(self, self.blink)
        self.mover = single(self, self.stroll)
        self.caller = single(self, self.call)
        self.dozer = single(self, self.doze)
        self.breather = single(self, self.breathe)
        self.aimer = single(self, self.aim)
        self.aimer.setInterval(0)
        self.timers = (self.ticker, self.blinker, self.mover, self.caller, self.dozer, self.breather, self.aimer)

    # --- what it says ----------------------------------------------------------------------------

    def say(self, words: str, colour: str = look.TEXT, seconds: float | None = None) -> None:
        """A bubble at Bit with words, for seconds (none: till it is hushed or says something else)."""
        self.speech = (words, colour)
        if seconds is None:
            self.hush_timer.stop()
        else:
            self.hush_timer.start(max(1, int(seconds * 1000)))
        self.speak()

    def hush(self) -> None:
        """The bubble gone."""
        self.speech = None
        self.hush_timer.stop()
        self.speak()

    def tip(self, words: str) -> None:
        """What Bit's own pixels say when the mouse rests on them."""
        if self.stage is not None:
            self.stage.bit.setToolTip(words)

    def speak(self) -> None:
        """The bubble where Bit is (where it would stand, away), shown while the window is."""
        stage = self.stage
        if stage is None:
            return
        area = stage.area()
        if self.speech is None or not self.isVisible() or area.isNull():
            stage.hush()
            return
        over = self.at if not self.at.isNull() else QRect(area.x() + 2 * BUBBLE_EDGE, area.bottom() + 1 - SPRITE_H,
                                                          SPRITE_W, SPRITE_H)
        stage.speak(*self.speech, over)

    # --- what the window tells it ----------------------------------------------------------------

    def set_way(self, way: str) -> None:
        """b's choice: lively, calm or away."""
        self.way = way if way in WAYS else "pixels"
        self.changed()

    def set_motion(self, mode: str) -> None:
        """View ▸ Reduce motion (teamgraph.motion: calm too while Bit is calm)."""
        self.motion = mode
        self.changed()

    def set_stage(self, stage: Stage) -> None:
        """The window Bit lives on, drawn again as it changes; a click or a drag on Bit there."""
        self.stage = stage
        stage.moved.connect(self.refloor)
        stage.bit.pressed.connect(self.press)
        stage.bit.dragged.connect(self.drag)
        stage.bit.released.connect(self.release)
        self.draw()
        self.resume()

    def set_peek(self, peek: Peek) -> None:
        """Bit by the clock while the window is away: b, motion and the sessions' mood passed on from now."""
        self.peek = peek
        peek.tell(self.way, self.motion)
        peek.set_mood(self.life.working, self.life.waiting)

    def changed(self) -> None:
        self.life.calm = self.way == "calm" or self.motion == "calm"
        if self.peek is not None:
            self.peek.tell(self.way, self.motion)
        self.hold_still()
        self.pause()
        self.draw()
        self.resume()

    def set_mood(self, working: int, waiting: int) -> None:
        """What the sessions do (mood): news wakes Bit; one needing you, a call (by the clock too)."""
        if self.peek is not None:
            self.peek.set_mood(working, waiting)
        if not self.life.set_mood(working, waiting):
            return
        if self.lively() and self.life.drowsy() and not waiting:
            self.life.rouse()
        self.hold_still()
        self.dozer.stop()
        self.draw()
        self.go()

    def needs_you(self, where: Callable[[], QRect | None]) -> None:
        """A session needs you (front's alert): Bit walks to its card or row and calls there. where: the card or
        row on the screen, asked once the window has it where it goes (None: not in sight, and Bit calls where it
        stands)."""
        self.plan("call", None, None, where)

    def done(self, at: QRect | None, card: QPixmap | None, where: Callable[[], QRect | None]) -> None:
        """A session done (front's celebrate): Bit walks to it (where, asked once the window has moved it) and
        cheers. On the board, a card that went to another lane: Bit goes to where the card was (at, on the
        screen), a picture of it (card) comes up into its hands, and it carries it to the card's new place, puts
        it down there and cheers. Out of sight: a cheer where Bit stands."""
        self.plan("cheer", at, card, where)

    def plan(self, then: str, at: QRect | None, card: QPixmap | None, where: Callable[[], QRect | None]) -> None:
        """The news, aimed on the event loop's next turn (the window moves the cards and rows after it tells the
        news). Out of sight, away, with motion off, or held in the hand: nothing runs (the line and the call held
        still say it). News told in one reading: the last aimed, but a call is never lost to a cheer (one needing
        you first)."""
        if not self.lively() or self.dragging:
            return
        if self.planned is not None and self.planned[0] == "call" and then != "call":
            return
        self.planned = (then, at, card, where)
        self.life.planned = True
        self.aimer.start()

    def aim(self) -> None:
        planned, self.planned = self.planned, None
        self.life.planned = False
        if planned is None or not self.lively() or self.dragging:
            return
        then, at, card, where = planned
        self.awaited = None
        life, to = self.life, self.spot(where())
        if then == "call":
            if to is None:
                life.call()
            else:
                life.run_to(to, "call")
        else:
            start = self.spot(at)
            if card is not None and start is not None and to is not None and math.dist(start, to) >= SAME:
                self.carried = held_picture(card)
                life.fetch(start, to)
            elif (there := to if to is not None else start) is not None:
                life.run_to(there, "cheer")
            else:
                life.cheer()
        self.dozer.stop()
        self.draw()
        self.go()

    def hold_still(self) -> None:
        """Motion off: no move plays. A call holds its arms up, eyes wide; anything else stands, eyes open."""
        if self.motion != "off" or self.dragging:
            return
        life = self.life
        if life.action == "call":
            life.beat = CALL_HELD
        else:
            if not life.resting():
                life.rest()
            life.eyes = "normal"
        life.eyes_left, life.blend_from = 0, None
        life.height = life.velocity = life.antenna = life.antenna_speed = 0.0
        life.land_bounce, life.drag_swing, life.gaze = 0, 0.0, (0.0, 0.0)

    def hover(self, offset_x: float, offset_y: float = 0.0) -> None:
        """Whole-window 2D cursor gaze: gently turn and look toward the mouse anywhere in the window (zero timers)."""
        if not (self.lively() and not self.life.calm and not self.dragging
                and (self.life.resting() or self.life.action in ("idle", "sit"))
                and self.life.land_bounce == 0):
            return
        snapped = (round(max(-1.0, min(1.0, offset_x)) * 4) / 4,
                   round(max(-1.0, min(1.0, offset_y)) * 4) / 4)
        if snapped != self.life.gaze:
            self.life.gaze = snapped
            self.draw()

    def look_at(self, global_pos: QPoint) -> None:
        """Aim Bit's 2D gaze from its head toward a global screen point inside the window."""
        if self.stage is None or self.at.isNull():
            return
        pos = self.stage.local(global_pos)
        dx = pos.x() - self.at.center().x()
        dy = pos.y() - (self.at.top() + 20)
        self.hover(dx / 220.0, dy / 180.0)

    def unhover(self) -> None:
        if self.life.gaze != (0.0, 0.0):
            self.life.gaze = (0.0, 0.0)
            self.draw()

    def poke(self) -> None:
        """Bit clicked: a hop (dizzy after a few), or awake again."""
        self.asked.emit()
        if self.way == "away" or self.motion == "off":
            return
        self.life.click(time.monotonic())
        self.dozer.stop()
        self.draw()
        self.go()

    # --- picked up and put down ------------------------------------------------------------------

    def press(self, where: QPoint) -> None:
        """The left button down on Bit (where: on the screen): a click, or a drag once it moves far enough."""
        if self.way == "away" or self.stage is None or self.at.isNull():
            return
        self.hand = self.stage.local(where) - self.at.topLeft()
        self.pressed_at = where
        self.dragging = False

    def drag(self, where: QPoint) -> None:
        """The mouse moved with Bit in hand: past the drag distance, Bit is lifted and goes with it, anywhere in
        its area (no further)."""
        if self.hand is None or self.stage is None:
            return
        self.awaited = None
        if not self.dragging:
            if (where - self.pressed_at).manhattanLength() < QApplication.startDragDistance():
                return
            self.dragging = True
            self.pause()
            self.carried = None
            self.life.lift()
            self.light_floors()
        area = self.stage.area()
        wide, high = self.room()
        spot = self.stage.local(where) - self.hand - area.topLeft()
        old_x = self.life.x
        self.life.x, self.life.y = clamp(spot.x() / OCTANT, wide), clamp(spot.y() / OCTANT, high)
        self.life.pull(self.life.x - old_x)
        self.aim_floors()
        self.draw()
        self.go()

    def light_floors(self) -> None:
        """Bit lifted: every floor it can stand on lit (each panel's title strip in sight, the window's bottom), the
        one it would land on brighter (aim_floors)."""
        stage = self.stage
        if stage is None:
            return
        self.life.set_ledges(self.ledges())
        names = {ledge.name for ledge in self.life.ledges}
        area = stage.area()
        lights = [Light(name, QRect(box.left(), box.top(), box.width(), max(0, feet - box.top())), feet, start, end)
                  for name, box, feet, (start, end) in stage.floors() if name in names]
        lights.append(Light(WINDOW_FLOOR, QRect(), area.bottom() + 1, area.left(), area.right() + 1))
        stage.glow.light(lights, QColor(*self.accent), GLOW_MS.get(self.motion, 0))
        self.aim_floors()

    def aim_floors(self) -> None:
        """Where it would land if let go now: the floor under it (the one release drops it onto), and the width of
        Bit's picture on it."""
        stage = self.stage
        if stage is None or not stage.glow.isVisible():
            return
        life = self.life
        onto = life.under(life.x, life.y)
        if onto is None:
            stage.glow.aim("", QRect())
            return
        area = stage.area()
        stage.glow.aim(onto.name, QRect(area.x() + round(onto.holds(life.x) * OCTANT), 0, SPRITE_W, 1))

    def release(self, where: QPoint) -> None:
        """The button let go: a drag lets Bit fall from there onto the floor under it (motion off: on it at once),
        wandering on from there, that floor and how far along it kept for the next window (save_place); no drag,
        a click."""
        if self.hand is None:
            return
        self.drag(where)
        self.hand = None
        if not self.dragging:
            self.poke()
            return
        self.dragging = False
        self.stage.glow.dim(GLOW_MS.get(self.motion, 0))
        life = self.life
        life.set_ledges(self.ledges())
        onto = life.under(life.x, life.y)
        if onto is not None and onto.name:
            save_place(onto.name, onto.along(life.x))
        if self.motion == "off" or self.way == "away":
            life.fall_now()
        else:
            life.drop_down()
        self.hold_still()
        self.draw()
        self.go()

    # --- its timers ------------------------------------------------------------------------------

    def lively(self) -> bool:
        """Whether Bit moves at all now: it is here, on a window, may move, and is in sight."""
        window = self.window()
        return (self.way != "away" and self.motion != "off" and self.stage is not None and self.isVisible()
                and not (window is not None and window.isMinimized()))

    def go(self) -> None:
        """The frame timer while Bit moves (or jetpack smoke finishes fading); still, the single-shot timers."""
        if not self.lively():
            self.ticker.stop()
            return
        has_puffs = self.stage is not None and bool(self.stage.glow.puffs)
        if self.life.moving() or has_puffs:
            if not self.ticker.isActive():
                self.ticker.start()
            return
        self.ticker.stop()
        self.arm()

    def arm(self) -> None:
        """Still: the next blink, move, call, doze or breath, each a single shot (one running is left be)."""
        life = self.life
        asleep = life.action == "sleep"

        def once(timer: QTimer, ms: int) -> None:
            if not timer.isActive():
                timer.start(ms)

        if not asleep:
            once(self.blinker, life.rng.randint(*BLINK_MS))
        if life.waiting:
            self.mover.stop()
            once(self.caller, CALL_GAP_MS)
        else:
            self.caller.stop()
            if not asleep:
                once(self.mover, life.rng.randint(*(WORK_MOVE_MS if life.working else MOVE_MS)))
        if not (life.working or life.waiting or life.drowsy()):
            once(self.dozer, DOZE_MS)
        if asleep and not life.calm:
            once(self.breather, SLEEP_MS)

    def pause(self) -> None:
        for timer in self.timers:
            timer.stop()
        self.planned, self.life.planned = None, False

    def resume(self) -> None:
        if self.lively():
            self.go()

    def step(self) -> None:
        self.life.advance(*self.room())
        self.draw()
        if self.stage is not None:
            self.stage.glow.tick_puffs()
            jet = self.life.jetpack_state()
            if jet is not None and not self.at.isNull():
                _thrust, phase, direc = jet
                if phase % 2 == 0:
                    nx = self.at.center().x() - direc * 9.0
                    ny = self.at.bottom() - 7.0
                    self.stage.glow.puff(nx, ny, -direc * 0.9, 0.55, spark=False)
                if phase == 1:
                    nx = self.at.center().x() - direc * 7.0 + self.life.rng.uniform(-3.0, 3.0)
                    ny = self.at.bottom() - 8.0
                    self.stage.glow.puff(nx, ny, -direc * 1.4, 1.1, spark=True)
        self.go()

    def blink(self) -> None:
        if self.life.resting():
            self.life.blink()
        self.go()

    def stroll(self) -> None:
        if self.life.resting() and not self.life.waiting:
            self.awaited = None
            self.life.next_move(*self.room())
        self.go()

    def call(self) -> None:
        if self.life.waiting and self.life.action in STILL:
            self.life.call()
        self.go()

    def doze(self) -> None:
        if self.life.resting() and not (self.life.working or self.life.waiting):
            self.life.doze()
        else:
            self.dozer.start(DOZE_MS)
        self.go()

    def breathe(self) -> None:
        if self.life.action == "sleep":
            self.life.frame += SLEEP_STEP
            self.draw()
        self.go()

    # --- where it is -----------------------------------------------------------------------------

    def room(self) -> tuple[float, float]:
        """Octant pixels across and down its area Bit's top left goes in (none with no stage)."""
        if self.stage is None:
            return 0.0, 0.0
        area = self.stage.area()
        return max(0, area.width() - SPRITE_W) / OCTANT, max(0, area.height() - SPRITE_H) / OCTANT

    def ledges(self) -> list[Ledge]:
        """The floors as Bit's area has them now: each panel in sight in the window (Stage.floors), then the
        window's bottom, all across (WINDOW_FLOOR). A panel's room wider than Bit's picture is a floor for every
        move; narrower, but as wide as the columns the slim moves draw on (SLIM_FROM to SLIM_TO), a slim floor; any
        narrower, none (measured from each panel's own room, never from which panel it is)."""
        if self.stage is None:
            return []
        area = self.stage.area()
        wide, high = self.room()
        found, self.boxes = [], {}
        for name, box, feet, (start, end) in self.stage.floors():
            level = (feet - SPRITE_H - area.y()) / OCTANT
            left, right = (start - area.x()) / OCTANT, (end - SPRITE_W - area.x()) / OCTANT
            slim = right < left
            if slim:  # a room for the slim moves alone: Bit's top left where their columns are in it
                left, right = (start - SLIM_FROM - area.x()) / OCTANT, (end - SLIM_TO - area.x()) / OCTANT
            if right >= left:
                found.append(Ledge(name, level, left, right, slim))
                self.boxes[name] = box
        found.append(Ledge(WINDOW_FLOOR, high, 0.0, wide))
        return found

    def spot(self, place: QRect | None) -> Spot | None:
        """Where Bit stands for a card or row on the screen: on the floor of the panel it is in (the window's
        bottom, out of every panel but in Bit's area), its right side EDGE pixels in from the card's or row's right
        end (so it is over the card or row it is for). None for no place, or one out of Bit's area."""
        if place is None or self.stage is None:
            return None
        area = self.stage.area()
        local = QRect(self.stage.local(place.topLeft()), place.size())
        floors = {ledge.name: ledge for ledge in self.ledges()}
        held = [(box.intersected(local), name) for name, box in self.boxes.items() if box.intersects(local)]
        if held:
            ledge = floors[max(held, key=lambda found: found[0].width() * found[0].height())[1]]
        elif area.intersects(local):
            ledge = floors[WINDOW_FLOOR]
        else:
            return None
        return ledge.holds((local.right() + 1 - EDGE - SPRITE_W - area.x()) / OCTANT), ledge.y

    def settle_in(self) -> tuple[float, float] | None:
        """Bit's room now, its floors told to its life the first time (refloor tells them again as they change),
        and Bit put on the floor it was last dropped on. None while there is no room to draw it."""
        if self.stage is None:
            return None
        area = self.stage.area()
        if area.width() < SPRITE_W or area.height() < SPRITE_H:
            return None
        if not self.placed and not self.stage.window().isVisible():
            return None  # its panels laid out once the window is shown: their floors known then
        if not self.life.ledges:
            self.life.set_ledges(self.ledges())
        self.place()
        return self.room()

    def refloor(self) -> None:
        """The window or a panel moved, resized, shown, hidden or raised, its layout settled (Stage.moved): the
        floors read again and told to its life (on a floor that moved, as far along it as before; its floor gone,
        falling onto the one under it), and Bit drawn on them. Read only then: while a panel is being shown, its
        floor is not there yet, and Bit would fall off it."""
        if self.stage is not None and self.way != "away" and self.isVisible() and self.placed:
            self.life.set_ledges(self.ledges())
            self.place()
        self.draw()
        self.resume()

    def place(self) -> None:
        """Bit on the floor it was last dropped on, once (else home, the Sessions panel's, else the window's
        bottom, while those are not there); a better floor shown later, before Bit went anywhere: on it then."""
        life = self.life
        if not self.placed:
            self.placed, self.awaited = True, (saved_place(), HOME)
            self.take_floor()
            if not life.on:
                life.put_on(WINDOW_FLOOR, 0.0)
        elif self.awaited is not None and life.resting():
            self.take_floor()

    def take_floor(self) -> None:
        """The first of the floors waited for that is there now: Bit on it, the ones before it still waited for."""
        life = self.life
        for n, place in enumerate(self.awaited or ()):
            if life.put_on(*place):
                self.awaited = self.awaited[:n] or None
                return

    # --- drawing ---------------------------------------------------------------------------------

    def draw(self) -> None:
        """Bit as the life has it now (and a card's picture it carries), on the window over the panels; none
        away, with its panel out of sight or no room."""
        key, pixmap, at, held = None, None, QRect(), None
        stage = self.stage
        if stage is not None and self.way != "away" and self.isVisible() and self.settle_in() is not None:
            key, pixmap = self.sprites.get(self.life.picture(self.accent), jetpack=self.life.jetpack_state())
            area = stage.area()
            at = QRect(area.x() + round(self.life.x * OCTANT), area.y() + round(self.life.y * OCTANT),
                       SPRITE_W, SPRITE_H)
            held = self.held_place(at)
        if held is None and self.life.then != "catch":
            self.carried = None  # put down, or let go (none on its way to its hands)
        if stage is not None:
            if key is not None and pixmap is not None and not at.isNull():
                stage.show(at, pixmap, key, self.sprites.mask(key), held, self.carried)
            else:
                stage.hide()
        self.at, self.shown, self.held = at, key, held
        self.speak()

    def held_place(self, at: QRect) -> tuple[QRect, float] | None:
        """Where the card's picture Bit carries is this frame, and how clear: coming up from below Bit into its
        hands (catch), held in front of it where bitmoves holds a box, going down at the card's new place
        (drop)."""
        life, card = self.life, self.carried
        if card is None or not life.holding() or at.isNull():
            return None
        hands = life.posed.prop_at if life.posed is not None else (55.0, 66.0)
        across, down = bitart.scale(CELL)
        size = card.deviceIndependentSize()
        w, h = round(size.width()), round(size.height())
        rest = QRect(at.x() + round(hands[0] * across) - w // 2, at.y() + round(hands[1] * down) - 2 - h // 2, w, h)
        if life.action == "catch":
            done = bitmoves.ease(min(1.0, (life.beat + 1) / CATCH))
            return rest.translated(0, round(RISE * (1 - done))), round(done, 2)
        if life.action == "drop":
            done = bitmoves.ease(min(1.0, (life.beat + 1) / DROP))
            return rest.translated(0, round(RISE * done)), round(1 - done, 2)
        return rest, 1.0

    # --- in sight or not -------------------------------------------------------------------------

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        window = self.window()
        if window is not self:  # its minimising stops Bit; installed again, it is still installed once. Never
            window.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
            window.installEventFilter(self)  # kept here: a window held by its own Bit would outlive its close
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        self.draw()
        self.resume()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        self.pause()
        self.hand, self.dragging = None, False
        if self.stage is not None:
            self.stage.glow.clear_puffs()
            self.stage.glow.dim(0)
        self.draw()  # its panel closed: no Bit anywhere

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        etype = event.type()
        if etype == QEvent.Type.MouseMove:
            if (self.way != "away" and self.motion != "off" and not self.life.calm and not self.dragging
                    and self.life.land_bounce == 0 and (self.life.resting() or self.life.action in ("idle", "sit"))
                    and isinstance(event, QMouseEvent) and event.buttons() == Qt.MouseButton.NoButton
                    and isinstance(watched, QWidget) and watched.window() is self.window()):
                now = time.monotonic()
                if now - self._last_gaze_t >= 0.05:
                    self._last_gaze_t = now
                    self.look_at(event.globalPosition().toPoint())
            return False
        if etype == QEvent.Type.HoverMove:
            if (self.way != "away" and self.motion != "off" and not self.life.calm and not self.dragging
                    and self.life.land_bounce == 0 and (self.life.resting() or self.life.action in ("idle", "sit"))
                    and isinstance(event, QHoverEvent) and QApplication.mouseButtons() == Qt.MouseButton.NoButton
                    and isinstance(watched, QWidget) and watched.window() is self.window()):
                now = time.monotonic()
                if now - self._last_gaze_t >= 0.05:
                    self._last_gaze_t = now
                    self.look_at(watched.mapToGlobal(event.position().toPoint()))
            return False
        if etype == QEvent.Type.WindowStateChange and watched is self.window():
            if self.lively():
                self.resume()
            else:
                self.pause()
        elif etype == QEvent.Type.Leave and watched is self.window():
            self.unhover()
        return False
