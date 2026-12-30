"""The graph space: every active team in one space that moves, like Obsidian's graph view (the Teams panel).

Each open member is a dot with its name under it, the lead larger, its shape its CLI (Claude Code a circle,
agy a rounded square, Codex a hexagon) and its model in a quiet monospace line under the name; a team is a
cluster in its own quiet tint, its name over it with a few words on how it stands. Links: the lead to each
member, the bus wires between two members who messaged each other, and a faint one to you once a member
told you something. Everyone stands where you put them and stays there (spaceformation): a new team gets a loose
cloud on free ground, a new member a free spot near its lead, and nobody moves for them. The lines between teams, and the
dashed ones between two members, are there only while the pointer brings them: over a session its own, over a lead or a
team's name all of the team's, each pair of teams one line of small squares, how much they said and when on it. They
stay while the pointer is on its way to one and on it (a click there opens what was said). Once all are at their
places nothing runs but the needs-you pulse and the working arcs, on teamgraph's shared Beat, drawn only round
those members over a still picture of the rest.

Hover a dot: it, its links and its neighbours light up, the rest fades. Drag a dot and it lives there; a lead or
a team's name takes the team along (Alt: the lead alone), one of several picked takes them all, and whoever one is
put down on goes aside. Shift and a drag over the ground picks all inside the frame. The wheel zooms round the
pointer, dragging the ground pans, a double click fits the view again. A click on a dot picks its session (the Preview follows); one
on a team's name picks the team. Members grow in when they open and shrink away when they close, a message
flies along its link. Calm motion: the layout jumps to its rest, a link lights for a moment instead of a
message flying, nothing breathes; no motion: not even that.

Words are drawn at their own size at any zoom (names 12-13 px, models 11), fading out only far out (under
NAMES_FROM); where two dots' words would sit on each other the lower one goes, its model line first: needs
you, a lead, working, the rest, the hovered dot and its neighbours always kept. Under a name stands one plain word (what it
does, else its model); the command, the effort, the account and the context's percent are there over the dot.

An open lone session (in no team: the table's OPEN NOW) is a dot of its own in the same words (its title,
its model), floating free, tied to you by a faint line only while it waits for you: no team's tint or name, its
project's own hue instead (LONE_TINTS: bright, none a team's, none near the red of needs-you), the same for each
session of one project.

The forces and sizes are the panel's settings (spacetune: the gear in its head, as Obsidian's), kept for every
window; each a share of the space's own here (the links' pull softer by default).

TeamsSpace holds it with the Teams cards (rail.TeamsPanel) as the narrow fallback.
"""

from __future__ import annotations

import functools
import math
import random
import time
import weakref
import zlib
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from functools import partial
from itertools import pairwise
from types import EllipsisType
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, QSizeF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRegion,
    QTransform,
)
from PySide6.QtWidgets import QApplication, QStackedLayout, QWidget

from .. import accounts, clis, teamtints
from .. import viewmodel as VM
from ..sessions import Exit, Session
from ..store import DashSnapshot
from ..teams import Message
from . import faces, jobgear, look, poses, reacts, signs
from .faces import mark_of
from .panelparts import Face as OneFace
from .pixelheads import Known
from .rail import NO_TEAMS, Face, TeamsPanel
from .spaceacts import LINK_STEP, Ground, boxed
from .spaceanswers import Answers
from .spacearrange import Arranged, Before, Looked
from .spacearrive import Arrivals
from .spaceflights import FOLDS, Flights, SpaceRing
from .spaceformation import (
    Dot,
    Home,
    all_in_shape,
    forces,
    home_key,
    in_shape,
    lay_out,
    plan,
    settle,
    step_aside,
    through,
)
from .spacemessages import (
    EVERYONE,
    JUST_SAID,
    Messages,
    Unread,
    Wire,
    cross_wires,
    fresh_teams,
    key_of,
    open_questions,
    pair,
    said_in,
    waiting_letters,
)
from .spaceraise import LIGHT, Raising
from .spacetalk import (
    Pairs,
    Said,
    TalkNote,
    TalkOf,
    Who,
    beside_team,
    between,
    near_path,
    note_spot,
    pile_words,
    waits_words,
)
from .spacetune import BUTTON_TIP, BUTTON_WORDS, TunePopover, Tuning, head_button
from .spacetune import load as load_tuning
from .spacewhole import KEPT, room_between, whole
from .teamgraph import (
    ASK,
    ASK_INK,
    ASK_SIGN,
    CALMS,
    GLOW_SECONDS,
    NO_WORDS,
    YOU,
    Breaths,
    clamp,
    ease,
    ease_out,
    mixed,
    motion,
    pairs_of,
    px_font,
    question,
    sized_font,
    speech,
    standing,
    tinted,
    ui_px,
)

if TYPE_CHECKING:
    from .landing import Wave

FRAME_MS = 16  # 60 a second, only while something moves
QUICK_MS = 33  # a head's hop, or its going over into another state
CROWD, CROWD_HZ = 6, 30  # with more heads than this that do something about a message each is drawn so often a second
RESETTLE_MS = 90  # calm or no motion: a setting's new rest this long after its slider last moved
PICKED_TINTS = list(teamtints.COLOURS.values())  # a team's, none a state's: what you can give one, and the order they are given
TINTS = PICKED_TINTS[:6]  # the first of them, which what is no team wears too
READING = "Reading your teams…"  # before the first reading: not yet known to be none
LONE_TINT = "#a3a3ad"  # a lone session of no project: a quiet grey
# a lone session's project's (by its name: the same each time): brighter than the teams', none of theirs, none
# near look.RED (needs you)
LONE_TINTS = ["#f2a7b5", "#4fc3f7", "#b57cf2", "#5ed6a0", "#e9c46a", "#e879c0"]
_ACCOUNT_FALLBACKS = ("#8b5cf6", "#f97316", "#06b6d4", "#10b981", "#ec4899", "#eab308")
LONE_MOST = 22  # a lone session's title, in characters (its name under the dot)
RADIUS = {"lead": 18.5, "member": 14.5, YOU: 11.0}  # a head's, in pixels at 1.0: its eyes read
# Seen from farther out than 1.0 the heads shrink less than the ground, as the words do not at all: as large on the screen
# as at 1.0 down to FULL_TILL, then smaller, and from WITH_IT on out as the ground is (so they never run into each other).
FULL_TILL, WITH_IT = 0.75, 0.55
CLOSED = 0.84  # one whose session is closed is this much smaller
APPEAR, VANISH = 0.6, 0.5  # seconds a member takes to grow in, to shrink away
GATHER_SECONDS = 1.2  # the first reading's heads there (gather): the view waits for them
FADE_SECONDS = 0.18  # hover: the rest fading, the lit coming up
FADED = 0.16  # what is left of a dot hover leaves out
GLIDE = 0.17  # a share of its way to its place a head makes each frame
PLAIN_SKY = (1200.0, 760.0)  # the ground the first layout fills, till the window's own is known
SKY_ABOVE = 136.0  # what the canvas's bars take of its height
ONE_BY_ONE = 2  # frames between two heads of a team setting out for its new shape, fewer when they are many
NEARLY = 8.0  # and nearer than this it is nearly there: how a line between teams goes round them can be told
AT_REST = 0.05  # world units: nearer its place than this is there
WANTS = ("needs", "asks", "waiting")  # something of you
SAID_STATES = ("working", "aside", "needs", "asks")  # the line under the name says what it does, or needs, not its model
# A question's bubble (teamgraph.ASK: warm white, as nothing else here but you; dark words on it).
BUBBLE_TALL, BUBBLE_MOST = 20.0, 30  # pixels; characters of the question in it
BUBBLE_WAYS = ((0.8, -1.0), (-0.8, -1.0), (0.0, -1.0), (1.0, 0.0), (-1.0, 0.0))  # from the dot, the first clear one
GUEST_WAYS = ((1.0, 0.0), (-1.0, 0.0), (0.8, -0.8), (-0.8, -0.8), (0.0, -1.0), (0.8, 0.8), (-0.8, 0.8))  # Bit's by a head
GUEST_LIFTS = (4.0, 16.0, 32.0, 52.0)  # pixels from its rim
BUBBLE_LIFTS = (0.0, 14.0, 30.0)  # farther off when nothing nearer is clear
BOB, BOB_SECONDS, POP_SECONDS = 1.6, 2.8, 0.35
# A bubble keeps its place: it takes another only from one that has been this bad (as covered() counts) for so long.
BAD, STANDS, SLIDES = 60.0, 1.5, 0.35  # seconds, and as long as it slides there
SIGN_STANDS = 10.0  # seconds a '?' alone stays that before there may be room for its words again
STILL, STILL_TILL, TAIL_MOST = 60.0, 80.0, 240.0  # pixels: the pointer so near holds it still, till so far; a head gone so far does not
ROUND_IT, SHAKE = 8.0, 24.0  # pixels: a click so near is on it; a hand moves so far between press and release
ARROWS = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
PICK_MORE = Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier  # with a click: one more
SAID = ("bus", "cross")  # what two members said, of one team or of two: a line only while the pointer brings it
LINK_TIP = "Tied by hand. Right-click: remove this link"
CHIP_SPOTS = (0.5, 0.6, 0.4, 0.68, 0.32, 0.76, 0.24, 0.84)  # along a link, from the dot hovered
# How much two said to each other: their link's width, in steps the eye tells apart (messages from, pixels more).
HEAVY = 20  # from here on a line between teams is of larger squares
WEIGHTS = ((50, 2.4), (20, 1.6), (5, 0.9), (1, 0.35))
# How long since you and one last did: how bright that line is (seconds up to, share); one of no known time between.
FRESH = ((600.0, 1.0), (3600.0, 0.8), (6 * 3600.0, 0.6))
FRESH_LEAST, FRESH_UNKNOWN = 0.42, 0.75
# The lines the pointer brought: gone so long after it left them, or stands still on its way; another head it only passes
# over on that way does not take them. A detour of so many pixels is still on the way.
LET_GO_MS, PASS_MS, DETOUR = 800, 160, 14.0
# A team with more links than this among its own is a crowd: a head there brings only its own lines, what they said stands
# under the other faces, and the whole web comes with the team's name alone, faint.
CROWD_FROM, WEB_SEEN = 6, 0.34
SQUARE, GAP_BETWEEN = 3.0, 1.0  # pixels, at any zoom: a line between teams is a row of these
# The ways a link that would run through dots may take round them: how far it bows, of its length (0: straight).
TITLE_HALF = 90.0  # half a team's title ('shop · 1 needs you · 2 working'), for the links to keep clear of
ALONG, BESIDE = 24.0, 24.0  # pixels: of a link, how far a note over it stays from its line
NOTE_AFTER_MS = 140
THREAD_HAS = 7.0  # pixels: the pointer this near a thread between two teams opens it
BOWS = (0.0, 0.1, -0.1, 0.2, -0.2, 0.34, -0.34, 0.5, -0.5, 0.75, -0.75)
WAKE = 0.35  # alpha a change wakes it to; a drag holds it here
WORDS = {"lead": 14, "member": 13, YOU: 13, "model": 12}  # pixels, at any zoom: words are never scaled
NAMES_FROM = 0.45  # farther out than this the dots' words fade out (the hovered one's and its neighbours' stay)
NAMES_FADE = 0.07  # over this much zoom under NAMES_FROM
NO_NAMES = NAMES_FROM - NAMES_FADE  # from here on out there are none
# Two dots' words never sit on each other: the lower one of these goes (its model line first), the hovered dot
# and its neighbours always kept.
RANKS = {"asks": 1, "needs": 1, "lead": 2, "working": 3, "aside": 3}  # 0: lit; the rest 4
LABEL_FROM = 0.6  # a team's name says only who needs you ('1 !') when the view is farther out than this
HALO = 1.5  # the ground round each word: a link passing under it stays under it
FOOT = 20.0
FIT_PAD = 10.0  # world units round the boxes when the view fits them
FIT_MOST = 1.0  # a fit never zooms in past this: one small team's words stay at their size (the wheel can)
FOCUS_MOST = 1.6  # a focused team is eased onto, in to this at most
DIMMED = 0.22  # what is left of the dots a focus leaves out (hover still lights any)
TEAM_PX = 14  # a team's name, the same size at any zoom
TEAM_ABOVE = 22.0  # its name over the heads under it: pixels...
HAT = 0.66  # of a head's radius: how far over it a hat goes
TEAM_CLEAR = {"lead": 21.0, "member": 14.0}  # ...and world units (the ring, the context's bar, over a lead's hat)
NARROW = QSize(160, 150)  # under this the Teams cards stand in for the space
CLIS = {cli: clis.short(cli) for cli in ("claude", "agy", "codex")}  # the foot's key to the shapes
STATES = {"asks": "asks", "needs": "needs", "waiting": "waiting", "working": "working", "aside": "aside", "stopped": "stopped", "resting": "idle"}  # teamgraph.standing's
NEEDS_OK = VM.LIVE["permission"][0]  # 'needs your OK'
# what a team's name says of its members, two at most, in this order: for one, for more
TEAM_WORDS = (("asks", "asks you", "ask you"), ("needs", "needs you", "need you"),
              ("waiting", "waits for you", "wait for you"), ("working", "working", "working"), ("aside", "bg", "bg"),
              ("stopped", "stopped", "stopped"))

@dataclass(frozen=True)
class Trying:
    """A team shown in a colour that is not kept yet, and the one it has."""

    team: str
    tint: str
    was: str


@functools.lru_cache(maxsize=64)
def word_font(pixels: int, bold: bool, mono: bool) -> QFont:
    if mono:
        return sized_font(pixels, bold)
    out = QFont(look.ui_font(9, bold))
    out.setPixelSize(pixels)
    return out


@functools.lru_cache(maxsize=768)
def sprite(runs: tuple[tuple[str, int, bool, bool, str], ...], ratio: float) -> QPixmap:
    """Words on one line, each run (text, pixels, bold, mono, colour) after the one before on a shared
    baseline, with the ground's halo round them; made once for each size and drawn as a picture after."""
    fonts = [(text, word_font(pixels, bold, mono), colour) for text, pixels, bold, mono, colour in runs]
    metrics = [QFontMetricsF(f) for _, f, _ in fonts]
    wide = sum(m.horizontalAdvance(text) for (text, _, _), m in zip(fonts, metrics, strict=True))
    ascent = max(m.ascent() for m in metrics)
    tall = ascent + max(m.descent() for m in metrics)
    out = QPixmap(math.ceil((wide + 2 * HALO + 2) * ratio), math.ceil((tall + 2 * HALO) * ratio))
    out.setDevicePixelRatio(ratio)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    halo = QPainterPath()
    x = HALO + 1
    for (text, f, _), m in zip(fonts, metrics, strict=True):
        halo.addText(x, HALO + ascent, f, text)
        x += m.horizontalAdvance(text)
    p.strokePath(halo, QPen(QColor(look.GROUND), 2 * HALO, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))
    x = HALO + 1
    for (text, f, colour), m in zip(fonts, metrics, strict=True):
        p.setFont(f)
        p.setPen(QColor(colour))
        p.drawText(QPointF(x, HALO + ascent), text)
        x += m.horizontalAdvance(text)
    p.end()
    return out.copy()  # without what it was drawn with, which stays with it else: ten times the picture and more


def grown(zoom: float) -> float:
    """How much larger than at 1.0 a head is in the world seen from this zoom: 1 from there in. No jump and no corner in it
    between FULL_TILL and WITH_IT."""
    if zoom >= 1.0:
        return 1.0
    if zoom >= FULL_TILL:
        return 1.0 / zoom
    far = math.log(FULL_TILL / WITH_IT)
    t = min(1.0, math.log(FULL_TILL / max(zoom, WITH_IT)) / far)
    return math.exp(-far * (t - (1.0 - (1.0 - t) ** 3) / 3.0)) / max(zoom, WITH_IT)


def words_fade(zoom: float, start: float = NAMES_FROM) -> float:
    """How much of the dots' words shows at this zoom: all from start in, to nothing NAMES_FADE out from it."""
    return clamp((zoom - (start - NAMES_FADE)) / NAMES_FADE)


def draw_shape(p: QPainter, cli: str, spot: QPointF, r: float) -> None:
    """A CLI's shape, as large to the eye as a circle of radius r."""
    faces.begin(p, spot, r)
    p.drawPath(faces.shape(cli))
    p.restore()


# What a working one does, in a plain word, by the tool in its last action (sessions.last_action: 'Edit auth.ts').
PLAIN = {"edit": "editing", "write": "writing", "read": "reading", "run": "running", "search": "searching",
         "grep": "searching", "glob": "searching", "web": "browsing", "msg": "messaging", "agent": "delegating",
         "task": "delegating", "workflow": "delegating", "todowrite": "planning", "bash": "running", "powershell": "running",
         # the first word of a sentence written beside a command
         "test": "testing", "build": "building", "check": "checking", "install": "installing",
         "quiet": "quiet"}  # doing()'s own
TESTS = ("pytest", "unittest", "vitest", "jest", "go test", "cargo test", "npm test", "npm run test")


def plain_words(activity: str) -> str:
    """What it does, in one word: 'editing' for 'Edit auth.ts'; 'working' for a tool of no known name."""
    first = activity.split(maxsplit=1)[0].strip(":(").lower() if activity.strip() else ""
    if any(words in activity.lower() for words in TESTS):
        return "testing"
    return PLAIN.get(first, first if first in PLAIN.values() else "working") if first else ""


@dataclass(frozen=True)
class Member:
    """What the space is told of a member (open or recent closed)."""

    team: str
    name: str
    lead: bool = False
    # idle (waiting for its team: quiet), waiting (its turn over: yours, quiet too), working, aside, asks (you a
    # question), needs (your OK), stopped (at a limit)
    state: str = "idle"
    cli: str = "claude"
    model: str = ""  # its words, as the table's Model column says them
    colour: str = look.TEXT  # theirs too: amber while another model took over
    session: str = ""
    project: str = ""  # a lone session's (its hue)
    live: bool = True  # True when its session process is open/running; False for closed/recent history
    context: float | None = None  # 0..1 context fullness (a bar over it from 0.50)
    activity: str = ""  # compact live tool trace while working (e.g. "Edit auth.ts")
    account: str = ""  # configured multi-account profile name (e.g. "Work"), "" for default single-dir
    account_color: str = ""  # profile hex accent color when configured
    mark: str = ""  # stopped: the sign the table gives why (◐ a limit, ▲ cut off, ○ unanswered, × an error)
    asks: str = ""  # state asks: the question it put to you, in a few words
    since: datetime | None = None  # since when it needs you, asks or waits for you (Session.since)

    @property
    def key(self) -> str:
        """'team/name'; a lone session (no team) by its session: '/id' (a team's name is never empty)."""
        return f"{self.team}/{self.name}" if self.team else f"/{self.session}"


@dataclass
class Node:
    key: str  # "team/name", or YOU
    team: str
    name: str
    lead: bool
    x: float
    y: float
    born: float
    state: str = "idle"
    cli: str = "claude"
    model: str = ""
    colour: str = look.TEXT
    session: str = ""
    fx: float | None = None  # held where the pointer drags it
    fy: float | None = None
    gone: float | None = None  # closing: shrinking away from then
    shade: float = 1.0  # hover's fade, eased toward its aim
    half: float = 10.0  # its box: half as wide as its widest words, and how far it reaches under the dot's top
    below: float = 10.0
    room: float = 10.0  # half the width it is given where it stands: steady while its words change with its work
    scale: float = 1.0  # the settings' node size
    project: str = ""  # a lone session's (its hue)
    live: bool = True  # True while its session is open; False for closed sessions in "All nodes" mode
    context: float | None = None  # 0..1 context fullness
    activity: str = ""  # live tool trace while working
    pinned: bool = False  # locked by you: Tidy up, a team carried along and a drop beside it leave it there
    bound: tuple[float, float] | None = None  # pinned elsewhere and on its way there: where
    account: str = ""  # configured multi-account profile name (e.g. "Work"), "" for single-dir
    account_color: str = ""  # configured profile hex accent color
    mark: str = ""  # why it stopped, as a sign (Member.mark)
    asks: str = ""  # its question to you (Member.asks), in a bubble at the dot
    since: datetime | None = None  # Member.since
    asked: float = -math.inf  # since when: the bubble pops up from then
    before: str = ""  # its state before this one ("closed" too), and since when it has this one
    turned: float = -math.inf
    eye: Camera | None = field(default=None, repr=False, compare=False)  # what it is seen through; None: from 1.0

    @property
    def full(self) -> float:
        """Its radius at 1.0: what its place is reckoned with, so that no zoom moves anybody."""
        return (RADIUS[YOU] if self.key == YOU else RADIUS["lead" if self.lead else "member"]) * self.scale

    def radius_at(self, zoom: float) -> float:
        """Its radius in the world, seen from this zoom (grown)."""
        return self.full * grown(zoom)

    @property
    def radius(self) -> float:
        """As it is seen now."""
        return self.full * grown(self.eye.s) if self.eye is not None and self.eye.s < 1.0 else self.full

    def over_at(self, zoom: float) -> float:
        """How far over its middle what is drawn at it reaches, seen from this zoom: where a team's name may stand."""
        r = self.radius_at(zoom)
        return r + TEAM_CLEAR["lead" if self.lead else "member"] + HAT * (r - self.full)

    @property
    def under(self) -> float:
        """How far its words reach under its head, in pixels."""
        return self.below - 2 * self.full

    @property
    def face(self) -> str:
        return self.state if self.live else "closed"

    def turn(self, before: str, now: float) -> None:
        """Another face than before: it goes over into this one from now."""
        if before != self.face:
            self.before, self.turned = before, now

    def measure(self) -> None:
        """Its box at zoom 1: its dot, its name and its model/activity line under it."""
        if self.key == YOU:
            self.half, self.below = 16.0, 2 * self.full + 18
            return
        sub = " · ".join(filter(None, (self.line(), clip(self.account, 12))))
        name = QFontMetricsF(ui_px(WORDS["lead" if self.lead else "member"], True)).horizontalAdvance(self.name) / 2
        line = QFontMetricsF(px_font(WORDS["model"])).horizontalAdvance(sub) / 2 if sub else 0.0
        self.half, self.below = max(self.full + 6, name + 2, line + 2), 2 * self.full + (38 if sub else 23)
        self.room = max(self.full + 2, math.ceil((name + 4) / 6) * 6.0, 44.0 if self.model else 0.0)

    def line(self) -> str:
        """The one line under its name: what it does in a plain word, or needs, else its model without its effort
        (where there are several accounts, its account after it)."""
        if self.live and self.state in SAID_STATES and self.activity:
            return plain_words(self.activity) if self.state == "working" else "background" if self.state == "aside" else self.activity
        return self.model.split(" · ")[0]

    def dot(self) -> Dot:
        """Itself as the layout is told of it (above and below from its middle)."""
        if self.key == YOU:
            return Dot(YOU, YOU, half=24.0, above=self.full + 6.0, below=self.full + 22.0, you=True)
        return Dot(self.key, self.name, self.team, self.lead, self.room + 3.0, self.full + (20.0 if self.lead else 13.0),
                   self.full + 37.0, self.project, (self.bound or (self.x, self.y)) if self.pinned else None)


@dataclass
class Bubble:
    """A question, or what your OK can be given for here, where it is drawn: its words, its box and what its tail points at,
    in screen pixels."""

    key: str
    words: str  # after the '?' or '!'; '' when there is room for that alone
    box: QRectF
    tip: QPointF
    way: tuple[int, int] = (0, 0)  # which way from the dot (BUBBLE_WAYS) and how far off
    slid: QPointF | None = None  # where it slides from, off its box
    head: QPointF = field(default_factory=QPointF)  # its dot, as it was drawn

    def reach(self) -> QRectF:
        """All it may draw on, its bob and its way there with it."""
        box = self.box if self.slid is None else self.box.united(self.box.translated(self.slid))
        return box.united(QRectF(self.tip.x() - 1, self.tip.y() - 1, 2, 2)).adjusted(-5, -5, 5, 5)


@dataclass
class Seat:
    """The place a question's bubble has at its head for as long as it is asked (GraphSpace.place_bubbles)."""

    way: tuple[int, int]
    phase: float  # of its bob
    asked: str = ""  # the words there are
    full: bool = True  # with its words, where they can be read; else its sign alone
    near: bool = True  # whether they could be when it was drawn last
    alone: float = -math.inf  # since when its sign is alone
    bad: float | None = None  # since when it stands badly
    stuck: bool = False  # and there is nothing better
    slid: float = -math.inf  # since when it slides, from so far off
    off: QPointF = field(default_factory=QPointF)
    held: QRectF | None = None  # the pointer is near: here on the screen, whatever its head does
    was: QRectF | None = None  # let go from here since it was drawn last


@dataclass
class Link:
    a: str
    b: str
    kind: str  # lead, bus, kin (a team nobody leads: drawn not), you, cross (between teams), rel (tied by hand)
    born: float
    count: int = 0
    lit_at: float = -math.inf  # a new one: it glows in its colour, then fades
    lit: str = look.TEXT
    at: float = 0.0  # the last message, in epoch seconds (0: not known)
    last: str = ""  # who said it: a dot's key, or YOU
    fresh: float = FRESH_UNKNOWN  # yours: how bright, by how long ago that was


@functools.lru_cache(maxsize=4096)
def tone(colour: str, toward: str, share: float) -> str:
    """mixed() by name: every frame asks for the same few."""
    return mixed(colour, toward, share).name()


def fresh_of(at: float, now: float) -> float:
    if at <= 0:
        return FRESH_UNKNOWN
    return next((share for upto, share in FRESH if now - at < upto), FRESH_LEAST)


def weight_of(count: int) -> float:
    return next((more for least, more in WEIGHTS if count >= least), 0.0)


def talk_words(count: int, at: float, now: float) -> str:
    """What hover says at a link: '12 · 3m ago'."""
    since = max(0.0, now - at)
    ago = "" if at <= 0 else "now" if since < 60 else (
        f"{int(since // 60)}m ago" if since < 3600 else f"{int(since // 3600)}h ago" if since < 48 * 3600
        else f"{int(since // 86400)}d ago")
    return " · ".join(part for part in (str(count) if count else "", ago) if part)


_GRID_CELLS = 6


@functools.lru_cache(maxsize=64)
def _grid_tile(step_px: int, dpr_q: int) -> QPixmap:
    """Pre-rendered 6x6 spatial dot-grid super-tile for fast opaque drawTiledPixmap fill."""
    dpr = max(1.0, dpr_q / 4.0)
    span = step_px * _GRID_CELLS
    pm = QPixmap(max(1, round(span * dpr)), max(1, round(span * dpr)))
    pm.setDevicePixelRatio(dpr)
    pm.fill(QColor(look.GROUND))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 16))
    half = step_px / 2.0
    for iy in range(_GRID_CELLS):
        cy = half + iy * step_px
        for ix in range(_GRID_CELLS):
            p.drawEllipse(QPointF(half + ix * step_px, cy), 1.0, 1.0)
    p.end()
    return pm


@dataclass
class Camera:
    x: float = 0.0
    y: float = 0.0
    s: float = 1.0


@dataclass
class Space:
    """The nodes and links, where each head lives (spaceformation) and its way there."""

    nodes: dict[str, Node] = field(default_factory=dict)
    links: dict[tuple[str, str], Link] = field(default_factory=dict)
    alpha: float = 1.0  # over 0: moving, till every head is at its place
    target: float = 0.0  # over 0: a drag holds it awake
    size: tuple[float, float] = PLAIN_SKY  # the open ground: the first layout and Tidy up fill it
    tuning: Tuning = field(default_factory=Tuning)  # the settings: each a share of the space's own
    cluster_projects: bool = True  # lone sessions of one project are put near each other
    ghost_key: str | None = None  # a lone session being dragged: held over another it joins it
    spots: dict[str, tuple[float, float]] = field(default_factory=dict)  # where each head stands, or is going
    homes: dict[str, Home] = field(default_factory=dict)  # where each lives, here now or not; each team's colour
    rosters: dict[str, tuple[str, list[str]]] = field(default_factory=dict)  # a team: when made, everyone on it
    far: float = 0.0  # how far the farthest of them still has to go
    waits: dict[str, int] = field(default_factory=dict)  # frames till a head sets out (GraphSpace.shape)

    def alive(self) -> list[Node]:
        return [n for n in self.nodes.values() if n.gone is None]

    def running(self) -> bool:
        return self.alpha > 0 or self.target > 0

    def wake(self, alpha: float = WAKE) -> None:
        self.alpha = max(self.alpha, alpha)

    def live_links(self) -> list[Link]:
        nodes = self.nodes
        return [link for link in self.links.values() if link.a in nodes and link.b in nodes
                and nodes[link.a].gone is None and nodes[link.b].gone is None]

    def forces(self):
        t = self.tuning
        return forces(t.link, t.distance, t.repel, t.centre)

    def talks(self) -> dict[tuple[str, str], int]:
        return {k: max(link.count, link.kind == "you") for k, link in self.links.items()
                if link.kind in ("lead", "bus", "cross", "you")}

    def arrange(self, again: bool = False) -> None:
        """A place for whoever has none; those standing stay. again: all to their homes (the sliders, an undo, homes
        read back)."""
        dots = [n.dot() for n in self.alive()]
        here = {d.key for d in dots}
        self.spots = plan(dots, self.homes, {} if again else {k: at for k, at in self.spots.items() if k in here},
                          made={team: made for team, (made, _) in self.rosters.items()}, talks=self.talks(),
                          by=self.forces(), size=self.size, cluster=self.cluster_projects)

    def put(self, at: dict[str, tuple[float, float]]) -> None:
        """These put down here: they live here now, and whoever they were put on a little aside."""
        dots = {n.key: n.dot() for n in self.alive()}
        for key in at.keys() & dots.keys():
            dots[key] = replace(dots[key], pinned=None)  # a pinned one moved by hand is pinned where it was put
        spots = {k: at.get(k, spot) for k, spot in self.spots.items() if k in dots}
        aside = step_aside(spots, dots, at)
        self.spots = spots | aside
        settle(self.homes, self.spots, dots, at.keys() | aside.keys(), self.forces())

    def lone_again(self) -> None:
        """The lone sessions placed afresh, the teams and you where they are."""
        dots = {n.key: n.dot() for n in self.alive()}
        lone = [d for k, d in dots.items() if not d.team and not d.you and d.pinned is None]
        rest = {k: at for k, at in self.spots.items() if k in dots and k not in {d.key for d in lone}}
        new = lay_out(lone, self.talks(), self.size, cluster=self.cluster_projects, fixed=rest, others=dots)
        self.spots = rest | new
        settle(self.homes, self.spots, dots, new, self.forces())

    def place_of(self, key: str) -> tuple[float, float] | None:
        """Where a head belongs."""
        return self.spots.get(key)

    def aims(self) -> dict[str, tuple[float, float]]:
        """Where each head is going."""
        return dict(self.spots)

    def tick(self) -> None:
        aims, far = self.aims(), 0.0
        for n in self.alive():
            if n.fx is not None and n.fy is not None:
                n.x, n.y = n.fx, n.fy
                continue
            aim = aims.get(n.key)
            if aim is None or n.key == self.ghost_key:
                continue
            dx, dy = aim[0] - n.x, aim[1] - n.y
            if self.waits.get(n.key, 0) > 0:
                self.waits[n.key] -= 1
                far = max(far, abs(dx), abs(dy))
                continue
            n.x += dx * GLIDE
            n.y += dy * GLIDE
            far = max(far, abs(dx), abs(dy))
        self.far = far
        if far < AT_REST and self.target == 0:
            self.rest()  # still to the eye: still in fact (nothing runs after)

    def rest(self) -> None:
        """Every head at its place, at once and exactly."""
        aims = self.aims()
        for n in self.alive():
            if n.fx is not None and n.fy is not None:
                n.x, n.y = n.fx, n.fy
            elif n.key in aims and n.key != self.ghost_key:
                n.x, n.y = aims[n.key]
            n.bound = None
        self.waits.clear()
        self.alpha = 0.0


@dataclass
class Thread:
    """All that is said between two teams (or a lone session and one): one line between their edges."""

    one: str  # a team's name, or a lone session's key
    two: str
    ends: tuple[tuple[float, float], tuple[float, float]]
    bow: float

    def turn(self) -> tuple[float, float]:
        """What the line bends to."""
        (ax, ay), (bx, by) = self.ends
        return (ax + bx) / 2 - (by - ay) * self.bow, (ay + by) / 2 + (bx - ax) * self.bow

    def path(self) -> QPainterPath:
        out = QPainterPath(QPointF(*self.ends[0]))
        out.quadTo(QPointF(*self.turn()), QPointF(*self.ends[1]))
        return out


class GraphSpace(Flights, Arranged, QWidget):
    """The space. set_members() gives it the open members and the wires each poll, send() a message to fly."""

    picked = Signal(str, str)  # a member's team and its session: the Preview follows it
    team_picked = Signal(str)  # a click on a team's name, or on a lead of a team not in focus: the team's card
    menu_asked = Signal(str, str, QPoint)  # a right-click on a dot: its team, its session, where
    team_menu_asked = Signal(str, QPoint)  # a right-click on a team's header (or unstarted member): team, where
    background_clicked = Signal()  # a left-click on blank canvas space (dismiss contextual preview)
    background_menu = Signal(QPoint)  # a right-click on blank canvas space (canvas actions)
    zoom_changed = Signal(int)  # the zoom in percent, for the bar at the lower right
    node_hovered = Signal(str, str, QPointF, bool, float, bool, bool)  # team, sid, pos, live, ctx, can_unlink, can_intro
    drop_merge = Signal(str, str, str, QPoint)  # source_sid, target_team, target_sid, global_pos
    pins_changed = Signal(object)  # dict[str, tuple[float, float]] of pinned session positions
    homes_changed = Signal(object)  # {body: {"x", "y", "order", "made", "seen"}}: where the canvas's bodies live
    moved_by_hand = Signal(str, object, object)  # what, the homes and the pins as they were before (put_back)
    many_changed = Signal(object)  # the sessions picked together (Shift+click), in the order picked
    undo_asked = Signal()  # Ctrl+Z
    message_asked = Signal()  # Ctrl+Enter: words to those picked together
    inbox_wanted = Signal()  # a click on your ring, or on what waits beside it
    answer_asked = Signal(str, str)  # a click on a question's bubble: its dot's team and session, to answer it
    link_menu_asked = Signal(str, str, QPoint)  # a right-click on a link tied by hand: its two sessions, where
    talk_picked = Signal(object)  # a click on a link: whose talk (pairs of dots' keys)
    viewport_changed = Signal()  # camera or node layout updated (for smart auto MinimapHud)

    def __init__(self, now: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self.now = now
        self.clock: Callable[[], float] = time.time  # the time of day messages are told in
        self.bows: dict[tuple[str, str], float] = {}  # how far each link bows round what is in its way
        self.bowed: dict[tuple[str, str], float] = {}  # and how far it does now, on its way there
        self.unsure: set[tuple[str, str]] | None = None  # those between teams, chosen anew once all are nearly there
        self.boxes: dict[str, tuple[tuple[float, float], Dot]] = {}  # every head and its words, for the ways round them
        self.mode = motion()
        self.space = Space()
        self.cam, self.aim = Camera(), Camera()
        self.gathered_till = -math.inf  # the first reading's heads come till then (gather)
        self.watched: tuple[float, float] | None = None  # where Bit is on its way down, in the world (watch)
        self.canvas_mode = False  # True in Option B full-bleed Canvas Space (spatial dot grid, no legacy foot)
        self.zoom_told = 0  # the percent last told (zoom_changed)
        self.many: list[str] = []  # the sessions picked together
        self.bubbles: dict[str, Bubble] = {}  # the questions put to you, where they were drawn last
        self.seats: dict[str, Seat] = {}  # their places
        self.hand: QPointF | None = None  # where the pointer is on this widget
        self.by_hand = False  # you moved the view: the bubbles go with it, the pointer at them or not
        self.tail_to: QRect | None = None  # the card a tail leads to (set_opened)
        self.turn_asks: dict[str, str] = {}  # by session: what its turn ended by asking (set_turn_asks)
        self.permits: dict[str, str] = {}  # by session: what your OK can be given for from here (set_permits)
        self.opened = ""  # the session whose question is open over the space
        self.said_at: list[QRectF] = []  # the words under the heads, where they were drawn last
        self.said_cam = Camera(0.0, 0.0, 1.0)  # and the view it was
        self.guest: tuple[str, int] = ("", 0)  # whom spot_beside was asked for last, and which of its places it had
        self.adding: str | None = None  # the dot (or 'team:name') Shift is held down on
        self.answering: str | None = None  # the dot whose question the button is down on
        self.before_hand: tuple[dict[str, Home], dict[str, tuple[float, float]]] = ({}, {})  # as a drag found them
        self.hud_margins: tuple[float, float] | None = None  # (left_px, right_px) occluded by side HUDs in Canvas Mode
        self.fitting = True  # the view follows the teams until you zoom, pan or drag
        self.clear_flights()
        self._last_user_shot: dict[str, float] = {}  # target key -> last shoot_to_session timestamp (dedup poll)
        self.pinned_positions: dict[str, tuple[float, float]] = {}  # session_id -> pinned world (x, y)
        self.hovered: str | None = None
        self._pill_hovered: bool = False
        self._left_while_pill: bool = False
        self.chosen: str | None = None
        self.left = ""  # the session of the head picked, once that head went by itself: till another pick or none
        self.focused: str | None = None  # the team eased onto (focus): the rest dimmed
        self.spotlight: str | None = None  # project spotlighted from PROJECTS rail (Canvas Mode)
        self.search_matches: set[str] | None = None  # session IDs matching live search spotlight (None = off)
        self.dragging: str | None = None
        self.drop_target: str | None = None  # magnetic merge target node key while dragging a lone node
        self.related_links: set[tuple[str, str]] = set()  # visual-only session relation pairs (sid_a, sid_b)
        self.panning: QPointF | None = None
        self.pressed: QPointF | None = None
        self.last_frame = now()
        self.tints: dict[str, str] = {}  # every view's: a team has one colour everywhere
        self.picked_tints: dict[str, str] = {}  # the teams you gave a colour, here or not
        self.trying: Trying | None = None  # a team shown in a colour not kept yet
        self.labels: dict[str, QRectF] = {}  # each team's name where it was drawn last (a click picks the team)
        self.shown_once = False  # the first call lays the space out at once: nothing grows in
        self.teams_known = 0  # teams in the view, open members or not (the words when none is open)
        self.read = False  # told the teams once: till then it is reading them (never 'no teams yet')
        self.rng = random.Random(7)
        self.arrivals = Arrivals()  # a team just made: its heads on their way here, and dozing till their sessions open
        self.gathering: Wave | None = None  # the first reading's heads, drawn while they come together (landing)
        self.raising = Raising(self)  # closed sessions brought back, while they are on their way
        self.last_set: tuple = ([], None, 0, None)  # what set_members was told last
        self.unplaced: set[str] = set()  # new dots with nobody of their team here: at their place once it is known
        self.threads: dict[tuple[str, str], Thread] = {}  # what is said between two teams, as one line (thread_of)
        self.thread_over: tuple[str, str] | None = None  # the one the pointer is on: opened into who talks to whom
        self.brought: str | None = None  # whose lines the pointer brought: a dot's key, or 'team:name'
        self.nearest = math.inf  # how near it has come to them since
        self.letting = QTimer(self)
        self.letting.setSingleShot(True)
        self.letting.setInterval(LET_GO_MS)
        self.letting.timeout.connect(self.lines_go)
        self.passing = QTimer(self)
        self.passing.setSingleShot(True)
        self.passing.setInterval(PASS_MS)
        self.passing.timeout.connect(self.stays_there)
        self.stands_on: str | None = None  # whom it is over while another's lines are there
        self.talk_of: TalkOf | None = None  # what pairs of dots said to each other (the window's reading)
        self.talk_over: Pairs = ()  # whose link the pointer is on, or that of the head under it that has just talked
        self.talk_open: Pairs = ()  # whose talk the Preview shows: their links stay lit
        self.talk_lit: Pairs = ()  # the first of them once its note is there: its links brighter
        self.guests: Callable[[], Callable[[], Collection[QRect]] | None] = lambda: None  # set_guests
        self.on_link = False  # the pointer is on the link itself: a click opens the talk
        self.on_snail: tuple[str, str] | None = None  # and on the snail of a question there: who asked, and whom
        self.pointer = QPointF()
        self.on_pile: str | None = None  # and on what this one has not read yet: its blocks, or its hourglass
        self.pile_told = 0  # so many the note counted
        self.note = TalkNote(self)
        self.noting = QTimer(self)  # the pointer only passing over a link brings no note
        self.noting.setSingleShot(True)
        self.noting.setInterval(NOTE_AFTER_MS)
        self.noting.timeout.connect(self.show_note)
        self.corner = QRectF()  # where the minimap stands, on the screen (set_corner): no team's name goes under it
        self.name_at: dict[str, tuple[float, bool, float]] = {}  # where a name stands (name_over), kept while it is clear
        self.frame_from: QPointF | None = None  # Shift and a drag over the ground: the frame's first corner
        self.frame_to = QPointF()
        self.classic_homes: dict[str, Home] = self.space.homes  # the classic dock's, for as long as it is up
        self.canvas_homes: dict[str, Home] = {}  # the canvas's: kept across restarts (homes_changed)
        self.homes_told: dict = {}
        self.shaped: dict[str, tuple[dict[str, Home], dict[str, Home]]] = {}  # a team put into a shape: before, after
        self.tried: Looked | None = None  # an arrangement of all of it is only looked at (try_whole): what it was before
        self.arranged: Before | None = None  # the last arrangement of all of it: the way back
        self.shaped_all: set[str] = set()  # the teams the last shape for all of them was for
        self.laid: tuple = ()  # what the bodies were last arranged for: the same again moves nothing
        self.laid_size = PLAIN_SKY  # the ground they were laid out for
        self.moved = False  # something was put somewhere by hand: a new shape of the dock leaves all where it is
        self.held: dict[str, tuple[float, float]] = {}  # the heads a drag takes along, each from the pointer
        self.carrying: str | None = None  # the team a drag takes along by its lead or its name
        self.cache: tuple[QPixmap, ...] | None = None  # the still picture: under the auras, over them, over the messages
        self.crowded, self.felt_at = False, 0  # many heads do something about a message; the last beat they were drawn at (feel)
        self.new_line = False  # a link more than in it: only the lowest of the three is drawn again
        self.frames = QTimer(self)
        self.frames.setTimerType(Qt.TimerType.PreciseTimer)
        self.frames.setInterval(FRAME_MS)
        self.frames.timeout.connect(self.on_frame)
        self.unlit = QTimer(self)  # calm: a message's still body goes
        self.unlit.setSingleShot(True)
        self.unlit.timeout.connect(self.put_out)
        self.later = QTimer(self)  # a scene that stands goes on then (call_again)
        self.later.setSingleShot(True)
        self.later.timeout.connect(lambda: self.wake(physics=False))
        self.unsaid = QTimer(self)  # calm, no motion: an answered question's bubble goes
        self.unsaid.setSingleShot(True)
        self.unsaid.timeout.connect(self.redraw)
        self.reseat = QTimer(self)  # a bubble has stood badly for long enough then
        self.reseat.setSingleShot(True)
        self.reseat.timeout.connect(self.redraw)
        self.breaths = Breaths(self)  # on teamgraph's Beat with every other picture that breathes
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)  # T brings the keys here: T again makes a team
        self.awake = False  # its heads move, drawn over the still picture: while one of them does something (look_alive)
        self.beat = self.resting = 0  # the beats so far; how many are at rest (poses.in_turn)
        self.roused = self.last_stir = -math.inf  # since when, and when one last did
        self.shutting: frozenset[str] = frozenset()  # closed a moment ago: their eyes still go out
        self.paints = 0
        self.full = True  # each frame draws the whole picture (reshaping), else the still one is kept
        self.space.tuning = load_tuning()
        self.resettle = QTimer(self)  # calm or no motion: a setting moved, its new rest once the slider pauses
        self.resettle.setSingleShot(True)
        self.resettle.setInterval(RESETTLE_MS)
        self.resettle.timeout.connect(self.lay_again)

    # --- the world changing -------------------------------------------------------------------------

    def lively(self) -> bool:
        return self.mode == "full"

    def tint(self, team: str) -> str:
        if not team:  # a lone session: no team's tint
            return LONE_TINT
        if team not in self.tints:
            self.tints[team] = self.next_tint(team)
        return self.tints[team]

    def next_tint(self, team: str = "", fresh: bool = False) -> str:
        """The colour a team new here gets: one of this name its own of before (not when fresh), where it is free; none that
        another has or that you gave one, as long as there are any; not given yet."""
        used = {self.tints[t] for t in self.teams() if t in self.tints and t != team}
        used.update(tint for t, tint in self.picked_tints.items() if t != team)
        home = self.canvas_homes.get(f"team:{team}")
        free = [t for t in PICKED_TINTS if t not in used]
        if home is not None and home.tint in free and not fresh:  # the one it had before the restart
            return home.tint
        return free[0] if free else TINTS[len(self.tints) % len(TINTS)]

    def pick_tints(self, picked: Mapping[str, str]) -> None:
        """The colours you gave: a team has yours whatever others have, and one that got the same by itself takes a free one."""
        if picked == self.picked_tints:
            return
        trying, was = self.trying, self.picked_tints
        self.try_tint()
        known, theirs, self.picked_tints = list(self.tints), set(picked.values()), dict(picked)
        for team in known:
            if team not in picked and (team in was or self.tints[team] in theirs):
                self.tints[team] = self.next_tint(team, fresh=True)
        self.tints.update(picked)
        if trying is not None:  # read again meanwhile
            self.try_tint(trying.team, trying.tint)

    def try_tint(self, team: str = "", tint: str = "") -> None:
        """A team shown in a colour while you look at it (none: the one it would get by itself); no team: as it was."""
        if self.trying is not None:
            self.tints[self.trying.team] = self.trying.was
            self.trying = None
        if team:
            was = self.tint(team)
            self.trying = Trying(team, tint, was)
            self.tints[team] = tint or (self.next_tint(team, fresh=True) if team in self.picked_tints else was)

    def colour_of(self, n: Node) -> str:
        """A dot's colour: its team's tint; a lone session's, its project's hue (grey with none)."""
        if n.team or n.key == YOU:
            return self.tint(n.team)
        if not n.project:
            return LONE_TINT
        return LONE_TINTS[zlib.crc32(n.project.encode("utf-8", "surrogatepass")) % len(LONE_TINTS)]

    def teams(self) -> list[str]:
        return sorted({n.team for n in self.space.alive() if n.team})

    def set_members(self, members: list[Member], links: Mapping[tuple[str, str], tuple] | None = None,
             teams_known: int | None = None, rosters: dict[str, tuple[str, list[str]]] | None = None) -> None:
        """The open members now, and the wires between them (pair: (kind, messages)): members come, go and
        change; a wire new since the last call is born; nothing moves when nothing changed. rosters: each team's
        whole roster and when it was made (its members' slots are kept while they are closed)."""
        was_read = self.read
        if not self.read:  # read once: the words before it go (drawn again, even with nothing to show)
            self.read = True
            self.redraw()
        now, nodes = self.now(), self.space.nodes
        self.last_set = (members, links, teams_known, rosters)
        members = self.raising.held(members, now)
        if self.arrivals.expected:
            members = [*members, *self.arrivals.still({m.key for m in members}, rosters, now)]
            if rosters is not None:
                rosters = {t: self.space.rosters[t] for t in {m.team for m in members} if t in self.space.rosters} | rosters
        self.teams_known = len({m.team for m in members}) if teams_known is None else teams_known
        wanted = {m.key: m for m in members}
        animate = self.lively() and (self.shown_once or (was_read and bool(wanted)))
        before = set(self.teams())
        touched: set[str] = set()  # the teams whose links are made again
        restyled = False
        hover_refresh = False
        arrived: list[tuple[str, bool]] = []  # the dots just opened, and whether each came over from a lone session
        if rosters is not None:
            self.space.rosters = rosters
        # Detect sessions migrating across keys (e.g. lone '/sid' -> team 'shop/api') so they glide smoothly
        wanted_by_sid = {m.session: m.key for m in members if m.session}
        migrated: dict[str, tuple[float, float, str]] = {}
        for key, node in list(nodes.items()):
            if key != YOU and node.gone is None and key not in wanted:
                new_key = wanted_by_sid.get(node.session) if node.session else None
                if new_key and new_key not in nodes:
                    migrated[new_key] = (node.x, node.y, node.team)
                    if self.hovered == key:
                        self.hovered = new_key
                        hover_refresh = True
                    if self.brought == key:
                        self.brought = new_key
                    if self.chosen == key:
                        self.chosen = new_key
                    self.drop(key)
                    touched.add(node.team)
                else:
                    if self.hovered == key:
                        self.hovered = None
                        hover_refresh = True
                    if self.chosen == key and new_key:  # it took the place of one that had not started
                        self.chosen = new_key
                    self.leave(node, now, animate=animate)
                    touched.add(node.team)
        for key, m in wanted.items():
            node = nodes.get(key)
            if node is None or node.gone is not None:
                mig = migrated.get(key)
                self.open(m, node, now, from_pos=(mig[0], mig[1]) if mig is not None else None)
                touched.add(m.team)
                created = nodes[key]
                if animate and created.live and (mig is None or m.team):
                    arrived.append((key, mig is not None))
                continue
            prev_state, prev_face = node.state, node.face
            prev_live = node.live
            prev_ctx = node.context
            prev_session = node.session
            if (node.state, node.cli, node.model, node.colour, node.lead, node.session, node.project, node.live,
                    node.context, node.activity, node.account, node.account_color, node.mark, node.asks, node.since) != (
                    m.state, m.cli, m.model, m.colour, m.lead, m.session, m.project, m.live, m.context, m.activity,
                    m.account, m.account_color, m.mark, m.asks, m.since):
                if m.asks and node.asks != m.asks:
                    node.asked = now if animate else -math.inf
                if node.lead != m.lead:
                    touched.add(m.team)
                (node.state, node.cli, node.model, node.colour, node.lead, node.session, node.project, node.live,
                 node.context, node.activity, node.account, node.account_color, node.mark, node.asks, node.since) = (
                    m.state, m.cli, m.model, m.colour, m.lead, m.session, m.project, m.live, m.context, m.activity,
                    m.account, m.account_color, m.mark, m.asks, m.since)
                node.measure()
                restyled = True
                coming = self.arrivals.flying(key, now)  # it takes its new face once it is there
                if animate and not coming:
                    node.turn(prev_face, now)
                if (key == self.hovered
                        and (prev_live != m.live or prev_state != m.state
                             or prev_session != m.session or prev_ctx != m.context)):
                    hover_refresh = True
                if animate and not coming:
                    if not prev_live and m.live and self.raising.wakes(node):
                        pass  # its squares were its arrival
                    elif not prev_live and m.live:
                        self._spawn_arrival_fx(node, now, resumed=True)
                    elif prev_live and not m.live:
                        self._spawn_departure_fx(node, now, dormant_only=True)
                    elif m.live and prev_state != "asks" and m.state == "asks":
                        self._add_ring(SpaceRing(node.x, node.y, node.radius + 1.5, node.radius + 20.0, now, 0.9,
                                                 ASK, width=1.4, alpha=170.0, key=node.key))
                    elif m.live and prev_state != "needs" and m.state == "needs":
                        self._spawn_needs_ping(node, now)
                    elif m.live and prev_state not in ("working", "aside") and m.state in ("working", "aside"):
                        self._spawn_active_pulse(node, m.state, now)
        if wanted and YOU not in nodes:
            nodes[YOU] = Node(YOU, "", YOU, False, 0.0, 0.0, -math.inf, scale=self.space.tuning.size, eye=self.cam)
            nodes[YOU].measure()
            self.unplaced.add(YOU)
        elif not wanted and YOU in nodes:
            del nodes[YOU]
            self.space.links = {k: v for k, v in self.space.links.items() if YOU not in k}
        told = {pair(a, b) for a, b in (links or {})}
        for k, link in list(self.space.links.items()):  # a lone session's tie to you: only while it waits for you
            if k not in told and (link.kind == "cross"
                                  or link.kind == "you" and any(end.startswith("/") for end in k)):
                del self.space.links[k]
                restyled = True
        if self.left and self.chosen is None:  # the one picked has a head again
            self.chosen = next((n.key for n in self.space.alive() if n.session == self.left), None)
        here = set(self.teams())
        for team in sorted(here - before):  # back again, its colour another's by now: a free one
            if team not in self.picked_tints and any(self.tint(team) == self.tint(other) for other in here - {team}):
                del self.tints[team]
        for team in touched:
            self.relink(team, now, animate=animate)
        born = self.wires(links or {}, now, animate=animate)
        if self._sync_related(now, animate=animate):
            born = True
        if self.many:
            here_now = {m.session for m in members}
            self.pick_together([sid for sid in self.many if sid in here_now])
        moved = self.arrange()
        if (new := here - before) and not self.in_view([n for n in self.space.alive() if n.team in new]):
            self.fitting = True
        for key, joined in arrived:  # once each has its place
            (self._spawn_team_join_fx if joined else self._spawn_arrival_fx)(nodes[key], now)
        if not self.shown_once and not was_read and wanted:  # the first cold load: laid out at once, nothing growing in
            self.shown_once = True
            for n in nodes.values():
                n.born = -math.inf
            for link in self.space.links.values():
                link.born = -math.inf
            self.settle()
            self.redraw()
        elif touched or moved:
            if wanted:
                self.shown_once = True
            self.changed()
        elif restyled or born:  # a state, a message, a new link: drawn again, nobody moves
            self.redraw()
        if hover_refresh:
            if self.hovered is not None:
                cur = self.space.nodes.get(self.hovered)
                if cur is None or cur.gone is not None:
                    self.hovered = None
            self._emit_hover(self.hovered)

    def open(self, m: Member, old: Node | None, now: float, *,
             from_pos: tuple[float, float] | None = None) -> None:
        nodes = self.space.nodes
        pinned_at = self.pinned_positions.get(m.session) if m.session else None
        if pinned_at is not None:
            at = pinned_at
        elif from_pos is not None:
            at = from_pos
        elif old is not None:  # coming back while it shrank away: from where it was
            at = (old.x, old.y)
        else:  # from its team's middle; else at its own place, which arrange gives it
            at = next(((n.x, n.y) for n in sorted(nodes.values(), key=lambda n: (not n.lead, n.key))
                       if m.team and n.team == m.team and n.gone is None and n.key not in self.unplaced), None)
            if at is None:
                at = (0.0, 0.0)
                self.unplaced.add(m.key)
        born = -math.inf if (from_pos is not None or not self.lively()) else now
        node = Node(m.key, m.team, m.name, m.lead, at[0], at[1], born, m.state,
                    m.cli, m.model, m.colour, m.session, scale=self.space.tuning.size, project=m.project, live=m.live,
                    context=m.context, activity=m.activity, pinned=pinned_at is not None,
                    account=m.account, account_color=m.account_color, mark=m.mark, asks=m.asks, since=m.since,
                    asked=now if m.asks and self.lively() else -math.inf, eye=self.cam)
        node.measure()
        nodes[m.key] = node
        self.tint(m.team)

    # --- a team just made -----------------------------------------------------------------------------------

    def arrive(self, team, heads: Collection[tuple[str, QPointF, float]], tint: str = "") -> None:
        """A team (teams.Team) just made in a window over this one: its members are here at once, dozing till their
        sessions are open (spacearrive). heads: those seen there, as (name, its middle on the screen, its radius):
        they fly from there to their places in this order, the lead last. tint: the colour they had there."""
        now, lead = self.now(), team.lead
        made = [Member(team.name, m.name, m is lead, "idle", m.cli, "opening", look.MUTED, live=False) for m in team.members]
        if tint and not any(self.tint(t) == tint for t in self.teams() if t != team.name):
            self.tints[team.name] = tint
        self.space.rosters = {**self.space.rosters, team.name: (team.created, [m.name for m in team.members])}
        self.arrivals.expect(made, now)
        before = {n.key for n in self.space.alive()}
        self.set_members(*self.last_set)
        nodes, new = self.space.nodes, {m.key: m for m in made if m.key not in before}
        if self.lively() and self.isVisible():
            spots = [(f"{team.name}/{name}", QPointF(self.mapFromGlobal(at)), radius) for name, at, radius in heads]
            spots = [one for one in spots if one[0] in new]
            self.arrivals.send(sorted(spots, key=lambda one: new[one[0]].lead), now)
            for key, _, _ in spots:
                node, landing = nodes[key], self.arrivals.coming[key].lands
                node.born, node.before, node.turned = -math.inf, "working", landing  # awake till it is there
                for link in self.space.links.values():
                    if key in (link.a, link.b):
                        link.born, link.lit_at = max(link.born, landing), -math.inf  # drawn once both are there
        self.fitting = self.fitting or self.focused == team.name
        if self.fitting:
            self.aim_fit()
        self.bring_in(now)
        self.cache = None
        self.wake()

    def bring_in(self, now: float) -> None:
        """Those on their way a frame further, to where their places will be once the view is there."""
        aim = self.aim
        for key, one in list(self.arrivals.coming.items()):
            node, home = self.space.nodes.get(key), self.space.place_of(key)
            if node is None or node.gone is not None or home is None or one.over_with(now):
                del self.arrivals.coming[key]
            elif now < one.lands:
                there = QPointF((home[0] - aim.x) * aim.s + self.width() / 2, (home[1] - aim.y) * aim.s + self.view_height() / 2)
                node.fx, node.fy = self.to_world(one.spot(now, there))
                node.x, node.y = node.fx, node.fy
            elif node.fx is not None and key != self.dragging:
                node.fx = node.fy = None
                node.x, node.y = home

    # --- the bodies: where the teams stand ------------------------------------------------------------------

    def open_ground(self) -> tuple[float, float]:
        """The ground between the canvas's panels, or the dock's: what the first layout and Tidy up fill."""
        if self.width() < 200 or self.height() < 160:
            return PLAIN_SKY
        left, right = (self.hud_margins or (320.0, 320.0) if self.width() > 1040 else (0.0, 0.0)) if self.canvas_mode else (0.0, 0.0)
        tall = self.view_height() - (SKY_ABOVE if self.canvas_mode and self.height() > 480 else TEAM_ABOVE)
        return max(300.0, self.width() - left - right), max(140.0, tall)

    def sky_below(self) -> float:
        """How far over the space's foot what fits in the view ends."""
        return (SKY_ABOVE if self.canvas_mode and self.height() > 480 else 0.0) / 2

    def standing(self) -> tuple:
        """Who is here, and where those pinned are: what the places were last given for."""
        space = self.space
        return (frozenset((n.key, n.lead, (n.bound or (n.x, n.y)) if n.pinned else None) for n in space.alive()),
                tuple(sorted((t, made) for t, (made, _) in space.rosters.items())))

    def arrange(self, force: bool = False) -> bool:
        """Whoever has no place yet given one, those gone let go: True when who is here changed (or force: all to
        their homes again). A new one alone in its team starts at its place, others glide there from their lead."""
        space, wants = self.space, self.standing()
        if wants == self.laid and not force and not self.unplaced:
            return False
        if self.tried is not None:  # somebody came or went while an arrangement is only looked at: back from it first
            self.try_whole()
        self.laid = wants
        space.size = self.laid_size = self.open_ground()
        space.arrange(again=force)
        self.clear_ways()
        for key in self.unplaced:
            node, at = space.nodes.get(key), space.place_of(key)
            if node is not None and at is not None and not node.pinned:
                node.x, node.y = at
        self.unplaced.clear()
        self.tell_homes()
        return True

    def tell_homes(self) -> None:
        """The canvas's homes to whoever keeps them, when one changed (a drag: once it is let go)."""
        if not self.canvas_mode or self.dragging is not None or self.carrying is not None:
            return
        today = date.today().isoformat()
        for key in self.space.spots:
            if (home := self.canvas_homes.get(home_key(key))) is not None:
                home.seen = today
        for team in self.teams():
            home = self.canvas_homes.setdefault(f"team:{team}", Home())
            home.seen = today
            home.tint = self.trying.was if self.trying is not None and self.trying.team == team else self.tint(team)
        told = {key: {"x": round(h.x, 1), "y": round(h.y, 1), "order": list(h.order), "made": h.made, "tint": h.tint,
                      "seen": h.seen}
                for key, h in self.canvas_homes.items()}
        if told != self.homes_told:
            self.homes_told = told
            self.homes_changed.emit(told)

    def set_homes(self, homes: dict[str, dict]) -> None:
        """Where the canvas's bodies lived when it was last up."""
        self.canvas_homes = {key: Home(h["x"], h["y"], list(h["order"]), h["made"], h.get("tint", ""), h["seen"])
                             for key, h in homes.items()}
        self.homes_told = homes
        if self.canvas_mode:
            self.space.homes = self.canvas_homes
            if self.space.alive():
                self.arrange(force=True)
                self.changed()

    def arrange_again(self) -> None:
        """Tidy up: every head placed afresh over the open ground, those who talk near each other (the ones pinned by
        hand stay). Ctrl+Z puts them back."""
        self.moved_by_hand.emit("the tidying up", self.homes_now(), {})
        self.shaped.clear()
        for key in [k for k in self.space.homes if not k.startswith("team:")]:
            del self.space.homes[key]
        if self.space.alive():
            self.arrange(force=True)
            if new := self.tidied():
                self.space.put(new)
                self.laid = self.standing()
                self.clear_ways()
                self.tell_homes()
            self.fitting = True
            self.changed()

    def tidied(self) -> dict[str, tuple[float, float]]:
        """The teams as they stand, near each other and none in among another's heads."""
        told = self.told()
        return whole("tight", KEPT, told.at, told.dots, told.talks, told.size, told.ranks, names=told.names, room=self.room, tidy=True)

    # --- a team into a shape

    def can_shape(self, team: str = "") -> bool:
        """Whether there is a team (this one) of two or more here to put into a shape."""
        of: dict[str, list[bool]] = {}
        for n in self.space.alive():
            if n.team and team in ("", n.team):
                of.setdefault(n.team, []).append(n.pinned)
        return any(len(pins) > 1 and not all(pins) for pins in of.values())

    def shape(self, shape: str, team: str = "") -> bool:
        """A team (none named: every one) put into one of spaceformation.SHAPES, about where it is: its heads go there
        one after another. They live there then as if dragged there by hand: nothing holds them in the shape."""
        dots = {n.key: n.dot() for n in self.space.alive()}
        at = {k: spot for k, spot in self.space.spots.items() if k in dots}
        talks = self.space.talks()
        air, apart = room_between(self.room)
        new = in_shape(shape, team, at, dots, talks, air, apart) if team else all_in_shape(shape, at, dots, talks, air, apart)
        if not new:
            return False
        teams = {dots[k].team for k in new}
        before, homes = {t: self.homes_of(t) for t in teams}, self.homes_now()
        self.space.waits.clear()
        for t in teams:
            hub = next((new.get(k, at[k]) for k in at if dots[k].team == t and dots[k].lead), None)
            going = sorted((k for k in new if dots[k].team == t),
                           key=lambda k, hub=hub: (not dots[k].lead, math.dist(new[k], hub) if hub else 0.0, k))
            self.space.waits |= {k: int(i * min(ONE_BY_ONE, 14 / len(going))) for i, k in enumerate(going)}
        self.space.put(new)
        for t in teams:
            was = self.shaped.get(t)  # one shape after another: the way back is to before the first
            self.shaped[t] = (was[0] if was is not None and was[1] == before[t] else before[t], self.homes_of(t))
        if not team:
            self.shaped_all, self.fitting = teams, True
        self.put_down(f"the new shape of {team}" if team else "the teams' new shapes", homes)
        return True

    def can_unshape(self, team: str = "") -> bool:
        """Whether a team (none named: those last put into a shape together) has places to go back to."""
        return any(t in self.shaped and self.shaped[t][0] != self.homes_of(t) for t in ([team] if team else self.shaped_all))

    def unshape(self, team: str = "") -> bool:
        """As it was before the shape."""
        teams = [t for t in ([team] if team else sorted(self.shaped_all)) if self.can_unshape(t)]
        if not teams:
            return False
        homes = self.homes_now()
        for t in teams:
            self.space.homes |= {k: replace(home) for k, home in self.shaped.pop(t)[0].items()}
        self.arrange(force=True)
        self.put_down(f"putting {team} back" if team else "putting the teams back", homes)
        return True

    def homes_of(self, team: str) -> dict[str, Home]:
        keys = [home_key(n.key) for n in self.space.alive() if n.team == team]
        return {k: replace(self.space.homes[k]) for k in keys if k in self.space.homes}

    def put_down(self, words: str, homes: dict[str, Home], pins: dict[str, tuple[float, float]] | None = None) -> None:
        """Heads sent elsewhere by a click: drawn, saved and undone as after a drag. homes, pins: as they were."""
        self.moved = True
        self.clear_ways()
        self.changed()
        self.tell_homes()
        self.before_hand = homes, dict(self.pinned_positions) if pins is None else pins
        self.tell_moved(words)
        self.viewport_changed.emit()
        if pins is not None and pins != self.pinned_positions:
            self.pins_changed.emit(dict(self.pinned_positions))

    def set_pinned_positions(self, pins: dict[str, tuple[float, float]]) -> None:
        """Load saved session node pin positions and lock matching alive nodes in place."""
        self.pinned_positions = {sid: (float(x), float(y)) for sid, (x, y) in pins.items() if sid}
        for n in self.space.nodes.values():
            if n.key == YOU:
                continue
            pos = self.pinned_positions.get(n.session) if n.session else None
            if pos is not None:
                n.x, n.y = pos
                n.pinned = True
            else:
                n.pinned = False
        if self.arrange():
            self.changed()
        else:
            self.redraw()

    def is_pinned(self, session_id: str) -> bool:
        return bool(session_id and session_id in self.pinned_positions)

    def pin_session(self, session_id: str) -> bool:
        """Lock a session where it stands: Tidy up and a team carried along leave it there."""
        if not session_id:
            return False
        node = next((n for n in self.space.alive() if n.session == session_id), None)
        if node is None:
            return False
        node.pinned = True
        self.pinned_positions[session_id] = (round(node.x, 1), round(node.y, 1))
        self.pins_changed.emit(dict(self.pinned_positions))
        if self.arrange():
            self.changed()
        else:
            self.redraw()
        return True

    def unpin_session(self, session_id: str) -> bool:
        """A pinned session let go: it stays where it is, and moves again with its team or Tidy up."""
        if not session_id:
            return False
        removed = self.pinned_positions.pop(session_id, None) is not None
        node = next((n for n in self.space.alive() if n.session == session_id), None)
        was_pinned = bool(node is not None and node.pinned)
        if node is not None:
            node.pinned = False
        if not removed and not was_pinned:
            return False
        self.pins_changed.emit(dict(self.pinned_positions))
        self.arrange()
        self.changed()
        return True

    def toggle_pin_session(self, session_id: str) -> bool:
        """Toggle pin state for session_id; returns True when now pinned."""
        if self.is_pinned(session_id):
            self.unpin_session(session_id)
            return False
        return self.pin_session(session_id)

    def unpin_all(self) -> int:
        """Every pin let go: all stay where they are."""
        count = len(self.pinned_positions)
        any_node = any(n.pinned for n in self.space.nodes.values())
        if not count and not any_node:
            return 0
        self.pinned_positions.clear()
        for n in self.space.nodes.values():
            n.pinned = False
        self.pins_changed.emit({})
        self.arrange()
        self.changed()
        return count

    def leave(self, node: Node, now: float, *, animate: bool = False) -> None:
        node.fx = node.fy = None
        if self.hovered == node.key:
            self.hovered = None
        if self.chosen == node.key:
            self.chosen, self.left = None, node.session
        if self.lively():
            node.gone = now
            if animate and node.live:
                self._spawn_departure_fx(node, now, dormant_only=False)
        else:
            self.drop(node.key)

    def drop(self, key: str) -> None:
        self.space.nodes.pop(key, None)
        self.space.links = {k: v for k, v in self.space.links.items() if key not in k}

    def relink(self, team: str, now: float, *, animate: bool = False) -> None:
        """A team's own links: its lead to each member; nobody leading, every two members (drawn not). Lone
        sessions are no team: none."""
        if not team:
            return
        members = [n for n in self.space.alive() if n.team == team]
        lead = next((n for n in members if n.lead), None)
        wanted: dict[tuple[str, str], str] = {}
        for n in members:
            if lead is not None and n is not lead:
                wanted[pair(lead.key, n.key)] = "lead"
            elif lead is None:
                for other in members:
                    if other.key > n.key:
                        wanted[pair(n.key, other.key)] = "kin"
        keys = {n.key for n in members}
        for k, link in list(self.space.links.items()):
            if link.kind in ("lead", "kin") and (k[0] in keys or k[1] in keys) and k not in wanted:
                del self.space.links[k]
        for k, kind in wanted.items():
            link = self.space.links.get(k)
            if link is None:
                born_link = Link(k[0], k[1], kind, now if self.lively() else -math.inf)
                if animate and kind == "lead":
                    born_link.lit_at = now
                    born_link.lit = self.tint(team)
                self.space.links[k] = born_link
            elif link.kind != kind:
                link.kind = kind

    def set_related_links(self, pairs: list[tuple[str, str]] | set[tuple[str, str]]) -> None:
        """Update visual-only relation links between sessions (never stored as teams)."""
        clean = {(a, b) if a <= b else (b, a) for a, b in pairs if a and b and a != b}
        if clean == self.related_links:
            return
        self.related_links = clean
        self._sync_related(self.now(), animate=self.lively() and self.shown_once)
        self.redraw()

    def _sync_related(self, now: float, *, animate: bool = False) -> bool:
        """Synchronize 'rel' links in space.links with self.related_links for currently alive nodes."""
        by_sid = {n.session: n.key for n in self.space.alive() if n.session}
        wanted: set[tuple[str, str]] = set()
        for sa, sb in self.related_links:
            ka, kb = by_sid.get(sa), by_sid.get(sb)
            if ka and kb and ka != kb:
                wanted.add(pair(ka, kb))
        changed = False
        for k, link in list(self.space.links.items()):
            if link.kind == "rel" and k not in wanted:
                del self.space.links[k]
                changed = True
        for k in wanted:
            known = self.space.links.get(k)
            if known is not None and known.kind == "cross":  # they talk too: tied by hand from now on
                known.kind = "rel"
                changed = True
            elif known is None:
                born_link = Link(k[0], k[1], "rel", now if self.lively() else -math.inf)
                if animate:
                    born_link.lit_at = now
                    born_link.lit = "#c8d0de"
                self.space.links[k] = born_link
                changed = True
        return changed

    def wires(self, links: Mapping[tuple[str, str], tuple], now: float, *, animate: bool = False) -> bool:
        """The bus wires, those between teams and those to you: how much, when last and who last (a Wire, or its
        first two); True when one is new or reads otherwise than before."""
        changed = False
        clock = self.clock()
        for (a, b), wire in links.items():
            kind, count, at, last = wire if len(wire) == 4 else (*wire, 0.0, "")
            k = pair(a, b)
            ends = [self.space.nodes.get(a), self.space.nodes.get(b)]
            if any(n is None or n.gone is not None for n in ends):
                continue
            link = self.space.links.get(k)
            if link is None:
                link = Link(k[0], k[1], kind, now if self.lively() else -math.inf, count)
                if animate and kind == "you":  # what others said is seen on its way (flowing), not on a line
                    src = ends[0] if ends[0] is not None and ends[0].key != YOU else ends[1]
                    link.lit_at = now
                    link.lit = self.colour_of(src) if src is not None else look.accent()
                self.space.links[k] = link
                changed = True
            told = (count, at, last, fresh_of(at, clock) if link.kind == "you" else 1.0)
            if told != (link.count, link.at, link.last, link.fresh):
                link.count, link.at, link.last, link.fresh = told
                changed = True
        return changed

    def set_state(self, key: str, state: str) -> None:
        node = self.space.nodes.get(key)
        if node is not None and node.state != state:
            before, node.state = node.face, state
            if self.lively():
                node.turn(before, self.now())
            self.redraw()

    def tie(self, a: str, b: str, kind: str, alpha: float = 0.0) -> Link:
        """The link between two dots, made now when there is none: drawn from now on, moving nobody (alpha: how
        much it once woke the space by)."""
        k = pair(a, b)
        link = self.space.links.get(k)
        if link is None:
            link = self.space.links[k] = Link(k[0], k[1], kind, self.now() if self.lively() else -math.inf)
            if self.hovered is None:
                self.new_line = True
            else:  # what is lit, and the words at the lines of the one under the pointer
                self.cache = None
        return link

    def lay_again(self) -> None:
        self.arrange(force=True)
        self.changed()

    def changed(self) -> None:
        self.cache = None
        if self.lively():
            self.space.wake()
        else:
            self.settle()
        self.wake(physics=False)
        self.update()

    def redraw(self) -> None:
        self.cache = None
        self.wake(physics=False)
        self.update()

    def settle(self) -> None:
        """The layout to its rest at once (the first show; calm and no motion each time)."""
        self.space.rest()

    def tune(self, tuning: Tuning) -> None:
        """The settings changed (a slider moving): the forces and sizes to them, the space moving to its new
        rest, then still; calm or no motion, at its rest at once when the slider pauses. Thickness and words:
        drawn again, nothing moves."""
        before, self.space.tuning = self.space.tuning, tuning
        if tuning.size != before.size:
            for n in self.space.nodes.values():
                n.scale = tuning.size
                n.measure()
        shaped = (tuning.link, tuning.distance, tuning.repel, tuning.centre, tuning.size)
        if shaped == (before.link, before.distance, before.repel, before.centre, before.size):
            self.redraw()
        elif self.lively():
            self.arrange(force=True)
            self.changed()
        else:
            self.resettle.start()
            self.redraw()

    def set_motion(self, mode: str) -> None:
        if mode == self.mode:
            return
        self.mode = mode
        if not self.lively():
            self.raising.clear()
            self.clear_flights()
            for n in [n for n in self.space.nodes.values() if n.gone is not None]:
                self.drop(n.key)
            for key in self.arrivals.coming:
                self.space.nodes[key].fx = self.space.nodes[key].fy = None
                self.space.wake()
            self.arrivals.coming.clear()
            for n in self.space.nodes.values():
                n.born = -math.inf
            for link in self.space.links.values():
                link.born = -math.inf
            if self.space.running() and self.dragging is None:
                self.settle()
        self.redraw()

    # --- the first reading over it (loading.py) -----------------------------------------------------------

    def gather(self, wave: Wave | None = None) -> None:
        """The first reading shown: the heads come together where they belong as the wave passes them; none: each grows in
        its place. The view is at once where it will be. Once, at the first reading; calm or no motion: all are there already."""
        if not self.lively() or not self.isVisible() or not self.space.alive() or self.gathered_till > -math.inf:
            return
        self.aim_fit()
        self.cam.x, self.cam.y, self.cam.s = self.aim.x, self.aim.y, self.aim.s
        now = self.now()
        self.gathered_till = now + GATHER_SECONDS
        for n in self.space.alive():
            if n.key != YOU:
                n.born = now if wave is None else -math.inf
        for link in self.space.links.values():
            link.born = now + APPEAR / 2
        if wave is not None:
            self.gathering = wave
            wave.begin(now)
        self.cache = None
        self.wake()
        self.viewport_changed.emit()

    def gathered(self, now: float) -> float:
        """How far the words are up: none while the first heads come (gather), then all of them."""
        return clamp((now - self.gathered_till) / 0.35 + 1.0)

    def watch(self, point: QPointF | None) -> None:
        """The heads at work or waiting for you look there (Bit on its way down, in this widget); None: no more."""
        if point is None and self.watched is None:
            return
        self.watched = None if point is None else self.to_world(point)
        if not self.full:  # else all of it is drawn each frame
            for n in self.space.alive():
                if n.live and n.state in faces.ALIVE:
                    self.update(self.aura_rect(n))

    # --- the clock: frames while anything moves, the Beat while only auras do, else nothing --------------

    def moving(self, now: float) -> bool:
        return self.reshaping(now) or self.flying(now) or self.popping(now) or self.raising.busy() or bool(self.quick(now))

    def quick(self, now: float) -> list[Node]:
        """The heads whose motion wants every frame: a hop, a change of state."""
        if not self.lively():
            return []
        return [n for n in self.space.alive()
                if now - n.turned < poses.TURN or (n.live and n.state == "needs" and poses.hops(n.key, now, n.radius * self.cam.s))]

    def look_alive(self, now: float) -> None:
        """The heads move while one of them is at work or wants something, or a message flies; a moment after the last
        of it they stand still, in the still picture again, and nothing is drawn till something happens."""
        stirs = self.lively() and (self.flying(now) or any(
            (n.live and n.state in faces.ALIVE) or now - n.turned < poses.TURN for n in self.space.alive()))
        if stirs:
            self.last_stir = now
            if not self.awake:
                self.roused = now
        awake = stirs or (self.awake and self.lively() and now - self.last_stir < CALMS and len(self.space.nodes) > 1)
        shutting = frozenset(n.key for n in self.space.alive() if not n.live and now - n.turned < poses.TURN) if awake else frozenset()
        if (awake, shutting) != (self.awake, self.shutting):
            self.awake, self.shutting = awake, shutting
            if self.cache is not None:  # only the heads go from the still picture into the moving one, or back
                self.cache = self.cache[0], self.layer(self.draw_over, now), self.cache[2]
            for n in self.space.alive():
                self.update(self.aura_rect(n))

    def stir(self, now: float) -> float:
        """How much of their own way the heads go: up as they wake, down before they stand still."""
        return poses.smooth((now - self.roused) / 0.6) * (1.0 - poses.smooth((now - self.last_stir - 0.1) / (CALMS - 0.2)))

    def stir_of(self, n: Node, now: float) -> float:
        return self.stir(now) * (poses.in_turn(n.key, now, self.resting) if n.face == "idle" else 1.0)

    def popping(self, now: float) -> bool:
        """A question's bubble coming up, or going to another place."""
        return any(0.0 <= now - n.asked < POP_SECONDS for n in self.space.alive()) or (
            self.lively() and any(now - seat.slid < SLIDES for seat in self.seats.values()))

    def reshaping(self, now: float) -> bool:
        """Anything that changes the still picture itself: the springs, a drag, a member growing in or
        shrinking away, hover's fade, the view moving. Each frame then draws the whole of it. Not a new link:
        it is in the picture at once, under the glow of the message that made it."""
        if self.held or (self.space.running() and self.space.alive()):
            return True
        if any(abs(self.bowed.get(k, bow) - bow) > 0.004 for k, bow in self.bows.items()):
            return True
        if now < self.gathered_till or self.arrivals.coming:
            return True
        if any(now - n.born < APPEAR or n.gone is not None for n in self.space.nodes.values()):
            return True
        lit = self.lit()
        if any(abs(n.shade - self.shade_aim(n, lit)) > 0.004 for n in self.space.nodes.values()):
            return True
        if self.fitting and self.space.alive():
            self.aim_fit()
        return self.view_goes()

    def breathing(self) -> bool:
        """The heads' own small motion, on the Beat."""
        return self.lively() and (self.awake or any(n.live and n.state in faces.ALIVE for n in self.space.alive()))

    def can_move(self) -> bool:
        return self.isVisible() and not self.window().isMinimized()

    def wake(self, physics: bool = True) -> None:
        if physics:
            self.space.wake()
        if not self.can_move():
            self.frames.stop()
            self.breaths.stop()
            return
        now = self.now()
        if not self.lively() and self.dragging is None:  # calm, no motion: the view and the fades at once
            self.snap_still()
        self.look_alive(now)
        self.full = self.reshaping(now)
        if self.moving(now):
            only = not (self.full or self.flying(now) or self.popping(now) or self.raising.busy())  # only a head's own quick motion
            self.frames.setInterval(QUICK_MS if only else FRAME_MS)
            if not self.frames.isActive():
                self.last_frame = now
                self.frames.start()
        else:
            self.frames.stop()
        if self.breathing() and not self.full:  # the auras keep the Beat while only messages fly
            self.breaths.start()
        else:
            self.breaths.stop()

    def snap_still(self) -> None:
        if self.fitting and self.space.alive():
            self.aim_fit()
        self.cam.x, self.cam.y, self.cam.s = self.aim.x, self.aim.y, self.aim.s
        lit = self.lit()
        for n in self.space.nodes.values():
            n.shade = self.shade_aim(n, lit)
        self.ease_bows(1.0)

    def on_frame(self) -> None:
        now = self.now()
        dt = min(0.1, now - self.last_frame)
        self.last_frame = now
        if self.space.running():
            self.space.tick()
            if self.unsure is None and self.space.far < NEARLY:
                self.unsure = self.bows.keys() - self.space.links.keys()
        self.ease_bows(1 - math.exp(-dt / 0.11))
        for n in [n for n in self.space.nodes.values() if n.gone is not None and now - n.gone > VANISH]:
            self.drop(n.key)
        self.step_flights(now, dt)
        k = 1 - math.exp(-dt / (FADE_SECONDS / 3))
        lit = self.lit()
        for n in self.space.nodes.values():
            n.shade += (self.shade_aim(n, lit) - n.shade) * k
        if self.fitting and self.space.alive():
            self.aim_fit()
        old_cx, old_cy, old_cs = self.cam.x, self.cam.y, self.cam.s
        k = 1 - math.exp(-dt / 0.11)
        self.cam.x += (self.aim.x - self.cam.x) * k
        self.cam.y += (self.aim.y - self.cam.y) * k
        self.cam.s *= (self.aim.s / self.cam.s) ** k
        cam_moved = (
            abs(self.cam.x - old_cx) > 0.25
            or abs(self.cam.y - old_cy) > 0.25
            or abs(self.cam.s - old_cs) > 0.002
        )
        self.bring_in(now)
        raised = self.raising.step(now)
        if self.gathering is not None:
            self.gathering.step(now)
        full = self.reshaping(now)
        self.look_alive(now)
        if full or self.full:
            self.cache = None
            self._last_flight_rects = []
            self.update()
        else:  # only messages & smoke: repaint current + previous flight rects so drifting smoke never smears
            cur_rects = [*self.flight_rects(), *self.lit_rects(now), *(self.aura_rect(n) for n in self.quick(now)), *raised]
            if self.popping(now):
                cur_rects += [bubble.reach().toAlignedRect() for bubble in self.bubbles.values()]
            for rect in (*self._last_flight_rects, *cur_rects):
                self.update(rect)
            self._last_flight_rects = cur_rects
            self.feel(now)
        if cam_moved:
            self.viewport_changed.emit()
        if full != self.full or not self.moving(now):
            if not full:
                self.cam.x, self.cam.y, self.cam.s = self.aim.x, self.aim.y, self.aim.s
                for n in self.space.nodes.values():
                    n.shade = self.shade_aim(n)
                self.ease_bows(1.0)
                self.viewport_changed.emit()
            self.wake(physics=False)

    @staticmethod
    def bar_box(n: Node, at: QPointF, r: float) -> QRectF:
        """Its context's bar; over the hat of a head seen larger than the ground too (grown)."""
        tall = faces.wearing(n.key, n.lead) in jobgear.TALL
        return faces.bar_box(at, r, n.lead, tall, HAT * max(0.0, r - n.full) if n.lead or tall else 0.0)

    def aura_rect(self, n: Node):
        spot, reach = self.to_screen(n.x, n.y), max(n.radius + 17, n.radius * faces.reach(n.key, n.lead, True)) * self.cam.s + 3
        return QRectF(spot.x() - reach, spot.y() - reach, 2 * reach, 2 * reach).toAlignedRect()

    def face_rect(self, n: Node, now: float) -> QRect:
        """As far as a head and what moves at it reach now: less than aura_rect for one that nothing happens to."""
        if n.key in self.talk.heads(now) or n.key in self.scenes.heads(now):
            return self.react_rect(n)
        if (n.state in ("needs", "asks") or not n.live or now - n.turned < 2 * poses.TURN or n.key in self.sprung
                or self.minds(n.key, now)):
            return self.aura_rect(n)
        up = 1.95 * n.radius if n.state == "idle" and poses.zed(n.key, now) < 1.2 else 0.0  # its z
        spot, reach = self.to_screen(n.x, n.y), max(up, 1.6 * n.radius, n.radius + 9.0, n.radius * faces.reach(n.key, n.lead)) * self.cam.s + 2
        return QRectF(spot.x() - reach, spot.y() - reach, 2 * reach, 2 * reach).toAlignedRect()

    def lit_rects(self, now: float) -> list:
        """Where the links a message just went along glow: all of a bowed one's way."""
        out, nodes = [], self.space.nodes
        for link in self.space.links.values():
            if 0.0 <= now - link.lit_at < GLOW_SECONDS and link.a in nodes and link.b in nodes:
                box = self._link_path(link, nodes[link.a], nodes[link.b]).boundingRect()
                reach = 8.0 * self.cam.s + 4.0
                out.append(QRectF(self.to_screen(box.left(), box.top()), self.to_screen(box.right(), box.bottom()))
                           .adjusted(-reach, -reach, reach, reach).toAlignedRect())
        return out

    def on_breath(self) -> None:
        """Only round the heads, which all move while one does something; and the questions' bubbles."""
        now = self.now()
        self.look_alive(now)
        if not self.can_move() or not self.breathing():
            self.wake(physics=False)
            return
        if self.quick(now) and not self.frames.isActive():
            self.wake(physics=False)
        self.beat += 1
        self.resting = sum(n.live and n.state == "idle" for n in self.space.alive())
        settling = self.stir(now) < 1.0
        for i, n in enumerate(self.space.alive()):
            if n.key == YOU or not (n.live or n.key in self.shutting):
                continue
            if n.state == "idle" and n.live and not settling and now - n.turned > 2 * poses.TURN and not poses.in_turn(
                    n.key, now, self.resting):
                continue  # another's turn to breathe
            if (settling or now - n.turned < 2 * poses.TURN
                    or (i + self.beat) % poses.beats(n.state, n.key, now, n.radius * self.cam.s) == 0):
                self.update(self.face_rect(n, now))
        for bubble in self.bubbles.values():
            self.update(bubble.reach().toAlignedRect())

    def showEvent(self, event) -> None:
        self.wake(physics=False)

    def hideEvent(self, event) -> None:
        self.raising.clear()
        self.frames.stop()
        self.breaths.stop()

    def resizeEvent(self, event) -> None:
        self.cache, self.by_hand = None, True
        if self.space.alive():
            if self.fitting:
                (was_w, was_h), (w, h) = self.laid_size, self.open_ground()
                if not self.canvas_mode and not self.moved and not 0.75 < (w / h) / (was_w / was_h) < 1.33:
                    self.space.homes.clear()  # the dock has another shape: laid out to fill it
                    self.arrange(force=True)
                self.aim_fit()
                self.changed()
            else:
                self.redraw()
                self.viewport_changed.emit()
        else:
            self.wake(physics=False)

    # --- the view --------------------------------------------------------------------------------------

    def view_height(self) -> float:
        return self.height() - FOOT

    def to_screen(self, x: float, y: float) -> QPointF:
        return QPointF((x - self.cam.x) * self.cam.s + self.width() / 2,
                       (y - self.cam.y) * self.cam.s + self.view_height() / 2)

    def to_world(self, point: QPointF) -> tuple[float, float]:
        return ((point.x() - self.width() / 2) / self.cam.s + self.cam.x,
                (point.y() - self.view_height() / 2) / self.cam.s + self.cam.y)

    def focus(self, team: str | None) -> None:
        """Ease onto a team (its dots fill the view, in to FOCUS_MOST; the rest dim), or back to them all (None)."""
        team = team or None
        if team == self.focused and self.fitting:
            return
        self.focused = team
        self.fitting = self.by_hand = True
        if self.space.alive():
            self.aim_fit()
        self.redraw()

    def focus_on(self) -> str | None:
        """The team in focus while it has a dot in the space; None else (nothing dims for a team not there)."""
        team = self.focused
        return team if team is not None and any(n.team == team for n in self.space.alive()) else None

    def spotlight_project(self, project: str | None) -> None:
        """Spotlight every node belonging to a project (from the PROJECTS rail) and ease camera onto it."""
        clean = (project or "").strip() or None
        if clean == self.spotlight and self.fitting:
            return
        self.spotlight = clean
        if clean is not None:
            self.focused = None
        self.fitting = self.by_hand = True
        if self.space.alive():
            self.aim_fit()
        self.redraw()

    def spotlight_on(self) -> str | None:
        """The spotlighted project while at least one alive node matches it."""
        proj = self.spotlight
        if not proj:
            return None
        fold = proj.casefold()
        return proj if any(n.project.casefold() == fold or n.team.casefold() == fold for n in self.space.alive()) else None

    def set_search_matches(self, matched: set[str] | None) -> None:
        """Spotlight sessions matching the active search filter (dim non-matches and ring matches; None clears)."""
        clean = None if matched is None else {str(s) for s in matched if s}
        if clean == self.search_matches:
            return
        self.search_matches = clean
        self.redraw()

    def _is_search_match(self, node: Node) -> bool:
        return self.search_matches is not None and bool(node.session) and node.session in self.search_matches

    def set_cluster_projects(self, on: bool) -> None:
        """Lone sessions of one project near each other, or each anywhere: those placed afresh (Ctrl+Z puts them
        back), the teams left where they are."""
        if self.space.cluster_projects == on:
            return
        self.space.cluster_projects = on
        if any(not n.team and n.key != YOU for n in self.space.alive()):
            self.moved_by_hand.emit("the lone sessions' move", self.homes_now(), {})
            self.space.lone_again()
            self.clear_ways()
            self.tell_homes()
            self.changed()

    def set_hud_margins(self, left: float = 0.0, right: float = 0.0) -> None:
        """Inform aim_fit() how many pixels on the left and right edges are occluded by side HUDs."""
        next_m = (max(0.0, float(left)), max(0.0, float(right)))
        if next_m != self.hud_margins:
            self.hud_margins = next_m
            sky = self.open_sky()
            for team in [team for team, label in self.labels.items() if label.left() < sky.left() or label.right() > sky.right()]:
                self.name_at.pop(team, None)  # under a panel now: it looks for another place
            if self.fitting and self.space.alive():
                self.redraw()

    def set_corner(self, box: QRectF) -> None:
        """Where the minimap stands now (empty: nowhere): the names it lies on look for another place, the others stay."""
        if box != self.corner:
            self.corner = QRectF(box)
            if self.fitting and self.space.alive():
                self.redraw()
            under = [team for team, label in self.labels.items() if label.intersects(box)]
            for team in under:
                self.name_at.pop(team, None)
            if under:
                self.redraw()

    def team_has_closed(self, team: str) -> bool:
        """Whether any alive node in `team` is currently closed or unstarted."""
        return bool(team) and any(n.team == team and not n.live for n in self.space.alive())

    def aim_fit(self) -> None:
        """The boxes in view, and room over them for the teams' names (pixels: the same at any zoom); with a
        team in focus or project spotlighted, its own boxes only, nearer."""
        if self.now() < self.gathered_till:  # they come into the view as it will be (gather)
            return
        focus = self.focus_on()
        spot = None if focus is not None else self.spotlight_on()
        if focus is not None:
            nodes = [n for n in self.space.alive() if n.team == focus]
        elif spot is not None:
            fold = spot.casefold()
            nodes = [n for n in self.space.alive() if n.project.casefold() == fold or n.team.casefold() == fold]
        else:
            nodes = self.space.alive()
        if self.arrivals.coming:  # where they will stand, not where they fly: the view goes straight there
            nodes = [replace(n, x=home[0], y=home[1]) if n.key in self.arrivals.coming and (home := self.space.place_of(n.key))
                     else n for n in nodes]
        above = TEAM_ABOVE + 6 if any(n.team for n in nodes) else 0.0
        # In full-bleed Canvas Mode, frame safely inside the open centre sky between floating side HUDs
        pad_left, pad_right = (self.hud_margins or (0.0, 0.0)) if self.canvas_mode else (0.0, 0.0)
        if self.canvas_mode and self.hud_margins is None and self.width() > 1040:  # not told yet: room for both
            pad_left = pad_right = 320.0
        usable_w = max(120.0, self.width() - pad_left - pad_right)
        usable_h = max(90.0, self.view_height() - above - (136.0 if self.canvas_mode and self.height() > 480 else 0.0))
        most = FOCUS_MOST if (focus is not None or spot is not None) else (1.55 if self.canvas_mode else FIT_MOST)
        room = QRectF(pad_left, self.view_height() - self.sky_below() - usable_h, usable_w, usable_h)
        views = [self.view_in(room, nodes, most)]
        rooms = self.rooms(room)
        if len(rooms) > 1 and self.on_map(nodes, views[0]):  # the minimap stands on one of them: over it, or beside it
            views += [self.view_in(room, nodes, most) for room in rooms[1:]]
            views = [max(views[1:], key=lambda view: view.s)]
        self.aim = views[0]
        self.tell_zoom()

    def view_in(self, room: QRectF, nodes: list[Node], most: float) -> Camera:
        """These heads and their words as large as they fit in this part of the screen."""
        s = most
        for _ in range(10):  # farther out the words keep their size, so their boxes are larger there: a few steps to it
            left, top, right, bottom = boxes_round(nodes, s)
            fits = max(0.2, min(s, room.width() / max(1.0, right - left), room.height() / max(1.0, bottom - top)))
            if fits > s - 0.002:
                break
            s = fits
        if s < NO_NAMES:  # no words there: as near as the heads alone let it be
            left, top, right, bottom = boxes_round(nodes, NO_NAMES)
            s = max(s, min(NO_NAMES, room.width() / max(1.0, right - left), room.height() / max(1.0, bottom - top)))
        return Camera((left + right) / 2 - (room.center().x() - self.width() / 2) / s,
                      (top + bottom) / 2 - (room.center().y() - self.view_height() / 2) / s, s)

    def on_map(self, nodes: list[Node], view: Camera) -> bool:
        """Whether the minimap would stand on one of them or on its words, seen so."""
        box = self.map_box()
        for n in nodes if not box.isEmpty() else ():
            left, top, right, bottom = boxes_round([n], view.s)
            at = QPointF((left - view.x) * view.s + self.width() / 2, (top - view.y) * view.s + self.view_height() / 2)
            if box.intersects(QRectF(at, QSizeF((right - left) * view.s, (bottom - top) * view.s))):
                return True
        return False

    def in_view(self, nodes: list[Node]) -> bool:
        """Whether these will stand where you look now."""
        sky = self.open_sky()
        return all(sky.contains(self.to_screen(*(self.space.place_of(n.key) or (n.x, n.y)))) for n in nodes)

    def tell_zoom(self) -> None:
        """The zoom the view is going to, to its label, when its percent changed."""
        percent = self.zoom_percent()
        if percent != self.zoom_told:
            self.zoom_told = percent
            self.zoom_changed.emit(percent)

    def neighbours(self, key: str) -> set[str]:
        out = {key}
        for link in self.space.links.values():
            if key in (link.a, link.b) and link.kind != "kin":
                out.update((link.a, link.b))
        return out

    def lit(self) -> set[str] | None:
        """Those who stay bright, whom the pointer and the lines it brought are about; None: it is on nobody."""
        threads, links = self.brought_lines()
        if self.hovered is None and not threads and not links:
            return None
        out = self.neighbours(self.hovered) if self.hovered is not None else set()
        out.update(key for k in links for key in k)
        sides = {name for k in threads for name in k}
        source = self.source()
        if source.startswith("team:") and self.in_crowd(source):
            sides.add(source[5:])
        out.update(n.key for n in self.space.alive() if (n.team or n.key) in sides)
        return out

    def shade_aim(self, node: Node, lit: set[str] | None | EllipsisType = ...) -> float:
        """How bright a head is to be. lit: lit(), where many are asked for."""
        if (lit := self.lit() if lit is ... else lit) is not None:
            return 1.0 if node.key in lit else FADED if self.hovered is not None else DIMMED
        if self.search_matches is not None:
            if self._is_search_match(node):
                return 1.0
            if node.key == YOU and any(self._is_search_match(n) for n in self.ties_of(node.key)):
                return 1.0
            return 0.20
        focus = self.focus_on()
        if focus is not None:
            if node.team == focus:
                return 1.0
            return 1.0 if node.key == YOU and any(n.team == focus for n in self.ties_of(node.key)) else DIMMED
        spot = self.spotlight_on()
        if spot is not None:
            fold = spot.casefold()
            if node.project.casefold() == fold or node.team.casefold() == fold:
                return 1.0
            return 1.0 if node.key == YOU and any(
                n.project.casefold() == fold or n.team.casefold() == fold for n in self.ties_of(node.key)
            ) else DIMMED
        return 1.0

    def ties_of(self, key: str) -> list[Node]:
        """The dots tied to this one (kin left out)."""
        nodes = self.space.nodes
        return [nodes[other] for link in self.space.links.values() if key in (link.a, link.b) and link.kind != "kin"
                for other in (link.a, link.b) if other != key and other in nodes]

    def node_at(self, point: QPointF) -> str | None:
        best, near = None, math.inf
        for n in self.space.alive():
            spot = self.to_screen(n.x, n.y)
            d = math.hypot(spot.x() - point.x(), spot.y() - point.y())
            if d <= max(9.0, (n.radius + 5) * self.cam.s) and d < near:
                best, near = n.key, d
        if best is None and self.notes and (box := self.scenes.yours()) is not None and box.contains(point.toPoint()):
            return YOU  # what waits for you stands beside it
        return best

    def notes_words(self) -> str:
        """What a hand on your ring is told."""
        many, need = len(self.notes), sum(note.needs for note in self.notes)
        said = "1 note for you" if many == 1 else f"{many} notes for you"
        if need:
            said += f", {need} {'needs' if need == 1 else 'need'} something"
        return f"{said}\nClick to read {'it' if many == 1 else 'them'}"

    def team_at(self, point: QPointF) -> str | None:
        return next((team for team, rect in self.labels.items() if rect.contains(point)), None)

    # --- drawing ---------------------------------------------------------------------------------------

    def grow(self, n: Node, now: float) -> float:
        if n.gone is not None:
            return 1 - ease(clamp((now - n.gone) / VANISH))
        return ease_out(clamp((now - n.born) / APPEAR)) if n.born > -math.inf else 1.0

    def world(self, p: QPainter) -> None:
        p.resetTransform()
        p.translate(self.width() / 2, self.view_height() / 2)
        p.scale(self.cam.s, self.cam.s)
        p.translate(-self.cam.x, -self.cam.y)

    def spot_of(self, runs: tuple, at: QPointF, centre: bool = True) -> tuple[QPixmap, QRectF]:
        """A sprite of words and where it goes with its top at `at` (its middle there, or its left), in screen
        pixels; kept inside the widget across (a team at the edge keeps its name)."""
        ratio = self.devicePixelRatioF()
        picture = sprite(runs, ratio)
        wide, tall = picture.width() / ratio, picture.height() / ratio
        left = at.x() - (wide / 2 if centre else HALO + 1)
        return picture, QRectF(max(0.0, min(left, self.width() - wide)), at.y() - HALO, wide, tall)

    def put(self, p: QPainter, runs: tuple, at: QPointF, opacity: float, centre: bool = True) -> QRectF:
        """A sprite of words drawn (spot_of), seen as much as opacity says; where it went."""
        picture, spot = self.spot_of(runs, at, centre)
        if opacity > 0.01:
            p.setOpacity(clamp(opacity))
            p.drawPixmap(spot.topLeft(), picture)
            p.setOpacity(1.0)
        return spot

    def on_a_name(self, team: str, box: QRectF) -> bool:
        """Whether a team's name there is on another's, or runs into it."""
        box = box.adjusted(HALO, HALO, -HALO, -HALO)
        return any(name != team and other.adjusted(HALO, HALO, -HALO, -HALO).intersects(box) for name, other in self.labels.items())

    def name_over(self, team: str, alive: list[Node], half: float = TITLE_HALF) -> QPointF:
        """Where a team's name goes, its top's middle: over its heads, where it covers no head, no words and no other
        name, as near its middle as that leaves; under them where there is no such place. Chosen for where everyone
        stands and is seen from: again after a zoom only when it covers something there or is under them. half: half as wide as it is."""
        s = max(0.2, self.cam.s)
        settled = abs(self.aim.s / self.cam.s - 1.0) < 0.01 if self.cam.s else True

        def spot(of: list[tuple[float, float, Node]], share: float, below: bool, s: float) -> tuple[float, float]:
            """Its top's middle in the world, its team's heads being there."""
            left, right = min(x for x, _, _ in of), max(x for x, _, _ in of)
            x = left + (right - left) * share
            if below:
                near = [(y, n) for ox, y, n in of if abs(ox - x) < half / s + n.room / min(1.0, s)] or [(y, n) for _, y, n in of]
                return x, max(y + n.radius_at(s) + n.under / min(1.0, s) * (s > NO_NAMES) for y, n in near) + 6 / s
            near = [y - n.over_at(s) for ox, y, n in of if abs(ox - x) < half / s + n.room] or [y - n.over_at(s) for _, y, n in of]
            return x, min(near) - TEAM_ABOVE / s

        def covers(x: float, y: float, there: list[tuple[float, float, Node]], s: float) -> float:
            """How much is under the name there: a head weighs more than words. One cut by the view's edge counts too."""
            on_x, on_y = self.width() / 2 + (x - self.aim.x) * s, self.view_height() / 2 + (y - self.aim.y) * s
            total, down = 0.0 if 0 <= on_y < self.view_height() - 18 else 40.0, y + 18 / s  # out of sight, or under the foot
            x += (max(half, min(on_x, self.width() - half)) - on_x) / s if 0 < on_x < self.width() else 0.0  # as spot_of keeps it in
            if self.corner.intersects(QRectF(on_x - half, on_y - 2, 2 * half, 22)):
                total += 24.0  # unread there
            if self.canvas_mode:  # and under a panel beside the sky
                sky = self.open_sky()
                total += 24.0 * min(1.0, max(0.0, sky.left() - (on_x - half), on_x + half - sky.right()) / half)
            for ox, oy, n in there:
                r = n.radius_at(s)
                if abs(ox - x) < half / s + r + 4 / s and oy - r - 6 / s < down and y < oy + r + 3 / s:
                    total += 16.0
                elif s > NO_NAMES and abs(ox - x) < half / s + (n.half + 2) / min(1.0, s) and oy < down and y < oy + r + n.under / min(1.0, s):
                    total += 8.0
            return total + sum(12.0 for name, box in self.labels.items() if name != team
                               and abs(on_x - box.center().x()) < half + box.width() / 2 and abs(on_y - box.top()) < 20)

        kept = self.name_at.get(team)
        if kept is None or (settled and abs(kept[2] / s - 1.0) > 0.02):
            seen = max(0.2, self.aim.s) if kept is None else s
            every = [(*(self.space.place_of(n.key) or (n.x, n.y)), n) for n in self.space.alive()]
            own = [one for one in every if one[2].team == team]
            if kept is not None and not kept[1] and not covers(*spot(own, kept[0], kept[1], seen), every, seen):
                self.name_at[team] = kept[0], kept[1], seen
            else:
                middle, highest = sum(x for x, _, _ in own) / len(own), min(y - n.over_at(seen) for _, y, n in own) - TEAM_ABOVE / seen
                wide = max(1.0, max(x for x, _, _ in own) - min(x for x, _, _ in own))
                aside = 0.8 * half / seen / wide  # so far past its outer heads too
                best, least = (0.5, False), math.inf
                for share in (*(i / 8 for i in range(9)), -aside, -aside / 2, 1 + aside / 2, 1 + aside):
                    for below in (False, True):
                        x, y = spot(own, share, below, seen)
                        cost = abs(x - middle) * seen / 60 + covers(x, y, every, seen)
                        cost += 7.0 if below else abs(y - highest) * seen / 45
                        if cost < least - 1e-6:
                            best, least = (share, below), cost
                self.name_at[team] = *best, seen
        share, below, _ = self.name_at[team]
        return self.to_screen(*spot([(n.x, n.y, n) for n in alive], share, below, s))

    def held_team(self) -> str:
        """The team a drag is about: the one dragged whole, or the one a lone session is held over ('': none). Its
        links and its name are brighter meanwhile; nothing is drawn round it."""
        if self.carrying is not None:
            return self.carrying
        target = self.space.nodes.get(self.drop_target) if self.dragging and self.drop_target else None
        return target.team if target is not None else ""

    def name_widths(self, team: str, alive: list[Node]) -> tuple[float, float]:
        """How wide a team's name is with the words after it, seen from near by and from far out."""
        ratio = self.devicePixelRatioF()
        near, far = (sprite(self.team_runs(team, alive, s), ratio).width() / ratio for s in (LABEL_FROM, LABEL_FROM / 2))
        return near, far

    def team_runs(self, team: str, alive: list[Node], s: float | None = None) -> tuple:
        tint, s, size = self.tint(team), self.cam.s if s is None else s, TEAM_PX
        counts = {state: sum(1 for n in alive if n.state == state) for state, _, _ in TEAM_WORDS}
        runs = [(team, size, True, False, tint)]
        if s < LABEL_FROM:  # far out: only who asks you ('1 ?') and who needs you, as the cards say it ('2 !'), in red
            if counts["asks"]:
                runs.append((f" {counts['asks']} ?", size, True, False, ASK))
            if counts["needs"]:
                runs.append((f" {counts['needs']} !", size, True, False, look.RED))
            return tuple(runs)
        said = [f"{counts[state]} {one if counts[state] == 1 else more}" for state, one, more in TEAM_WORDS
                if counts[state]][:2]
        if counts["needs"] and all(n.activity == NEEDS_OK for n in alive if n.state == "needs"):
            said = [words.replace("you", "your OK") if "need" in words else words for words in said]
        if said:
            runs.append((" · " + " · ".join(said), size - 1, False, False, tone(tint, look.GROUND, 0.2)))
        return tuple(runs)

    def set_canvas_mode(self, on: bool) -> None:
        if self.canvas_mode != on:
            self.canvas_mode = on
            self.space.canvas_mode = on
            self.space.homes = self.canvas_homes if on else self.classic_homes
            self.shaped.clear()
            if self.space.alive():
                self.arrange(force=True)
                self.settle()
            self.redraw()

    def _draw_canvas_grid(self, p: QPainter) -> None:
        """Camera-tracked architectural dot-matrix grid via opaque 6x6 cached QPixmap super-tiling."""
        w = self.width()
        s = max(0.15, self.cam.s)
        step_world = 42.0
        while step_world * s < 22.0:
            step_world *= 2.0
        while step_world * s > 72.0:
            step_world *= 0.5
        step_int = max(8, round(step_world * s))
        dev = p.device()
        dpr = dev.devicePixelRatioF() if dev is not None else self.devicePixelRatioF()
        dpr_q = max(4, round(dpr * 4))
        tile = _grid_tile(step_int, dpr_q)
        half = step_int / 2.0
        ox = (w / 2.0 - self.cam.x * s) % step_int
        oy = (self.view_height() / 2.0 - self.cam.y * s) % step_int
        px = (half - ox) % step_int
        py = (half - oy) % step_int
        prev_mode = p.compositionMode()
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.drawTiledPixmap(QRectF(self.rect()), tile, QPointF(px, py))
        p.setCompositionMode(prev_mode)

    def draw_under(self, p: QPainter, now: float) -> None:
        """The ground, the links (lit a moment in calm), each team's name: nothing is drawn round a team."""
        if self.canvas_mode:
            self._draw_canvas_grid(p)
        else:
            p.fillRect(self.rect(), QColor(look.GROUND))
        nodes = self.space.nodes
        self.labels = {}
        if not self.space.alive():
            win = self.window()
            loading_overlay = getattr(win, "loading", None) if win is not None else None
            if loading_overlay is not None and loading_overlay.isVisible():
                return
            p.setFont(ui_px(12))
            p.setPen(QColor(look.MUTED))
            words = (READING if not self.read else NO_TEAMS if not self.teams_known
                     else "No member open now: the teams rest.")
            p.drawText(QRectF(8, 0, self.width() - 16, self.view_height()),
                       Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, words)
            return
        self.world(p)
        held = self.held_team()
        self.threads = {}
        threads, shown = self.lines()
        source = self.source()
        crowd = bool(source) and self.in_crowd(source)
        web, clock = crowd and source not in nodes, self.clock()
        rows = []  # drawn after the names, which they leave free
        for k, link in self.space.links.items():
            a, b = nodes.get(link.a), nodes.get(link.b)
            if a is None or b is None or link.kind == "kin" or (link.kind in SAID and k not in shown):
                continue
            grown = min(self.grow(a, now), self.grow(b, now))
            if self.full:  # growing with the rest of a moving picture; in a still one it is there at once
                grown *= ease_out(clamp((now - link.born) / APPEAR))
            shade = min(a.shade, b.shade)
            on = (self.hovered is not None and self.hovered in (link.a, link.b)) or (bool(held) and held == a.team == b.team)
            told = (link.a, link.b) in self.talk_lit or (link.a, link.b) in self.talk_open
            on = on or told or link.kind in SAID
            colour = self.colour_of(a if a.key != YOU else b)
            both_closed = a.key != YOU and b.key != YOU and not a.live and not b.live
            seen = min(1.0, self.space.tuning.thickness) * (0.55 if both_closed and not on else 1.0)
            alpha = 255 * grown * (1.0 if on else shade * link.fresh) * seen
            if alpha < 2 and link.kind != "rel":
                continue
            faint = web and link.kind == "bus" and not told
            anothers = crowd and not web and link.kind == "lead" and source not in (link.a, link.b)
            if faint or anothers:
                alpha *= WEB_SEEN
            elif crowd and not told and source in (link.a, link.b) and link.kind != "you":
                alpha *= fresh_of(link.at, clock)
            path = self._link_path(link, a, b)
            width = 1.1 if faint else self.width_of(link) + (0.7 if told else 0.0)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if link.kind == "rel":  # tied by hand: grey dashes
                colour = "#c8d0de" if on else "#768094"
                alpha = 230 * grown * (1.0 if on else shade)
                pen = QPen(tinted(colour, alpha), 1.25 + weight_of(link.count) * 0.5 + (0.45 if on else 0.0))
                pen.setStyle(Qt.PenStyle.DashLine)
                p.setPen(pen)
                p.drawPath(path)
            elif link.kind == "lead":
                # Member <-> Lead: a crisp solid straight spoke
                base = mixed(colour, look.GROUND, 0.36)
                width += 0.65 if on else 0.0
                p.setPen(QPen(tinted((QColor(colour) if on else base).name(), alpha), width,
                              Qt.PenStyle.DashLine if both_closed else Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawPath(path)
            elif link.kind == "bus":
                # Member <-> Member: a soft dashed line
                pen = QPen(tinted(colour, alpha), width + 0.45)
                pen.setDashPattern([4.5, 4.5])
                p.setPen(pen)
                p.drawPath(path)
            elif link.kind == "cross":  # who talks to whom across: lighter where it goes along their teams' line
                apart = self.pair_of(a, b) not in threads
                rows.append((path, self.colour_of(a), self.colour_of(b), alpha * (1.0 if apart else 0.8), link.count, apart))
                continue
            else:
                pen = QPen(QColor(colour) if on else QColor("#4a4a56"), width + (0.6 if on else 0))
                pen.setColor(tinted(pen.color().name(), 255 * grown * (shade if not on else 1) * seen * max(0.7, link.fresh)))
                if link.kind == "you":
                    pen.setStyle(Qt.PenStyle.DotLine)
                elif both_closed:
                    pen.setStyle(Qt.PenStyle.DashLine)
                p.setPen(pen)
                p.drawPath(path)
            if link.last in (link.a, link.b) and not both_closed and grown > 0.25 and not faint:
                self._draw_ticks(p, path, link.last == link.a, tone(colour, "#ffffff", 0.38 if on else 0.22),
                                 alpha, max(1.1, width * 0.7), 4.2 if on else 3.4)
        p.resetTransform()
        for team in self.teams():  # its name over it, how it stands after
            alive = [n for n in nodes.values() if n.team == team and n.gone is None]
            shade = max(n.shade for n in alive)
            runs = self.team_runs(team, alive)
            half = max(40.0, self.spot_of(runs, QPointF())[0].deviceIndependentSize().width() / 2 - HALO)
            at = self.name_over(team, alive, half)
            if self.cam.s >= LABEL_FROM and self.on_a_name(team, self.spot_of(runs, at)[1]):  # as from farther out, then
                runs = self.team_runs(team, alive, LABEL_FROM / 2)
                at = self.name_over(team, alive, max(40.0, self.spot_of(runs, QPointF())[0].deviceIndependentSize().width() / 2 - HALO))
            self.labels[team] = self.put(p, runs, at,
                                         (1.0 if team == held else 0.85) * shade * self.gathered(now)
                                         * min(self.arrivals.words(n.key, now) for n in alive))
        for k in sorted(threads):
            self._draw_thread(p, k, now)
        for row in rows:
            self._draw_row(p, *row)

    @staticmethod
    def pair_of(a: Node, b: Node) -> tuple[str, str]:
        """The two sides of a talk across: their teams, a lone session by its key."""
        return pair(a.team or a.key, b.team or b.key)

    def side(self, name: str) -> list[Node]:
        return [n for n in self.space.alive() if (n.team or n.key) == name]

    # --- the lines the pointer brings

    def source(self) -> str:
        """Whose lines the pointer brought: a dot's key, 'team:name', or ''."""
        return self.brought or self.hovered or ""

    def in_crowd(self, source: str) -> bool:
        """Whether that team, or that one's, has too many links among its own to show and number them all."""
        nodes = self.space.nodes
        node = nodes.get(source)
        team = source[5:] if source.startswith("team:") else node.team if node is not None else ""
        if not team:
            return False
        return sum(link.kind != "kin" and (a := nodes.get(link.a)) is not None and a.team == team
                   and (b := nodes.get(link.b)) is not None and b.team == team for link in self.space.links.values()) > CROWD_FROM

    def told_words(self) -> dict[str, str]:
        """In a crowd, what stands under each face the pointed one talks with: how many messages, and how long ago the
        last."""
        source = self.source()
        if source not in self.space.nodes or not self.in_crowd(source):
            return {}
        clock = self.clock()
        return {link.b if link.a == source else link.a: words for link in self.space.links.values()
                if source in (link.a, link.b) and link.kind != "kin" and (words := talk_words(link.count, link.at, clock))}

    def brought_lines(self) -> tuple[set[tuple[str, str]], set[tuple[str, str]]]:
        """What the one the pointer brought the lines of has said to others: the pairs of teams that are one line each, and
        the links by themselves."""
        source, nodes = self.source(), self.space.nodes
        node = nodes.get(source)
        team = source[5:] if source.startswith("team:") else node.team if node is not None and node.lead else ""
        if team and node is not None and self.in_crowd(source):  # a lead's own, not all of its team's
            team = ""
        threads, links = set(), set()
        for k, link in self.space.links.items() if team or node is not None else ():
            if link.kind not in SAID or (a := nodes.get(link.a)) is None or (b := nodes.get(link.b)) is None:
                continue
            if team and link.kind == "cross" and team in (a.team, b.team):
                threads.add(self.pair_of(a, b))
            elif source in k or (team and a.team == b.team == team):
                links.add(k)
        return threads, links

    def lines(self) -> tuple[set[tuple[str, str]], set[tuple[str, str]]]:
        """All of them that are drawn: those, who talks to whom along the one the pointer is on, and the talk that is told
        beside it or read in the Preview."""
        threads, links = self.brought_lines()
        links |= {k for k in (*self.talk_lit, *self.talk_open) if k in self.space.links}
        if self.thread_over in threads:
            links |= {(link.a, link.b) for link in self.along(self.thread_over)}
        return threads, links

    def along(self, k: tuple[str, str]) -> list[Link]:
        """The links between two teams."""
        nodes = self.space.nodes
        return [link for link in self.space.links.values() if link.kind == "cross" and link.a in nodes and link.b in nodes
                and self.pair_of(nodes[link.a], nodes[link.b]) == k]

    def follow(self, source: str | None, point: QPointF) -> None:
        """The pointer is over source (a dot's key, 'team:name'), or over nobody: its lines are brought, those there held
        while it is on its way to one, or let go."""
        if source is not None:
            self.letting.stop()
            if source == self.brought:
                self.passing.stop()
            elif self.brought is None or not any(self.brought_lines()):
                self.bring_lines(source)
            elif source != self.stands_on or not self.passing.isActive():
                self.stands_on = source
                self.passing.start()
            return
        self.passing.stop()
        if self.brought is None:
            return
        off = self.off_lines(point)
        if off <= THREAD_HAS:
            self.nearest = off
            self.letting.stop()
        elif off < self.nearest + DETOUR or not self.letting.isActive():
            self.nearest = min(self.nearest, off)
            self.letting.start()

    def bring_lines(self, source: str | None) -> None:
        was = self.brought_lines()
        self.passing.stop()
        self.letting.stop()
        self.brought, self.nearest = source, math.inf
        if self.brought_lines() != was:
            self.redraw()

    def stays_there(self) -> None:
        self.bring_lines(self.stands_on)

    def lines_go(self) -> None:
        if self.thread_over is not None:
            self.thread_over = None
            self.redraw()
        self.bring_lines(None)

    def off_lines(self, point: QPointF) -> float:
        """How far the pointer is from the nearest line it brought, in pixels."""
        nodes, at = self.space.nodes, QPointF(*self.to_world(point))
        threads, links = self.brought_lines()
        ways = [self.thread_between(k).path() for k in threads]
        ways += [self._link_path(link, nodes[link.a], nodes[link.b]) for link in map(self.space.links.get, links)]
        return min((near_path(at, [way.pointAtPercent(i / 24) for i in range(25)]) for way in ways), default=math.inf) * self.cam.s

    def thread_between(self, k: tuple[str, str]) -> Thread:
        link = self.along(k)[0]
        return self.thread_of(self.space.nodes[link.a], self.space.nodes[link.b])

    def thread_of(self, a: Node, b: Node) -> Thread:
        """The line between two teams (or a lone session and one): from edge to edge, on the way between their
        middles, round whoever else stands there."""
        k = self.pair_of(a, b)
        if k in self.threads:
            return self.threads[k]
        sides = [self.side(name) or [n] for name, n in zip(k, (a, b) if (a.team or a.key) == k[0] else (b, a), strict=True)]
        (ax, ay), (bx, by) = middles = [(sum(n.x for n in ns) / len(ns), sum(n.y for n in ns) / len(ns)) for ns in sides]
        far = max(1.0, math.hypot(bx - ax, by - ay))
        ux, uy = (bx - ax) / far, (by - ay) / far
        reach = []
        for ns, (mx, my), way in zip(sides, middles, (1, -1), strict=True):
            out = 0.0
            for n in ns:  # those the line would run past before it is out of the team
                rx, ry = n.x - mx, n.y - my
                if abs(rx * uy - ry * ux) > n.room + 26:
                    continue
                down = n.full + 40.0 if way * uy > 0 else n.full + 24.0
                out = max(out, way * (rx * ux + ry * uy) + abs(ux) * (n.room + 8.0) + abs(uy) * down + 6.0)
            reach.append(out)
        if sum(reach) > (most := max(10.0, far - 44.0)):
            reach = [r * most / sum(reach) for r in reach]
        ends = ((ax + ux * reach[0], ay + uy * reach[0]), (bx - ux * reach[1], by - uy * reach[1]))
        thread = self.threads[k] = Thread(*k, ends, self.bow_at(k, *ends, {n.key for ns in sides for n in ns}))
        return thread

    def _draw_thread(self, p: QPainter, k: tuple[str, str], now: float) -> None:
        """One line for all that two teams say to each other, from the one's colour to the other's."""
        links, nodes = self.along(k), self.space.nodes
        ends = [(nodes[link.a], nodes[link.b]) for link in links]
        grown = max(min(self.grow(a, now), self.grow(b, now)) for a, b in ends)
        one, two = (self.colour_of(next(n for pair_ in ends for n in pair_ if (n.team or n.key) == name)) for name in k)
        self._draw_row(p, self.thread_between(k).path(), one, two, 255 * grown * min(1.0, self.space.tuning.thickness),
                       sum(link.count for link in links))

    def _draw_row(self, p: QPainter, path: QPainterPath, one: str, two: str, alpha: float, count: int, whole: bool = True) -> None:
        """A line of small squares, whole pixels of the screen, each a little lighter or darker: larger where much was
        said, smaller where it is not whole. None on a team's name."""
        names = [box.adjusted(-3.0, -3.0, 3.0, 3.0) for box in self.labels.values()]
        ratio, dice = p.device().devicePixelRatioF(), random.Random(7)
        side = max(1, round((SQUARE + (count >= HEAVY) if whole else SQUARE - 1.0) * ratio))
        step = side / ratio + GAP_BETWEEN
        ways = path.toSubpathPolygons(QTransform(self.cam.s, 0, 0, self.cam.s, self.width() / 2 - self.cam.x * self.cam.s,
                                                 self.view_height() / 2 - self.cam.y * self.cam.s))
        spots, left = [], 0.0
        for a, b in (two_ for way in ways for two_ in pairwise(way)):
            long = math.hypot(b.x() - a.x(), b.y() - a.y())
            while left < long:
                spots.append((a.x() + (b.x() - a.x()) * left / long, a.y() + (b.y() - a.y()) * left / long))
                left += step
            left -= long
        p.save()
        p.resetTransform()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for i, (x, y) in enumerate(spots):
            lot = dice.random()
            if any(box.contains(x, y) for box in names):
                continue
            colour = tone(tone(one, two, round(clamp((i / max(1, len(spots) - 1) - 0.15) / 0.7), 2)),
                          "#ffffff" if lot > 0.5 else look.GROUND, round(0.22 * (lot - 0.5) if lot > 0.5 else 0.3 * lot, 2))
            p.fillRect(QRectF((round(x * ratio) - side // 2) / ratio, (round(y * ratio) - side // 2) / ratio, side / ratio, side / ratio),
                       tinted(colour, alpha))
        p.restore()

    def thread_at(self, point: QPointF) -> tuple[str, str] | None:
        """The line between two teams the pointer is on, of those that are there."""
        best, near, at = None, THREAD_HAS, QPointF(*self.to_world(point))
        for k in self.brought_lines()[0]:
            path = self.thread_between(k).path()
            if (off := near_path(at, [path.pointAtPercent(i / 24) for i in range(25)]) * self.cam.s) < near:
                best, near = k, off
        return best

    def _draw_ticks(self, p: QPainter, path: QPainterPath, onward: bool, colour: str, alpha: float, width: float,
                    arm: float) -> None:
        """The way the last message went: two small arrows on the link, one on a short one."""
        p.setPen(QPen(tinted(colour, alpha), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        start, end = path.elementAt(0), path.currentPosition()
        dx, dy = end.x() - start.x, end.y() - start.y
        straight, dist = path.elementCount() == 2, max(0.1, math.hypot(dx, dy))
        way = 1.0 if onward else -1.0
        for at in (0.46, 0.60) if dist >= 60.0 else (0.54,):
            at = at if onward else 1.0 - at
            if straight:
                x, y, ux, uy = start.x + dx * at, start.y + dy * at, way * dx / dist, way * dy / dist
            else:
                tip, turn = path.pointAtPercent(at), math.radians(-path.angleAtPercent(at))
                x, y, ux, uy = tip.x(), tip.y(), way * math.cos(turn), way * math.sin(turn)
            bx, by, side = x - ux * arm, y - uy * arm, arm * 0.8
            p.drawPolyline(QPolygonF([QPointF(bx - uy * side, by + ux * side), QPointF(x, y),
                                      QPointF(bx + uy * side, by - ux * side)]))

    def _link_path(self, link: Link, a: Node, b: Node) -> QPainterPath:
        """A link's way: one tied by hand is straight; one between teams goes along their thread; any other is
        straight too, or bows round the heads and words in its way."""
        path = QPainterPath(QPointF(a.x, a.y))
        dx, dy = b.x - a.x, b.y - a.y
        dist = math.hypot(dx, dy)
        if link.kind == "cross":
            thread = self.thread_of(a, b)
            start, end = thread.ends if (a.team or a.key) == thread.one else thread.ends[::-1]
            turn = thread.turn()
            self._reach(path, a, start, turn)
            path.quadTo(QPointF(*turn), QPointF(*end))
            self._reach(path, b, end, turn, out=True)
            return path
        bow = self.bow_at((link.a, link.b), (a.x, a.y), (b.x, b.y), {a.key, b.key}) if link.kind != "rel" and dist > 4.0 else 0.0
        if abs(bow) * dist > 0.5:
            path.quadTo(QPointF((a.x + b.x) / 2 - dy * bow, (a.y + b.y) / 2 + dx * bow), QPointF(b.x, b.y))
        else:
            path.lineTo(QPointF(b.x, b.y))
        return path

    def _reach(self, path: QPainterPath, n: Node, gate: tuple[float, float], turn: tuple[float, float], out: bool = False) -> None:
        """From a head to its team's end of the thread (out: from there to the head), without a corner there, and
        round the heads and words of its team."""
        dx, dy = n.x - gate[0], n.y - gate[1]
        k = 0.35 * math.hypot(dx, dy) / max(1.0, math.hypot(turn[0] - gate[0], turn[1] - gate[1]))
        by = gate[0] - (turn[0] - gate[0]) * k, gate[1] - (turn[1] - gate[1]) * k
        bow = self.bow_at((n.key, "gate"), gate, (n.x, n.y), {n.key}, by)
        path.quadTo(QPointF(by[0] - dy * bow, by[1] + dx * bow), QPointF(n.x, n.y) if out else QPointF(*gate))

    # --- the ways round what is there

    def clear_ways(self) -> None:
        """Someone stands elsewhere now: the links' ways and the names' places chosen anew."""
        self.bows.clear()
        self.unsure = None
        self.boxes.clear()
        self.name_at.clear()
        self.threads.clear()

    def ease_bows(self, share: float) -> None:
        for k, bow in self.bows.items():
            was = self.bowed.get(k, bow)
            self.bowed[k] = bow if share >= 1.0 or abs(bow - was) < 0.004 else was + (bow - was) * share
        if self.bowed.keys() - self.bows.keys():
            self.bowed = {k: bow for k, bow in self.bowed.items() if k in self.bows or k in self.space.links}

    def bow_at(self, k: tuple[str, str], a: tuple[float, float], b: tuple[float, float], but: set[str],
               turn: tuple[float, float] | None = None) -> float:
        """How far a line bows now: chosen once for where everyone stands (a drag passing by does not make it jump),
        and gone over to while the space moves."""
        if k not in self.bows or k in (self.unsure or ()):
            if self.unsure:
                self.unsure.discard(k)
            if turn is None:  # from where the two will stand, as those in the way are taken (boxes): not from on their way
                a, b = (self.space.place_of(key) or now for key, now in zip(k, (a, b), strict=True))
            self.bows[k] = self.best_bow(a, b, but, turn)
        return self.bowed.setdefault(k, self.bows[k])

    def best_bow(self, a: tuple[float, float], b: tuple[float, float], but: set[str],
                 turn: tuple[float, float] | None = None) -> float:
        """The straightest way with the least on it: other heads, their words, the teams' names. but: those it is
        about; turn: what a line bends to that is not straight to begin with."""
        if not self.boxes:
            self.boxes = {n.key: (self.space.place_of(n.key) or (n.x, n.y), n.dot()) for n in self.space.alive()}
        (ax, ay), (bx, by) = a, b
        dx, dy = bx - ax, by - ay
        reach = math.hypot(dx, dy) * 0.9 + 90
        mx, my = (ax + bx) / 2, (ay + by) / 2
        near = [(spot, dot) for key, (spot, dot) in self.boxes.items() if key not in but
                and math.hypot(spot[0] - mx, spot[1] - my) < reach]
        best, least = 0.0, math.inf
        for bow in BOWS:
            cost = 9.0 * abs(bow)
            if bow == 0.0 and turn is None:
                cost += sum(10.0 for spot, dot in near if through(ax, ay, bx, by, spot, dot))
            else:
                cx, cy = (turn or (mx, my))[0] - dy * bow, (turn or (mx, my))[1] + dx * bow
                way = [((1 - t) ** 2 * ax + 2 * t * (1 - t) * cx + t * t * bx, (1 - t) ** 2 * ay + 2 * t * (1 - t) * cy + t * t * by)
                       for t in (i / 10 for i in range(11))]
                on = [sum(through(*one, *two, spot, dot) for one, two in pairwise(way)) for spot, dot in near]
                cost += sum(10.0 for n in on if n)
                if turn is not None:  # it may begin close by one's words: then away from them at once
                    cost += 3.0 * sum(on)
            if cost < least - 1e-6:
                best, least = bow, cost
            if cost <= 9.0 * abs(bow):
                break  # clear: any other bows more
        return best

    def width_of(self, link: Link) -> float:
        """A link's width: its kind's own, more in steps by how much was said along it."""
        return ({"lead": 1.5, "cross": 1.2}.get(link.kind, 1.0) + weight_of(link.count)) * self.space.tuning.thickness

    def draw_auras(self, p: QPainter, now: float, clip_world: QRectF | None = None) -> None:
        """A link a message just went along, lit and fading, and the messages' rings (what moves of a head itself:
        draw_alive)."""
        self.world(p)
        nodes = self.space.nodes
        lively = self.lively()
        for link in self.space.links.values():  # a link a message just went along: glowing, fading
            since = now - link.lit_at
            if not (lively and 0 <= since < GLOW_SECONDS):
                continue
            a, b = nodes.get(link.a), nodes.get(link.b)
            if a is None or b is None:
                continue
            if clip_world is not None:
                lbox = self._link_path(link, a, b).boundingRect().adjusted(-8, -8, 8, 8)
                if not clip_world.intersects(lbox):
                    continue
            fade = 1.0 - ease_out(since / GLOW_SECONDS)
            w = self.width_of(link)
            path = self._link_path(link, a, b)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(tinted(link.lit, 235 * fade), w + 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawPath(path)
        self.draw_rings(p, now, clip_world)

    def draw_over(self, p: QPainter, now: float) -> None:
        """The heads (faces) as they stand, you, and what is marked at them (their words: draw_tops): nothing here
        moves while the space is still. While it is awake the heads are draw_alive's, and only what stands round them is
        here."""
        self.world(p)
        self.draw_mail(p)
        lit = self.neighbours(self.hovered) if self.hovered else set()
        order = sorted(self.space.nodes.values(), key=lambda n: (n.key in lit, n.live, n.lead))
        for n in order:
            if n.key in self.sprung or n.key in self.shutting:  # all of it is draw_alive's
                continue
            if self.hides(n):  # in squares
                continue
            if self.awake and n.live and n.key != YOU and n.gone is None:
                self.draw_round(p, n, now)
            else:
                self.draw_dot(p, n, now, lit)
        # A lone session held over another: a line to it and a thin ring round it, only while it is held there
        if self.dragging and self.drop_target:
            src = self.space.nodes.get(self.dragging)
            tgt = self.space.nodes.get(self.drop_target)
            if src is not None and tgt is not None:
                mcol = look.GREEN if tgt.team else "#d97757"
                p.setPen(QPen(tinted(mcol, 210), 1.4))
                p.drawLine(QPointF(src.x, src.y), QPointF(tgt.x, tgt.y))
                tr = tgt.radius + 8.0
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(tgt.x, tgt.y), tr, tr)

    def hides(self, n: Node) -> bool:
        """Whether its head is drawn by what brings it here, in squares."""
        return self.raising.hides(n) or self.gathering is not None and self.gathering.hides(n)

    def dot_at(self, n: Node, now: float) -> tuple[QPointF, float, float]:
        """Where a dot is, its radius and how much of it shows (0 to 255), in the world's coordinates."""
        if self.arrivals.flying(n.key, now):
            return QPointF(n.x, n.y), self.arrivals.coming[n.key].size(now, n.radius * self.cam.s) / self.cam.s, 255.0
        g = self.grow(n, now)
        return QPointF(n.x, n.y), n.radius * g, 255 * n.shade * min(1.0, g * 1.4)

    def draw_round(self, p: QPainter, n: Node, now: float) -> None:
        """What stands round a head that moves: the ring that does not turn, its context."""
        spot, r, alpha = self.dot_at(n, now)
        if r <= 0.3:
            return
        (faces.track if n.state in faces.TURNING else faces.ring)(
            p, spot, faces.ring_at(r, n.cli), n.state, alpha, cli=n.cli)
        self.draw_context(p, n, spot, r, alpha)

    def draw_context(self, p: QPainter, n: Node, spot: QPointF, r: float, alpha: float) -> None:
        if n.context is not None and n.context >= faces.HALF and r >= 0.6 * n.radius:
            faces.bar(p, self.bar_box(n, spot, r), n.context, self.colour_of(n), alpha)

    def closed_ink(self, n: Node, much: float = 1.0) -> str:
        """The colour of one whose session is closed: its own, duller (much: how far it is there)."""
        return mixed(self.colour_of(n), look.MUTED, 0.45 * much).name()

    def draw_dot(self, p: QPainter, n: Node, now: float, lit: set[str]) -> None:
        """A dot as it stands, in the world's coordinates."""
        spot, r, alpha = self.dot_at(n, now)
        if r <= 0.3:
            return
        if n.key == YOU:
            if flows := self.unwound(now):
                self.draw_unwound(p, n, flows, now)
            else:
                faces.you(p, spot, r, alpha)
            return
        seen = r * self.cam.s * (1.0 if n.live else CLOSED)
        q = poses.still(n.face, seen)
        if n.live:
            faces.ring(p, spot, faces.ring_at(r, n.cli), n.state, alpha, cli=n.cli)
            if not faces.head(p, spot, r, n.cli, self.colour_of(n), n.state, alpha, lead=n.lead, seen=seen, q=q,
                              key=n.key):
                faces.eyes(p, spot, r, n.state, alpha, seen=seen, q=q, key=n.key)
            self.draw_context(p, n, spot, r, alpha)
        else:
            r *= CLOSED
            near = n.key in lit or n.key in (self.chosen, self.hovered)
            ink = self.colour_of(n) if near else self.closed_ink(n)
            if n.state == "stopped":
                faces.ring(p, spot, faces.ring_at(r, n.cli), n.state, 0.8 * alpha, cli=n.cli)
            faces.closed(p, spot, r, n.cli, ink, alpha, seen=seen, lead=n.lead, key=n.key)
        self.draw_marks(p, n, spot, r, alpha, q)

    def draw_marks(self, p: QPainter, n: Node, spot: QPointF, r: float, alpha: float, q: poses.Pose) -> None:
        """What is marked at a head: its state's sign, the pointer over it, held, its account, found, picked."""
        grown = r >= 0.6 * n.radius * (1.0 if n.live else CLOSED)
        if grown and (n.live or n.state == "stopped"):
            faces.badge(p, spot, r, n.state, n.mark, alpha, cli=n.cli)
        if n.key == self.hovered:
            faces.edge(p, spot, r, n.cli, "#ffffff", 0.95 * alpha, 1.5, q=q)
        if n.pinned and grown:
            p.setPen(Qt.PenStyle.NoPen)
            for half, colour in ((4.6, QColor(look.GROUND)), (3.2, tinted(look.AMBER, alpha))):
                x, y = n.x - (r + 0.8) * 0.80, n.y - (r + 0.8) * 0.66  # left of what it wears
                p.setBrush(colour)
                p.drawPolygon(QPolygonF([QPointF(x, y - half), QPointF(x + half, y), QPointF(x, y + half), QPointF(x - half, y)]))
        if n.account and grown:
            p.setPen(Qt.PenStyle.NoPen)
            at = QPointF(n.x - (r + 0.8) * 0.74, n.y + (r + 0.8) * 0.74)
            for half, colour in ((4.4, QColor(look.GROUND)), (3.1, tinted(self._account_colour(n), alpha * (0.95 if n.live else 0.78)))):
                p.setBrush(colour)
                p.drawEllipse(at, half, half)
        if self._is_search_match(n):
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(tinted(look.ACCENT, 225 * clamp(alpha / 255.0)), 1.6))
            p.drawEllipse(spot, r + 6.4, r + 6.4)
        if n.key == self.chosen:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(tinted(look.TEXT, alpha), 1.2, Qt.PenStyle.DotLine))
            p.drawEllipse(spot, r + 8.4, r + 8.4)

    def pose_of(self, n: Node, now: float, seen: float) -> poses.Pose:
        """How a head holds itself now: its own way, a change of state, all that messages do to the two they go between
        (reacts) and to the eyes of those they pass; else its eyes on your squares, or on Bit coming down (gaze_of)."""
        since = now - n.turned if now >= n.turned else 99.0  # on its way here it turns only once it is there
        if not n.live or not self.lively():
            return poses.pose(n.face, n.key, now, seen=seen, stir=self.stir_of(n, now), since=since)
        if self.crowded:
            now = math.floor(now * CROWD_HZ) / CROWD_HZ
        q = poses.pose(n.face, n.key, now, seen=seen, stir=self.stir_of(n, now), since=since)
        heard, spot, plays = self.talk.of(n.key, now), self.to_screen(n.x, n.y), n.key in self.scenes.heads(now)
        at = reacts.Spot(spot.x(), spot.y(), max(1.0, seen))
        if heard or plays:
            held = reacts.Held(q)
            reacts.react(held, n.key, n.state, at, heard, now)
            self.scenes.hold(n.key, held, now, n.state)
            q = held.pose(seen)
        elif n.state in faces.ALIVE and (noses := [nose for h, nose in self.talk.noses() if math.dist(nose, at[:2]) < reacts.SEES]):
            held = reacts.Held(q)
            reacts.watch(held, at, noses)
            q = held.pose(seen)
        elif (gaze := self.gaze_of(n.key, now)) is not None:
            shot = min((now - shot.start for shot in self.user_shots if shot.b == n.key and shot.start <= now), default=99.0)
            q = poses.mix(q, poses.turned_to(q, gaze), poses.smooth((shot - 0.3) / 0.2))
        return self.flows.posed(n.key, q, now)

    def call_again(self, at: float) -> None:
        """Frames again from then on (the space's clock): at once, or never."""
        now = self.now()
        if at <= now:
            self.later.stop()
            self.wake(physics=False)
        elif at < math.inf:
            self.later.start(min(int((at - now) * 1000) + 5, 3_600_000))
        else:
            self.later.stop()

    def react_rect(self, n: Node) -> QRect:
        """As far as a head that does something about a message reaches: it leaps, and its hat over it."""
        spot, r, s = self.to_screen(n.x, n.y), n.radius, self.cam.s
        side, up = max(r + 17, 2.1 * r) * s + 3, 3.8 * r * s + 3
        return QRectF(spot.x() - side, spot.y() - up, 2 * side, up + side).toAlignedRect()

    def feel(self, now: float) -> None:
        """Those that do something about a message drawn anew, in each frame; where there are many, in every other."""
        nodes = self.space.nodes
        heads = [nodes[key] for key in self.talk.heads(now) | self.scenes.heads(now) if key in nodes and key != YOU]
        crowded, before = len(heads) > CROWD, self.felt_at
        self.crowded, self.felt_at = crowded, math.floor(now * CROWD_HZ)
        if not crowded or self.felt_at != before:
            for n in heads:
                self.update(self.react_rect(n))

    def draw_alive(self, p: QPainter, now: float, region: QRegion | None = None) -> None:
        """The heads while the space is awake, over what stands round them (draw_round): each in its pose (pose_of),
        with its ring that turns, or its pulse. Your dot while your squares move it (sprung) is drawn here. region: only those
        in it."""
        if not self.lively():
            return
        self.world(p)
        lit = self.neighbours(self.hovered) if self.hovered else set()
        for n in sorted(self.space.alive(), key=lambda n: (n.key in self.sprung, n.key in lit, n.live, n.lead)):
            sprung = n.key in self.sprung
            if self.hides(n) or not sprung and (n.key == YOU or not (n.live or n.key in self.shutting)):
                continue
            if not self.awake and not sprung and self.gaze_of(n.key, now) is None:
                continue
            if region is not None and not region.intersects(self.face_rect(n, now)):
                continue
            p.save()
            if n.key == YOU:
                left = self.left_of_you(now)
                p.translate(n.x, n.y)
                p.scale(left, left)
                p.translate(-n.x, -n.y)
                self.draw_dot(p, n, now, lit)
            else:
                self.draw_moving(p, n, now)
            p.restore()

    def draw_moving(self, p: QPainter, n: Node, now: float) -> None:
        """A head in its pose, going over from the face it had before."""
        spot, r, alpha = self.dot_at(n, now)
        since = now - n.turned
        part = poses.smooth(since / 0.4)
        shut = part if not n.live else 1 - part if n.before == "closed" else 0.0  # how far it is a closed one
        r *= 1 - (1 - CLOSED) * shut
        if r <= 0.3:
            return
        seen, way = r * self.cam.s, n.face
        tint = self.closed_ink(n, shut) if shut else self.colour_of(n)
        q = self.pose_of(n, now, seen)
        if n.live:
            reach = faces.ring_at(r, n.cli)
            if n.state in faces.TURNING:
                faces.ring(p, spot, reach, n.state, alpha, now, cli=n.cli)
            faces.pulse(p, spot, reach, n.state, alpha, now, cli=n.cli)
        soul = self.raising.soul(n, now)
        if not faces.head(p, spot, r, n.cli, tint, way, alpha, lead=n.lead, seen=seen, q=q, before=n.before, part=part,
                          key=n.key, kept=False if soul else None):
            faces.eyes(p, spot, r, way, alpha * (1 - 0.2 * shut), seen=seen, q=q, before=n.before, since=since,
                       ink=tint if way == "closed" else mixed(faces.EYE, LIGHT.name(), soul).name() if soul else "", key=n.key)
        if way == "idle":
            faces.zs(p, spot, r, n.key, now, alpha * self.stir_of(n, now) * (1 - q.woken))
        self.draw_marks(p, n, spot, r, alpha, q)

    def draw_picks(self, p: QPainter) -> None:
        """A quiet ring round the dot picked; round those picked together, one in the window's colour and a tick."""
        self.world(p)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for n in self.space.alive():
            together = n.session in self.many if n.session else False
            if n.key == self.chosen and not together:
                p.setPen(QPen(tinted("#ffffff", 150), 1.2))
                p.drawEllipse(QPointF(n.x, n.y), n.radius + 8.4, n.radius + 8.4)
            elif together:
                accent = look.accent()
                p.setPen(QPen(QColor(accent), 1.8))
                p.drawEllipse(QPointF(n.x, n.y), n.radius + 8.4, n.radius + 8.4)
                x, y = n.x - (n.radius + 8.4) * 0.71, n.y - (n.radius + 8.4) * 0.71
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(accent))
                p.drawEllipse(QPointF(x, y), 5.0, 5.0)
                signs.draw(p, "✓", x, y, 8.0, look.GROUND)
                p.setBrush(Qt.BrushStyle.NoBrush)
        p.resetTransform()
        if self.frame_from is not None:
            p.setPen(QPen(QColor(look.accent()), 1.0, Qt.PenStyle.DashLine))
            p.drawRect(QRectF(self.frame_from, self.frame_to).normalized())

    def draw_talk(self, p: QPainter, key: str, words_at: list[QRectF]) -> list[QRectF]:
        """At each of a hovered dot's links, and of the lines the pointer brought (key '': only those): how many messages,
        and how long ago the last, where on it that covers no word and no dot. In a crowd none: they stand under the
        faces (told_words). Returns where they went."""
        if self.in_crowd(self.source()):
            return []
        nodes, clock = self.space.nodes, self.clock()
        taken = [spot.adjusted(HALO, HALO, -HALO, -HALO) for spot in words_at]
        for n in self.space.alive():
            spot, reach = self.to_screen(n.x, n.y), (n.radius + 4.0) * self.cam.s
            taken.append(QRectF(spot.x() - reach, spot.y() - reach, 2 * reach, 2 * reach))
        chips: list[QRectF] = []
        p.setFont(ui_px(10, True))
        metrics = QFontMetricsF(p.font())
        threads, links = self.brought_lines()
        about = [(link.count, link.at, self._link_path(link, nodes[link.a], nodes[link.b]), link.a in (key, self.brought))
                 for k, link in self.space.links.items() if link.a in nodes and link.b in nodes
                 and (k in links if link.kind in SAID else key in k and link.kind != "kin")]
        for k in threads:
            said = self.along(k)
            about.append((sum(link.count for link in said), max(link.at for link in said), self.thread_between(k).path(), True))
        for count, last, path, onward in sorted(about, key=lambda one: -one[0]):
            words = talk_words(count, last, clock)
            if not words:
                continue
            wide = metrics.horizontalAdvance(words) + 12.0
            best, least = None, math.inf
            for side, at in ((side, at) for side in (0.0, 1.0, -1.0) for at in CHIP_SPOTS):  # on the link, else beside it
                share = at if onward else 1.0 - at
                mid, turn = path.pointAtPercent(share), math.radians(path.angleAtPercent(share))
                spot = self.to_screen(mid.x(), mid.y())
                box = QRectF(spot.x() - wide / 2 + side * math.sin(turn) * (wide / 2 + 5.0),
                             spot.y() - 8.0 + side * math.cos(turn) * 13.0, wide, 16.0)
                over = sum(hit.width() * hit.height() for other in taken if not (hit := box.intersected(other)).isEmpty())
                if over < least:
                    best, least = box, over
                if not over:
                    break
            if best is not None:
                taken.append(best)
                chips.append(best)
                p.setPen(QPen(QColor("#2a2a31"), 1.0))
                p.setBrush(tinted(look.CARD, 240))
                p.drawRoundedRect(best, look.RADIUS, look.RADIUS)
                p.setPen(QColor(look.TEXT))
                p.drawText(best, Qt.AlignmentFlag.AlignCenter, words)
        return chips

    # --- what two said to each other ---------------------------------------------------------------------

    def talk_at(self, point: QPointF) -> Pairs:
        """Whose talk the pointer is on: the two of the nearest link in sight, or all those who talk along the line
        between two teams."""
        nodes, at, s = self.space.nodes, QPointF(*self.to_world(point)), self.cam.s
        shown = self.brought_lines()[1]
        best: Pairs = ()
        near = THREAD_HAS / s
        for k, link in self.space.links.items():
            if link.kind not in ("lead", "you", *SAID) or not link.count or (
                    link.kind in SAID and k not in shown and k not in self.talk_open):
                continue
            a, b = nodes.get(link.a), nodes.get(link.b)
            if a is None or b is None:
                continue
            path = self._link_path(link, a, b)
            if not path.controlPointRect().adjusted(-near, -near, near, near).contains(at):
                continue
            if (off := near_path(at, [path.pointAtPercent(i / 16) for i in range(17)])) < near:
                best, near = (k,) if k in shown or k not in self.talk_open else self.talk_open, off
        if not best and self.thread_over is not None:
            best = tuple(sorted((link.a, link.b) for link in self.along(self.thread_over)))
        return best

    def just_talked(self, key: str | None) -> Pairs:
        """The link of the last message to or from a head, while that is new."""
        links = [link for link in self.space.links.values() if key in (link.a, link.b) and link.kind in ("lead", "bus", "you", "cross")]
        last = max(links, key=lambda link: link.at, default=None)
        return ((last.a, last.b),) if key and last is not None and self.clock() - last.at < JUST_SAID else ()

    def hover_talk(self, pairs: Pairs, point: QPointF, on_link: bool = False, snail: tuple[str, str] | None = None,
                   pile: str | None = None) -> None:
        """snail: the pointer is on that question's, and the note says what it waits for. pile: it is on what this one
        has not read yet, and the note says so."""
        came = (on_link, snail, pile) != (self.on_link, self.on_snail, self.on_pile)  # onto the link itself, or off it: a click there does another thing
        self.pointer, self.on_link, self.on_snail = QPointF(point), on_link, snail
        one_pile, self.on_pile = pile == self.on_pile, pile
        if pairs == self.talk_over and (one_pile or pairs):
            if came and self.note.isVisible():
                self.show_note()
            elif self.note.isVisible() and QRectF(self.note.geometry()).adjusted(-4, -4, 4, 4).contains(point):
                self.show_note()  # it is in the pointer's way
            return
        shown, self.talk_over = self.note.isVisible(), pairs
        if not pairs and pile is None:
            self.hush_note()
        elif shown:
            self.show_note()
        else:
            self.noting.start()

    def snail_goes(self) -> None:
        """The snail under a pointer that stands still has gone on, or its answer is there: its note goes too. So does
        that of blocks that were read; where more have come it counts them."""
        if self.on_snail is not None and self.scenes.snail_at(self.pointer.x(), self.pointer.y()) != self.on_snail:
            self.hover_talk((), self.pointer)
        if self.on_pile is not None:
            if self.scenes.pile_at(self.pointer.x(), self.pointer.y()) != self.on_pile:
                self.hover_talk((), self.pointer)
            elif self.note.isVisible() and len(self.scenes.known.unread[self.on_pile]) != self.pile_told:
                self.show_note()

    def pile_said(self, key: str) -> tuple[Said, str] | None:
        """The first message it has not read, and what the note says of all of them."""
        if not (unread := self.scenes.known.unread.get(key)):
            return None
        first, till, now = unread[0], self.scenes.lifts(key), datetime.fromtimestamp(self.clock())
        self.pile_told = len(unread)
        at = datetime.fromtimestamp(first.at)
        one = Said(first.sender, key, Message(at, first.id[0], key.split("/")[-1], first.id[1], delivered=False))
        return one, pile_words(self.ends_of(one), at, now, len(unread), datetime.fromtimestamp(till) if till is not None else None)

    def set_guests(self, ask: Callable[[], Collection[QRect]]) -> None:
        """Who asks a method of its window where others (Bit) stand over the space, on the screen: not held by it."""
        self.guests = weakref.WeakMethod(ask)

    def guests_now(self) -> Collection[QRect]:
        ask = self.guests()
        return ask() if ask is not None else ()

    def set_talk(self, talk_of: TalkOf) -> None:
        """What was said, as a new reading has it: a note that is up says the newest."""
        self.talk_of = talk_of
        if self.note.isVisible():
            self.show_note()

    def hush_note(self) -> None:
        self.noting.stop()
        self.note.hide()
        self.light_talk(())

    def light_talk(self, pairs: Pairs) -> None:
        if pairs != self.talk_lit:
            self.talk_lit = pairs
            self.redraw()

    def show_talk_open(self, pairs: Pairs) -> None:
        """Whose talk the Preview shows now ((): none)."""
        if pairs != self.talk_open:
            self.talk_open = pairs
            self.redraw()

    def who_of(self, key: str, other: str) -> Who:
        """An end of a talk by its name, with its team where the other is not of it."""
        n = self.space.nodes.get(key)
        if key == YOU or n is None:
            return Who("you" if key == YOU else key.split("/")[-1], look.TEXT)
        face = OneFace(n.name, n.cli, n.state, n.live, n.lead, self.colour_of(n), key=n.key if n.team else n.session)
        return Who(n.name, self.colour_of(n), n.team if n.team and other != YOU and other.split("/")[0] != n.team else "", face)

    def ends_of(self, one: Said) -> tuple[Who, Who]:
        return self.who_of(one.by, one.to), Who("everyone", look.TEXT) if one.all else self.who_of(one.to, one.by)

    def show_note(self) -> None:
        """The last thing said on that link, beside the pointer (for a head, beside its link), clear of heads and words."""
        said = self.talk_of(self.talk_over) if self.talk_of is not None and self.talk_over else []
        pile = self.pile_said(self.on_pile) if self.on_pile is not None else None
        if pile is not None:
            said = [pile[0]]
        if not said or self.held or self.panning is not None or not self.isVisible():
            self.hush_note()
            return
        one = said[0]
        if self.on_snail is not None:  # the question itself: more may have been said since
            asked = self.scenes.known.asked.get(self.on_snail, math.inf)
            one = next((s for s in said if (s.by, s.to) == self.on_snail and s.message.at.timestamp() <= asked + 1.0), None)
            if one is None:
                self.hush_note()
                return
        self.light_talk(self.talk_over)
        ends, now, many = self.ends_of(one), datetime.fromtimestamp(self.clock()), self.pile_told
        waits = pile[1] if pile is not None else waits_words(ends, one.message.at, now) if self.on_snail is not None else ""
        size = self.note.tell(one, ends, len(said), now, click=self.on_link, waits=waits,
                              place="" if pile is None else f"the first of {many}" if many > 1 else "not read yet")
        at, s = self.pointer, self.cam.s
        two = {key for ends in self.talk_over for key in ends}
        lit = self.neighbours(self.hovered) if self.hovered else set()  # the rest is dim: rather over that
        taken = [(spot, 0.6) for spot in (*self.said_at, *self.labels.values())] + [(bubble.reach(), 8.0) for bubble in self.bubbles.values()]
        taken += [(QRectF(QPointF(self.mapFromGlobal(box.topLeft())), QSizeF(box.size())), 8.0) for box in self.guests_now()]
        if self.on_snail is not None and (box := self.scenes.snail_box(self.on_snail)) is not None:
            taken.append((box, 8.0))
        if self.on_pile is not None and (box := self.scenes.pile_box(self.on_pile)) is not None:
            taken.append((box, 8.0))
        for n in self.space.alive():
            spot, r = self.to_screen(n.x, n.y), (n.radius + 4.0) * s
            taken.append((QRectF(spot.x() - r, spot.y() - r, 2 * r, 2 * r), 4.0 if n.key in two else 3.0 if n.key in lit else 0.5 if lit or not n.live else 1.0))
        link = self.space.links.get(self.talk_over[0]) if self.talk_over else None
        path = self._link_path(link, self.space.nodes[link.a], self.space.nodes[link.b]) if link is not None else None
        if path is not None:  # a message's squares run beside it: they stay in sight
            many = max(1, math.ceil(path.length() * s / ALONG))
            for i in range(many + 1):
                spot = path.pointAtPercent(i / many)
                spot = self.to_screen(spot.x(), spot.y())
                taken.append((QRectF(spot.x() - BESIDE, spot.y() - BESIDE, 2 * BESIDE, 2 * BESIDE), 1.5))
        if path is not None and not self.on_link:
            mid = path.pointAtPercent(0.5)
            at = self.to_screen(mid.x(), mid.y())
            if (n := self.space.nodes.get(self.hovered or "")) is not None:  # its acts stand over it
                spot = self.to_screen(n.x, n.y)
                taken.append((QRectF(spot.x() - 130, spot.y() - n.radius * s - 60, 260, 60), 2.0))
        box = None
        if not self.on_link and pile is None and self.on_snail is None and self.hovered and self.in_crowd(self.hovered):
            box = beside_team(self.pointer, size, self.team_box(self.space.nodes[self.hovered].team), self.open_sky(), taken)
        self.note.setGeometry((box or note_spot(at, size, self.open_sky(), taken)).toAlignedRect())
        self.note.show()
        self.note.raise_()

    def team_box(self, team: str) -> QRectF:
        """All of a team's faces and what is written under them, on the screen."""
        out = QRectF()
        for n in self.side(team):
            spot, r = self.to_screen(n.x, n.y), (n.radius + 6.0) * self.cam.s
            half = max(r, 48.0)
            out = out.united(QRectF(spot.x() - half, spot.y() - r, 2 * half, 2 * r + 34.0))
        return out

    # --- the questions put to you ------------------------------------------------------------------------

    def set_permits(self, permits: Mapping[str, str]) -> None:
        """What the sessions want your OK for that can be given from here, by session: a bubble at their heads, as a
        question's, in the red of what needs you. None while the switch is off."""
        if dict(permits) == self.permits:
            return
        for n in self.space.alive():
            if n.session in permits and permits[n.session] != self.permits.get(n.session):
                n.asked = self.now() if self.lively() else -math.inf
        self.permits = dict(permits)
        self.redraw()

    def set_turn_asks(self, asked: Mapping[str, str]) -> None:
        if dict(asked) != self.turn_asks:
            self.turn_asks = dict(asked)
            self.redraw()

    def wants_ok(self, n: Node) -> bool:
        return n.state == "needs" and n.session in self.permits

    def words_of(self, n: Node) -> str:
        """What stands in its bubble."""
        if self.wants_ok(n):
            return self.permits[n.session]
        return question(n.asks) if n.asks else self.turn_asks.get(n.session, "")

    def place_bubbles(self, words_at: list[QRectF]) -> None:
        """Each question's bubble. A new one stands where it covers no dot, no word and no other bubble: the whole question
        at one of BUBBLE_WAYS, else farther off, else its '?' alone, small and round (so too when the view is far out, or its
        words cannot be read). From then on it keeps its place at its head (Seat) whatever comes by, till it has stood
        badly for STANDS and there is a better one; and it does not move at all while the pointer is near (hold_still)."""
        free = self.hold_still(drawing=True)
        before, self.bubbles, self.said_at = self.bubbles, {}, words_at
        self.said_cam = Camera(self.cam.x, self.cam.y, self.cam.s)
        self.let_go(self.now())
        asking = sorted((n for n in self.space.alive() if n.live and (n.state == "asks" or self.wants_ok(n) or n.session in self.turn_asks
                                                             or n.key in self.answered)),
                        key=lambda n: n.key)
        self.seats = {n.key: self.seats[n.key] for n in asking if n.key in self.seats}
        self.reseat.stop()
        if not asking:
            return
        s, now = self.cam.s, self.now()
        words = [spot.adjusted(HALO, HALO, -HALO, -HALO) for spot in words_at] + list(self.labels.values())
        dots, bars = [], {}
        for n in self.space.alive():
            spot, r = self.to_screen(n.x, n.y), n.radius * self.grow(n, now)
            dots.append((n.key, spot, (r + 5.0) * s))
            if n.live and n.context is not None and n.context >= faces.HALF:  # its bar of context over it
                box = self.bar_box(n, QPointF(0, 0), r)
                bars[n.key] = QRectF(spot.x() + box.left() * s, spot.y() + box.top() * s, box.width() * s, box.height() * s)
        sky = self.open_sky()
        metrics = QFontMetricsF(ui_px(11))
        stand: dict[str, QRectF] = {}  # the bubbles that have their place

        def covered(bubble: Bubble) -> float:
            """How much of what is there it would sit on; what sticks out of the open sky counts too."""
            box, tip = bubble.box.adjusted(0.0, -BOB - 1.0, 0.0, BOB + 1.0), bubble.tip  # wherever its bob takes it
            boxes = [*((None, one) for one in words), *bars.items(), *((None, one) for key, one in stand.items() if key != bubble.key)]
            out = sum(hit.width() * hit.height() for _, other in boxes if not (hit := box.intersected(other)).isEmpty())
            for _, spot, reach in dots:
                x, y = clamp_to(spot.x(), box.left(), box.right()), clamp_to(spot.y(), box.top(), box.bottom())
                out += 100.0 * max(0.0, reach - math.hypot(x - spot.x(), y - spot.y()))
            inside = box.intersected(sky)
            out += 0.5 * (box.width() * box.height() - max(0.0, inside.width()) * max(0.0, inside.height()))
            near_x, near_y = clamp_to(tip.x(), box.left(), box.right()), clamp_to(tip.y(), box.top(), box.bottom())
            for along in (0.35, 0.6, 0.85):  # its tail crosses no words and no other dot either (its own bar it may)
                x, y = tip.x() + (near_x - tip.x()) * along, tip.y() + (near_y - tip.y()) * along
                out += sum(20.0 for key, other in boxes if key != bubble.key and other.adjusted(-1.0, -1.0, 1.0, 1.0).contains(x, y))
                out += sum(20.0 for key, at, clear in dots if key != bubble.key and math.hypot(x - at.x(), y - at.y()) < clear)
            return out

        def tipped(n: Node, said: str, box: QRectF, way: tuple[int, int]) -> Bubble:
            spot, reach = self.to_screen(n.x, n.y), (n.radius + 5.0) * s
            near_x, near_y = clamp_to(spot.x(), box.left(), box.right()), clamp_to(spot.y(), box.top(), box.bottom())
            off = max(1.0, math.hypot(near_x - spot.x(), near_y - spot.y()))
            return Bubble(n.key, said, box, QPointF(spot.x() + (near_x - spot.x()) / off * (reach - 1.0),
                                                    spot.y() + (near_y - spot.y()) / off * (reach - 1.0)), way, head=spot)

        def there(n: Node, said: str, way: tuple[int, int]) -> Bubble:
            wide = BUBBLE_TALL if not said else (24.0 if n.key not in self.answered else 27.0) + metrics.horizontalAdvance(said) + 7.0
            return tipped(n, said, self.bubble_box(self.to_screen(n.x, n.y), (n.radius + 5.0) * s, wide,
                                                   BUBBLE_WAYS[way[0]], BUBBLE_LIFTS[way[1]]), way)

        def best(n: Node, says: tuple[str, ...], first: tuple[int, int] | None = None, least_ok: float = 0.01) -> tuple[Bubble, float]:
            """The first clear place, its present one before the others; else the least bad one."""
            ways = [(way, lift) for lift in range(len(BUBBLE_LIFTS)) for way in range(len(BUBBLE_WAYS))]
            if first is not None:
                ways.sort(key=lambda at: at != first)
            found, least = None, math.inf
            for said in dict.fromkeys(says):
                for way in ways:
                    bubble = there(n, said, way)
                    over = covered(bubble)
                    if found is None or over < least - 0.01:
                        found, least = bubble, over
                    if over < 0.01:
                        return found, least
                if least < least_ok:
                    break
            return found, least

        for n in asking:  # those that have a place keep it: the others go round them
            if (seat := self.seats.get(n.key)) is not None:
                stand[n.key] = (seat.held or there(n, before[n.key].words if n.key in before else "", seat.way).box).adjusted(-3.0, -3.0, 3.0, 3.0)
        due = math.inf
        for n in sorted(asking, key=lambda n: n.key not in self.seats):
            seat, was, told = self.seats.get(n.key), before.get(n.key), self.answered.get(n.key)
            near = s >= LABEL_FROM * (0.94 if seat is not None and seat.near else 1.0)
            said = clip(" ".join(self.words_of(n).split()), BUBBLE_MOST)
            if told is not None:  # as it was till your tick is in; then your answer
                said = was.words if now < told.lands and was is not None else clip(" ".join(told.words.split()), BUBBLE_MOST)
            says = (said, "") if near else ("",)
            if seat is None:
                bubble, _ = best(n, says)
                self.seats[n.key] = Seat(bubble.way, 0.37 * len(stand), said, bool(bubble.words) or not near or not said, near, now)
            elif seat.held is not None:  # nothing of it changes but the words themselves
                bubble = there(n, said if near and seat.full else "", seat.way)
                bubble.box.moveTopLeft(seat.held.topLeft())
                bubble = tipped(n, bubble.words, bubble.box, seat.way)
            else:
                bubble = there(n, said if near and seat.full else "", seat.way)
                if told is None:
                    new, over = None, covered(bubble)
                    if near and (over >= BAD if seat.full and not seat.near else not seat.full and said != seat.asked):
                        new, _ = best(n, says, seat.way, BAD)  # its words come: another box anyway
                    elif over >= BAD:
                        seat.bad = now if seat.bad is None else seat.bad
                        if now - seat.bad >= STANDS - 0.001:
                            new, least = best(n, says if seat.full else ("",), seat.way, BAD)
                            seat.bad, seat.stuck = now, least > 0.5 * over
                            new = None if seat.stuck else new
                    else:
                        seat.bad, seat.stuck = None, False
                        if near and not seat.full and said and now - seat.alone > SIGN_STANDS:
                            new, least = best(n, (said,), seat.way)
                            new, seat.alone = new if least < 0.01 else None, now - 0.7 * SIGN_STANDS
                    if new is not None:
                        if new.way != seat.way and self.lively():
                            seat.off = bubble.box.center() + self.slid_by(seat, now) - new.box.center()
                            seat.slid = now
                        if near and said:
                            seat.full, seat.alone = bool(new.words), now
                        seat.way, seat.bad, bubble = new.way, None, new
                    if seat.bad is not None and not seat.stuck:
                        due = min(due, seat.bad + STANDS)
                    seat.near, seat.asked = near, said
                if seat.was is not None:  # let go of: from where it was held to its place
                    away = seat.was.center() - bubble.box.center() - QPointF(0.0, self.bob_of(seat, now))
                    seat.was = None
                    if self.lively() and math.hypot(away.x(), away.y()) > 0.5:
                        seat.off, seat.slid = away, now
            seat = self.seats[n.key]
            bubble.slid = seat.off if seat.held is None and now - seat.slid < SLIDES else None
            self.bubbles[n.key] = bubble
            stand[n.key] = bubble.box.adjusted(-3.0, -3.0, 3.0, 3.0)
        if not free:
            self.hold_still(drawing=True)
        if due < math.inf and self.can_move():
            self.reseat.start(max(0, math.ceil((due - now) * 1000)) + 5)

    def slid_by(self, seat: Seat, now: float) -> QPointF:
        """How far from its place a bubble still is on its way there."""
        share = clamp((now - seat.slid) / SLIDES)
        return seat.off * (1.0 - ease(share)) if share < 1.0 and seat.held is None and self.lively() else QPointF()

    def bob_of(self, seat: Seat, now: float) -> float:
        return BOB * math.sin(2 * math.pi * (now / BOB_SECONDS + seat.phase)) if self.lively() and seat.held is None else 0.0

    def drawn_box(self, key: str, now: float) -> QRectF:
        """Where a question's bubble is to be seen now."""
        seat, box = self.seats.get(key), self.bubbles[key].box
        return box if seat is None else box.translated(self.slid_by(seat, now) + QPointF(0.0, self.bob_of(seat, now)))

    def bubble_box_of(self, session: str) -> QRect | None:
        """Where a session's question is to be seen now, on this widget; None: it has no bubble."""
        key = next((n.key for n in self.space.alive() if n.session == session and n.key in self.bubbles), None)
        return self.drawn_box(key, self.now()).toAlignedRect() if key is not None else None

    def hold_still(self, drawing: bool = False) -> bool:
        """The bubbles the pointer is near, or at whose heads it is, stand still on the screen, wherever their heads walk; the
        others are let go. Not while you move the view or the heads yourself: then all are (True). drawing: called as they are
        placed."""
        now, let, moved = self.now(), False, self.by_hand or self.panning is not None
        free = moved or bool(self.held)
        if self.by_hand and self.panning is None and not self.view_goes():
            self.by_hand = False
        for key, seat in self.seats.items():
            bubble, n = self.bubbles.get(key), self.space.nodes.get(key)
            if bubble is None or n is None:
                continue
            head, r = self.to_screen(n.x, n.y), n.radius * self.cam.s
            still = key == self.answering
            if self.hand is not None and not free and not still:
                far = STILL if seat.held is None else STILL_TILL
                still = (off_box(self.hand, bubble.box) <= far or math.dist(self.hand.toTuple(), head.toTuple()) - r <= far) and (
                    off_box(head, bubble.box) <= TAIL_MOST)
            if still and seat.held is None:
                seat.held = self.drawn_box(key, now)
                bubble.box, bubble.slid, seat.slid, seat.was, seat.bad = QRectF(seat.held), None, -math.inf, None, None
            elif not still and seat.held is not None:
                was, seat.held = seat.held, None
                if moved:  # the view went: from where it was at its head
                    was = was.translated(head - bubble.head)
                there = self.bubble_box(head, r + 5.0 * self.cam.s, was.width(), BUBBLE_WAYS[seat.way[0]], BUBBLE_LIFTS[seat.way[1]])
                away = was.center() - there.center()
                if drawing or math.hypot(away.x(), away.y()) > 2 * BOB + 0.5:  # its head went on meanwhile
                    seat.was, let = was, True
                    continue
                bubble.box = there
                if self.lively():
                    seat.off, seat.slid = away - QPointF(0.0, self.bob_of(seat, now)), now
                    bubble.slid = seat.off
                    self.wake(physics=False)
        if let and not drawing:
            self.redraw()
        return free

    def view_goes(self) -> bool:
        c, a = self.cam, self.aim
        return abs(c.x - a.x) * c.s > 0.3 or abs(c.y - a.y) * c.s > 0.3 or abs(c.s - a.s) / a.s > 0.002

    def open_sky(self) -> QRectF:
        """What of the space no panel lies on, on the screen."""
        left, right = self.hud_margins or (0.0, 0.0)
        if self.canvas_mode and self.width() - left - right > 200:
            return QRectF(left + 4.0, 50.0, self.width() - left - right - 8.0, max(60.0, self.height() - 110.0))
        return QRectF(self.rect()).adjusted(4.0, 4.0, -4.0, -4.0)

    @staticmethod
    def bubble_box(spot: QPointF, reach: float, wide: float, way: tuple[float, float], lift: float) -> QRectF:
        dx, dy = way
        if dy == 0.0:  # beside it
            x = spot.x() + dx * (reach + 7.0 + lift) - (wide if dx < 0 else 0.0)
            return QRectF(x, spot.y() - BUBBLE_TALL / 2, wide, BUBBLE_TALL)
        bottom = spot.y() - (reach + 14.0 if dx == 0.0 else reach * 0.72 + 7.0) - lift
        x = spot.x() - wide / 2 if dx == 0.0 else spot.x() + dx * reach * 0.6 - (wide if dx < 0 else 0.0)
        return QRectF(x, bottom - BUBBLE_TALL, wide, BUBBLE_TALL)

    def bubble_at(self, point: QPointF) -> Node | None:
        """Whose question is under the pointer, or a little beside it: then the nearest, and no head nearer still."""
        now = self.now()
        near = min(((off_box(point, self.drawn_box(key, now)), key) for key in self.bubbles if key not in self.answered), default=None)
        if near is None or near[0] > ROUND_IT:
            return None
        if near[0] > 0.0 and any(math.dist(point.toTuple(), self.to_screen(n.x, n.y).toTuple()) - n.radius * self.cam.s <= near[0]
                                 for n in self.space.alive()):
            return None
        return self.space.nodes.get(near[1])

    def question_of(self, session: str) -> str:
        """What a session asks you ('' when nothing)."""
        return next((n.asks for n in self.space.alive() if n.session == session and n.state == "asks"), "") if session else ""

    def set_opened(self, session: str = "", card: QRect | None = None) -> None:
        """This session's question is open over the space (spacebubble): its small bubble is not drawn meanwhile. card:
        where it stands, when a tail is to lead there from the head."""
        self.opened, self.tail_to = session, card
        self.redraw()

    def head_rects(self, but: str = "") -> list[QRect]:
        """Where the heads stand with their names, you too, on this widget: what a card had better leave free."""
        out = []
        for n in self.space.nodes.values():
            if n.gone is None and not (but and n.session == but):
                spot, r = self.to_screen(n.x, n.y), (n.radius + 12.0) * self.cam.s
                wide = max(r, 60.0)  # its name under it is wider than a small head
                out.append(QRectF(spot.x() - wide, spot.y() - r, 2 * wide, 2 * r + 30.0).toAlignedRect())
        return out

    def draw_tail(self, p: QPainter) -> None:
        """From the head whose question is open to its card."""
        n = next((n for n in self.space.alive() if n.session == self.opened), None) if self.tail_to is not None else None
        if n is None:
            return
        head, card = self.to_screen(n.x, n.y), QRectF(self.tail_to)
        end = QPointF(clamp_to(head.x(), card.left() + 10, card.right() - 10), clamp_to(head.y(), card.top() + 10, card.bottom() - 10))
        off, r = math.hypot(end.x() - head.x(), end.y() - head.y()), (n.radius + 5.0) * self.cam.s
        if off > r:
            p.setPen(QPen(QColor(ASK), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(head.x() + (end.x() - head.x()) * r / off, head.y() + (end.y() - head.y()) * r / off), end)

    def draw_bubbles(self, p: QPainter, now: float) -> None:
        """The questions, over everything: a soft bob each at its own moment (still in calm and no motion)."""
        p.resetTransform()
        lively = self.lively()
        for key, bubble in self.bubbles.items():
            n = self.space.nodes.get(key)
            if n is None or n.gone is not None or (self.opened and n.session == self.opened):
                continue
            box, tip = self.drawn_box(key, now), bubble.tip
            up = clamp((now - n.asked) / POP_SECONDS) if lively else 1.0
            said = self.answered.get(key)
            told = said is not None and now >= said.lands
            folded = ease(clamp((now - said.leaves) / FOLDS)) if said is not None and told and said.folds else 0.0
            if folded >= 1.0 or (said is not None and now >= said.over):
                continue
            p.save()
            p.setOpacity(clamp(max(0.35, n.shade) * min(1.0, up * 2.0)))
            if up < 1.0:  # out of the dot, a little past its size and back
                size = 1.0 + 2.2 * (up - 1.0) ** 3 + 1.2 * (up - 1.0) ** 2
                p.translate(tip)
                p.scale(max(0.05, size), max(0.05, size))
                p.translate(-tip)
            if said is not None and told and lively:  # it takes your answer in, says it, and goes into its head
                at, home = box.center(), self.to_screen(n.x, n.y)
                size = (1.0 + 0.09 * math.sin(math.pi * clamp((now - said.lands) / 0.28))) * (1.0 - folded)
                p.translate(at + (home - at) * folded)
                p.scale(size, size)
                p.translate(-at)
            shape, wants = speech(box, tip), self.wants_ok(n) and said is None
            p.setPen(QPen(QColor(look.GROUND), 3.0 if not wants else 5.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(QColor(ASK))
            p.drawPath(shape)
            if wants:  # dark, in its red: not to be taken for a question
                p.strokePath(shape, QPen(QColor(look.RED), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.fillPath(shape, QColor(look.RAISED if wants else ASK))
            sign = QRectF(box.left(), box.top(), 20.0 if bubble.words else box.width(), box.height())
            if said is not None and told:
                if (since := now - said.lands - said.signed) > 0.0 or not lively:
                    self.draw_tick(p, sign.center(), clamp(since / 0.3) if lively else 1.0)
            elif said is None or now < said.knocked:
                p.setFont(ui_px(13, True))
                p.setPen(QColor(look.RED if wants else ASK_SIGN))
                p.drawText(sign, Qt.AlignmentFlag.AlignCenter, "!" if wants else "?")
            if bubble.words:
                p.setFont(ui_px(11))
                p.setPen(QColor(look.TEXT if wants else ASK_INK))
                p.drawText(box.adjusted(22.0 if told else 19.0, 0.0, 0.0, 0.0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                           bubble.words)
            p.restore()

    @staticmethod
    def draw_tick(p: QPainter, at: QPointF, share: float) -> None:
        """A tick as it is written, its short stroke first."""
        x, y, down, up = at.x() - 5.0, at.y() + 0.5, clamp(share * 2.5), clamp(share * 1.67 - 0.67)
        path = QPainterPath(QPointF(x, y))
        path.lineTo(x + 3.6 * down, y + 3.6 * down)
        if up > 0.0:
            path.lineTo(x + 3.6 + 6.4 * up, y + 3.6 - 7.6 * up)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(ASK_INK), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(path)

    def draw_tops(self, p: QPainter, now: float) -> None:
        """What nothing passes over, not even a message on its way: the dots' words, what a drop would do, the foot."""
        p.resetTransform()
        lit = self.neighbours(self.hovered) if self.hovered else set()
        if self.chosen or self.many:
            self.draw_picks(p)
        spots = self.word_spots(now, sorted(self.space.nodes.values(), key=lambda n: (n.key in lit, n.live, n.lead)), lit)
        said = [spot for _, _, spot, _ in spots]
        if (self.hovered or self.brought) and not self.held:
            said += self.draw_talk(p, self.hovered or "", said)
        self.draw_tail(p)
        had = self.bubbles
        self.place_bubbles(said)
        if self.note.isVisible() and any(key not in had or bubble.box != had[key].box for key, bubble in self.bubbles.items()):
            self.noting.start()  # one came, or moved: the note makes room
        self.draw_words(p, spots)
        if self.dragging and self.drop_target:
            tgt = self.space.nodes.get(self.drop_target)
            if tgt is not None:
                badge_txt = f"+ Link / Join {tgt.team}" if tgt.team else f"+ Link / Team ({tgt.project or tgt.name})"
                tip_pt = self.to_screen(tgt.x, tgt.y - tgt.radius - 14)
                f = ui_px(11, True)
                fm = QFontMetricsF(f)
                bw = fm.horizontalAdvance(badge_txt) + 18.0
                bh = 22.0
                bx = max(8.0, min(self.width() - bw - 8.0, tip_pt.x() - bw / 2.0))
                by = max(72.0, tip_pt.y() - bh - 4.0)
                rect = QRectF(bx, by, bw, bh)
                p.setBrush(QColor(look.CARD))
                p.setPen(QPen(QColor("#2a2a31"), 1.0))
                p.drawRoundedRect(rect, float(look.RADIUS_SMALL), float(look.RADIUS_SMALL))
                p.setFont(f)
                p.setPen(QColor(look.TEXT))
                p.drawText(rect, Qt.AlignmentFlag.AlignCenter, badge_txt)
        self.draw_foot(p)

    def rank(self, n: Node, lit: set[str]) -> int:
        """Whose words stay where two would sit on each other: lit (the hovered one first), search matches,
        needs you, a lead (and you), working, the rest."""
        if n.key in lit:
            return -1 if n.key == self.hovered else 0
        if self._is_search_match(n):
            return 0
        focus = self.focus_on()
        after = 10 if focus is not None and n.team != focus and n.key != YOU else 0  # the team in focus first
        if n.state in ("asks", "needs"):
            return RANKS[n.state] + after
        if n.lead or n.key == YOU:
            return RANKS["lead"] + after
        return RANKS.get(n.state, 4) + after

    @staticmethod
    def _account_colour(n: Node) -> str:
        col = n.account_color.strip()
        if col and QColor(col).isValid():
            return col
        return _ACCOUNT_FALLBACKS[zlib.crc32(n.account.casefold().encode("utf-8")) % len(_ACCOUNT_FALLBACKS)]

    def word_spots(self, now: float, order: list[Node], lit: set[str]) -> list[tuple[Node, tuple, QRectF, float]]:
        """Each dot's words to draw (runs, where, how seen): its name, then its model line, at their own size at
        any zoom; by rank, those that would sit on words already placed (or on a team's name) left out, the
        model line first. Fading out farther than NAMES_FROM, the lit ones' kept."""
        s = self.cam.s
        far = words_fade(s, self.space.tuning.fade)
        far *= self.gathered(now)
        taken = [(spot.left() - 2, spot.top() - 1, spot.right() + 2, spot.bottom() + 1) for spot in self.labels.values()]
        heads = [(o.key, spot.x(), spot.y(), (o.radius + 2.0) * s) for o in self.space.alive() for spot in (self.to_screen(o.x, o.y),)]
        # Seen larger than the ground, so is what they wear: nearer to the words over them (what needs you is said whole)
        hats = [(o.key, spot.x(), spot.y() - 0.85 * r, 0.75 * r) for o in self.space.alive() if s < 1.0 and faces.wearing(o.key, o.lead)
                for spot, r in ((self.to_screen(o.x, o.y), o.radius * s),)]
        talk = self.told_words()
        out = []
        for n in sorted(order, key=lambda n: (self.rank(n, lit), n.key)):
            g = self.grow(n, now)
            on = n.key in lit or self._is_search_match(n)
            live_boost = 1.0 if (n.live or n.key == YOU or on) else 0.72
            seen = n.shade * min(1.0, g * 1.4) * (1.0 if n.lead or n.key == YOU or on else 0.88) * live_boost * (1.0 if on else far)
            seen *= self.arrivals.words(n.key, now)
            if seen < 0.02:
                continue
            r_vis = n.radius * g * (1.0 if (n.live or n.key == YOU) else CLOSED)
            under = self.to_screen(n.x, n.y + r_vis + (0.0 if n.key == YOU else 2.6))  # clear of its ring
            big = n.lead or n.key == YOU
            if n.key == YOU:
                name_colour = tone(look.TEXT, look.GROUND, 0.25)
            elif on:
                name_colour = look.TEXT
            elif not n.live:
                name_colour = look.MUTED
            else:
                name_colour = look.TEXT if (n.state != "idle" or big or not n.team) else tone(look.TEXT, look.MUTED, 0.22)
            size = WORDS[YOU if n.key == YOU else "lead" if n.lead else "member"]
            name = ((n.name, size, n.key == self.hovered or (n.live and n.lead), False, name_colour),)
            _, name_spot = self.spot_of(name, QPointF(under.x(), under.y() + 3))
            parts = [(name, name_spot)]
            told = n.key == self.hovered  # all of it only there: the command or the model whole, the account, the context
            busy = n.live and n.state in SAID_STATES and bool(n.activity)
            sub_text = (n.activity if busy else n.model) if told else n.line()
            if not told and n.key in talk:  # what it and the one under the pointer said, while the pointer is there
                parts.append((runs_talk := ((talk[n.key], WORDS["model"], True, True, look.TEXT),),
                              self.spot_of(runs_talk, QPointF(under.x(), name_spot.bottom() - 2 * HALO + 1))[1]))
            elif sub_text or n.account:
                runs_sub: list[tuple[str, int, bool, bool, str]] = []
                if sub_text:
                    if n.live and n.state == "working" and n.activity:
                        base_col = tone(look.BLUE, look.TEXT, 0.42)
                    elif n.live and n.state == "aside" and n.activity:
                        base_col = tone(look.CYAN, look.TEXT, 0.35)
                    elif n.live and n.state == "needs" and n.activity:
                        base_col = tone(look.RED, look.TEXT, 0.25)
                    elif n.live and n.state == "asks" and n.activity:
                        base_col = ASK
                    else:
                        base_col = n.colour
                    colour = base_col if on else tone(base_col, look.GROUND, 0.22 if n.live else 0.35)
                    runs_sub.append((sub_text, WORDS["model"], False, True, colour))
                    if told and (long := VM.long_since(n.since)):  # how long it has wanted something of you
                        runs_sub.append((f" · {long}" if busy else f" · waiting {long}", WORDS["model"], False, True, look.MUTED))
                if n.account:
                    acct_tag = clip(n.account, 12)
                    tag_col = tone(
                        self._account_colour(n),
                        look.TEXT if (n.live or on) else look.MUTED,
                        0.22 if (n.live or on) else 0.45,
                    )
                    runs_sub.append((f" · {acct_tag}" if runs_sub else acct_tag, WORDS["model"], False, True, tag_col))
                if told and n.live and n.context is not None:
                    pct_col = "#e879c0" if n.context >= 0.85 else look.AMBER if n.context >= 0.75 else look.MUTED
                    runs_sub.append((f" · {round(n.context * 100)}%", WORDS["model"], True, True, pct_col))
                at = QPointF(under.x(), name_spot.bottom() - 2 * HALO + 1)
                sub_runs = tuple(runs_sub) if on else self.cut_to_room(n, tuple(runs_sub), at, heads if n.state in ("needs", "asks") else heads + hats)
                if sub_runs:
                    parts.append((sub_runs, self.spot_of(sub_runs, at)[1]))
            if not on:  # its model line goes first, then its name
                while parts:
                    left, right = min(spot.left() for _, spot in parts), max(spot.right() for _, spot in parts)
                    top, bottom = parts[0][1].top(), parts[-1][1].bottom()
                    near = [box for box in taken if box[0] < right and left < box[2] and box[1] < bottom and top < box[3]]
                    if not near or not any(box[0] < spot.right() and spot.left() < box[2] and box[1] < spot.bottom()
                                           and spot.top() < box[3] for _, spot in parts for box in near):
                        break
                    parts.pop()
            for runs, spot in parts:
                taken.append((spot.left() + HALO, spot.top() + HALO, spot.right() - HALO, spot.bottom() - HALO))
                out.append((n, runs, spot, seen))
        return out

    def cut_to_room(self, n: Node, runs: tuple, at: QPointF, heads: list[tuple[str, float, float, float]]) -> tuple:
        """The line under a name as long as no other head is under it: its last parts go first (the context's
        percent, the account), then its words are cut short; nothing when hardly any room is left."""
        while runs:
            spot = self.spot_of(runs, at)[1].adjusted(HALO, HALO, -HALO, -HALO)
            middle, top, bottom = spot.center().x(), spot.top(), spot.bottom()
            half = math.inf  # the room on the nearer side of its middle
            for key, x, y, reach in heads:
                off = max(top - y, y - bottom, 0.0)
                if off < reach and key != n.key:
                    half = min(half, abs(x - middle) - math.sqrt(reach * reach - off * off))
            if half >= spot.width() / 2:
                return runs
            if len(runs) > 1:
                runs = runs[:-1]
                continue
            text, pixels, bold, mono, colour = runs[0]
            metrics = QFontMetricsF(word_font(pixels, bold, mono))
            cut = metrics.elidedText(text, Qt.TextElideMode.ElideRight, 2 * half - 2.0) if half > 0 else ""
            return ((cut, pixels, bold, mono, colour),) if len(cut) >= 5 else ()
        return runs

    def draw_words(self, p: QPainter, spots: list[tuple[Node, tuple, QRectF, float]]) -> None:
        """Each dot's words (word_spots), from the sprites, the halo round them."""
        for _, runs, spot, seen in spots:
            self.put(p, runs, QPointF(spot.center().x(), spot.top() + HALO), seen)

    def footer_words(self) -> str:
        """The foot's words: the dot picked ('shop · api'; a lone session by its title alone), else the hint."""
        chosen = self.space.nodes.get(self.chosen) if self.chosen else None
        if chosen is None:
            return (f"{self.focused} · Esc: all teams · or a click on the ground" if self.focused
                    else "click a team: focus it · double click fits")
        return " · ".join(part for part in (chosen.team, chosen.name) if part)

    def draw_foot(self, p: QPainter) -> None:
        """The key to the shapes on the right; what a click does (or picked) on the left, where it fits."""
        if self.canvas_mode:
            return
        top = self.height() - FOOT
        p.fillRect(QRectF(0, top, self.width(), FOOT), tinted(look.GROUND, 235))
        p.setFont(ui_px(10))
        metrics = p.fontMetrics()
        x, mid = self.width() - 6.0, top + FOOT / 2
        for cli in reversed(CLIS):
            words = CLIS[cli]
            x -= metrics.horizontalAdvance(words)
            p.setPen(QColor(look.DIM))
            p.drawText(QRectF(x, top, 200, FOOT), Qt.AlignmentFlag.AlignVCenter, words)
            faces.head(p, QPointF(x - 8.5, mid), 5.5, cli, look.MUTED, "working", seen=5.5)
            faces.eyes(p, QPointF(x - 8.5, mid), 5.5, "working", seen=5.5)
            x -= 25
        said, room = self.footer_words(), x - 8
        if not self.chosen:
            said = fewer(said, metrics, room)
        if room > 40:
            p.setPen(QColor(look.DIM))
            p.drawText(QRectF(6, top, room, FOOT), Qt.AlignmentFlag.AlignVCenter,
                       metrics.elidedText(said, Qt.TextElideMode.ElideRight, int(room)))

    def layer(self, draw, now: float) -> QPixmap:
        ratio = self.devicePixelRatioF()
        out = QPixmap(QSize(math.ceil(self.width() * ratio), math.ceil(self.height() * ratio)))
        out.setDevicePixelRatio(ratio)
        out.fill(Qt.GlobalColor.transparent)
        p = QPainter(out)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            draw(p, now)
        finally:  # left open, it would end the program with the picture
            p.end()
        return out

    @faces.framed
    def paintEvent(self, event) -> None:
        self.paints += 1
        now = self.now()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        has_flights = bool(self.smoke) or self.flows.seen()
        if self.full:  # reshaping: all of it, each frame
            self.draw_under(p, now)
            self.draw_auras(p, now)
            self.draw_over(p, now)
            self.draw_alive(p, now)
            self.raising.draw(p, now)
            if self.gathering is not None:
                self.gathering.draw(p, now)
            if has_flights:
                self.draw_flights(p, now)
            self.draw_tops(p, now)
            self.draw_bubbles(p, now)
            self.draw_yours(p, now)
            self.raising.draw_dark(p, now)
            return
        ratio = self.devicePixelRatioF()
        if self.cache is None or self.cache[0].devicePixelRatio() != ratio:  # still (messages may fly over it): the picture
            # once, then only where asked; anew on a screen of another scale
            self.cache = tuple(self.layer(draw, now) for draw in (self.draw_under, self.draw_over, self.draw_tops))
        elif self.new_line:
            named = self.labels
            under = self.layer(self.draw_under, now)
            if self.labels == named:
                self.cache = under, *self.cache[1:]
            else:  # a team's name went out of its way: the words under the heads make room for it
                self.cache = under, self.layer(self.draw_over, now), self.layer(self.draw_tops, now)
        self.new_line = False
        area = QRectF(event.rect())
        source = QRectF(area.x() * ratio, area.y() * ratio, area.width() * ratio, area.height() * ratio)
        p.drawPixmap(area, self.cache[0], source)
        wx0, wy0 = self.to_world(area.topLeft())
        wx1, wy1 = self.to_world(area.bottomRight())
        clip_world = QRectF(QPointF(wx0, wy0), QPointF(wx1, wy1)).normalized()
        self.draw_auras(p, now, clip_world)
        p.resetTransform()
        p.drawPixmap(area, self.cache[1], source)
        self.draw_alive(p, now, event.region())
        self.raising.draw(p, now)
        p.resetTransform()
        if has_flights:
            self.draw_flights(p, now)
            p.resetTransform()
            p.setOpacity(1.0)
        p.drawPixmap(area, self.cache[2], source)
        self.draw_bubbles(p, now)
        self.draw_yours(p, now)
        self.raising.draw_dark(p, now)

    # --- the pointer -------------------------------------------------------------------------------------

    def _emit_hover(self, key: str | None) -> None:
        n = self.space.nodes.get(key) if key else None
        if n is not None and n.key != YOU and (n.session or n.team):
            has_rel = bool(n.session) and any(n.session in p for p in self.related_links)
            can_unlink = bool(n.session and (n.team or has_rel))
            team_live = sum(1 for m in self.space.alive() if n.team and m.team == n.team and m.live)
            can_intro = bool(n.team and n.session and team_live >= 2)
            spot = self.to_screen(n.x, n.y)
            if (bubble := self.bubbles.get(n.key)) is not None and bubble.box.top() < spot.y() - 12.0:
                spot.setY(bubble.box.top() + 6.0)  # its actions over its question, not on it
            self.node_hovered.emit(n.team, n.session, spot, n.live,
                                   float(n.context or 0.0), can_unlink, can_intro)
        else:
            self.node_hovered.emit("", "", QPointF(), False, 0.0, False, False)

    def mousePressEvent(self, event) -> None:
        point = event.position()
        self.pressed = self.hand = point
        self.hold_still()
        key = self.node_at(point)
        if event.button() == Qt.MouseButton.LeftButton and event.modifiers() & PICK_MORE:
            named = self.team_at(point) if key is None else None
            if named is not None or (key is not None and key != YOU):
                self.adding = key or f"team:{named}"
                return
            if key is None and event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.frame_from = self.frame_to = point
                return
        if event.button() == Qt.MouseButton.LeftButton and (asker := self.bubble_at(point)) is not None:
            self.answering = asker.key
            return
        self.before_hand = (self.homes_now(), dict(self.pinned_positions))
        team = self.team_at(point) if key is None and event.button() == Qt.MouseButton.LeftButton else None
        if team is not None:  # a team's name: the whole team is dragged by it
            self.carrying = team
            self.hold([n.key for n in self.side(team)], point)
            self._emit_hover(None)
        elif key is not None and event.button() == Qt.MouseButton.LeftButton:
            self.hush_note()
            self.dragging = key
            self._emit_hover(None)
            n = self.space.nodes[key]
            alone = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            if n.session and n.session in self.many and len(self.many) > 1:  # one of those picked: all of them
                self.hold([o.key for o in self.space.alive() if o.session in self.many], point)
            elif n.lead and n.team and not alone and not n.pinned:  # a lead takes its team with it
                self.carrying = n.team
                self.hold([o.key for o in self.side(n.team)], point)
            else:
                self.hold([key], point)
                if not n.team and n.session:
                    self.space.ghost_key = key  # held over another it joins it
        else:
            self.panning = point
            self._emit_hover(None)
        self.wake(physics=False)

    def hold(self, keys: list[str], point: QPointF) -> None:
        """These heads taken hold of: they go with the pointer once it has moved. One pinned stays, unless it is
        the one under it."""
        wx, wy = self.to_world(point)
        nodes = self.space.nodes
        self.held = {k: (nodes[k].x - wx, nodes[k].y - wy) for k in keys if k == self.dragging or not nodes[k].pinned}

    def bring(self, point: QPointF) -> bool:
        """The heads held brought along: False while the pointer has hardly moved (a click)."""
        if self.space.target == 0:
            if self.pressed is not None and math.hypot(point.x() - self.pressed.x(), point.y() - self.pressed.y()) < 4:
                return False
            self.fitting = False  # the view holds still under the pointer
            self.space.target = WAKE
            self.space.wake()
        wx, wy = self.to_world(point)
        for key, (dx, dy) in self.held.items():
            if (n := self.space.nodes.get(key)) is not None:
                n.x, n.y = n.fx, n.fy = wx + dx, wy + dy
                n.bound = None
        return True

    def _find_drop_target(self, src_key: str, point: QPointF) -> str | None:
        """Nearest merge target within 44px screen radius (52px hysteresis while locked) for a lone node."""
        src = self.space.nodes.get(src_key)
        if src is None or src.team or not src.session:
            return None
        best, near = None, 44.0
        for other in self.space.alive():
            if other.key in (src_key, YOU):
                continue
            sp = self.to_screen(other.x, other.y)
            d = math.hypot(sp.x() - point.x(), sp.y() - point.y())
            limit = 52.0 if other.key == self.drop_target else 44.0
            if d <= limit and d < near:
                best, near = other.key, d
        return best

    def mouseMoveEvent(self, event) -> None:
        self._left_while_pill = False
        point = self.hand = event.position()
        self.hold_still()
        if self.adding is not None or self.answering is not None:
            return
        if self.frame_from is not None:
            self.frame_to = point
            self.redraw()
            return
        if self.held:
            if self.bring(point):
                if self.space.ghost_key is not None:
                    self.drop_target = self._find_drop_target(self.space.ghost_key, point)
                self.cache = None
                self.update()
            self.wake(physics=False)
            return
        if self.panning is not None:
            dx, dy = point.x() - self.panning.x(), point.y() - self.panning.y()
            self.panning = point
            self.fitting, self.by_hand = False, True
            self.hold_still()
            self.hush_note()
            for c in (self.cam, self.aim):
                c.x -= dx / self.cam.s
                c.y -= dy / self.cam.s
            self.cache = None
            self.update()
            self.viewport_changed.emit()
            return
        asker = self.bubble_at(point)
        key = asker.key if asker is not None else self.node_at(point)
        if key != self.hovered:
            self.hovered = key
            self._emit_hover(key)
            self.redraw()
        team = self.team_at(point)
        self.follow(key if key is not None or team is None else f"team:{team}", point)
        snail = self.scenes.snail_at(point.x(), point.y()) if key is None and team is None else None  # it is over the links
        pile = self.scenes.pile_at(point.x(), point.y()) if key is None and team is None and snail is None else None
        free = key is None and team is None and snail is None and pile is None
        tied = self.link_at(point) if free else None
        thread = self.thread_at(point) if free and tied is None else None
        if thread != self.thread_over:
            self.thread_over = thread
            self.redraw()
        if pile is not None:  # a click opens the talk with who wrote the first
            sender = self.scenes.known.unread[pile][0].sender
            on_link = (pair(sender, pile),) if sender else ()
        else:
            on_link = (pair(*snail),) if snail is not None else self.talk_at(point) if free and tied is None else ()
        self.hover_talk(on_link or (self.just_talked(key) if asker is None else ()), point, bool(on_link), snail, pile)  # a bubble has its own tip
        self.setCursor(Qt.CursorShape.PointingHandCursor if (key and (key != YOU or self.notes)) or team or tied or on_link
                       else Qt.CursorShape.ArrowCursor)
        tip = (LINK_TIP if tied else look.tip(self.notes_words()) if key == YOU and self.notes else "") if asker is None else look.tip(
            f"It wants your OK for:\n{clip(self.words_of(asker), 300)}\nClick to read it, and to allow or refuse it" if self.wants_ok(asker)
            else f"{question(asker.asks) or 'It asks you something'}\nClick to answer")
        if self.toolTip() != tip:
            self.setToolTip(tip)

    def mouseReleaseEvent(self, event) -> None:
        point = event.position()
        if self.adding is not None:
            adding, self.adding, self.pressed = self.adding, None, None
            self.pick_more(adding)
            return
        if self.frame_from is not None:
            frame, self.frame_from, self.pressed = QRectF(self.frame_from, point).normalized(), None, None
            inside = [n.session for n in sorted(self.space.alive(), key=lambda n: (n.team, not n.lead, n.key))
                      if n.session and n.live and frame.contains(self.to_screen(n.x, n.y))]
            self.pick_together([*self.many, *(sid for sid in inside if sid not in self.many)])
            self.redraw()
            return
        if self.answering is not None:
            key, pressed, self.answering, self.pressed = self.answering, self.pressed, None, None  # the one pressed, not what is there now
            here = key in self.bubbles and key not in self.answered and (
                off_box(point, self.drawn_box(key, self.now())) <= ROUND_IT
                or (pressed is not None and math.dist(point.toTuple(), pressed.toTuple()) <= SHAKE))
            asker = self.space.nodes.get(key) if here else None
            if asker is not None and asker.session:
                self.chosen = asker.key
                self.redraw()
                self.answer_asked.emit(asker.team, asker.session)
            return
        click = self.pressed is not None and math.hypot(point.x() - self.pressed.x(), point.y() - self.pressed.y()) < 4
        merged: tuple[str, str, str, QPoint] | None = None
        pins_updated = False
        if self.held:
            brought, was_ghost = self.space.target > 0, self.space.ghost_key is not None
            self.space.ghost_key = None
            n = self.space.nodes.get(self.dragging) if self.dragging else None
            tgt = self.space.nodes.get(self.drop_target) if self.drop_target else None
            down = {k: (o.x, o.y) for k in self.held if (o := self.space.nodes.get(k)) is not None}
            for k in down:
                self.space.nodes[k].fx = self.space.nodes[k].fy = None
            if not brought:
                if n is not None and n.key == YOU:
                    if self.notes:
                        self.inbox_wanted.emit()
                elif n is not None:
                    self.clicked(n)
                elif n is None and self.carrying is not None:
                    self.focus(self.carrying)
                    self.team_picked.emit(self.carrying)
            elif was_ghost and n is not None and tgt is not None:
                merged = (n.session, tgt.team, tgt.session, self.mapToGlobal(point.toPoint()))
                self.space.wake()
            else:  # they live here now, whoever they were put on a little aside
                self.moved = True
                self.space.put(down)
                for k, at in down.items():
                    o = self.space.nodes[k]
                    if o.pinned and o.session:
                        self.pinned_positions[o.session] = (round(at[0], 1), round(at[1], 1))
                        pins_updated = True
                self.clear_ways()
                self.space.wake()
            self.held, self.dragging, self.drop_target, self.carrying = {}, None, None, None
            self.space.target = 0.0
            if not self.lively():
                self.settle()
            self.cache = None
        elif click and event.button() == Qt.MouseButton.LeftButton and self.on_link and self.talk_over:
            self.chosen, self.left = None, ""
            self.pick_together([])
            self.hush_note()
            self.talk_picked.emit(self.talk_over)
        elif click and event.button() == Qt.MouseButton.LeftButton and self.node_at(point) is None:
            if self.focused is not None or self.spotlight is not None:  # the ground: back to them all
                self.spotlight = None
                self.focus(None)
            self.chosen, self.left = None, ""
            self.pick_together([])
            self.background_clicked.emit()
        held = self.panning is None and not click
        self.panning = self.pressed = None
        self.tell_homes()
        if held:
            self.tell_moved()
        self.wake(physics=False)
        self.update()
        self.viewport_changed.emit()
        if pins_updated:
            self.pins_changed.emit(dict(self.pinned_positions))
        if merged is not None:
            self.drop_merge.emit(*merged)

    # --- several at once, the keys, what a drag moved ----------------------------------------------------

    def pick_together(self, sessions: list[str]) -> None:
        """These sessions picked together: one message goes to them all."""
        if sessions != self.many:
            self.many = sessions
            self.redraw()
            self.many_changed.emit(list(sessions))

    def pick_more(self, key: str) -> None:
        """Shift+click: a dot put with those picked, or taken out again; a team's name, all its open members. The
        dot picked alone before is the first of them."""
        nodes = self.space.nodes
        if key.startswith("team:"):
            sids = [n.session for n in sorted(self.space.alive(), key=lambda n: (not n.lead, n.key))
                    if n.team == key[5:] and n.live and n.session]
        else:
            sids = [nodes[key].session] if key in nodes and nodes[key].session else []
        if not sids:
            return
        many = list(self.many)
        first = nodes.get(self.chosen) if self.chosen and not many else None
        if first is not None and first.session and first.session not in sids:
            many.append(first.session)
        many = [sid for sid in many if sid not in sids] if set(sids) <= set(many) else [
            *many, *(sid for sid in sids if sid not in many)]
        self.pick_together(many)

    def name_of(self, session: str) -> str:
        """A dot's name as it is told in words: 'api (shop)', a lone session's title."""
        n = next((n for n in self.space.alive() if n.session == session), None)
        return "" if n is None else f"{n.name} ({n.team})" if n.team else n.name

    def toward(self, dx: int, dy: int) -> Node | None:
        """The nearest dot that way from the one picked (none picked: the one nearest the middle of the view)."""
        dots = [n for n in self.space.alive() if n.key != YOU]
        here = self.space.nodes.get(self.chosen) if self.chosen else None
        if here is None or here.gone is not None:
            return min(dots, key=lambda n: (math.hypot(n.x - self.cam.x, n.y - self.cam.y), n.key), default=None)
        best, least = None, math.inf
        for n in dots:
            along, aside = (n.x - here.x) * dx + (n.y - here.y) * dy, abs((n.x - here.x) * dy) + abs((n.y - here.y) * dx)
            if n is here or along < 4.0:
                continue
            cost = along + 2.0 * aside + (400.0 if aside > along * 1.5 else 0.0)  # one well off that way: the last resort
            if cost < least:
                best, least = n, cost
        return best

    def step_to(self, dx: int, dy: int, *, more: bool = False) -> None:
        """An arrow key: the next dot that way picked, the Preview with it, the view along when it is out of sight.
        more (Shift): it and the one before are picked together."""
        n = self.toward(dx, dy)
        if n is None:
            return
        if more:
            before = self.space.nodes.get(self.chosen) if self.chosen else None
            many = list(self.many)
            many += [d.session for d in (before, n) if d is not None and d.session and d.session not in many]
            self.pick_together(list(dict.fromkeys(many)))
        else:
            self.pick_together([])
        if self.focused is not None and n.team != self.focused:
            self.focus(n.team or None)
        self.chosen = n.key
        self.keep_in_sight(n)
        self.redraw()
        if n.session or n.team:
            self.picked.emit(n.team, n.session)

    def keep_in_sight(self, n: Node) -> None:
        """The view moved just enough to have a dot and its words in the open sky."""
        left, right = self.hud_margins or (0.0, 0.0)
        s, room = self.aim.s, 60.0
        x = (n.x - self.aim.x) * s + self.width() / 2
        y = (n.y - self.aim.y) * s + self.view_height() / 2
        dx = min(0.0, x - left - room) or max(0.0, x - (self.width() - right - room))
        dy = min(0.0, y - 100.0) or max(0.0, y - (self.view_height() - 120.0))
        if (dx or dy) and not self.fitting:
            self.aim = Camera(self.aim.x + dx / s, self.aim.y + dy / s, s)
            self.cache, self.by_hand = None, True
            self.wake(physics=False)

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ShortcutOverride and event.key() == Qt.Key.Key_Escape and self.many:
            event.accept()  # Esc lets those picked together go first, before the window has it
            return True
        return super().event(event)

    def keyPressEvent(self, event) -> None:
        key, held = event.key(), event.modifiers()
        ctrl = bool(held & Qt.KeyboardModifier.ControlModifier)
        if key in ARROWS and not ctrl and self.canvas_mode:
            self.step_to(*ARROWS[key], more=bool(held & Qt.KeyboardModifier.ShiftModifier))
        elif key == Qt.Key.Key_Home and self.canvas_mode:
            self.fit()
        elif key == Qt.Key.Key_Z and ctrl and self.canvas_mode:
            self.undo_asked.emit()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and ctrl and self.many:
            self.message_asked.emit()
        elif key == Qt.Key.Key_Escape and self.many:
            self.pick_together([])
        else:
            super().keyPressEvent(event)

    def link_at(self, point: QPointF) -> tuple[str, str] | None:
        """The link tied by hand under the pointer."""
        nodes, best, near = self.space.nodes, None, 7.0
        for k, link in self.space.links.items():
            if link.kind != "rel" or link.a not in nodes or link.b not in nodes:
                continue
            a, b = (self.to_screen(nodes[key].x, nodes[key].y) for key in k)
            dx, dy = b.x() - a.x(), b.y() - a.y()
            t = ((point.x() - a.x()) * dx + (point.y() - a.y()) * dy) / max(1.0, dx * dx + dy * dy)
            off = math.hypot(a.x() + dx * t - point.x(), a.y() + dy * t - point.y())
            if 0.0 < t < 1.0 and off < near:
                best, near = k, off
        return best

    def homes_now(self) -> dict[str, Home]:
        return {key: replace(home, order=list(home.order)) for key, home in self.space.homes.items()}

    def tell_moved(self, words: str = "the move") -> None:
        """What a drag moved, as it was before: Ctrl+Z puts it back."""
        homes, pins = self.before_hand
        changed = {key: home for key, home in homes.items() if (now := self.space.homes.get(key)) is not None
                   and math.hypot(now.x - home.x, now.y - home.y) > 0.5}
        pinned = {sid: at for sid, at in pins.items() if self.pinned_positions.get(sid) != at}
        if changed or pinned:
            self.moved_by_hand.emit(words, changed, pinned)

    def put_back(self, homes: dict[str, Home], pins: dict[str, tuple[float, float] | None]) -> None:
        """Homes and pins as they were (a pin that was none: taken out), the rest left as it is."""
        for key in homes.keys() & self.space.homes.keys():
            self.space.homes[key] = homes[key]
        for sid, at in pins.items():
            if at is None:
                self.pinned_positions.pop(sid, None)
            else:
                self.pinned_positions[sid] = at
        for n in self.space.alive():
            at = self.pinned_positions.get(n.session) if n.session else None
            n.pinned = at is not None
            n.bound = at
        self.arrange(force=True)
        self.changed()
        if pins:
            self.pins_changed.emit(dict(self.pinned_positions))

    def clicked(self, n: Node) -> None:
        """A dot clicked: a lead of a team not in focus eases onto its team (its card in the Preview); any
        other member is picked (the Preview follows it, d and H act on it), its team in focus; a lone
        session picked, the focus let go."""
        if n.lead and n.team and n.team != self.focused and n.session:
            self.focus(n.team)
            self.team_picked.emit(n.team)
            return
        self.chosen = n.key
        self.pick_together([])
        self.focus(n.team or None)
        self.picked.emit(n.team, n.session)

    def contextMenuEvent(self, event) -> None:
        pos = QPointF(event.pos())
        asker = self.bubble_at(pos)
        key = asker.key if asker is not None else self.node_at(pos)
        n = self.space.nodes.get(key) if key is not None else None
        if n is not None and key != YOU:
            if n.session:
                self.chosen = n.key
                self.redraw()
                self.menu_asked.emit(n.team, n.session, event.globalPos())
            elif n.team:
                self.focus(n.team)
                self.team_menu_asked.emit(n.team, event.globalPos())
            return
        team = self.team_at(pos) if n is None else None
        if team is not None:
            self.focus(team)
            self.team_menu_asked.emit(team, event.globalPos())
        elif n is None and (tied := self.link_at(pos)) is not None:
            a, b = (self.space.nodes[k].session for k in tied)
            self.link_menu_asked.emit(a, b, event.globalPos())
        elif n is None:
            self.background_menu.emit(event.globalPos())

    def heads_on_screen(self) -> list[QRect]:
        """Every head there is, on the screen."""
        if not self.isVisible():
            return []
        corner = self.mapToGlobal(QPoint(0, 0))
        out = []
        for node in self.space.alive():
            at, r = self.to_screen(node.x, node.y), max(12.0, node.radius * self.cam.s)
            out.append(QRectF(at.x() - r, at.y() - r, 2 * r, 2 * r).toRect().translated(corner))
        return out

    def node_global_rect(self, session_id: str) -> QRect | None:
        """Screen rect centered on the node for session_id (for Bit's jetpack flight in Canvas Mode)."""
        if not self.isVisible() or not session_id:
            return None
        found = next((n for n in self.space.alive() if n.session == session_id), None)
        if found is None:
            return None
        pt = self.to_screen(found.x, found.y)
        r = max(12, round(found.radius * self.cam.s))
        top_left = self.mapToGlobal(QPoint(round(pt.x() - r), round(pt.y() - r)))
        return QRect(top_left, QSize(r * 2, r * 2))

    def round_head(self, team: str, session: str, over: QWidget) -> Ground | None:
        """What is to be seen round a head, in the pixels of a widget over the space: what its menu is to keep clear of."""
        n = self.space.nodes.get(self.hovered) if self.hovered else None
        if n is None or (n.team, n.session) != (team, session):
            n = next((o for o in self.space.alive() if o.team == team and o.session == session), None)
        if n is None:
            return None
        s, now, nodes, away = self.cam.s, self.now(), self.space.nodes, QPointF(self.mapTo(over, QPoint(0, 0)))

        def head(o: Node) -> QRectF:
            at, r = self.to_screen(o.x, o.y), (o.radius + 4.0) * s
            box = QRectF(at.x() - r, at.y() - r, 2 * r, 2 * r)
            if o.live and o.context is not None and o.context >= faces.HALF:  # its bar of context over it
                bar = self.bar_box(o, QPointF(0, 0), o.radius)
                box = box.united(QRectF(at.x() + bar.left() * s, at.y() + bar.top() * s, bar.width() * s, bar.height() * s))
            return box

        lit = self.neighbours(n.key)
        crowd = self.in_crowd(n.key)
        # In a crowd its own team is what counts, and a face twice as much as words: the rest is dim then
        seen = {o.key for o in self.space.alive() if not crowd or o.team == n.team or o.key in lit}
        own, words, others = [head(n)], [], [head(o) for o in self.space.alive() if o.key != n.key and o.key in seen] * (2 if crowd else 1)
        says = ""
        for o, runs, spot, _seen in self.word_spots(now, list(self.space.alive()), lit):
            if o.key in seen:
                (words if o.key == n.key else others).append(spot)
            if o.key == n.key:
                says += " ".join(run[0] for run in runs) + " "
        others += self.labels.values()
        for key, bubble in self.bubbles.items():
            (own if key == n.key else others).append(bubble.box)
        ways, shown = [], self.lines()[1]
        for link in self.space.live_links():
            if link.kind == "kin" or (link.kind in SAID and (link.a, link.b) not in shown):
                continue  # not drawn
            path = self._link_path(link, nodes[link.a], nodes[link.b])
            many = max(2, round(path.length() * s / (3 * LINK_STEP if crowd else LINK_STEP)))  # there it is the faces that count
            spots = (path.pointAtPercent(i / many) for i in range(1, many))
            ways += [self.to_screen(spot.x(), spot.y()) + away for spot in spots]
        mine = boxed(own).translated(away)
        return Ground(mine, boxed(words).translated(away) if words else QRectF(mine.center(), QSizeF(1.0, 1.0)),
                      [box.translated(away) for box in others], ways,
                      told=n.live and (n.state not in SAID_STATES or bool(n.activity)), asks=n.live and n.state in ("needs", "asks"), says=says,
                      crowd=crowd, faces=[head(o).translated(away) for o in self.space.alive() if o.key != n.key] if crowd else [])

    def words_now(self) -> list[QRectF]:
        """What there is to read in the space, in this widget's pixels: the words, the teams' names and the questions where
        they were drawn last, moved with the view, and the heads' bars. said_at is another list each time they are drawn
        anew."""
        cam, was, full = self.cam, self.said_cam, []
        for box in (*self.said_at, *self.labels.values(), *(bubble.reach() for bubble in self.bubbles.values())):
            at = box.center()
            x, y = was.x + (at.x() - self.width() / 2) / was.s, was.y + (at.y() - self.view_height() / 2) / was.s
            full.append(box.translated((x - cam.x) * cam.s + self.width() / 2 - at.x(),
                                       (y - cam.y) * cam.s + self.view_height() / 2 - at.y()))
        for n in self.space.alive():
            if n.live and n.context is not None and n.context >= faces.HALF:
                at, bar = self.to_screen(n.x, n.y), self.bar_box(n, QPointF(0, 0), n.radius)
                full.append(QRectF(at.x() + bar.left() * cam.s, at.y() + bar.top() * cam.s, bar.width() * cam.s, bar.height() * cam.s))
        return full

    def taken_now(self) -> list[QRectF]:
        """All that stands in the space: what there is to read (words_now) and every head."""
        full = self.words_now()
        for n in self.space.alive():
            at, r = self.to_screen(n.x, n.y), (n.radius + 5.0) * self.cam.s
            full.append(QRectF(at.x() - r, at.y() - r, 2 * r, 2 * r))
        return full

    def spot_beside(self, session: str, size: QSize, taken: Collection[QRect] = ()) -> QRect | None:
        """A free place of this size close by a session's head, on the screen, for a guest (Bit): off every head,
        their words and bars, the teams' names, the questions and what else is taken (panels, on the screen too). Its
        last place is kept while free. None: the session is not in sight, or there is no room by it. Cheap: ask again
        as the view moves (viewport_changed) and now and then, for the others move too."""
        n = next((n for n in self.space.alive() if n.session == session), None) if session and self.isVisible() else None
        if n is None:
            return None
        s, spot, sky = self.cam.s, self.to_screen(n.x, n.y), self.open_sky()
        if not sky.contains(spot):
            return None
        full = self.taken_now()
        full += [QRectF(QPointF(self.mapFromGlobal(box.topLeft())), QSizeF(box.size())) for box in taken]
        w, h, reach = size.width(), size.height(), (n.radius + 5.0) * s
        places = [QRectF(spot.x() + dx * (reach + off + w / 2) - w / 2, spot.y() + dy * (reach + off + h / 2) - h / 2, w, h)
                  for off in GUEST_LIFTS for dx, dy in GUEST_WAYS]
        ways = list(range(len(places)))
        if self.guest[0] == session:
            ways.insert(0, self.guest[1])
        for way in ways:
            box = places[way]
            if sky.contains(box) and not any(box.intersects(other) for other in full):
                self.guest = session, way
                return QRect(self.mapToGlobal(box.topLeft().toPoint()), size)
        return None

    def cluster_ledges(self, window: QWidget) -> list[tuple[str, QRect, int, tuple[int, int]]]:
        """Floating spatial ledges over visible team labels so Bit can jetpack onto clusters in Canvas Mode."""
        if not self.isVisible() or not self.canvas_mode:
            return []
        out: list[tuple[str, QRect, int, tuple[int, int]]] = []
        for team, rect in self.labels.items():
            if rect.width() < 28:
                continue
            tl = self.mapTo(window, QPoint(round(rect.left()), round(rect.top())))
            w = max(68, round(rect.width()))
            cx = tl.x() + round(rect.width() / 2)
            box = QRect(cx - w // 2, tl.y(), w, max(16, round(rect.height())))
            if box.top() > 56 and box.bottom() < window.height() - 70:
                out.append((f"cluster-{team}", box, box.top(), (box.left(), box.right() + 1)))
        return out

    def zoom_percent(self) -> int:
        return max(20, min(400, round(self.aim.s * 100)))

    def zoom_by(self, factor: float) -> None:
        s = max(0.2, min(4.0, self.aim.s * factor))
        self.fitting, self.by_hand = False, True
        self.aim = Camera(self.aim.x, self.aim.y, s)
        self.cache = None
        self.wake(physics=False)
        self.update()
        self.tell_zoom()
        self.viewport_changed.emit()

    def pan_to_world(self, wx: float, wy: float) -> None:
        """Jump/pan camera centre directly to world coordinates (used by MinimapHud)."""
        self.fitting, self.by_hand = False, True
        self.cam.x, self.cam.y = wx, wy  # the same one: the heads are seen through it
        self.aim = Camera(wx, wy, self.aim.s)
        self.cache = None
        self.wake(physics=False)
        self.update()
        self.viewport_changed.emit()

    def minimap_data(self) -> tuple[list[tuple[float, float, str, bool]], QRectF, QRectF] | None:
        """Snapshot for MinimapHud: (points[(x, y, colour, live)], world_bounds, viewport_world_rect)."""
        alive = [n for n in self.space.alive() if n.key != YOU]
        if not alive or self.width() <= 0 or self.view_height() <= 0:
            return None
        pts = [(n.x, n.y, self.colour_of(n), n.live) for n in alive]
        min_x = min(x for x, _, _, _ in pts) - 48.0
        max_x = max(x for x, _, _, _ in pts) + 48.0
        min_y = min(y for _, y, _, _ in pts) - 48.0
        max_y = max(y for _, y, _, _ in pts) + 48.0
        vw = self.width() / max(0.15, self.cam.s)
        vh = self.view_height() / max(0.15, self.cam.s)
        view = QRectF(self.cam.x - vw / 2.0, self.cam.y - vh / 2.0, vw, vh)
        bounds = QRectF(min_x, min_y, max(1.0, max_x - min_x), max(1.0, max_y - min_y))
        return pts, bounds, view

    def focus_session(self, session_id: str) -> bool:
        """Select a node by session_id and gently pan/focus onto its team (or fit for a lone session)."""
        found = next((n for n in self.space.alive() if n.session == session_id), None)
        if found is None:
            return False
        self.chosen = found.key
        self.focus(found.team or None)
        self.redraw()
        return True

    def mouseDoubleClickEvent(self, event) -> None:
        if self.node_at(event.position()) is None:
            self.fit()

    @staticmethod
    def _cursor_on_action_pill() -> bool:
        w = QApplication.widgetAt(QCursor.pos())
        while w is not None:
            if w.objectName() == "canvas-node-action-pill":
                return True
            w = w.parentWidget()
        return False

    def set_pill_hovered(self, on: bool) -> None:
        """Keep the hovered node highlight ring active while the pointer interacts with NodeActionPill."""
        on = bool(on)
        if self._pill_hovered == on:
            return
        self._pill_hovered = on
        if not on and self._left_while_pill and self.hovered is not None and self.dragging is None:
            self._left_while_pill = False
            self.hovered = None
            self.lines_go()
            self._emit_hover(None)
            self.redraw()

    def enterEvent(self, event) -> None:
        self._left_while_pill = False
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        if self._pill_hovered or self._cursor_on_action_pill():
            self._left_while_pill = True
            return
        self._left_while_pill = False
        self.hand = None
        self.hold_still()
        self.hover_talk((), QPointF())
        self.lines_go()
        if self.hovered is not None and self.dragging is None:
            self.hovered = None
            self._emit_hover(None)
            self.redraw()

    def wheelEvent(self, event) -> None:
        self.hush_note()
        point = event.position()
        wx, wy = self.to_world(point)
        s = max(0.2, min(4.0, self.aim.s * 1.0015 ** event.angleDelta().y()))
        self.fitting, self.by_hand = False, True
        self.aim = Camera(wx - (point.x() - self.width() / 2) / s, wy - (point.y() - self.view_height() / 2) / s, s)
        self.cache = None
        self.wake(physics=False)
        self.update()
        self.tell_zoom()
        self.viewport_changed.emit()

    def fit(self) -> None:
        """Every team in view again (a double click on the ground): any focus or spotlight let go."""
        self.focused, self.left = None, ""
        self.spotlight = None
        self.fitting = self.by_hand = True
        if self.space.alive():
            self.aim_fit()
        self.redraw()
        self.viewport_changed.emit()


def boxes_round(nodes: list[Node], s: float) -> tuple[float, float, float, float]:
    """What these heads and their words take at this zoom, in the world's units: left, top, right, bottom. The words are
    never scaled, so under 1.0 they reach farther there than their boxes say; so far out that there are none, the heads
    alone."""
    top = min(n.y - (n.over_at(s) if n.team else n.radius_at(s)) for n in nodes) - FIT_PAD
    if s <= NO_NAMES:
        return (min(n.x - n.radius_at(s) for n in nodes) - FIT_PAD, top,
                max(n.x + n.radius_at(s) for n in nodes) + FIT_PAD, max(n.y + n.radius_at(s) for n in nodes) + FIT_PAD)
    words = 1.0 / min(1.0, max(0.2, s))
    return (min(n.x - n.half * words for n in nodes) - FIT_PAD, top,
            max(n.x + n.half * words for n in nodes) + FIT_PAD,
            max(n.y + n.radius_at(s) + n.under * words for n in nodes) + FIT_PAD)


def fewer(said: str, metrics, room: float) -> str:
    """Hints set apart by dots, as many as there is room for: one less, not half of one (the first always)."""
    while metrics.horizontalAdvance(said) > room and " · " in said:
        said = said.rpartition(" · ")[0]
    return said


# --- the dashboard's teams, told to the space ------------------------------------------------------------


class Talks:
    """The space's links as messages make them: the wires inside each team with who said the last word and when,
    and those between teams. A team's list is read again only when it grew."""

    def __init__(self) -> None:
        self.read: dict[str, tuple[tuple, dict[tuple[str, str], tuple[float, str]]]] = {}
        self.across: tuple[tuple, dict[tuple[str, str], Wire]] = ((), {})

    def wires(self, snap: DashSnapshot, members: list[Member],
              links: Mapping[tuple[str, str], tuple[str, int]]) -> dict[tuple[str, str], Wire]:
        opened: dict[str, set[str]] = {}
        for m in members:
            opened.setdefault(m.team, set()).add(m.name)
        last: dict[tuple[str, str], tuple[float, str]] = {}
        shorts = []
        for team, _, said in said_in(snap):
            here = opened.get(team, set())
            short = (team, len(said), said[-1].at if said else None, said[-1].text if said else "", frozenset(here))
            shorts.append(short)
            if self.read.get(team, ((),))[0] != short:
                self.read[team] = (short, self.last_of(team, said, here))
            last |= self.read[team][1]
        alone = getattr(snap, "lone_said", None) or []
        shorts.append(("", len(alone), alone[-1].at if alone else None, alone[-1].text if alone else "", frozenset()))
        for gone in set(self.read) - set(snap.team_states):
            del self.read[gone]
        seen = (*shorts, frozenset((m.key, m.name, m.live) for m in members))
        if self.across[0] != seen:
            self.across = (seen, cross_wires(snap, members))
        out = {k: Wire(kind, count, *last.get(k, (0.0, ""))) for k, (kind, count) in links.items()}
        return self.across[1] | out

    @staticmethod
    def last_of(team: str, said: list, opened: set[str]) -> dict[tuple[str, str], tuple[float, str]]:
        out: dict[tuple[str, str], tuple[float, str]] = {}
        for m in said:
            a = key_of(team, m.sender, opened)
            if a is None:
                continue
            to = [f"{team}/{name}" for name in opened] if m.receiver in EVERYONE else [key_of(team, m.receiver, opened)]
            for b in to:
                if b is not None and b != a:
                    k = pair(a, b)
                    out[k] = max(out.get(k, (0.0, "")), (m.at.timestamp(), a))
        return out


def lone_state(tone: str) -> str:
    """A session's state in the space, by its row's tone: needs you (a permission) rings red; one that waits for
    you after its turn is at rest (a lone one tied to you); a background command or background session shows as
    cyan 'aside' so it stands out clearly from idle nodes."""
    if tone.startswith("your-turn!"):
        return "needs"
    if tone == "your-turn":
        return "waiting"
    if tone == "working":
        return "working"
    if tone == "aside":
        return "aside"
    return "stopped" if tone.startswith("to-continue") else "idle"


def _aside_activity(session) -> str:
    """Compact cyan subtitle for a node running a background command."""
    aside = getattr(session, "aside", None) if session is not None else None
    if aside:
        first = str(aside[0]).strip()
        if first:
            return f"bg: {clip(first, 22)}"
    return "bg command"


def doing(session: Session) -> str:
    """What one at work does, as its CLI words it: 'Edit auth.ts'; 'quiet · 12m' for one that wrote nothing for a while."""
    if VM.gone_quiet(session):
        return f"quiet · {VM.ago(session.last_active)}"
    return clip(str(session.last_action or "").strip(), 28)


def needs_words(label: str) -> str:
    """What one that needs you needs, as the table's column says it ('needs your OK')."""
    return label.lstrip("●▲◐✓‖○×!? ").strip()


def off_box(point: QPointF, box: QRectF) -> float:
    """How far a point is from a box; 0 in it."""
    return math.hypot(clamp_to(point.x(), box.left(), box.right()) - point.x(), clamp_to(point.y(), box.top(), box.bottom()) - point.y())


def clamp_to(x: float, low: float, high: float) -> float:
    return max(low, min(high, x))


def clip(words: str, most: int) -> str:
    return words if len(words) <= most else words[:most - 1].rstrip() + "…"


def _account_info(
    session, profiles: list[accounts.ClaudeProfile] | None,
) -> tuple[str, str, list[accounts.ClaudeProfile] | None]:
    """Resolve (account_name, account_color, cached_profiles) for a session, lazy-loading profiles once."""
    acct = str(getattr(session, "account", "") or "").strip() if session is not None else ""
    if not acct:
        return "", "", profiles
    if profiles is None:
        profiles = accounts.claude_profiles()
    prof = accounts.profile_for_name(acct, profiles)
    col = prof.color if prof is not None and prof.color else ""
    return acct, col, profiles


def lone_of(snap: DashSnapshot, *, include_recent: bool = False,
            recent_limit: int = 12,
            profiles: list[accounts.ClaudeProfile] | None = None) -> tuple[list[Member], dict[tuple[str, str], tuple[str, int]]]:
    """Lone sessions (no team, not hidden) as space nodes. Classic dock shows open ones alone; Canvas Space
    can also display actionable & recent sessions so the spatial universe stays rich and navigable."""
    members: list[Member] = []
    links: dict[tuple[str, str], tuple[str, int]] = {}
    recent_added = 0
    for view in snap.view.sessions:
        if view.team is not None or view.hidden:
            continue
        if not view.open:
            if not include_recent or recent_added >= recent_limit:
                continue
            recent_added += 1
        session = snap.sessions.get(view.id)
        model = session.model if session is not None and session.model and not session.model.startswith("<") else ""
        fell = session is not None and bool(session.fell_back) and session.exit is Exit.RUNNING
        effort = VM.effort_of(session, False) if session is not None else ""
        told = VM.MemberView("", False, "", view.id, view.state, view.label, view.tone, cli=view.cli, model=model,
                             effort=effort)
        if view.open:
            asks = getattr(view, "asks", "")
            st = "asks" if asks else lone_state(view.tone)
            sub = VM.model_words(told) + (" ↓" if fell else "")
            sub_col = look.AMBER if fell else look.TEXT
            label = clip(view.title or view.project or "(no title yet)", LONE_MOST)
        else:
            asks = ""
            st = "stopped" if view.tone.startswith("to-continue") else "idle"
            short_st = view.label.lstrip("●▲◐✓‖○×? ").strip()
            if view.tone.startswith("to-continue"):
                sub = short_st
                sub_col = look.AMBER
            else:
                last_at = getattr(session, "last_active", None)
                age = VM.ago(last_at) if last_at else ""
                sub = f"closed · {age}" if age else "closed"
                sub_col = look.MUTED
            label = clip(view.project or view.title or "(no title yet)", LONE_MOST)
        if view.open and st == "aside":
            act = _aside_activity(session)
        elif st in ("needs", "asks"):
            act = needs_words(view.label) if st == "needs" else "" if question(asks) else NO_WORDS
        elif view.open and st == "working" and session is not None:
            act = doing(session)
        else:
            act = ""
        ctx = getattr(view, "context", None) if view.open else None
        acct, acct_col, profiles = _account_info(session, profiles)
        member = Member("", label, False, st, view.cli, sub, sub_col, view.id, view.project or "",
                        live=view.open, context=ctx, activity=act, account=acct, account_color=acct_col,
                        mark=mark_of(view.label, view.tone), asks=asks,
                        since=getattr(session, "since", None) if view.open and st in WANTS else None)
        members.append(member)
        if view.open and view.tone.startswith("your-turn"):
            links[pair(member.key, YOU)] = ("you", 0)
    return members, links


def members_of(snap: DashSnapshot, *, include_recent: bool = False) -> tuple[list[Member], dict[tuple[str, str], tuple[str, int]]]:
    """Each open member of every team (as the table says its model), and the wires: two members who
    talked (bus), a member and you; then the lone sessions (lone_of)."""
    members: list[Member] = []
    links: dict[tuple[str, str], tuple[str, int]] = {}
    profiles: list[accounts.ClaudeProfile] | None = None
    for view in snap.view.teams:
        opened: set[str] = set()
        for m in view.members:
            state = standing(m)
            if state == "closed":
                if not include_recent:
                    continue
                opened.add(m.name)
                if not m.session:
                    members.append(Member(view.name, m.name, m.lead and not view.peers, "idle", m.cli,
                                          "not started", look.MUTED, "", getattr(view, "project", "") or "",
                                          live=False))
                    continue
                sess = snap.sessions.get(m.session)
                last_at = getattr(sess, "last_active", None) if sess is not None else None
                age = VM.ago(last_at) if last_at else ""
                words = f"closed · {age}" if age else "closed"
                acct, acct_col, profiles = _account_info(sess, profiles)
                members.append(Member(view.name, m.name, m.lead and not view.peers, "idle", m.cli, words,
                                      look.MUTED, m.session, getattr(view, "project", "") or "", live=False,
                                      account=acct, account_color=acct_col))
                continue
            opened.add(m.name)
            sess = snap.sessions.get(m.session) if m.session else None
            live = (sess.exit is Exit.RUNNING) if sess is not None else (state != "stopped")
            words = VM.model_words(m) + (" ↓" if m.fell_back else "")
            if not live and m.label:
                short_st = m.label.lstrip("●▲◐✓‖○×? ").strip()
                words = short_st or words
            sub_col = look.AMBER if (m.fell_back or (not live and state == "stopped")) else (look.TEXT if live else look.MUTED)
            node_state = STATES[state]
            if live and node_state == "idle" and (
                m.tone == "aside" or m.state == "shell" or bool(getattr(sess, "aside", None))
            ):
                node_state = "aside"
            if live and node_state == "aside":
                act = _aside_activity(sess)
            elif node_state in ("needs", "asks"):
                act = needs_words(m.label) if node_state == "needs" else "" if question(m.asks) else NO_WORDS
            elif live and node_state == "working" and sess is not None:
                act = doing(sess)
            else:
                act = ""
            ctx = getattr(m, "context", None) if live else None
            acct, acct_col, profiles = _account_info(sess, profiles)
            members.append(Member(view.name, m.name, m.lead and not view.peers, node_state, m.cli, words,
                                  sub_col, m.session or "", getattr(view, "project", "") or "", live=live,
                                  context=ctx, activity=act, account=acct, account_color=acct_col,
                                  mark=mark_of(m.label, m.tone),
                                  asks=m.asks if node_state == "asks" else "",
                                  since=getattr(sess, "since", None) if live and node_state in WANTS else None))
        for (x, y), count in pairs_of(view).items():
            a, b = key_of(view.name, x, opened), key_of(view.name, y, opened)
            if a is None or b is None or a == b:
                continue
            links[pair(a, b)] = ("you" if YOU in (a, b) else "bus", count)
    lone, ties = lone_of(snap, include_recent=include_recent, profiles=profiles)
    return members + lone, links | ties


def rosters_of(snap: DashSnapshot) -> dict[str, tuple[str, list[str]]]:
    """Each team's whole roster, open or not, and when the team was made."""
    out = {}
    for view in snap.view.teams:
        state = snap.team_states.get(view.name)
        out[view.name] = (str(getattr(getattr(state, "team", None), "created", "") or ""), [m.name for m in view.members])
    return out


class TeamsSpace(QWidget):
    """The Teams panel: the graph space, and the Teams cards in its place while it is too narrow for it."""

    faces_worn = Signal(object)  # faces(), after each set
    told = Signal(str, str)  # a message just said: the session it is from ('' for you), the one it is to

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.setObjectName("teamsspace")
        self.space = GraphSpace()
        self.cards = TeamsPanel(accent)
        self.teams, self.none = self.cards.teams, self.cards.none
        self.narrow = NARROW
        self.include_recent = False
        self.messages = Messages()
        self.answers = Answers()
        self.permits: Callable[[], Mapping[str, str]] = dict  # what your OK can be given for from here, by session
        self.talks = Talks()
        self.snap: DashSnapshot | None = None
        self.fed: DashSnapshot | None = None  # the snapshot the cards were set with last (fed while shown)
        self.stack = QStackedLayout(self)
        self.stack.setContentsMargins(0, 0, 0, 0)
        self.stack.addWidget(self.space)
        self.stack.addWidget(self.cards)
        self.tune_button: QWidget | None = None
        self.tuner: TunePopover | None = None

    def add_tuning(self, head) -> None:
        """The settings' gear in the panel's head (dockhead.add_button), right of its other buttons."""
        self.tune_button = head.add_button(BUTTON_WORDS, BUTTON_TIP, self.open_tuning)
        head_button(self.tune_button)

    def open_tuning(self) -> None:
        """The settings' popover under the gear (the space follows each slider; saved when it closes)."""
        if self.tuner is None:
            self.tuner = TunePopover(self, self.space.space.tuning)
            self.tuner.changed.connect(self.space.tune)
        self.tuner.open_under(self.tune_button or self)

    def count(self) -> int:
        return len(self.snap.view.teams) if self.snap is not None else 0

    def lone(self) -> int:
        """The open lone sessions in the space."""
        return sum(1 for n in self.space.space.alive() if n.key.startswith("/"))

    def count_words(self) -> str:
        """The panel head's count: '6', or '6 teams · 4 lone' with lone sessions in the space too; '' for none."""
        teams, lone = self.count(), self.lone()
        if not lone:
            return str(teams) if teams else ""
        return f"{teams} {'team' if teams == 1 else 'teams'} · {lone} lone" if teams else f"{lone} lone"

    def set_include_recent(self, on: bool) -> None:
        if self.include_recent != on:
            self.include_recent = on
            if self.snap is not None:
                self.set(self.snap)

    def set(self, snap: DashSnapshot) -> None:
        self.snap = snap
        members, links = members_of(snap, include_recent=self.include_recent)
        teams = {name: teamtints.CHOSEN.of(name, state.team.created) for name, state in snap.team_states.items()}
        self.space.pick_tints({name: tint for name, tint in teams.items() if tint})
        self.space.set_permits(self.permits())
        self.space.set_members(self.answers.shown(members), self.talks.wires(snap, members, links), len(snap.view.teams),
                               rosters_of(snap))
        self.space.set_talk(partial(between, snap, members))
        unread = waiting_letters(snap, members)
        self.space.set_mail({key: len(letters) for key, letters in unread.items()} | self.space.notes_count())
        notes = self.space.notes_new()
        if self.space.notes:
            unread[YOU] = self.space.notes_unread()
        self.space.scenes.know(self.known(snap, members, unread))
        nodes, listed = self.space.space.nodes, {m.key for m in members}
        leaving = [Member(n.team, n.name, n.lead, session=n.session, project=n.project, live=False) for n in nodes.values()
                   if n.gone is not None and n.key != YOU and n.key not in listed]  # a last word, and closed: seen while its head shrinks
        sessions = {n.key: n.session for n in nodes.values()}
        for said in self.messages.said(snap, members + leaving):
            if said.b != YOU or all(said.a != note.a for note in notes):  # else its note says it
                self.space.send(said.a, said.b, said)
            self.told.emit(sessions.get(said.a, ""), sessions.get(said.b, ""))
        self.space.notes_leave(notes)
        for said in self.answers.new(snap, members):
            self.space.answer(said.key, said.kind, said.words)
        self.none.setVisible(not snap.view.teams)
        self.faces_worn.emit(self.faces())
        if self.cards_shown():
            self.feed_cards()

    def known(self, snap: DashSnapshot, members: list[Member], unread: dict[str, list[Unread]]) -> Known:
        """What the scenes at the heads tell of (pixelheads)."""
        lifts, rested = {}, {}
        for m in members:
            session = snap.sessions.get(m.session) if m.live and m.session else None
            if session is None:
                continue
            if m.state == "stopped" and session.resets is not None:
                lifts[m.key] = session.resets.timestamp()
            elif m.state == "idle":
                rested[m.key] = (session.since or session.last_active).timestamp()
        return Known(unread, lifts, rested, open_questions(self.messages), fresh_teams(snap), dict(self.messages.written))

    def faces(self) -> list[Face]:
        """The open sessions as they stand in the space, for the projects' lines (rail.py): a team's together, its lead
        first, then the lone ones."""
        shown = sorted((n for n in self.space.space.alive() if n.live and n.session), key=lambda n: (not n.team, n.team, not n.lead))
        return [Face(n.session, n.team, n.name, n.cli, n.state, self.space.colour_of(n), n.lead) for n in shown]

    def answered_here(self, session: str, words: str) -> None:
        """A session has the answer you gave it in this window (spacebubble): at work at once, your tick into its bubble."""
        n = next((n for n in self.space.space.alive() if n.session == session), None)
        if n is None or self.snap is None:
            return
        self.answers.mine(session, n.asks)
        key = n.key
        self.set(self.snap)
        self.space.answer(key, "answer", words)

    def permitted_here(self, session: str, allowed: bool, words: str = "") -> None:
        """You allowed or refused what a session wanted, in this window (permitcard): its tick or cross goes to it."""
        n = next((n for n in self.space.space.alive() if n.session == session), None)
        if n is None or self.snap is None:
            return
        self.answers.mine_permit(session, n.since, stops=not allowed and not words)
        self.set(self.snap)
        self.space.answer(n.key, "given" if allowed else "refused", words)

    def feed_cards(self) -> None:
        if self.snap is not None and self.fed is not self.snap:
            self.fed = self.snap
            self.cards.set(self.snap, self.space.tints)

    def cards_shown(self) -> bool:
        return self.stack.currentWidget() is self.cards

    def choose(self) -> None:
        """The cards while the panel is narrower or lower than the space can be read at, else the space."""
        narrow = self.width() < self.narrow.width() or self.height() < self.narrow.height()
        if narrow and not self.cards_shown():
            self.feed_cards()
            self.stack.setCurrentWidget(self.cards)
        elif not narrow and self.cards_shown():
            self.stack.setCurrentWidget(self.space)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.choose()

    def set_motion(self, mode: str) -> None:
        self.teams.set_motion(mode)
        self.space.set_motion(mode)

    def set_search_matches(self, matched: set[str] | None) -> None:
        self.space.set_search_matches(matched)
