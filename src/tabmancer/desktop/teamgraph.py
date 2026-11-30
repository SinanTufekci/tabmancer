"""The team as a picture that moves (the Orbit): the team widget of `tabmancer desktop`.

The lead in the middle, the members round it in the order whose wires cross least: a straight wire
from the lead to each member it talked with, an arc round the outside between two members, thicker
the more it carried. Each member is a ring in its own colour with its initial inside, and its name,
state and model under it on a dark backing, never past the picture's edge. A new message flies along
its wire from the sender to the receiver (a comet), the receiver ripples when it lands, and the wire
glows in the sender's colour, then fades; the line at the foot says the latest message, who to whom
and its words. In the wide picture its first words ride along too, and what it said shows over the
receiver for a moment (a bubble). Working members breathe a blue glow, a member that needs you pulses
red, one at a limit has an amber ring, one at rest is quiet, a closed one dim. A member that joins
grows in where it belongs while the others make room; one that leaves shrinks away. Hover says the
words; a click asks for the member's tab and a right-click for its actions, which the window holding
the widget answers (signals).

Motion (config.json "motion", the windows' View menu): full; calm, fewer moves (a message still
travels, as a plain dot; nothing breathes, ripples or grows, a bubble just shows), also whenever Bit
is calm (b); off, nothing moves (a message lights its wire for a moment, no bubble). The same facts in
each.

Nothing runs while nothing moves: one clock ticks 60 times a second while a message flies, a wire
fades or a member comes or goes, and stops after. Breathing, the one lasting move, ticks 30 times a
second and draws only the members that breathe over a still picture of the rest, and not at all while
the window is hidden or minimized. Both clocks are precise timers (Windows' default one ticks in
steps of about 15.6 ms: a message moved in uneven jumps). A wire lit, or a bubble shown, in calm or off
goes with one more paint. Which messages fly is the dashboard's rule (viewmodel.new_flights): none on
the first look, then each new one.

On a canvas (canvas=(width, height): the Preview's) it is laid out at that size and drawn scaled whole, its
words too, to the width it is given: never under FLOOR (a narrower panel scrolls sideways), never over
MOST_SCALE (a wider one has it in the middle), and as high as its width asks (heightForWidth).
"""

from __future__ import annotations

import functools
import math
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from itertools import permutations

from PySide6.QtCore import QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QFont,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
    QWindow,
)
from PySide6.QtWidgets import QMenu, QSizePolicy, QToolTip, QWidget

from .. import teams, teamwords
from .. import viewmodel as VM
from ..config import merge_json, read_json
from . import look
from .widgets import tone_colour

MOTIONS = {"full": "Full motion", "calm": "Calm: fewer moves", "off": "No motion"}
FLY_SECONDS = 1.2  # a message on its way (the terminal's cells take VM.FLIGHT_SECONDS; pixels move faster)
STAGGER = 0.35  # messages read in one poll leave one after another
MOST_FLYING = 6  # a burst read at once (after a sleep): its newest fly, the rest only count on their wires
GLOW_SECONDS = 1.6  # a wire's glow fading after its message lands
LIT_SECONDS = 2.0  # calm and off: a wire lit, then not
RIPPLE_SECONDS = 0.7
BUBBLE_SECONDS = 1.5  # what a message said, over its receiver once it lands (the wide picture)
CAPTION_FADE = 0.25  # the line at the foot: the older message's words fading out as the newer's come in
HINT = "click: its tab · right-click: its actions"  # under a member's words (the monitor's)
MOVE_SECONDS = 0.5  # members making room, growing in, shrinking away
FRAME_MS = 16  # 60 a second while something flies (a precise timer)
BREATH_MS = 33  # 30 a second, only the members that breathe
BREATH_PERIOD = 2.4
NEEDS_PERIOD = 1.3
YOU = "you"  # the node your messages (and tabmancer's prompts) come from
WIRE = "#2e2e2e"
QUIET = "#0e0e0e"  # a closed member's inside, and one leaving
FLOOR = 0.85  # on a canvas: drawn no smaller than this (a narrower panel scrolls sideways)
MOST_SCALE = 1.5  # and no larger (a wider one has it in the middle)
MOST_ORDERED = 6  # members round the lead: up to this many are put in the order whose wires cross least


def saved_motion() -> str:
    """The motion picked in the View menu (config.json), full when none was."""
    saved = read_json("config.json")
    mode = saved.get("motion") if isinstance(saved, dict) else None
    return mode if mode in MOTIONS else "full"


def motion() -> str:
    """How much moves: the picked motion, calm at most while Bit is calm (b in the dashboard)."""
    saved = read_json("config.json")
    mode = saved_motion()
    if mode == "full" and isinstance(saved, dict) and saved.get("mascot") == "calm":
        return "calm"
    return mode


def save_motion(mode: str) -> bool:
    return merge_json("config.json", motion=mode)


class MotionMenu(QObject):
    """View ▸ Reduce motion in a window's menu: full, calm or off, saved for every window; the one picked
    ticked, and what Bit's calm does to full said. changed is sent after a pick (a signal: a kept callback
    would hold its window in a cycle, closed yet alive till the cycle collector came by)."""

    changed = Signal()

    def __init__(self, owner: QWidget, menu: QMenu) -> None:
        super().__init__(owner)
        self.group = QActionGroup(owner)
        for mode, words in MOTIONS.items():
            made = QAction(words, owner)
            made.setCheckable(True)
            made.setData(mode)
            self.group.addAction(made)
            menu.addAction(made)
        self.group.triggered.connect(self.pick)
        menu.aboutToShow.connect(self.show)
        self.show()

    def show(self) -> None:
        saved = saved_motion()
        for action in self.group.actions():
            mode = str(action.data())
            action.setChecked(mode == saved)
            words = MOTIONS[mode]
            if mode == "full" and saved == "full" and motion() == "calm":
                words += " (calm while Bit is calm: b in the dashboard)"
            action.setText(words)

    def pick(self, action: QAction) -> None:
        save_motion(str(action.data()))
        self.changed.emit()
        self.show()


def clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def ease(x: float) -> float:
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_out(x: float) -> float:
    return 1 - (1 - clamp(x)) ** 3


def tinted(colour: str, alpha: float) -> QColor:
    out = QColor(colour)
    out.setAlpha(max(0, min(255, int(alpha))))
    return out


def mixed(colour: str, toward: str, share: float) -> QColor:
    """colour moved share of the way toward another."""
    a, b = QColor(colour), QColor(toward)
    return QColor(round(a.red() + (b.red() - a.red()) * share), round(a.green() + (b.green() - a.green()) * share),
                  round(a.blue() + (b.blue() - a.blue()) * share))


def px_font(size: float, bold: bool = False) -> QFont:
    """The dashboard's font, sized in the picture's pixels (on a canvas it is drawn scaled, words too)."""
    return sized_font(max(1, round(size)), bold)


@functools.lru_cache(maxsize=64)
def sized_font(pixels: int, bold: bool) -> QFont:
    """Made once for each size: a picture that moves asks for its fonts many times a frame."""
    out = look.font(9, bold)
    out.setPixelSize(pixels)
    return out


def one_line(text: str) -> str:
    return " ".join(text.split())


def node_of(name: str, members: set[str]) -> str | None:
    if name in members:
        return name
    return YOU if name in (teams.YOU, teams.TABMANCER) else None


RESTING = ("idle", "open", "shell")  # open, waiting for its lead or a command (VM.state_id)


def standing(member: VM.MemberView) -> str:
    """How a member is drawn: needs (red, pulsing), working (blue, breathing), stopped (amber: at a limit,
    to continue), resting (open, done for now) or closed (its session ended, or never started: dim)."""
    if member.needs_you or member.tone.startswith("your-turn"):
        return "needs"
    if member.tone == "working":
        return "working"
    if member.tone.startswith("to-continue"):
        return "stopped"
    return "resting" if member.state in RESTING or member.tone in ("open", "aside") else "closed"


def facts_line(member: VM.MemberView) -> str:
    """'sonnet 5.5 · 51%': its model as the team view says it, and how full its context is."""
    context = f"{round(member.context * 100)}%" if member.context is not None else ""
    return " · ".join(part for part in (VM.model_words(member), context) if part)


def pairs_of(view: VM.TeamView | None) -> dict[tuple[str, str], int]:
    """Each pair that talked (names sorted), with how many messages went between them either way."""
    out: dict[tuple[str, str], int] = {}
    for wire in view.wires if view is not None else []:
        key = tuple(sorted((wire["from"], wire["to"])))
        out[key] = out.get(key, 0) + int(wire.get("count", 0))
    return out


def slot_angles(n: int) -> list[float]:
    """Where n members stand round the middle, in degrees (0 is right, 90 straight under: the screen's way
    round), from the left clockwise: evenly, turned so that none stands straight over or under the
    middle, where the lead and its words are."""
    if n <= 0:
        return []
    turn = 90 + (180 / n if n % 2 == 0 else 90 / n)
    return sorted(((turn + 360 * i / n) % 360 for i in range(n)), key=lambda angle: (angle - 180) % 360)


def arc_ends(i: int, j: int, n: int, slots: list[float]) -> tuple[int, int]:
    """The arc between the members in slots i and j, as (from, to) clockwise: the shorter way round the
    ring, over the top when both ways are as long (slots in radians)."""
    span = (j - i) % n
    if span * 2 < n or (span * 2 == n and math.sin(slots[i] + math.pi / 2) < 0):
        return i, j
    return j, i


def crossings(arcs: list[tuple[int, int]], n: int) -> int:
    """How many pairs of arcs cross: round the outside, two cross when one has just one end inside the
    other's stretch of the ring (sharing an end, they meet at that member; one inside another bows
    further out)."""
    count = 0
    for k, (s1, e1) in enumerate(arcs):
        span = (e1 - s1) % n
        for s2, e2 in arcs[k + 1:]:
            if len({s1, e1, s2, e2}) == 4:
                inside = (0 < (s2 - s1) % n < span) + (0 < (e2 - s1) % n < span)
                count += inside == 1
    return count


def ordered(names: list[str], links: Iterable[tuple[str, str]]) -> list[str]:
    """The members round the lead in the order whose arcs between them cross least, then run shortest;
    the first of equals, so the order given is kept when nothing is gained. Up to MOST_ORDERED members;
    more keep the order given."""
    n, links = len(names), list(links)
    if n < 4 or n > MOST_ORDERED or not links:
        return list(names)
    slots = [math.radians(angle) for angle in slot_angles(n)]

    def cost(order: list[str]) -> tuple[int, int]:
        at = {name: k for k, name in enumerate(order)}
        arcs = [arc_ends(at[a], at[b], n, slots) for a, b in links]
        return crossings(arcs, n), sum((e - s) % n for s, e in arcs)

    return min(([names[0], *rest] for rest in permutations(names[1:])), key=cost)


def glow(p: QPainter, spot: QPointF, inner: float, outer: float, colour: str, alpha: float) -> None:
    """A soft disc of colour: even out to inner, fading to nothing at outer."""
    shade = QRadialGradient(spot, outer)
    shade.setColorAt(0.0, tinted(colour, alpha))
    shade.setColorAt(clamp(inner / outer), tinted(colour, alpha))
    shade.setColorAt(1.0, tinted(colour, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(shade)
    p.drawEllipse(spot, outer, outer)


def comet(p: QPainter, path: QPainterPath, at: float, colour: str, backwards: bool, size: float) -> None:
    """A message on its way: a bright head with a soft glow and a tapering trail, at share `at` of path."""
    length = path.length()

    def point(along: float) -> QPointF:
        along = max(0.0, min(length, along))
        return path.pointAtPercent(path.percentAtLength(length - along if backwards else along))

    head = at * length
    trail = min(70.0 * size, 0.35 * length) * min(1.0, at * 3)
    steps = 14
    for k in range(steps):
        a, b = head - trail * k / steps, head - trail * (k + 1) / steps
        if b < 0:
            break
        share = 1 - k / steps
        p.setPen(QPen(tinted(colour, 215 * share ** 1.5), (0.6 + 2.8 * share) * size, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap))
        p.drawLine(point(a), point(b))
    spot = point(head)
    glow(p, spot, 2 * size, 10 * size, colour, 140)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(tinted("#ffffff", 240))
    p.drawEllipse(spot, 2.4 * size, 2.4 * size)


@dataclass
class Flight:
    sender: str  # nodes: member names or YOU
    receiver: str
    words: str
    colour: str
    start: float

    @property
    def lands(self) -> float:
        return self.start + FLY_SECONDS


@dataclass
class Said:
    """A message as the line at the foot says it, from when it shows (its flight leaving)."""

    at: float
    sender: str
    receiver: str
    words: str
    colour: str


Line = tuple[str, float, str, bool]  # words, size (px), colour, bold


class TeamGraph(QWidget):
    """The Orbit. set() gives it the team (a TeamView, what was said, the members' colours, the pick)
    each poll; compact draws it for a narrow panel (without a canvas: small dots, a name and a word
    under each)."""

    member_clicked = Signal(str)
    member_menu = Signal(str, QPoint)

    def __init__(self, compact: bool = False, now: Callable[[], float] = time.monotonic,
                 canvas: tuple[int, int] | None = None) -> None:
        super().__init__()
        self.compact, self.now = compact, now
        self.canvas = canvas  # laid out at this size, drawn scaled whole to the width given (None: the widget's)
        self.hint = HINT  # what a click does, as the window that holds it says
        self.words_over = False  # the wide picture's riders and bubbles; off (the line at the foot alone) by
        # default, as he picked: nothing sets it on but a test
        self.view: VM.TeamView | None = None
        self.colours: dict[str, str] = {}
        self.picked: str | None = None
        self.mode = motion()
        self.seen: set | None = None
        self.flights: list[Flight] = []
        self.captions: list[Said] = []  # the line at the foot: what it said last, and what flies after
        self.you = False  # you said something to the team: your corner is drawn
        self.names: list[str] = []
        self.order: list[str] = []  # the members round the lead, as they stand clockwise from the left
        self.order_key: tuple = ()
        self.order_made: list[str] = []
        self.ring = (QPointF(), 1.0, 0.0)  # the middle, and how far the ring reaches across and down
        self.slots: list[float] = []  # each place round the ring (radians)
        self.moved_at = -math.inf  # when members last came, went or changed places
        self.came: set[str] = set()
        self.went: dict[str, QPointF] = {}  # leaving: where each was
        self.was: dict[str, QPointF] = {}  # where each stood before the last change
        self.drawn: dict[str, QPointF] = {}  # where each was drawn last
        self.boxes: dict[str, QRectF] = {}  # where each one's words were drawn last
        self.radius: dict[str, float] = {}
        self.watched: QWindow | None = None  # the window whose minimizing and showing it follows
        self.version = 0  # each set() and motion change: the still picture is drawn again
        self.still: QPixmap | None = None  # everything but the breathing members, while only they move
        self.over: QPixmap | None = None  # the breathing members' rings and words, on clear, laid over their glows
        self.still_key: tuple = ()
        self.words_made: dict[str, tuple[QRectF, list[Line]]] = {}  # placed_words, while nobody moves
        self.words_key: tuple = ()
        self.frames = QTimer(self)
        self.frames.setTimerType(Qt.TimerType.PreciseTimer)
        self.frames.setInterval(FRAME_MS)
        self.frames.timeout.connect(self.on_frame)
        self.breaths = QTimer(self)
        self.breaths.setTimerType(Qt.TimerType.PreciseTimer)
        self.breaths.setInterval(BREATH_MS)
        self.breaths.timeout.connect(self.on_breath)
        self.lights = QTimer(self)  # calm and off: the paint that puts a lit wire out
        self.lights.setSingleShot(True)
        self.lights.timeout.connect(self.lights_out)
        self.waker = QTimer(self)  # the window minimized or back: looked at once its state has settled
        self.waker.setSingleShot(True)
        self.waker.setInterval(0)
        self.waker.timeout.connect(self.wake)
        self.setMouseTracking(True)
        if canvas is not None:  # as high as its width asks, never narrower than its floor
            policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
            policy.setHeightForWidth(True)
            self.setSizePolicy(policy)
            self.setMinimumWidth(math.ceil(canvas[0] * FLOOR))
        else:
            self.setMinimumSize(180, 140) if compact else self.setMinimumSize(360, 260)

    @property
    def small(self) -> bool:
        """The narrow panel's picture (compact, no canvas): small dots, a name and a word under each."""
        return self.compact and self.canvas is None

    # --- what it is given ---------------------------------------------------------------------------

    def set(self, view: VM.TeamView, said: list[teams.Message], colours: dict[str, str],
            picked: str | None = None) -> None:
        now = self.now()
        members = {m.name for m in view.members}
        self.seen, new = VM.new_flights(self.seen, said, members, you=True)
        names = [m.name for m in view.members]
        order = self.arranged(view)
        if names != self.names or order != self.order:
            self.members_changed(names, order, now)
        self.view, self.colours, self.picked = view, colours, picked
        self.version += 1
        self.you = any(YOU in (node_of(m.sender, members), node_of(m.receiver, members)) for m in said)
        if not self.captions:  # the first look: the line at the foot says what was said last
            before = self.said_last([m for m in said if m not in new], members, colours)
            self.captions = [before] if before is not None else []
        for i, message in enumerate(new[-MOST_FLYING:]):
            a, b = node_of(message.sender, members), node_of(message.receiver, members)
            if a is None or b is None or a == b:
                continue
            start = now + (i * STAGGER if self.mode == "full" else 0.0)
            colour = str(colours.get(message.sender) or look.TEXT) if a != YOU else look.TEXT
            words = one_line(message.summary or message.text)
            self.flights.append(Flight(a, b, words, colour, start))
            self.captions.append(Said(start, a, b, words, colour))
        self.captions = self.captions[-(MOST_FLYING + 1):]
        self.wake()
        self.update()

    def said_last(self, said: list[teams.Message], members: set[str], colours: dict[str, str]) -> Said | None:
        """The last message between two of the picture's nodes, as the foot says it from the start."""
        for message in reversed(said):
            a, b = node_of(message.sender, members), node_of(message.receiver, members)
            if a is not None and b is not None and a != b:
                colour = str(colours.get(message.sender) or look.TEXT) if a != YOU else look.TEXT
                return Said(-math.inf, a, b, one_line(message.summary or message.text), colour)
        return None

    def clear(self) -> None:
        """Another team: nothing seen yet (its messages so far stay put), nothing flying, nobody drawn."""
        self.view, self.seen, self.flights, self.names, self.captions = None, None, [], [], []
        self.came, self.went, self.was, self.drawn, self.boxes = set(), {}, {}, {}, {}
        self.order = []
        self.moved_at = -math.inf
        self.version += 1
        self.wake()
        self.update()

    def set_motion(self, mode: str) -> None:
        if mode != self.mode:
            self.mode = mode
            self.version += 1
            self.wake()
            self.update()

    def arranged(self, view: VM.TeamView) -> list[str]:
        """The members round the lead in the order whose wires cross least (worked out again only when
        a member comes or goes, or two talk for the first time)."""
        names = [m.name for m in view.members]
        others = [name for name in names if name != view.lead]
        links = frozenset(pair for pair in pairs_of(view) if pair[0] in others and pair[1] in others)
        key = (tuple(others), links)
        if key != self.order_key:
            self.order_key, self.order_made = key, ordered(others, sorted(links))
        return self.order_made

    def members_changed(self, names: list[str], order: list[str], now: float) -> None:
        """Called before the new view is taken: where each stands at this moment is still the old view's.
        Members coming or going, or changing places, all move to where they now belong."""
        if self.names and self.mode == "full":
            where = self.placed(now)[0]
            self.was = where
            self.came = set(names) - set(self.names)
            self.went = {name: where[name] for name in self.names if name not in names and name in where}
            self.moved_at = now
        self.names, self.order = names, order

    # --- the clock: running only while something moves ------------------------------------------

    def busy(self, now: float) -> bool:
        if self.mode == "off":
            return False
        tail = GLOW_SECONDS if self.mode == "full" else 0.0
        if any(f.lands + tail > now for f in self.flights):
            return True
        return self.mode == "full" and now - self.moved_at < MOVE_SECONDS

    def breathing(self) -> bool:
        return bool(self.moving())

    def moving(self) -> set[str]:
        """The members that breathe or pulse (full motion): drawn over the still picture of the rest."""
        if self.mode != "full" or self.view is None:
            return set()
        return {m.name for m in self.view.members if standing(m) in ("working", "needs")}

    def can_move(self) -> bool:
        """Shown, its window not minimized, and not behind another tab (a panel tabbed away stays
        'visible', moved out of sight)."""
        return self.isVisible() and not self.window().isMinimized() and not self.visibleRegion().isEmpty()

    def wake(self) -> None:
        """Run the frames while something moves, the breaths while only members breathe, nothing else."""
        now = self.now()
        self.flights = [f for f in self.flights if f.lands + max(GLOW_SECONDS, LIT_SECONDS) > now]
        if not self.can_move():
            self.frames.stop()
            self.breaths.stop()
            return
        if self.busy(now):
            self.breaths.stop()
            if not self.frames.isActive():
                self.frames.start()
        else:
            self.frames.stop()
            if self.breathing():
                if not self.breaths.isActive():
                    self.breaths.start()
            else:
                self.breaths.stop()
        ends = [f.lands + LIT_SECONDS for f in self.flights]
        if self.mode == "calm" and not self.compact and self.words_over:
            ends += [f.lands + BUBBLE_SECONDS for f in self.flights]
        left = [end - now for end in ends if end > now]
        if self.mode != "full" and left and not self.frames.isActive():
            self.lights.start(int(min(left) * 1000) + 30)

    def lights_out(self) -> None:
        self.update()
        self.wake()

    def on_frame(self) -> None:
        self.update()
        if not self.busy(self.now()):
            self.wake()

    def on_breath(self) -> None:
        """Only round the members that breathe: their glow or pulse, their ring and their words."""
        if self.view is None or not self.can_move():
            self.wake()
            return
        scale, moving = self.sizes()[1], self.moving()
        for name in (m.name for m in self.view.members if m.name in moving):
            if name in self.drawn:
                # the glow reaches r + 18, the pulse r + 21 and its pen: r + 24 holds both
                spot, reach = self.drawn[name], self.radius.get(name, 20) + 24 * max(1.0, scale)
                around = QRectF(spot.x() - reach, spot.y() - reach, reach * 2, reach * 2)
                if name in self.boxes:
                    around = around.united(self.boxes[name].adjusted(-2, -2, 2, 2))
                self.update(self.on_widget(around))

    def showEvent(self, event) -> None:
        window = self.window()
        handle = window.windowHandle() if window is not self else None
        if handle is not None and handle is not self.watched:
            # Its signals, not an event filter on the window: a connection goes with the graph, while
            # a filter left on a window being torn down crashed a later run of the app.
            handle.windowStateChanged.connect(self.waker.start)
            handle.visibilityChanged.connect(self.waker.start)
            self.watched = handle
        self.wake()
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        self.frames.stop()
        self.breaths.stop()
        self.lights.stop()
        super().hideEvent(event)

    # --- where things are -------------------------------------------------------------------------

    def scale_for(self, width: float) -> float:
        """How large its canvas is drawn in this width: as wide as it, between FLOOR and MOST_SCALE."""
        assert self.canvas is not None
        return max(FLOOR, min(MOST_SCALE, width / self.canvas[0]))

    def heightForWidth(self, width: int) -> int:
        if self.canvas is None:
            return super().heightForWidth(width)
        return math.ceil(self.canvas[1] * self.scale_for(width))

    def sizeHint(self) -> QSize:
        return QSize(*self.canvas) if self.canvas is not None else super().sizeHint()

    def area(self) -> QRectF:
        """Where the picture is laid out: on its canvas, else over the whole widget."""
        return QRectF(0, 0, *self.canvas) if self.canvas is not None else QRectF(self.rect())

    def placing(self) -> tuple[float, float]:
        """The canvas's left edge on the widget, and its scale (0 and 1 without a canvas)."""
        if self.canvas is None:
            return 0.0, 1.0
        scale = self.scale_for(self.width())
        return (self.width() - self.canvas[0] * scale) / 2, scale

    def fit(self, p: QPainter) -> None:
        """The painter put on the canvas."""
        if self.canvas is not None:
            left, scale = self.placing()
            p.translate(left, 0)
            p.scale(scale, scale)

    def on_canvas(self, point: QPointF) -> QPointF:
        """A point on the widget, where it is on the canvas."""
        left, scale = self.placing()
        return QPointF((point.x() - left) / scale, point.y() / scale)

    def on_widget(self, rect: QRectF) -> QRect:
        """A rect on the canvas, where it is on the widget."""
        left, scale = self.placing()
        return QRectF(left + rect.x() * scale, rect.y() * scale, rect.width() * scale,
                      rect.height() * scale).toAlignedRect()

    def sizes(self) -> tuple[float, float]:
        """A member's radius, and how large the words are against the Preview's canvas (1 there)."""
        if self.small:
            return 10.0, 0.8
        rect = self.area()
        r = max(14.0, min(26.0, min(rect.width(), rect.height()) * 0.062))
        return r, max(0.9, min(1.3, r / 16))

    def lines_kept(self, n: int) -> int:
        """How many lines go under each of n members: all three (name, state, model) while they fit, the
        name and state in a crowd, the name alone in a bigger one (hovering says the rest)."""
        if self.small:
            return 2 if n <= MOST_ORDERED else 1
        if n <= 4 or (self.area().height() / self.sizes()[1] >= 400 and n <= 7):
            return 3
        return 2 if n <= MOST_ORDERED else 1

    def line_sizes(self, kept: int) -> list[float]:
        """The sizes of the lines under a member (its name, its state, its model), as many as are kept."""
        if self.small:
            return [10.0, 9.0][:kept]
        scale = self.sizes()[1]
        return [13 * scale, 11.5 * scale, 11 * scale][:kept]

    def words_height(self, kept: int) -> float:
        return sum(size + 3.5 for size in self.line_sizes(kept)) + 2

    def foot_height(self) -> float:
        return 16.0 if self.small else 22 * self.sizes()[1]

    def you_size(self) -> tuple[float, float]:
        return (26.0, 12.0) if self.small else (32 * self.sizes()[1], 15 * self.sizes()[1])

    def stands(self) -> tuple[dict[str, QPointF], QPointF]:
        """Where each member stands now (and you, when you wrote), and the middle: the lead there, the
        others round it as high and wide as the picture lets their words and the line at the foot be."""
        view = self.view
        rect = self.area()
        if view is None:
            return {}, rect.center()
        names = {m.name for m in view.members}
        lead = view.lead if view.lead in names else None
        others = [name for name in self.order if name in names and name != lead]
        others += [m.name for m in view.members if m.name not in others and m.name != lead]
        n = len(others)
        r, scale = self.sizes()
        if n > MOST_ORDERED:
            r = max(r * 0.7, r * MOST_ORDERED / n)
        lead_r = r * 1.3
        words = self.words_height(self.lines_kept(n))
        arcs = 14.0 if self.small else 24 * scale  # room past the ring for the arcs between members
        band = rect.height() - self.foot_height()
        self.slots = [math.radians(angle) for angle in slot_angles(n)]
        up = max([0.0, *(-math.sin(a) for a in self.slots)])
        down = max([0.0, *(math.sin(a) for a in self.slots)])
        rx = max(20.0, min(rect.width() * 0.44, rect.width() / 2 - r - (6 if self.small else 8)))
        below = r + 3 + words
        ry = (band - r - arcs - below) / (up + down) if up + down > 0 else 0.0
        ry = max(0.0, min(ry, rx * (0.62 if rect.width() >= rect.height() else 1.1)))  # a tall one reaches further down
        top = max(up * ry + r + arcs, lead_r + 4 if lead else 0.0)
        bottom = max(down * ry + below, lead_r + 3 + words if lead else 0.0)
        centre = QPointF(rect.center().x(), rect.top() + max(0.0, (band - top - bottom) / 2) + top)
        if n == 1 and lead:  # the two side by side, the pair in the middle
            centre = QPointF(centre.x() + rx / 2, centre.y())
        self.ring = (centre, rx, ry)
        out = {lead: centre} if lead else {}
        for name, angle in zip(others, self.slots):
            out[name] = QPointF(centre.x() + rx * math.cos(angle), centre.y() + ry * math.sin(angle))
        self.radius = {name: lead_r if name == lead else r for name in out}
        if self.you:
            width, high = self.you_size()
            out[YOU] = QPointF(rect.left() + 4 + width / 2, rect.bottom() - self.foot_height() / 2)
            self.radius[YOU] = high / 2
        return out, centre

    def placed(self, now: float) -> tuple[dict[str, QPointF], QPointF, dict[str, float]]:
        """Where each is drawn at this moment: making room, growing in (scale), as the last change goes."""
        spots, centre = self.stands()
        grow = {name: 1.0 for name in spots}
        moving = self.mode == "full" and now - self.moved_at < MOVE_SECONDS
        if moving:
            share = ease((now - self.moved_at) / MOVE_SECONDS)
            for name, spot in spots.items():
                if name in self.came:
                    grow[name] = ease_out((now - self.moved_at) / MOVE_SECONDS)
                elif name in self.was:
                    start = self.was[name]
                    spots[name] = start + (spot - start) * share
        return spots, centre, grow

    def pairs(self) -> dict[tuple[str, str], int]:
        return pairs_of(self.view)

    def angle_at(self, point: QPointF) -> float:
        centre, rx, ry = self.ring
        return math.atan2((point.y() - centre.y()) / max(ry, 1.0), (point.x() - centre.x()) / rx)

    def wire(self, a: str, b: str, spots: dict[str, QPointF]) -> QPainterPath:
        """The wire from a to b as drawn: straight from the lead, an arc round the outside between two
        members, a bend up from your corner."""
        pa, pb = spots[a], spots[b]
        path = QPainterPath(pa)
        lead = self.view.lead if self.view is not None else None
        if YOU in (a, b):
            path.quadTo(QPointF(pa.x(), pb.y()) if a == YOU else QPointF(pb.x(), pa.y()), pb)
        elif lead in (a, b) or a not in self.order or b not in self.order:
            path.lineTo(pb)
        else:
            path.quadTo(self.bow(a, b, pa, pb), pb)
        return path

    def bow(self, a: str, b: str, pa: QPointF, pb: QPointF) -> QPointF:
        """Where the arc between two members bends: its middle out past the ring, over the shorter way
        round between them (over the top when both ways are as long), further the more of the ring it
        spans, and never out of the picture."""
        centre, rx, ry = self.ring
        n = len(self.order)
        i, j = self.order.index(a), self.order.index(b)
        if len(self.slots) == n and arc_ends(i, j, n, self.slots) != (i, j):
            i, j, pa, pb = j, i, pb, pa
        span = (j - i) % n
        start = self.angle_at(pa)
        middle = start + ((self.angle_at(pb) - start) % (2 * math.pi)) / 2
        reach = 1.12 + 0.15 * (span - 1)
        apex = QPointF(centre.x() + rx * reach * math.cos(middle),
                       centre.y() + max(ry, rx * 0.3) * reach * math.sin(middle))
        rect = self.area()
        apex = QPointF(min(max(apex.x(), rect.left() + 4), rect.right() - 4),
                       min(max(apex.y(), rect.top() + 4), rect.bottom() - self.foot_height()))
        return apex * 2 - (pa + pb) * 0.5  # a quadratic's middle is halfway from its chord to its bend

    def words_of(self, member: VM.MemberView, kept: int) -> list[Line]:
        """The lines under a member, as many as are kept: its name (★ for the lead), its state, its model
        and how full its context is; the narrow picture's, its name and label."""
        way = standing(member)
        closed = way == "closed"
        own = look.DIM if closed else self.colours.get(member.name, look.TEXT)
        tone = look.DIM if closed else tone_colour(member.tone)
        star = "★ " if member.lead and self.view is not None and not self.view.peers else ""
        sizes = self.line_sizes(kept)
        lines: list[Line] = [(star + member.name, sizes[0], own, True)]
        if self.small and kept > 1:
            lines.append((member.label, sizes[1], tone, False))
        elif kept > 1:
            lines.append((teamwords.member_status_words(member), sizes[1], tone, way == "needs"))
            facts = facts_line(member)
            if facts and kept > 2:
                lines.append((facts, sizes[2], look.MUTED if way not in ("closed", "resting") else look.DIM, False))
        room = self.area().width() - 10 if self.small else min(self.area().width() - 10, 230 * self.sizes()[1])
        return [(QFontMetricsF(px_font(size, bold)).elidedText(words, Qt.TextElideMode.ElideRight, room),
                 size, colour, bold) for words, size, colour, bold in lines]

    def placed_words(self, spots: dict[str, QPointF], grow: dict[str, float]) -> dict[str, tuple[QRectF, list[Line]]]:
        """Where each member's words go: under it (out to its side of the ring when it stands to a side),
        over it, or beside it (away from the middle first), the first of those that meets no ring and no
        words placed before, else the one that meets least; inside the picture, over the line at the
        foot, either way. The lead's first."""
        if self.view is None:
            return {}
        rect = self.area()
        room = QRectF(rect.left() + 3, rect.top() + 2, rect.width() - 6, rect.height() - self.foot_height() - 2)
        centre, rx, _ = self.ring
        kept = self.lines_kept(len(self.order))
        rings = [(spot, self.radius.get(name, 16)) for name, spot in spots.items()]
        taken: list[QRectF] = []
        lead = self.view.lead
        out: dict[str, tuple[QRectF, list[Line]]] = {}
        for member in sorted(self.view.members, key=lambda m: m.name != lead):
            name = member.name
            if name not in spots or grow.get(name, 1.0) < 1:
                continue
            spot, r = spots[name], self.radius.get(name, 16)
            lines = self.words_of(member, kept)
            width = max(QFontMetricsF(px_font(size, bold)).horizontalAdvance(words)
                        for words, size, _, bold in lines) + 8
            height = sum(size + 3.5 for _, size, _, _ in lines) + 2
            side = spot.x() - centre.x()
            if name == lead or abs(side) <= 0.3 * rx:
                left = spot.x() - width / 2
            else:  # out to its side: its words clear the middle
                left = spot.x() - r if side > 0 else spot.x() + r - width
            away, near = (spot.x() + r + 4, spot.x() - r - 4 - width)
            if side < 0:
                away, near = near, away
            middle = spot.y() - height / 2
            best, least = None, math.inf
            for box in (QRectF(left, spot.y() + r + 3, width, height), QRectF(left, spot.y() - r - 3 - height, width, height),
                        QRectF(away, middle, width, height), QRectF(near, middle, width, height)):
                box.moveLeft(max(room.left(), min(box.left(), room.right() - width)))
                box.moveTop(max(room.top(), min(box.top(), room.bottom() - height)))
                meets = self.meets(box, taken, rings)
                if meets < least:
                    best, least = box, meets
                if meets == 0:
                    break
            assert best is not None
            taken.append(best)
            out[name] = (best, lines)
        return out

    def words_now(self, spots: dict[str, QPointF], grow: dict[str, float]) -> dict[str, tuple[QRectF, list[Line]]]:
        """placed_words, kept while the view, the size and where each stands stay: a breath does not
        place them again."""
        key = (self.version, self.width(), self.height(), tuple((name, spot.x(), spot.y()) for name, spot in spots.items()),
               frozenset(name for name, share in grow.items() if share < 1))
        if key != self.words_key:
            self.words_made, self.words_key = self.placed_words(spots, grow), key
        return self.words_made

    @staticmethod
    def meets(box: QRectF, boxes: list[QRectF], rings: list[tuple[QPointF, float]]) -> float:
        """How much of the words placed before, and of the rings, a box would cover (0: none)."""
        covered = 0.0
        for other in boxes:
            both = box.intersected(other)
            covered += max(0.0, both.width()) * max(0.0, both.height())
        for spot, r in rings:
            near = QPointF(max(box.left(), min(spot.x(), box.right())), max(box.top(), min(spot.y(), box.bottom())))
            gap = math.hypot(spot.x() - near.x(), spot.y() - near.y())
            if gap < r + 2:
                covered += (r + 2 - gap) * r * 2
        return covered

    # --- drawing ----------------------------------------------------------------------------------

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        if self.view is None or not self.view.members:
            p.fillRect(event.rect(), QColor(look.SUNKEN))
            p.setPen(QColor(look.DIM))
            p.setFont(look.font(9))
            p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter,
                       "Reading the team…" if self.view is None else "No members yet.")
            return
        now = self.now()
        spots, centre, grow = self.placed(now)
        self.drawn = dict(spots)
        words = self.words_now(spots, grow)
        self.boxes = {name: box for name, (box, _) in words.items()}
        if self.mode == "full" and not self.busy(now):  # only breathing: the still picture, glows, the rest over
            moving = self.moving()
            still, over = self.still_picture(spots, centre, words, moving, now)
            p.drawPixmap(0, 0, still)
            p.save()
            self.fit(p)
            for member in self.view.members:
                if member.name in moving and member.name in spots:
                    self.draw_aura(p, member, spots[member.name], 1.0, now)
            p.restore()
            p.drawPixmap(0, 0, over)
            self.fit(p)
        else:
            p.fillRect(event.rect(), QColor(look.SUNKEN))
            self.fit(p)
            self.draw_scene(p, spots, centre, grow, words, now)
        self.draw_riders(p, spots, now)
        self.draw_bubbles(p, spots, now)

    def still_picture(self, spots: dict[str, QPointF], centre: QPointF, words: dict, moving: set[str],
                      now: float) -> tuple[QPixmap, QPixmap]:
        """The picture while only members breathe, without them, and their rings and words on clear (to lay
        over their glows): drawn once for each set(), size and motion, so a breath draws only the glows."""
        ratio = self.devicePixelRatioF()
        key = (self.version, self.width(), self.height(), ratio, frozenset(moving))
        if self.still is None or self.over is None or self.still_key != key:
            layers = []
            for ground in (QColor(look.SUNKEN), QColor(0, 0, 0, 0)):
                picture = QPixmap(round(self.width() * ratio), round(self.height() * ratio))
                picture.setDevicePixelRatio(ratio)
                picture.fill(ground)
                q = QPainter(picture)
                q.setRenderHint(QPainter.RenderHint.Antialiasing)
                q.setRenderHint(QPainter.RenderHint.TextAntialiasing)
                self.fit(q)
                if not layers:
                    self.draw_scene(q, spots, centre, {name: 1.0 for name in spots}, words, now, skip=moving)
                else:
                    assert self.view is not None
                    for member in self.view.members:
                        if member.name in moving and member.name in spots:
                            self.draw_member(q, member, spots[member.name], 1.0)
                            if member.name in words:
                                self.draw_words(q, *words[member.name])
                q.end()
                layers.append(picture)
            self.still, self.over = layers
            self.still_key = key
        assert self.over is not None
        return self.still, self.over

    def draw_scene(self, p: QPainter, spots: dict[str, QPointF], centre: QPointF, grow: dict[str, float],
                   words: dict, now: float, skip: set[str] | frozenset[str] = frozenset()) -> None:
        """Everything but the riders and bubbles; the members in skip left out (they breathe over it)."""
        assert self.view is not None
        if self.view.lead is None and not self.small:
            p.setPen(QColor(look.DIM))
            p.setFont(px_font(11 * self.sizes()[1]))
            p.drawText(QRectF(centre.x() - 60, centre.y() - 9, 120, 18), Qt.AlignmentFlag.AlignCenter, "peers")
        self.draw_wires(p, spots, now)
        for name, spot in self.went.items():
            share = (now - self.moved_at) / MOVE_SECONDS
            if share < 1 and self.mode == "full":
                p.setOpacity(1 - ease(share))
                p.setPen(QPen(QColor("#3a3a3a"), 1.6))
                p.setBrush(QColor(QUIET))
                r = self.radius.get(name, 16) * (1 - ease(share))
                p.drawEllipse(spot, r, r)
                p.setOpacity(1.0)
        shown = [m for m in self.view.members if m.name in spots and m.name not in skip]
        for member in shown:
            self.draw_aura(p, member, spots[member.name], grow.get(member.name, 1.0), now)
            self.draw_member(p, member, spots[member.name], grow.get(member.name, 1.0))
        for member in shown:
            if member.name in words:
                self.draw_words(p, *words[member.name])
        if YOU in spots:
            self.draw_you(p, spots[YOU])
        self.draw_flights(p, spots, now)
        self.draw_caption(p, now)

    def flight_path(self, flight: Flight, spots: dict[str, QPointF]) -> tuple[QPainterPath, bool] | None:
        """The wire a message flies along, drawn one way for both directions, and whether it flies it
        backwards."""
        if flight.sender not in spots or flight.receiver not in spots:
            return None
        if YOU in (flight.sender, flight.receiver):
            return self.wire(flight.sender, flight.receiver, spots), False
        first, second = sorted((flight.sender, flight.receiver))
        return self.wire(first, second, spots), flight.sender != first

    def lit(self, flight: Flight, now: float) -> float:
        if self.mode != "full":
            return 1.0 if flight.start <= now < flight.lands + LIT_SECONDS else 0.0
        if now < flight.start:
            return 0.0
        if now < flight.lands:
            return 0.35 + 0.65 * ease((now - flight.start) / FLY_SECONDS)
        return max(0.0, 1 - (now - flight.lands) / GLOW_SECONDS)

    def draw_wires(self, p: QPainter, spots: dict[str, QPointF], now: float) -> None:
        p.setBrush(Qt.BrushStyle.NoBrush)
        for (a, b), count in self.pairs().items():
            if a in spots and b in spots:
                width = (0.8 + 0.35 * min(count, 6)) if self.small else (1.2 + 0.5 * min(count, 6)) * self.sizes()[1]
                p.setPen(QPen(QColor(WIRE), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawPath(self.wire(a, b, spots))
        for flight in self.flights:
            light = self.lit(flight, now)
            found = self.flight_path(flight, spots) if light > 0 else None
            if found is not None:
                width = (1.5 if self.small else 2.0) + 2.5 * light
                p.setPen(QPen(tinted(flight.colour, 150 * light), width, Qt.PenStyle.SolidLine,
                              Qt.PenCapStyle.RoundCap))
                p.drawPath(found[0])

    def draw_flights(self, p: QPainter, spots: dict[str, QPointF], now: float) -> None:
        """Each message on its way: a comet in full motion, a plain dot in calm, nothing with motion off."""
        if self.mode == "off":
            return
        size = 0.7 if self.small else self.sizes()[1]
        for flight in self.flights:
            if not flight.start <= now < flight.lands:
                continue
            found = self.flight_path(flight, spots)
            if found is None:
                continue
            path, backwards = found
            at = ease((now - flight.start) / FLY_SECONDS)
            if self.mode == "full":
                comet(p, path, at, flight.colour, backwards, size)
                continue
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(flight.colour))
            p.drawEllipse(path.pointAtPercent(1 - at if backwards else at), 4 * size, 4 * size)

    def caption(self, now: float) -> list[tuple[Said, float]]:
        """What the line at the foot says now, each with how much it shows: the latest message, the one
        before fading out under it for a moment as it comes in (full motion)."""
        shown = [said for said in self.captions if said.at <= now]
        if not shown:
            return []
        since = now - shown[-1].at
        if self.mode == "full" and len(shown) > 1 and since < CAPTION_FADE:
            share = ease(since / CAPTION_FADE)
            return [(shown[-2], 1 - share), (shown[-1], share)]
        return [(shown[-1], 1.0)]

    def foot(self) -> QRectF:
        """The line at the foot, right of your corner when it is drawn."""
        rect = self.area()
        height = self.foot_height()
        left = rect.left() + (self.you_size()[0] + 10 if self.you else 6)
        return QRectF(left, rect.bottom() - height, rect.right() - 6 - left, height)

    def draw_caption(self, p: QPainter, now: float) -> None:
        """'lead → api  Add POST /checkout…': who to whom in the sender's colour, then the words."""
        box = self.foot()
        size = 9.0 if self.small else 11.5 * self.sizes()[1]
        bold, plain = px_font(size, True), px_font(size)
        middle = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        for said, show in self.caption(now):
            if show <= 0:
                continue
            head = QFontMetricsF(bold).elidedText(f"{said.sender} → {said.receiver}  ", Qt.TextElideMode.ElideRight,
                                                  box.width() * 0.6)
            used = QFontMetricsF(bold).horizontalAdvance(head)
            p.setFont(bold)
            p.setPen(tinted(said.colour, 255 * show))
            p.drawText(box, middle, head)
            p.setFont(plain)
            p.setPen(tinted(look.TEXT, 235 * show))
            p.drawText(box.adjusted(used, 0, 0, 0), middle,
                       QFontMetricsF(plain).elidedText(said.words, Qt.TextElideMode.ElideRight, box.width() - used))

    def draw_riders(self, p: QPainter, spots: dict[str, QPointF], now: float) -> None:
        """The first words of each message in flight, riding over its head (full motion, wide only)."""
        if self.mode != "full" or self.compact or not self.words_over:
            return
        font = look.font(8.2)
        metrics = QFontMetricsF(font)
        for flight in self.flights:
            if not flight.start <= now < flight.lands:
                continue
            found = self.flight_path(flight, spots)
            if found is None:
                continue
            path, backwards = found
            share = (now - flight.start) / FLY_SECONDS
            head = path.pointAtPercent(clamp(1 - ease(share) if backwards else ease(share)))
            fade = min(ease(share / 0.15), ease((1 - share) / 0.2))
            text = metrics.elidedText(flight.words, Qt.TextElideMode.ElideRight, 250)
            box = QRectF(head.x() - 60, head.y() - 34, metrics.horizontalAdvance(text) + 16, 20)
            box.moveLeft(max(4.0, min(box.left(), self.area().width() - box.width() - 4)))
            box.moveTop(max(4.0, box.top()))
            p.setPen(QPen(tinted(flight.colour, 150 * fade), 1))
            p.setBrush(tinted("#161616", 235 * fade))
            p.drawRoundedRect(box, 10, 10)
            p.setFont(font)
            p.setPen(tinted(look.TEXT, 255 * fade))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def bubbles(self, now: float) -> list[tuple[Flight, float]]:
        """The messages landed a moment ago, the newest for each receiver, with how long ago: what the
        wide picture shows over them (not in the narrow one, not with motion off, not with words_over off)."""
        if self.compact or self.mode == "off" or not self.words_over:
            return []
        newest: dict[str, tuple[Flight, float]] = {}
        for flight in self.flights:
            since = now - flight.lands
            # flights come oldest first: on a tie (calm starts them together) the later one is the newer
            if 0 <= since < BUBBLE_SECONDS and (flight.receiver not in newest or since <= newest[flight.receiver][1]):
                newest[flight.receiver] = (flight, since)
        return list(newest.values())

    def draw_bubbles(self, p: QPainter, spots: dict[str, QPointF], now: float) -> None:
        """Each bubble pops up over its receiver, its tail at it, and fades as it goes (calm: it just shows)."""
        font = look.font(8.8)
        metrics = QFontMetricsF(font)
        for flight, since in self.bubbles(now):
            spot = spots.get(flight.receiver)
            if spot is None:
                continue
            full = self.mode == "full"
            pop = ease_out(since / 0.25) if full else 1.0
            fade = 1 - ease((since - (BUBBLE_SECONDS - 0.3)) / 0.3) if full else 1.0
            words = metrics.elidedText(flight.words, Qt.TextElideMode.ElideRight, 540)
            width = min(300.0, metrics.horizontalAdvance(words) + 22)
            lines = 1 if metrics.horizontalAdvance(words) + 22 <= 300 else 2
            height = 12 + 16 * lines
            r = self.radius.get(flight.receiver, 20)
            box = QRectF(spot.x() - width / 2, spot.y() - r - 12 - height, width, height)
            tail = QPointF(spot.x(), spot.y() - r - 3)
            if box.top() < 4:  # no room over it: under its words instead
                under = self.boxes[flight.receiver].bottom() if flight.receiver in self.boxes else spot.y() + r
                box.moveTop(under + 8)
                tail = QPointF(spot.x(), under + 4)
            box.moveLeft(max(4.0, min(box.left(), self.area().width() - width - 4)))
            p.save()
            p.setOpacity(clamp(fade) * min(1.0, pop * 1.4))
            middle = box.center()
            scale = 0.6 + 0.4 * pop
            p.translate(middle)
            p.scale(scale, scale)
            p.translate(-middle)
            outline = QPainterPath()
            outline.addRoundedRect(box, 8, 8)
            below = tail.y() > box.bottom()
            edge = box.bottom() if below else box.top()
            base = min(max(tail.x(), box.left() + 16), box.right() - 16)
            point = QPainterPath()
            point.addPolygon(QPolygonF([QPointF(base - 7, edge), tail, QPointF(base + 7, edge)]))
            outline = outline.united(point)
            p.setPen(QPen(tinted(flight.colour, 200), 1.2))
            p.setBrush(QColor("#191919"))
            p.drawPath(outline)
            p.setFont(font)
            p.setPen(QColor(look.TEXT))
            p.drawText(box.adjusted(10, 6, -10, -6), Qt.TextFlag.TextWordWrap, words)
            p.restore()

    def draw_you(self, p: QPainter, spot: QPointF) -> None:
        """Your corner, left of the line at the foot: where your messages (and tabmancer's prompts) leave."""
        width, high = self.you_size()
        p.setPen(QPen(QColor("#3a3a3a"), 1.2, Qt.PenStyle.DashLine))
        p.setBrush(QColor("#0d0d0d"))
        box = QRectF(spot.x() - width / 2, spot.y() - high / 2, width, high)
        p.drawRoundedRect(box, high / 2, high / 2)
        p.setFont(px_font(high * 0.68, True))
        p.setPen(QColor(look.TEXT))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, "you")

    def draw_aura(self, p: QPainter, member: VM.MemberView, spot: QPointF, grow: float, now: float) -> None:
        """What shows round a member, under its ring: the blue glow of one at work (breathing), the red
        pulse of one that needs you, the ripple of a message landing (full motion; calm and off: the glow
        and one ring stand still)."""
        name, way = member.name, standing(member)
        r = self.radius.get(name, 16) * grow
        if r <= 0.5:
            return
        full = self.mode == "full"
        scale = 0.6 if self.small else self.sizes()[1]
        if way == "working":
            b = self.breath(name, now) if full else 0.5
            glow(p, spot, r, r + (10 + 8 * b) * scale, look.BLUE, 255 * (0.10 + 0.22 * b))
        elif way == "needs":
            p.setBrush(Qt.BrushStyle.NoBrush)
            for k in (0.0, 0.5) if full else (0.0,):
                share = ((now / NEEDS_PERIOD) + k) % 1 if full else 0.35
                reach = r + 3 + share * 18 * scale
                p.setPen(QPen(tinted(look.RED, 190 * (1 - share) ** 1.3), 2.0))
                p.drawEllipse(spot, reach, reach)
        if full:
            p.setBrush(Qt.BrushStyle.NoBrush)
            for flight in self.flights:  # a message arriving: a ripple
                since = now - flight.lands
                if flight.receiver == name and 0 <= since < RIPPLE_SECONDS:
                    e = ease_out(since / RIPPLE_SECONDS)
                    reach = r + 3 + e * 24 * scale
                    p.setPen(QPen(tinted(flight.colour, 220 * (1 - e)), 2))
                    p.drawEllipse(spot, reach, reach)

    def fill_of(self, member: VM.MemberView) -> QColor:
        """Inside a member's ring: its colour, dark; a closed one's quiet."""
        if standing(member) == "closed":
            return QColor(QUIET)
        return mixed(self.colours.get(member.name, look.TEXT), look.SUNKEN, 0.82)

    def draw_member(self, p: QPainter, member: VM.MemberView, spot: QPointF, grow: float) -> None:
        """A member's ring in its colour with its initial inside (nothing here moves; its words apart)."""
        name, way = member.name, standing(member)
        r = self.radius.get(name, 16) * grow
        if r <= 0.5:
            return
        closed = way == "closed"
        own = self.colours.get(name, look.TEXT)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if name == self.picked:
            p.setPen(QPen(QColor(own), 1.4, Qt.PenStyle.DotLine))
            p.drawEllipse(spot, r + 7, r + 7)
        if way == "stopped":  # at a limit: an amber ring round its own
            p.setPen(QPen(tinted(look.AMBER, 210), 1.6))
            p.drawEllipse(spot, r + 3.5, r + 3.5)
        p.setPen(QPen(QColor("#3a3a3a" if closed else own), 1.6 if self.small else 2.2,
                      Qt.PenStyle.DashLine if closed else Qt.PenStyle.SolidLine))
        p.setBrush(self.fill_of(member))
        p.drawEllipse(spot, r, r)
        p.setFont(px_font(r * 0.78, True))
        p.setPen(QColor(look.DIM if closed else own))
        p.drawText(QRectF(spot.x() - r, spot.y() - r, r * 2, r * 2), Qt.AlignmentFlag.AlignCenter, name[:1].upper())
        if member.unread:
            badge = QPointF(spot.x() + r * 0.75, spot.y() - r * 0.75)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(look.ORANGE))
            p.drawEllipse(badge, 7, 7)
            p.setFont(px_font(9, True))
            p.setPen(QColor(look.BLACK))
            p.drawText(QRectF(badge.x() - 7, badge.y() - 7, 14, 14), Qt.AlignmentFlag.AlignCenter, str(member.unread))

    def draw_words(self, p: QPainter, box: QRectF, lines: list[Line]) -> None:
        """A member's lines on a dark backing (the wires and the comets under them stay faintly seen)."""
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(tinted(look.SUNKEN, 200))
        p.drawRoundedRect(box, 5, 5)
        top = box.top() + 1
        for words, size, colour, bold in lines:
            p.setFont(px_font(size, bold))
            p.setPen(QColor(colour))
            p.drawText(QRectF(box.left(), top, box.width(), size + 3.5), Qt.AlignmentFlag.AlignCenter, words)
            top += size + 3.5

    def breath(self, name: str, now: float) -> float:
        phase = (sum(map(ord, name)) % 10) / 10
        return 0.5 + 0.5 * math.sin(2 * math.pi * (now / BREATH_PERIOD + phase))

    # --- the mouse ----------------------------------------------------------------------------------

    def member_at(self, point: QPointF) -> str | None:
        """The member under a point on the canvas: its ring, or its words."""
        for name, spot in self.drawn.items():
            if name != YOU and math.hypot((point - spot).x(), (point - spot).y()) <= self.radius.get(name, 16) + 4:
                return name
        return next((name for name, box in self.boxes.items() if box.contains(point)), None)

    def words_at(self, point: QPointF) -> str:
        """What the pointer is over, in the words a tooltip says: a member, a message flying, a wire."""
        view = self.view
        if view is None:
            return ""
        name = self.member_at(point)
        if name is not None:
            member = next(m for m in view.members if m.name == name)
            colour = self.colours.get(name, look.TEXT)
            facts = facts_line(member)
            lines = [look.span(name, f"bold {colour}")
                     + look.span("  " + teamwords.member_status_words(member), tone_colour(member.tone))]
            if facts:
                lines.append(look.span(facts, look.MUTED))
            if member.last is not None:
                mine = member.last.sender == name
                other = member.last.receiver if mine else member.last.sender
                lines.append(look.span(("→ " if mine else "← ") + other + "  ", f"bold {self.colours.get(other, look.TEXT)}")
                             + look.span(member.last.text[:200], look.TEXT))
            if self.hint:
                lines.append(look.span(self.hint, look.DIM))
            return "<br>".join(lines)
        now = self.now()
        spots, _, _ = self.placed(now)
        for flight in self.flights:
            found = self.flight_path(flight, spots) if flight.start <= now < flight.lands else None
            if found is not None:
                share = ease((now - flight.start) / FLY_SECONDS)
                head = found[0].pointAtPercent(clamp(1 - share if found[1] else share))
                if math.hypot((point - head).x(), (point - head).y()) < 14:
                    return (look.span(f"{flight.sender} → {flight.receiver}  ", f"bold {flight.colour}")
                            + look.span(flight.words[:240], look.TEXT))
        stroker = QPainterPathStroker()
        stroker.setWidth(10)
        for (a, b), count in self.pairs().items():
            if a in spots and b in spots and stroker.createStroke(self.wire(a, b, spots)).contains(point):
                return look.span(f"{a} ↔ {b}", f"bold {look.TEXT}") + look.span(
                    f"  {count} message{'s' * (count != 1)}", look.MUTED)
        return ""

    def mouseMoveEvent(self, event) -> None:
        point = self.on_canvas(event.position())
        words = self.words_at(point)
        if words:
            QToolTip.showText(event.globalPosition().toPoint(), words, self)
        else:
            QToolTip.hideText()
        self.setCursor(Qt.CursorShape.PointingHandCursor if self.member_at(point)
                       else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        QToolTip.hideText()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        name = self.member_at(self.on_canvas(event.position()))
        if name is not None and event.button() == Qt.MouseButton.LeftButton:
            self.member_clicked.emit(name)
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event) -> None:
        name = self.member_at(self.on_canvas(QPointF(event.pos())))
        if name is not None:
            self.member_menu.emit(name, event.globalPos())
