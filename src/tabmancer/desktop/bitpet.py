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
from collections.abc import Callable, Collection, Iterable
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
    QContextMenuEvent,
    QFontMetrics,
    QHideEvent,
    QHoverEvent,
    QImage,
    QLinearGradient,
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
    QTransform,
    qRgba,
)
from PySide6.QtWidgets import QApplication, QDockWidget, QMenu, QWidget

from .. import bitart, bitmoves
from ..config import merge_json, read_json
from ..rowwords import SPINNING
from ..sessions import NO_WORDS, PLAN_READY, Exit, Session
from ..viewmodel import at_limit, state_of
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
ASK_AGAIN_MS = 180_000  # a question of a session's still open: Bit wonders about it again, this seldom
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
DRAWN = {
    "catch": "carry",
    "drop": "carry",
    "held": "jump",
    "hop": "jump",
    "hover": "jump",
    "fall": "jump",
    "fling": "jump",
    "petted": "idle",
    "dangle": "sit",
}  # the window's own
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
                "dance": "spin", "cheer": "spin", "call": "look", "petted": "idle", "dangle": "sit"}  # what a slim floor does instead of a wide move
HOP_REACH = 24.0  # octant pixels: a floor whose end is this near the end Bit strolls to is one it may hop onto...
HOP_UP_MOST = 32.0  # ...if it is no higher than this above
HOP_CHANCE = 0.5
HOP_ARC = 8.0  # octant pixels a hop rises over the straight way, and more for a climb (HOP_CLIMB of it)
HOP_CLIMB = 0.35
HOP_PACE = 2.5  # octant pixels a frame on a hop, between HOP_FRAMES
HOP_FRAMES = (8, 30)
JET_DIST = 22.0  # octant pixels: a cross-panel hop this far (or climbing up) fires the jetpack (not in calm)
JET_CLIMB = 8.0
JET_ARC = 20.0
JET_PACE = 0.85  # graceful cruise speed (~75-120 px/s even across wide windows)
JET_FRAMES = (54, 240)
JET_CHANCE = 0.30  # lively idle chance to take a varied jetpack flight across the window
JET_STYLES = ("arc", "swoop", "hover", "loop")
HOVER_CHANCE = 0.28  # lively idle chance to lift off and hover suspended in mid-air
HOVER_PACE = 1.25  # smooth buoyant climb/descent speed in octant px/frame (~112 px/s)
HOVER_ASCENT = (26, 240)  # min/max frames to climb from floor to mid-air hover spot
HOVER_HOLD = (105, 195)  # 3.5 to 6.5 s suspended mid-air on steady thrusters
HOVER_DESCENT = (28, 240)  # min/max frames to cruise from hover spot down to landing floor
FOLLOW_FRAMES = 320  # ~10.5 s of interactive jetpack follow-cursor flight
TRICK_HOLD = 108  # ~3.6 s sweeping aerobatic jetpack show
PET_FRAMES = 46  # ~1.5 s happy head-petting reaction
DANGLE_FRAMES = (95, 165)  # ~3.2 to 5.5 s sitting & dangling legs off an elevated ledge
DANGLE_CHANCE = 0.14  # lively idle chance on an elevated floor to dangle legs off the edge
WALL_SQUASH_FRAMES = 6  # frames of cartoon wall/ceiling impact squash during a fling
GRAVITY = 0.18  # octant pixels a frame, a frame: a drop falls slow at first and faster on (no faster than FALL_MOST)
FALL_MOST = 4.0
FALL_SLIDE = 1.5  # octant pixels a frame it drifts across while falling, onto its floor's span
FLING_MIN = 1.35  # octant px/frame release speed to launch a throw instead of a gentle drop
FLING_MAX = 8.2  # cap throw speed per frame so Bit stays lively and readable
FLING_GRAVITY = 0.20
FLING_DRAG = 0.992
FLING_WALL_BOUNCE = 0.62
FLING_FLOOR_BOUNCE = 0.42
FLING_FLOOR_MIN = 2.6  # downward impact speed needed to skip-bounce once off a floor
FLING_WINDOW_S = 0.12  # rolling time window for estimating mouse throw velocity
FLING_MIN_SPAN_S = 0.010  # minimum real drag span so instant synthetic jumps drop cleanly
FLING_STALE_S = 0.08  # pausing still longer than this before releasing drops gently
QUIPS: dict[str, tuple[str, ...]] = {
    "pet": ("♡", "hehe!", "♪"),
    "bonk": ("boing!", "whoa!", "oof!"),
    "catch": ("woohoo!", "liftoff!"),
    "trick": ("wee!", "zoom!"),
    "follow": ("on it!", "zoom!"),
    "wake": ("yawn...", "awake!"),
    "mail": ("Mail for {to}!", "Express, to {to}!", "Off to {to} it goes!"),
    "mail_all": ("Hear ye!", "To everyone!"),
    "mail_rush": ("So much mail!", "Where do I look?"),
}
# Messages flying in the space (Pet.mail): what Bit does about one, at most this often (seconds).
MAIL_GAPS = {"rush": 60.0, "all": 20.0, "cross": 60.0, "you": 8.0}
MAIL_RUSH = (5, 10.0)  # this many messages in this many seconds make it dizzy
MAIL_ALL = 3  # one sender's messages at once, from this many on: to everyone
MAIL_FLY = 0.25  # of the times it is glad of one between teams, how often it flies after it
MAIL_EYES_MS = 80  # its eyes go after a message this often...
MAIL_EYES_MOST = 3.0  # ...for this many seconds at the most
PLANS = ("cheer", "ask", "call")  # the news Bit runs for, the one that comes first last
AIR = ("held", "hop", "hover", "fall", "fling")  # off its floor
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


def questions(sessions: Iterable[Session], hidden: Iterable[str] = ()) -> dict[str, str]:
    """The open sessions in sight with a question on their screen for you: session id -> the question, in short."""
    out_of_sight = set(hidden)
    return {s.session_id: s.asks for s in sessions if s.asks and not at_limit(s) and s.session_id not in out_of_sight}


def question_words(who: str, asks: str) -> str:
    """'api asks: Auth method? (+2)', 'api: plan ready, your OK?'; 'api asks you something' when the question's own
    words cannot be read (NO_WORDS)."""
    if asks == NO_WORDS:
        return f"{who} asks you something"
    if asks == PLAN_READY:
        return f"{who}: plan ready, your OK?"
    first, plus, more = asks.rpartition(" +")
    if not (plus and more.isdigit()):
        first, more = asks, ""
    return f"{who} asks: {first.rstrip('? ')}?" + (f" (+{more})" if more else "")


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
        self.asking = 0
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
        self.land_impact = 1.0  # scales landing squash & dust intensity (drops, throws, landings)
        self.drag_swing = 0.0  # spring-damper horizontal pendulum angle while dragged
        self.drag_swing_vel = 0.0  # angular velocity for natural overshoot & settle
        self.drag_lift = 0.0  # vertical drag inertia (moving up stretches, down floats arms)
        self.drag_lift_vel = 0.0
        self.drag_shake = 0.0  # rapid back-and-forth shake meter -> cute dizzy/giggly reaction
        self._last_pull_dir = 0
        self.fling_vx = 0.0  # ballistic throw velocity in octant px/frame
        self.fling_vy = 0.0
        self.fling_angle = 0.0  # tumble rotation angle in degrees
        self.fling_spin = 0.0  # angular velocity in degrees/frame
        self.fling_bounces = 0
        self.fling_caught = False  # upward toss eligible to ignite jetpack into mid-air hover
        self.hover_start: Spot = (0.0, 0.0)
        self.hover_spot: Spot = (0.0, 0.0)  # mid-air suspended hover anchor
        self.hover_end: tuple[Spot, str] | None = None  # (landing_spot, ledge_name) after hover
        self.hover_phase: tuple[int, int, int] = (26, 140, 34)  # (ascent, hold, descent) frames
        self.hover_drift: tuple[float, float] = (8.0, 3.0)  # gentle sky-patrol figure-8 amplitude
        self.hover_from_air = False
        self.hover_spin = 0  # playful click-triggered mid-air twirl frames
        self.hover_trick = ""  # "", "figure8", or "barrel" aerobatic jetpack show
        self.hover_follow = False  # true while steering alongside the mouse cursor
        self.follow_target: Spot | None = None  # live cursor anchor in octant coords
        self.hover_heart = 0  # frames of happy heart reaction if petted while hovering
        self.hover_zoom = 1.0  # >1.0 when Bit flies close up to the screen (e.g. update announcement)
        self.hover_zoom_from = 1.0  # <1.0 when Bit flies in from deep space (e.g. 0.14 -> 2.65)
        self.hover_space_entry = False  # true during deep-space 3D perspective approach
        self.hover_sky_landing = False  # true during smooth loading-sky -> ledge landing glide
        self.wall_squash = 0  # frames of directional squash right after a wall/ceiling bonk
        self.wall_dir: tuple[int, int] = (0, 0)
        self.skid_vx = 0.0  # brief floor slide after landing from a fast sideways throw
        self.vel_x = 0.0  # last frame motion in octant px (aligns lean & exhaust)
        self.vel_y = 0.0
        self.air_lean = 0.0  # spring-smoothed aerodynamic bank angle (-24..+24 deg) while gliding/falling
        self.fall_origin_y = 0.0  # starting height of a drop (detects tall drops for wind & brace flare)
        self.fall_flare = False  # true during last-instant emergency jetpack cushion flare before touchdown
        self.fx_events: list[tuple[str, float, float, float, float]] = []  # world-space bursts for Pet.step()
        self.quip_event = ""  # short optional reaction bubble cue consumed by Pet.step()
        self.landed_place: tuple[str, float] | None = None  # set when a throw settles so Pet persists bit_on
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
            extra = 24 if chosen == "hover" else (12 if chosen == "loop" else 0)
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

    def start_hover(
        self,
        wide: float,
        high: float,
        air_spot: Spot | None = None,
        dest: tuple[Spot, str] | None = None,
        hold_frames: int | None = None,
        from_air: bool = False,
        asc_frames: int | None = None,
        zoom_to: float = 1.0,
        zoom_from: float = 1.0,
        start_spot: Spot | None = None,
    ) -> bool:
        """Blast off with the jetpack and suspend in mid-air for several seconds before smoothly landing."""
        if self.calm or high < 18.0:
            return False
        roomy = [ledge for ledge in self.ledges if not ledge.slim]
        if not roomy:
            return False
        origin = self.on or ""
        if air_spot is None:
            min_x = min(wide * 0.14, max(0.0, wide - 1.0))
            max_x = max(min_x, wide * 0.86)
            min_y = max(3.0, high * 0.16)
            max_y = max(min_y + 2.0, min(high - 16.0, high * 0.56))
            # Pick a comfortable scenic radius around Bit so takeoff feels floaty instead of sprinting across the monitor
            reach = min(max(32.0, wide * 0.32), 110.0)
            span_lo = max(min_x, self.x - reach)
            span_hi = min(max_x, self.x + reach)
            hx = self.rng.uniform(span_lo, span_hi) if span_hi > span_lo else (min_x + max_x) * 0.5
            hy = self.rng.uniform(min_y, max_y)
            air_spot = (clamp(hx, wide), clamp(hy, high))
        if dest is None:
            others = [ledge for ledge in roomy if ledge.name != origin]
            pool = others if (others and self.rng.random() < 0.70) else roomy
            weights = [
                max(12.0, l.right - l.left) * (0.3 if l.name == self.last_flight_from and len(pool) > 1 else 1.0)
                for l in pool
            ]
            pick_w = self.rng.uniform(0.0, sum(weights))
            target_ledge = pool[-1]
            acc = 0.0
            for ledge, weight in zip(pool, weights):
                acc += weight
                if pick_w <= acc:
                    target_ledge = ledge
                    break
            if target_ledge.name == origin and target_ledge.right - target_ledge.left >= 24.0:
                on_left = target_ledge.along(self.x) < 0.5
                tx = target_ledge.at(self.rng.uniform(0.60, 0.88) if on_left else self.rng.uniform(0.12, 0.40))
            else:
                tx = target_ledge.at(self.rng.uniform(0.15, 0.85))
            dest = ((tx, target_ledge.y), target_ledge.name)
        asc_dist = math.dist((self.x, self.y), air_spot)
        desc_dist = math.dist(air_spot, dest[0])
        if asc_frames is not None:
            asc = max(12, asc_frames)
        else:
            asc = (max(14, min(HOVER_ASCENT[1], round(asc_dist / HOVER_PACE)))
                   if from_air else max(HOVER_ASCENT[0], min(HOVER_ASCENT[1], 8 + round(asc_dist / HOVER_PACE))))
        hold = hold_frames if hold_frames is not None else self.rng.randint(*HOVER_HOLD)
        desc = max(HOVER_DESCENT[0], min(HOVER_DESCENT[1], round(desc_dist / HOVER_PACE)))
        self.start("hover", asc + hold + desc)
        self.jetpack = True
        self.on = None
        if start_spot is not None:
            self.x, self.y = clamp(start_spot[0], wide), clamp(start_spot[1], high)
        self.hover_start = (self.x, self.y)
        self.hover_spot = air_spot
        self.hover_end = dest
        self.hover_phase = (asc, hold, desc)
        self.hover_from_air = from_air or (start_spot is not None)
        self.hover_spin = 0
        self.hover_trick = ""
        self.hover_follow = False
        self.follow_target = None
        self.hover_heart = 0
        self.hover_zoom = max(1.0, zoom_to)
        self.hover_zoom_from = max(0.08, zoom_from)
        self.hover_space_entry = start_spot is not None and (self.hover_zoom_from < 0.85 or self.hover_zoom > 1.3)
        self.hover_sky_landing = False
        if asc_frames is not None:
            amp_x, amp_y = 2.5, 1.8  # stay centered right under a speech bubble
        else:
            amp_x = min(self.rng.uniform(6.0, 14.0), max(2.0, min(air_spot[0], max(0.0, wide - air_spot[0])) * 0.75))
            amp_y = min(self.rng.uniform(2.0, 4.5), max(1.0, min(air_spot[1], max(0.0, high - air_spot[1])) * 0.5))
        self.hover_drift = (amp_x, amp_y)
        self.face(air_spot[0] - self.x)
        if not from_air or self.hover_space_entry:
            self.fx_events.append(("ring", self.x, self.y, 0.0, 0.0))
        if origin:
            self.last_flight_from = origin
        return True

    def start_trick(self, wide: float, high: float) -> bool:
        """Sweeping aerobatic jetpack show: figure-8 sky patrol + 360-degree barrel roll with sparkles."""
        if self.calm or high < 18.0:
            return False
        cx = clamp(self.x + max(-70.0, min(70.0, wide * 0.5 - self.x)), wide)
        cy = clamp(max(6.0, high * 0.34), high)
        if not self.start_hover(wide, high, air_spot=(cx, cy), hold_frames=TRICK_HOLD,
                                from_air=self.action == "hover"):
            return False
        self.hover_trick = self.rng.choice(("figure8", "barrel"))
        amp_x = max(10.0, min(wide * 0.24, 28.0))
        amp_y = max(4.0, min(high * 0.12, 10.0))
        self.hover_drift = (amp_x, amp_y)
        self.quip_event = "trick"
        return True

    def start_follow(self, wide: float, high: float, target: Spot) -> bool:
        """Interactive jetpack follow-cursor mode: smoothly flies beside the user's pointer and hovers."""
        if self.calm or high < 16.0:
            return False
        safe_spot = (clamp(target[0], wide), clamp(target[1], high))
        lift_spot = (clamp(self.x, wide), clamp(max(4.0, self.y - 16.0), high))
        asc = 10 if self.action == "hover" else 18
        desc = HOVER_DESCENT[0]
        hold = max(60, FOLLOW_FRAMES - asc - desc)
        if not self.start_hover(wide, high, air_spot=lift_spot, hold_frames=hold,
                                from_air=self.action == "hover"):
            return False
        self.hover_phase = (asc, hold, desc)
        self.left = asc + hold + desc
        self.hover_follow = True
        self.follow_target = safe_spot
        self.quip_event = "follow"
        return True

    def _begin_hover_descent(self) -> None:
        """Transition smoothly from mid-air hover into distance-paced landing descent."""
        asc, hold, _old_desc = self.hover_phase
        self.hover_spot = (self.x, self.y)
        target_ledge = next((l for l in self.ledges if self.hover_end is not None and l.name == self.hover_end[1]), None)
        if target_ledge is None:
            target_ledge = self.under(self.x, self.y)
        if target_ledge is not None:
            tx = target_ledge.holds(self.hover_end[0][0] if self.hover_end is not None else self.x)
            self.hover_end = ((tx, target_ledge.y), target_ledge.name)
            dist = math.dist(self.hover_spot, (tx, target_ledge.y))
        else:
            dist = 30.0
        desc = max(HOVER_DESCENT[0], min(HOVER_DESCENT[1], round(dist / HOVER_PACE)))
        self.hover_phase = (asc, hold, desc)
        self.beat = asc + hold
        self.left = desc

    def stop_follow(self) -> None:
        """Gracefully end follow-cursor mode and fly down to the nearest roomy floor."""
        if self.action == "hover" and self.hover_follow:
            self.hover_follow = False
            asc, hold, _desc = self.hover_phase
            if self.beat < asc + hold:
                self._begin_hover_descent()

    def fly_to_spot(self, wide: float, high: float, spot: Spot, hold_frames: int = 135,
                    asc_frames: int | None = None, zoom_to: float = 1.0,
                    from_space: bool = False, start_spot: Spot | None = None,
                    zoom_from: float | None = None) -> bool:
        """Jetpack directly to a chosen mid-air spot (either from an explicit handoff coordinate,
        from deep space with 3D 1/z perspective, or from Bit's current ledge)."""
        if self.calm or high < 16.0:
            return False
        safe_spot = (clamp(spot[0], wide), clamp(spot[1], high))
        if start_spot is not None:
            launch_spot: Spot | None = (clamp(start_spot[0], wide), clamp(start_spot[1], high))
            from_scale = zoom_from if zoom_from is not None else 1.05
            asc = asc_frames or 26
        elif from_space:
            launch_spot = (clamp(wide * 0.55, wide), clamp(max(6.0, high * 0.14), high))
            from_scale = zoom_from if zoom_from is not None else 0.14
            asc = asc_frames or 34
        else:
            launch_spot = None
            from_scale = zoom_from if zoom_from is not None else 1.0
            asc = asc_frames
        return self.start_hover(
            wide, high, air_spot=safe_spot, hold_frames=hold_frames,
            from_air=self.action == "hover" or start_spot is not None,
            asc_frames=asc,
            zoom_to=zoom_to,
            zoom_from=from_scale,
            start_spot=launch_spot,
        )

    def land_from_sky(self, wide: float, high: float, start_spot: Spot, zoom_from: float = 0.8) -> bool:
        """Seamlessly break out of the distant loading acrobatics when no update is waiting:
        glide smoothly down from start_spot (scaling zoom_from -> 1.0) onto Bit's saved/home ledge."""
        if self.calm or high < 16.0:
            return False
        roomy = [ledge for ledge in self.ledges if not ledge.slim] or list(self.ledges)
        if not roomy:
            return False
        sx = clamp(start_spot[0], wide)
        sy = clamp(start_spot[1], high)
        # Preserve Bit's saved/home ledge & spot chosen by settle_in() when available
        home_ledge = next((l for l in self.ledges if self.on is not None and l.name == self.on), None)
        if home_ledge is not None:
            tx = home_ledge.holds(self.x)
            dest: tuple[Spot, str] = ((tx, home_ledge.y), home_ledge.name)
        else:
            target_ledge = min(
                roomy,
                key=lambda l: abs(l.holds(sx) - sx) * 0.85 + abs(l.y - high) * 0.25 - min(40.0, l.right - l.left) * 0.15,
            )
            tx = target_ledge.holds(sx)
            dest = ((tx, target_ledge.y), target_ledge.name)
        dist = math.dist((sx, sy), dest[0])
        desc = max(22, min(34, round(dist / 3.4)))
        self.start("hover", desc)
        self.jetpack = True
        self.on = None
        self.x, self.y = sx, sy
        self.hover_start = (sx, sy)
        self.hover_spot = (sx, sy)
        self.hover_end = dest
        self.hover_phase = (0, 0, desc)
        self.hover_from_air = True
        self.hover_zoom = 1.0
        self.hover_zoom_from = max(0.25, min(1.3, zoom_from))
        self.hover_space_entry = False
        self.hover_sky_landing = True
        self.face(tx - sx)
        return True

    def scale(self) -> float:
        """Visual close-up scale (1.0 normally; 1/z perspective fly-in from deep space, or smooth
        ease into 1.0 when gliding down from the distant loading sky)."""
        if self.action != "hover":
            return 1.0
        asc, hold, desc = self.hover_phase
        if self.hover_sky_landing:
            u = min(1.0, max(0.0, (self.beat - asc - hold) / max(1, desc)))
            return self.hover_zoom_from + (1.0 - self.hover_zoom_from) * bitmoves.ease(u)
        if self.hover_zoom <= 1.01 and self.hover_zoom_from >= 0.99:
            return 1.0
        if self.beat < asc:
            u = min(1.0, max(0.0, self.beat / max(1, asc)))
            if self.hover_space_entry:
                # True 3D perspective 1/z curve: starts tiny far in deep space, accelerates up to the glass!
                z0 = 1.0 / self.hover_zoom_from
                z1 = 1.0 / self.hover_zoom
                z = z0 + (z1 - z0) * bitmoves.ease(u)
                return 1.0 / max(0.1, z)
            return self.hover_zoom_from + (self.hover_zoom - self.hover_zoom_from) * (1.0 - (1.0 - u) ** 3)
        if self.beat < asc + hold:
            # Subtle retro-brake overshoot right as Bit arrives into closeup (settles cleanly in 8 frames)
            if (self.hover_space_entry or self.hover_zoom > 1.3) and (self.beat - asc) < 8:
                t_b = (self.beat - asc) / 8.0
                return self.hover_zoom + math.sin(math.pi * t_b) * 0.12
            return self.hover_zoom
        u = min(1.0, max(0.0, (self.beat - asc - hold) / max(1, desc)))
        return self.hover_zoom - (self.hover_zoom - 1.0) * bitmoves.ease(u)

    def in_closeup(self) -> bool:
        """True while Bit is flying into or holding an interactive closeup announcement (e.g. update)."""
        return self.action == "hover" and self.hover_zoom > 1.3

    def arrived_at_hover(self) -> bool:
        """True once Bit finishes its jetpack ascent and has reached its mid-air hover spot."""
        return self.action == "hover" and self.beat >= self.hover_phase[0]

    def petted(self) -> bool:
        """Gentle head-petting reaction: heart eyes, blush, cozy tilt & floating hearts (even while hovering!)."""
        if self.calm:
            return False
        if self.action == "hover":
            self.hover_heart = PET_FRAMES
            self.fx_events.append(("heart", self.x, self.y, 0.0, -1.0))
            self.quip_event = "pet"
            return True
        if self.action in AIR:
            return False
        self.start("petted", PET_FRAMES)
        self.look("heart", PET_FRAMES)
        self.fx_events.append(("heart", self.x, self.y, 0.0, -1.0))
        self.quip_event = "pet"
        return True

    def dangle(self) -> None:
        """Sit casually and swing both feet off the ledge edge."""
        self.start("dangle", self.rng.randint(*DANGLE_FRAMES))
        self.look("happy", 30)

    def fling(self, vx: float, vy: float) -> None:
        """Thrown with the mouse: ballistic arc with wall/ceiling/floor bounces and upward-toss jetpack catch."""
        if self.calm:
            self.drop_down()
            return
        speed = math.hypot(vx, vy)
        if speed > FLING_MAX:
            scale = FLING_MAX / speed
            vx, vy = vx * scale, vy * scale
        self.start("fling", RUN)
        self.on = None
        self.fling_vx = vx
        self.fling_vy = vy
        self.fling_angle = 0.0
        self.fling_spin = max(-22.0, min(22.0, vx * 3.8))
        self.fling_bounces = 0
        self.fling_caught = (vy <= -2.8 and abs(vx) <= 2.4)
        self.face(vx)
        self.look("surprised" if speed >= 3.2 else "wide", 30)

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
        self.fall_origin_y, self.fall_flare = self.y, False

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
        ground, a blink, landing bounce, floor skid, or the antenna still swinging."""
        return (self.action not in STILL or self.blending() or self.height > 0 or self.velocity != 0
                or self.eyes_left > 0 or self.land_bounce > 0 or abs(self.skid_vx) > 0.05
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
        if action not in ("hop", "hover"):
            self.jetpack = False
        if action != "fall":
            self.fall_flare = False
        if action != "hover":
            self.hover_end = None
            self.hover_spin = 0
            self.hover_trick = ""
            self.hover_follow = False
            self.follow_target = None
            self.hover_heart = 0
            self.hover_zoom = 1.0
            self.hover_zoom_from = 1.0
            self.hover_space_entry = False
            self.hover_sky_landing = False
        if action != "fling":
            self.fling_vx = self.fling_vy = self.fling_spin = self.fling_angle = 0.0
            self.fling_bounces = 0
            self.fling_caught = False
            self.wall_squash = 0
            self.wall_dir = (0, 0)
        if action != REST:
            self.skid_vx = 0.0
        if action != "held":
            self.drag_swing = self.drag_swing_vel = 0.0
            self.drag_lift = self.drag_lift_vel = 0.0
            self.drag_shake = 0.0
            self._last_pull_dir = 0
        self.action, self.left, self.beat = action, frames, 0
        self.land_bounce = 0
        if action != "fall":
            self.fall_flare = False
        if action != "hover":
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

    def set_mood(self, working: int, waiting: int, asking: int = 0) -> bool:
        """working: sessions at work; waiting: sessions that need you to go on (a permission); asking: those with
        a question for you, no reason to call (ask). A first one waiting: a call at once (not
        while held in the hand); none any more: the call ends, and a run to call is off (Bit stands, and wanders
        on from there). Whether anything changed (news: it wakes Bit)."""
        news = (working, waiting, asking) != (self.working, self.waiting, self.asking)
        first = waiting and not self.waiting
        self.working, self.waiting, self.asking = working, waiting, asking
        if first and not self.planned and self.action != "held" and not self.in_closeup():  # planned: it calls where it walks to
            if self.hover_sky_landing:
                self.then = "call"
            else:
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

    def _air_land_then(self, then: str) -> bool:
        """If Bit is currently off-floor (e.g. hovering mid-air) when asked to call or cheer, fly straight down
        onto the nearest roomy floor first instead of doing a ground move in thin air."""
        if self.on is not None or not self.ledges:
            return False
        roomy = [ledge for ledge in self.ledges if not ledge.slim] or list(self.ledges)
        here = (self.x, self.y)
        best = min(roomy, key=lambda ledge: math.dist((ledge.holds(self.x), ledge.y), here))
        self.run_to((best.holds(self.x), best.y), then)
        return True

    def call(self) -> None:
        """A call: its arms up, waved (pointing, bouncing: each call another way) and down, eyes wide."""
        if self.in_closeup():
            return
        if self.go_wide("call") or self._air_land_then("call"):
            return
        self.start("call", CALL_FOR)
        self.look("alarm", CALL_FOR)

    def ask(self) -> None:
        """A session's question: curious, the head to one side and to the other, a question mark over it."""
        if not self.in_closeup() and not self._air_land_then("ask"):
            self.start("ask", bitmoves.TRAITS["ask"].frames[0])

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
        # Joyful jetpack moves: extended mid-air hovering, aerobatics, or cross-panel flights (gated by HOP_CHANCE > 0)
        if not self.calm and HOP_CHANCE > 0 and here is not None and here.name and not self.slim():
            roll = self.rng.random()
            if high >= 20.0 and roll < HOVER_CHANCE:
                if self.rng.random() < 0.22 and self.start_trick(wide, high):
                    return
                if self.start_hover(wide, high):
                    return
            others = [ledge for ledge in self.ledges if ledge.name != here.name and not ledge.slim]
            same_wide = bool(others) and (here.right - here.left >= 55.0)
            if others and roll < HOVER_CHANCE + JET_CHANCE:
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
        # On an elevated roomy floor while idle, occasionally sit & dangle legs over the edge
        if (not self.calm and not self.working and here is not None and here.name and not self.slim()
                and here.y < high - 12.0 and self.rng.random() < DANGLE_CHANCE):
            self.dangle()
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
        along it. Starting from mid-air (hover/flight): fly directly to goal with the jetpack."""
        if self.drowsy():
            self.eyes, self.eyes_left = "normal", 0
        here, there = self.ledge(), self.ledge_at(goal)
        ahead = None
        if here is None and there is not None:
            self.goal, self.then, self.ahead, self.pace = None, then, goal, pace
            self.hop_to(goal, there.name, jetpack=not self.calm)
            return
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
        """Where a run went: a call (a session needs you), a look at its question, a card's picture caught, put down at its card, a
        cheer; or standing. On its way to another floor: the hop onto it."""
        there = self.ledge_at(self.ahead) if self.ahead is not None else None
        if there is not None:
            self.goal = None
            self.hop_to((there.holds(self.x), there.y), there.name)
            return
        then, self.goal, self.then, self.ahead = self.then, None, REST, None
        if then == "call":
            self.call()
        elif then == "ask":
            self.ask()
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
        if self.go_wide("cheer") or self._air_land_then("cheer"):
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
        self.drag_swing = self.drag_swing_vel = 0.0
        self.drag_lift = self.drag_lift_vel = 0.0
        self.drag_shake = 0.0
        self._last_pull_dir = 0
        self.look("happy", 0)

    def pull(self, dx: float, dy: float = 0.0) -> None:
        """2D drag motion in octant pixels: feeds the spring-damper pendulum dangle, vertical inertia, and
        playful shake detection while held."""
        if self.action == "held" and not self.calm:
            impulse = max(-24.0, min(24.0, -dx * 2.5))
            self.drag_swing_vel += (impulse - self.drag_swing) * 0.42
            self.drag_swing = max(-24.0, min(24.0, self.drag_swing + self.drag_swing_vel * 0.55))
            v_imp = max(-14.0, min(14.0, dy * 1.8))
            self.drag_lift_vel += (v_imp - self.drag_lift) * 0.40
            self.drag_lift = max(-14.0, min(14.0, self.drag_lift + self.drag_lift_vel * 0.50))
            if abs(dx) >= 2.2:
                sign = 1 if dx > 0 else -1
                if self._last_pull_dir and sign != self._last_pull_dir:
                    self.drag_shake = min(3.5, self.drag_shake + 1.0)
                self._last_pull_dir = sign

    def land(self, impact: float = 1.0) -> None:
        """Down on its floor: standing, landing squash & antenna wobble, eyes open."""
        self.rest()
        self.eyes, self.eyes_left = "normal", 0
        self.drag_swing = self.drag_swing_vel = 0.0
        self.drag_lift = self.drag_lift_vel = 0.0
        self.drag_shake = 0.0
        self.land_impact = max(0.6, min(1.6, impact))
        self.land_bounce = 0 if self.calm else LAND_FRAMES
        self.antenna_speed += round(6 * self.land_impact) * self.rng.choice((-1, 1))

    def doze(self) -> None:
        self.start("yawn", bitmoves.TRAITS["yawn"].frames[0])

    def rouse(self) -> None:
        """Woken from a doze: a start, and up."""
        self.start("wake", bitmoves.TRAITS["wake"].frames[0])
        self.jumps_left = 1
        self.look("alarm", 8)

    def click(self, now: float) -> None:
        """Clicked: awake if drowsy, cheerful mid-air twirl/descent if hovering, else a hop or dizzy."""
        if self.drowsy():
            self.rouse()
            return
        if self.action == "hover":
            self.clicks = [t for t in self.clicks if now - t < CLICK_S] + [now]
            asc, hold, _desc = self.hover_phase
            if len(self.clicks) >= 2:
                self.clicks = []
                if self.beat < asc + hold:
                    self._begin_hover_descent()
                self.look("happy", 24)
            else:
                self.hover_spin = 18
                self.look("star", 20)
                self.fx_events.append(("spark", self.x, self.y, 0.0, 0.0))
            return
        if self.action in ("hop", "fall", "fling"):
            self.look("happy", 16)
            self.antenna_speed += 6 * self.rng.choice((-1, 1))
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

    def _hover_landed(self) -> None:
        """End of an extended jetpack hover: settle onto the chosen floor (or fall if it vanished)."""
        pending_then = self.then if self.hover_sky_landing else None
        dest, self.hover_end, self.jetpack = self.hover_end, None, False
        self.hover_sky_landing = False
        if dest is not None:
            (tx, _ty), name = dest
            ledge = next((l for l in self.ledges if l.name == name), None)
            if ledge is not None:
                self.x, self.y, self.on = ledge.holds(tx), ledge.y, ledge.name
                if not self.calm:
                    self.fx_events.append(("floor", self.x, self.y, 0.0, -1.0))
                if pending_then == "call" and self.waiting:
                    self.call()
                else:
                    self.land(impact=0.9)
                return
        self.drop_down()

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
        elif self.action == "hover":
            self._hover_landed()
        else:
            if self.action == "call":
                self.calls += 1  # the next call goes another way (bitmoves.CALLS)
            self.rest()

    def _step_hover(self, wide: float, high: float) -> None:
        """One frame of extended mid-air jetpack hovering: smooth climb, multi-second buoyant drift, follow-cursor
        steering, or aerobatic figure-8 show, followed by a soft retro-braked landing."""
        asc, hold, desc = self.hover_phase
        prev_x, prev_y = self.x, self.y
        if self.hover_heart > 0:
            self.hover_heart -= 1
        if self.beat <= asc:
            x0, y0 = self.hover_start
            x1, y1 = self.hover_spot
            if not self.hover_from_air and self.beat <= 6:
                u = 0.0
            else:
                start_b = 0 if self.hover_from_air else 6
                raw_u = min(1.0, (self.beat - start_b) / max(1, asc - start_b))
                u = bitmoves.ease(raw_u)
            if self.hover_space_entry:
                # Graceful cosmic swoop curving forward with zero velocity snap at start or arrival
                swoop_amp = 7.0 if self.hover_zoom_from >= 0.4 else 14.0
                swoop_x = math.sin(math.pi * u) * swoop_amp
                arc = math.sin(math.pi * u) * 4.5
                self.x = clamp(x0 + (x1 - x0) * u + swoop_x, wide)
                self.y = clamp(y0 + (y1 - y0) * u - arc, high)
                if self.beat == asc:
                    self.fx_events.append(("ring", self.x, self.y, 0.0, 0.0))
            else:
                arc = 0.0 if self.hover_from_air else math.sin(math.pi * u) * 7.0
                self.x = clamp(x0 + (x1 - x0) * u, wide)
                self.y = clamp(y0 + (y1 - y0) * u - arc, high)
        elif self.beat <= asc + hold:
            elapsed = self.beat - asc
            if self.hover_follow and self.follow_target is not None:
                tx = clamp(self.follow_target[0], wide)
                ty = clamp(self.follow_target[1], high)
                bob_y = math.sin(elapsed * 0.16) * 1.15
                dx, dy = tx - self.x, (ty + bob_y) - self.y
                dist = math.hypot(dx, dy)
                if dist > 0.25:
                    pull = min(1.55, dist * 0.09)
                    self.x = clamp(self.x + dx / dist * pull, wide)
                    self.y = clamp(self.y + dy / dist * pull, high)
                if self.beat == asc + hold:
                    self._begin_hover_descent()
            elif self.hover_trick:
                fade_in = min(1.0, elapsed / 16.0)
                fade_out = min(1.0, (asc + hold - self.beat) / 16.0)
                env = min(fade_in, fade_out)
                phase = elapsed * 0.055
                drift_x = math.sin(phase) * self.hover_drift[0] * env
                drift_y = math.sin(phase * 2.0) * self.hover_drift[1] * env
                self.x = clamp(self.hover_spot[0] + drift_x, wide)
                self.y = clamp(self.hover_spot[1] + drift_y, high)
                if self.hover_trick == "barrel" and elapsed in (26, 68) and self.hover_spin == 0:
                    self.hover_spin = 20
                    self.fx_events.append(("ring", self.x, self.y, 0.0, 0.0))
                if self.beat == asc + hold:
                    self._begin_hover_descent()
            else:
                fade_in = min(1.0, elapsed / 18.0)
                fade_out = min(1.0, (asc + hold - self.beat) / 18.0)
                env = min(fade_in, fade_out)
                phase = elapsed * 0.044
                # Organic weightless figure-8 breeze + dual-harmonic buoyant air-cushion swell
                drift_x = math.sin(phase) * self.hover_drift[0] * env
                swell_y = (math.sin(elapsed * 0.085) * 2.0 + math.sin(elapsed * 0.19) * 0.7) * env
                drift_y = math.sin(phase * 2.0) * self.hover_drift[1] * env + swell_y
                self.x = clamp(self.hover_spot[0] + drift_x, wide)
                self.y = clamp(self.hover_spot[1] + drift_y, high)
                # Occasional spontaneous joyful mid-air twirl on long normal hovers (never during closeups)
                if (not self.in_closeup() and hold >= 120 and elapsed == 92
                        and self.hover_spin == 0 and self.hover_heart == 0):
                    self.hover_spin = 18
                    self.fx_events.append(("ring", self.x, self.y, 0.0, 0.0))
            if self.hover_spin > 0:
                self.hover_spin -= 1
        else:
            dest = self.hover_end
            target_ledge = next((l for l in self.ledges if dest is not None and l.name == dest[1]), None)
            if target_ledge is None:
                target_ledge = self.under(self.x, self.y)
                if target_ledge is not None:
                    self.hover_end = ((target_ledge.holds(self.x), target_ledge.y), target_ledge.name)
            if target_ledge is not None and self.hover_end is not None:
                tx, ty = target_ledge.holds(self.hover_end[0][0]), target_ledge.y
                self.hover_end = ((tx, ty), target_ledge.name)
                du = min(1.0, (self.beat - asc - hold) / max(1, desc))
                prog = bitmoves.ease(du)
                span = math.hypot(tx - self.hover_spot[0], ty - self.hover_spot[1])
                lift_curve = math.sin(math.pi * du) * max(5.0, min(11.5, span * 0.14))
                # Gentle aerodynamic S-bank flare on long glides
                sway_amp = max(-6.5, min(6.5, (tx - self.hover_spot[0]) * 0.08))
                sway_x = math.sin(2.0 * math.pi * du) * sway_amp * (1.0 - du)
                self.x = clamp(self.hover_spot[0] + (tx - self.hover_spot[0]) * prog + sway_x, wide)
                self.y = clamp(self.hover_spot[1] + (ty - self.hover_spot[1]) * prog - lift_curve, high)
            if self.hover_spin > 0:
                self.hover_spin -= 1
        self.vel_x, self.vel_y = self.x - prev_x, self.y - prev_y
        if abs(self.vel_x) > 0.12:
            self.face(self.vel_x)

    def _step_fling(self, wide: float, high: float) -> None:
        """One frame of ballistic mouse throw: gravity, drag, wall/ceiling bonks, playful floor skip & landing."""
        prev_y = self.y
        self.fling_vy += FLING_GRAVITY
        self.fling_vx *= FLING_DRAG
        self.fling_vy *= FLING_DRAG
        self.x += self.fling_vx
        self.y += self.fling_vy
        self.vel_x, self.vel_y = self.fling_vx, self.fling_vy
        self.fling_angle = (self.fling_angle + self.fling_spin) % 360.0
        self.fling_spin *= 0.985
        self.face(self.fling_vx)

        # Upward toss apex -> playful jetpack catch right into a mid-air hover!
        if (self.fling_caught and self.fling_vy >= -0.25 and self.y <= high - 18.0
                and not self.calm and self.ledges):
            self.fling_caught = False
            self.fx_events.append(("burst", self.x, self.y, 0.0, 0.0))
            self.fx_events.append(("ring", self.x, self.y, 0.0, 0.0))
            if self.start_hover(wide, high, air_spot=(clamp(self.x, wide), max(4.0, self.y)), from_air=True):
                self.look("star", 24)
                self.quip_event = "catch"
                return

        if self.x <= 0.0 and self.fling_vx < 0.0:
            impact_v = abs(self.fling_vx)
            self.x = 0.0
            self.fling_vx = -self.fling_vx * FLING_WALL_BOUNCE
            self.fling_spin = -self.fling_spin * 0.7
            self.fling_bounces += 1
            self.wall_squash = WALL_SQUASH_FRAMES
            self.wall_dir = (1, 0)
            self.face(self.fling_vx)
            self.antenna_speed += 9.0
            self.look("dizzy" if self.fling_bounces >= 2 else "surprised", 18)
            self.fx_events.append(("wall", self.x, self.y, 1.0, 0.0))
            if self.fling_bounces == 1 and impact_v >= 2.2:
                self.quip_event = "bonk"
        elif self.x >= wide and self.fling_vx > 0.0:
            impact_v = abs(self.fling_vx)
            self.x = wide
            self.fling_vx = -self.fling_vx * FLING_WALL_BOUNCE
            self.fling_spin = -self.fling_spin * 0.7
            self.fling_bounces += 1
            self.wall_squash = WALL_SQUASH_FRAMES
            self.wall_dir = (-1, 0)
            self.face(self.fling_vx)
            self.antenna_speed -= 9.0
            self.look("dizzy" if self.fling_bounces >= 2 else "surprised", 18)
            self.fx_events.append(("wall", self.x, self.y, -1.0, 0.0))
            if self.fling_bounces == 1 and impact_v >= 2.2:
                self.quip_event = "bonk"

        if self.y <= 0.0 and self.fling_vy < 0.0:
            self.y = 0.0
            self.fling_vy = -self.fling_vy * 0.50
            self.fling_vx *= 0.85
            self.fling_bounces += 1
            self.fling_caught = False
            self.wall_squash = WALL_SQUASH_FRAMES
            self.wall_dir = (0, 1)
            self.look("dizzy" if self.fling_bounces >= 2 else "surprised", 18)
            self.fx_events.append(("wall", self.x, self.y, 0.0, 1.0))
            if self.fling_bounces == 1:
                self.quip_event = "bonk"

        if self.fling_vy > 0.0:
            reach = SPRITE_W / 2 / OCTANT
            crossed = [
                ledge for ledge in self.ledges
                if prev_y <= ledge.y + 1e-6 and self.y >= ledge.y
                and ledge.left - reach <= self.x <= ledge.right + reach
            ]
            hit = min(crossed, key=lambda ledge: ledge.y) if crossed else None
            if hit is None and self.y >= high:
                hit = next((l for l in self.ledges if l.name == WINDOW_FLOOR), None) or self.under(self.x, high)
                if hit is None:
                    self.y = high
                    self.land(impact=min(1.6, max(0.8, self.fling_vy / 2.5)))
                    return
            if hit is not None:
                if self.fling_vy >= FLING_FLOOR_MIN and self.fling_bounces < 2 and hit.left <= self.x <= hit.right:
                    self.y = hit.y
                    self.fling_vy = -self.fling_vy * FLING_FLOOR_BOUNCE
                    self.fling_vx *= 0.65
                    self.fling_spin = max(-14.0, min(14.0, self.fling_vx * 2.5))
                    self.fling_bounces += 1
                    self.fx_events.append(("floor", self.x, self.y, 0.0, -1.0))
                    return
                impact = min(1.6, max(0.85, self.fling_vy / 2.4))
                bounces = self.fling_bounces
                skid = self.fling_vx * 0.50 if abs(self.fling_vx) >= 1.2 else 0.0
                self.x, self.y, self.on = hit.holds(self.x), hit.y, hit.name
                if hit.name:
                    self.landed_place = (hit.name, hit.along(self.x))
                self.land(impact=impact)
                if skid:
                    self.skid_vx = max(-2.0, min(2.0, skid))
                if bounces >= 2 and not self.slim():
                    self.look("dizzy", 24)
                elif bounces == 1:
                    self.look("happy", 18)
                self.fx_events.append(("floor", self.x, self.y, 0.0, -1.0))

    def advance(self, wide: float, high: float = 0.0) -> None:
        """One frame in an area of wide by high octant pixels (for Bit's top left), on its floor (the area's bottom
        while it knows of none): a run goes along it to its place, a stroll its way, turning back at its ends or
        hopping onto a floor going on past one; a hop arcs, a hover suspends, a fling bounces, a drop falls."""
        self.frame += 1
        self.beat += 1
        self.vel_x = self.vel_y = 0.0
        if self.land_bounce:
            self.land_bounce -= 1
        if self.wall_squash:
            self.wall_squash -= 1
        here = self.floor_for(wide, high) if self.action not in AIR else None
        if abs(self.skid_vx) > 0.08 and here is not None and self.action == REST:
            self.x = here.holds(self.x + self.skid_vx)
            self.skid_vx *= 0.62
            if abs(self.skid_vx) <= 0.08:
                self.skid_vx = 0.0
                if here.name:
                    self.landed_place = (here.name, here.along(self.x))
            elif abs(self.skid_vx) > 0.45:
                self.fx_events.append(("floor", self.x, self.y, 0.0, -1.0))
        if self.action not in STILL:
            self.left -= 1
            if self.left <= 0:
                self.ended()
        speed = self.speed()
        if self.action == "hop" and self.hop is not None:
            (x0, y0), (x1, y1), _ = self.hop
            prev_x, prev_y = self.x, self.y
            raw = min(1.0, self.beat / max(1, self.hop_for))
            if self.jetpack:
                # 0..0.12: ignition on pad; 0.12..1.0: styled flight curve & soft retro touchdown
                if raw < 0.12:
                    u = 0.0
                else:
                    u = min(1.0, (raw - 0.12) / 0.88)
                if self.jet_style == "hover":
                    # Fly smoothly to midpoint (0..0.28), hover suspended longer (0.28..0.72), cruise down (0.72..1.0)
                    if u < 0.28:
                        prog = 0.5 * bitmoves.ease(u / 0.28)
                    elif u < 0.72:
                        prog = 0.5 + math.sin((u - 0.28) / 0.44 * 2 * math.pi) * 0.035
                    else:
                        prog = 0.5 + 0.5 * bitmoves.ease((u - 0.72) / 0.28)
                    hover_bob = math.sin((u - 0.28) * 24.0) * 1.6 if 0.28 <= u <= 0.72 else 0.0
                    rise = JET_ARC * 1.08 + max(0.0, y0 - y1) * HOP_CLIMB
                    self.x = x0 + (x1 - x0) * prog
                    self.y = y0 + (y1 - y0) * prog - math.sin(math.pi * u) * rise + hover_bob
                elif self.jet_style == "swoop":
                    prog = bitmoves.ease(u)
                    rise = JET_ARC * 0.9 + max(0.0, y0 - y1) * HOP_CLIMB
                    wave = math.sin(2 * math.pi * u) * 5.8 * math.sin(math.pi * u)
                    self.x = x0 + (x1 - x0) * prog
                    self.y = y0 + (y1 - y0) * prog - math.sin(math.pi * u) * rise - wave
                else:  # "arc" or "loop"
                    prog = bitmoves.ease(u)
                    rise = (JET_ARC * 1.18 if self.jet_style == "loop" else JET_ARC) + max(0.0, y0 - y1) * HOP_CLIMB
                    self.x = x0 + (x1 - x0) * prog
                    self.y = y0 + (y1 - y0) * prog - math.sin(math.pi * u) * rise
            else:
                rise = HOP_ARC * (0.5 if self.calm else 1.0) + max(0.0, y0 - y1) * HOP_CLIMB
                self.x = x0 + (x1 - x0) * raw
                self.y = y0 + (y1 - y0) * raw - 4 * rise * raw * (1 - raw)
            self.vel_x, self.vel_y = self.x - prev_x, self.y - prev_y
        elif self.action == "hover":
            self._step_hover(wide, high)
        elif self.action == "fling":
            self._step_fling(wide, high)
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
            self.drag_swing_vel = (self.drag_swing_vel - self.drag_swing * 0.22) * 0.72
            self.drag_swing = max(-26.0, min(26.0, self.drag_swing + self.drag_swing_vel))
            if abs(self.drag_swing) < 0.18 and abs(self.drag_swing_vel) < 0.18:
                self.drag_swing = self.drag_swing_vel = 0.0
            self.drag_lift_vel = (self.drag_lift_vel - self.drag_lift * 0.25) * 0.72
            self.drag_lift = max(-14.0, min(14.0, self.drag_lift + self.drag_lift_vel))
            if abs(self.drag_lift) < 0.15 and abs(self.drag_lift_vel) < 0.15:
                self.drag_lift = self.drag_lift_vel = 0.0
            self.drag_shake = max(0.0, self.drag_shake - 0.045)
        target_turn = (
            self.direction * (18.0 if self.action == "carry" else 24.0)
            if self.action in ("walk", "hurry", "skip", "carry") and not self.calm else 0.0
        )
        if abs(target_turn - self.walk_turn) <= 6.0:
            self.walk_turn = target_turn
        else:
            self.walk_turn += 6.0 if target_turn > self.walk_turn else -6.0
        # Spring-damped aerodynamic banking angle while gliding, hopping, or falling
        if self.action in ("hover", "hop", "fall") and not self.calm:
            if self.action == "fall":
                target_air = max(-14.0, min(14.0, self.vel_x * 6.5 + math.sin(self.beat * 0.55) * 4.5))
            else:
                target_air = max(-24.0, min(24.0, self.vel_x * 11.5))
            self.air_lean += (target_air - self.air_lean) * 0.26
        elif abs(self.air_lean) > 0.2:
            self.air_lean *= 0.65
        else:
            self.air_lean = 0.0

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
        step_x = max(-FALL_SLIDE, min(FALL_SLIDE, across))
        self.x += step_x
        self.y += self.fall_speed
        self.vel_x, self.vel_y = step_x, self.fall_speed
        total_drop = target.y - self.fall_origin_y
        dist_left = target.y - self.y
        # Tall drop approaching touchdown: trigger a brief visual cushion jetpack flare!
        was_flare = self.fall_flare
        self.fall_flare = (not self.calm and total_drop >= 22.0 and dist_left <= 12.0
                           and self.fall_speed >= FALL_MOST * 0.45)
        if self.fall_flare and not was_flare:
            self.fx_events.append(("ring", self.x, self.y, 0.0, 0.0))
        if self.y >= target.y:
            impact = min(1.5, max(0.85, self.fall_speed / 2.6))
            self.x, self.y, self.on = target.holds(self.x), target.y, target.name
            self.fall_to, self.fall_speed, self.fall_flare = None, 0.0, False
            if not self.calm:
                self.fx_events.append(("floor", self.x, self.y, 0.0, -1.0))
                if impact >= 1.15:
                    self.fx_events.append(("ring", self.x, self.y, 0.0, 0.0))
            self.land(impact=impact)
            if not self.calm and total_drop >= 24.0:
                self.look("happy", 14)

    def jetpack_state(self) -> tuple[float, int, int] | None:
        """(thrust, flame_phase_bucket, direction) while flying, hovering, or firing a fall-brace flare."""
        if self.action == "fall" and self.fall_flare and not self.calm:
            return (0.85, self.beat % 4, self.direction)
        if not self.jetpack:
            return None
        if self.action == "hover":
            asc, hold, desc = self.hover_phase
            if self.beat <= asc:
                thrust = 0.72 if (not self.hover_from_air and self.beat <= 6) else 1.15
            elif self.beat <= asc + hold:
                zooming = self.hover_trick or (self.hover_follow and math.hypot(self.vel_x, self.vel_y) > 0.85)
                if self.hover_spin > 0 or zooming:
                    thrust = 1.08
                else:
                    # Flame breathes smoothly with the buoyant dip cycle (brighter at the bottom to lift back up)
                    elapsed = max(0, self.beat - asc)
                    thrust = 0.62 + 0.18 * (0.5 - 0.5 * math.cos(elapsed * 0.14))
            else:
                du = (self.beat - asc - hold) / max(1, desc)
                thrust = 0.95 if du < 0.72 else 1.08
            return (thrust, self.beat % 4, self.direction)
        if self.action != "hop":
            return None
        done = min(1.0, self.beat / max(1, self.hop_for))
        u = 0.0 if done < 0.12 else min(1.0, (done - 0.12) / 0.88)
        if done < 0.12:
            thrust = 0.72
        elif self.jet_style == "hover" and 0.28 <= u <= 0.72:
            thrust = 0.68
        elif done < 0.84:
            thrust = 1.12
        else:
            thrust = 1.02
        return (thrust, self.beat % 4, self.direction)

    def picture(self, accent: bitart.Colour) -> bitart.Frame:
        """Bit this frame: the action's pose with what the life knows, out of the last move's pose."""
        red = bool(self.waiting)
        still = self.resting()
        height = 0.4 if self.action in AIR else self.height  # held up, hopping, hovering, falling: legs tucked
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
            v_pull = self.drag_lift
            kick = math.sin(self.beat * 0.52)
            idle_sway = math.sin(self.beat * 0.14)
            moving_fast = abs(swing) > 3.2 or abs(v_pull) > 3.2
            shaken = self.drag_shake >= 2.0
            squash = max(0.95, min(1.13, 1.07 - v_pull * 0.008))
            arm_lift = -14.0 + kick * (14.0 if moving_fast or shaken else 5.0) + max(-8.0, min(14.0, v_pull * 1.4))
            eyes = "dizzy" if shaken else ("surprised" if moving_fast else "wide")
            pose = bitmoves.steady(dataclasses.replace(
                pose,
                lift=4.5,
                squash=squash,
                lean=swing * 0.78 + idle_sway * 1.2,
                tilt=swing * 0.65,
                turn=swing * 0.8 + idle_sway * 3.0,
                tucked=not (moving_fast or shaken),
                left_foot=2.6 + kick * 2.5 if (moving_fast or shaken) else 0.8 + idle_sway * 0.7,
                right_foot=2.6 - kick * 2.5 if (moving_fast or shaken) else 0.8 - idle_sway * 0.7,
                left=bitart.Arm("raise", arm_lift + swing * 0.45),
                right=bitart.Arm("raise", -arm_lift + swing * 0.45),
                eyes=eyes,
                blush=shaken,
                look=(max(-3.0, min(3.0, -swing * 0.18)), 1.8 if not moving_fast else 0.6),
                antenna=max(-28.0, min(28.0, swing * 1.25 - v_pull * 0.6 + self.antenna)),
                beacon=0.95,
            ))
            if shaken and self.beat % 6 < 3:
                effects.append(bitart.Effect("star", 55 + idle_sway * 20, 12, size=0.8))
        elif self.action == "fall" and not self.calm:
            fast = min(1.0, self.fall_speed / max(0.1, FALL_MOST))
            flail = math.sin(self.beat * (0.72 + fast * 0.25))
            if self.fall_flare:
                # Stage 3: last-instant brace-for-impact & emergency mini-jetpack cushion flare!
                pose = bitmoves.steady(dataclasses.replace(
                    pose,
                    lift=4.0,
                    squash=1.06,
                    lean=max(-12.0, min(12.0, self.air_lean * 0.6)),
                    tilt=-self.air_lean * 0.25,
                    turn=self.air_lean * 0.7,
                    tucked=False,
                    left_foot=0.8,
                    right_foot=1.4,
                    left=bitart.Arm("hang", 44),
                    right=bitart.Arm("hang", 44),
                    eyes="wide",
                    look=(max(-2.0, min(2.0, self.vel_x * 0.6)), 3.0),
                    antenna=max(-28.0, min(28.0, -18.0 - self.vel_x * 3.0)),
                    beacon=1.0,
                    chest=1.0,
                ))
                if self.beat % 2 == 0:
                    effects.append(bitart.Effect("spark", 55 + flail * 14, 72, size=0.85, alpha=0.88))
            elif fast < 0.35:
                # Stage 1: initial drop shock — arms fly overhead, antenna snaps up, wide surprised eyes
                pose = bitmoves.steady(dataclasses.replace(
                    pose,
                    lift=4.5,
                    squash=1.04,
                    lean=max(-10.0, min(10.0, self.air_lean * 0.7)),
                    tilt=flail * 5.0,
                    turn=flail * 10.0,
                    tucked=False,
                    left_foot=2.6 + flail * 1.9,
                    right_foot=2.6 - flail * 1.9,
                    left=bitart.Arm("raise", -24 + flail * 10),
                    right=bitart.Arm("raise", 24 + flail * 10),
                    eyes="surprised",
                    look=(0.0, 2.4),
                    antenna=max(-28.0, min(28.0, -18.0 - flail * 6.0)),
                    beacon=1.0,
                ))
            else:
                # Stage 2: high-speed free-fall rush — aerodynamic stretch, rapid bicycle-kick legs & fluttering arms
                flutter = math.sin(self.beat * 1.15)
                pose = bitmoves.steady(dataclasses.replace(
                    pose,
                    lift=3.8,
                    squash=1.05 + fast * 0.09,
                    lean=max(-14.0, min(14.0, self.air_lean)),
                    tilt=-self.air_lean * 0.25 + flail * 3.5,
                    turn=max(-20.0, min(20.0, self.air_lean * 0.8 + flail * 9.0)),
                    tucked=False,
                    left_foot=2.8 + flutter * 2.1,
                    right_foot=2.8 - flutter * 2.1,
                    left=bitart.Arm("raise", -16 + flutter * 18),
                    right=bitart.Arm("raise", 16 - flutter * 18),
                    eyes="surprised" if fast > 0.65 else "wide",
                    look=(max(-2.5, min(2.5, self.vel_x * 0.6)), 3.0),
                    antenna=max(-28.0, min(28.0, -14.0 - flail * 8.0 - self.vel_x * 4.0)),
                    beacon=0.98,
                ))
        elif self.action == "fling" and not self.calm:
            flail = math.sin(self.beat * 0.85)
            speed = math.hypot(self.fling_vx, self.fling_vy)
            tumble = round(self.fling_angle / 15.0) * 15.0
            lean_v = max(-24.0, min(24.0, self.fling_vx * 4.2))
            eyes = self.eyes if self.eyes in ("dizzy", "star", "surprised", "happy") else (
                "surprised" if speed > 2.8 else "wide"
            )
            squash_v = 1.06 if speed > 2.5 else 1.02
            head_y_v = 0.0
            if self.wall_squash > 0:
                wt = self.wall_squash / float(WALL_SQUASH_FRAMES)
                wx, wy = self.wall_dir
                if wx != 0:
                    # Compressed sideways against wall -> stretches vertically & rebounds!
                    squash_v = 1.0 + 0.17 * wt
                    lean_v = -wx * 16.0 * wt
                    head_y_v = -1.2 * wt
                elif wy > 0:
                    # Bonked ceiling -> squashes flat downward!
                    squash_v = 1.0 - 0.20 * wt
                    head_y_v = 2.8 * wt
                effects.append(bitart.Effect("bang", 55 - wx * 22, 16, size=0.9))
            pose = bitmoves.steady(dataclasses.replace(
                pose,
                lift=6.0,
                squash=squash_v,
                head_y=head_y_v,
                turn=tumble,
                lean=lean_v,
                tilt=max(-14.0, min(14.0, self.fling_vy * 2.5)),
                tucked=speed > 3.8 and self.wall_squash == 0,
                left_foot=3.0 + flail * 2.0,
                right_foot=3.0 - flail * 2.0,
                left=bitart.Arm("raise", -24 + flail * 16),
                right=bitart.Arm("raise", 24 - flail * 16),
                eyes=eyes,
                blush=self.fling_bounces >= 2,
                look=(max(-3.0, min(3.0, self.fling_vx * 0.7)), max(-2.5, min(2.5, self.fling_vy * 0.6))),
                antenna=max(-28.0, min(28.0, -self.fling_vx * 5.0)),
                beacon=1.0,
                chest=0.95,
            ))
            if self.fling_bounces >= 1 and self.beat % 5 < 2:
                effects.append(bitart.Effect("star", 55 - self.direction * 18, 18, size=0.85))
        elif self.action == "petted" and not self.calm:
            sway = math.sin(self.beat * 0.28)
            purr = math.sin(self.beat * 0.56)
            pose = bitmoves.steady(dataclasses.replace(
                pose,
                squash=0.97 + purr * 0.025,
                head_y=1.2 - purr * 0.4,
                tilt=sway * 8.0,
                turn=sway * 10.0,
                left=bitart.Arm("hang", 18 + purr * 6),
                right=bitart.Arm("hang", 18 - purr * 6),
                eyes="heart" if (self.beat // 10) % 2 == 0 else "happy",
                blush=True,
                antenna=sway * 14.0,
                beacon=1.0,
                beacon_colour=bitart.PINK,
                chest=0.95,
            ))
            if self.beat % 9 < 5 and not self.slim():
                rise_h = (self.beat % 9) * 2.2
                effects.append(bitart.Effect("heart", 55 + sway * 14, 14 - rise_h, size=0.9))
        elif self.action == "dangle" and not self.calm:
            swing = math.sin(self.beat * 0.16)
            breath = math.sin(self.beat * 0.10)
            glance = round(math.sin(self.beat * 0.05) * 4) / 4
            pose = bitmoves.steady(dataclasses.replace(
                pose,
                sitting=True,
                lift=-1.8,
                squash=1.0 + breath * 0.015,
                head_y=-breath * 0.35,
                lean=-4.0,
                tilt=glance * 4.5,
                turn=glance * 14.0,
                left_foot=max(0.0, 2.2 + swing * 2.4),
                right_foot=max(0.0, 2.2 - swing * 2.4),
                left=bitart.Arm("hang", 14),
                right=bitart.Arm("hang", 14),
                eyes="happy" if (self.beat // 30) % 2 == 0 else "open",
                look=(glance * 2.8, 1.8),
                antenna=glance * 6.0 + breath * 3.0,
                chest=0.65 + breath * 0.18,
            ))
        elif still and self.land_bounce > 0:
            step = LAND_FRAMES - self.land_bounce
            t = step / max(1, LAND_FRAMES - 1)
            imp = self.land_impact
            depth = 0.16 * imp
            sq = (1.0 - depth) + (depth + 0.04 * imp) * bitmoves.ease(t / 0.55) if t < 0.55 else (
                (1.0 + 0.04 * imp) - (0.04 * imp) * bitmoves.ease((t - 0.55) / 0.45)
            )
            dip = 2.2 * imp * max(0.0, 1.0 - t * 2.2)
            pose = bitmoves.steady(dataclasses.replace(pose, squash=sq, head_y=dip))
            if step < 3 and not self.slim():
                spread = 11.0 + step * (2.5 + 0.8 * imp)
                effects.extend((
                    bitart.Effect("dust", 55 - spread, 76, size=min(1.2, (0.85 - step * 0.2) * imp),
                                  alpha=0.88 - step * 0.25),
                    bitart.Effect("dust", 55 + spread, 76, size=min(1.2, (0.85 - step * 0.2) * imp),
                                  alpha=0.88 - step * 0.25),
                ))
        elif self.action == "hover" and self.jetpack and not self.calm:
            asc, hold, desc = self.hover_phase
            direc = self.direction
            bob = math.sin((self.beat % 12) * (math.pi / 6.0))
            if self.beat <= asc and not self.hover_from_air and self.beat <= 6:
                pose = bitmoves.steady(dataclasses.replace(
                    pose,
                    lift=1.5,
                    squash=0.86,
                    head_y=1.8,
                    turn=direc * 12.0,
                    lean=direc * 5.0,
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
                    bitart.Effect("dust", 43, 76, 0.85, 0.85),
                    bitart.Effect("dust", 67, 76, 0.85, 0.85),
                ))
            elif self.beat <= asc:
                # Smooth buoyant ascent into open sky with spring-damped aerodynamic banking
                lean_v = max(-20.0, min(20.0, self.air_lean))
                pose = bitmoves.steady(dataclasses.replace(
                    pose,
                    lift=9.5 + bob * 1.1,
                    squash=1.05,
                    turn=max(-26.0, min(26.0, lean_v * 1.35)),
                    lean=lean_v,
                    tilt=-lean_v * 0.30,
                    tucked=False,
                    left_foot=2.5 + bob * 0.85,
                    right_foot=1.8 - bob * 0.85,
                    left=bitart.Arm("hang", 32),
                    right=bitart.Arm("hang", 32),
                    eyes="heart" if self.hover_heart > 0 else "happy",
                    blush=self.hover_heart > 0,
                    look=(direc * 2.0, -1.5),
                    antenna=-lean_v * 0.9,
                    beacon=1.0,
                    beacon_colour=bitart.PINK if self.hover_heart > 0 else pose.beacon_colour,
                    chest=0.95,
                ))
                if self.hover_zoom > 1.3 and self.beat % 3 == 0:
                    effects.append(bitart.Effect("spark", 55 - direc * 16, 74, size=0.85, alpha=0.85))
            elif self.beat <= asc + hold:
                # Extended suspended mid-air hover: watches mouse cursor, bobs gently, spins on click!
                if self.hover_spin > 0:
                    spin_t = 1.0 - self.hover_spin / 18.0
                    spin_deg = round(360.0 * bitmoves.ease(spin_t) / 10.0) * 10.0
                    pose = bitmoves.steady(dataclasses.replace(
                        pose,
                        lift=10.5,
                        squash=1.05,
                        turn=(direc * spin_deg) % 360.0,
                        lean=direc * 8.0,
                        tucked=True,
                        left=bitart.Arm("hang", 52),
                        right=bitart.Arm("hang", 52),
                        eyes="star",
                        antenna=-direc * 14.0,
                        beacon=1.0,
                        chest=1.0,
                    ))
                    if self.beat % 3 == 0:
                        effects.append(bitart.Effect("spark", 55 - direc * 20, 24, size=0.9))
                else:
                    elapsed = self.beat - asc
                    has_gaze = abs(self.gaze[0]) > 0.05 or abs(self.gaze[1]) > 0.05
                    if has_gaze:
                        gx, gy = max(-1.0, min(1.0, self.gaze[0])), max(-1.0, min(1.0, self.gaze[1]))
                    else:
                        # Smooth continuous curious gaze sweep instead of jerky quantized snaps
                        gx = math.sin(elapsed * 0.045) * 0.85
                        gy = 0.25 + 0.18 * math.sin(elapsed * 0.065)
                    zooming = bool(self.hover_trick) or (
                        self.hover_follow and math.hypot(self.vel_x, self.vel_y) > 0.85
                    )
                    drift_lean = max(-22.0 if zooming else -12.0,
                                     min(22.0 if zooming else 12.0, self.air_lean))
                    float_bob = math.sin(elapsed * 0.14) * 1.35 + math.sin(elapsed * 0.07) * 0.65
                    limb_lag = math.sin(elapsed * 0.14 - 0.55)
                    arm_balance = 22.0 + math.sin(elapsed * 0.14 + 0.6) * 7.0
                    closeup_greet = self.hover_zoom > 1.3 and elapsed < 36
                    idle_hover = not has_gaze and not zooming and self.hover_heart == 0 and self.hover_zoom <= 1.3
                    curious_peek = idle_hover and (22 <= elapsed % 110 <= 46)
                    waving = closeup_greet or (idle_hover and (58 <= elapsed % 110 <= 82))
                    natural_blink = idle_hover and not waving and (elapsed % 78 in (72, 73))
                    right_arm = (bitart.Arm("raise", 18 + math.sin(elapsed * 0.5) * 16)
                                 if waving else bitart.Arm("hang", 28 if zooming else arm_balance))
                    if self.hover_heart > 0:
                        eyes = "heart" if (self.beat // 8) % 2 == 0 else "happy"
                    elif closeup_greet:
                        eyes = "star" if elapsed < 14 else "happy"
                    elif self.hover_trick:
                        eyes = "star" if (self.beat // 8) % 2 == 0 else "happy"
                    elif natural_blink:
                        eyes = "blink"
                    elif waving or self.hover_follow or self.hover_zoom > 1.3:
                        eyes = "happy"
                    else:
                        eyes = self.eyes if self.eyes != "normal" else "open"
                    peek_lean = 4.5 * (1.0 if gx >= 0 else -1.0) if curious_peek else 0.0
                    peek_tilt = 5.5 * (1.0 if gx >= 0 else -1.0) if curious_peek else 0.0
                    pose = bitmoves.steady(dataclasses.replace(
                        pose,
                        lift=9.6 + float_bob,
                        squash=1.04 if zooming else 1.02 + float_bob * 0.015,
                        turn=max(-26.0, min(26.0, drift_lean * 1.2)) if zooming else gx * 20.0 + drift_lean * 0.45,
                        lean=drift_lean + (0.0 if zooming else gx * 2.5 + peek_lean),
                        tilt=-drift_lean * 0.30 if zooming else gx * 4.5 - drift_lean * 0.22 + peek_tilt,
                        tucked=False,
                        left_foot=2.5 + float_bob * 0.7 if zooming else 2.0 + limb_lag * 1.3,
                        right_foot=1.6 - float_bob * 0.7 if zooming else 2.0 - limb_lag * 1.2,
                        left=bitart.Arm("hang", 28 if zooming else arm_balance + 2.0),
                        right=right_arm,
                        eyes=eyes,
                        blush=self.hover_heart > 0 or closeup_greet,
                        look=(direc * 2.8, -0.4) if zooming else (gx * 3.2, (gy + 0.55) * 2.2 if curious_peek else gy * 2.2),
                        antenna=max(-24.0, min(24.0, -drift_lean * 0.9 + gx * 5.0 + limb_lag * 3.8)),
                        beacon=1.0 if (zooming or self.hover_heart > 0 or closeup_greet) else 0.95,
                        beacon_colour=bitart.PINK if self.hover_heart > 0 else pose.beacon_colour,
                        chest=0.95 if zooming else 0.88 + 0.08 * (0.5 + 0.5 * math.sin(elapsed * 0.14)),
                    ))
                    if self.hover_heart > 0 and self.beat % 8 < 4:
                        effects.append(bitart.Effect("heart", 55 + bob * 10, 14, size=0.85))
                    elif closeup_greet and elapsed % 6 < 4:
                        effects.extend((
                            bitart.Effect("star", 18, 22, size=0.88, alpha=0.9),
                            bitart.Effect("star", 92, 20, size=0.78, alpha=0.85),
                        ))
                    elif self.hover_trick and self.beat % 5 < 2:
                        effects.append(bitart.Effect("spark", 55 - direc * 20, 26, size=0.85))
            else:
                # Smooth cruise & retro-braking touchdown
                du = min(1.0, (self.beat - asc - hold) / max(1, desc))
                if du < 0.72:
                    lean_v = max(-22.0, min(22.0, self.air_lean))
                    if self.hover_spin > 0:
                        spin_t = 1.0 - self.hover_spin / 14.0
                        desc_turn = (direc * round(360.0 * bitmoves.ease(spin_t) / 10.0) * 10.0) % 360.0
                    else:
                        desc_turn = max(-26.0, min(26.0, lean_v * 1.3))
                    pose = bitmoves.steady(dataclasses.replace(
                        pose,
                        lift=9.5 - du * 2.5 + bob * 0.85,
                        squash=1.04,
                        turn=desc_turn,
                        lean=lean_v,
                        tilt=-lean_v * 0.30,
                        tucked=self.hover_spin > 0,
                        left_foot=2.5 + bob * 0.7,
                        right_foot=1.5 - bob * 0.7,
                        left=bitart.Arm("hang", 44 if self.hover_spin > 0 else 30),
                        right=bitart.Arm("hang", 44 if self.hover_spin > 0 else 30),
                        eyes="star" if self.hover_spin > 0 else "happy",
                        look=(direc * 2.5, 1.0),
                        antenna=-lean_v * 0.9,
                        beacon=1.0,
                        chest=0.95,
                    ))
                else:
                    bt = (du - 0.72) / 0.28
                    pose = bitmoves.steady(dataclasses.replace(
                        pose,
                        lift=max(1.5, 6.0 * (1.0 - bt * 0.65)),
                        squash=1.03,
                        turn=direc * (14.0 * (1.0 - bt * 0.5)),
                        lean=-direc * (10.0 * (1.0 - bt * 0.4)),
                        tilt=direc * 4.0,
                        tucked=False,
                        left_foot=1.4 * (1.0 - bt),
                        right_foot=0.6 * (1.0 - bt),
                        left=bitart.Arm("hang", 34),
                        right=bitart.Arm("hang", 34),
                        eyes="wide",
                        look=(direc * 1.5, 2.2),
                        antenna=direc * 12.0,
                        beacon=1.0,
                        chest=1.0,
                    ))
        elif self.action == "hop" and self.jetpack and not self.calm:
            raw = min(1.0, self.beat / max(1, self.hop_for))
            u = 0.0 if raw < 0.12 else min(1.0, (raw - 0.12) / 0.88)
            direc = self.direction
            bob = math.sin((self.beat % 8) * (math.pi / 4.0))
            if raw < 0.12:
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
            elif self.jet_style == "hover" and 0.28 <= u <= 0.72:
                # Extended mid-air scout hover: gentle bob, curious glance left & right!
                glance = round(math.sin((u - 0.28) / 0.44 * 2 * math.pi) * 4) / 4
                pose = bitmoves.steady(dataclasses.replace(
                    pose,
                    lift=9.5 + bob * 1.3,
                    squash=1.02,
                    turn=glance * 22.0,
                    lean=glance * 4.5,
                    tilt=glance * 5.0,
                    tucked=False,
                    left_foot=1.8 + bob * 0.9,
                    right_foot=1.8 - bob * 0.9,
                    left=bitart.Arm("hang", 24 + bob * 6),
                    right=bitart.Arm("hang", 24 - bob * 6),
                    eyes="open",
                    look=(glance * 3.0, 1.0),
                    antenna=glance * 10.0,
                    beacon=0.95,
                    chest=0.9,
                ))
            elif self.jet_style == "loop" and 0.30 <= u <= 0.70:
                # Joyful 360-degree mid-air spin with star eyes (smooth 10° steps)!
                spin_t = (u - 0.30) / 0.40
                spin_deg = round(360.0 * bitmoves.ease(spin_t) / 10.0) * 10.0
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
            elif raw < 0.84:
                wave_pitch = round(math.cos(2 * math.pi * u) * 2) * 2.5 if self.jet_style == "swoop" else 0.0
                vel_lean = max(-22.0, min(22.0, self.air_lean)) if abs(self.air_lean) > 0.6 else direc * 16.0
                pose = bitmoves.steady(dataclasses.replace(
                    pose,
                    lift=10.0 + bob * 1.2,
                    squash=1.05,
                    turn=direc * 26.0,
                    lean=vel_lean + direc * wave_pitch,
                    tilt=-vel_lean * 0.28,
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
                bt = (raw - 0.84) / 0.16
                pose = bitmoves.steady(dataclasses.replace(
                    pose,
                    lift=max(2.0, 6.0 * (1.0 - bt * 0.55)),
                    squash=1.03,
                    turn=direc * (14.0 * (1.0 - bt * 0.4)),
                    lean=-direc * (10.0 * (1.0 - bt * 0.35)),
                    tilt=direc * 4.0,
                    tucked=False,
                    left_foot=1.5 * (1.0 - bt * 0.7),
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
            breath = 0.0 if still else math.sin(self.beat * 0.12)
            pose = bitmoves.steady(dataclasses.replace(
                pose,
                squash=pose.squash + breath * 0.015,
                tilt=gx * 5.0,
                turn=gx * 16.0,
                look=(gx * 3.5, gy * 2.5),
                head_y=(-0.5 if gy < -0.2 else (0.5 if gy > 0.35 else 0.0)) - breath * 0.3,
                antenna=pose.antenna + gx * 4.5,
                beacon=0.85,
                chest=max(0.4, min(1.0, pose.chest + breath * 0.16)),
            ))
        elif not still and self.action in ("idle", "sit") and not self.calm:
            breath = math.sin(self.beat * 0.12)
            pose = bitmoves.steady(dataclasses.replace(
                pose,
                squash=pose.squash + breath * 0.018,
                head_y=pose.head_y - breath * 0.35,
                chest=max(0.4, min(1.0, 0.62 + breath * 0.22)),
            ))
        elif self.action == "sleep" and not self.calm:
            breath = math.sin(self.frame * 0.09)
            pose = bitmoves.steady(dataclasses.replace(
                pose,
                squash=pose.squash + breath * 0.022,
                chest=max(0.2, 0.35 + breath * 0.18),
            ))
        elif self.action == "wake" and not self.calm and self.beat < 8 and not self.slim():
            effects.append(bitart.Effect("bang", 78, 12, size=0.9))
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

    def get(
        self,
        frame: bitart.Frame,
        jetpack: tuple[float, int, int] | None = None,
        *,
        airborne: bool = False,
    ) -> tuple[tuple, QPixmap]:
        ekey = effects_key(frame)
        hide_shadow = airborne or (jetpack is not None and frame.pose.lift >= 5.0)
        key = (frame.pose, ekey, jetpack, hide_shadow)
        pixmap = self.kept.get(key)
        if pixmap is not None:
            return key, pixmap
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
    """Draw Bit's twin-nozzle metallic jetpack with smooth 3D-projected pods and thrust-reactive plasma/fire plumes."""
    thrust, phase_i, _direction = jetpack
    phase = phase_i * 1.4
    space = bitart._Space(pose, RENDER_CELL)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    lean_rad = math.radians(pose.lean)
    down_x, down_y = -math.sin(lean_rad), math.cos(lean_rad)
    right_x, right_y = math.cos(lean_rad), math.sin(lean_rad)
    accent = pose.chest_colour
    hover_mode = thrust <= 0.78

    # Project both pods smoothly in 3D behind Bit's torso so turns and 360-degree spins never pop
    pods: list[tuple[float, float, float]] = []
    for pod_x in (-12.5, 12.5):
        tx, tz = space.turned(pod_x, -14.5)
        px, py = _inv_affine(space._body, 55.0 + tx, 64.5)
        pods.append((tz, px, py))
    pods.sort(key=lambda item: item[0])  # draw farther pod first

    nozzles: list[tuple[float, float, float]] = []
    for tz, px, py in pods:
        mode = (QPainter.CompositionMode.CompositionMode_SourceOver
                if tz > 2.5 else QPainter.CompositionMode.CompositionMode_DestinationOver)
        painter.setCompositionMode(mode)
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
        nozzles.append((tz, px + down_x * 9.2, py + down_y * 9.2))

    if thrust > 0.05:
        for idx, (tz, nx, ny) in enumerate(nozzles):
            mode = (QPainter.CompositionMode.CompositionMode_SourceOver
                    if tz > 2.5 else QPainter.CompositionMode.CompositionMode_DestinationOver)
            painter.setCompositionMode(mode)
            flicker = 0.86 + 0.22 * math.sin(phase * 3.1 + idx * 2.1)
            flame_len = (9.0 + 13.0 * thrust) * flicker
            flame_w = (3.4 + 2.3 * thrust) * (0.92 + 0.1 * math.cos(phase * 2.3 + idx))
            tip_x, tip_y = nx + down_x * flame_len, ny + down_y * flame_len
            mid_x, mid_y = nx + down_x * (flame_len * 0.45), ny + down_y * (flame_len * 0.45)

            rad = 9.5 + 8.5 * thrust
            glow = QRadialGradient(QPointF(mid_x, mid_y), rad)
            if hover_mode:
                glow.setColorAt(0.0, QColor(125, 220, 255, round(155 * min(1.0, thrust))))
                glow.setColorAt(0.5, QColor(255, 165, 85, round(65 * min(1.0, thrust))))
                glow.setColorAt(1.0, QColor(90, 195, 255, 0))
            else:
                glow.setColorAt(0.0, QColor(255, 165, 85, round(160 * min(1.0, thrust))))
                glow.setColorAt(0.5, QColor(235, 105, 55, round(78 * min(1.0, thrust))))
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
            painter.setBrush(QColor(255, 148, 72, 230) if hover_mode else QColor(255, 124, 52, 242))
            painter.drawPolygon(outer)

            iw = flame_w * 0.65
            mid_poly = QPolygonF([
                QPointF(nx - right_x * iw, ny - right_y * iw),
                QPointF(nx + right_x * iw, ny + right_y * iw),
                QPointF(nx + down_x * (flame_len * 0.68), ny + down_y * (flame_len * 0.68)),
            ])
            painter.setBrush(QColor(150, 232, 255, 245) if hover_mode else QColor(255, 224, 118, 250))
            painter.drawPolygon(mid_poly)

            cw = flame_w * 0.38
            core_poly = QPolygonF([
                QPointF(nx - right_x * cw, ny - right_y * cw),
                QPointF(nx + right_x * cw, ny + right_y * cw),
                QPointF(nx + down_x * (flame_len * 0.40), ny + down_y * (flame_len * 0.40)),
            ])
            painter.setBrush(QColor(238, 252, 255, 255))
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
    # 1px 4-neighbor dilation around Bit's silhouette makes grabbing while flying/moving much more forgiving
    dilated = bytearray(mask_data)
    for ly in range(ly0, ly1):
        row_off = ly * lw
        for lx in range(lw):
            if mask_data[row_off + lx]:
                if lx > 0:
                    dilated[row_off + lx - 1] = 1
                if lx + 1 < lw:
                    dilated[row_off + lx + 1] = 1
                if ly > 0:
                    dilated[row_off - lw + lx] = 1
                if ly + 1 < lh:
                    dilated[row_off + lw + lx] = 1
    mask_img = QImage(bytes(dilated), lw, lh, lw, QImage.Format.Format_Indexed8)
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
        self.point = 0  # where the point is across (or down) the bubble
        self.below = False  # the bubble under Bit, its point up
        self.side = ""  # "", "right" (bubble to Bit's right, tail left), or "left" (bubble to Bit's left, tail right)
        self._last: tuple[str, str, QRect, int, bool, str] | None = None
        self._fade = 1.0
        self._fade_timer = QTimer(self)
        self._fade_timer.setInterval(26)
        self._fade_timer.timeout.connect(self._step_fade)
        self.hide()

    def _step_fade(self) -> None:
        self._fade = min(1.0, self._fade + 0.25)
        if self._fade >= 1.0:
            self._fade_timer.stop()
        self.update()

    def hideEvent(self, event: QHideEvent) -> None:
        self._fade_timer.stop()
        super().hideEvent(event)

    def say(self, words: str, colour: str, over: QRect, top_bound: int = 0) -> None:
        """words, at over (Bit's picture in the window, or where it would stand), staying below top_bound
        and opening beside Bit into open space when Bit sits on a top-left/top-right perch."""
        window = self.parentWidget()
        was_hidden = not self.isVisible()
        words_changed = words != self.words
        if words_changed:
            self.words = words
            room = QFontMetrics(self.font()).boundingRect(QRect(0, 0, BUBBLE_MOST - 2 * BUBBLE_PAD[0], 10_000),
                                                          int(Qt.TextFlag.TextWordWrap), words)
            self.text = QRect(BUBBLE_PAD[0], BUBBLE_PAD[1], room.width(), room.height())
        self.colour = colour
        body_w, body_h = self.text.width() + 2 * BUBBLE_PAD[0], self.text.height() + 2 * BUBBLE_PAD[1]
        wide, high = body_w, body_h + BUBBLE_TAIL
        most = max(BUBBLE_EDGE, window.width() - wide - BUBBLE_EDGE)
        self.side = ""
        no_room_above = over.top() - BUBBLE_GAP - high < top_bound
        can_place_beside = (top_bound == 0 or top_bound > 10) and (
            (over.center().x() < window.width() // 2 and over.right() + BUBBLE_GAP + 6 + body_w + BUBBLE_TAIL <= window.width() - BUBBLE_EDGE)
            or (over.center().x() >= window.width() // 2 and over.left() - BUBBLE_GAP - 6 - body_w - BUBBLE_TAIL >= BUBBLE_EDGE)
        )
        if no_room_above and can_place_beside:
            # Open beside Bit into the clear canvas/sky so the bubble never covers the Projects rail or top bar.
            self.below = False
            wide, high = body_w + BUBBLE_TAIL, body_h
            if over.center().x() < window.width() // 2:
                self.side = "right"
                x = min(max(BUBBLE_EDGE, window.width() - wide - BUBBLE_EDGE), over.right() + BUBBLE_GAP + 4)
            else:
                self.side = "left"
                x = max(BUBBLE_EDGE, over.left() - wide - BUBBLE_GAP - 4)
            y_floor = 52 if top_bound == 0 else top_bound + 4
            max_y = max(y_floor, window.height() - high - BUBBLE_EDGE)
            y = max(y_floor, min(over.top(), max_y))
            self.point = max(look.RADIUS + BUBBLE_TAIL, min(over.center().y() - y, high - look.RADIUS - BUBBLE_TAIL))
        elif over.top() - BUBBLE_GAP - high < 0:
            x = max(BUBBLE_EDGE, min(over.center().x() - wide // 2, most))
            self.below = True
            y = over.bottom() + 1 + BUBBLE_GAP
            self.point = max(look.RADIUS + BUBBLE_TAIL, min(over.center().x() - x, wide - look.RADIUS - BUBBLE_TAIL))
        elif no_room_above:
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
        state = (words, colour, shape, self.point, self.below, self.side)
        if self.isVisible() and state == self._last:
            return
        self._last = state
        if self.geometry() != shape:
            self.setGeometry(shape)
        if was_hidden or words_changed:
            self._fade = 0.25 if was_hidden else 0.72
            self._fade_timer.start()
        self.update()
        self.show()

    def paintEvent(self, event: QPaintEvent) -> None:
        if not self.words:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._fade < 1.0:
            painter.setOpacity(self._fade)
        neutral = self.colour in (look.TEXT, look.MUTED)
        body = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        dx, dy = 0, 0
        tip = QPolygonF()
        if self.side == "right":
            body.setLeft(body.left() + BUBBLE_TAIL)
            dx = BUBBLE_TAIL
            edge = body.left()
            tip.append(QPointF(edge, self.point - BUBBLE_TAIL))
            tip.append(QPointF(edge - BUBBLE_TAIL, self.point))
            tip.append(QPointF(edge, self.point + BUBBLE_TAIL))
        elif self.side == "left":
            body.setRight(body.right() - BUBBLE_TAIL)
            edge = body.right()
            tip.append(QPointF(edge, self.point - BUBBLE_TAIL))
            tip.append(QPointF(edge + BUBBLE_TAIL, self.point))
            tip.append(QPointF(edge, self.point + BUBBLE_TAIL))
        else:
            top = BUBBLE_TAIL if self.below else 0
            dy = top
            body.setTop(body.top() + top)
            body.setHeight(body.height() - (0 if self.below else BUBBLE_TAIL))
            edge = body.top() if self.below else body.bottom()
            tip.append(QPointF(self.point - BUBBLE_TAIL, edge))
            tip.append(QPointF(self.point, edge + (-BUBBLE_TAIL if self.below else BUBBLE_TAIL)))
            tip.append(QPointF(self.point + BUBBLE_TAIL, edge))
        path = QPainterPath()
        path.addRoundedRect(body, look.RADIUS, look.RADIUS)
        path.addPolygon(tip)
        bubble_shape = path.simplified()

        # Obsidian Hairline frosted vertical gradient surface
        surf = QLinearGradient(body.topLeft(), body.bottomLeft())
        surf.setColorAt(0.0, QColor(26, 26, 33, 245))
        surf.setColorAt(1.0, QColor(17, 17, 22, 245))
        border_col = QColor(look.EDGE_STRONG if neutral else self.colour)
        if not neutral:
            border_col.setAlpha(185)
        painter.setPen(QPen(border_col, 1.0))
        painter.setBrush(surf)
        painter.drawPath(bubble_shape)

        # Subtle top specular rim (or toned accent highlight bar) clipped cleanly to the bubble
        painter.save()
        painter.setClipPath(bubble_shape)
        if not neutral:
            rim = QColor(self.colour)
            rim.setAlpha(205)
            painter.fillRect(QRectF(body.left(), body.top(), body.width(), 2.0), rim)
        else:
            painter.fillRect(QRectF(body.left() + 2.0, body.top() + 0.5, body.width() - 4.0, 1.0),
                             QColor(255, 255, 255, 16))
        painter.restore()

        painter.setPen(look.qcolor(self.colour if neutral else look.TEXT))
        painter.drawText(self.text.translated(dx, dy), int(Qt.TextFlag.TextWordWrap), self.words)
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
    petted = Signal(float, float)
    menu_asked = Signal(QPoint)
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
            if mask.isEmpty():
                self.clearMask()
            else:
                self.setMask(mask)
            self.update()
        if self.geometry() != at:
            self.setGeometry(at)
        self.show()

    def paintEvent(self, event: QPaintEvent) -> None:
        if self.pixmap is not None:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.drawPixmap(self.rect(), self.pixmap)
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
            nx = max(0.0, min(1.0, event.position().x() / max(1, self.width())))
            ny = max(0.0, min(1.0, event.position().y() / max(1, self.height())))
            self.hovered.emit(max(-1.0, min(1.0, (nx - 0.5) * 2.0)))
            self.petted.emit(nx, ny)
            event.ignore()

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        self.menu_asked.emit(event.globalPos())
        event.accept()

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
        self.drop_from = QPoint()  # Bit's feet in the window while held (for subtle vertical drop guide)
        self.colour = QColor(look.ACCENT)
        self.level = 0.0
        self.puffs: list[list[float]] = []  # world-space smoke/sparks: [x, y, r, alpha, vx, vy, kind]
        self.trails: list[list[float]] = []  # speed streaks: [x0, y0, x1, y1, alpha, width, kind]
        self.rings: list[list[float]] = []  # expanding shock-rings: [x, y, rad, max_rad, alpha, kind]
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

    def _dirty_target(self, target: str, landing: QRect, drop_from: QPoint | None = None) -> QRect:
        for light in self.lights:
            if light.name == target:
                box = self._light_box(light, landing)
                if drop_from is not None and not drop_from.isNull() and not landing.isNull():
                    cx = landing.center().x()
                    top = min(drop_from.y(), light.feet) - 4
                    bot = max(drop_from.y(), light.feet) + 4
                    box = box.united(QRect(cx - 4, top, 9, max(4, bot - top)))
                return box
        return QRect()

    def has_fx(self) -> bool:
        return bool(self.puffs or self.trails or self.rings)

    def _fx_bounds(self) -> QRect:
        box = self._puffs_bounds()
        if self.trails:
            x0 = min(min(t[0], t[2]) - t[5] for t in self.trails)
            y0 = min(min(t[1], t[3]) - t[5] for t in self.trails)
            x1 = max(max(t[0], t[2]) + t[5] for t in self.trails)
            y1 = max(max(t[1], t[3]) + t[5] for t in self.trails)
            tbox = QRect(math.floor(x0) - 3, math.floor(y0) - 3,
                         max(1, math.ceil(x1) - math.floor(x0) + 7),
                         max(1, math.ceil(y1) - math.floor(y0) + 7))
            box = tbox if box.isNull() else box.united(tbox)
        if self.rings:
            x0 = min(r[0] - r[2] for r in self.rings)
            y0 = min(r[1] - r[2] for r in self.rings)
            x1 = max(r[0] + r[2] for r in self.rings)
            y1 = max(r[1] + r[2] for r in self.rings)
            rbox = QRect(math.floor(x0) - 4, math.floor(y0) - 4,
                         max(1, math.ceil(x1) - math.floor(x0) + 9),
                         max(1, math.ceil(y1) - math.floor(y0) + 9))
            box = rbox if box.isNull() else box.united(rbox)
        return box

    def _ensure_canvas(self) -> None:
        window = self.parentWidget()
        if window is not None and self.geometry() != window.rect():
            self.setGeometry(window.rect())

    def puff(self, x: float, y: float, vx: float, vy: float, spark: bool = False, *,
             plasma: bool = False, rose: bool = False) -> None:
        """Spawn a world-space smoke puff, orange spark, cyan plasma sparkle, or pink heart sparkle."""
        self._ensure_canvas()
        if len(self.puffs) >= 48:
            del self.puffs[0]
        kind = 3.0 if rose else (2.0 if plasma else (1.0 if spark else 0.0))
        bright = spark or plasma or rose
        rad = 2.3 if rose else (2.1 if bright else 3.2)
        alpha = 225.0 if bright else 118.0
        self.puffs.append([x, y, rad, alpha, vx, vy, kind])
        box = self._puff_box(x, y, rad)
        self._puff_rect = box if self._puff_rect.isNull() else self._puff_rect.united(box)
        if not self.isVisible():
            self.show()
        self.update(box)

    def trail(self, x0: float, y0: float, x1: float, y1: float, *, plasma: bool = False, wind: bool = False) -> None:
        """Spawn a sleek tapered motion streak behind Bit during glides, throws, or fast falls."""
        self._ensure_canvas()
        if len(self.trails) >= 22:
            del self.trails[0]
        if wind:
            width, alpha, kind = 1.4, 130.0, 2.0
        elif plasma:
            width, alpha, kind = 3.0, 160.0, 1.0
        else:
            width, alpha, kind = 3.8, 150.0, 0.0
        self.trails.append([x0, y0, x1, y1, alpha, width, kind])
        pad = width * 2.2 + 3
        left = math.floor(min(x0, x1) - pad)
        top = math.floor(min(y0, y1) - pad)
        right = math.ceil(max(x0, x1) + pad)
        bottom = math.ceil(max(y0, y1) + pad)
        box = QRect(left, top, max(1, right - left + 1), max(1, bottom - top + 1))
        self._puff_rect = box if self._puff_rect.isNull() else self._puff_rect.united(box)
        if not self.isVisible():
            self.show()
        self.update(box)

    def ring(self, x: float, y: float, max_rad: float = 24.0, *, plasma: bool = True, cushion: bool = False) -> None:
        """Spawn an expanding translucent shock-ring (or perspective hover-cushion ripple beneath Bit)."""
        self._ensure_canvas()
        if len(self.rings) >= 8:
            del self.rings[0]
        kind = 2.0 if cushion else (1.0 if plasma else 0.0)
        alpha = 115.0 if cushion else 175.0
        self.rings.append([x, y, 5.0, max_rad, alpha, kind])
        box = self._puff_box(x, y, 7.0)
        self._puff_rect = box if self._puff_rect.isNull() else self._puff_rect.united(box)
        if not self.isVisible():
            self.show()
        self.update(box)

    def tick_puffs(self) -> bool:
        """Advance and fade puffs, motion trails, and shock-rings one frame; hides overlay once empty & unlit."""
        if not self.has_fx():
            return False
        alive_puffs: list[list[float]] = []
        for puff in self.puffs:
            puff[0] += puff[4]
            puff[1] += puff[5]
            bright = puff[6] > 0.5
            puff[2] += -0.05 if bright else 0.16
            puff[3] -= 13.0 if bright else 5.2
            if puff[3] > 6.0 and puff[2] > 0.5:
                alive_puffs.append(puff)
        self.puffs = alive_puffs

        alive_trails: list[list[float]] = []
        for tr in self.trails:
            tr[4] -= 20.0
            tr[5] = max(0.8, tr[5] * 0.88)
            if tr[4] > 10.0:
                alive_trails.append(tr)
        self.trails = alive_trails

        alive_rings: list[list[float]] = []
        for rg in self.rings:
            rg[2] += (rg[3] - rg[2]) * 0.28 + 1.2
            rg[4] -= 18.0
            if rg[4] > 10.0 and rg[2] <= rg[3] + 2.0:
                alive_rings.append(rg)
        self.rings = alive_rings

        now_box = self._fx_bounds()
        dirty = now_box if self._puff_rect.isNull() else (self._puff_rect if now_box.isNull() else self._puff_rect.united(now_box))
        self._puff_rect = now_box
        if self.has_fx():
            if not dirty.isNull():
                self.update(dirty)
            return True
        if self.level <= 0.0 and not self.lights:
            self.hide()
        elif not dirty.isNull():
            self.update(dirty)
        return False

    def clear_puffs(self) -> None:
        if self.has_fx():
            self.puffs.clear()
            self.trails.clear()
            self.rings.clear()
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

    def aim(self, target: str, landing: QRect, drop_from: QPoint | None = None) -> None:
        """The floor it would land on now, where on it, and optionally Bit's feet for the drop guide."""
        origin = drop_from if drop_from is not None else QPoint()
        if (target, landing, origin) != (self.target, self.landing, self.drop_from):
            old_box = self._dirty_target(self.target, self.landing, self.drop_from)
            self.target, self.landing, self.drop_from = target, landing, origin
            new_box = self._dirty_target(target, landing, origin)
            dirty = new_box if old_box.isNull() else (old_box if new_box.isNull() else old_box.united(new_box))
            if not dirty.isNull():
                self._lights_rect = dirty if self._lights_rect.isNull() else self._lights_rect.united(dirty)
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
            self.lights, self.target, self.landing, self.drop_from, self._lights_rect = (), "", QRect(), QPoint(), QRect()
            if not self.has_fx():
                self.hide()

    def paintEvent(self, event: QPaintEvent) -> None:
        has_lights = bool(self.lights and self.level > 0.0)
        if not has_lights and not self.has_fx():
            return
        clip = event.rect()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        c_left, c_top, c_right, c_bottom = clip.left(), clip.top(), clip.right(), clip.bottom()
        if self.trails:
            for x0, y0, x1, y1, alpha, width, kind in self.trails:
                pad = width * 2.4 + 2
                if max(x0, x1) + pad < c_left or min(x0, x1) - pad > c_right:
                    continue
                if max(y0, y1) + pad < c_top or min(y0, y1) - pad > c_bottom:
                    continue
                a = max(0, min(255, round(alpha)))
                if kind > 1.5:
                    col = QColor(218, 232, 248, a)
                elif kind > 0.5:
                    col = QColor(128, 224, 255, a)
                else:
                    col = QColor(self.colour.red(), self.colour.green(), self.colour.blue(), a)
                if kind <= 1.5:
                    glow_col = QColor(col.red(), col.green(), col.blue(), max(0, int(a * 0.28)))
                    glow_pen = QPen(glow_col, width * 2.4)
                    glow_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                    painter.setPen(glow_pen)
                    painter.drawLine(QPointF(x0, y0), QPointF(x1, y1))
                pen = QPen(col, width)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)
                painter.drawLine(QPointF(x0, y0), QPointF(x1, y1))
        if self.rings:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for rx, ry, rad, _max_r, alpha, kind in self.rings:
                if rx + rad + 3 < c_left or rx - rad - 3 > c_right or ry + rad + 3 < c_top or ry - rad - 3 > c_bottom:
                    continue
                a = max(0, min(255, round(alpha)))
                if kind > 1.5:
                    # Perspective elliptical hover-cushion ripple beneath Bit's thrusters
                    painter.setPen(QPen(QColor(135, 226, 255, a), 1.3))
                    painter.drawEllipse(QPointF(rx, ry), rad, rad * 0.36)
                else:
                    col = QColor(140, 230, 255, a) if kind > 0.5 else QColor(255, 186, 98, a)
                    painter.setPen(QPen(col, 1.6))
                    painter.drawEllipse(QPointF(rx, ry), rad, rad)
        if self.puffs:
            painter.setPen(Qt.PenStyle.NoPen)
            for px, py, rad, alpha, _vx, _vy, kind in self.puffs:
                if px + rad + 2 < c_left or px - rad - 2 > c_right or py + rad + 2 < c_top or py - rad - 2 > c_bottom:
                    continue
                a = max(0, min(255, round(alpha)))
                if kind > 2.5:
                    painter.setBrush(QColor(246, 118, 156, a))
                elif kind > 1.5:
                    painter.setBrush(QColor(135, 228, 255, a))
                elif kind > 0.5:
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
        if not self.drop_from.isNull() and light.feet - self.drop_from.y() > 16:
            guide = QColor(self.colour)
            guide.setAlpha(95)
            dash = QPen(guide, 1.2, Qt.PenStyle.DashLine)
            dash.setDashPattern([3.0, 4.0])
            painter.setPen(dash)
            painter.drawLine(QPointF(centre, self.drop_from.y() + 4.0), QPointF(centre, light.feet - 4.0))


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
        """Over the panels: spotlight backdrop behind Bit, floors' light, Bit over it, the picture in front of Bit,
        its words in front of all; keep floating interactive overlays (Quick Tour, Bit UpdateBubble) clickable
        above Bit's glow layer."""
        kids = [kid for kid in self.window().children() if isinstance(kid, QWidget)]
        backdrops = [w for w in kids if w.isVisible() and w.objectName() == "bit-update-spotlight"]
        overlays = [w for w in kids if w.isVisible() and w.objectName() in ("bit-update-bubble", "quick-tour-overlay")]
        want = [*backdrops, self.glow, self.bit, self.card, self.speech, *overlays]
        if kids[-len(want):] != want:
            for w in want:
                w.raise_()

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
        self._air_grabbed = False  # pressed while airborne: pauses flight until drag or click
        self._drag_samples: list[tuple[float, float, float]] = []  # (monotonic_s, x_oct, y_oct) for mouse throws
        self._last_gaze_t = 0.0
        self._pet_last_x: float | None = None
        self._pet_last_dir = 0
        self._pet_strokes = 0
        self._pet_last_t = 0.0
        self._pet_cooldown_t = 0.0
        self._prev_center: QPointF | None = None  # last drawn sprite center for smooth motion trails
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
        self.mails: list[tuple[str, str, str, Callable[[], QPoint | None], Callable[[], QPoint | None]]] = []
        self.mail_times: list[float] = []  # when the last ones flew...
        self.mail_told: dict[str, float] = {}  # ...and when it last did something about which kind
        self.mail_words: tuple[str, str] | None = None  # what it said about it
        self.watched_mail: tuple[Callable[[], QPoint | None], float] | None = None  # what its eyes go after, till when
        self.questions: dict[str, str] = {}  # the sessions with a question open, and its words
        self.ask_due: str | None = None  # Bit is to wonder about one: whose, "" for all of them where it stands
        self.place_of: Callable[[], Callable[[str], QRect | None] | None] = lambda: None  # where a session is, on the screen
        self.asker = single(self, self.ask_again)
        self.sorter = single(self, self.sort_mail)
        self.sorter.setInterval(0)
        self.mail_eyes = QTimer(self)
        self.mail_eyes.setInterval(MAIL_EYES_MS)
        self.mail_eyes.timeout.connect(self.watch_mail)
        self.timers = (self.ticker, self.blinker, self.mover, self.caller, self.dozer, self.breather, self.aimer,
                       self.sorter, self.mail_eyes, self.asker)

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
        if (self.speech is None or not self.isVisible() or area.isNull()
                or self.life.in_closeup() or self.life.hover_sky_landing):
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
        """The window Bit lives on, drawn again as it changes; clicks, drags, petting, and context menu there."""
        self.stage = stage
        stage.moved.connect(self.refloor)
        stage.bit.pressed.connect(self.press)
        stage.bit.dragged.connect(self.drag)
        stage.bit.released.connect(self.release)
        stage.bit.petted.connect(self.on_pet_move)
        stage.bit.menu_asked.connect(self.open_menu)
        self.draw()
        self.resume()

    def set_peek(self, peek: Peek) -> None:
        """Bit by the clock while the window is away: b, motion and the sessions' mood passed on from now."""
        self.peek = peek
        peek.tell(self.way, self.motion)
        peek.set_mood(self.life.working, self.life.waiting + self.life.asking)

    def changed(self) -> None:
        self.life.calm = self.way == "calm" or self.motion == "calm"
        if self.peek is not None:
            self.peek.tell(self.way, self.motion)
        self.hold_still()
        self.pause()
        self.draw()
        self.resume()

    def set_mood(self, working: int, waiting: int, asking: int = 0) -> None:
        """What the sessions do (mood): news wakes Bit; one needing you, a call (by the clock too). asking: how
        many of the waiting have a question for you: no call for those here (set_questions)."""
        if self.peek is not None:
            self.peek.set_mood(working, waiting)
        waiting -= asking
        if not self.life.set_mood(working, waiting, asking):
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

    def set_questions(self, asked: dict[str, str], still_open: Collection[str],
                      place_of: Callable[[str], QRect | None]) -> list[str]:
        """The sessions with a question for you now (questions). One that starts to ask, or asks another: Bit goes
        to its card or row, curious; with several open it stays where it is. An answer (its session is still
        open): a short nod. Returns whose questions are new, for the window to say."""
        before, self.questions = self.questions, dict(asked)
        # The window's own method held weakly, as the stage's: nothing here holds the window.
        self.place_of = weakref.WeakMethod(place_of) if inspect.ismethod(place_of) else (lambda: place_of)
        new = [sid for sid, words in asked.items() if before.get(sid) != words]
        life = self.life
        if not asked:
            self.ask_due = None
            self.asker.stop()
            if self.planned is not None and self.planned[0] == "ask":
                self.planned, life.planned = None, False
            if life.action == "ask" or life.then == "ask":
                life.rest()
                self.draw()
        if new and self.lively():
            self.ask_due = new[0] if len(asked) == 1 else ""
            self.asker.stop()  # the next reminder counts from here
            self.wonder()
        elif not new and any(sid not in asked and sid in still_open for sid in before) and self.free():
            if life.calm:
                life.look("happy", 24)
            else:
                life.start("yes", bitmoves.TRAITS["yes"].frames[0])
            self.dozer.stop()
            self.draw()
        self.go()
        return new

    def free(self) -> bool:
        """Whether Bit can turn to something small now: not while a session calls for you, held, off somewhere,
        in the air or dozing."""
        life = self.life
        return (self.lively() and self.hand is None and not self.dragging and not life.waiting and not life.drowsy()
                and not life.planned and life.goal is None and life.action not in AIR and not life.in_closeup())

    def wonder(self) -> None:
        """Bit turns to the question that is due, once it is free to (arm asks again then)."""
        if self.ask_due is None or not self.free():
            return
        sid, self.ask_due = self.ask_due, None
        if not self.questions or (sid and sid not in self.questions):
            return

        def there() -> QRect | None:
            place_of = self.place_of()
            return place_of(sid) if sid and place_of is not None else None

        if not self.life.calm:
            self.plan("ask", None, None, there)
        elif (at := there()) is not None and self.stage is not None:  # calm: its eyes only
            self.life.look("left" if self.stage.local(at.center()).x() < self.at.center().x() else "right", 24)
            self.draw()
            self.go()

    def ask_again(self) -> None:
        """A question open for a while: a small reminder where Bit stands."""
        if self.questions:
            self.ask_due = ""
        self.go()

    def done(self, at: QRect | None, card: QPixmap | None, where: Callable[[], QRect | None]) -> None:
        """A session done (front's celebrate): Bit walks to it (where, asked once the window has moved it) and
        cheers. On the board, a card that went to another lane: Bit goes to where the card was (at, on the
        screen), a picture of it (card) comes up into its hands, and it carries it to the card's new place, puts
        it down there and cheers. Out of sight: a cheer where Bit stands."""
        self.plan("cheer", at, card, where)

    def mail(self, kind: str, sender: str, to: str, where: Callable[[], QPoint | None],
             there: Callable[[], QPoint | None]) -> None:
        """A message flying in the space: in a team ("team"), between teams or with a lone session ("cross"), your
        own ("you") or one to you ("back"). to: whom it is for, in words; where: it, on the screen, while it flies;
        there: its receiver. Those of one reading are taken together, on the event loop's next turn."""
        now = time.monotonic()
        self.mail_times = [t for t in self.mail_times if now - t < MAIL_RUSH[1]] + [now]
        if self.lively():
            self.mails.append((kind, sender, to, where, there))
            self.sorter.start()

    def sort_mail(self) -> None:
        """What Bit does about the messages just sent: its eyes go after one; between teams it is glad and may fly
        after it, dizzy when there are too many, a spin for one to everyone, a wave for yours. Never while a
        session needs you, while it says something, is held, runs somewhere or dozes: news comes first."""
        mails, self.mails = self.mails, []
        life = self.life
        if (not mails or not self.lively() or self.hand is not None or self.dragging or life.waiting or life.drowsy()
                or life.planned or life.goal is not None or life.action in AIR or life.in_closeup()):
            return
        kind, sender, to, where, there = next((m for m in mails if m[0] == "cross"), mails[-1])
        if life.calm:  # its eyes only, once
            if life.resting() and (at := there()) is not None and self.stage is not None:
                life.look("left" if self.stage.local(at).x() < self.at.center().x() else "right", 24)
                self.draw()
                self.go()
            return
        if self.speech is None or self.speech == self.mail_words:  # its own last word on mail may be cut short
            self.react_to_mail(kind, sender, to, there, mails)
        self.watched_mail = (where, time.monotonic() + MAIL_EYES_MOST)
        self.mail_eyes.start()

    def react_to_mail(self, kind: str, sender: str, to: str, there: Callable[[], QPoint | None], mails: list) -> None:
        now, life = time.monotonic(), self.life
        if len(self.mail_times) >= MAIL_RUSH[0]:
            kind = "rush"
        elif sum(m[1] == sender for m in mails) >= MAIL_ALL:
            kind = "all"
        if kind not in MAIL_GAPS or now - self.mail_told.get(kind, -math.inf) < MAIL_GAPS[kind]:
            return
        self.mail_told[kind] = now
        self.awaited = None
        self.hush()
        if kind == "rush":
            life.start("dizzy", 40)
            self._say_quip("mail_rush")
        elif kind == "all":
            life.start("spin", bitmoves.TRAITS["spin"].frames[0])
            self._say_quip("mail_all")
        elif kind == "you":
            life.start("wave", bitmoves.TRAITS["wave"].frames[0])
            life.look("happy", 36)
        else:
            at = there() if life.rng.random() < MAIL_FLY else None
            if at is None or not self.fly_to(at - QPoint(0, SPRITE_H // 2), quick=True, hold_frames=24):  # over its dot
                life.start("jump", bitmoves.TRAITS["jump"].frames[0])
                life.jumps_left = 1
                life.look("happy", 20)
            self._say_quip("mail", to=to)
        self.mail_words = self.speech
        self.dozer.stop()
        self.draw()
        self.go()

    def watch_mail(self) -> None:
        """Its eyes after the message, till it is there."""
        where, until = self.watched_mail or (lambda: None, 0.0)
        at = where() if self.lively() and time.monotonic() < until else None
        if at is None:
            self.watched_mail = None
            self.mail_eyes.stop()
            self.unhover()
            return
        self.look_at(at)

    def plan(self, then: str, at: QRect | None, card: QPixmap | None, where: Callable[[], QRect | None]) -> None:
        """The news, aimed on the event loop's next turn (the window moves the cards and rows after it tells the
        news). Out of sight, away, with motion off, or held in the hand: nothing runs (the line and the call held
        still say it). News told in one reading: the last aimed, but a call is never lost to a cheer (one needing
        you first), nor a question."""
        if not self.lively() or self.dragging:
            return
        if self.planned is not None and PLANS.index(self.planned[0]) > PLANS.index(then):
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
        elif then == "ask":
            if to is None:
                life.ask()
            else:
                life.run_to(to, "ask")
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
        """Whole-window 2D cursor gaze: gently turn and look toward the mouse while standing, sitting, or hovering."""
        if not (self.lively() and not self.life.calm and not self.dragging
                and (self.life.resting() or self.life.action in ("idle", "sit", "hover"))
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

    def on_pet_move(self, nx: float, ny: float) -> None:
        """Gentle mouse movement back-and-forth across Bit's helmet pets Bit (heart eyes, blush, sparkles)."""
        if not (self.lively() and not self.life.calm and not self.dragging):
            return
        now = time.monotonic()
        if ny > 0.58 or now - self._pet_cooldown_t < 1.8:
            self._pet_last_x, self._pet_last_dir, self._pet_strokes = None, 0, 0
            return
        if now - self._pet_last_t > 0.85:
            self._pet_strokes = 0
            self._pet_last_dir = 0
        self._pet_last_t = now
        if self._pet_last_x is not None:
            dx = nx - self._pet_last_x
            if abs(dx) >= 0.08:
                sign = 1 if dx > 0 else -1
                if self._pet_last_dir and sign != self._pet_last_dir:
                    self._pet_strokes += 1
                self._pet_last_dir = sign
                self._pet_last_x = nx
                if self._pet_strokes >= 2:
                    self._pet_strokes = 0
                    self._pet_last_dir = 0
                    self._pet_cooldown_t = now
                    if self.life.petted():
                        self.dozer.stop()
                        self.draw()
                        self.go()
        else:
            self._pet_last_x = nx

    def _cursor_air_spot(self, global_pos: QPoint, *, exact: bool = False) -> Spot | None:
        """Convert a global pointer pos to a comfy mid-air hover spot (beside cursor, or centered when exact)."""
        if self.stage is None:
            return None
        area = self.stage.area()
        if area.isNull():
            return None
        wide, high = self.room()
        local = self.stage.local(global_pos) - area.topLeft()
        if exact:
            tx = clamp((local.x() - SPRITE_W * 0.5) / OCTANT, wide)
            ty = clamp((local.y() - SPRITE_H * 0.5) / OCTANT, max(0.0, high - 6.0))
            return tx, ty
        side = -SPRITE_W - 14 if local.x() > area.width() * 0.65 else 24
        tx = clamp((local.x() + side) / OCTANT, wide)
        ty = clamp((local.y() - SPRITE_H * 0.65) / OCTANT, max(0.0, high - 6.0))
        return tx, ty

    def _seed_handoff_trail(self, trail_points: list[tuple[QPoint, bool]] | None) -> None:
        """Carry LoadingCard's curved stardust comet wake into Stage.glow so the trail fades out
        naturally across the loading -> flight handoff instead of disappearing in one frame."""
        if not trail_points or self.stage is None:
            return
        pts = [self.stage.local(pt) for pt, _tr in trail_points]
        glow = self.stage.glow
        for i in range(1, len(pts)):
            p0, p1 = pts[i - 1], pts[i]
            is_tr = trail_points[i][1]
            glow.trail(float(p0.x()), float(p0.y()), float(p1.x()), float(p1.y()), plasma=not is_tr)
            if i % 2 == 0:
                glow.puff(float(p1.x()), float(p1.y()), 0.0, -0.15, spark=True)

    def fly_to(self, global_pos: QPoint, *, exact: bool = False, quick: bool = False,
               hold_frames: int = 135, zoom_to: float = 1.0, from_space: bool = False,
               start_global: QPoint | None = None, zoom_from: float | None = None,
               trail_points: list[tuple[QPoint, bool]] | None = None) -> bool:
        """Send Bit flying with its jetpack to hover near (or centered at) global_pos in the window."""
        if not self.lively() or self.life.calm or self.dragging:
            return False
        if self.settle_in() is None:
            return False
        spot = self._cursor_air_spot(global_pos, exact=exact)
        if spot is None:
            return False
        start_spot = self._cursor_air_spot(start_global, exact=True) if start_global is not None else None
        self.awaited = None
        if self.life.fly_to_spot(*self.room(), spot, hold_frames=hold_frames,
                                 asc_frames=(26 if start_spot is not None else (34 if from_space else (24 if quick else None))),
                                 zoom_to=zoom_to, from_space=from_space,
                                 start_spot=start_spot, zoom_from=zoom_from):
            self._seed_handoff_trail(trail_points)
            self.dozer.stop()
            self.draw()
            self.go()
            return True
        return False

    def land_from_sky(self, start_global: QPoint, *, zoom_from: float = 0.8,
                      trail_points: list[tuple[QPoint, bool]] | None = None) -> bool:
        """Smoothly glide Bit down from its distant loading acrobatic coordinate onto a home ledge
        when initial discovery finishes with no update waiting."""
        if not self.lively() or self.life.calm or self.dragging:
            return False
        if self.settle_in() is None:
            return False
        start_spot = self._cursor_air_spot(start_global, exact=True)
        if start_spot is None:
            return False
        self.awaited = None
        if self.life.land_from_sky(*self.room(), start_spot, zoom_from=zoom_from):
            self._seed_handoff_trail(trail_points)
            self.dozer.stop()
            self.draw()
            self.go()
            return True
        return False

    def celebrate_closeup(self) -> None:
        """Joyous star-eyed 360° twirl & sparkle burst when the user copies or finishes an update."""
        life = self.life
        if not self.lively() or life.calm or life.action != "hover":
            return
        life.hover_spin = 18
        life.look("star", 26)
        life.fx_events.append(("burst", life.x, life.y, 0.0, 0.0))
        life.fx_events.append(("ring", life.x, life.y, 0.0, 0.0))
        self.go()

    def end_closeup(self) -> None:
        """Give a cheerful goodbye twirl, then smoothly shrink Bit back down onto its home ledge."""
        life = self.life
        if life.action == "hover" and life.hover_zoom > 1.01:
            asc, hold, desc = life.hover_phase
            if life.beat < asc + hold:
                life.look("happy", 24)
                if not life.calm:
                    life.hover_spin = 14
                life.beat = asc + hold
                life.left = max(1, desc)
                self.go()

    def command(self, name: str, at: QPoint | None = None) -> bool:
        """Run a quick interaction command (from the right-click menu or programmatically)."""
        if name in ("pixels", "calm"):
            self.set_way(name)
            save_way(name)
            return True
        if not self.lively() or self.dragging:
            return False
        life = self.life
        wide, high = self.room()
        self.awaited = None
        if name == "hover":
            ok = life.start_hover(wide, high)
        elif name == "follow":
            if life.action == "hover" and life.hover_follow:
                life.stop_follow()
                ok = True
            else:
                target = self._cursor_air_spot(at) if at is not None else (clamp(wide * 0.5, wide), clamp(high * 0.35, high))
                ok = target is not None and life.start_follow(wide, high, target)
        elif name == "trick":
            ok = life.start_trick(wide, high)
        elif name == "dance":
            if life.on is None:
                life._air_land_then("cheer")
            else:
                life.start("dance", bitmoves.TRAITS["dance"].frames[0])
                life.look("happy", bitmoves.TRAITS["dance"].frames[0])
            ok = True
        elif name == "coffee":
            if life.on is not None:
                life.start("coffee", bitmoves.TRAITS["coffee"].frames[0])
                ok = True
            else:
                ok = False
        elif name == "dangle":
            if life.on is not None:
                life.dangle()
                ok = True
            else:
                ok = False
        elif name == "sleep":
            if life.action == "sleep":
                life.rouse()
            elif life.on is not None:
                life.doze()
            ok = True
        elif name == "wake":
            if life.drowsy():
                life.rouse()
                ok = True
            else:
                ok = False
        elif name == "pet":
            ok = life.petted()
        else:
            return False
        if ok:
            self.dozer.stop()
            self.draw()
            self.go()
        return ok

    def build_menu(self, at: QPoint | None = None) -> QMenu:
        """Sleek dark quick-command menu shown on right-clicking Bit."""
        menu = QMenu(self.stage.window() if self.stage is not None else self)
        menu.setStyleSheet(
            f"QMenu {{ background: {look.PANEL}; color: {look.TEXT}; border: 1px solid {look.LIFTED}; "
            f"border-radius: {look.RADIUS}px; padding: 4px; }}"
            f"QMenu::item {{ padding: 5px 14px; border-radius: 3px; }}"
            f"QMenu::item:selected {{ background: {look.LIFTED}; color: {look.ACCENT}; }}"
            f"QMenu::separator {{ height: 1px; background: {look.LIFTED}; margin: 4px 8px; }}"
        )
        following = self.life.action == "hover" and self.life.hover_follow
        lively_on = self.lively() and not self.life.calm
        if lively_on:
            menu.addAction("Jetpack lift-off").triggered.connect(lambda: self.command("hover"))
            menu.addAction("Stop following" if following else "Follow cursor").triggered.connect(
                lambda: self.command("follow", at)
            )
            menu.addAction("Jetpack trick").triggered.connect(lambda: self.command("trick"))
            menu.addSeparator()
        if self.lively():
            menu.addAction("Dance").triggered.connect(lambda: self.command("dance"))
            menu.addAction("Coffee break").triggered.connect(lambda: self.command("coffee"))
            menu.addAction("Sit on edge").triggered.connect(lambda: self.command("dangle"))
            menu.addAction("Wake up" if self.life.drowsy() else "Take a nap").triggered.connect(
                lambda: self.command("sleep")
            )
            menu.addSeparator()
        next_mode = "calm" if self.way != "calm" else "pixels"
        menu.addAction("Switch to calm mode" if next_mode == "calm" else "Switch to lively mode").triggered.connect(
            lambda: self.command(next_mode)
        )
        return menu

    def open_menu(self, global_pos: QPoint) -> None:
        if self.way == "away" or self.stage is None:
            return
        menu = self.build_menu(global_pos)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(global_pos)

    def _say_quip(self, cue: str, **words_in: str) -> None:
        """Show a tiny, non-intrusive reaction bubble only when Bit has nothing important to say."""
        if self.speech is not None or self.life.waiting or not self.lively():
            return
        words = QUIPS.get(cue)
        if words:
            self.say(self.life.rng.choice(words).format(**words_in),
                     look.ACCENT if cue in ("pet", "trick", "catch") else look.TEXT, 1.8)

    # --- picked up and put down ------------------------------------------------------------------

    def press(self, where: QPoint) -> None:
        """The left button down on Bit (where: on the screen): a click, or a drag once it moves far enough."""
        if self.way == "away" or self.stage is None or self.at.isNull():
            return
        self.hand = self.stage.local(where) - self.at.topLeft()
        self.pressed_at = where
        self.dragging = False
        self._drag_samples.clear()
        self._air_grabbed = self.life.action in AIR and self.life.action != "held"
        if self._air_grabbed:
            self.ticker.stop()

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
            self._air_grabbed = False
            self.pause()
            self.carried = None
            self.life.lift()
            self.light_floors()
        area = self.stage.area()
        wide, high = self.room()
        spot = self.stage.local(where) - self.hand - area.topLeft()
        old_x, old_y = self.life.x, self.life.y
        self.life.x, self.life.y = clamp(spot.x() / OCTANT, wide), clamp(spot.y() / OCTANT, high)
        self.life.pull(self.life.x - old_x, self.life.y - old_y)
        now = time.monotonic()
        if (not self._drag_samples
                or abs(self.life.x - self._drag_samples[-1][1]) > 1e-4
                or abs(self.life.y - self._drag_samples[-1][2]) > 1e-4):
            self._drag_samples.append((now, self.life.x, self.life.y))
        cutoff = now - FLING_WINDOW_S
        while len(self._drag_samples) > 3 and self._drag_samples[0][0] < cutoff:
            self._drag_samples.pop(0)
        self.aim_floors()
        self.draw()
        self.go()

    def _fling_velocity(self, now: float) -> tuple[float, float]:
        """Estimate release throw velocity (octant px/frame) from recent drag samples; (0, 0) for gentle drops."""
        samples = self._drag_samples
        if len(samples) < 3 or now - samples[-1][0] > FLING_STALE_S:
            return 0.0, 0.0
        cutoff = now - FLING_WINDOW_S
        recent = [s for s in samples if s[0] >= cutoff]
        if len(recent) < 3:
            recent = samples[-3:]
        t0, x0, y0 = recent[0]
        t1, x1, y1 = recent[-1]
        span = t1 - t0
        if span < FLING_MIN_SPAN_S:
            return 0.0, 0.0
        # Require a coherent throw stroke: the final two segments must move in the same general direction
        # (prevents reversal jitter or single-frame teleports from triggering an accidental fling).
        p0, p1, p2 = recent[-3], recent[-2], recent[-1]
        d1x, d1y = p1[1] - p0[1], p1[2] - p0[2]
        d2x, d2y = p2[1] - p1[1], p2[2] - p1[2]
        if d1x * d2x + d1y * d2y <= 0.0:
            return 0.0, 0.0
        if p2[0] - p1[0] < 0.002 and math.hypot(d2x, d2y) > 20.0:
            return 0.0, 0.0
        vx_all = (x1 - x0) / span
        vy_all = (y1 - y0) / span
        mid = len(recent) // 2
        tail_dt = t1 - recent[mid][0]
        if tail_dt >= 0.005:
            vx_tail = (x1 - recent[mid][1]) / tail_dt
            vy_tail = (y1 - recent[mid][2]) / tail_dt
            vx_s = vx_all * 0.40 + vx_tail * 0.60
            vy_s = vy_all * 0.40 + vy_tail * 0.60
        else:
            vx_s, vy_s = vx_all, vy_all
        scale = FRAME_MS / 1000.0
        return vx_s * scale, vy_s * scale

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
        drop_from = QPoint(area.x() + round(life.x * OCTANT) + SPRITE_W // 2,
                           area.y() + round(life.y * OCTANT) + SPRITE_H - 6)
        stage.glow.aim(onto.name, QRect(area.x() + round(onto.holds(life.x) * OCTANT), 0, SPRITE_W, 1), drop_from)

    def release(self, where: QPoint) -> None:
        """The button let go: a quick flick flings Bit across the window with wall/floor bounces; a gentle drag
        lets Bit fall onto the floor under it (motion off: on it at once), kept in config.json; no drag, a click."""
        if self.hand is None:
            return
        self.drag(where)
        self.hand = None
        if not self.dragging:
            self._air_grabbed = False
            self._drag_samples.clear()
            self.poke()
            return
        vx, vy = self._fling_velocity(time.monotonic())
        self._drag_samples.clear()
        self._air_grabbed = False
        self.dragging = False
        self.stage.glow.dim(GLOW_MS.get(self.motion, 0))
        life = self.life
        life.set_ledges(self.ledges())
        if self.motion != "off" and self.way != "away" and not life.calm and math.hypot(vx, vy) >= FLING_MIN:
            life.fling(vx, vy)
        else:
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
        """The frame timer while Bit moves (or world-space fx finish fading); still, the single-shot timers."""
        if not self.lively():
            self.ticker.stop()
            return
        has_fx = self.stage is not None and self.stage.glow.has_fx()
        if self.life.moving() or has_fx:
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
        if self.questions:
            once(self.asker, ASK_AGAIN_MS)
            self.wonder()
        if not (life.working or life.waiting or life.asking or life.drowsy()):
            once(self.dozer, DOZE_MS)
        if asleep and not life.calm:
            once(self.breather, SLEEP_MS)

    def pause(self) -> None:
        for timer in self.timers:
            timer.stop()
        self.planned, self.life.planned = None, False
        self.mails, self.watched_mail, self.ask_due = [], None, None

    def resume(self) -> None:
        if self.lively():
            self.go()

    def step(self) -> None:
        prev_center = QPointF(self.at.center()) if not self.at.isNull() else None
        self.life.advance(*self.room())
        if self.life.landed_place is not None:
            name, along = self.life.landed_place
            self.life.landed_place = None
            save_place(name, along)
        quip, self.life.quip_event = self.life.quip_event, ""
        if quip:
            self._say_quip(quip)
        self.draw()
        if self.stage is not None:
            glow = self.stage.glow
            glow.tick_puffs()
            area = self.stage.area()
            if self.life.fx_events:
                events, self.life.fx_events = self.life.fx_events, []
                for kind, ox, oy, nx_dir, ny_dir in events:
                    px = area.x() + ox * OCTANT + SPRITE_W / 2.0
                    py = area.y() + oy * OCTANT + SPRITE_H * (0.85 if kind == "floor" else 0.50)
                    if kind == "wall":
                        glow.ring(px, py, max_rad=20.0, plasma=False)
                        for k in (-1, 0, 1):
                            glow.puff(px, py + k * 4.0, nx_dir * 1.5 + self.life.rng.uniform(-0.4, 0.4),
                                      ny_dir * 1.2 + k * 0.7, spark=True)
                    elif kind == "floor":
                        for sx in (-1.3, 1.3):
                            glow.puff(px + sx * 6.0, py, sx * 1.1, -0.5, spark=False)
                    elif kind == "ring":
                        glow.ring(px, py + 12.0, max_rad=26.0, plasma=True)
                    elif kind == "heart":
                        for k in (-1, 0, 1):
                            glow.puff(px + k * 8.0, py - 10.0, k * 0.45, -1.05 - abs(k) * 0.15, rose=True)
                    elif kind in ("burst", "spark"):
                        for ang in (0.0, 1.57, 3.14, 4.71):
                            glow.puff(px, py, math.cos(ang) * 1.4, math.sin(ang) * 1.4, plasma=True)
            jet = self.life.jetpack_state()
            if jet is not None and not self.at.isNull():
                thrust, phase, direc = jet
                lean_rad = math.radians(self.life.posed.lean if self.life.posed is not None else 0.0)
                ex_x, ex_y = -math.sin(lean_rad), math.cos(lean_rad)
                hovering = thrust <= 0.82
                if hovering:
                    # Buoyant mid-air cushion: twin soft downward plasma wisps + periodic perspective ripple
                    cx_h = float(self.at.center().x())
                    by_h = float(self.at.bottom()) - 5.0
                    if phase % 2 == 0:
                        spread_dir = -1.0 if (self.life.beat // 2) % 2 == 0 else 1.0
                        glow.puff(cx_h + spread_dir * 6.0 + ex_x * 6.0, by_h,
                                  spread_dir * 0.45 + ex_x * 0.5, 0.82, spark=False)
                    if phase == 1:
                        glow.puff(cx_h + ex_x * 6.0 + self.life.rng.uniform(-4.5, 4.5), by_h - 1.0,
                                  ex_x * 0.8 + self.life.rng.uniform(-0.35, 0.35), 1.05, plasma=True)
                    if self.life.action == "hover" and self.life.beat % 22 == 0:
                        glow.ring(cx_h, by_h + 7.0, max_rad=max(18.0, self.at.width() * 0.34), cushion=True)
                else:
                    if phase % 2 == 0:
                        nx = self.at.center().x() + ex_x * 10.0 - direc * 4.0
                        ny = self.at.bottom() - 7.0
                        glow.puff(nx + self.life.rng.uniform(-4.0, 4.0), ny,
                                  ex_x * 1.1 + self.life.rng.uniform(-0.25, 0.25),
                                  ex_y * 0.75, spark=False)
                    if phase == 1:
                        nx = self.at.center().x() + ex_x * 9.0 + self.life.rng.uniform(-4.0, 4.0)
                        ny = self.at.bottom() - 8.0
                        glow.puff(nx, ny, ex_x * 1.5, ex_y * 1.35, spark=True, plasma=False)
                if (not hovering and prev_center is not None
                        and math.hypot(self.life.vel_x, self.life.vel_y) >= 0.55):
                    now_c = QPointF(self.at.center())
                    glow.trail(prev_center.x(), prev_center.y(), now_c.x(), now_c.y(),
                               plasma=(self.life.action != "fall"))
            elif self.life.action == "fall" and not self.at.isNull() and self.life.fall_speed >= 1.1:
                # Crisp upward wind-rush lines streaming past Bit's shoulders during fast free-fall
                cx_f, cy_f = float(self.at.center().x()), float(self.at.center().y())
                streak_len = 14.0 + min(22.0, self.life.fall_speed * 5.0)
                if self.life.beat % 2 == 0:
                    side = -1.0 if (self.life.beat // 2) % 2 == 0 else 1.0
                    sx = cx_f + side * (SPRITE_W * 0.42 + self.life.rng.uniform(0.0, 6.0))
                    glow.trail(sx, cy_f + 4.0, sx, cy_f - streak_len, wind=True)
            elif self.life.action == "fling" and not self.at.isNull():
                speed = math.hypot(self.life.fling_vx, self.life.fling_vy)
                if prev_center is not None and speed >= 2.4:
                    now_c = QPointF(self.at.center())
                    glow.trail(prev_center.x(), prev_center.y(), now_c.x(), now_c.y(), plasma=False)
                if self.life.beat % 2 == 0 and speed >= 2.2:
                    glow.puff(self.at.center().x(), self.at.center().y(),
                              -self.life.fling_vx * 0.25, -self.life.fling_vy * 0.25, spark=False)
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
        if self.life.resting() and not (self.life.working or self.life.waiting or self.life.asking):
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
            key, pixmap = self.sprites.get(
                self.life.picture(self.accent),
                jetpack=self.life.jetpack_state(),
                airborne=self.life.action in AIR,
            )
            area = stage.area()
            scale = self.life.scale()
            base_x = area.x() + round(self.life.x * OCTANT)
            base_y = area.y() + round(self.life.y * OCTANT)
            if abs(scale - 1.0) > 0.01:
                sw, sh = max(4, round(SPRITE_W * scale)), max(4, round(SPRITE_H * scale))
                cx, cy = base_x + SPRITE_W // 2, base_y + SPRITE_H // 2
                at = QRect(cx - sw // 2, cy - sh // 2, sw, sh)
            else:
                at = QRect(base_x, base_y, SPRITE_W, SPRITE_H)
            held = self.held_place(at)
        if held is None and self.life.then != "catch":
            self.carried = None  # put down, or let go (none on its way to its hands)
        if stage is not None:
            if key is not None and pixmap is not None and not at.isNull():
                scale = self.life.scale()
                mask = self.sprites.mask(key)
                draw_key = key
                if abs(scale - 1.0) > 0.01:
                    mask = QRegion() if scale < 0.45 else QTransform.fromScale(scale, scale).map(mask)
                    draw_key = (key, round(scale, 2))
                stage.show(at, pixmap, draw_key, mask, held, self.carried)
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
        self.hand, self.dragging, self._air_grabbed = None, False, False
        self._drag_samples.clear()
        if self.stage is not None:
            self.stage.glow.clear_puffs()
            self.stage.glow.dim(0)
        self.draw()  # its panel closed: no Bit anywhere

    _PET_EVENTS = frozenset({
        QEvent.Type.MouseMove,
        QEvent.Type.HoverMove,
        QEvent.Type.WindowStateChange,
        QEvent.Type.Leave,
    })

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        etype = event.type()
        if etype not in self._PET_EVENTS:
            return False
        if etype == QEvent.Type.MouseMove:
            if (self.way != "away" and self.motion != "off" and not self.life.calm and not self.dragging
                    and isinstance(event, QMouseEvent) and event.buttons() == Qt.MouseButton.NoButton
                    and isinstance(watched, QWidget) and watched.window() is self.window()):
                gpos = event.globalPosition().toPoint()
                if self.life.action == "hover" and self.life.hover_follow:
                    spot = self._cursor_air_spot(gpos)
                    if spot is not None:
                        self.life.follow_target = spot
                if self.life.land_bounce == 0 and (self.life.resting() or self.life.action in ("idle", "sit", "hover")):
                    now = time.monotonic()
                    if now - self._last_gaze_t >= 0.05:
                        self._last_gaze_t = now
                        self.look_at(gpos)
            return False
        if etype == QEvent.Type.HoverMove:
            if (self.way != "away" and self.motion != "off" and not self.life.calm and not self.dragging
                    and isinstance(event, QHoverEvent) and QApplication.mouseButtons() == Qt.MouseButton.NoButton
                    and isinstance(watched, QWidget) and watched.window() is self.window()):
                gpos = watched.mapToGlobal(event.position().toPoint())
                if self.life.action == "hover" and self.life.hover_follow:
                    spot = self._cursor_air_spot(gpos)
                    if spot is not None:
                        self.life.follow_target = spot
                if self.life.land_bounce == 0 and (self.life.resting() or self.life.action in ("idle", "sit", "hover")):
                    now = time.monotonic()
                    if now - self._last_gaze_t >= 0.05:
                        self._last_gaze_t = now
                        self.look_at(gpos)
            return False
        if etype == QEvent.Type.WindowStateChange and watched is self.window():
            if self.lively():
                self.resume()
            else:
                self.pause()
        elif etype == QEvent.Type.Leave and watched is self.window():
            self.unhover()
        return False
