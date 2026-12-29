"""The team as a picture that moves (the Orbit): the team widget of `tabmancer desktop`.

The lead in the middle, the members round it in the order whose wires cross least: a straight wire
from the lead to each member it talked with, an arc between two members, thicker the more it carried.
Each member is a face (faces) in its own colour, as in the Space, and its words on a dark backing, never
past the picture's edge. A new message goes along its wire from the sender to the receiver (a small body of
squares, as in the Space: pixelflow, always the plain way), the receiver catches it (a swell that settles, a
ripple), and the wire lights in the sender's colour, then fades; the line at the foot says the latest
message, who to whom and its words, the one before fading out under it. In the wide picture its first
words may ride along too, and what it said show over the receiver for a moment (a bubble: words_over,
off as it comes). A working member looks about and its blue ring goes round, one that needs you pulses red,
one at a limit has an amber ring, one at rest sleeps, a closed one is an outline. A member that joins grows in where it
belongs while the others make room; one that leaves shrinks away. Hover says the words; a click asks for
the member's tab and a right-click for its actions, which the window holding the widget answers
(signals).

Three sizes: the wide one (the monitor: name, state and model under each, an arc round
the outside between two members), the small one (the rail: dots, a name and a word), and the panel one
(panel=True: the Preview's, look 2, Sinan's pick 2026-11-30). The panel one is laid out at the panel's
own width, its words at the window's size, as high as that width asks (heightForWidth): the Orbit with a
member's name and state word on the outside of the ring (model and context are in the lines below the
picture), an arc between two members bowed in toward the middle, clear of the words; where the panel is
too narrow for every name and state word to stand clear of the others, the rings and the wires (measured,
not a set width), the Rows instead: the lead on the left, each member a row with its name, state, model
and context, wires fanning out from the lead.

Motion (config.json "motion", the windows' View menu): full; calm, fewer moves (a message is one
still body half way for a moment, as in the Space; nothing breathes, ripples, swells or grows, a bubble just shows), also whenever
Bit is calm (b); off, nothing moves (a message lights its wire for a moment, no bubble). The same facts
in each.

Nothing runs while nothing moves: one clock ticks 60 times a second while a message flies, a wire
fades or a member comes or goes, and stops after. Breathing, the one lasting move, ticks 30 times a
second and draws only the members that breathe over a still picture of the rest, and not at all while
the window is hidden or minimized. Both clocks are precise timers (Windows' default one ticks in
steps of about 15.6 ms: a message moved in uneven jumps). A wire lit, or a bubble shown, in calm or off
goes with one more paint. Which messages fly is the dashboard's rule (viewmodel.new_flights): none on
the first look, then each new one.
"""

from __future__ import annotations

import functools
import math
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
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
    QWindow,
)
from PySide6.QtWidgets import QApplication, QMenu, QSizePolicy, QToolTip, QWidget
from shiboken6 import isValid

from .. import teams, teamwords
from .. import viewmodel as VM
from ..config import merge_json, read_json
from ..sessions import NO_WORDS
from . import faces, look, pixelflow, poses
from .paint import ASK, ASK_INK, ASK_PERIOD, ASK_SIGN, NEEDS_PERIOD, clamp, ease_out, mixed, tinted  # noqa: F401
from .widgets import tone_colour

MOTIONS = {"full": "Full motion", "calm": "Calm: fewer moves", "off": "No motion"}
BODY = 2 / 3  # of the Space's: a message's body in the panel picture, its squares 2 pixels
OFF_WIRE = 5.0  # how far one goes off its wire, in the Space's pixels
STAGGER = 0.35  # messages read in one poll leave one after another
MOST_FLYING = 6  # a burst read at once (after a sleep): its newest fly, the rest only count on their wires
GLOW_SECONDS = 1.4  # a wire's glow fading after its message lands
LIT_SECONDS = 2.0  # calm and off: a wire lit, then not
RIPPLE_SECONDS = 0.7
CALMS = 1.2  # seconds the faces take to stand still once nothing goes on
CATCH_SECONDS = 0.45  # the receiver's swell as a message lands
CATCH_SWELL = 0.16  # how much larger its ring grows at most
BUBBLE_SECONDS = 1.4  # what a message said, over its receiver once it lands (the wide picture)
CAPTION_FADE = 0.25  # the line at the foot: the older message's words fading out as the newer's come in
CAPTION_RISE = 4.0  # and the newer's rising this far into place
HINT = "click: its tab · right-click: its actions"  # under a member's words (the monitor's)
MOVE_SECONDS = 0.5  # members making room, growing in, shrinking away
FRAME_MS = 16  # 60 a second while something flies (a precise timer)
BREATH_MS = 66  # 15 a second, only the members that breathe: a slow glow or pulse needs no more (Beat)
YOU = "you"  # the node your messages (and tabmancer's prompts) come from
WIRE = "#2c2c33"
QUIET = "#0e0e0e"  # one leaving
MOST_ORDERED = 6  # members round the lead: up to this many are put in the order whose wires cross least
# The panel picture (look 2): sizes in the window's own points and pixels, never scaled.
NAME_PT, STATE_PT, FACTS_PT, CAPTION_PT = 10.0, 8.5, 9.0, 9.0
LABEL_MOST = 150.0  # a member's words in the Orbit: elided past this
PANEL_FOOT = 24.0
PANEL_MARGIN = 8.0
GAP = 3.0  # between a ring and its words
ORBIT_R, ORBIT_R_CROWD = 13.0, 11.5  # a member's ring; in a crowd (over MOST_ORDERED)
ORBIT_LOW, ORBIT_HIGH = 250, 380  # the Orbit's height for the width, between these (and the foot)
ORBIT_LINE = 150  # two others or fewer stand on a line with the lead: this high (and the foot)
ROW, ROW_R, ROWS_TOP, ROWS_LEAD_R = 30.0, 10.0, 12.0, 15.0
ROWS_FACTS_FROM = 420  # the Rows say model and context from this width
ROW_GAP = 10.0  # a row's ring to its words: its pulse and ripples stay in it (draw_aura)
STACK_COL, STACK_LEAD_R = 22.0, 12.0  # the stacked Rows: where the rings stand, the lead's ring
NAME_SHARE = 0.42  # a row's name: at most this share of its room, the state word and the facts after it
PANEL_LEAST = 120  # the panel picture's least width (the Preview of a 1100 px window is about 150)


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
                words += " (calm while Tabmancer is calm: b in the dashboard)"
            action.setText(words)

    def pick(self, action: QAction) -> None:
        save_motion(str(action.data()))
        self.changed.emit()
        self.show()


def ease(x: float) -> float:
    x = clamp(x)
    return x * x * (3 - 2 * x)


def in_out(x: float) -> float:
    """Cubic ease in and out: a message leaves gently, travels, and settles into its receiver."""
    x = clamp(x)
    return 4 * x * x * x if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def swell(x: float) -> float:
    """0, a quick rise, then back to 0 (a catch)."""
    x = clamp(x)
    return math.sin(math.pi * x) * (1 - x) ** 0.6


def px_font(size: float, bold: bool = False) -> QFont:
    """The dashboard's font, sized in the picture's pixels."""
    return sized_font(max(1, round(size)), bold)


@functools.lru_cache(maxsize=64)
def sized_font(pixels: int, bold: bool) -> QFont:
    """Made once for each size: a picture that moves asks for its fonts many times a frame."""
    out = look.font(9, bold)
    out.setPixelSize(pixels)
    return out


@functools.lru_cache(maxsize=32)
def ui(points: float, bold: bool = False) -> QFont:
    """The window's words (look 2) at this size in points, made once."""
    return look.ui_font(points, bold)


@functools.lru_cache(maxsize=32)
def ui_px(pixels: int, bold: bool = False) -> QFont:
    """The window's words in pixels (an initial inside its ring)."""
    out = QFont(look.ui_font(9, bold))
    out.setPixelSize(max(1, pixels))
    return out


@functools.lru_cache(maxsize=32)
def mono(points: float) -> QFont:
    return look.font(points)


def line_font(size: float, bold: bool, fixed: bool, panel: bool) -> QFont:
    """A line's font (look 2): words in the UI family, a readout (model, context) in the monospace; the
    panel picture's sized in points, the others' in pixels."""
    if panel:
        return mono(size) if fixed else ui(size, bold)
    return px_font(size, bold) if fixed else ui_px(round(size), bold)


def step(points: float) -> float:
    """A line of words this large, in pixels from one to the next (the panel picture's)."""
    return round(points * 1.6)


def one_line(text: str) -> str:
    return " ".join(text.split())


def node_of(name: str, members: set[str]) -> str | None:
    if name in members:
        return name
    return YOU if name in (teams.YOU, teams.TABMANCER) else None


LOUD = ("asks", "needs")  # their state in bold
RESTING = ("idle", "open", "shell")  # open, waiting for its lead or a command (VM.state_id)


def question(asks: str) -> str:
    """The question itself, '' when its CLI does not give its words (asks is NO_WORDS then)."""
    return "" if asks.casefold() == NO_WORDS else asks


def standing(member: VM.MemberView) -> str:
    """How a member is drawn: asks (a question for you: white, a '?'), needs (your OK: red, pulsing), waiting (its
    turn over, yours: a still green ring), working (blue, breathing), stopped (amber: at a limit, to continue),
    resting (open, done for now) or closed (its session ended, or never started: dim)."""
    if member.asks:
        return "asks"
    if member.tone == "your-turn":
        return "waiting"
    if member.needs_you or member.tone.startswith("your-turn"):
        return "needs"
    if member.tone == "working":
        return "working"
    if member.tone.startswith("to-continue"):
        return "stopped"
    return "resting" if member.state in RESTING or member.tone in ("open", "aside") else "closed"


def face_of(member: VM.MemberView) -> str:
    """Its face's state (faces.STATES, 'idle', or 'closed'): how it stands, and whether it runs a command aside."""
    way = standing(member)
    return way if way != "resting" else "aside" if member.tone == "aside" or member.state == "shell" else "idle"


# Who wants something of you: each way a member can (standing), in words, and its colour.
CALLS = (("asks", "asks you", ASK), ("needs", "needs you", look.RED), ("waiting", "waits for you", look.GREEN))


def calls(view: VM.TeamView) -> list[tuple[str, str, str, list[str]]]:
    """Who of a team wants something of you, the most pressing first: (standing, words, colour, names)."""
    names = {way: [m.name for m in view.members if standing(m) == way] for way, _, _ in CALLS}
    return [(way, words, colour, names[way]) for way, words, colour in CALLS if names[way]]


def counted(names: list[str], words: str) -> str:
    """'1 asks you', '2 ask you'."""
    return f"{len(names)} {words if len(names) == 1 else words.replace('s ', ' ', 1)}"


def state_line(member: VM.MemberView, short: bool = False) -> tuple[str, str]:
    """A member's state in words, and their colour: its question when it asks one, else as its label says it."""
    way = standing(member)
    if way == "asks":
        return f"asks: {member.asks}" if question(member.asks) and not short else NO_WORDS, ASK
    words = member.label if short else teamwords.member_status_words(member)
    return words, look.DIM if way == "closed" else tone_colour(member.tone)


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
    """How many pairs of arcs cross: round the outside (or bowed inside: the same), two cross when one has
    just one end inside the other's stretch of the ring (sharing an end, they meet at that member; one
    inside another bows further)."""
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


def inward(pa: QPointF, pb: QPointF, centre: QPointF, keep_off: float) -> QPointF:
    """Where the panel Orbit's arc between two members bends: in toward the middle (never out through the
    words), past the lead (keep_off from the middle) when its chord would run through it."""
    middle = (pa + pb) * 0.5
    toward = centre - middle
    if math.hypot(toward.x(), toward.y()) >= keep_off * 2:
        return middle + toward * 0.55
    dx, dy = pb.x() - pa.x(), pb.y() - pa.y()
    length = math.hypot(dx, dy) or 1.0
    normal = QPointF(-dy / length, dx / length)
    if normal.y() < 0 or (abs(normal.y()) < 1e-9 and normal.x() < 0):
        normal = -normal
    return middle + normal * keep_off * 3  # a quadratic reaches half way to its bend: 1.5 × keep_off


def stroked(path: QPainterPath, width: float = 2.0) -> QPainterPath:
    stroker = QPainterPathStroker()
    stroker.setWidth(width)
    return stroker.createStroke(path)


def near(gap: float) -> list[pixelflow.Point]:
    """The Space's plain way, as near to the wire as a small picture needs it."""
    way = pixelflow.KINDS["plain"].points(gap)
    flat = min(1.0, OFF_WIRE / max(1.0, *(abs(point[1]) for point in way)))
    return [(point[0], point[1] * flat, *point[2:]) for point in way]


# How each goes here, yours too: slim, out and in without a turn round a head, and quicker than in the Space.
SMALL = replace(pixelflow.KINDS["plain"], points=near, leave="shot", arrive="slip", breath=0.08, part=0.55,
                speed=1.3 * pixelflow.KINDS["plain"].speed)


@dataclass
class Flight:
    """A message in the picture, from when it sets out till its wire is dark again."""

    sender: str  # nodes: member names or YOU
    receiver: str
    words: str
    colour: str
    start: float
    lands: float  # it is there (calm: its still body goes; off: at once)
    flow: pixelflow.Flow | None = None  # its squares, and where its two ends stood when they were made (off: none)
    ends: tuple[QPointF, QPointF] = (QPointF(), QPointF())

    @property
    def leaves(self) -> float:
        return self.start if self.flow is None else self.flow.leaves

    @property
    def end(self) -> float:
        """Nothing of it is to be seen any more, but its wire's light."""
        return self.lands if self.flow is None else self.flow.end


@dataclass
class Said:
    """A message as the line at the foot says it, from when it shows (its flight leaving)."""

    at: float
    sender: str
    receiver: str
    words: str
    colour: str


Line = tuple[str, float, str, bool, bool]  # words, size (px; in the panel picture points), colour, bold, fixed


@dataclass
class Plan:
    """The panel picture laid out at one size: the Orbit or the Rows, where each stands and its words go,
    and (the Orbit) whether every member's words stood clear."""

    kind: str  # "orbit" or "rows"
    spots: dict[str, QPointF]
    radius: dict[str, float]
    words: dict[str, tuple[QRectF, list[Line]]]
    ring: tuple[QPointF, float, float]
    clear: bool = True
    rows: set[str] = field(default_factory=set)  # whose words are a row (the Rows' members)


def speech(box: QRectF, tip: QPointF, wide: float = 3.6) -> QPainterPath:
    """A speech bubble's outline: a box with small corners (round when it is as wide as high), its tail to tip."""
    shape = QPainterPath()
    if box.width() <= box.height():
        shape.addEllipse(box)
    else:
        shape.addRoundedRect(box, look.RADIUS, look.RADIUS)
    x = max(box.left() + 8.0, min(box.right() - 8.0, tip.x()))
    y = max(box.top() + 7.0, min(box.bottom() - 7.0, tip.y()))
    along = math.hypot(tip.x() - x, tip.y() - y) or 1.0
    sx, sy = -(tip.y() - y) / along * wide, (tip.x() - x) / along * wide
    tail = QPainterPath()
    tail.addPolygon(QPolygonF([QPointF(x + sx, y + sy), tip, QPointF(x - sx, y - sy)]))
    tail.closeSubpath()
    return shape.united(tail)


def draw_question(p: QPainter, at: QPointF, half: float) -> None:
    """A small speech bubble with a '?': a member that asks you, at its ring's side."""
    box = QRectF(at.x() - half, at.y() - half, 2 * half, 2 * half * 0.9)
    shape = QPainterPath()
    shape.addRoundedRect(box, look.RADIUS_SMALL, look.RADIUS_SMALL)
    tail = QPainterPath(QPointF(at.x() + half * 0.1, box.bottom() - 1))
    tail.lineTo(at.x() + half * 0.9, box.bottom() + half * 0.55)
    tail.lineTo(at.x() + half * 0.9, box.bottom() - 1)
    tail.closeSubpath()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(ASK))
    p.drawPath(shape.united(tail))
    p.setFont(px_font(max(7, round(half * 1.6)), True))
    p.setPen(QColor(ASK_SIGN))
    p.drawText(box, Qt.AlignmentFlag.AlignCenter, "?")


class Beat(QObject):
    """The one clock every picture's breaths tick on. Each its own timer, the pictures breathing in a window
    (the Teams dock's cards and the Preview) asked for a paint each at its own moment, and the window composed
    and flushed itself once for each (2026-12-02: three at 30 a second, 54 flushes a second, at rest); on one
    clock their updates come in the same turn of the event loop and the window does it once a beat."""

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self.graphs: list[TeamGraph] = []  # those breathing, in the order they began
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(BREATH_MS)
        self.timer.timeout.connect(self.tick)

    def join(self, graph: TeamGraph) -> None:
        if graph not in self.graphs:
            self.graphs.append(graph)
        if not self.timer.isActive():
            self.timer.start()

    def leave(self, graph: TeamGraph) -> None:
        if graph in self.graphs:
            self.graphs.remove(graph)
        if not self.graphs:
            self.timer.stop()

    def tick(self) -> None:
        for graph in list(self.graphs):
            if isValid(graph):
                graph.on_breath()
            else:  # deleted with its window, never hidden: off the clock
                self.leave(graph)


_beat: Beat | None = None


def beat() -> Beat:
    """The application's Beat (made with the first picture that breathes)."""
    global _beat
    if _beat is None or not isValid(_beat):
        _beat = Beat(QApplication.instance())
    return _beat


class Breaths:
    """A picture's place on the Beat, asked as its own timer was (isActive, start, stop, interval, timerType)."""

    def __init__(self, graph: TeamGraph) -> None:
        self.graph = graph
        self.on = False

    def isActive(self) -> bool:
        return self.on

    def start(self) -> None:
        self.on = True
        beat().join(self.graph)

    def stop(self) -> None:
        if self.on:
            self.on = False
            beat().leave(self.graph)

    def interval(self) -> int:
        return BREATH_MS

    def timerType(self) -> Qt.TimerType:
        return beat().timer.timerType()


class TeamGraph(QWidget):
    """The Orbit. set() gives it the team (a TeamView, what was said, the members' colours, the pick)
    each poll; compact draws it for a narrow panel (small dots, a name and a word under each); panel for
    the Preview (look 2, at the panel's width: the Orbit, or the Rows where it is too narrow)."""

    member_clicked = Signal(str)
    member_menu = Signal(str, QPoint)

    def __init__(self, compact: bool = False, now: Callable[[], float] = time.monotonic,
                 panel: bool = False) -> None:
        super().__init__()
        self.compact, self.now, self.panel = compact or panel, now, panel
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
        self.rows: set[str] = set()  # the panel's Rows: whose words are a row
        self.stacked = False  # and the Rows stacked (stack_plan)
        self.plans: dict[tuple, Plan] = {}  # the panel's, for this version (each size asked)
        self.plans_version = -1
        self.watched: QWindow | None = None  # the window whose minimizing and showing it follows
        self.version = 0  # each set() and motion change: the still picture is drawn again
        self.still: QPixmap | None = None  # everything but the breathing members, while only they move
        self.over: QPixmap | None = None  # the breathing members' rings and words, on clear, laid over their glows
        self.still_key: tuple = ()
        self.words_made: dict[str, tuple[QRectF, list[Line]]] = {}  # placed_words, while nobody moves
        self.words_key: tuple = ()
        self.turned: dict[str, tuple[str, float]] = {}  # whose state changed: what its face was, and when
        self.roused = self.last_stir = -math.inf  # since when the faces move, and when one last had a reason to
        self.beat = 0
        self.frames = QTimer(self)
        self.frames.setTimerType(Qt.TimerType.PreciseTimer)
        self.frames.setInterval(FRAME_MS)
        self.frames.timeout.connect(self.on_frame)
        self.breaths = Breaths(self)  # on the Beat, with every other picture that breathes
        self.lights = QTimer(self)  # calm and off: the paint that puts a lit wire out
        self.lights.setSingleShot(True)
        self.lights.timeout.connect(self.lights_out)
        self.waker = QTimer(self)  # the window minimized or back: looked at once its state has settled
        self.waker.setSingleShot(True)
        self.waker.setInterval(0)
        self.waker.timeout.connect(self.wake)
        self.setMouseTracking(True)
        if panel:  # as high as its width asks
            policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
            policy.setHeightForWidth(True)
            self.setSizePolicy(policy)
            self.setMinimumWidth(PANEL_LEAST)
        else:
            self.setMinimumSize(180, 140) if compact else self.setMinimumSize(360, 260)

    @property
    def small(self) -> bool:
        """The narrow panel's picture (compact, not the panel one): small dots, a name and a word under each."""
        return self.compact and not self.panel

    def ground(self) -> str:
        """What the picture is drawn on: the Preview's card (look 2), else the sunken panel."""
        return look.CARD if self.panel else look.SUNKEN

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
        was = {m.name: face_of(m) for m in self.view.members} if self.view is not None and self.mode == "full" else {}
        self.turned = {name: one for name, one in self.turned.items() if now - one[1] < poses.TURN}
        self.turned |= {m.name: (was[m.name], now) for m in view.members if was.get(m.name, face_of(m)) != face_of(m)}
        self.view, self.colours, self.picked = view, colours, picked
        self.version += 1
        self.you = any(YOU in (node_of(m.sender, members), node_of(m.receiver, members)) for m in said)
        if not self.captions:  # the first look: the line at the foot says what was said last
            before = self.said_last([m for m in said if m not in new], members, colours)
            self.captions = [before] if before is not None else []
        spots = self.stands()[0] if new else {}
        for i, message in enumerate(new[-MOST_FLYING:]):
            a, b = node_of(message.sender, members), node_of(message.receiver, members)
            if a is None or b is None or a == b:
                continue
            start = now + (i * STAGGER if self.mode == "full" else 0.0)
            colour = str(colours.get(message.sender) or look.TEXT) if a != YOU else look.TEXT
            words = one_line(message.summary or message.text)
            flight = Flight(a, b, words, colour, start, start)
            if self.mode != "off":
                self.make_body(flight, len(message.text), spots)
            self.flights.append(flight)
            self.captions.append(Said(start, a, b, words, colour))
        self.captions = self.captions[-(MOST_FLYING + 1):]
        if self.panel and self.heightForWidth(self.width()) != self.height():
            self.updateGeometry()  # the Orbit and the Rows are not as high: the panel lays it out again
        self.wake()
        self.update()

    def make_body(self, flight: Flight, long: int, spots: dict[str, QPointF]) -> None:
        """Its squares, along its wire as it lies now; in the Space's measures, drawn smaller."""
        found = self.flight_path(flight, spots)
        if found is None:
            return
        path, backwards = found
        size, steps = self.body_size(), max(2, math.ceil(path.length() / 6))
        way = [path.pointAtPercent(k / steps) for k in range(steps + 1)]
        if backwards:
            way.reverse()
        a, b, own = flight.sender, flight.receiver, flight.sender == YOU
        flow = pixelflow.Flow("plain", [(at.x() / size, at.y() / size) for at in way],
                              (self.radius.get(a, 16) / size, self.radius.get(b, 16) / size),
                              (flight.colour, str(self.colours.get(b) or look.TEXT)), flight.start, own=own,
                              weight=pixelflow.weighs(long, "own" if own else "plain"), seed=pixelflow.chance(long),
                              still=self.mode == "calm", how=SMALL)
        flight.flow, flight.ends = flow, (spots[a], spots[b])
        flight.lands = flow.end if flow.still else flow.lands

    def body_size(self) -> float:
        """How large a message's body is against the Space's."""
        return BODY if self.panel else 0.5 if self.small else 0.8 * self.sizes()[1]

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
        self.turned = {}
        self.came, self.went, self.was, self.drawn, self.boxes = set(), {}, {}, {}, {}
        self.order = []
        self.moved_at = -math.inf
        self.version += 1
        self.wake()
        self.update()

    def set_motion(self, mode: str) -> None:
        if mode != self.mode:
            self.mode = mode
            self.flights = []  # they were on their way as it was before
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
        if self.mode != "full":
            return False
        return any(max(f.end, f.lands + GLOW_SECONDS) > now for f in self.flights) or now - self.moved_at < MOVE_SECONDS

    def breathing(self) -> bool:
        return bool(self.moving())

    def moving(self) -> set[str]:
        """The members whose faces move (full motion): all who are in, while one of them is at work or wants something
        or a message flies, and till a moment after. Drawn over the still picture of the rest."""
        if self.mode != "full" or self.view is None:
            return set()
        now = self.now()
        turned = {name for name, (_, at) in self.turned.items() if now - at < poses.TURN}
        if (turned or any(face_of(m) in faces.ALIVE for m in self.view.members)
                or any(f.start <= now < f.lands + poses.FELT for f in self.flights)):
            if now - self.last_stir > CALMS:
                self.roused = now
            self.last_stir = now
        elif now - self.last_stir > CALMS:
            return set()
        return {m.name for m in self.view.members if face_of(m) != "closed"} | (turned & set(self.names))

    def stir(self, now: float) -> float:
        """How much of their own way the faces go: up as they wake, down before they stand still."""
        return poses.smooth((now - self.roused) / 0.6) * (1.0 - poses.smooth((now - self.last_stir - 0.1) / (CALMS - 0.2)))

    def can_move(self) -> bool:
        """Shown, its window not minimized, and not behind another tab (a panel tabbed away stays
        'visible', moved out of sight)."""
        return self.isVisible() and not self.window().isMinimized() and not self.visibleRegion().isEmpty()

    def wake(self) -> None:
        """Run the frames while something moves, the breaths while only members breathe, nothing else."""
        now = self.now()
        self.flights = [f for f in self.flights if max(f.end, f.lands + LIT_SECONDS) > now]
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
        ends = [f.lands + LIT_SECONDS for f in self.flights] + [f.end for f in self.flights]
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
        """Only round the members that move; one that waits or rests not each time (poses.beats)."""
        if self.view is None or not self.can_move():
            self.wake()
            return
        now, moving = self.now(), self.moving()
        if not moving:
            self.wake()
            self.update()  # they stand still from here
            return
        self.beat += 1
        for i, member in enumerate(m for m in self.view.members if m.name in moving):
            name, r = member.name, self.radius.get(member.name, 20)
            if self.stir(now) >= 1.0 and name not in self.turned and (i + self.beat) % poses.beats(face_of(member), name, now, r):
                continue
            if name in self.drawn:
                # the pulse reaches r + 3 + 11 x its scale and its pen: only that changes on a breath (the heads and
                # words over it are the still over layer, drawn again where it is asked)
                spot, reach = self.drawn[name], max((2.3 if name in self.turned else 1.95) * r, r + 4 + 14 * self.aura_scale(name))  # a z goes up as far
                self.update(QRectF(spot.x() - reach, spot.y() - reach, reach * 2, reach * 2).toAlignedRect())

    def face_rect(self, name: str, spot: QPointF) -> QRect:
        """As far as a face reaches, with all it does."""
        reach = (2.3 if name in self.turned else 1.95) * self.radius.get(name, 20)  # a hat in the air
        return QRectF(spot.x() - reach, spot.y() - reach, reach * 2, reach * 2).toAlignedRect()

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

    # --- the panel picture: the Orbit, or the Rows where it is too narrow -------------------------

    def hasHeightForWidth(self) -> bool:
        return self.panel or super().hasHeightForWidth()

    def heightForWidth(self, width: int) -> int:
        if not self.panel:
            return super().heightForWidth(width)
        if self.view is None or not self.view.members:
            return 120
        if self.fits(width):
            return self.orbit_height(width)
        return self.rows_height(width)

    def sizeHint(self) -> QSize:
        return QSize(340, self.heightForWidth(340)) if self.panel else super().sizeHint()

    def orbit_height(self, width: int) -> int:
        n = len(self.view.members) if self.view is not None else 0
        if n <= 3:  # the lead and two others at most: side by side, on a line
            return round(ORBIT_LINE + PANEL_FOOT)
        return round(max(ORBIT_LOW, min(ORBIT_HIGH, width * (0.50 if n <= 5 else 0.56))) + PANEL_FOOT)

    def rows_height(self, width: int) -> int:
        n = len(self.view.members) if self.view is not None else 0
        rows = n if self.stacks(width) else max(n - 1, 3)  # stacked, the lead is a row too
        return round(ROWS_TOP + ROW * rows + 8 + PANEL_FOOT)

    def stacks(self, width: float) -> bool:
        """Whether the Rows stack (the lead a row over the others, each row its name over its state word):
        where a row beside the lead would cut a member's name short."""
        others = self.others()[1]
        room = width - 10 - (min(150.0, max(width * 0.2, min(96.0, width * 0.45))) + ROW_R + ROW_GAP)
        metrics = QFontMetricsF(ui(NAME_PT, True))
        return any(metrics.horizontalAdvance(name) + 10 > room * NAME_SHARE for name in others)

    def fits(self, width: int) -> bool:
        """Whether the Orbit fits this width: laid out as high as it would be, every member's name and
        state word stand clear of the others', of the rings and of the wires."""
        return self.plan(width, self.orbit_height(width), "orbit").clear

    def plan(self, width: float, height: float, kind: str | None = None) -> Plan:
        """The panel picture laid out at this size (the Orbit where it fits the width, else the Rows),
        made once for each size in each version."""
        if self.plans_version != self.version:
            self.plans, self.plans_version = {}, self.version
        kind = kind or ("orbit" if self.fits(round(width)) else "rows")
        key = (kind, round(width), round(height), self.you, tuple(self.order))
        if key not in self.plans:
            self.plans[key] = self.orbit_plan(width, height) if kind == "orbit" else self.rows_plan(width, height)
        return self.plans[key]

    def others(self) -> tuple[str | None, list[str]]:
        """The lead (None among peers or when it is not in the team) and the others in their order."""
        assert self.view is not None
        names = {m.name for m in self.view.members}
        lead = self.view.lead if self.view.lead in names else None
        others = [name for name in self.order if name in names and name != lead]
        others += [m.name for m in self.view.members if m.name not in others and m.name != lead]
        return lead, others

    def label_lines(self, member: VM.MemberView) -> list[Line]:
        """A member's words in the Orbit: its name (★ for the lead) and its state word, elided past
        LABEL_MOST; model and context are in the lines below the picture."""
        way = standing(member)
        closed = way == "closed"
        own = look.DIM if closed else self.colours.get(member.name, look.TEXT)
        state, tone = state_line(member)
        star = "★ " if member.lead and self.view is not None and not self.view.peers else ""
        lines = [(star + member.name, NAME_PT, own, True, False),
                 (state, STATE_PT, tone, way in LOUD, False)]
        return [(QFontMetricsF(line_font(size, bold, fixed, True)).elidedText(words, Qt.TextElideMode.ElideRight,
                                                                              LABEL_MOST - 10),
                 size, colour, bold, fixed) for words, size, colour, bold, fixed in lines]

    @staticmethod
    def label_size(lines: list[Line]) -> tuple[float, float]:
        width = max(QFontMetricsF(line_font(size, bold, fixed, True)).horizontalAdvance(words)
                    for words, size, _, bold, fixed in lines) + 10
        return width, sum(step(size) for _, size, _, _, _ in lines) + 2

    def orbit_plan(self, width: float, height: float) -> Plan:
        """The Orbit at this size: the lead in the middle, the others evenly round it on a ring as wide
        and high as their words let it be, each one's words on the outside (over it at the top, under it
        elsewhere); the lead's under it. clear: every member's words inside the picture at their member,
        on no other words, no ring and no wire of other members (the lead's sit on their backing in the
        middle, where its wires start)."""
        assert self.view is not None
        lead, others = self.others()
        members = {m.name: m for m in self.view.members}
        n = len(others)
        r = ORBIT_R if n <= MOST_ORDERED else ORBIT_R_CROWD
        lead_r = r * 1.3
        band = height - PANEL_FOOT
        lines = {name: self.label_lines(members[name]) for name in [*([lead] if lead else []), *others]}
        size = {name: self.label_size(made) for name, made in lines.items()}
        angles = [math.radians(angle) for angle in slot_angles(n)]
        over = {name: math.sin(angle) < -0.35 for name, angle in zip(others, angles)}
        room_x = [(width / 2 - PANEL_MARGIN - max(r, size[name][0] / 2)) / abs(math.cos(angle))
                  for name, angle in zip(others, angles) if abs(math.cos(angle)) > 1e-6]
        rx = max(24.0, min(room_x, default=width / 2 - PANEL_MARGIN))
        if n == 1 and lead:  # the two side by side, the pair in the middle
            rx = min(rx, width / 2 - PANEL_MARGIN - max(lead_r, size[lead][0] / 2), 140.0)
        ups = [(-math.sin(a), r + (GAP + size[name][1] if over[name] else 0.0)) for name, a in zip(others, angles)]
        downs = [(math.sin(a), r + (0.0 if over[name] else GAP + size[name][1])) for name, a in zip(others, angles)]
        if lead:
            ups.append((0.0, lead_r))
            downs.append((0.0, lead_r + GAP + size[lead][1]))
        room = band - 2 * PANEL_MARGIN

        def reach(ry: float, parts: list[tuple[float, float]]) -> float:
            return max(c * ry + k for c, k in parts)

        low, high = 0.0, rx
        for _ in range(30):
            middle = (low + high) / 2
            low, high = (middle, high) if reach(middle, ups) + reach(middle, downs) <= room else (low, middle)
        ry = low
        top = reach(ry, ups)
        slack = max(0.0, room - top - reach(ry, downs))
        centre = QPointF(width / 2 + (rx / 2 if n == 1 and lead else 0.0), PANEL_MARGIN + top + slack / 2)
        spots = {lead: centre} if lead else {}
        for name, angle in zip(others, angles):
            spots[name] = QPointF(centre.x() + rx * math.cos(angle), centre.y() + ry * math.sin(angle))
        radius = {name: lead_r if name == lead else r for name in spots}
        words: dict[str, tuple[QRectF, list[Line]]] = {}
        for name, spot in spots.items():
            wide, high_ = size[name]
            if over.get(name, False):
                box = QRectF(spot.x() - wide / 2, spot.y() - radius[name] - GAP - high_, wide, high_)
            else:
                box = QRectF(spot.x() - wide / 2, spot.y() + radius[name] + GAP, wide, high_)
            box.moveLeft(max(2.0, min(box.left(), width - 2 - wide)))
            words[name] = (box, lines[name])
        if self.you:
            radius[YOU] = 9.0
            spots[YOU] = QPointF(4 + 17, height - PANEL_FOOT / 2)
        plan = Plan("orbit", spots, radius, words, (centre, rx, ry))
        plan.clear = self.stands_clear(plan, width, band, lead)
        return plan

    def stands_clear(self, plan: Plan, width: float, band: float, lead: str | None) -> bool:
        """Whether every member's words in this Orbit stand clear (orbit_plan says of what)."""
        spots, radius = plan.spots, plan.radius
        members = [name for name in spots if name != YOU]
        for one, other in ((a, b) for k, a in enumerate(members) for b in members[k + 1:]):
            gap = math.dist(spots[one].toTuple(), spots[other].toTuple())
            if gap < radius[one] + radius[other] + 4:
                return False  # rings on rings
        rings = [(spots[name], radius[name]) for name in members]
        wires = {pair: stroked(self.panel_wire(*pair, spots, plan)) for pair in pairs_of(self.view)
                 if pair[0] in spots and pair[1] in spots}
        boxes = list(plan.words.items())
        for k, (name, (box, _)) in enumerate(boxes):
            if box.top() < 1 or box.bottom() > band or box.left() < 1 or box.right() > width - 1:
                return False
            if not box.left() <= spots[name].x() <= box.right():
                return False  # pushed off its member by the picture's edge
            if any(box.intersects(other.adjusted(-1, -1, 1, 1)) for _, (other, _) in boxes[k + 1:]):
                return False
            if self.meets(box, [], rings):
                return False
            if name != lead and any(name not in pair and path.intersects(box) for pair, path in wires.items()):
                return False
        return True

    def rows_plan(self, width: float, height: float) -> Plan:
        """The Rows: the lead on the left, half way down the rows; each other member a row (its ring, then
        its name, state word, model and context)."""
        assert self.view is not None
        if self.stacks(width):
            return self.stack_plan(width, height)
        lead, others = self.others()
        members = {m.name: m for m in self.view.members}
        col = min(150.0, max(width * 0.2, min(96.0, width * 0.45)))  # narrower only in the narrowest panel
        spots: dict[str, QPointF] = {}
        radius: dict[str, float] = {}
        words: dict[str, tuple[QRectF, list[Line]]] = {}
        right = width - 10
        for k, name in enumerate(others):
            spot = QPointF(col, ROWS_TOP + ROW * k + ROW / 2)
            spots[name], radius[name] = spot, ROW_R
            left = spot.x() + ROW_R + ROW_GAP
            words[name] = (QRectF(left, spot.y() - 9, max(10.0, right - left), 18), self.row_lines(members[name], width))
        if lead:
            spot = QPointF(28, ROWS_TOP + ROW * max(len(others), 1) / 2)
            spots[lead], radius[lead] = spot, ROWS_LEAD_R
            made = self.label_lines(members[lead])
            wide, high = self.label_size(made)
            wide = min(wide, col - ROW_R - 6)
            box = QRectF(max(2.0, spot.x() - wide / 2), spot.y() + ROWS_LEAD_R + GAP, wide, high)
            words[lead] = (box, [(QFontMetricsF(line_font(size, bold, fixed, True)).elidedText(
                said, Qt.TextElideMode.ElideRight, wide - 4), size, colour, bold, fixed)
                for said, size, colour, bold, fixed in made])
        if self.you:
            radius[YOU] = 9.0
            spots[YOU] = QPointF(4 + 17, height - PANEL_FOOT / 2)
        return Plan("rows", spots, radius, words, (spots.get(lead, QPointF(28, height / 2)), col, 0.0),
                    rows=set(others))

    def stack_plan(self, width: float, height: float) -> Plan:
        """The stacked Rows (a narrow panel, the Teams dock): the lead the first row, then the others, each
        its ring at the left and its words beside it, its name over its state word (its model and context
        right of its name where the panel is wide enough); the wires arcs on the rings' left."""
        assert self.view is not None
        lead, others = self.others()
        members = {m.name: m for m in self.view.members}
        spots: dict[str, QPointF] = {}
        radius: dict[str, float] = {}
        words: dict[str, tuple[QRectF, list[Line]]] = {}
        left = STACK_COL + STACK_LEAD_R + ROW_GAP  # every row's words in line, clear of the lead's pulse too
        for k, name in enumerate(([lead] if lead else []) + others):
            spot = QPointF(STACK_COL, ROWS_TOP + ROW * k + ROW / 2)
            spots[name], radius[name] = spot, STACK_LEAD_R if name == lead else ROW_R
            lines = self.row_lines(members[name], width)
            if name == lead and self.view is not None and not self.view.peers:
                words_, size, colour, bold, fixed = lines[0]
                lines[0] = ("★ " + words_, size, colour, bold, fixed)
            words[name] = (QRectF(left, spot.y() - ROW / 2 + 1, max(10.0, width - 10 - left), ROW - 2), lines)
        if self.you:
            radius[YOU] = 9.0
            spots[YOU] = QPointF(4 + 17, height - PANEL_FOOT / 2)
        return Plan("stack", spots, radius, words, (spots.get(lead, QPointF(STACK_COL, height / 2)), STACK_COL, 0.0),
                    rows=set(words))

    def row_lines(self, member: VM.MemberView, width: float) -> list[Line]:
        """A row's words: its name, its state word, and (where the panel is wide enough) its model and
        context, elided as the row is drawn."""
        way = standing(member)
        closed = way == "closed"
        own = look.DIM if closed else self.colours.get(member.name, look.TEXT)
        state, tone = state_line(member)
        lines: list[Line] = [(member.name, NAME_PT, own, True, False),
                             (state, FACTS_PT, tone, way in LOUD, False)]
        facts = facts_line(member)
        if facts and width > ROWS_FACTS_FROM:
            lines.append((facts, FACTS_PT, look.DIM if closed else look.QUIET, False, True))
        return lines

    def panel_wire(self, a: str, b: str, spots: dict[str, QPointF], plan: Plan) -> QPainterPath:
        """The panel picture's wire from a to b: from your corner a bend up; in the Orbit straight from the
        lead, bowed in between two members; in the Rows a fan out from the lead, a loop through the gap
        on the rows' left between two members; stacked, arcs out on the rings' left."""
        pa, pb = spots[a], spots[b]
        path = QPainterPath(pa)
        lead = self.view.lead if self.view is not None else None
        if plan.kind == "stack":  # arcs out to the left, the farther apart the wider, inside the picture
            far = min((STACK_COL - 3) / 0.75, 8 + 6 * abs(pa.y() - pb.y()) / ROW)
            path.cubicTo(QPointF(pa.x() - far, pa.y()), QPointF(pb.x() - far, pb.y()), pb)
        elif YOU in (a, b):
            path.quadTo(QPointF(pa.x(), pb.y()) if a == YOU else QPointF(pb.x(), pa.y()), pb)
        elif plan.kind == "rows":
            if lead in (a, b):
                dx = (pb.x() - pa.x()) * 0.55
                path.cubicTo(QPointF(pa.x() + dx, pa.y()), QPointF(pb.x() - dx, pb.y()), pb)
            else:
                far = 26 + 12 * abs(pa.y() - pb.y()) / ROW
                path.cubicTo(QPointF(pa.x() - far, pa.y()), QPointF(pb.x() - far, pb.y()), pb)
        elif lead in (a, b):
            path.lineTo(pb)
        else:
            keep_off = plan.radius[lead] + 6 if lead is not None and lead in plan.radius else 0.0
            path.quadTo(inward(pa, pb, plan.ring[0], keep_off), pb)
        return path

    def panel_now(self) -> Plan:
        return self.plan(self.width(), self.height())

    # --- where things are -------------------------------------------------------------------------

    def area(self) -> QRectF:
        return QRectF(self.rect())

    def sizes(self) -> tuple[float, float]:
        """A member's radius, and how large the words are against the Preview's (1 there)."""
        if self.small:
            return 10.0, 0.8
        if self.panel:
            return ORBIT_R, 1.0
        rect = self.area()
        r = max(14.0, min(26.0, min(rect.width(), rect.height()) * 0.062))
        return r, max(0.9, min(1.3, r / 16))

    def lines_kept(self, n: int) -> int:
        """How many lines go under each of n members: all three (name, state, model) while they fit, the
        name and state in a crowd, the name alone in a bigger one (hovering says the rest); the panel's
        Orbit, the name and state."""
        if self.panel:
            return 2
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
        if self.panel:
            return PANEL_FOOT
        return 16.0 if self.small else 22 * self.sizes()[1]

    def you_size(self) -> tuple[float, float]:
        if self.panel:
            return 34.0, 18.0
        return (26.0, 12.0) if self.small else (32 * self.sizes()[1], 15 * self.sizes()[1])

    def stands(self) -> tuple[dict[str, QPointF], QPointF]:
        """Where each member stands now (and you, when you wrote), and the middle: the lead there, the
        others round it as high and wide as the picture lets their words and the line at the foot be."""
        view = self.view
        rect = self.area()
        if view is None:
            return {}, rect.center()
        if self.panel:
            plan = self.panel_now()
            self.ring, self.radius, self.rows = plan.ring, dict(plan.radius), plan.rows
            self.stacked = plan.kind == "stack"
            self.slots = [math.radians(angle) for angle in slot_angles(len(self.others()[1]))]
            return dict(plan.spots), plan.ring[0]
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
        members, a bend up from your corner (the panel picture's: panel_wire)."""
        if self.panel and self.view is not None:
            return self.panel_wire(a, b, spots, self.panel_now())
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
        state, tone = state_line(member)
        star = "★ " if member.lead and self.view is not None and not self.view.peers else ""
        sizes = self.line_sizes(kept)
        lines: list[Line] = [(star + member.name, sizes[0], own, True, False)]
        if self.small and kept > 1:
            lines.append((state_line(member, short=True)[0], sizes[1], tone, False, False))
        elif kept > 1:
            lines.append((state, sizes[1], tone, way in LOUD, False))
            facts = facts_line(member)
            if facts and kept > 2:
                lines.append((facts, sizes[2], look.MUTED if way not in ("closed", "resting") else look.DIM, False,
                              True))
        room = self.area().width() - 10 if self.small else min(self.area().width() - 10, 230 * self.sizes()[1])
        return [(QFontMetricsF(line_font(size, bold, fixed, False)).elidedText(words, Qt.TextElideMode.ElideRight,
                                                                               room),
                 size, colour, bold, fixed) for words, size, colour, bold, fixed in lines]

    def placed_words(self, spots: dict[str, QPointF], grow: dict[str, float]) -> dict[str, tuple[QRectF, list[Line]]]:
        """Where each member's words go: under it (out to its side of the ring when it stands to a side),
        over it, or beside it (away from the middle first), the first of those that meets no ring and no
        words placed before, else the one that meets least; inside the picture, over the line at the
        foot, either way. The lead's first. The panel picture's are laid out with it (plan), moving with
        their member while it makes room."""
        if self.view is None:
            return {}
        if self.panel:
            plan = self.panel_now()
            return {name: (box.translated(spots[name] - plan.spots[name]), lines)
                    for name, (box, lines) in plan.words.items()
                    if name in spots and name in plan.spots and grow.get(name, 1.0) >= 1}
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
            width = max(QFontMetricsF(line_font(size, bold, fixed, False)).horizontalAdvance(words)
                        for words, size, _, bold, fixed in lines) + 8
            height = sum(size + 3.5 for _, size, _, _, _ in lines) + 2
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
            p.fillRect(event.rect(), QColor(self.ground()))
            p.setPen(QColor(look.DIM))
            p.setFont(ui(STATE_PT) if self.panel else ui(9))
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
            for member in self.view.members:
                if member.name in moving and member.name in spots:
                    self.draw_aura(p, member, spots[member.name], 1.0, now)
            p.drawPixmap(0, 0, over)
            for member in self.view.members:
                if member.name in moving and member.name in spots and event.region().intersects(
                        self.face_rect(member.name, spots[member.name])):
                    self.draw_alive(p, member, spots[member.name], 1.0, now)
        else:
            p.fillRect(event.rect(), QColor(self.ground()))
            self.draw_scene(p, spots, centre, grow, words, now)
        self.draw_riders(p, spots, now)
        self.draw_bubbles(p, spots, now)

    def still_picture(self, spots: dict[str, QPointF], centre: QPointF, words: dict, moving: set[str],
                      now: float) -> tuple[QPixmap, QPixmap]:
        """The picture while only members' faces move, without them, and their heads and words on clear (to lay
        over their pulses): drawn once for each set(), size and motion, so a breath draws only eyes and rings."""
        ratio = self.devicePixelRatioF()
        key = (self.version, self.width(), self.height(), ratio, frozenset(moving))
        if self.still is None or self.over is None or self.still_key != key:
            layers = []
            for ground in (QColor(self.ground()), QColor(0, 0, 0, 0)):
                picture = QPixmap(round(self.width() * ratio), round(self.height() * ratio))
                picture.setDevicePixelRatio(ratio)
                picture.fill(ground)
                q = QPainter(picture)
                try:
                    q.setRenderHint(QPainter.RenderHint.Antialiasing)
                    q.setRenderHint(QPainter.RenderHint.TextAntialiasing)
                    if not layers:
                        self.draw_scene(q, spots, centre, {name: 1.0 for name in spots}, words, now, skip=moving)
                    else:
                        assert self.view is not None
                        for member in self.view.members:
                            if member.name in moving and member.name in spots:
                                self.draw_member(q, member, spots[member.name], 1.0)
                                if member.name in words:
                                    self.draw_label(q, member.name, words[member.name])
                finally:  # left open, it would end the program with the picture
                    q.end()
                layers.append(picture)
            self.still, self.over = layers
            self.still_key = key
        assert self.still is not None and self.over is not None
        return self.still, self.over

    def draw_scene(self, p: QPainter, spots: dict[str, QPointF], centre: QPointF, grow: dict[str, float],
                   words: dict, now: float, skip: set[str] | frozenset[str] = frozenset()) -> None:
        """Everything but the riders and bubbles; the members in skip left out (they breathe over it)."""
        assert self.view is not None
        if self.view.lead is None and not self.small:
            p.setPen(QColor(look.DIM))
            p.setFont(ui(STATE_PT) if self.panel else ui_px(round(11 * self.sizes()[1])))
            p.drawText(QRectF(centre.x() - 60, centre.y() - 9, 120, 18), Qt.AlignmentFlag.AlignCenter, "peers")
        self.draw_wires(p, spots, now)
        bodies = self.bodies(spots, now)
        pixelflow.paint(p, [square for _, body in bodies for square in body.under])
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
            caught = 1 + CATCH_SWELL * self.catch(member.name, now)
            self.draw_member(p, member, spots[member.name], grow.get(member.name, 1.0) * caught)
            self.draw_alive(p, member, spots[member.name], grow.get(member.name, 1.0) * caught, now)
        pixelflow.paint(p, [square for _, body in bodies for square in body.over])
        for member in shown:
            if member.name in words:
                self.draw_label(p, member.name, words[member.name])
        if YOU in spots:
            self.draw_you(p, spots[YOU])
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
            return 0.25 + 0.75 * in_out((now - flight.start) / (flight.lands - flight.start))
        return max(0.0, 1 - ease_out((now - flight.lands) / GLOW_SECONDS))

    def catch(self, name: str, now: float) -> float:
        """How far a member's ring is swollen by a message it just caught (full motion; 0 else)."""
        if self.mode != "full":
            return 0.0
        return max((swell((now - f.lands) / CATCH_SECONDS) for f in self.flights
                    if f.receiver == name and 0 <= now - f.lands < CATCH_SECONDS), default=0.0)

    def wire_width(self, count: int) -> float:
        if self.panel:
            return 1.0 + 0.35 * min(count, 6)
        return (0.8 + 0.35 * min(count, 6)) if self.small else (1.2 + 0.5 * min(count, 6)) * self.sizes()[1]

    def draw_wires(self, p: QPainter, spots: dict[str, QPointF], now: float) -> None:
        p.setBrush(Qt.BrushStyle.NoBrush)
        for (a, b), count in self.pairs().items():
            if a in spots and b in spots:
                p.setPen(QPen(QColor(WIRE), self.wire_width(count), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawPath(self.wire(a, b, spots))
        size = 1.0 if self.panel else 0.8 if self.small else self.sizes()[1]
        for flight in self.flights:
            light = self.lit(flight, now)
            found = self.flight_path(flight, spots) if light > 0 else None
            if found is not None:
                p.setPen(QPen(tinted(flight.colour, 140 * light), (1.6 + 1.6 * light) * size, Qt.PenStyle.SolidLine,
                              Qt.PenCapStyle.RoundCap))
                p.drawPath(found[0])

    def bodies(self, spots: dict[str, QPointF], now: float) -> list[tuple[Flight, pixelflow.Frame]]:
        """The squares of each message on its way, moved with its two ends where those went since (members making room)."""
        size, out = self.body_size(), []
        for flight in self.flights:
            if flight.flow is None or not flight.start <= now < flight.end or not {flight.sender, flight.receiver} <= spots.keys():
                continue
            a, b = spots[flight.sender] - flight.ends[0], spots[flight.receiver] - flight.ends[1]
            out.append((flight, flight.flow.frame(now, (size, 0.0, 0.0), ((a.x(), a.y()), (b.x(), b.y())),
                                                   self.devicePixelRatioF(), size)))
        return out

    def caption(self, now: float) -> list[tuple[Said, float]]:
        """What the line at the foot says now, each with how much it shows: the latest message, the one
        before fading out under it for a moment as it comes in (full motion)."""
        shown = [said for said in self.captions if said.at <= now]
        if not shown:
            return []
        since = now - shown[-1].at
        if self.mode == "full" and len(shown) > 1 and since < CAPTION_FADE:
            share = in_out(since / CAPTION_FADE)
            return [(shown[-2], 1 - share), (shown[-1], share)]
        return [(shown[-1], 1.0)]

    def foot(self) -> QRectF:
        """The line at the foot, right of your corner when it is drawn."""
        rect = self.area()
        height = self.foot_height()
        left = rect.left() + (self.you_size()[0] + 10 if self.you else 6 if not self.panel else 10)
        return QRectF(left, rect.bottom() - height, rect.right() - (10 if self.panel else 6) - left, height)

    def draw_caption(self, p: QPainter, now: float) -> None:
        """'lead → api  Add POST /checkout…': who to whom in the sender's colour, then the words; the
        newer rising into place as the older fades (the panel picture's under a hairline)."""
        box = self.foot()
        if self.panel:
            p.setPen(QPen(QColor(look.LINE), 1))
            p.drawLine(QPointF(0, box.top() + 0.5), QPointF(self.width(), box.top() + 0.5))
            bold, plain = ui(CAPTION_PT, True), ui(CAPTION_PT)
        else:
            size = 9.0 if self.small else 11.5 * self.sizes()[1]
            bold, plain = ui_px(round(size), True), ui_px(round(size))
        middle = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        newest = self.caption(now)
        for k, (said, show) in enumerate(newest):
            if show <= 0:
                continue
            line = box.translated(0, CAPTION_RISE * (1 - show)) if k == len(newest) - 1 else box
            head = QFontMetricsF(bold).elidedText(f"{said.sender} → {said.receiver}  ", Qt.TextElideMode.ElideRight,
                                                  box.width() * (0.45 if self.panel else 0.6))
            used = QFontMetricsF(bold).horizontalAdvance(head)
            p.setFont(bold)
            p.setPen(tinted(said.colour, 255 * show))
            p.drawText(line, middle, head)
            p.setFont(plain)
            p.setPen(tinted(look.TEXT, 235 * show))
            p.drawText(line.adjusted(used, 0, 0, 0), middle,
                       QFontMetricsF(plain).elidedText(said.words, Qt.TextElideMode.ElideRight, box.width() - used))

    def draw_riders(self, p: QPainter, spots: dict[str, QPointF], now: float) -> None:
        """The first words of each message in flight, riding over its head (full motion, wide only)."""
        if self.mode != "full" or self.compact or not self.words_over:
            return
        font = ui(8.2)
        metrics = QFontMetricsF(font)
        for flight, body in self.bodies(spots, now):
            if not body.boxes:
                continue
            left, top, right, _ = body.boxes[0]
            head = QPointF((left + right) / 2, top + 8)
            share = clamp((now - flight.start) / (flight.end - flight.start))
            fade = min(ease(share / 0.15), ease((1 - share) / 0.2))
            text = metrics.elidedText(flight.words, Qt.TextElideMode.ElideRight, 250)
            box = QRectF(head.x() - 60, head.y() - 34, metrics.horizontalAdvance(text) + 16, 20)
            box.moveLeft(max(4.0, min(box.left(), self.area().width() - box.width() - 4)))
            box.moveTop(max(4.0, box.top()))
            p.setPen(QPen(tinted(flight.colour, 150 * fade), 1))
            p.setBrush(tinted("#161616", 235 * fade))
            p.drawRoundedRect(box, look.RADIUS, look.RADIUS)  # look 2: corners 4 px at most
            p.setFont(font)
            p.setPen(tinted(look.TEXT, 255 * fade))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def bubbles(self, now: float) -> list[tuple[Flight, float]]:
        """The messages landed a moment ago, the newest for each receiver (the one said last, not the one
        that landed last: a short hop said later can land first), with how long ago: what the wide picture
        shows over them (not in the narrow one, not with motion off, not with words_over off)."""
        if self.compact or self.mode == "off" or not self.words_over:
            return []
        newest: dict[str, tuple[Flight, float]] = {}
        for flight in self.flights:  # oldest first: a newer one landed takes its receiver's bubble
            since = now - flight.lands
            if 0 <= since < BUBBLE_SECONDS:
                newest[flight.receiver] = (flight, since)
        return list(newest.values())

    def draw_bubbles(self, p: QPainter, spots: dict[str, QPointF], now: float) -> None:
        """Each bubble pops up over its receiver, its tail at it, and fades as it goes (calm: it just shows)."""
        font = ui(8.8)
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
            outline.addRoundedRect(box, look.RADIUS, look.RADIUS)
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
        p.setPen(QPen(QColor("#3a3a3a"), 1.1 if self.panel else 1.2, Qt.PenStyle.DashLine))
        p.setBrush(QColor("#0d0d0d"))
        box = QRectF(spot.x() - width / 2, spot.y() - high / 2, width, high)
        p.drawRoundedRect(box, look.RADIUS, look.RADIUS)
        p.setFont(ui(STATE_PT, True) if self.panel else ui_px(round(high * 0.68), True))
        p.setPen(QColor(look.TEXT))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, "you")

    def head_at(self, name: str, grow: float) -> tuple[float, float, float]:
        """A member's head's radius, its state ring's, and how large its signs are."""
        r = self.radius.get(name, 16) * grow
        size = max(0.7, min(1.3, r / 13.0))
        return max(0.0, r - 1.0), r + 2.6 * size, size

    def draw_aura(self, p: QPainter, member: VM.MemberView, spot: QPointF, grow: float, now: float) -> None:
        """What goes out from a member, under its head and its words: the red pulse of one that needs your OK, the
        slower white one of one that asks you, the ripple of a message landing (full motion only)."""
        name = member.name
        r = self.radius.get(name, 16) * grow
        if r <= 0.5:
            return
        full = self.mode == "full"
        scale = self.aura_scale(name)
        if full:
            faces.pulse(p, spot, self.head_at(name, grow)[1], face_of(member), 255.0, now, scale, cli=member.cli)
        if full:
            p.setBrush(Qt.BrushStyle.NoBrush)
            for flight in self.flights:  # a message arriving: a ripple
                since = now - flight.lands
                if flight.receiver == name and 0 <= since < RIPPLE_SECONDS:
                    e = ease_out(since / RIPPLE_SECONDS)
                    reach = r + 2 + e * 14 * scale
                    p.setPen(QPen(tinted(flight.colour, 200 * (1 - e)), 1.5))
                    p.drawEllipse(spot, reach, reach)

    def aura_scale(self, name: str) -> float:
        """How large a member's pulse and ripple are against the Preview's Orbit (a row's: in ROW_GAP)."""
        return 0.6 if self.small else 0.5 if name in self.rows else self.sizes()[1]

    def whose(self, name: str) -> str:
        """Whose face a member's is (facemarks)."""
        return f"{self.view.name}/{name}" if self.view is not None else name

    def fill_of(self, member: VM.MemberView) -> QColor:
        """A member's head's colour (under its face): its own, darker at rest, and more so closed."""
        way = face_of(member)
        return QColor(faces.head_colour(self.closed_ink(member) if way == "closed" else self.colours.get(member.name, look.TEXT), way))

    def draw_member(self, p: QPainter, member: VM.MemberView, spot: QPointF, grow: float) -> None:
        """A member's face as in the Space, as it stands (its words apart); what moves of it is draw_alive's."""
        name, way = member.name, face_of(member)
        r, reach, size = self.head_at(name, grow)
        if r <= 0.5:
            return
        if name == self.picked:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(self.colours.get(name, look.TEXT)), 1.4, Qt.PenStyle.DotLine))
            p.drawEllipse(spot, r + 8, r + 8)
        lead = self.leads(member)
        if name in self.moving():  # its face is draw_alive's, here what stands round it
            (faces.track if way in faces.TURNING else faces.ring)(p, spot, reach, way, 255.0, size=size, cli=member.cli)
        elif way == "closed":
            faces.closed(p, spot, r, member.cli, self.closed_ink(member), 255.0, lead=lead, key=self.whose(name))
        else:
            faces.ring(p, spot, reach, way, size=size, cli=member.cli)
            faces.head(p, spot, r, member.cli, self.colours.get(name, look.TEXT), way, lead=lead,
                       key=self.whose(name))
            faces.eyes(p, spot, r, way, key=self.whose(name))
            faces.badge(p, spot, r, way, faces.mark_of(member.label, member.tone), size=size, cli=member.cli)
        if way == "asks":  # at its side: its words are over it or under it
            draw_question(p, QPointF(spot.x() - r - 3.0, spot.y() - r * 0.2), clamp(r / 16.0) * 2.0 + 5.0)
        if member.unread:
            badge = QPointF(spot.x() + r * 0.8, spot.y() + r * 0.8)  # its state's sign is over it
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(look.ORANGE))
            p.drawEllipse(badge, 7, 7)
            p.setFont(px_font(9, True))
            p.setPen(QColor(look.BLACK))
            p.drawText(QRectF(badge.x() - 7, badge.y() - 7, 14, 14), Qt.AlignmentFlag.AlignCenter, str(member.unread))

    def draw_alive(self, p: QPainter, member: VM.MemberView, spot: QPointF, grow: float, now: float) -> None:
        """A member's face while it moves (full motion), over what stands round it: in its pose, going over from the one
        it had, with its turning ring and its sign."""
        name, way = member.name, face_of(member)
        r, reach, size = self.head_at(name, grow)
        if self.mode != "full" or r <= 0.5 or name not in self.moving():
            return
        lead, own = self.leads(member), self.colours.get(name, look.TEXT)
        before, at = self.turned.get(name, ("", -math.inf))
        since = now - at
        part = poses.smooth(since / 0.4)
        shut = part if way == "closed" else 1 - part if before == "closed" else 0.0
        tint = self.closed_ink(member, shut) if shut else own
        q = poses.pose(way, name, now, stir=self.stir(now), since=since, **self.letters_of(name, now))
        if way in faces.TURNING:
            faces.ring(p, spot, reach, way, 255.0, now, size, cli=member.cli)
        faces.head(p, spot, r, member.cli, tint, way, lead=lead, q=q, before=before, part=part, key=self.whose(name))
        faces.eyes(p, spot, r, way, 255 * (1 - 0.2 * shut), q=q, before=before, since=since,
                   ink=tint if way == "closed" else "", key=self.whose(name))
        if way == "idle":
            faces.zs(p, spot, r, name, now, 255.0 * self.stir(now))
        if way != "closed":
            faces.badge(p, spot, r, way, faces.mark_of(member.label, member.tone), size=size, cli=member.cli)

    def leads(self, member: VM.MemberView) -> bool:
        return member.lead and not (self.view is not None and self.view.peers)

    def closed_ink(self, member: VM.MemberView, much: float = 1.0) -> str:
        """The colour of one whose session is closed: its own, duller (much: how far it is there)."""
        return mixed(self.colours.get(member.name, look.TEXT), look.MUTED, 0.45 * much).name()

    def letters_of(self, name: str, now: float) -> dict:
        """The message coming to a member or just there, and the one it sends, as poses.pose takes them."""
        out: dict = {}
        for flight in self.flights:
            a, b = self.drawn.get(flight.sender), self.drawn.get(flight.receiver)
            if a is None or b is None or name not in (flight.sender, flight.receiver):
                continue
            far = max(1e-4, math.hypot(b.x() - a.x(), b.y() - a.y()))
            x, y = (b.x() - a.x()) / far, (b.y() - a.y()) / far
            if name == flight.receiver and abs(now - flight.lands) < abs(out.get("came", 99.0)):
                out |= {"came": now - flight.lands, "way": (-x, -y)}
            elif name == flight.sender and abs(now - flight.leaves) < abs(out.get("went", 99.0)):
                out |= {"went": now - flight.leaves, "out": (x, y)}
        return out

    def draw_label(self, p: QPainter, name: str, words: tuple[QRectF, list[Line]]) -> None:
        """A member's words: a row in the panel's Rows, else lines on a backing."""
        if name in self.rows:
            (self.draw_stacked if self.stacked else self.draw_row)(p, *words)
        else:
            self.draw_words(p, *words)

    def draw_words(self, p: QPainter, box: QRectF, lines: list[Line]) -> None:
        """A member's lines on a dark backing (the wires and the messages under them stay faintly seen)."""
        p.setPen(Qt.PenStyle.NoPen)
        if self.panel:
            p.setBrush(tinted(self.ground(), 215))
            p.drawRoundedRect(box.adjusted(2, 0, -2, 0), look.RADIUS_SMALL, look.RADIUS_SMALL)
        else:
            p.setBrush(tinted(look.SUNKEN, 200))
            p.drawRoundedRect(box, look.RADIUS_SMALL, look.RADIUS_SMALL)
        top = box.top() + 1
        for words, size, colour, bold, fixed in lines:
            high = step(size) if self.panel else size + 3.5
            p.setFont(line_font(size, bold, fixed, self.panel))
            p.setPen(QColor(colour))
            p.drawText(QRectF(box.left(), top, box.width(), high), Qt.AlignmentFlag.AlignCenter, words)
            top += high

    def draw_row(self, p: QPainter, box: QRectF, lines: list[Line]) -> None:
        """A member's row in the panel's Rows: its name, its state word, and its model and context to the
        right (in the dashboard's monospace), each elided to its room."""
        middle = Qt.AlignmentFlag.AlignVCenter
        (name, name_pt, own, _, _), (state, state_pt, tone, loud, _), *facts = lines
        name_font = ui(name_pt, True)
        name_w = min(QFontMetricsF(name_font).horizontalAdvance(name) + 10, box.width() * NAME_SHARE)
        facts_w = 0.0
        facts_font = line_font(FACTS_PT, False, True, True)
        if facts:
            facts_w = QFontMetricsF(facts_font).horizontalAdvance(facts[0][0]) + 4
            facts_w = min(facts_w, max(0.0, box.width() * 0.4))
        p.setFont(name_font)
        p.setPen(QColor(own))
        p.drawText(QRectF(box.left(), box.top(), name_w, box.height()), Qt.AlignmentFlag.AlignLeft | middle,
                   QFontMetricsF(name_font).elidedText(name, Qt.TextElideMode.ElideRight, name_w - 6))
        state_font = ui(state_pt, loud)
        state_w = max(0.0, box.width() - name_w - facts_w - 8)
        p.setFont(state_font)
        p.setPen(QColor(tone))
        p.drawText(QRectF(box.left() + name_w, box.top(), state_w, box.height()), Qt.AlignmentFlag.AlignLeft | middle,
                   QFontMetricsF(state_font).elidedText(state, Qt.TextElideMode.ElideRight, state_w))
        if facts:
            words, _, colour, _, _ = facts[0]
            p.setFont(facts_font)
            p.setPen(QColor(colour))
            p.drawText(QRectF(box.right() - facts_w, box.top(), facts_w, box.height()),
                       Qt.AlignmentFlag.AlignRight | middle,
                       QFontMetricsF(facts_font).elidedText(words, Qt.TextElideMode.ElideRight, facts_w))

    def draw_stacked(self, p: QPainter, box: QRectF, lines: list[Line]) -> None:
        """A stacked row: its name, its model and context right of it (where they came), its state word
        under them; each elided to its room."""
        (name, name_pt, own, bold, _), (state, state_pt, tone, loud, _), *facts = lines
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        top = QRectF(box.left(), box.top(), box.width(), step(name_pt))
        under = QRectF(box.left(), top.bottom() - 1, box.width(), step(state_pt))
        facts_w = 0.0
        if facts:
            words, size, colour, _, fixed = facts[0]
            font = line_font(size, False, fixed, True)
            facts_w = min(QFontMetricsF(font).horizontalAdvance(words) + 4, box.width() * 0.4)
            p.setFont(font)
            p.setPen(QColor(colour))
            p.drawText(top.adjusted(box.width() - facts_w, 0, 0, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       QFontMetricsF(font).elidedText(words, Qt.TextElideMode.ElideRight, facts_w))
        font = ui(name_pt, bold)
        p.setFont(font)
        p.setPen(QColor(own))
        p.drawText(top, left, QFontMetricsF(font).elidedText(name, Qt.TextElideMode.ElideRight,
                                                             box.width() - facts_w - (6 if facts_w else 0)))
        font = ui(state_pt, loud)
        p.setFont(font)
        p.setPen(QColor(tone))
        p.drawText(under, left, QFontMetricsF(font).elidedText(state, Qt.TextElideMode.ElideRight, box.width()))

    # --- the mouse ----------------------------------------------------------------------------------

    def member_at(self, point: QPointF) -> str | None:
        """The member under a point: its ring, or its words."""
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
        for flight, body in self.bodies(spots, now):
            if any(left - 6 <= point.x() <= right + 6 and top - 6 <= point.y() <= bottom + 6 for left, top, right, bottom in body.boxes):
                return (look.span(f"{flight.sender} → {flight.receiver}  ", f"bold {flight.colour}")
                        + look.span(flight.words[:240], look.TEXT))
        for (a, b), count in self.pairs().items():
            if a in spots and b in spots and stroked(self.wire(a, b, spots), 10).contains(point):
                return look.span(f"{a} ↔ {b}", f"bold {look.TEXT}") + look.span(
                    f"  {count} message{'s' * (count != 1)}", look.MUTED)
        return ""

    def mouseMoveEvent(self, event) -> None:
        point = event.position()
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
        name = self.member_at(event.position())
        if name is not None and event.button() == Qt.MouseButton.LeftButton:
            self.member_clicked.emit(name)
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event) -> None:
        name = self.member_at(QPointF(event.pos()))
        if name is not None:
            self.member_menu.emit(name, event.globalPos())
