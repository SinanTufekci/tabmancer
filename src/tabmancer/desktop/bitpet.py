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
stands. While the window is away (minimised or in the tray), Bit holds on to the taskbar's edge by the clock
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
import itertools
import math
import random
import time
import weakref
from collections.abc import Callable, Collection, Iterable, Mapping
from datetime import date
from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QContextMenuEvent,
    QHideEvent,
    QHoverEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
    QRadialGradient,
    QRegion,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDockWidget,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QTextEdit,
    QWidget,
)
from shiboken6 import isValid

from .. import bitart, bitmoves
from ..config import merge_json, read_json
from ..rowwords import SPINNING
from ..sessions import Exit, Session, Status
from ..viewmodel import asks_words, at_limit, in_turn, needs_attention
from . import bitacts, bitair, bitfine, bitoften, bitsays, bitspells, bitstunts, look, stafflight
from .bitbody import Body, Glide
from .bitflight import Flight, Now, Plan, upright
from .bitspeech import BUBBLE_EDGE, UPDATE_CARD, Speech, Spoken

if TYPE_CHECKING:
    from .peek import Peek

FPS = 30
FRAME_MS = 1000 // FPS
CELL = bitfine.CELL  # the window's Bit: its own box is 66x48 (bitart.size), its picture larger (bitfine.OVER)
RENDER_SCALE = 2.0  # a picture for no one screen: twice as sharp as it is large
SPRITE_W, SPRITE_H = bitart.size(CELL)
KNEEL = {0.5: 13, 1.0: 24}  # and of a landing on its knee: from some way up, and from high
KNEEL_FROM, KNEEL_FULL = 24.0, 55.0  # octant pixels it came down at least
KNEELS = True
FLUNG = -0.35  # its cape is blown up past its head only as it falls: otherwise so far at the most
LAND_FRAMES = 7  # frames of landing squash & rebound after a hop or drop (not in calm / motion off)
OCTANT = CELL[0] / 2  # screen pixels a terminal octant pixel, which bitmoves' speeds go in
HELD_MS, HOLD_MS = 1500, 60_000  # what it says stays after the pointer left it, at the least; and with it on, at the most
BLINK_MS = (3500, 8000)
MOVE_MS = (6_000, 16_000)  # a lively move this often, standing about...
WORK_MOVE_MS = (5_000, 14_000)  # ...and at the laptop this often while sessions work
CALL_FOR = 48  # frames of a call (bitmoves' call: the arms up, waved and down again)
CALL_GAP_MS = 8_000  # between two calls while a session needs you
ASK_AGAIN_MS = 180_000  # a question of a session's still open: Bit wonders about it again, this seldom
GIFT_WAITS = 600.0  # seconds the week's present waits for you to have answered everybody; then it comes all the same...
GIFT_CALM = 60.0  # ...once nobody new has needed you for so long
CALL_HELD = 20  # motion off: a call held still at this frame, its arms up
LEAST_ROOM = 10  # octant pixels a stroll goes at least: a place picked nearer, and Bit looks about instead
DOZE_MS = 90_000  # this long without news, nothing at work and nobody waiting: Bit dozes off (the terminal's)
SLEEP_MS = 200  # asleep: a picture of its breathing this often, SLEEP_STEP frames on
SLEEP_STEP = 6
JUMP_SPEED = 0.45
FIDGETS = {"glance": 38, "toe": 30, "up": 26, "breath": 34}  # standing, small things it does (stand_about), in frames
DIZZY_CLICKS = 3  # clicks this close together (CLICK_S) make Bit dizzy
CLICK_S = 1.5
TRIP = {"hurry": 2.4, "walk": 1.2, "carry": 1.6, "alarm": 2.4}  # octant pixels a frame on a run to a place (calm: walking)
RUN = 10 ** 6  # a run's frames: it ends where it goes, not by count
CATCH = 10  # frames a card's picture takes to come up into Bit's hands...
DROP = 8  # ...and to go down into its card's place
DRAWN = {
    "held": "jump",
    "hop": "jump",
    "hover": "jump",
    "fall": "jump",
    "fling": "jump",
    "rite": "jump",
}  # the window's own, drawn calm (lively: bitair)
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
SLIM_FROM, SLIM_TO = 10, 55  # the columns of its 66 px box a slim move draws Bit on (measured over every pose; its light goes on)
SLIM = frozenset(("idle", "look", "tap", "coffee", "sit", "walk", "carry", "work", "think", "read", "fix", "spin",
                  "worried", "nod", "sleep"))  # the moves that stay in those columns: the others reach out past them
SLIM_INSTEAD = {"yawn": "nod", "wake": "look", "jump": "look", "dizzy": "worried", "stretch": "idle",
                "whistle": "idle", "wave": "look", "skip": "walk", "hurry": "walk", "idea": "look", "alarm": "look",
                "dance": "spin", "cheer": "spin", "call": "look", "petted": "idle", "dangle": "sit",
                "gift": "look"}  # what a slim floor does instead of a wide move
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
NEWS_FRAMES = 110  # at most, a flight on its way to a session that needs you, or is done
MISSED_S = 20.0  # news told while Bit was lent: a session done is no news after this
HOME_FRAMES = 90  # at most, in from beyond the window's edge (Pet.come_from): it is awaited there
JET_STYLES = ("arc", "swoop", "hover", "loop")
HOVER_PACE = 1.25  # smooth buoyant climb/descent speed in octant px/frame (~112 px/s)
HOVER_ASCENT = (26, 240)  # min/max frames to climb from floor to mid-air hover spot
HOVER_HOLD = (105, 195)  # 3.5 to 6.5 s suspended mid-air on steady thrusters
HOVER_DESCENT = (28, 240)  # min/max frames to cruise from hover spot down to landing floor
FOLLOW_FRAMES = 320  # ~10.5 s of interactive jetpack follow-cursor flight
TRICK_HOLD = 108  # ~3.6 s sweeping aerobatic jetpack show
PET_FRAMES = 46  # ~1.5 s happy head-petting reaction
DANGLE_FRAMES = (95, 165)  # ~3.2 to 5.5 s sitting & dangling legs off an elevated ledge
GRAVITY = 0.18  # octant pixels a frame, a frame: a drop falls slow at first and faster on (no faster than FALL_MOST)
FALL_MOST = 4.0
FALL_SLIDE = 1.5  # octant pixels a frame it drifts across while falling, onto its floor's span
FLING_MIN = 1.35  # octant px/frame release speed to launch a throw instead of a gentle drop
FLING_WINDOW_S = 0.12  # rolling time window for estimating mouse throw velocity
FLING_MIN_SPAN_S = 0.010  # minimum real drag span so instant synthetic jumps drop cleanly
FLING_STALE_S = 0.08  # pausing still longer than this before releasing drops gently
QUIPS: dict[str, tuple[str, ...]] = {
    "pet": ("♡", "hehe!", "♪"),
    "again": ("again!", "again, again!"),
    "catch": ("woohoo!", "liftoff!"),
    "trick": ("wee!", "zoom!"),
    "follow": ("on it!", "zoom!"),
    "wake": ("yawn...", "awake!"),
    "gift": ("Your week! W shows it.",),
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
PLANS = ("cheer", "worried", "ask", "call")  # the news Bit runs for, the one that comes first last
ALARM_FROM = 3  # this many sessions needing you at once: it comes running with its arms over its head
# News in Space: Bit goes up to the session's head, and stays there so many frames before it goes home.
VISITS = {"call": 150, "alarm": 165, "ask": 140, "cheer": 100, "worried": 120}
VISIT_PACE = 3.4  # octant pixels a frame on its way there, between VISIT_FRAMES
VISIT_FRAMES = (30, 105)
GUEST = QSize(82, 72)  # the free room it asks for by a head: its box, and round it what it leans out of that and its flames
GUEST_AT = QPoint((GUEST.width() - 66) // 2, 6)  # its box in there
FLAMES, NAME = 16, 26  # pixels its flames reach under it, and a head's name under the head: it flies past clear of both
GUEST_MS = 500  # the heads move, and the view: its place there asked for again this often
OVER_BIT = (UPDATE_CARD, "quick-tour-card")  # drawn over Bit (Stage.raise_all)
# Open for you to read or answer, wherever in the window it is: no trick by itself then.
READING = (*OVER_BIT, "canvas-answer-card", "canvas-permit-card", "away-cover", "loading")
AIR = ("held", "hop", "hover", "fall", "fling", "stunt", "rite")  # off its floor
FLYING = ("fling", "stunt", "rite")  # thrown, in a trick, and up to closed sessions with its staff: on a way planned to its end (bitflight), drawn twice as often
FLY_MS = 16  # a frame then
FLYING_YET_MS = 60  # news while it flies: this often it is seen whether it is down
PER_FRAME = OCTANT * FPS  # pixels a second in an octant pixel a frame
AGAIN = 0.35  # of its landings after a throw, how often it asks for more
SHOWS = 0.12  # of the tricks you ask for, how often it makes a show of it
TRAIL = 24.0  # pixels a frame (1,500 a second) from which the line behind a throw thins out sooner
CALLING = ("call", "ask", "alarm")  # it wants you
ERRANDS = ("carry", "catch", "drop")  # its hands are full
RITE_S = 14.0  # it stands there with its staff at the longest
REARS, STANDS = 9.0, 0.6  # pixels it goes up by before that; seconds it stands on what it struck, before its jetpack holds it again
STRUCK = ("right", "left", "squash", "head_y", "lean", "lift")
FLAME_MS = 260  # still: this often its staff's flame is another
CURSOR = (True,) * 4 + (False,) * 4 + (True,) * 4 + (False,)
REST = "rest"  # standing still: the idle pose at its first frame, the same picture until something happens
STILL = (REST, "sleep")
QUICK = {"held": 1.5, "fall": 1.7, "fling": 3.2, "stunt": 3.2, "rite": 2.6, "hop": 1.25, "hover": 1.15}  # how much quicker its parts follow (bitbody)
LEAP = 20.0  # pixels in a frame: no step along a floor is as long
DROWSY = ("yawn", "nod", "sleep")
SLIM_OK = SLIM | {REST, "catch", "drop", "conjure"}  # what a slim floor lets it do (a carry's catch and drop draw as a carry)
WAYS = ("pixels", "calm", "away")  # b, in turn: lively, calm, away
SAID = {"pixels": "Tabmancer, lively.", "calm": "Tabmancer, calm: fewer moves, no hops.", "away": "Tabmancer is away: b brings it back."}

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


question_words = asks_words  # 'api asks: Auth method?', as the desktop note says it


def mood(sessions: Iterable[Session], hidden: Iterable[str] = ()) -> tuple[int, int]:
    """(at work, needing you) among the open sessions in sight; one that asks you something is not at work,
    whatever its state says."""
    out_of_sight = set(hidden)
    open_now = [s for s in sessions if s.exit is Exit.RUNNING and s.session_id not in out_of_sight]
    return (sum(s.live_state.lower() in SPINNING and not needs_attention(s) for s in open_now),
            sum(map(needs_attention, open_now)))


def at_work(sessions: Iterable[Session]) -> set[str]:
    """The open ones at work, or with something of theirs still running in the background."""
    return {s.session_id for s in sessions if s.exit is Exit.RUNNING and not needs_attention(s)
            and (s.live_state.lower() in SPINNING or bool(s.aside))}


def questions(sessions: Iterable[Session], hidden: Iterable[str] = ()) -> dict[str, str]:
    """The open sessions in sight with a question on their screen for you: session id -> the question, in short."""
    out_of_sight = set(hidden)
    return {s.session_id: s.asks for s in sessions if s.asks and not at_limit(s) and s.session_id not in out_of_sight}


def wanting(sessions: Iterable[Session], hidden: Iterable[str] = ()) -> list[str]:
    """The open sessions in sight that need you, a question or a permission, the one that has waited longest first."""
    out_of_sight = set(hidden)
    return [s.session_id for s in sorted((s for s in sessions if needs_attention(s) and s.session_id not in out_of_sight),
                                         key=in_turn)]


def stopped(before: Mapping[str, Session], now: Mapping[str, Session], hidden: Iterable[str] = ()) -> list[str]:
    """The sessions in sight, open at the last reading, that a usage limit has stopped since, or that lost their connection.
    Not one cut off: closing a session at work reads so too."""
    def down(session: Session) -> bool:
        return at_limit(session) or session.status is Status.DROPPED

    out_of_sight = set(hidden)
    return [sid for sid, session in now.items() if down(session) and sid not in out_of_sight
            and (was := before.get(sid)) is not None and was.exit is Exit.RUNNING and not down(was)]


def rgb(colour: str) -> bitart.Colour:
    return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)


def weakly(asked: Callable) -> Callable:
    """A window's own method held weakly: nothing here holds the window (closed, it goes at once)."""
    return weakref.WeakMethod(asked) if inspect.ismethod(asked) else (lambda: asked)


def bowed(a: Spot, bow: Spot, b: Spot, u: float) -> Spot:
    """A way from a to b, drawn to one side by bow, u of it gone."""
    v = 1 - u
    return tuple(v * v * s + 2 * u * v * m + u * u * e for s, m, e in zip(a, bow, b, strict=True))


def way_round(by: Spot, far: Spot, off: tuple[float, float, float, float], wide: float, high: float) -> Spot:
    """How to bow the way between a place by a head (by) and somewhere else, so that Bit does not cross the head and the name
    under it (off: left, top, right, bottom, where its corner is not to be). The shortest that does; the straight one if
    nothing is in its way."""
    left, top, right, bottom = off
    aside = 1 if by[0] >= (left + right) / 2 else -1  # its own side of the head
    bows = [((by[0] + far[0]) / 2, (by[1] + far[1]) / 2)]
    bows += [(by[0] + aside * out, by[1] + over) for out in (0, 12, 25, 45, 70) for over in (0, -15, 15, -30, 30, -50, 50, -80, 80, -115, 115)]

    def cost(bow: Spot) -> float:
        way = [bowed(by, bow, far, n / 40) for n in range(41)]
        crossed = sum(left < x < right and top < y < bottom for x, y in way)
        outside = sum(not (0 <= x <= wide and 0 <= y <= high) for x, y in way)
        return 1000.0 * (crossed + outside) + sum(math.dist(p, q) for p, q in itertools.pairwise(way))

    return min(bows, key=cost)


def rise_under(y0: float, y1: float, rise: float, top: float = 0.0) -> float:
    """How high a flight from y0 to y1 may arc over the way there: rise, or less where it would go out at the window's top."""
    top = min(top, y0, y1)
    return min([rise, *((y0 + (y1 - y0) * bitmoves.ease(n / 24) - top) / math.sin(math.pi * n / 24) for n in range(1, 24))])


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
    only the slim moves there. deep: how far down its panel goes over Bit: let go behind it, Bit comes up onto it."""

    name: str
    y: float
    left: float
    right: float
    slim: bool = False
    deep: float = 0.0

    def holds(self, x: float) -> float:
        """x, or the end of the floor nearest it."""
        return max(self.left, min(x, self.right))

    def along(self, x: float) -> float:
        """How far along the floor x is, 0 to 1."""
        return (self.holds(x) - self.left) / (self.right - self.left) if self.right > self.left else 0.0

    def at(self, along: float) -> float:
        return self.left + max(0.0, min(1.0, along)) * (self.right - self.left)


def in_sight(ledge: Ledge, over: Ledge) -> Ledge | None:
    """The part of a floor (the longer one) where Bit is not behind the panel of `over`; None: behind it all along."""
    wide, high = SPRITE_W / OCTANT, SPRITE_H / OCTANT
    top = over.y + high  # its upper edge: where Bit's feet are on it
    if ledge.y + high <= top or ledge.y >= top + over.deep:
        return ledge
    ends = [(ledge.left, min(ledge.right, over.left - wide)), (max(ledge.left, over.right + wide), ledge.right)]
    left, right = max(ends, key=lambda span: span[1] - span[0])
    return dataclasses.replace(ledge, left=left, right=right) if right >= left else None


def grew(was: Ledge, now: Ledge) -> bool:
    """Whether a floor only got longer or shorter where it is (a bar whose word comes out): its height as before, and
    an end or its middle too."""
    def same(a: float, b: float) -> bool:
        return abs(a - b) <= 0.5  # a bar's middle is rounded to whole pixels

    return (same(was.y, now.y) and was.slim == now.slim and abs((was.right - was.left) - (now.right - now.left)) > 1e-6
            and (same(was.left, now.left) or same(was.right, now.right)
                 or same(was.left + was.right, now.left + now.right)))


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
        self.body = Body()  # the weight between the pose a move wants and the one seen
        self.flame = 0  # its staff's flame flickers with these, by the frame as it moves and now and then as it is still
        self.blinks = 0
        self.cursor = 0  # frames left of its eyes going off and on, as a terminal's cursor does
        self.glide = Glide()  # a walk seen setting off and stopping
        self.side = 0  # the way it looks about, taken as the move starts
        self.stance = 0  # standing: its weight on one foot (-1, 1) or both
        self.fidget, self.fidget_for = "", 0  # standing: something small it does, and the frames left of it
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
        self.flew = False  # its last move by itself was a flight (next_move)
        self.last_flight_from = ""  # avoids ping-ponging right back to the previous panel
        self.ahead: Spot | None = None  # a run's place past a hop onto another floor
        self.fall_to: str | None = None  # the floor a drop falls onto
        self.fall_speed = 0.0
        self.land_bounce = 0  # frames left of landing squash & dust after a drop or hop
        self.land_for, self.land_cool = LAND_FRAMES, 0.0  # how long this landing is, and how much of a show
        self.high_at = 0.0  # the highest it was in this flight or fall
        self.riding = self.winging = 0.0  # how far it is on its staff, or on its wings
        self.siding, self.facing_to, self.tipped = 1.0, 1, 0.0  # which way its staff points under it, and how far over it is
        self.aiming = 0.0
        self.land_impact = 1.0  # scales landing squash & dust intensity (drops, throws, landings)
        self.drag_swing = 0.0  # spring-damper horizontal pendulum angle while dragged
        self.drag_swing_vel = 0.0  # angular velocity for natural overshoot & settle
        self.drag_lift = 0.0  # vertical drag inertia (moving up stretches, down floats arms)
        self.drag_lift_vel = 0.0
        self.drag_shake = 0.0  # rapid back-and-forth shake meter -> cute dizzy/giggly reaction
        self._last_pull_dir = 0
        self.flight: Flight | None = None  # thrown, or in a trick: the way it goes, planned to its end (bitflight)...
        self.now: Now | None = None  # ...where it is in it...
        self.onto: str | None = None  # ...the floor it ends on (none: in the air)...
        self.planned_in: tuple = ()  # ...and the room it was planned in
        self.pace_of = 1.0  # as fast as planned, or slower
        self.air = 0.0  # seconds in it
        self.rite_side = 1  # to which side the sessions are that it brings back
        self.at_it = False
        self.thrown: Spot | None = None  # let go so fast, not planned yet
        self.flown_for = self.glad = ""  # what it does once it is down, and once it has stood there a moment
        self.then_do = ""  # the news it came down for
        self.last_trick = ""
        self.may_trick = True  # there is nothing it would be in the way of (Pet.tricks_now)
        self.taken: list[tuple[float, float, float, float]] = []  # what a trick is not to be over for long, in pixels...
        self.rather_not: list[tuple[float, float, float, float]] = []  # ...and the panels, where there is a way beside them
        self.hover_start: Spot = (0.0, 0.0)
        self.hover_spot: Spot = (0.0, 0.0)  # mid-air suspended hover anchor
        self.hover_end: tuple[Spot, str] | None = None  # (landing_spot, ledge_name) after hover
        self.hover_phase: tuple[int, int, int] = (26, 140, 34)  # (ascent, hold, descent) frames
        self.hover_drift: tuple[float, float] = (8.0, 3.0)  # gentle sky-patrol figure-8 amplitude
        self.hover_from_air = False
        self.hover_spin = 0  # playful click-triggered mid-air twirl frames
        self.hover_trick = ""  # "", "figure8", or "barrel" aerobatic jetpack show
        self.gift = False  # its flight brings the week's present, opened where it lands
        self.hover_follow = False  # true while steering alongside the mouse cursor
        self.visiting = ""  # in Space, up at a session's head for news: which (VISITS)...
        self.visit_to: Spot = (0.0, 0.0)  # ...where by it (its head moves: Pet.keep_beside)...
        self.visit_side = 1  # ...and to which side of Bit the head is
        self.visit_off = (0.0, 0.0, 0.0, 0.0)  # where Bit's corner is not to be: it would be over the head or its name
        self.visit_bow: Spot = (0.0, 0.0)  # its way up there, and home, goes round that
        self.follow_target: Spot | None = None  # live cursor anchor in octant coords
        self.hover_heart = 0  # frames of happy heart reaction if petted while hovering
        self.vel_x = 0.0  # last frame motion in octant px (aligns lean & exhaust)
        self.vel_y = 0.0
        self.air_lean = 0.0  # spring-smoothed aerodynamic bank angle (-24..+24 deg) while gliding/falling
        self.fall_origin_y = 0.0  # starting height of a drop (detects tall drops for wind & brace flare)
        self.fall_flare = False  # true during last-instant emergency jetpack cushion flare before touchdown
        self.fx_events: list[tuple[str, float, float, float, float]] = []  # world-space bursts for Pet.step()
        self.quip_event = ""  # short optional reaction bubble cue consumed by Pet.step()
        self.landed_place: tuple[str, float] | None = None  # set when a throw settles so Pet persists bit_on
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
        end will do); behind a panel that covers it, that one's; none under it, the nearest at all."""
        reach = SPRITE_W / 2 / OCTANT
        for ledge in self.ledges:
            if ledge.y <= y <= ledge.y + ledge.deep and ledge.left - reach <= x <= ledge.right + reach:
                return ledge
        below = [ledge for ledge in self.ledges
                 if ledge.left - reach <= x <= ledge.right + reach and ledge.y >= y - 1e-6]
        if below:
            return min(below, key=lambda ledge: ledge.y - y)
        return min(self.ledges, key=lambda ledge: math.dist((ledge.holds(x), ledge.y), (x, y)), default=None)

    def set_ledges(self, ledges: Iterable[Ledge]) -> None:
        """The floors now (the window resized, panels moved, closed, raised): on one still there, Bit stays as far
        along it, at its height; on one that only grew or shrank in a window as it was, Bit stands still while there is
        floor under it (else it would slide with no step taken); its floor gone, it falls onto the one under it; on none yet, it stands on that
        one at once. Held in the hand, hopping or falling: on as it is (a hop or a fall finds its floor again
        where it ends)."""
        was, bottom = self.ledge(), self.bottom()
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
            still = bottom is not None and bottom == self.bottom() and grew(was, now)

            def put(x: float) -> float:
                return now.holds(x) if still else now.at(was.along(x))

            goal = self.goal
            self.x, self.y = put(self.x), now.y
            if goal is not None and abs(goal[1] - was.y) < 1e-6:
                self.goal = (put(goal[0]), now.y)

    def bottom(self) -> Ledge | None:
        """The window's own floor: as it was, the window has its size still."""
        return next((ledge for ledge in self.ledges if ledge.name == WINDOW_FLOOR), None)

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
        if self.then != REST:
            count = min(count, NEWS_FRAMES)  # someone waits for it there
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
        self.hover_start = (self.x, self.y)
        self.hover_spot = air_spot
        self.hover_end = dest
        self.hover_phase = (asc, hold, desc)
        self.hover_from_air = from_air
        self.hover_spin = 0
        self.hover_trick = ""
        self.hover_follow = False
        self.visiting = ""
        self.follow_target = None
        self.hover_heart = 0
        if asc_frames is not None:
            amp_x, amp_y = 2.5, 1.8  # stay centered right under a speech bubble
        else:
            amp_x = min(self.rng.uniform(6.0, 14.0), max(2.0, min(air_spot[0], max(0.0, wide - air_spot[0])) * 0.75))
            amp_y = min(self.rng.uniform(2.0, 4.5), max(1.0, min(air_spot[1], max(0.0, high - air_spot[1])) * 0.5))
        self.hover_drift = (amp_x, amp_y)
        self.face(air_spot[0] - self.x)
        if not from_air:
            self.fx_events.append(("ring", self.x, self.y, 0.0, 0.0))
        if origin:
            self.last_flight_from = origin
        return True

    def start_trick(self, wide: float, high: float, trick: str = "", *, asked: bool = False) -> bool:
        """A trick on its jetpack (bitstunts; trick: which one, "show": a few in a row and a bow; else any but the last), or
        the small one it has for where there is no room. asked: by you, not by itself: as fast as it can."""
        if self.calm or high < 18.0:
            return False
        if not trick:
            trick = "show" if self.rng.random() < SHOWS else self.rng.choice([one for one in bitstunts.TRICKS if one != self.last_trick])
        names = self.rng.choice(bitstunts.SHOWS) if trick == "show" else (trick,)
        pace = 1.0 if asked else bitstunts.OWN_PACE
        found = bitstunts.trick(names, self.middle(), self.sky(wide, high), self.rng, self.taken, self.rather_not,
                                from_floor=self.on is not None, pace=pace, asked=asked)
        if found is None:
            return (asked or not self.taken) and self.small_trick(wide, high, trick if trick in ("figure8", "barrel") else "")
        origin, self.last_trick = self.on or "", trick
        self.start("stunt", RUN)
        self.on = None
        self.set_flying(*found, wide, high, pace)
        self.flown_for = "bow" if trick == "show" else "trick" if asked else ""
        if origin:
            self.last_flight_from = origin
        return True

    def small_trick(self, wide: float, high: float, trick: str = "") -> bool:
        """A figure eight or a turn on its axis about one place in the air (which: trick, or either)."""
        if self.calm or high < 18.0:
            return False
        cx = clamp(self.x + max(-70.0, min(70.0, wide * 0.5 - self.x)), wide)
        cy = clamp(max(6.0, high * 0.34), high)
        if not self.start_hover(wide, high, air_spot=(cx, cy), hold_frames=TRICK_HOLD,
                                from_air=self.action == "hover"):
            return False
        self.hover_trick = trick or self.rng.choice(("figure8", "barrel"))
        amp_x = max(10.0, min(wide * 0.24, 28.0))
        amp_y = max(4.0, min(high * 0.12, 10.0))
        self.hover_drift = (amp_x, amp_y)
        self.quip_event = "trick"
        return True

    def present(self, wide: float, high: float) -> None:
        """The week's present (Wrapped): once round its figure eight, squares come together to a box in its hands, and it
        opens it where it lands. Calm, or no room to fly: it has it in its hands where it stands."""
        if self.drowsy() or self.eyes == "sleep":
            self.eyes, self.eyes_left = "normal", 0
        if self.small_trick(wide, high, "figure8"):
            self.gift, self.quip_event = True, ""
        else:
            self.open_present()

    def open_present(self) -> None:
        self.start("gift", bitacts.frames("gift")[0])
        if self.action == "gift":
            self.quip_event = "gift"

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

    def visit(self, wide: float, high: float, spot: Spot, side: int, off: tuple[float, float, float, float], what: str) -> bool:
        """News in Space: up to a free place by a session's head (spot; side: where the head is from there; off: visit_off),
        what it is there for (VISITS), then home to where it stood. Both ways it bows round the head. False: calm, or no
        room to fly."""
        home = ((self.x, self.y), self.on) if self.on is not None else self.hover_end if self.action == "hover" else None
        spot = (clamp(spot[0], wide), clamp(spot[1], high))
        bow = way_round(spot, (self.x, self.y), off, wide, high)
        far = math.dist((self.x, self.y), bow) + math.dist(bow, spot)
        count = max(VISIT_FRAMES[0], min(VISIT_FRAMES[1], round(0.8 * far / VISIT_PACE)))
        if not self.start_hover(wide, high, air_spot=spot, dest=home, hold_frames=VISITS[what],
                                                     from_air=self.action in AIR, asc_frames=count):
            return False
        if self.drowsy() or self.eyes == "sleep":
            self.eyes, self.eyes_left = "normal", 0
        self.visiting, self.visit_to, self.visit_side, self.visit_off, self.visit_bow = what, spot, side, off, bow
        return True

    def there(self) -> bool:
        """At the head it visits, or on its way there."""
        return self.action == "hover" and bool(self.visiting) and self.beat < self.hover_phase[0] + self.hover_phase[1]

    def leave(self) -> None:
        """What it went up for is over: home."""
        if self.there():
            self.go_home()

    def go_home(self) -> None:
        """From a head to its floor, round the head."""
        self._begin_hover_descent()
        if self.hover_end is None:
            return
        end, (asc, hold, _) = self.hover_end[0], self.hover_phase
        floor = max([end[1], self.y, *(ledge.y for ledge in self.ledges)])
        wide = max([end[0], self.x, *(ledge.right for ledge in self.ledges)])
        self.visit_bow = way_round(self.hover_spot, end, self.visit_off, wide, floor)
        far = 0.8 * (math.dist(self.hover_spot, self.visit_bow) + math.dist(self.visit_bow, end))
        self.left = max(HOVER_DESCENT[0], min(HOVER_DESCENT[1], round(far / HOVER_PACE)))
        self.hover_phase = (asc, hold, self.left)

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
                    asc_frames: int | None = None) -> bool:
        """Jetpack directly to a chosen mid-air spot from Bit's current ledge."""
        if self.calm or high < 16.0:
            return False
        return self.start_hover(wide, high, air_spot=(clamp(spot[0], wide), clamp(spot[1], high)), hold_frames=hold_frames,
                                from_air=self.action == "hover", asc_frames=asc_frames)

    def cast(self, kind: str) -> bool:
        """One of its small spells (bitspells), where it stands."""
        if self.calm or self.slim() or self.on is None or self.action in AIR:
            return False
        self.start(f"spell {kind}", round(bitspells.SPELLS[kind].long * FPS))
        return True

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
        """Thrown with the mouse (octant pixels a frame): it is startled, takes it for a flight, and lands on its feet
        (bitstunts.throw)."""
        if self.calm:
            self.drop_down()
            return
        self.start("fling", RUN)
        self.on = None
        self.high_at = self.y
        self.thrown = (vx, vy)  # planned with the first frame, which knows the room
        self.face(vx)

    def start_rite(self, wide: float, high: float, spot: Spot, side: int) -> float | None:
        """Up to a place by closed sessions (spot; side: where they are from there), its staff raised and brought down; it
        stands there till it is over (end_rite). In how many seconds the staff comes down; None: no such flight."""
        if self.calm or high < 18.0 or (self.action in AIR and self.action != "hover") or self.action in ERRANDS or self.goal is not None:
            return None
        at = self.middle()
        to = clamp(spot[0], wide) * OCTANT + SPRITE_W / 2, clamp(spot[1], high) * OCTANT + SPRITE_H / 2
        speed = (self.vel_x * PER_FRAME, self.vel_y * PER_FRAME) if self.action == "hover" else (0.0, 0.0)
        climb = max(0.5, min(0.95, 0.42 + math.dist(at, to) / 1300))
        plan = Plan(at, speed).to(to, (0.0, 0.0), climb, "climb", lambda now: max(-28.0, min(28.0, now.speed[0] * 0.045)))
        down = bitacts.FALLS_S
        plan.to((to[0], to[1] - REARS), (0.0, 0.0), bitacts.RAISE_S - down, "raise", upright)
        plan.to(to, (0.0, 1.7 * REARS / down), down, "strike", upright).speed = (0.0, 0.0)  # and there it stops at once
        plan.to(to, (0.0, 0.0), STANDS, "stand", upright).pieces[-1].jet = False
        plan.pieces[-2].jet = False
        plan.to(to, (0.0, 0.0), RITE_S, "wait", upright)
        self.start("rite", RUN)
        self.on = None
        self.set_flying(plan, None, wide, high)
        self.rite_side, self.at_it = side, True
        return climb + bitacts.RAISE_S

    def at_rite(self) -> bool:
        """On its way there or standing there, its staff in its hand."""
        return self.action == "rite" and self.at_it

    def struck(self) -> tuple[str, ...]:
        """What of it is where the pose has it at once, with no spring between: a strike is over in a few frames."""
        if self.action == "conjure":
            since = self.beat / FPS - bitacts.CONJURE_S
        elif self.action == "rite" and self.now is not None and self.now.act in ("raise", "strike", "stand"):
            since = self.now.since if self.now.act == "stand" else -0.01 if self.now.act == "strike" else -1.0
        else:
            return ()
        return STRUCK if -bitacts.FALLS_S <= since < 0.3 else ()

    def end_rite(self) -> None:
        """They are back: down onto the floor under it."""
        if self.at_rite() and self.planned_in:
            wide, high, _ = self.planned_in
            speed = self.now.speed if self.now is not None else (0.0, 0.0)
            self.set_flying(*bitstunts.settle(self.middle(), speed, self.sky(wide, high)), wide, high)

    # --- in a flight (bitflight) -----------------------------------------------------------------

    def middle(self) -> Spot:
        """The middle of its box, in pixels: what a flight is of."""
        return self.x * OCTANT + SPRITE_W / 2, self.y * OCTANT + SPRITE_H / 2

    @staticmethod
    def off_middle(at: Spot) -> Spot:
        return (at[0] - SPRITE_W / 2) / OCTANT, (at[1] - SPRITE_H / 2) / OCTANT

    def sky(self, wide: float, high: float) -> bitstunts.Sky:
        """The room it has, and its floors."""
        self.floor_for(wide, high)
        return bitstunts.Sky(wide * OCTANT + SPRITE_W, high * OCTANT + SPRITE_H, tuple(
            bitstunts.Floor(one.name, one.y * OCTANT + SPRITE_H / 2, one.left * OCTANT + SPRITE_W / 2, one.right * OCTANT + SPRITE_W / 2, one.slim)
            for one in self.ledges))

    def set_flying(self, plan: Plan, onto: str | None, wide: float, high: float, pace: float = 1.0) -> None:
        roll, rolling = (self.flight.roll, self.flight.rolling) if self.flight is not None else (0.0, 0.0)
        self.flight, self.onto, self.pace_of = Flight(plan.pieces, roll), onto, pace
        self.flight.rolling = rolling
        self.planned_in, self.at_it = (wide, high, self.floor_of(onto)), False

    def floor_of(self, name: str | None) -> Ledge | None:
        return next((one for one in self.ledges if one.name == name), None)

    def settle(self) -> None:
        """A flight no longer wanted, or whose room is not as it was: it brakes, and comes down where it is."""
        if self.flight is None or not self.planned_in:
            return
        wide, high, _ = self.planned_in
        speed = self.now.speed if self.now is not None else (0.0, 0.0)
        self.set_flying(*bitstunts.settle(self.middle(), (speed[0] * self.pace_of, speed[1] * self.pace_of), self.sky(wide, high)), wide, high)
        if self.action == "stunt":
            self.flown_for = ""

    def flying(self, wide: float, high: float, dt: float) -> None:
        """dt seconds on in its flight, of any length: the way is known, so it is never past a wall or a floor."""
        if self.flight is None:
            self.floor_for(wide, high)
            vx, vy = self.thrown or (0.0, 0.0)
            self.set_flying(*bitstunts.throw(self.middle(), (vx * PER_FRAME, vy * PER_FRAME), self.sky(wide, high)), wide, high)
            self.thrown = None
        elif self.planned_in != (wide, high, self.floor_of(self.onto)):  # the window or its floor is not as it was
            self.planned_in = (wide, high, None)
            self.settle()
        flight = self.flight
        self.air += dt
        gone = int(self.air * FPS) - self.beat
        self.beat += gone
        self.frame += gone
        self.eyes_left = max(0, self.eyes_left - gone)
        now = self.now = flight.by(dt * self.pace_of)
        x, y = self.off_middle(now.at)
        self.high_at = min(self.high_at, y)
        self.x, self.y = clamp(x, wide), clamp(y, high)
        self.vel_x, self.vel_y = (one * self.pace_of / PER_FRAME for one in now.speed)
        if abs(self.vel_x) > 0.3 and now.act not in ("raise", "strike", "stand", "wait"):
            self.face(self.vel_x)
        elif now.act == "raise":
            self.direction = self.rite_side
        self.antenna = self.antenna_speed = 0.0
        self.carry(dt)
        self.body.step(self.wanted().pose, 0.0, QUICK[self.action], self.struck(), dt=dt, wind=self.wind())
        if flight.over():
            self.flown(wide, high)

    def flown(self, wide: float, high: float) -> None:
        """The end of a flight: on its feet, and glad of it; thrown up, it stays in the air for a while."""
        thrown, what, then, self.then_do = self.action == "fling", self.flown_for, self.then_do, ""
        if self.action == "rite" and self.onto is None:  # nobody ended it
            self.end_rite()
            return
        if self.onto is None:
            self.fx_events.append(("burst", self.x, self.y, 0.0, 0.0))
            if not then and self.start_hover(wide, high, air_spot=(self.x, max(4.0, self.y)), from_air=True):
                self.look("star", 24)
                self.quip_event = "catch"
                return
            self.drop_down()
            return
        floor = self.floor_of(self.onto)
        if floor is None:
            self.drop_down()
            return
        self.x, self.y, self.on = floor.holds(self.x), floor.y, floor.name
        if thrown and floor.name:
            self.landed_place = (floor.name, floor.along(self.x))
        self.fx_events.append(("floor", self.x, self.y, 0.0, -1.0))
        self.land(impact=0.85, cool=self.cool_from(self.y - self.high_at) if thrown else 0.0)
        self.look("happy", 26)
        if then:
            {"call": self.call, "ask": self.ask, "worried": self.worry}.get(then, self.cheer)()
        elif thrown:
            self.glad = "again" if self.rng.random() < AGAIN else ""
        else:
            self.glad = what

    def be_glad(self) -> None:
        """Down from a flight, now and then: a hop for more after a throw, a bow after its show."""
        what, self.glad = self.glad, ""
        if self.waiting or self.slim():
            return
        if what == "bow":
            self.start("bow", bitacts.frames("bow")[0])
        else:
            self.start("jump", bitacts.frames("jump")[0])
            self.jumps_left = 1
            self.look("happy", 20)
            self.quip_event = what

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

    def moving(self) -> bool:
        """Whether the next frame can differ: a move under way, a part not yet where it is wanted, off the
        ground, a blink, landing bounce, or the antenna still swinging."""
        return (self.action not in STILL or not self.body.settled or self.glide.off != 0 or self.height > 0
                or self.velocity != 0 or self.eyes_left > 0 or self.cursor > 0 or self.fidget_for > 0 or self.land_bounce > 0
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

    def bound_for(self) -> Spot | None:
        """Where it is on its way to; hovering, what it floats round. None: nowhere in particular."""
        if self.action == "hover":
            asc, hold, _ = self.hover_phase
            if self.beat > asc + hold:
                return self.hover_end[0] if self.hover_end is not None else None
            return None if self.hover_follow else self.visit_to if self.visiting else self.hover_spot
        if self.flight is not None:
            return self.off_middle(self.flight.pieces[-1].where(self.flight.pieces[-1].long))
        if self.ahead is not None or self.goal is not None:
            return self.ahead or self.goal
        return self.hop[1] if self.action == "hop" and self.hop is not None else None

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
            self.visiting = ""
            self.follow_target = None
            self.hover_heart = 0
        self.flight = self.now = self.thrown = None
        self.air = 0.0
        self.flown_for, self.glad = "", ""
        if action != "held":
            self.drag_swing = self.drag_swing_vel = 0.0
            self.drag_lift = self.drag_lift_vel = 0.0
            self.drag_shake = 0.0
            self._last_pull_dir = 0
        self.gift = False
        self.action, self.left, self.beat = action, frames, 0
        self.land_bounce = 0
        if action != "fall":
            self.fall_flare = False
        if action != "hover":
            self.gaze = (0.0, 0.0)
        self.side, self.fidget, self.fidget_for = 0, "", 0
        self.stir()

    def rest(self) -> None:
        """Back to standing still, out of the move's pose (on a slim floor at once out of a wide one: it would reach
        out past the room on its way)."""
        wide = self.action not in SLIM_OK
        self.start(REST, 0)
        if wide and self.slim():
            self.at_once()

    def stand_down(self) -> None:
        """What it was on its way for is over: it stands where it is; in the air, it lands where it was going first."""
        if self.action in AIR:
            self.goal, self.then, self.ahead = None, REST, None
        else:
            self.rest()

    def look(self, eyes: str, frames: int) -> None:
        self.eyes, self.eyes_left = eyes, frames
        self.stir()

    def blink(self) -> None:
        self.blinks += 1
        if self.blinks % 3 == 0 and not self.calm:  # now and then as a cursor: off, on, off
            self.cursor = len(CURSOR)
        else:
            self.look("blink", 3)

    def stir(self) -> None:
        """Something about it changed: its parts are on their way there from the next frame on."""
        self.body.settled = False

    def at_once(self) -> None:
        """Every part where it is wanted, with no way there: motion off, and what cannot be seen."""
        self.glide = Glide()
        self.body.snap(self.wanted().pose)

    def stand_about(self) -> None:
        """Standing, now and then: the weight onto the other foot, a glance to a side, a tap of a foot, a look up, a
        breath. A second's move, then it is still again."""
        if not self.resting() or self.calm or self.waiting or any(self.gaze):
            return
        what = self.rng.choice(("",) * 4 + ("shift",) * 4 + tuple(FIDGETS))
        if what == "shift":
            self.stance = self.rng.choice([at for at in (-1, 0, 1) if at != self.stance])
        elif what:
            self.fidget, self.fidget_for = what, FIDGETS[what]
            self.side = self.rng.choice((-1, 1))
        self.stir()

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
        if not waiting and self.then_do == "call":
            self.then_do = ""
        if first and not self.planned and self.action != "held":  # planned: it calls where it walks to
            self.call()
        elif not waiting and (self.action == "call" or self.then == "call"):
            self.stand_down()
            if not self.drowsy():
                self.look("happy", 30)
        elif not waiting and self.visiting in ("call", "alarm"):
            self.leave()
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
        if self.flight is not None or self.thrown is not None:  # as soon as it is down
            self.settle()
            self.then_do = then
            return True
        roomy = [ledge for ledge in self.ledges if not ledge.slim] or list(self.ledges)
        here = (self.x, self.y)
        best = min(roomy, key=lambda ledge: math.dist((ledge.holds(self.x), ledge.y), here))
        self.run_to((best.holds(self.x), best.y), then)
        return True

    def call(self) -> None:
        """A call: its arms up, waved (pointing, bouncing: each call another way) and down, eyes wide."""
        if self.go_wide("call") or self._air_land_then("call"):
            return
        self.start("call", CALL_FOR)
        self.look("alarm", CALL_FOR)

    def ask(self) -> None:
        """A session's question: curious, the head to one side and to the other, a question mark over it."""
        if not self._air_land_then("ask"):
            self.start("ask", bitacts.frames("ask")[0])

    def worry(self) -> None:
        """A session stopped at a limit, or lost its connection."""
        if not self._air_land_then("worried"):
            self.start("worried", bitacts.frames("worried")[0])

    def floor_for(self, wide: float, high: float) -> Ledge | None:
        """The floor it stands on, the area's bottom (the whole of it) standing in while it was told of none."""
        if not self.ledges:
            self.set_ledges((Ledge("", max(0.0, high), 0.0, max(0.0, wide)),))
        return self.ledge()

    def next_move(self, wide: float, high: float = 0.0) -> None:
        """A move now and then, by bitoften's numbers (calm: the terminal's few): a flight, never two on end, or one on its
        floor, at the laptop while sessions work. A stroll heads for a place picked along the floor it stands on (wide by
        high octant pixels: its area, whose bottom is its floor while it knows of no other); one picked too near, and Bit
        looks about instead."""
        here = self.floor_for(wide, high)
        if self.calm:
            action = self.rng.choice(bitmoves.CALM_WORK_CHOICES if self.working else bitmoves.CALM_IDLE_CHOICES)
        else:
            may_fly = HOP_CHANCE > 0 and here is not None and bool(here.name) and not self.slim() and not self.flew
            self.flew = (may_fly and self.rng.random() < bitoften.flying(bool(self.working))
                         and self.set_off(bitoften.flight(self.rng, self.last_trick), here, wide, high))
            if self.flew:
                return
            action = bitoften.move(self.rng, bool(self.working))
            if action == "dangle":
                if here is not None and here.name and not self.slim() and here.y < high - 12.0:
                    self.dangle()
                    return
                action = "sit"  # no edge to hang its legs over
        way = (self.rng.uniform(here.left, here.right) - self.x) if here is not None else 0.0
        if bitmoves.TRAITS[action].speed and abs(way) < LEAST_ROOM:
            action = "look"  # no room to stroll
        self.start(action, self.rng.randint(*bitacts.frames(action)))
        if self.speed():
            self.heading = (1.0 if way > 0 else -1.0, 0.0)
            self.face(way)
        if self.action == "look":
            self.look(self.rng.choice(("left", "right")), 20)
        elif self.action == "wave":
            self.look("happy", 36)
        elif self.action == "jump":
            self.jumps_left = 1

    def set_off(self, kind: str, here: Ledge, wide: float, high: float) -> bool:
        """A flight by itself, of a kind bitoften has; whether there is room for it."""
        if kind != "across":
            return high >= 20.0 and (self.start_hover(wide, high) if kind == "float" else self.may_trick and self.start_trick(wide, high, kind))
        others = [ledge for ledge in self.ledges if ledge.name != here.name and not ledge.slim]
        if not others:
            return False
        weights = [max(12.0, ledge.right - ledge.left) * (0.25 if ledge.name == self.last_flight_from and len(others) > 1 else 1.0)
                   for ledge in others]  # rather a fresh panel than back to the last one
        if here.right - here.left >= 55.0:  # or to the other side of its own roomy floor
            others, weights = [*others, here], [*weights, (here.right - here.left) * 0.45]
        dest = self.rng.choices(others, weights)[0]
        if dest.name == here.name:
            along = self.rng.uniform(0.65, 0.90) if here.along(self.x) < 0.5 else self.rng.uniform(0.10, 0.35)
        else:
            along = self.rng.uniform(0.15, 0.85)
        to = (dest.at(along), dest.y)
        if math.dist((self.x, self.y), to) < 20.0:
            return False
        self.hop_to(to, dest.name, jetpack=True)
        return True

    def run_to(self, goal: Spot, then: str, pace: str = "hurry") -> None:
        """Off to goal at a run's pace (calm: walking), with the card's picture if it holds one; there, what then
        says (arrive). A goal on another floor: along this one to where that one is nearest, a hop onto it, and on
        along it. Starting from mid-air (hover/flight): fly directly to goal with the jetpack."""
        if self.drowsy():
            self.eyes, self.eyes_left = "normal", 0
        if pace == "alarm" and (self.calm or self.slim()):
            pace = "hurry"  # no room for its arms, or no running about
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
        elif then == "worried":
            self.worry()
        else:
            self.rest()

    def cheer(self) -> None:
        """A session done: a cheer (two hops), a dance or a spin, as the terminal's Bit (calm: a wave)."""
        if self.go_wide("cheer") or self._air_land_then("cheer"):
            return
        if self.drowsy():
            self.eyes, self.eyes_left = "normal", 0
        how = self.rng.choice(bitmoves.CHEERS)
        frames = bitacts.frames(how)[0]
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

    @staticmethod
    def cool_from(high: float) -> float:
        """How much of a show a landing is, down from so high."""
        return 0.0 if high < KNEEL_FROM else 0.5 if high < KNEEL_FULL else 1.0

    def land(self, impact: float = 1.0, cool: float = 0.0) -> None:
        """Down on its floor: standing, landing squash & antenna wobble, eyes open; from high up (cool) on its knee."""
        self.rest()
        self.eyes, self.eyes_left = "normal", 0
        self.drag_swing = self.drag_swing_vel = 0.0
        self.drag_lift = self.drag_lift_vel = 0.0
        self.drag_shake = 0.0
        self.land_impact = max(0.6, min(1.6, impact))
        self.land_for, self.land_cool = LAND_FRAMES, 0.0
        if cool > 0 and KNEELS and not self.calm and not self.slim():
            self.land_cool = 0.5 if self.waiting else cool
            self.land_for = KNEEL[self.land_cool]
        self.land_bounce = 0 if self.calm else self.land_for
        self.antenna_speed += round(6 * self.land_impact) * self.rng.choice((-1, 1))

    def doze(self) -> None:
        self.start("yawn", bitacts.frames("yawn")[0])

    def rouse(self) -> None:
        """Woken from a doze: a start, and up."""
        self.start("wake", bitacts.frames("wake")[0])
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
        if self.action in ("hop", "fall", *FLYING):
            self.look("happy", 16)
            self.antenna_speed += 6 * self.rng.choice((-1, 1))
            return
        self.clicks = [t for t in self.clicks if now - t < CLICK_S] + [now]
        if len(self.clicks) >= DIZZY_CLICKS:
            self.clicks = []
            self.start("dizzy", bitacts.frames("dizzy")[0])
            return
        self.start("jump", bitacts.frames("jump")[0])
        self.jumps_left = 1
        self.look("happy", 20)

    # --- a frame ---------------------------------------------------------------------------------

    def _hover_landed(self) -> None:
        """End of an extended jetpack hover: settle onto the chosen floor (or fall if it vanished)."""
        dest, gift, self.hover_end, self.jetpack = self.hover_end, self.gift, None, False
        if dest is not None:
            (tx, _ty), name = dest
            ledge = next((l for l in self.ledges if l.name == name), None)
            if ledge is not None:
                self.x, self.y, self.on = ledge.holds(tx), ledge.y, ledge.name
                if not self.calm:
                    self.fx_events.append(("floor", self.x, self.y, 0.0, -1.0))
                self.land(impact=0.9)
                if gift:
                    self.open_present()
                return
        self.drop_down()

    def ended(self) -> None:
        """A move done: a yawn nods off, a nod falls asleep; anything else stands still again."""
        if self.action == "yawn":
            self.start("nod", bitacts.frames("nod")[0])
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
        if self.visiting and self.beat <= asc + hold:  # the head moved: gently after it
            self.hover_spot = tuple(at + (to - at) * 0.10 for at, to in zip(self.hover_spot, self.visit_to, strict=True))
        if self.beat <= asc:
            x0, y0 = self.hover_start
            x1, y1 = self.hover_spot
            if not self.hover_from_air and self.beat <= 6:
                u = 0.0
            else:
                start_b = 0 if self.hover_from_air else 6
                raw_u = min(1.0, (self.beat - start_b) / max(1, asc - start_b))
                u = bitmoves.ease(raw_u)
            if self.visiting:
                self.x, self.y = (clamp(at, most) for at, most in
                                  zip(bowed((x0, y0), self.visit_bow, (x1, y1), u), (wide, high), strict=True))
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
            elif self.visiting:
                self.x = clamp(self.hover_spot[0], wide)
                self.y = clamp(self.hover_spot[1] + 0.9 * math.sin(elapsed * 0.13) * min(1.0, elapsed / 18.0), high)
                self.direction = self.visit_side
                if self.visiting == "cheer" and elapsed == 34:
                    self.hover_spin = 18
                if self.beat == asc + hold:
                    self.go_home()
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
                    self.hover_spin = 18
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
                # Occasional spontaneous joyful mid-air twirl on long hovers
                if hold >= 120 and elapsed == 92 and self.hover_spin == 0 and self.hover_heart == 0:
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
                if self.visiting:
                    self.x, self.y = (clamp(at, most) for at, most in
                                      zip(bowed(self.hover_spot, self.visit_bow, (tx, ty), prog), (wide, high), strict=True))
                lift_curve = math.sin(math.pi * du) * max(5.0, min(11.5, span * 0.14))
                # Gentle aerodynamic S-bank flare on long glides
                sway_amp = max(-6.5, min(6.5, (tx - self.hover_spot[0]) * 0.08))
                sway_x = math.sin(2.0 * math.pi * du) * sway_amp * (1.0 - du)
                if not self.visiting:
                    self.x = clamp(self.hover_spot[0] + (tx - self.hover_spot[0]) * prog + sway_x, wide)
                    self.y = clamp(self.hover_spot[1] + (ty - self.hover_spot[1]) * prog - lift_curve, high)
            if self.hover_spin > 0:
                self.hover_spin -= 1
        self.vel_x, self.vel_y = self.x - prev_x, self.y - prev_y
        if abs(self.vel_x) > 0.12 and not self.hover_spin:  # not halfway round: it would jump to the other way
            self.face(self.vel_x)

    def advance(self, wide: float, high: float = 0.0, dt: float = 1 / FPS) -> None:
        """One frame in an area of wide by high octant pixels (for Bit's top left), on its floor (the area's bottom
        while it knows of none): a run goes along it to its place, a stroll its way, turning back at its ends or
        hopping onto a floor going on past one; a hop arcs, a hover suspends, a drop falls. Thrown or in
        a trick (flying), a frame may be shorter: dt seconds."""
        if self.action in FLYING:
            self.flying(wide, high, dt)
            return
        self.frame += 1
        self.beat += 1
        self.vel_x = self.vel_y = 0.0
        came, walked = self.x, self.action not in AIR and self.on is not None
        if self.fidget_for:
            self.fidget_for -= 1
        if self.land_bounce:
            self.land_bounce -= 1
            if not self.land_bounce and self.glad and self.resting():
                self.be_glad()
        here = self.floor_for(wide, high) if self.action not in AIR else None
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
                    rise = rise_under(y0, y1, JET_ARC * 1.08 + max(0.0, y0 - y1) * HOP_CLIMB, 1.6)
                    self.x = x0 + (x1 - x0) * prog
                    self.y = y0 + (y1 - y0) * prog - math.sin(math.pi * u) * rise + hover_bob
                elif self.jet_style == "swoop":
                    prog = bitmoves.ease(u)
                    rise = rise_under(y0, y1, JET_ARC * 0.9 + max(0.0, y0 - y1) * HOP_CLIMB, 4.0)
                    wave = math.sin(2 * math.pi * u) * 5.8 * math.sin(math.pi * u)
                    self.x = x0 + (x1 - x0) * prog
                    self.y = y0 + (y1 - y0) * prog - math.sin(math.pi * u) * rise - wave
                else:  # "arc" or "loop"
                    prog = bitmoves.ease(u)
                    rise = rise_under(y0, y1, (JET_ARC * 1.18 if self.jet_style == "loop" else JET_ARC) + max(0.0, y0 - y1) * HOP_CLIMB)
                    self.x = x0 + (x1 - x0) * prog
                    self.y = y0 + (y1 - y0) * prog - math.sin(math.pi * u) * rise
            else:
                rise = HOP_ARC * (0.5 if self.calm else 1.0) + max(0.0, y0 - y1) * HOP_CLIMB
                self.x = x0 + (x1 - x0) * raw
                self.y = y0 + (y1 - y0) * raw - 4 * rise * raw * (1 - raw)
            self.vel_x, self.vel_y = self.x - prev_x, self.y - prev_y
        elif self.action == "hover":
            self._step_hover(wide, high)
        elif self.action == "fall":
            self.fall()
        elif speed and self.goal is not None:
            if here is not None:
                self.goal = (here.holds(self.goal[0]), here.y)  # along its floor
            across, down = self.goal[0] - self.x, self.goal[1] - self.y
            length = math.hypot(across, down)
            step = min(speed, length, max(0.8, length * 0.4))  # slower as it gets there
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
        if self.goal is not None and math.dist(self.goal, (self.x, self.y)) < 1e-6 and abs(self.glide.off) < 0.5:
            self.arrive()
        if self.calm or self.action in bitacts.OWN_HOPS:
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
        gone = (self.x - came) * OCTANT if walked and self.action not in AIR else 0.0
        self.follow(gone if abs(gone) < LEAP else 0.0)

    def follow(self, gone: float) -> None:
        """Its parts a frame on towards the pose its move wants; gone: pixels it went along its floor."""
        if self.action == "look" and not self.side:  # its eyes go back to normal before the move is over
            self.side = -1 if self.eyes == "left" else 1
        pose = self.wanted().pose
        if self.eyes == "blink" and not self.body.settled and self.eyes_left == 2:
            self.body.blink()
        hard = (("squash", "hip", "lift", "lean", "head_y", "right") if self.land_cool and self.land_bounce >= self.land_for - 2
                else ("squash",) if self.land_bounce >= self.land_for - 2
                else ("lift",) if self.height > 0 else ())
        if (self.action == "spin" and self.beat > 4 or self.hover_spin > 0
                or self.action == "hop" and self.jetpack and self.jet_style == "loop" and self.beat > self.hop_for * 0.3):
            hard += ("turn", "body")  # a whole turn as the move has it: its parts, a little behind, would take the short way
        hard += self.struck()
        self.cursor = max(0, self.cursor - 1)
        self.carry(1 / FPS)
        self.body.step(pose, self.glide.step(gone) / (OCTANT * 2) * 12 / 1.08, QUICK.get(self.action, 1.0), hard, wind=self.wind())

    def roll(self) -> float:
        """How far over it is drawn in its flight: as the flight has it, or lying along its staff."""
        return self.tipped if bitfine.FLIGHT == "staff" and self.riding > 0 else self.flight.roll if self.flight is not None else 0.0

    def carry(self, dt: float) -> None:
        """On trial (bitfine.FLIGHT): onto its staff or its wings and off them, and which way both point."""
        act = self.now.act if self.now is not None and self.action in FLYING else ""
        up = self.action == "hover" or self.action == "hop" and self.jetpack or act not in ("", "startled", "crouch", "raise", "strike", "stand", "wait")
        for name, how in (("riding", "staff"), ("winging", "cape")):
            to, at = float(up and not self.calm and bitfine.FLIGHT == how), getattr(self, name)
            setattr(self, name, at + max(-dt / 0.2, min(dt / 0.2, to - at)))
        speed = math.hypot(self.vel_x, self.vel_y)
        round_ = act in ("loop", "eight", "pull", "climb", "cork", "barrel", "dive")
        if self.riding < 0.1 or not round_:
            if abs(self.vel_x) > 0.25:
                self.facing_to = 1 if self.vel_x > 0 else -1
            elif self.flight is None:
                self.facing_to = self.direction
        self.siding += max(-dt / 0.16, min(dt / 0.16, self.facing_to - self.siding))
        self.siding = self.siding or 0.01
        to = 0.0
        if self.flight is not None and speed > 0.3:
            along = math.degrees(math.atan2(self.vel_y, self.vel_x)) - (0 if self.facing_to > 0 else 180)
            along = (along + 180) % 360 - 180
            to = along if round_ or act in ("glide", "boost", "slow", "turn", "brake") and speed > 0.8 else max(-24.0, min(24.0, along)) if abs(along) < 90 else 0.0
        if act in ("cut", "relight", "cork", "barrel", "peek") and self.flight is not None:
            to = self.flight.roll
        off = (to - self.tipped + 180) % 360 - 180
        self.tipped = (self.tipped + off * min(1.0, dt * (13 if round_ else 9)) + 180) % 360 - 180
        aim = 0.0
        if self.winging > 0 and speed > 0.3:  # its staff towards where it goes, as far as its head leaves room
            over = math.degrees(math.atan2(self.vel_x, -self.vel_y)) - (self.flight.roll if self.flight is not None else 0.0)
            aim = max(-42.0, min(62.0, (over + 180) % 360 - 180)) * min(1.0, speed)
        self.aiming += (aim * self.winging - self.aiming) * min(1.0, dt * 8)

    def magical(self, pose: bitart.Pose) -> bitart.Pose:
        """On trial: its arms and legs as it rides its staff, or flies with it ahead."""
        f = bitfine.fine(pose)
        if self.riding > 0.4 and f.prop is None:
            d = self.facing_to
            grip = [bitart.Arm("reach", to=(55 + d * far, 73.0), front=True) for far in (13, 23)]
            free = f.right.kind == "raise" or f.left.kind == "raise"
            return dataclasses.replace(
                f, staff=0.0, left=f.left if free and f.left.kind == "raise" else grip[d < 0], right=f.right if free and f.right.kind == "raise" else grip[d > 0],
                turn=26.0 * d if abs(f.turn) < 60 else f.turn, body=24.0 * d if abs(f.turn) < 60 else f.body, lean=f.lean * 0.35, tilt=f.tilt * 0.6,
                knees=0.55, steps=(-5.0 * d, -3.0 * d), left_foot=0.6, right_foot=1.4, pitch=(-14.0 * d, -14.0 * d))
        if self.winging > 0.4 and f.prop is None and f.right.kind == "hang":
            k = min(1.0, math.hypot(self.vel_x, self.vel_y) / 1.1)
            low, high = bitfine.HELD, bitart.Arm("bent", to=(97.0, 34.0), elbow=(99.0, 55.0))
            return dataclasses.replace(f, staff=1.0, right=bitart.Arm("bent", to=tuple(a + (b - a) * k for a, b in zip(low.to, high.to, strict=True)),
                                                                      elbow=tuple(a + (b - a) * k for a, b in zip(low.elbow, high.elbow, strict=True))))
        return f

    def wind(self) -> tuple[float, float]:
        """What blows its cape as it goes through the air, as its body has it: across and down, each -1 to 1."""
        if self.calm:
            return 0.0, 0.0
        if self.action == "held":  # it swings from the hand that has it
            return -self.drag_swing / 22, max(FLUNG, -self.drag_lift / 26)
        if self.land_cool and self.land_bounce:  # it comes down after it
            return 0.0, -1.0 * max(0.0, 1 - (self.land_for - self.land_bounce) / (0.3 * FPS))
        if self.action not in AIR:
            return 0.0, self.velocity * 0.5
        x, y = -self.vel_x, -self.vel_y
        speed = math.hypot(x, y)
        if speed < 0.05:
            return 0.0, 0.0
        over = math.radians(self.roll() + (self.posed.lean if self.posed is not None else 0.0))
        share = 1 / (speed + 0.9)  # the faster the further out, and never past the end of the cloth
        falls = KNEELS and (self.action == "fall" or self.now is not None and self.action == "fling" and self.now.act == "down")
        return ((x * math.cos(over) + y * math.sin(over)) * share, max(-1.0 if falls else FLUNG, (y * math.cos(over) - x * math.sin(over)) * share))

    def seen(self) -> float:
        """Where along it is seen: a little behind where it is as it walks."""
        return self.x + self.glide.off / OCTANT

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
                if impact >= 1.15 and not (KNEELS and total_drop >= KNEEL_FROM):
                    self.fx_events.append(("ring", self.x, self.y, 0.0, 0.0))
            self.land(impact=impact, cool=self.cool_from(total_drop))
            if not self.calm and total_drop >= 24.0:
                self.look("happy", 14)

    def jetpack_state(self) -> tuple[float, int, int] | None:
        """(thrust, flame_phase_bucket, direction) while flying, hovering, or firing a fall-brace flare."""
        if self.action == "fall" and self.fall_flare and not self.calm:
            return (0.85, self.beat % 4, self.direction)
        if self.now is not None:
            return (self.now.jet, self.beat, 1) if self.now.jet > 0 else None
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
        """Bit as it is seen this frame: what its move wants (wanted), each part on its way there (bitbody)."""
        made = self.wanted(accent)
        shown = self.body.show(made.pose)
        flicker = 0 if self.calm else bitfine.FLICKER[(self.flame + self.beat // 4 * (not self.resting())) % len(bitfine.FLICKER)]
        self.posed = dataclasses.replace(shown, flicker=flicker, bob=0.0 if self.calm or not getattr(shown, "ghost", 0.0) else self.flame * 0.5 % math.tau,
                                         off=self.cursor > 0 and CURSOR[-self.cursor])
        if self.action == "spell cape":  # its cape has a mind of its own
            self.posed = dataclasses.replace(self.posed, wave=self.beat / FPS * 17 % math.tau)
        if self.riding or self.winging:
            flap = self.air * 9.0 if self.action in FLYING else self.beat * 0.36
            self.posed = dataclasses.replace(bitfine.fine(self.posed), ride=self.riding, side=self.siding, wings=self.winging, aim=self.aiming,
                                             **({"wave": flap} if self.winging else {}))
        return bitart.Frame(self.posed, made.effects)

    def walking(self, pose: bitart.Pose) -> bitart.Pose:
        """A walk over legs driven by the way gone (bitbody.Gait): the body bobs and leans over them, the arms swing
        against them. The first frames of it, it leans back to set off."""
        legs, way = self.body.legs, self.direction
        on, swing, bob = legs.walking, legs.swing, legs.bob
        fast = self.action == "hurry"
        if self.calm:
            turn = body = lean = 0.0
        else:
            turn, body, lean = way * 30.0, way * 26.0, way * (10.0 if fast else 4.5) * on
            if self.beat <= 3 and on < 0.4:
                lean = -way * 3.0
        arms = {}
        far = 42.0 if fast else 30.0
        for name, side in (("left", 1), ("right", -1)):
            if getattr(pose, name).kind == "hang":
                arms[name] = bitart.Arm("hang", (18.0 if fast else 10.0) + side * far * swing * on * way)
        lift, more = 0.0, {}
        if self.action == "skip":  # from foot to foot, off the ground between, an arm up and the other out
            air = abs(math.sin(math.tau * self.body.gait.at)) * on
            lift = 5.0 * air
            arms = {"left": bitart.Arm("raise", 4.0 + 12.0 * swing), "right": bitart.Arm("hang", 60.0 - 14.0 * swing)}
            more = {"lids": bitacts.eyes("happy"), "blush": True, "squash": 0.97 + 0.07 * air}
        elif self.action == "alarm":  # to and fro, its arms over its head
            shake = math.sin(self.beat / FPS * math.tau * 3.0)
            lean = way * 7.0 * on
            arms = {"left": bitart.Arm("raise", 2.0 + 18.0 * shake), "right": bitart.Arm("raise", 2.0 - 18.0 * shake)}
            more = {"lids": bitacts.eyes("wide"), "chest": 0.6 + 0.4 * abs(shake)}
        elif fast:
            more = {"lids": bitacts.eyes("focused")}
        elif self.action == "carry":  # what it holds pulls it forward: it leans back against it
            low = 64.0 - 0.8 * bob * on
            lean = -way * 4.0 * on if not self.calm else 0.0
            arms = {"left": bitart.Arm("reach", to=(43, low + 1), front=True),
                    "right": bitart.Arm("reach", to=(67, low + 1), front=True), "prop_at": (55.0, low)}
        return dataclasses.replace(
            bitfine.fine(pose), turn=turn, body=body, lean=lean, tilt=(1.6 * swing - way * 1.5) * on, lift=lift,
            head_y=-0.7 * bob * on, hip=(0.8 * swing * on, (0.9 * bob + 0.2) * on), left_foot=0.0, right_foot=0.0,
            antenna=0.0, look=(1.8 * way, 0.3), **{**arms, **more})

    def standing(self, pose: bitart.Pose) -> bitart.Pose:
        """Standing about: its weight on one foot, and the small thing it does now, if any."""
        at = float(self.stance)
        kept = dataclasses.replace(
            bitfine.fine(pose), hip=(1.5 * at, 0.0), lean=1.1 * at, tilt=pose.tilt - 1.8 * at,
            left=bitart.Arm("hang", 9.0 + 2.5 * at), right=bitart.Arm("hang", 9.0 - 2.5 * at))
        if not self.fidget_for:
            return kept
        gone, side = FIDGETS[self.fidget] - self.fidget_for, self.side
        if self.fidget == "glance" and self.fidget_for > 6:
            return dataclasses.replace(kept, look=(2.8 * side, 0.5), turn=10.0 * side, body=2.0 * side,
                                       tilt=kept.tilt + 2.5 * side)
        if self.fidget == "toe" and self.fidget_for > 6:
            up = max(0.0, math.sin(gone / FPS * math.tau * 2.4))
            pitch = (0.0, -22.0 * up) if side > 0 else (22.0 * up, 0.0)
            foot = {"right_foot" if side > 0 else "left_foot": 2.4 * up}
            return dataclasses.replace(kept, pitch=pitch, look=(1.8 * side, 1.8), turn=7.0 * side, **foot)
        if self.fidget == "up" and self.fidget_for > 6:
            return dataclasses.replace(kept, look=(0.6 * side, -3.0), head_y=-0.9, antenna=pose.antenna - 7.0 * side)
        if self.fidget == "breath":
            in_ = math.sin(math.pi * min(1.0, gone / 28))
            return dataclasses.replace(kept, squash=1 + 0.03 * in_, head_y=-1.0 * in_, chest=0.6 + 0.3 * in_,
                                       left=bitart.Arm("hang", kept.left.angle + 7 * in_),
                                       right=bitart.Arm("hang", kept.right.angle + 7 * in_))
        return kept

    def airborne(self) -> bitart.Frame | None:
        """How it holds itself off the floor (bitair), if it is."""
        if self.action == "hop":
            return bitair.across(self) if self.jetpack else bitair.hop(self)
        if self.action in FLYING:
            return bitair.rite(self) if self.action == "rite" else bitair.flown(self)
        how = {"held": bitair.held, "fall": bitair.fall, "hover": bitair.hover}.get(self.action)
        return how(self) if how is not None else None

    def wanted(self, accent: bitart.Colour = bitart.ACCENT) -> bitart.Frame:
        """The pose of its move this frame, with what the life knows."""
        red = bool(self.waiting)
        still = self.resting()
        height = 0.4 if self.action in AIR else self.height  # held up, hopping, hovering, falling: legs tucked
        eyes = "normal" if self.eyes == "blink" else self.eyes  # its lids do that (bitbody)
        if self.action == "look" and self.side:
            eyes = "left" if self.side < 0 else "right"
        context = bitmoves.Context(
            beat=0 if still else self.beat, frame=0 if still else self.frame, direction=self.direction,
            distance=self.distance, gait=self.gait, height=height,
            eyes="normal" if eyes == "down" and self.action != "work" else eyes, antenna=self.antenna,
            beacon=(1.0 if self.frame % 10 < 5 or still else 0.15) if red else 0.6, beacon_red=red,
            working=bool(self.working),
            call="wave" if self.calm else bitmoves.CALLS[self.calls % len(bitmoves.CALLS)])
        action = self.action
        if action == "dangle" and (self.calm or (here := self.ledge()) is None or here.name == WINDOW_FLOOR):
            action = "sit"  # the window's bottom has no edge to hang its legs over
        if action in bitacts.ACTS or action.startswith("spell "):
            now = bitacts.Now(self.beat / FPS, max(0, self.left) / FPS if self.action not in STILL else bitacts.LONG,
                              self.frame / FPS, self.direction, self.side or self.direction, context.call, self.slim())
            made = bitacts.frame(action, now, context)
        elif not self.calm and (made_ := self.airborne()) is not None:
            made = made_
            if bitfine.FLIGHT in ("cape", "staff"):
                made = dataclasses.replace(made, pose=self.magical(made.pose))
        else:
            made = bitmoves.frame("idle" if still else DRAWN.get(self.action, self.action), context)
        pose, effects = bitart.themed(made.pose, accent), list(made.effects)
        if still and self.action == REST and not self.calm:
            pose = self.standing(pose)
        if still and self.land_bounce > 0:
            parts, puffs = bitair.knelt(self) if self.land_cool else bitair.landed(self, LAND_FRAMES)
            pose = dataclasses.replace(bitfine.fine(pose), **parts)
            effects.extend(() if self.slim() else puffs)
        elif self.action in ("walk", "hurry", "skip", "carry", "alarm"):
            pose = self.walking(pose)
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
        if self.holding():
            pose = dataclasses.replace(bitfine.fine(pose), prop=None, staff=0.0)  # the card's picture in its hands, not the box
        elif self.slim() and self.action not in AIR:  # no room for it there
            pose = dataclasses.replace(bitfine.fine(pose), staff=0.0, snug=True)
        if bitfine.GHOST == "sometimes" and self.action in ("sleep", "rite"):
            pose = dataclasses.replace(bitfine.fine(pose), ghost=1.0)
        return bitart.Frame(pose, effects)


def effects_key(frame: bitart.Frame) -> tuple:
    return tuple((e.kind, round(e.x * 4) / 4, round(e.y * 4) / 4, round(e.size, 2), round(e.alpha * 20) / 20, e.colour,
                  round(getattr(e, "turn", 0.0) / 2)) for e in frame.effects)


class Sprites:
    """Bit's pictures (bitfine), each made once: a still Bit, a blink and the poses a move comes round to are drawn again
    from here (bitmoves.steady makes poses repeat). A pose itself, and which of its pixels are Bit's own, is kept apart
    from what goes round it (flames, a shadow, Z's), so a flame's flicker does not draw Bit again."""

    def __init__(self, most: int = 64) -> None:
        self.most = most
        self.kept: dict[tuple, QPixmap] = {}
        self.masks: dict[tuple, QRegion] = {}
        self.bases: dict[tuple, bitfine.Sprite] = {}
        self.flying: tuple[tuple, QRegion] = ((), QRegion())  # the last one flying, and its own pixels

    def get(self, frame: bitart.Frame, jetpack: bitfine.Jet | None = None, *, airborne: bool = False,
            ratio: float = RENDER_SCALE, roll: float | None = None) -> tuple[tuple, QPixmap]:
        """A frame as a picture for a screen with so many pixels a pixel (ratio), larger than Bit's own box
        (bitfine.around says where it goes). roll: flying, its head so many degrees over; each such picture is new, and none
        is kept for later (bitfine.turned says where it goes)."""
        if roll is not None:
            key = (frame.pose, effects_key(frame), jetpack, roll, ratio)
            made = bitfine.Turned(frame.pose, ratio, roll, frame.effects, jetpack)
            self.flying = key, made.own
            return key, made.pixmap
        hide_shadow = airborne or (jetpack is not None and frame.pose.lift >= 5.0)
        key = (frame.pose, effects_key(frame), jetpack, hide_shadow, ratio)
        pixmap = self.kept.get(key)
        if pixmap is not None:
            return key, pixmap
        core = bitfine.fine(frame.pose).core()  # its flame or its cape alone moved: the same figure
        base = self.bases.get((core, ratio))
        if base is None:
            if len(self.bases) >= self.most:
                del self.bases[next(iter(self.bases))]
            base = self.bases[core, ratio] = bitfine.Sprite(core, ratio)
        if len(self.kept) >= self.most:
            old = next(iter(self.kept))
            del self.kept[old]
            self.masks.pop(old, None)
        pixmap = self.kept[key] = base.picture(frame.effects, jetpack, not hide_shadow, frame.pose)
        self.masks[key] = base.own.translated(-bitfine.OVER[0], -bitfine.OVER[1])
        return key, pixmap

    def mask(self, key: tuple) -> QRegion:
        """Bit's own pixels in a picture made here, from its box's corner (a click beside them goes to what is
        under it)."""
        return self.flying[1] if key == self.flying[0] else self.masks.get(key, QRegion())


def sprite(frame: bitart.Frame, jetpack: bitfine.Jet | None = None) -> QPixmap:
    """A frame as a picture (Sprites.get), not kept."""
    hide_shadow = jetpack is not None and frame.pose.lift >= 5.0
    return bitfine.Sprite(frame.pose, RENDER_SCALE).picture(frame.effects, jetpack, not hide_shadow)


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


def hold(timer: QTimer, on: bool) -> None:
    """A timer of what is said held while the pointer is on the words (HOLD_MS at most, should it be left lying there); let
    go, it runs what it had left, HELD_MS at the least. Started anew meanwhile, it is left alone."""
    if on and timer.isActive() and timer.interval() != HOLD_MS:
        left = min(timer.remainingTime(), timer.interval())  # a coarse timer may run late, and says so: more than it was given
        timer.start(HOLD_MS)
        timer.setProperty("left", left)
    elif not on and timer.isActive() and timer.interval() == HOLD_MS:
        timer.start(max(HELD_MS, timer.property("left") or 0))


def speech_menu(menu: QMenu, changed: Callable[[bool], None]) -> QMenu:
    """What Bit speaks of, ticked: in its menu in the window and by the clock. changed: told once one is flipped, and whether it is kept."""
    offs = bitsays.offs()
    for kind, words in bitsays.WORDS.items():
        if kind == bitsays.CLOCK:
            menu.addSeparator()
        row = menu.addAction(words)
        row.setCheckable(True)
        row.setChecked(kind not in offs)

        def flip(on: bool, kind: str = kind) -> None:
            changed(bitsays.set_says(kind, on))

        row.toggled.connect(flip)
    return menu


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


def borrower_gone(lender: weakref.ref[Pet], borrower: int, *_: object) -> None:
    """One that had the window's Bit was destroyed, hidden first or not: the window has it again on the event loop's
    next turn (never within this one: the window itself may be on its way out, and its Bit with it, then not at all)."""
    pet = lender()
    if pet is None:
        return
    pet.borrowers.discard(borrower)
    if borrower in pet.lent:
        pet.lent.discard(borrower)
        if isValid(pet):
            QTimer.singleShot(0, pet, partial(Pet.give_back, pet, ""))


def host_of(widget: QWidget) -> Pet | None:
    """The Bit of the window this one stands over (a small window, its parts): the one to lend."""
    window: QWidget | None = widget.window()
    while window is not None:
        if isinstance(pet := getattr(window, "pet", None), Pet):
            return pet
        over = window.parentWidget()
        window = over.window() if over is not None else None
    return None


class BitPicture(QWidget):
    """Bit as it is seen over the window: its picture, with its light and its flames, larger than Bit's own box. Never
    taking a click (BitSprite does)."""

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.pixmap: QPixmap | None = None
        self.shown: tuple | None = None
        self.hide()

    def show_at(self, at: QRect, pixmap: QPixmap, key: tuple) -> None:
        if key != self.shown:
            self.shown, self.pixmap = key, pixmap
            self.update()
        if self.geometry() != at:
            self.setGeometry(at)
        self.show()

    def paintEvent(self, event: QPaintEvent) -> None:
        if self.pixmap is not None:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.drawPixmap(QRectF(self.rect()), self.pixmap, QRectF(self.pixmap.rect()))
            painter.end()


class BitSprite(QWidget):
    """Bit to the mouse: its own box, and there only on Bit's own pixels (its mask), so a click beside Bit goes to
    what is under it; what is seen of it is BitPicture's. Pressed, dragged and let go with the left button (where on the screen):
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
        self.shown: tuple | None = None
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.hide()

    def show_at(self, at: QRect, key: tuple, mask: QRegion) -> None:
        if key != self.shown:
            self.shown = key
            mask = mask.intersected(QRect(QPoint(0, 0), at.size()))
            if mask.isEmpty():
                self.clearMask()
            else:
                self.setMask(mask)
        if self.geometry() != at:
            self.setGeometry(at)
        self.show()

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
HOT = 170.0  # how clear a flame's line is as it leaves it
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
        self.shed = 0  # every third square is the lighter one
        self.puffs: list[list[float]] = []  # world-space smoke/sparks: [x, y, r, alpha, vx, vy, kind]
        self.trails: list[list[float]] = []  # its flames' lines, and speed streaks: [x0, y0, x1, y1, alpha, width, kind, sooner]
        self.blows: list[tuple[stafflight.Thrown, float, float, list[float]]] = []  # its staff's foot on a floor: what jumps, where, for how long now
        self.spell: bitspells.Show | None = None  # the one it casts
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
        return bool(self.puffs or self.trails or self.rings or self.blows or self.spell)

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
        if self.spell is not None:
            box = box.united(self.spell.area())
        for thrown, x, y, _ in self.blows:
            box = box.united(thrown.area(x, y))
        return box

    def _ensure_canvas(self) -> None:
        window = self.parentWidget()
        if window is not None and self.geometry() != window.rect():
            self.setGeometry(window.rect())

    def puff(self, x: float, y: float, vx: float, vy: float, spark: bool = False, *,
             plasma: bool = False, rose: bool = False, spirit: bool = False) -> None:
        """Spawn a world-space smoke puff, spirit square, orange spark, cyan plasma sparkle, or pink heart sparkle."""
        self._ensure_canvas()
        if len(self.puffs) >= 48:
            del self.puffs[0]
        kind = 4.0 if spirit else 3.0 if rose else (2.0 if plasma else (1.0 if spark else 0.0))
        bright = spark or plasma or rose or spirit
        rad = 2.4 if spirit else 2.3 if rose else (2.1 if bright else 3.2)
        alpha = 225.0 if bright else 118.0
        if spirit:
            self.shed = (self.shed + 1) % 3
            alpha = 225.0 + self.shed
        self.puffs.append([x, y, rad, alpha, vx, vy, kind])
        box = self._puff_box(x, y, rad)
        self._puff_rect = box if self._puff_rect.isNull() else self._puff_rect.united(box)
        if not self.isVisible():
            self.show()
        self.update(box)

    def trail(self, x0: float, y0: float, x1: float, y1: float, *, plasma: bool = False, wind: bool = False,
              hot: bool = False, sooner: float = 1.0) -> None:
        """Spawn a sleek tapered motion streak behind Bit during throws or fast falls; hot: a piece of the line a flame
        of its jetpack leaves, which cools and thins out behind it; sooner: how many times as fast this one thins out."""
        self._ensure_canvas()
        if len(self.trails) >= 56:
            del self.trails[0]
        if hot:
            width, alpha, kind = 2.6, HOT, 3.0
        elif wind:
            width, alpha, kind = 1.4, 130.0, 2.0
        elif plasma:
            width, alpha, kind = 3.0, 160.0, 1.0
        else:
            width, alpha, kind = 3.8, 150.0, 0.0
        self.trails.append([x0, y0, x1, y1, alpha, width, kind, sooner])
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

    def cast(self, show: bitspells.Show) -> None:
        self._ensure_canvas()
        self.spell = show
        self._puff_rect = self._puff_rect.united(show.area())
        self.show()

    def blow(self, x: float, y: float, size: float) -> None:
        """Its staff's foot comes down there."""
        self._ensure_canvas()
        thrown = stafflight.Thrown(size)
        self.blows = [*self.blows[-1:], (thrown, x, y, [0.0])]
        self._puff_rect = self._puff_rect.united(thrown.area(x, y))
        self.show()
        self.update(thrown.area(x, y))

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
        """Advance and fade puffs, motion trails, and shock-rings one frame; hides overlay once empty & unlit. The line behind a
        throw thins out sooner where it was quicker: it is as long on the window, however hard Bit is thrown."""
        if not self.has_fx():
            return False
        alive_puffs: list[list[float]] = []
        for puff in self.puffs:
            puff[0] += puff[4]
            puff[1] += puff[5]
            bright = puff[6] > 0.5
            if puff[6] > 3.5:  # a square goes by getting smaller
                puff[2] -= 0.075
            else:
                puff[2] += -0.05 if bright else 0.16
                puff[3] -= 13.0 if bright else 5.2
            if puff[3] > 6.0 and puff[2] > 0.5:
                alive_puffs.append(puff)
        self.puffs = alive_puffs

        alive_trails: list[list[float]] = []
        for tr in self.trails:
            if tr[6] > 2.5:
                tr[4] -= 9.0
                tr[5] = max(0.5, tr[5] * 0.93)
            else:
                tr[4] -= 20.0 * tr[7]
                tr[5] = max(0.8, tr[5] * 0.88 ** tr[7])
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
        for *_, gone in self.blows:
            gone[0] += 1 / FPS
        self.blows = [one for one in self.blows if one[3][0] < stafflight.HIT]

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
            self.blows.clear()
            self.spell = None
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
            for x0, y0, x1, y1, alpha, width, kind, _ in self.trails:
                pad = width * 2.4 + 2
                if max(x0, x1) + pad < c_left or min(x0, x1) - pad > c_right:
                    continue
                if max(y0, y1) + pad < c_top or min(y0, y1) - pad > c_bottom:
                    continue
                a = max(0, min(255, round(alpha)))
                if kind > 2.5:  # from the flame's yellow to its orange as it cools
                    warm = alpha / HOT
                    green = bitfine.FLIGHT == "spirit"
                    col = QColor(round(50 + 100 * warm), round(180 + 70 * warm), round(140 + 65 * warm), a) if green else QColor(
                        255, round(118 + 104 * warm), round(58 + 76 * warm * warm), a)
                    pen = QPen(QColor(90, 226, 172, round(a * 0.2)) if green else QColor(255, 128, 58, round(a * 0.2)), width * 2.6)
                    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
                    painter.setPen(pen)
                    painter.drawLine(QPointF(x0, y0), QPointF(x1, y1))
                    pen = QPen(col, width)
                    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
                    painter.setPen(pen)
                    painter.drawLine(QPointF(x0, y0), QPointF(x1, y1))
                    continue
                if kind > 1.5:
                    col = QColor(218, 232, 248, a)
                elif kind > 0.5:
                    col = QColor(128, 224, 255, a)
                else:  # behind a throw or a trick: its spirits' light, whatever the accent
                    col = QColor(*bitfine.SPIRIT, a)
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
                # on the floor or on the air under its flames a ring lies flat, on a wall it stands; the wider, the
                # thinner, a second one inside it
                flat = rad * 0.34 if kind > 0.5 else rad
                col = QColor(150, 224, 255, a) if kind > 0.5 else QColor(255, 186, 98, a)
                painter.setPen(QPen(col, max(0.6, (1.3 if kind > 1.5 else 1.9) * (1 - 0.6 * rad / max(1.0, _max_r)))))
                painter.drawEllipse(QPointF(rx, ry), rad, flat)
                if rad > 9.0:
                    col.setAlpha(round(a * 0.4))
                    painter.setPen(QPen(col, 0.7))
                    painter.drawEllipse(QPointF(rx, ry), rad * 0.66, flat * 0.66)
        if self.puffs:
            painter.setPen(Qt.PenStyle.NoPen)
            for px, py, rad, alpha, _vx, _vy, kind in self.puffs:
                if px + rad + 2 < c_left or px - rad - 2 > c_right or py + rad + 2 < c_top or py - rad - 2 > c_bottom:
                    continue
                a = max(0, min(255, round(alpha)))
                if kind > 3.5:
                    side = max(1, round(rad * 1.6))
                    painter.fillRect(QRect(round(px - side / 2), round(py - side / 2), side, side), QColor(*(bitfine.LIT if int(alpha) % 3 == 0 else bitfine.SPIRIT)))
                elif kind > 2.5:
                    painter.setBrush(QColor(246, 118, 156, a))
                    painter.drawEllipse(QPointF(px, py), rad, rad)
                elif kind > 0.5:  # a spark: a short line the way it flies
                    far = math.hypot(_vx, _vy) or 1.0
                    long = 1.2 + rad * 1.3
                    pen = QPen(QColor(150, 228, 255, a) if kind > 1.5 else QColor(255, 206, 112, a), max(0.7, rad * 0.62))
                    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                    painter.setPen(pen)
                    painter.drawLine(QPointF(px, py), QPointF(px - _vx / far * long, py - _vy / far * long))
                    painter.setPen(Qt.PenStyle.NoPen)
                else:  # smoke: thick in its middle, soft at its edge
                    soft = QRadialGradient(QPointF(px, py - rad * 0.2), rad * 1.15)
                    soft.setColorAt(0.0, QColor(206, 216, 230, a))
                    soft.setColorAt(0.5, QColor(178, 190, 208, round(a * 0.7)))
                    soft.setColorAt(1.0, QColor(150, 162, 182, 0))
                    painter.setBrush(soft)
                    painter.drawEllipse(QPointF(px, py), rad * 1.15, rad * 1.15)
        if self.spell is not None:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            self.spell.draw(painter)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.blows:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            for thrown, x, y, gone in self.blows:
                thrown.draw(painter, x, y, gone[0])
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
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
    held = Signal(bool)  # the pointer on what Bit says of a session, or off it
    meant = Signal(str)  # a click there: that session

    def __init__(self, window: QWidget, area: Callable[[], QRect], watched: Iterable[QWidget] = (),
                 line: str = FLOOR, extra_floors: Callable[[], list[tuple[str, QRect, int, tuple[int, int]]]] | None = None) -> None:
        super().__init__(window)
        # A window's own method held weakly: nothing here holds the window (closed, it goes at once).
        self.asked = weakref.WeakMethod(area) if inspect.ismethod(area) else (lambda: area)
        self.extra_asked = (
            (weakref.WeakMethod(extra_floors) if inspect.ismethod(extra_floors) else (lambda: extra_floors))
            if extra_floors is not None else None
        )
        self.picture = BitPicture(window)
        self.bit = BitSprite(window)
        self.card = CardPicture(window)
        self.speech = Speech(window)
        self.speech.touch.held.connect(self.held)
        self.speech.touch.picked.connect(self.meant)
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
             held: tuple[QRect, float] | None, carried: QPixmap | None, flying: bool = False) -> None:
        round_ = bitfine.turned(at) if flying else bitfine.around(at, at.width() / SPRITE_W)
        self.picture.show_at(round_, pixmap, key)
        self.bit.show_at(round_ if flying else at, key, mask)
        if held is not None and carried is not None:
            self.card.show_at(held[0], carried, held[1])
        else:
            self.card.hide()
        self.raise_all()

    def raise_all(self) -> None:
        """Over the panels: the floors' light, Bit over it, the picture in front of Bit,
        its words in front of all; keep floating interactive overlays (Quick Tour, Bit UpdateBubble) clickable
        above Bit's glow layer."""
        kids = [kid for kid in self.window().children() if isinstance(kid, QWidget)]
        overlays = [w for w in kids if w.isVisible() and w.objectName() in OVER_BIT]
        speech = [w for w in (self.speech.folding, self.speech.touch) if w.isVisible()]
        want = [*speech, self.glow, self.picture, self.bit, self.card, self.speech, *overlays]
        if kids[-len(want):] != want:
            for w in want:
                w.raise_()

    def hide(self) -> None:
        self.picture.hide()
        self.bit.hide()
        self.card.hide()

    def speak(self, words: str, colour: str, over: QRect, off: QRect | None = None, spoken: Spoken | None = None, *,
              face: bool = True, to: QRect | None = None, flying: bool = False) -> None:
        """to: where Bit is going; flying: over is where its flight ends."""
        self.speech.say(words, colour, over, top_bound=self.area().top(), off=off, spoken=spoken, face=face, to=to, flying=flying)
        self.raise_all()

    def hush(self) -> None:
        if self.speech.isVisible():
            self.speech.hush()
            self.raise_all()  # on its way back it goes behind Bit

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
    holding = Signal(bool)  # the pointer on what it says of a session, or off it
    meant = Signal(str)  # a click there: that session
    says_changed = Signal(bool)  # what it speaks of was ticked otherwise in its menu; whether that is kept
    lent_out = Signal()  # a small window over this one has it now

    def __init__(self, accent: str, seed: int | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(0, 0)
        self.accent = rgb(accent)
        self.life = Life(random.Random(seed))
        self.sprites = Sprites()
        self.way = "pixels"
        self.motion = "full"
        self.at = QRect()  # where Bit is drawn on the window: none away, out of sight or with no stage
        self.seat: QRect | None = None  # hidden, but drawn there by another part of the window: its words are over it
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
        self.stepped = self.owed = 0.0  # when the last frame was (perf_counter), and what the air is behind (a flight's are shorter)
        self.sparked = -1
        self.shed_at: QPointF | None = None
        self.written: Callable[[], Callable[[], list[QRect]] | None] = lambda: None  # what there is to read in Space, in the window
        self.last_spell, self.spelled = "", time.monotonic()  # which, and when (no first one right away)
        self.burnt: list[QPointF] = []  # where its flames ended last frame: their lines go on from there
        self.lent: set[str | int] = set()  # who shows Bit instead of the window now (lend)
        self.borrowers: set[int] = set()  # those whose end is listened for (borrower_gone)
        self.missed: tuple[str, Callable[[], QRect | None], str, float] | None = None  # news told meanwhile (plan)
        self.last_at = QPoint()  # where it stood last, in the window
        self.peek: Peek | None = None  # Bit by the clock while the window is away, told what this one is told
        self.speech: tuple[str, str] | None = None  # what it says now: words, and the colour they come in
        self.spoken: Spoken | None = None  # the sessions they are about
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
        self.candle = single(self, self.flicker)
        self.aimer = single(self, self.aim)
        self.aimer.setInterval(0)
        self.mails: list[tuple[str, str, str, Callable[[], QPoint | None], Callable[[], QPoint | None]]] = []
        self.mail_times: list[float] = []  # when the last ones flew...
        self.mail_told: dict[str, float] = {}  # ...and when it last did something about which kind
        self.mail_words: tuple[str, str] | None = None  # what it said about it
        self.watched_mail: tuple[Callable[[], QPoint | None], float] | None = None  # what its eyes go after, till when
        self.questions: dict[str, str] = {}  # the sessions with a question open, and its words
        self.gift_due: date | None = None  # the week's present is to be opened (present), this day only
        self.gift_since = self.needed_at = -math.inf  # when it came due, and when somebody new last needed you (monotonic)
        self.ask_due: str | None = None  # Bit is to wonder about one: whose, "" for all of them where it stands
        self.place_of: Callable[[], Callable[[str], QRect | None] | None] = lambda: None  # where a session is, on the screen
        self.asker = single(self, self.ask_again)
        self.beside: Callable[[], Callable[[str, QSize], QRect | None] | None] = lambda: None  # a free place by a head in Space
        self.wanting: list[str] = []  # the sessions that need you, the one that waits longest first
        self.alarmed = False  # many of them, and it has come running for it
        self.planned_for = ""  # whose news the run is for
        self.visited = ""  # whose head it is up at
        self.guide = QTimer(self)
        self.guide.setInterval(GUEST_MS)
        self.guide.timeout.connect(self.keep_beside)
        self.sorter = single(self, self.sort_mail)
        self.sorter.setInterval(0)
        self.mail_eyes = QTimer(self)
        self.mail_eyes.setInterval(MAIL_EYES_MS)
        self.mail_eyes.timeout.connect(self.watch_mail)
        self.timers = (self.ticker, self.blinker, self.mover, self.caller, self.dozer, self.breather, self.candle, self.aimer,
                       self.sorter, self.mail_eyes, self.asker, self.guide)

    # --- what it says ----------------------------------------------------------------------------

    def say(self, words: str, colour: str = look.TEXT, seconds: float | None = None, spoken: Spoken | None = None) -> None:
        """A bubble at Bit with words, for seconds (none: till it is hushed or says something else). spoken: the sessions
        they are about, with their faces, and a click on it goes there."""
        self.speech, self.spoken = (words, colour), spoken
        if seconds is None:
            self.hush_timer.stop()
        else:
            self.hush_timer.start(max(1, int(seconds * 1000)))
        self.speak()

    def hush(self) -> None:
        """The bubble gone."""
        self.speech = self.spoken = None
        self.hush_timer.stop()
        self.speak()

    def hold(self, on: bool) -> None:
        """The pointer on what it says: it stays; off it: as long as it had left, a moment at the least."""
        hold(self.hush_timer, on)
        self.holding.emit(on)

    def tip(self, words: str) -> None:
        """What Bit's own pixels say when the mouse rests on them."""
        if self.stage is not None:
            self.stage.bit.setToolTip(words)

    def speak(self) -> None:
        """The bubble where Bit is (where it would stand, away), shown while the window is."""
        stage = self.stage
        if stage is None:
            return
        stage.speech.lively = self.lively() and self.motion == "full" and self.way != "calm"
        area = stage.area()
        if (self.speech is None or not (self.isVisible() or self.seat) or area.isNull()):
            stage.hush()
            return
        if self.seat:
            stage.speak(*self.speech, self.seat, spoken=self.spoken, face=False)
            return
        over = self.at if not self.at.isNull() else QRect(area.x() + 2 * BUBBLE_EDGE, area.bottom() + 1 - SPRITE_H,
                                                          SPRITE_W, SPRITE_H)
        if self.life.flight is not None and not self.at.isNull() and (end := self.life.bound_for()) is not None:
            there = QRect(area.x() + round(end[0] * OCTANT), area.y() + round(end[1] * OCTANT), SPRITE_W, SPRITE_H)
            stage.speak(*self.speech, there, None, self.spoken, face=False, flying=True)
            return
        stage.speak(*self.speech, over, self.head_of(self.visited) if self.life.there() else None, self.spoken, face=not self.at.isNull(),
                    to=None if self.at.isNull() or (to := self.life.bound_for()) is None else
                    QRect(area.x() + round(to[0] * OCTANT), area.y() + round(to[1] * OCTANT), SPRITE_W, SPRITE_H))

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
        stage.held.connect(self.hold)
        stage.meant.connect(self.meant)
        self.draw()
        self.resume()

    def lend(self, to: object) -> None:
        """There is one Bit: while something else shows it (a small window with Bit in it, Wrapped, the update's card, the
        first reading, the taskbar), it is not here too."""
        self.lent.add(to if isinstance(to, str) else id(to))
        self.hide()
        if not isinstance(to, str):
            if isinstance(to, QObject) and id(to) not in self.borrowers:
                self.borrowers.add(id(to))
                to.destroyed.connect(partial(borrower_gone, weakref.ref(self), id(to)))
            self.lent_out.emit()

    def give_back(self, to: object, start: QPoint | None = None) -> None:
        """It is here again, once nothing else has it: where it was, or come from start (in the window; its edge, where
        that is past it) by jetpack."""
        self.lent.discard(to if isinstance(to, str) else id(to))
        if self.lent or self.isVisibleTo(self.parentWidget()):
            return
        self.show()
        self.refloor()  # the window may have another size now
        if start is not None:
            self.come_from(start)
        missed, self.missed = self.missed, None
        if missed is not None:
            then, where, session, at = missed
            if session in self.wanting if then in ("call", "ask") else to != "taskbar" and time.monotonic() - at < MISSED_S:
                self.plan(then, None, None, where, session)  # still so: it goes there now

    def come_from(self, start: QPoint) -> None:
        """In from beyond the window's edge, to where it stands."""
        life, room = self.life, self.settle_in() if self.lively() else None
        if room is None or life.calm:
            return
        life.set_ledges(self.ledges())
        floor = life.ledge() or life.under(life.x, life.y)
        if floor is None:
            return
        spot, area = (floor.holds(life.x), floor.y), self.stage.area()
        life.x = min(room[0], max(0.0, (start.x() - area.x() - SPRITE_W / 2) / OCTANT))
        life.y = min(room[1] + SPRITE_H / OCTANT, max(0.0, (start.y() - area.y() - SPRITE_H) / OCTANT))
        life.hop_to(spot, floor.name, jetpack=True, style="arc")
        life.left = life.hop_for = max(42, min(HOME_FRAMES, round(life.hop_for * 0.45)))
        self.draw()
        self.go()

    def set_peek(self, peek: Peek) -> None:
        """Bit by the clock while the window is away: b, motion and the sessions' mood passed on from now."""
        self.peek = peek
        peek.tell(self.way, self.motion)
        peek.set_mood(self.life.working, self.life.waiting + self.life.asking)

    def changed(self) -> None:
        self.life.calm = self.way == "calm" or self.motion == "calm"
        if self.life.action in FLYING and (self.life.calm or self.motion == "off"):  # no such flight then
            if self.motion == "off":
                self.life.fall_now()
            else:
                self.life.drop_down()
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

    def set_guide(self, beside: Callable[[str, QSize], QRect | None], place_of: Callable[[str], QRect | None]) -> None:
        """What shows Bit round Space: a free place of a size by a session's head, on the screen (None: not in Space, not in
        sight, no room), and where a session is."""
        self.beside, self.place_of = weakly(beside), weakly(place_of)

    def set_wanting(self, ids: Iterable[str]) -> None:
        """The sessions that need you now, a question or a permission, the longest there first. The ones known keep their
        places: they have waited longer than a new one."""
        now = list(ids)
        if not set(now) <= set(self.wanting):
            self.needed_at = time.monotonic()
        self.wanting = [sid for sid in self.wanting if sid in now] + [sid for sid in now if sid not in self.wanting]
        if len(now) < ALARM_FROM:
            self.alarmed = False
        life = self.life
        if life.visiting in ("call", "alarm", "ask") and life.there() and self.visited not in now:
            life.look("happy", 30)
            life.leave()  # answered while it was up there
            self.go()

    def needs_you(self, where: Callable[[], QRect | None], session: str = "") -> None:
        """A session needs you (front's alert): Bit walks to its card or row and calls there; in Space it goes up to its
        head (session). where: the card or row on the screen, asked once the window has it where it goes (None: not in
        sight, and Bit calls where it stands)."""
        self.plan("call", None, None, where, session)

    def stopped(self, where: Callable[[], QRect | None], session: str = "") -> None:
        """A session stopped at a usage limit, or lost its connection: Bit goes to see, worried."""
        self.plan("worried", None, None, where, session)

    def set_questions(self, asked: dict[str, str], still_open: Collection[str],
                      place_of: Callable[[str], QRect | None]) -> list[str]:
        """The sessions with a question for you now (questions). One that starts to ask, or asks another: Bit goes
        to its card or row, curious; with several open it stays where it is. An answer (its session is still
        open): a short nod. Returns whose questions are new, for the window to say."""
        before, self.questions = self.questions, dict(asked)
        self.place_of = weakly(place_of)
        new = [sid for sid, words in asked.items() if before.get(sid) != words]
        life = self.life
        if not asked:
            self.ask_due = None
            self.asker.stop()
            if self.planned is not None and self.planned[0] == "ask":
                self.planned, life.planned = None, False
            if life.visiting == "ask":
                life.leave()
            elif life.action == "ask" or life.then == "ask":
                life.stand_down()
                self.draw()
        if new and self.lively():
            first = self.wanting[0] if self.wanting else ""
            self.ask_due = new[0] if len(asked) == 1 else first if self.place_beside(first) is not None else ""
            self.asker.stop()  # the next reminder counts from here
            self.wonder()
        elif not new and any(sid not in asked and sid in still_open for sid in before) and self.free():
            if life.calm:
                life.look("happy", 24)
            else:
                life.start("yes", bitacts.frames("yes")[0])
            self.dozer.stop()
            self.draw()
        self.go()
        return new

    def free(self) -> bool:
        """Whether Bit can turn to something small now: not while a session calls for you, held, off somewhere,
        in the air or dozing."""
        life = self.life
        return (self.lively() and self.hand is None and not self.dragging and not life.waiting and not life.drowsy()
                and not life.planned and life.goal is None and life.action not in AIR)

    def wonder(self) -> None:
        """Bit turns to the question that is due, once it is free to (arm asks again then)."""
        if self.ask_due is None or not self.free():
            return
        sid, self.ask_due = self.ask_due, None
        if not self.questions or (sid and sid not in self.questions and sid not in self.wanting):
            return

        def there() -> QRect | None:
            place_of = self.place_of()
            return place_of(sid) if sid and place_of is not None else None

        if not self.life.calm:
            self.plan("ask", None, None, there, sid)
        elif (at := there()) is not None and self.stage is not None:  # calm: its eyes only
            self.life.look("left" if self.stage.local(at.center()).x() < self.at.center().x() else "right", 24)
            self.draw()
            self.go()

    def present(self) -> None:
        """The week is ready (Wrapped, on Fridays): Bit brings a present and opens it, once it is free to and in sight,
        that day (arm asks again)."""
        self.gift_due, self.gift_since = date.today(), time.monotonic()
        if self.peek is not None:
            self.peek.week()  # the window away: it stands by the clock with it
        self.bring()

    def bring(self) -> None:
        life = self.life
        if self.gift_due is None or not (self.free() or (self.lively() and life.drowsy() and not life.waiting) or self.may_bring()):
            return
        due, self.gift_due = self.gift_due, None
        if due != date.today() or self.settle_in() is None:
            return
        self.life.present(*self.room())
        self.dozer.stop()
        self.draw()
        self.go()

    def may_bring(self) -> bool:
        """Somebody nearly always needs you: the present waits for that only so long, then comes between two calls, a while
        after the last one who began to."""
        life, now = self.life, time.monotonic()
        return (bool(life.waiting) and now - self.gift_since >= GIFT_WAITS and now - self.needed_at >= GIFT_CALM
                and self.lively() and self.hand is None and not self.dragging and not life.planned and life.goal is None
                and life.action in STILL)

    def ask_again(self) -> None:
        """A question open for a while: a small reminder where Bit stands."""
        if self.questions:
            self.ask_due = ""
        self.go()

    def done(self, at: QRect | None, card: QPixmap | None, where: Callable[[], QRect | None], session: str = "") -> None:
        """A session done (front's celebrate): Bit walks to it (where, asked once the window has moved it) and
        cheers. On the board, a card that went to another lane: Bit goes to where the card was (at, on the
        screen), a picture of it (card) comes up into its hands, and it carries it to the card's new place, puts
        it down there and cheers. In Space it goes up to its head (session). Out of sight: a cheer where Bit stands."""
        self.plan("cheer", at, card, where, session)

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
                or life.planned or life.goal is not None or life.action in AIR):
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
            life.start("dizzy", bitacts.frames("dizzy")[0])
            self._say_quip("mail_rush")
        elif kind == "all":
            life.start("spin", bitacts.frames("spin")[0])
            self._say_quip("mail_all")
        elif kind == "you":
            life.start("wave", bitacts.frames("wave")[0])
            life.look("happy", 36)
        else:
            at = there() if life.rng.random() < MAIL_FLY else None
            if at is None or not self.fly_to(at - QPoint(0, SPRITE_H // 2), quick=True, hold_frames=24):  # over its dot
                life.start("jump", bitacts.frames("jump")[0])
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

    def plan(self, then: str, at: QRect | None, card: QPixmap | None, where: Callable[[], QRect | None],
             session: str = "") -> None:
        """The news, aimed on the event loop's next turn (the window moves the cards and rows after it tells the
        news). Out of sight, away, with motion off, or held in the hand: nothing runs (the line and the call held
        still say it). News told in one reading: the last aimed, but a call is never lost to a cheer (one needing
        you first), nor a question."""
        if self.lent and "loading" not in self.lent:  # for when it is here again
            if self.missed is None or PLANS.index(self.missed[0]) <= PLANS.index(then):
                self.missed = (then, where, session, time.monotonic())
            return
        if not self.lively() or self.dragging:
            return
        if self.planned is not None and PLANS.index(self.planned[0]) > PLANS.index(then):
            return
        self.planned, self.planned_for = (then, at, card, where), session
        self.life.planned = True
        self.aimer.start(0)

    def aim(self) -> None:
        if self.planned is not None and self.life.action in FLYING and self.lively():  # down first, and then there
            self.life.settle()
            self.aimer.start(FLYING_YET_MS)
            return
        planned, self.planned = self.planned, None
        self.life.planned = False
        if planned is None or not self.lively() or self.dragging:
            return
        then, at, card, where = planned
        self.awaited = None
        life = self.life
        rush = then == "call" and len(self.wanting) >= ALARM_FROM and not self.alarmed
        self.alarmed = self.alarmed or rush
        if self.go_up(self.planned_for, "alarm" if rush else then):
            return
        to = self.spot(where())
        if then == "call":
            if to is None:
                life.call()
            else:
                life.run_to(to, "call", "alarm" if rush else "hurry")
        elif then == "worried":
            if to is None:
                life.worry()
            else:
                life.run_to(to, "worried")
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

    def place_beside(self, session: str) -> tuple[Spot, int, tuple[float, float, float, float]] | None:
        """Where Bit's box goes by a session's head in Space, to which side of it the head is, and where its corner is not to
        be on its way (Life.visit_off)."""
        beside, stage = self.beside(), self.stage
        box = beside(session, GUEST) if beside is not None and stage is not None and session else None
        if box is None:
            return None
        at, area, head = stage.local(box.topLeft()) + GUEST_AT, stage.area(), self.head_of(session)
        across = 0 if head is None else head.center().x() - (at.x() + SPRITE_W // 2)
        side = self.life.direction if abs(across) < 8 else 1 if across > 0 else -1
        spot = (at.x() - area.x()) / OCTANT, (at.y() - area.y()) / OCTANT
        if head is None:
            return spot, side, (0.0, 0.0, 0.0, 0.0)
        over = head.translated(-area.topLeft())
        return spot, side, ((over.left() - SPRITE_W + 4) / OCTANT, (over.top() - SPRITE_H - FLAMES) / OCTANT,
                            (over.right() - 4) / OCTANT, (over.bottom() + NAME) / OCTANT)

    def head_of(self, session: str) -> QRect | None:
        """A session's head (card, row), in the window."""
        place_of = self.place_of()
        place = place_of(session) if place_of is not None and self.stage is not None else None
        return None if place is None else QRect(self.stage.local(place.topLeft()), place.size())

    def go_up(self, session: str, then: str) -> bool:
        """News in Space: up to the head of the session it is about; with several that need you, to the one that waits
        longest. Whether it set off (not calm, in Space, the head in sight with room by it)."""
        if session and then in ("call", "alarm", "ask") and len(self.wanting) > 1:
            session = self.wanting[0]
            if then != "alarm":
                then = "ask" if session in self.questions else "call"
        place = None if self.life.calm else self.place_beside(session)
        if place is None or not self.life.visit(*self.room(), *place, then):
            return False
        self.visited = session
        self.guide.start()
        self.dozer.stop()
        self.draw()
        self.go()
        return True

    # --- closed sessions brought back (raisedesk) ---

    def may_raise(self) -> bool:
        """Lively: calm, away or with no motion, sessions open as they always did."""
        return self.way == "pixels" and self.motion == "full" and not self.life.calm

    def free_for_rite(self) -> bool:
        """Nothing it does or says is in the way of a flight there."""
        life = self.life
        return not (life.action in CALLING or life.carrying or life.gift or life.planned or self.planned is not None
                    or self.lent or self.at.isNull() or not self.nothing_over())

    def raise_up(self, sessions: Collection[str]) -> float | None:
        """Up to closed sessions in Space, to the first of them with room by it: in how many seconds its staff comes down.
        Busy, or no room there: only the staff up where it stands. None: it is not there at all."""
        if not self.lively() or self.life.calm or self.dragging or self.at.isNull():
            return None
        if self.free_for_rite():
            for session in sessions:
                if (place := self.place_beside(session)) is None:
                    continue
                self.awaited = None
                if (after := self.life.start_rite(*self.room(), place[0], place[1])) is not None:
                    self.guide.stop()
                    self.dozer.stop()
                    self.draw()
                    self.go()
                    return after
                break
        return bitacts.CONJURE_S if self.conjure() else None

    def conjure(self) -> bool:
        """Its staff up for a moment, where it stands; not while it has better to do."""
        life = self.life
        if (not self.lively() or life.calm or self.dragging or self.at.isNull() or self.lent or life.carrying or life.planned
                or life.action in (*AIR, *ERRANDS) or life.goal is not None):
            return False
        self.awaited = None
        life.start("conjure", bitacts.frames("conjure")[0])
        self.dozer.stop()
        self.draw()
        self.go()
        return True

    def staff_at(self, space: QWidget) -> tuple[QPointF, QPointF] | None:
        """Its staff's flame and foot while it brings them back, in the space; None: it is not at it any more."""
        life = self.life
        if self.stage is None or self.at.isNull() or not (life.at_rite() or life.action == "conjure"):
            return None
        if life.posed is None:
            return None
        corner = QPointF(space.mapFromGlobal(self.stage.window().mapToGlobal(self.at.topLeft())))
        flame, foot = bitfine.staff_ends(life.posed)
        return corner + flame, corner + foot

    def raised(self) -> None:
        """All of them are back, or will not come."""
        if self.life.at_rite():
            self.life.end_rite()
            self.go()

    def keep_beside(self) -> None:
        """Up at a head: its place there read again (the head moves, and the view). None now: it stays where it is."""
        if not self.life.there():
            self.guide.stop()
        elif (place := self.place_beside(self.visited)) is not None:
            self.life.visit_to, self.life.visit_side, self.life.visit_off = place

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
        life.eyes_left = 0
        life.height = life.velocity = life.antenna = life.antenna_speed = 0.0
        life.land_bounce, life.drag_swing, life.gaze = 0, 0.0, (0.0, 0.0)
        life.at_once()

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
            self.life.stir()
            self.go()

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
            self.life.stir()
            self.go()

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

    def fly_to(self, global_pos: QPoint, *, exact: bool = False, quick: bool = False,
               hold_frames: int = 135) -> bool:
        """Send Bit flying with its jetpack to hover near (or centered at) global_pos in the window."""
        if not self.lively() or self.life.calm or self.dragging:
            return False
        if self.settle_in() is None:
            return False
        spot = self._cursor_air_spot(global_pos, exact=exact)
        if spot is None:
            return False
        self.awaited = None
        if self.life.fly_to_spot(*self.room(), spot, hold_frames=hold_frames,
                                 asc_frames=24 if quick else None):
            self.dozer.stop()
            self.draw()
            self.go()
            return True
        return False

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
            self.look_round()
            ok = life.start_trick(wide, high, asked=True)
        elif name.startswith("spell"):
            ok = self.cast(name[6:])
        elif name == "dance":
            if life.on is None:
                life._air_land_then("cheer")
            else:
                life.start("dance", bitacts.frames("dance")[0])
                life.look("happy", bitacts.frames("dance")[0])
            ok = True
        elif name == "coffee":
            if life.on is not None:
                life.start("coffee", bitacts.frames("coffee")[0])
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

    def cast(self, kind: str = "") -> bool:
        """A spell (bitspells; any but the last, if not said which), if there is room for its line over nothing you may read."""
        life = self.life
        if not self.may_cast():
            return False
        kinds = [kind] if kind else life.rng.sample(list(bitspells.SPELLS), len(bitspells.SPELLS))
        for one in kinds:
            spot = self.room_for(*bitspells.size(one)) if kind or one != self.last_spell else None
            if spot is not None and life.cast(one):
                self.last_spell, self.spelled = one, time.monotonic()
                self.stage.glow.cast(bitspells.Show(one, spot, self.at))
                return True
        return False

    def may_cast(self) -> bool:
        """Not while it speaks, while somebody waits for you or while there is a card to read."""
        life = self.life
        return (self.lively() and not life.calm and life.on is not None and not life.slim() and life.action not in AIR and self.speech is None
                and not (life.waiting or life.asking or self.questions or self.wanting) and self.nothing_over())

    def room_for(self, wide: int, high: int) -> QPointF | None:
        """Where a line so large goes over its head: on no face, no name, no panel and no words, and none on the way down to it."""
        if self.stage is None or self.at.isNull():
            return None
        area, corner = self.stage.area(), self.stage.area().topLeft()
        heads = [QRect(round(a), round(b), round(c - a), round(d - b)).translated(corner) for a, b, c, d in self.not_over()]
        written = self.written()
        taken = [*heads, *(written() if written is not None else ()), *self.boxes.values()]
        for up in range(24, 57, 8):
            for off in (0, -20, 20, -40, 40, -70, 70, -100, 100):
                spot = QRect(self.at.center().x() - wide // 2 + off, self.at.top() - up - high, wide, high)
                spot.moveLeft(max(area.left() + 8, min(area.right() - 8 - wide, spot.left())))
                if spot.top() > area.top() + 4 and not any(
                        spot.adjusted(-14, -10, 14, 10).united(QRect(self.at.center(), QSize(1, 1))).intersects(one) for one in taken):
                    return QPointF(spot.topLeft())
        return None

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
            spell = menu.addAction("Cast a spell")
            spell.setEnabled(self.may_cast())
            spell.triggered.connect(lambda: self.command("spell"))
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
        speech_menu(menu.addMenu("Speech"), self.says_changed.emit)
        return menu

    def open_menu(self, global_pos: QPoint) -> None:
        if self.way == "away" or self.stage is None:
            return
        menu = self.build_menu(global_pos)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(global_pos)

    def _say_quip(self, cue: str, **words_in: str) -> None:
        """Show a tiny, non-intrusive reaction bubble only when Bit has nothing important to say."""
        if self.speech is not None or self.life.waiting or not self.lively() or not bitsays.says(bitsays.TALK):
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
        """The button let go: a quick flick sends Bit flying across the window; a gentle drag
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
            often = FLY_MS if self.life.action in FLYING else FRAME_MS
            if self.ticker.interval() != often:
                self.ticker.setInterval(often)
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
        if self.gift_due is not None:
            self.bring()
        if not (life.working or life.waiting or life.asking or life.drowsy()):
            once(self.dozer, DOZE_MS)
        if asleep and not life.calm:
            once(self.breather, SLEEP_MS)
        if not life.calm:
            once(self.candle, FLAME_MS)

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
        burnt, self.burnt = self.burnt, []
        now, was, flying = time.perf_counter(), self.stepped, self.life.action in FLYING
        self.stepped = now
        dt = max(FLY_MS / 1000, min(1 / 20, now - was)) if flying else FRAME_MS / 1000  # a late frame: further on, not slower
        if flying:
            self.life.advance(*self.room(), dt)
        else:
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
            self.owed += dt
            if not flying or self.owed >= (FRAME_MS - 4) / 1000:  # what is in the air goes on as often as ever
                self.owed = 0.0
                glow.tick_puffs()
            area = self.stage.area()
            if self.life.fx_events:
                events, self.life.fx_events = self.life.fx_events, []
                for kind, ox, oy, nx_dir, ny_dir in events:
                    px = area.x() + ox * OCTANT + SPRITE_W / 2.0
                    py = area.y() + oy * OCTANT + SPRITE_H * (0.85 if kind == "floor" else 0.50)
                    if kind == "floor":
                        for sx in (-1.3, 1.3):
                            glow.puff(px + sx * 6.0, py, sx * 1.1, -0.5, spark=False)
                    elif kind == "ring":
                        glow.ring(px, area.y() + oy * OCTANT + SPRITE_H - 2.0, max_rad=30.0, plasma=True)
                    elif kind == "heart":
                        for k in (-1, 0, 1):
                            glow.puff(px + k * 8.0, py - 10.0, k * 0.45, -1.05 - abs(k) * 0.15, rose=True)
                    elif kind in ("burst", "spark"):
                        for ang in (0.0, 1.57, 3.14, 4.71):
                            glow.puff(px, py, math.cos(ang) * 1.4, math.sin(ang) * 1.4, plasma=True)
            if self.life.land_cool and self.life.land_bounce == self.life.land_for - 2 and self.life.posed is not None:
                foot, scale = bitfine.staff_ends(self.life.posed)[1], self.at.width() / SPRITE_W
                glow.blow(self.at.left() + foot.x() * scale, self.at.bottom(), 0.3 + 0.2 * self.life.land_cool)
            if glow.spell is not None:
                if self.speech is not None and self.life.action.startswith("spell "):
                    self.life.stand_down()  # what it says comes first
                if self.life.action == f"spell {glow.spell.kind}":
                    glow.spell.t = self.life.beat / FPS
                else:  # over, or something else began
                    glow.spell = None
            jet = self.life.jetpack_state()
            if self.life.action in FLYING:
                self.streak(prev_center, jet)
            elif jet is not None and not self.at.isNull():
                self.burn(jet[0], burnt)
            elif self.life.action == "fall" and not self.at.isNull() and self.life.fall_speed >= 1.1:
                # Crisp upward wind-rush lines streaming past Bit's shoulders during fast free-fall
                cx_f, cy_f = float(self.at.center().x()), float(self.at.center().y())
                streak_len = 14.0 + min(22.0, self.life.fall_speed * 5.0)
                if self.life.beat % 2 == 0:
                    side = -1.0 if (self.life.beat // 2) % 2 == 0 else 1.0
                    sx = cx_f + side * (SPRITE_W * 0.42 + self.life.rng.uniform(0.0, 6.0))
                    glow.trail(sx, cy_f + 4.0, sx, cy_f - streak_len, wind=True)
        self.go()

    def streak(self, was: QPointF | None, jet: tuple[float, int, int] | None) -> None:
        """What a flight leaves in the air: thrown, the line behind it; its jetpack hard at work, a spark now and then."""
        life, glow, posed = self.life, self.stage.glow, self.life.posed
        if was is None or posed is None or self.at.isNull():
            return
        speed, at = math.hypot(life.vel_x, life.vel_y), QPointF(self.at.center())
        if bitfine.FLIGHT in ("cape", "staff") and jet is not None:
            self.shed(jet[0], at)
        if life.action == "fling" and speed >= 2.4 and life.now is not None and life.now.act != "down":
            quick = speed * OCTANT * FLY_MS / FRAME_MS  # pixels a frame, by its speed: a late frame's piece is longer, no quicker
            glow.trail(was.x(), was.y(), at.x(), at.y(), sooner=max(1.0, quick / TRAIL))
        if bitfine.FLIGHT in ("jet", "spirit") and jet is not None and jet[0] > 0.9 and life.flight is not None and life.beat % 4 == 1 and life.beat != self.sparked:
            self.sparked = life.beat
            roll = math.radians(life.flight.roll)
            down = QPointF(-math.sin(roll), math.cos(roll))
            one = at + down * 30 + QPointF(down.y(), -down.x()) * life.rng.choice((-10, 10))
            glow.puff(one.x(), one.y(), down.x() * 1.7 + life.rng.uniform(-0.6, 0.6), down.y() * 1.5, spark=bitfine.FLIGHT == "jet", spirit=bitfine.FLIGHT == "spirit")

    def shed(self, thrust: float, at: QPointF) -> None:
        """Squares that stay behind in the air: under its feet, or from its staff's end."""
        life = self.life
        beat, over = life.beat, math.radians(life.roll() + (life.posed.lean if life.posed is not None and life.flight is None else 0.0))
        if beat == self.sparked:
            return
        self.sparked = beat
        across, down = (-life.siding * 31, 11.0) if bitfine.FLIGHT == "staff" else (life.rng.uniform(-9, 9), 27.0)
        end = at + QPointF(across * math.cos(over) - down * math.sin(over), across * math.sin(over) + down * math.cos(over))
        was, self.shed_at = self.shed_at, end
        far = math.dist((was.x(), was.y()), (end.x(), end.y())) if was is not None else 0.0
        many = min(4, max(int(thrust > 0.82 and beat % 2 == 0 or beat % 4 == 0), int(far / 9))) if far < 90 else 0
        for i in range(many):  # close together, however fast it goes
            one = end + (was - end) * (i / many)
            self.stage.glow.puff(one.x() + life.rng.uniform(-2.5, 2.5), one.y() + life.rng.uniform(-2.5, 2.5), life.rng.uniform(-0.35, 0.35),
                                 0.2 + life.rng.uniform(0, 0.4), spirit=True)

    def burn(self, thrust: float, burnt: list[QPointF]) -> None:
        """What its two flames leave in the air this frame. Under way: a line behind each, which cools as it thins out
        (from where they ended a frame ago: burnt), a spark now and then and a little smoke. Floating: smoke straight
        down, a blue spark, and a ripple under it."""
        life, glow, posed = self.life, self.stage.glow, self.life.posed
        if posed is None:
            return
        if bitfine.FLIGHT in ("cape", "staff"):
            self.shed(thrust, QPointF(self.at.center()))
            return
        lean = math.radians(posed.lean)
        down_x, down_y = -math.sin(lean), math.cos(lean)
        floating, rng, beat = thrust <= 0.82, life.rng, life.beat
        scale = self.at.width() / SPRITE_W
        long = (4.0 + 5.0 * thrust) * scale  # the lines start inside the flames
        ends = [QPointF(self.at.left() + at.x() * scale + down_x * long, self.at.top() + at.y() * scale + down_y * long)
                for at in bitfine.nozzles(posed)]
        self.burnt = ends
        one = ends[beat // 3 % 2]
        if floating:
            if beat % 3 == 0:
                glow.puff(one.x(), one.y() + 3.0, rng.uniform(-0.25, 0.25) + down_x * 0.5, 0.75)
            if beat % 5 == 1:
                glow.puff(one.x() + rng.uniform(-2.0, 2.0), one.y(), rng.uniform(-0.5, 0.5), 1.2, plasma=bitfine.FLIGHT == "jet", spirit=bitfine.FLIGHT == "spirit")
            if life.action == "hover" and beat % 22 == 0:
                middle = (ends[0] + ends[1]) / 2
                glow.ring(middle.x(), middle.y() + 9.0, max_rad=max(18.0, self.at.width() * 0.34), cushion=True)
            return
        if beat % 3 == 0:
            glow.puff(one.x() + down_x * 6, one.y() + down_y * 6, down_x * 0.7 + rng.uniform(-0.2, 0.2), down_y * 0.6)
        if beat % 4 == 1:
            glow.puff(one.x() + rng.uniform(-1.5, 1.5), one.y(), down_x * 1.7 + rng.uniform(-0.6, 0.6),
                      down_y * 1.5, spark=bitfine.FLIGHT == "jet", spirit=bitfine.FLIGHT == "spirit")
        if len(burnt) == len(ends) and math.hypot(life.vel_x, life.vel_y) >= 0.55:
            for was, now in zip(burnt, ends, strict=True):
                if (now - was).manhattanLength() < 60:
                    glow.trail(was.x(), was.y(), now.x(), now.y(), hot=True)

    def blink(self) -> None:
        if self.life.resting():
            self.life.blink()
            self.life.stand_about()
        self.go()

    def flicker(self) -> None:
        """Still: its staff's flame is another, and its ghost a little on, while the window is the one worked in. The figure
        itself is not drawn again."""
        if self.stage is not None and self.stage.window().isActiveWindow():
            self.life.flame += 1
            self.draw()
        self.go()

    def stroll(self) -> None:
        if self.life.resting() and not self.life.waiting:
            self.awaited = None
            self.life.may_trick = self.tricks_now()
            self.look_round()
            if not (self.life.may_trick and bitoften.spell(self.life.rng, time.monotonic() - self.spelled, bool(self.life.working)) and self.cast()):
                self.life.next_move(*self.room())
        self.go()

    def tricks_now(self) -> bool:
        """Whether a trick by itself is in nobody's way: nothing waits for you, nothing is being said or asked."""
        life, window = self.life, self.stage.window() if self.stage is not None else None
        if window is None or life.waiting or life.asking or self.questions or self.wanting or self.speech is not None:
            return False
        if QApplication.activeModalWidget() is not None or QApplication.activePopupWidget() is not None:
            return False
        keys = QApplication.focusWidget()
        if isinstance(keys, (QLineEdit, QTextEdit, QPlainTextEdit)) and not keys.isReadOnly():  # you are writing
            return False
        return self.nothing_over()

    def nothing_over(self) -> bool:
        """No dialog, and no card for you to read, over what is in the window."""
        window = self.stage.window() if self.stage is not None else None
        return window is not None and (not any(isinstance(kid, QDialog) and kid.isVisible() for kid in window.children())
                and not any(kid.isVisible() for name in READING for kid in window.findChildren(QWidget, name)))

    def look_round(self) -> None:
        """Before a trick: where the faces and the panels are."""
        self.life.taken, self.life.rather_not = self.not_over(), []
        if self.stage is not None:
            corner = self.stage.area().topLeft()
            self.life.rather_not = [(box.left(), box.top(), box.right() + 1, box.bottom() + 1)
                                    for box in (one.translated(-corner) for one in self.boxes.values())]

    def not_over(self) -> list[tuple[float, float, float, float]]:
        """The faces in sight, in pixels of its room: a trick is not over them for long."""
        if self.stage is None or (heads := self.stage.speech.heads()) is None:
            return []
        corner = self.stage.area().topLeft()
        return [(one.left(), one.top(), one.right() + 1, one.bottom() + NAME) for one in (rect.translated(-corner) for rect in heads())]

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
                deep = max(0, box.bottom() + 1 - feet) / OCTANT if name in OVER_BIT else 0.0
                found.append(Ledge(name, level, left, right, slim, deep))
                self.boxes[name] = box
        found.append(Ledge(WINDOW_FLOOR, high, 0.0, wide))
        for over in [ledge for ledge in found if ledge.deep]:
            found = [kept for ledge in found if (kept := ledge if ledge is over else in_sight(ledge, over))]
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

    def rest_spot(self) -> QPointF | None:
        """Where its feet are on its floor, in the window, though it is not drawn yet (Loading flies it down there)."""
        if self.stage is None or self.settle_in() is None:
            return None
        if not self.isVisible():  # no refloor meanwhile
            life = self.life
            life.set_ledges(self.ledges())
            self.place()
            put = life.under(life.x, life.y) if life.on is None else None
            if put is not None:  # its floor gone meanwhile: on the one under it at once, no fall anyone could see
                life.x, life.y, life.on = put.holds(life.x), put.y, put.name
                life.rest()
        area = self.stage.area()
        return QPointF(area.x() + round(self.life.x * OCTANT) + SPRITE_W / 2,
                       area.y() + round(self.life.y * OCTANT) + SPRITE_H)

    def wait_on(self, panel: QWidget, along: float) -> bool:
        """On this panel's floor for now, this far along: where there is something to do first. Not kept as its place."""
        if self.settle_in() is None:
            return False
        self.life.set_ledges(self.ledges())
        return self.life.put_on(panel.objectName(), along)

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
            jet = self.life.jetpack_state()
            key, pixmap = self.sprites.get(
                self.life.picture(self.accent),
                jetpack=None if jet is None else (jet[0], self.life.beat, jet[2]),  # flames flicker by the frame
                airborne=self.life.action in AIR,
                ratio=stage.window().devicePixelRatioF(),
                roll=round(self.life.roll(), 1) if self.life.flight is not None else None,
            )
            area = stage.area()
            base_x = area.x() + round(self.life.seen() * OCTANT)
            base_y = area.y() + round(self.life.y * OCTANT)
            at = QRect(base_x, base_y, SPRITE_W, SPRITE_H)
            held = self.held_place(at)
        if held is None and self.life.then != "catch":
            self.carried = None  # put down, or let go (none on its way to its hands)
        if stage is not None:
            if key is not None and pixmap is not None and not at.isNull():
                stage.show(at, pixmap, key, self.sprites.mask(key), held, self.carried, self.life.flight is not None)
            else:
                stage.hide()
        self.at, self.shown, self.held = at, key, held
        if not at.isNull():
            self.last_at = QPoint(at.center().x(), at.bottom() + 1)
        self.speak()

    def held_place(self, at: QRect) -> tuple[QRect, float] | None:
        """Where the card's picture Bit carries is this frame, and how clear: coming up from below Bit into its
        hands (catch), held in front of it where bitmoves holds a box, going down at the card's new place
        (drop)."""
        life, card = self.life, self.carried
        if card is None or not life.holding() or at.isNull():
            return None
        hands = bitfine.within(*(life.posed.prop_at if life.posed is not None else (55.0, 66.0)))
        size = card.deviceIndependentSize()
        w, h = round(size.width()), round(size.height())
        rest = QRect(at.x() + round(hands.x()) - w // 2, at.y() + round(hands.y()) - h // 2, w, h)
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
        if self.life.action == "held":  # nobody holds it any more: it does not hang there till it is seen again
            self.life.fall_now()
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
