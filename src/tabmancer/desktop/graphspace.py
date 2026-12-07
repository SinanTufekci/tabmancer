"""The graph space: every active team in one space that moves, like Obsidian's graph view (the Teams panel).

Each open member is a dot with its name under it, the lead larger, its shape its CLI (Claude Code a circle,
agy a rounded square, Codex a hexagon) and its model in a quiet monospace line under the name; a team is a
cluster in its own quiet tint, its name over it with a few words on how it stands. Links: the lead to each
member, the bus wires between two members who messaged each other, and a faint one to you once a member
told you something. The space lays itself out by forces (every dot pushes the others away, a link pulls its
two ends together, a gentle pull to the middle, two dots' words pushed apart, damped) and settles fully
still: then nothing runs but the needs-you pulse and the working arcs, on teamgraph's shared Beat, drawn
only round those members over a still picture of the rest. A state change, a member coming or going, a drag
or a resize wakes it.

Hover a dot: it, its links and its neighbours light up, the rest fades. Drag a dot: the space follows it
(springs). The wheel zooms round the pointer, dragging the ground pans, a double click fits the view again,
which it does by itself when the teams change. A click on a dot picks its session (the Preview follows); one
on a team's name picks the team. Members grow in when they open and shrink away when they close, a message
flies along its link. Calm motion: the layout jumps to its rest, a link lights for a moment instead of a
message flying, nothing breathes; no motion: not even that.

Words are drawn at their own size at any zoom (names 12-13 px, models 11), fading out only far out (under
NAMES_FROM); where two dots' words would sit on each other the lower one goes, its model line first: needs
you, a lead, working, the rest, the hovered dot and its neighbours always kept.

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
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import QStackedLayout, QWidget

from .. import clis
from .. import viewmodel as VM
from ..sessions import Exit
from ..store import DashSnapshot
from . import look, signs
from .rail import NO_TEAMS, TeamsPanel
from .spacetune import BUTTON_TIP, BUTTON_WORDS, TunePopover, Tuning, head_button
from .spacetune import load as load_tuning
from .teamgraph import (
    GLOW_SECONDS,
    LIT_SECONDS,
    NEEDS_PERIOD,
    RIPPLE_SECONDS,
    YOU,
    Breaths,
    clamp,
    comet,
    ease,
    ease_out,
    flight_seconds,
    glow,
    in_out,
    mixed,
    motion,
    node_of,
    pairs_of,
    px_font,
    sized_font,
    standing,
    tinted,
    ui_px,
)

FRAME_MS = 16  # 60 a second, only while something moves
RESETTLE_MS = 90  # calm or no motion: a setting's new rest this long after its slider last moved
TINTS = ["#4db6a8", "#a08ce0", "#9cc05a", "#d48fc0", "#c9b38a", "#8fa8c8"]  # a team's (not a state's colour)
READING = "Reading your teams…"  # before the first reading: not yet known to be none
LONE_TINT = "#a3a3ad"  # a lone session of no project: a quiet grey
# a lone session's project's (by its name: the same each time): brighter than the teams', none of theirs, none
# near look.RED (needs you)
LONE_TINTS = ["#ffb38a", "#4fc3f7", "#b57cf2", "#5ed6a0", "#e9c46a", "#e879c0"]
LONE_MOST = 22  # a lone session's title, in characters (its name under the dot)
RADIUS = {"lead": 10.0, "member": 7.0, YOU: 9.5}  # 20 and 14 pixels across at 1.0: a shape reads as its shape
APPEAR, VANISH = 0.6, 0.5  # seconds a member takes to grow in, to shrink away
FADE_SECONDS = 0.18  # hover: the rest fading, the lit coming up
FADED = 0.16  # what is left of a dot hover leaves out
# the forces (d3-force's shape: alpha cooling to nothing, velocities damped)
CHARGE = -200.0
CHARGE_FAR = 500.0  # no push past this far (two teams across the space do not matter)
LINK = {"lead": (44.0, 0.8), "bus": (56.0, 0.25), "kin": (60.0, 0.15), "you": (180.0, 0.0), "rel": (86.0, 0.16)}  # rest, strength
CENTRE = 0.06  # the pull to the middle; more across a tall panel, more down a wide one (Space.aspect)
COLLIDE = 0.35  # a share of two boxes' overlap undone each frame (not cooled: words must come apart)
PAD = 4.0  # between two boxes
ALPHA_MIN, ALPHA_DECAY, VELOCITY_KEEP = 0.002, 1 - 0.002 ** (1 / 220), 0.58
STILL_SPEED = 0.03  # world units a frame: slower than this is no move anyone sees
CALM_FRAMES = 10
WAKE = 0.35  # alpha a change wakes it to; a drag holds it here
SETTLE_MOST = 600  # calm and no motion: ticks run at once to the rest (about 50 ms for 30 members)
WORDS = {"lead": 13, "member": 12, YOU: 12, "model": 11}  # pixels, at any zoom: words are never scaled
NAMES_FROM = 0.45  # farther out than this the dots' words fade out (the hovered one's and its neighbours' stay)
NAMES_FADE = 0.07  # over this much zoom under NAMES_FROM
# Two dots' words never sit on each other: the lower one of these goes (its model line first), the hovered dot
# and its neighbours always kept.
RANKS = {"needs": 1, "lead": 2, "working": 3}  # 0: lit; the rest 4
LABEL_FROM = 0.6  # a team's name says only who needs you ('1 !') when the view is farther out than this
HALO = 1.5  # the ground round each word: a link passing under it stays under it
FOOT = 20.0
FIT_PAD = 10.0  # world units round the boxes when the view fits them
FIT_MOST = 1.0  # a fit never zooms in past this: one small team's words stay at their size (the wheel can)
FOCUS_MOST = 1.6  # a focused team is eased onto, in to this at most
DIMMED = 0.22  # what is left of the dots a focus leaves out (hover still lights any)
TEAM_PX = 12  # a team's name, the same size at any zoom
TEAM_ABOVE = 20.0  # pixels from its highest dot's top to its name's
NARROW = QSize(160, 150)  # under this the Teams cards stand in for the space
CLIS = {cli: clis.short(cli) for cli in ("claude", "agy", "codex")}  # the foot's key to the shapes
STATES = {"needs": "needs", "working": "working", "stopped": "stopped", "resting": "idle"}  # teamgraph.standing's
TEAM_WORDS = (("needs", "needs you"), ("working", "working"), ("stopped", "stopped"))  # two at most, in this order

HAZE = 96  # a team's tint: one soft disc made once and drawn at each size (a gradient each frame cost 1.4 ms)
HAZE_RECT = QRectF(0, 0, HAZE, HAZE)


@functools.cache
def haze(colour: str) -> QPixmap:
    out = QPixmap(HAZE, HAZE)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    glow(p, QPointF(HAZE / 2, HAZE / 2), HAZE / 2 * 0.55, HAZE / 2, colour, 20)
    p.end()
    return out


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
    return out


def words_fade(zoom: float, start: float = NAMES_FROM) -> float:
    """How much of the dots' words shows at this zoom: all from start in, to nothing NAMES_FADE out from it."""
    return clamp((zoom - (start - NAMES_FADE)) / NAMES_FADE)


def draw_shape(p: QPainter, cli: str, spot: QPointF, r: float) -> None:
    """A member's dot in its CLI's shape, as large to the eye as a circle of radius r."""
    if cli == "agy":
        side = r * 0.88
        p.drawRoundedRect(QRectF(spot.x() - side, spot.y() - side, 2 * side, 2 * side), r * 0.3, r * 0.3)
    elif cli == "codex":
        reach = r * 1.12
        p.drawPolygon(QPolygonF([QPointF(spot.x() + reach * math.cos(math.radians(90 + 60 * k)),
                                         spot.y() + reach * math.sin(math.radians(90 + 60 * k))) for k in range(6)]))
    else:
        p.drawEllipse(spot, r, r)


def pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a <= b else (b, a)


@dataclass(frozen=True)
class Member:
    """What the space is told of a member (open or recent closed)."""

    team: str
    name: str
    lead: bool = False
    state: str = "idle"  # idle (waiting for its team: quiet), working, needs (you), stopped (at a limit)
    cli: str = "claude"
    model: str = ""  # its words, as the table's Model column says them
    colour: str = look.TEXT  # theirs too: amber while another model took over
    session: str = ""
    project: str = ""  # a lone session's (its hue)
    live: bool = True  # True when its session process is open/running; False for closed/recent history
    context: float | None = None  # 0..1 context fullness (drawn as outer arc when >= 0.50)
    activity: str = ""  # compact live tool trace while working (e.g. "Edit auth.ts")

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
    vx: float = 0.0
    vy: float = 0.0
    fx: float | None = None  # held where the pointer drags it
    fy: float | None = None
    gone: float | None = None  # closing: shrinking away from then
    shade: float = 1.0  # hover's fade, eased toward its aim
    half: float = 10.0  # its box: half as wide as its widest words, and how far it reaches under the dot's top
    below: float = 10.0
    scale: float = 1.0  # the settings' node size
    project: str = ""  # a lone session's (its hue)
    live: bool = True  # True while its session is open; False for closed sessions in "All nodes" mode
    context: float | None = None  # 0..1 context fullness
    activity: str = ""  # live tool trace while working

    @property
    def radius(self) -> float:
        return (RADIUS[YOU] if self.key == YOU else RADIUS["lead" if self.lead else "member"]) * self.scale

    def measure(self) -> None:
        """Its box at zoom 1: its dot, its name and its model/activity line under it."""
        if self.key == YOU:
            self.half, self.below = 16.0, 2 * self.radius + 18
            return
        sub = self.activity if (self.live and self.state == "working" and self.activity) else self.model
        wide = max(QFontMetricsF(ui_px(WORDS["lead" if self.lead else "member"], True)).horizontalAdvance(self.name),
                   QFontMetricsF(px_font(WORDS["model"])).horizontalAdvance(sub))
        self.half, self.below = max(self.radius + 2, wide / 2 + 2), 2 * self.radius + (35 if sub else 20)


@dataclass
class Link:
    a: str
    b: str
    kind: str  # lead, bus, kin (a team nobody leads: drawn not), you
    born: float
    count: int = 0
    lit_at: float = -math.inf  # a message landed: the link glows in its colour, then fades
    lit: str = look.TEXT


@dataclass
class Flight:
    a: str
    b: str
    colour: str
    start: float
    seconds: float

    @property
    def lands(self) -> float:
        return self.start + self.seconds


@dataclass
class Camera:
    x: float = 0.0
    y: float = 0.0
    s: float = 1.0


@dataclass
class Space:
    """The nodes and links, and the forces that lay them out."""

    nodes: dict[str, Node] = field(default_factory=dict)
    links: dict[tuple[str, str], Link] = field(default_factory=dict)
    alpha: float = 1.0
    target: float = 0.0
    calm: int = 0  # frames in a row nothing moved a visible amount: past CALM_FRAMES it stops, cooled or not
    aspect: float = 1.0  # the view's width over its height: the pull to the middle shaped like it
    tuning: Tuning = field(default_factory=Tuning)  # the settings: each force a share of the space's own
    cluster_projects: bool = True  # softly group lone sessions sharing the same project
    ghost_key: str | None = None  # dragged lone node: excluded from repulsion/collision so targets stay still

    def alive(self) -> list[Node]:
        return [n for n in self.nodes.values() if n.gone is None]

    def running(self) -> bool:
        return self.alpha >= ALPHA_MIN or self.target > 0

    def wake(self, alpha: float = WAKE) -> None:
        self.alpha = max(self.alpha, alpha)

    def live_links(self) -> list[Link]:
        nodes = self.nodes
        return [link for link in self.links.values() if link.a in nodes and link.b in nodes
                and nodes[link.a].gone is None and nodes[link.b].gone is None]

    def tick(self) -> None:
        self.alpha += (self.target - self.alpha) * ALPHA_DECAY
        nodes = self.alive()
        alpha = self.alpha
        tuning = self.tuning
        charge = CHARGE * tuning.repel
        ghost = self.ghost_key
        for i, a in enumerate(nodes):  # every dot pushes every other away (not past CHARGE_FAR)
            if a.key == ghost:
                continue
            for b in nodes[i + 1:]:
                if b.key == ghost:
                    continue
                dx, dy = b.x - a.x, b.y - a.y
                d2 = dx * dx + dy * dy
                if d2 > CHARGE_FAR * CHARGE_FAR:
                    continue
                if d2 < 1.0:
                    dx, dy, d2 = random.uniform(-1, 1), random.uniform(-1, 1), 1.0
                f = charge * alpha / d2 * (1.6 if a.key == YOU or b.key == YOU else 1.0)
                a.vx += dx * f
                a.vy += dy * f
                b.vx -= dx * f
                b.vy -= dy * f
        live = self.live_links()
        degree: dict[str, int] = {}
        for link in live:
            degree[link.a] = degree.get(link.a, 0) + 1
            degree[link.b] = degree.get(link.b, 0) + 1
        for link in live:  # a link pulls its ends to its length
            rest, strength = LINK[link.kind]
            rest, strength = rest * tuning.distance, strength * tuning.link
            if strength <= 0:
                continue
            a, b = self.nodes[link.a], self.nodes[link.b]
            dx, dy = b.x + b.vx - a.x - a.vx, b.y + b.vy - a.y - a.vy
            length = math.hypot(dx, dy) or 1.0
            pull = (length - rest) / length * alpha * strength
            dx, dy = dx * pull, dy * pull
            bias = degree[link.a] / (degree[link.a] + degree[link.b])
            b.vx -= dx * bias
            b.vy -= dy * bias
            a.vx += dx * (1 - bias)
            a.vy += dy * (1 - bias)
        for i, a in enumerate(nodes):  # two boxes overlapping: apart along the way they overlap least
            if a.key == ghost:
                continue
            for b in nodes[i + 1:]:
                if b.key == ghost:
                    continue
                dx = b.x + b.vx - a.x - a.vx
                over_x = a.half + b.half + PAD - abs(dx)
                if over_x <= 0:
                    continue
                top_a, top_b = a.y + a.vy - a.radius, b.y + b.vy - b.radius
                dy = (top_b + b.below / 2) - (top_a + a.below / 2)
                over_y = (a.below + b.below) / 2 + PAD - abs(dy)
                if over_y <= 0:
                    continue
                if over_x * 0.6 < over_y:  # sideways is the shorter way (words are wide: a little favoured)
                    push = over_x * COLLIDE / 2 * (1 if dx >= 0 else -1)
                    a.vx -= push
                    b.vx += push
                else:
                    push = over_y * COLLIDE / 2 * (1 if dy >= 0 else -1)
                    a.vy -= push
                    b.vy += push
        shape, centre = math.sqrt(min(2.5, max(0.4, self.aspect))), CENTRE * tuning.centre
        if self.cluster_projects:
            by_proj: dict[str, list[Node]] = {}
            for n in nodes:
                if not n.team and n.key not in (YOU, ghost) and n.project:
                    by_proj.setdefault(n.project.casefold(), []).append(n)
            for grp in by_proj.values():
                if len(grp) < 2:
                    continue
                gx = sum(n.x for n in grp) / len(grp)
                gy = sum(n.y for n in grp) / len(grp)
                pull = 0.048 * alpha
                for n in grp:
                    n.vx += (gx - n.x) * pull
                    n.vy += (gy - n.y) * pull
        for n in nodes:
            n.vx -= n.x * centre / shape * alpha
            n.vy -= n.y * centre * shape * alpha
            if n.fx is not None:
                n.x, n.y, n.vx, n.vy = n.fx, n.fy, 0.0, 0.0
            elif n.key != YOU:
                n.vx *= VELOCITY_KEEP
                n.vy *= VELOCITY_KEEP
                n.x += n.vx
                n.y += n.vy
            else:
                n.vx = n.vy = 0.0
        fastest = max((math.hypot(n.vx, n.vy) for n in nodes), default=0.0)
        self.calm = self.calm + 1 if fastest < STILL_SPEED else 0
        if self.calm >= CALM_FRAMES and self.target == 0:
            self.alpha = 0.0  # still to the eye: still in fact (nothing runs after)
        if not self.running():
            self.calm = 0
            for n in nodes:
                n.vx = n.vy = 0.0


class GraphSpace(QWidget):
    """The space. set_members() gives it the open members and the wires each poll, send() a message to fly."""

    picked = Signal(str, str)  # a member's team and its session: the Preview follows it
    team_picked = Signal(str)  # a click on a team's name, or on a lead of a team not in focus: the team's card
    menu_asked = Signal(str, str, QPoint)  # a right-click on a dot: its team, its session, where
    background_clicked = Signal()  # a left-click on blank canvas space (dismiss contextual preview)
    background_menu = Signal(QPoint)  # a right-click on blank canvas space (canvas actions)
    zoom_changed = Signal(int)  # zoom percentage for floating ZoomHud
    node_hovered = Signal(str, str, QPointF, bool, float, bool, bool)  # team, sid, pos, live, ctx, can_unlink, can_intro
    drop_merge = Signal(str, str, str, QPoint)  # source_sid, target_team, target_sid, global_pos
    detach_asked = Signal(str, str)  # team, session_id (dragged far from team cluster)
    viewport_changed = Signal()  # camera or node layout updated (for smart auto MinimapHud)

    def __init__(self, now: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self.now = now
        self.mode = motion()
        self.space = Space()
        self.cam, self.aim = Camera(), Camera()
        self.canvas_mode = False  # True in Option B full-bleed Canvas Space (spatial dot grid, no legacy foot)
        self.fitting = True  # the view follows the teams until you zoom, pan or drag
        self.flights: list[Flight] = []
        self.ripples: list[tuple[str, float, str]] = []  # receiver, when, colour
        self.hovered: str | None = None
        self.chosen: str | None = None
        self.focused: str | None = None  # the team eased onto (focus): the rest dimmed
        self.spotlight: str | None = None  # project spotlighted from PROJECTS rail (Canvas Mode)
        self.dragging: str | None = None
        self.drop_target: str | None = None  # magnetic merge target node key while dragging a lone node
        self.detaching: bool = False  # True while dragging a team member far outside its cluster to unlink
        self.related_links: set[tuple[str, str]] = set()  # visual-only session relation pairs (sid_a, sid_b)
        self.panning: QPointF | None = None
        self.pressed: QPointF | None = None
        self.last_frame = now()
        self.tints: dict[str, str] = {}
        self.labels: dict[str, QRectF] = {}  # each team's name where it was drawn last (a click picks the team)
        self.shown_once = False  # the first call lays the space out at once: nothing grows in
        self.teams_known = 0  # teams in the view, open members or not (the words when none is open)
        self.read = False  # told the teams once: till then it is reading them (never 'no teams yet')
        self.rng = random.Random(7)
        self.cache: tuple[QPixmap, QPixmap] | None = None  # the still picture: under the auras, over them
        self.frames = QTimer(self)
        self.frames.setTimerType(Qt.TimerType.PreciseTimer)
        self.frames.setInterval(FRAME_MS)
        self.frames.timeout.connect(self.on_frame)
        self.unlit = QTimer(self)  # calm: a link lit by a message goes back after LIT_SECONDS
        self.unlit.setSingleShot(True)
        self.unlit.timeout.connect(self.redraw)
        self.breaths = Breaths(self)  # on teamgraph's Beat with every other picture that breathes
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)  # T brings the keys here: T again makes a team
        self.paints = 0
        self.full = True  # each frame draws the whole picture (reshaping), else the still one is kept
        self.space.tuning = load_tuning()
        self.resettle = QTimer(self)  # calm or no motion: a setting moved, its new rest once the slider pauses
        self.resettle.setSingleShot(True)
        self.resettle.setInterval(RESETTLE_MS)
        self.resettle.timeout.connect(self.changed)

    # --- the world changing -------------------------------------------------------------------------

    def lively(self) -> bool:
        return self.mode == "full"

    def tint(self, team: str) -> str:
        if not team:  # a lone session: no team's tint
            return LONE_TINT
        if team not in self.tints:
            used = set(self.tints.values())
            self.tints[team] = next((t for t in TINTS if t not in used), TINTS[len(self.tints) % len(TINTS)])
        return self.tints[team]

    def colour_of(self, n: Node) -> str:
        """A dot's colour: its team's tint; a lone session's, its project's hue (grey with none)."""
        if n.team or n.key == YOU:
            return self.tint(n.team)
        if not n.project:
            return LONE_TINT
        return LONE_TINTS[zlib.crc32(n.project.encode("utf-8")) % len(LONE_TINTS)]

    def teams(self) -> list[str]:
        return sorted({n.team for n in self.space.alive() if n.team})

    def set_members(self, members: list[Member], links: dict[tuple[str, str], tuple[str, int]] | None = None,
             teams_known: int | None = None) -> None:
        """The open members now, and the wires between them (pair: (kind, messages)): members come, go and
        change; a wire new since the last call is born; nothing moves when nothing changed."""
        if not self.read:  # read once: the words before it go (drawn again, even with nothing to show)
            self.read = True
            self.redraw()
        now, nodes = self.now(), self.space.nodes
        self.teams_known = len({m.team for m in members}) if teams_known is None else teams_known
        wanted = {m.key: m for m in members}
        before = set(self.teams())
        touched: set[str] = set()  # the teams whose links are made again
        restyled = False
        for key, node in list(nodes.items()):
            if key != YOU and node.gone is None and key not in wanted:
                self.leave(node, now)
                touched.add(node.team)
        for key, m in wanted.items():
            node = nodes.get(key)
            if node is None or node.gone is not None:
                self.open(m, node, now)
                touched.add(m.team)
                continue
            if (node.state, node.cli, node.model, node.colour, node.lead, node.session, node.project, node.live,
                    node.context, node.activity) != (
                    m.state, m.cli, m.model, m.colour, m.lead, m.session, m.project, m.live, m.context, m.activity):
                if node.lead != m.lead:
                    touched.add(m.team)
                (node.state, node.cli, node.model, node.colour, node.lead, node.session, node.project, node.live,
                 node.context, node.activity) = (
                    m.state, m.cli, m.model, m.colour, m.lead, m.session, m.project, m.live, m.context, m.activity)
                node.measure()
                restyled = True
        if wanted and YOU not in nodes:
            nodes[YOU] = Node(YOU, "", YOU, False, 0.0, 0.0, -math.inf, scale=self.space.tuning.size)
            nodes[YOU].measure()
        elif not wanted and YOU in nodes:
            del nodes[YOU]
            self.space.links = {k: v for k, v in self.space.links.items() if YOU not in k}
        told = {pair(a, b) for a, b in (links or {})}
        for k, link in list(self.space.links.items()):  # a lone session's tie to you: only while it waits for you
            if link.kind == "you" and k not in told and any(end.startswith("/") for end in k):
                del self.space.links[k]
                restyled = True
        for team in touched:
            self.relink(team, now)
        born = self.wires(links or {}, now)
        if self._sync_related(now):
            born = True
        if set(self.teams()) != before:
            self.fitting = True
        if not self.shown_once and wanted:  # the first teams: laid out at once, nothing growing in
            self.shown_once = True
            for n in nodes.values():
                n.born = -math.inf
            for link in self.space.links.values():
                link.born = -math.inf
            self.settle()
            self.redraw()
        elif touched or born:
            self.changed()
        elif restyled:
            self.redraw()

    def open(self, m: Member, old: Node | None, now: float) -> None:
        nodes = self.space.nodes
        if old is not None:  # coming back while it shrank away: from where it was
            at = (old.x, old.y)
        else:  # by its team's (a lone session: by itself)
            home = next((n for n in nodes.values() if m.team and n.team == m.team and n.gone is None), None)
            if home is not None:
                at = (home.x + self.rng.uniform(-14, 14), home.y + self.rng.uniform(-14, 14))
            else:  # a new team: past the others, on a turn of its own
                reach = max((math.hypot(n.x, n.y) for n in nodes.values()), default=0.0) + 90
                angle = self.rng.uniform(0, 2 * math.pi)
                at = (reach * math.cos(angle), reach * math.sin(angle))
        node = Node(m.key, m.team, m.name, m.lead, at[0], at[1], now if self.lively() else -math.inf, m.state,
                    m.cli, m.model, m.colour, m.session, scale=self.space.tuning.size, project=m.project, live=m.live,
                    context=m.context, activity=m.activity)
        node.measure()
        nodes[m.key] = node
        self.tint(m.team)

    def leave(self, node: Node, now: float) -> None:
        node.fx = node.fy = None
        if self.hovered == node.key:
            self.hovered = None
        if self.chosen == node.key:
            self.chosen = None
        if self.lively():
            node.gone = now
        else:
            self.drop(node.key)

    def drop(self, key: str) -> None:
        self.space.nodes.pop(key, None)
        self.space.links = {k: v for k, v in self.space.links.items() if key not in k}

    def relink(self, team: str, now: float) -> None:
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
                self.space.links[k] = Link(k[0], k[1], kind, now if self.lively() else -math.inf)
            elif link.kind != kind:
                link.kind = kind

    def set_related_links(self, pairs: list[tuple[str, str]] | set[tuple[str, str]]) -> None:
        """Update visual-only relation links between sessions (never stored as teams)."""
        clean = {(a, b) if a <= b else (b, a) for a, b in pairs if a and b and a != b}
        if clean == self.related_links:
            return
        self.related_links = clean
        if self._sync_related(self.now()):
            self.changed()
        else:
            self.redraw()

    def _sync_related(self, now: float) -> bool:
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
            if k not in self.space.links:
                self.space.links[k] = Link(k[0], k[1], "rel", now if self.lively() else -math.inf)
                changed = True
        return changed

    def wires(self, links: dict[tuple[str, str], tuple[str, int]], now: float) -> bool:
        """The bus wires and those to you, with their counts; True when one is new."""
        born = False
        for (a, b), (kind, count) in links.items():
            k = pair(a, b)
            ends = [self.space.nodes.get(a), self.space.nodes.get(b)]
            if any(n is None or n.gone is not None for n in ends):
                continue
            link = self.space.links.get(k)
            if link is None:
                self.space.links[k] = Link(k[0], k[1], kind, now if self.lively() else -math.inf, count)
                born = True
            elif link.count != count:
                link.count = count
                self.cache = None
        return born

    def set_state(self, key: str, state: str) -> None:
        node = self.space.nodes.get(key)
        if node is not None and node.state != state:
            node.state = state
            self.redraw()

    def send(self, a: str, b: str) -> None:
        """A message from a to b: it flies along their link (a wire made where there was none)."""
        nodes, now = self.space.nodes, self.now()
        if a == b or a not in nodes or b not in nodes or nodes[a].gone is not None or nodes[b].gone is not None:
            return
        if self.mode == "off":
            return
        k = pair(a, b)
        if k not in self.space.links:
            kind = "you" if YOU in k else "lead" if nodes[a].lead or nodes[b].lead else "bus"
            self.space.links[k] = Link(k[0], k[1], kind, now if self.lively() else -math.inf)
            self.space.wake(0.15)
        link = self.space.links[k]
        colour = self.colour_of(nodes[a]) if a != YOU else look.TEXT
        if not self.lively():  # calm: the link lit a moment instead
            link.lit_at, link.lit = now, colour
            self.unlit.start(int(LIT_SECONDS * 1000) + 30)
            self.redraw()
            return
        length = math.hypot(nodes[a].x - nodes[b].x, nodes[a].y - nodes[b].y) * self.cam.s
        self.flights.append(Flight(a, b, colour, now, flight_seconds(length)))
        self.cache = None
        self.wake(physics=False)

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
        self.space.wake(1.0 if not self.shown_once else WAKE)
        for _ in range(SETTLE_MOST):
            if not self.space.running() or self.space.target > 0:
                break
            self.space.tick()
        if self.space.target == 0:
            self.space.alpha = 0.0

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
            self.changed()
        else:
            self.resettle.start()
            self.redraw()

    def set_motion(self, mode: str) -> None:
        if mode == self.mode:
            return
        self.mode = mode
        if not self.lively():
            self.flights, self.ripples = [], []
            for n in [n for n in self.space.nodes.values() if n.gone is not None]:
                self.drop(n.key)
            for n in self.space.nodes.values():
                n.born = -math.inf
            for link in self.space.links.values():
                link.born = -math.inf
            if self.space.running() and self.dragging is None:
                self.settle()
        self.redraw()

    # --- the clock: frames while anything moves, the Beat while only auras do, else nothing --------------

    def moving(self, now: float) -> bool:
        return self.reshaping(now) or self.flying(now)

    def flying(self, now: float) -> bool:
        """A message on its way, a link glowing after one, a ripple: drawn over the still picture."""
        return any(f.lands + GLOW_SECONDS > now for f in self.flights) or any(now - t < RIPPLE_SECONDS
                                                                             for _, t, _ in self.ripples)

    def reshaping(self, now: float) -> bool:
        """Anything that changes the still picture itself: the forces, a drag, a member growing in or
        shrinking away, hover's fade, the view moving. Each frame then draws the whole of it."""
        if self.dragging is not None or (self.space.running() and self.space.alive()):
            return True
        if any(now - n.born < APPEAR or n.gone is not None for n in self.space.nodes.values()):
            return True
        if any(now - link.born < APPEAR for link in self.space.links.values()):
            return True
        if any(abs(n.shade - self.shade_aim(n)) > 0.004 for n in self.space.nodes.values()):
            return True
        if self.fitting and self.space.alive():
            self.aim_fit()
        c, a = self.cam, self.aim
        return abs(c.x - a.x) * c.s > 0.3 or abs(c.y - a.y) * c.s > 0.3 or abs(c.s - a.s) / a.s > 0.002

    def breathing(self) -> bool:
        return self.lively() and any(n.state in ("working", "needs") for n in self.space.alive())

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
        self.full = self.reshaping(now)
        if self.full or self.flying(now):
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
        for n in self.space.nodes.values():
            n.shade = self.shade_aim(n)

    def on_frame(self) -> None:
        now = self.now()
        dt = min(0.1, now - self.last_frame)
        self.last_frame = now
        if self.space.running():
            self.space.tick()
        for n in [n for n in self.space.nodes.values() if n.gone is not None and now - n.gone > VANISH]:
            self.drop(n.key)
        for f in self.flights:
            if f.lands <= now and not any(r[0] == f.b and r[1] == f.lands for r in self.ripples):
                self.ripples.append((f.b, f.lands, f.colour))
                link = self.space.links.get(pair(f.a, f.b))
                if link is not None:
                    link.lit_at, link.lit = f.lands, f.colour
        self.flights = [f for f in self.flights if f.lands + GLOW_SECONDS > now]
        self.ripples = [r for r in self.ripples if now - r[1] < RIPPLE_SECONDS]
        k = 1 - math.exp(-dt / (FADE_SECONDS / 3))
        for n in self.space.nodes.values():
            n.shade += (self.shade_aim(n) - n.shade) * k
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
        full = self.reshaping(now)
        if full or self.full:
            self.cache = None
            self.update()
        else:  # only messages: the ground under each one's link, and each ripple
            for rect in self.flight_rects():
                self.update(rect)
        if cam_moved:
            self.viewport_changed.emit()
        if full != self.full or not self.moving(now):
            if not full:
                self.cam.x, self.cam.y, self.cam.s = self.aim.x, self.aim.y, self.aim.s
                for n in self.space.nodes.values():
                    n.shade = self.shade_aim(n)
                self.viewport_changed.emit()
            self.wake(physics=False)

    def flight_rects(self) -> list:
        out, s = [], self.cam.s
        for f in self.flights:
            a, b = self.space.nodes.get(f.a), self.space.nodes.get(f.b)
            if a is not None and b is not None:
                pa, pb = self.to_screen(a.x, a.y), self.to_screen(b.x, b.y)
                reach = 12 * s + 3
                out.append(QRectF(pa, pb).normalized().adjusted(-reach, -reach, reach, reach).toAlignedRect())
        for key, _, _ in self.ripples:
            n = self.space.nodes.get(key)
            if n is not None:
                out.append(self.aura_rect(n))
        return out

    def aura_rect(self, n: Node):
        spot, reach = self.to_screen(n.x, n.y), (n.radius + 17) * self.cam.s + 3
        return QRectF(spot.x() - reach, spot.y() - reach, 2 * reach, 2 * reach).toAlignedRect()

    def on_breath(self) -> None:
        """Only round the members whose auras move: the working arc and glow, the needs-you pulse."""
        if not self.can_move() or not self.breathing():
            self.wake(physics=False)
            return
        for n in self.space.alive():
            if n.state in ("working", "needs"):
                self.update(self.aura_rect(n))

    def showEvent(self, event) -> None:
        self.wake(physics=False)

    def hideEvent(self, event) -> None:
        self.frames.stop()
        self.breaths.stop()

    def resizeEvent(self, event) -> None:
        self.space.aspect = self.width() / max(1.0, self.view_height())
        self.cache = None
        self.fitting = True
        if self.space.alive():
            self.changed()  # the pull to the middle has a new shape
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
        self.fitting = True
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
        self.fitting = True
        self.redraw()

    def spotlight_on(self) -> str | None:
        """The spotlighted project while at least one alive node matches it."""
        proj = self.spotlight
        if not proj:
            return None
        fold = proj.casefold()
        return proj if any(n.project.casefold() == fold or n.team.casefold() == fold for n in self.space.alive()) else None

    def set_cluster_projects(self, on: bool) -> None:
        """Toggle soft spatial clustering of lone sessions sharing the same project."""
        if self.space.cluster_projects != on:
            self.space.cluster_projects = on
            self.changed()

    def aim_fit(self) -> None:
        """The boxes in view, and room over them for the teams' names (pixels: the same at any zoom); with a
        team in focus or project spotlighted, its own boxes only, nearer."""
        focus = self.focus_on()
        spot = None if focus is not None else self.spotlight_on()
        if focus is not None:
            nodes = [n for n in self.space.alive() if n.team == focus]
        elif spot is not None:
            fold = spot.casefold()
            nodes = [n for n in self.space.alive() if n.project.casefold() == fold or n.team.casefold() == fold]
        else:
            nodes = self.space.alive()
        left = min(n.x - n.half for n in nodes) - FIT_PAD
        right = max(n.x + n.half for n in nodes) + FIT_PAD
        top = min(n.y - n.radius for n in nodes) - FIT_PAD
        bottom = max(n.y - n.radius + n.below for n in nodes) + FIT_PAD
        above = TEAM_ABOVE + 6 if any(n.team for n in nodes) else 0.0
        # In full-bleed Canvas Mode, frame safely inside the open centre sky between floating side HUDs
        usable_w = max(240.0, self.width() - (640.0 if self.canvas_mode and self.width() > 1040 else 0.0))
        usable_h = max(200.0, self.view_height() - above - (136.0 if self.canvas_mode and self.height() > 480 else 0.0))
        s = min(usable_w / max(1.0, right - left), usable_h / max(1.0, bottom - top))
        top_s = FOCUS_MOST if (focus is not None or spot is not None) else (1.55 if self.canvas_mode else FIT_MOST)
        s = max(0.2, min(top_s, s))
        self.aim = Camera((left + right) / 2, (top + bottom) / 2 - above / 2 / s, s)

    def neighbours(self, key: str) -> set[str]:
        out = {key}
        for link in self.space.links.values():
            if key in (link.a, link.b) and link.kind != "kin":
                out.update((link.a, link.b))
        return out

    def shade_aim(self, node: Node) -> float:
        if self.hovered is not None:
            return 1.0 if node.key in self.neighbours(self.hovered) else FADED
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
        return best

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

    def team_runs(self, team: str, alive: list[Node]) -> tuple:
        tint, s, size = self.tint(team), self.cam.s, TEAM_PX
        counts = {state: sum(1 for n in alive if n.state == state) for state, _ in TEAM_WORDS}
        runs = [(team, size, True, False, tint)]
        if s < LABEL_FROM:  # far out: only who needs you, as the cards say it ('2 !'), in red
            if counts["needs"]:
                runs.append((f" {counts['needs']} !", size, True, False, look.RED))
            return tuple(runs)
        said = [f"{counts[state]} {words}" for state, words in TEAM_WORDS if counts[state]][:2]
        if said:
            runs.append((" · " + " · ".join(said), size - 1, False, False, mixed(tint, look.GROUND, 0.2).name()))
        return tuple(runs)

    def set_canvas_mode(self, on: bool) -> None:
        if self.canvas_mode != on:
            self.canvas_mode = on
            self.redraw()

    def _draw_canvas_grid(self, p: QPainter) -> None:
        """Camera-tracked architectural dot-matrix grid on true Look 2 carbon ground."""
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(look.GROUND))

        s = max(0.15, self.cam.s)
        step_world = 42.0
        while step_world * s < 22.0:
            step_world *= 2.0
        while step_world * s > 72.0:
            step_world *= 0.5
        step_px = step_world * s
        ox = (w / 2.0 - self.cam.x * s) % step_px
        oy = (self.view_height() / 2.0 - self.cam.y * s) % step_px
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 16))
        y = oy
        while y < h:
            x = ox
            while x < w:
                p.drawEllipse(QPointF(x, y), 1.0, 1.0)
                x += step_px
            y += step_px

    def draw_under(self, p: QPainter, now: float) -> None:
        """The ground, each team's quiet tint and its name, the links (lit a moment in calm)."""
        if self.canvas_mode:
            self._draw_canvas_grid(p)
        else:
            p.fillRect(self.rect(), QColor(look.GROUND))
        nodes = self.space.nodes
        self.labels = {}
        if not self.space.alive():
            p.setFont(ui_px(12))
            p.setPen(QColor(look.MUTED))
            words = (READING if not self.read else NO_TEAMS if not self.teams_known
                     else "No member open now: the teams rest.")
            p.drawText(QRectF(8, 0, self.width() - 16, self.view_height()),
                       Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, words)
            return
        self.world(p)
        for team in self.teams():
            alive = [n for n in nodes.values() if n.team == team and n.gone is None]
            cx, cy = sum(n.x for n in alive) / len(alive), sum(n.y for n in alive) / len(alive)
            reach = max(math.hypot(n.x - cx, n.y - cy) for n in alive) + 34
            any_live = any(n.live for n in alive)
            shade = max(n.shade for n in alive) * (1.0 if any_live else 0.42)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.setOpacity(shade)
            p.drawPixmap(QRectF(cx - reach, cy - reach, 2 * reach, 2 * reach), haze(self.tint(team)), HAZE_RECT)
            p.setOpacity(1.0)
        if self.space.cluster_projects:
            by_proj: dict[str, list[Node]] = {}
            for n in nodes.values():
                if not n.team and n.key != YOU and n.gone is None and n.project:
                    by_proj.setdefault(n.project.casefold(), []).append(n)
            for grp in by_proj.values():
                if len(grp) < 2:
                    continue
                cx, cy = sum(n.x for n in grp) / len(grp), sum(n.y for n in grp) / len(grp)
                reach = max(math.hypot(n.x - cx, n.y - cy) for n in grp) + 28
                shade = max(n.shade for n in grp) * 0.45
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                p.setOpacity(shade)
                p.drawPixmap(QRectF(cx - reach, cy - reach, 2 * reach, 2 * reach), haze(self.colour_of(grp[0])), HAZE_RECT)
                p.setOpacity(1.0)
        lit_calm = self.mode == "calm"
        for link in self.space.links.values():
            a, b = nodes.get(link.a), nodes.get(link.b)
            if a is None or b is None or link.kind == "kin":
                continue
            grown = min(self.grow(a, now), self.grow(b, now)) * ease_out(clamp((now - link.born) / APPEAR))
            shade = min(a.shade, b.shade)
            on = self.hovered is not None and self.hovered in (link.a, link.b)
            colour = self.colour_of(a if a.key != YOU else b)
            if lit_calm and 0 <= now - link.lit_at < LIT_SECONDS:
                colour, on = link.lit, True
            both_closed = a.key != YOU and b.key != YOU and not a.live and not b.live
            if link.kind == "rel":
                rel_col = "#c8d0de" if on else "#768094"
                pen = QPen(tinted(rel_col, 230 * grown * (1.0 if on else shade)), 1.25 + (0.45 if on else 0.0))
                pen.setStyle(Qt.PenStyle.DashLine)
                p.setPen(pen)
                p.drawLine(QPointF(a.x, a.y), QPointF(b.x, b.y))
                continue
            base = mixed(colour, look.GROUND, 0.55) if link.kind != "you" else QColor("#3a3a44")
            pen = QPen(QColor(colour) if on else base, self.width_of(link) + (0.6 if on else 0))
            seen = min(1.0, self.space.tuning.thickness) * (0.55 if both_closed and not on else 1.0)
            pen.setColor(tinted(pen.color().name(), 255 * grown * (shade if not on else 1) * seen))
            if link.kind == "you":
                pen.setStyle(Qt.PenStyle.DotLine)
            elif both_closed:
                pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.drawLine(QPointF(a.x, a.y), QPointF(b.x, b.y))
        p.resetTransform()
        for team in self.teams():  # its name over it, how it stands after
            alive = [n for n in nodes.values() if n.team == team and n.gone is None]
            cx = sum(n.x for n in alive) / len(alive)
            high = self.to_screen(cx, min(n.y - n.radius for n in alive))
            top = QPointF(high.x(), high.y() - TEAM_ABOVE)
            shade = max(n.shade for n in alive)
            self.labels[team] = self.put(p, self.team_runs(team, alive), top, 0.85 * shade)

    def width_of(self, link: Link) -> float:
        built = (1.4 if link.kind == "lead" else 1.1) + min(1.2, 0.25 * math.sqrt(link.count))
        return built * self.space.tuning.thickness

    def draw_auras(self, p: QPainter, now: float) -> None:
        """What moves round a member: the working arc and its glow, the needs-you pulse, a message's ripple.
        Calm and no motion: the arc stands still, no pulse (the needs-you ring is in draw_over)."""
        self.world(p)
        nodes = self.space.nodes
        lively = self.lively()
        for link in self.space.links.values():  # a link a message just went along: glowing, fading
            since, a, b = now - link.lit_at, nodes.get(link.a), nodes.get(link.b)
            if lively and 0 <= since < GLOW_SECONDS and a is not None and b is not None:
                p.setPen(QPen(tinted(link.lit, 200 * (1 - ease_out(since / GLOW_SECONDS))), self.width_of(link) + 1.6))
                p.drawLine(QPointF(a.x, a.y), QPointF(b.x, b.y))
        for n in self.space.alive():
            r = n.radius * self.grow(n, now)
            spot = QPointF(n.x, n.y)
            if n.state == "working":
                b = 0.5 - 0.5 * math.cos(2 * math.pi * now / 3.2) if lively else 0.5
                glow(p, spot, r, r + 7 + 5 * b, look.BLUE, (18 + 34 * b) * n.shade)
                ring = QRectF(spot.x() - r - 4, spot.y() - r - 4, 2 * r + 8, 2 * r + 8)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(tinted(look.BLUE, 70 * n.shade), 1.6))
                p.drawEllipse(ring)
                p.setPen(QPen(tinted(look.BLUE, 255 * n.shade), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                turn = signs.phase_at(now) if lively else 0.0
                p.drawArc(ring, int((90 - turn) * 16), -110 * 16)
            elif n.state == "needs" and lively:
                share = (now / NEEDS_PERIOD) % 1
                reach = r + 3 + ease_out(share) * 12
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(tinted(look.RED, 210 * (1 - share) ** 1.4 * n.shade), 1.6))
                p.drawEllipse(spot, reach, reach)
        for key, at, colour in self.ripples:
            n = self.space.nodes.get(key)
            if n is None:
                continue
            e = ease_out((now - at) / RIPPLE_SECONDS)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(tinted(colour, 200 * (1 - e)), 1.5))
            p.drawEllipse(QPointF(n.x, n.y), n.radius + 2 + e * 14, n.radius + 2 + e * 14)

    def draw_over(self, p: QPainter, now: float) -> None:
        """The dots and their words (and the foot): nothing here moves while the space is still.
        Live (open) sessions draw as luminous solid shapes with an ambient glow (and emerald live indicator
        when idle); closed sessions draw as hollow dark-centered outlines so open vs closed reads instantly."""
        self.world(p)
        lit = self.neighbours(self.hovered) if self.hovered else set()
        order = sorted(self.space.nodes.values(), key=lambda n: (n.key in lit, n.live, n.lead))
        for n in order:
            g = self.grow(n, now)
            r = n.radius * g
            if r <= 0.3:
                continue
            spot = QPointF(n.x, n.y)
            alpha = 255 * n.shade * min(1.0, g * 1.4)
            if n.key == YOU:  # the middle: a ring with a dot in it, a faint glow round it
                glow(p, spot, r, r + 12, look.TEXT, 22 * n.shade)
                p.setBrush(QColor(look.GROUND))
                p.setPen(QPen(tinted(look.TEXT, 0.8 * alpha), 1.8))
                p.drawEllipse(spot, r, r)
                p.setBrush(tinted(look.TEXT, 0.8 * alpha))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(spot, r * 0.38, r * 0.38)
                continue
            tint = self.colour_of(n)
            if n.live:
                p.setBrush(Qt.BrushStyle.NoBrush)
                if n.state == "stopped":
                    p.setPen(QPen(tinted(look.AMBER, 0.9 * alpha), 1.5))
                    p.drawEllipse(spot, r + 4, r + 4)
                elif n.state == "needs":  # clearly red when still: the pulse goes out from it
                    p.setPen(QPen(tinted(look.RED, 0.92 * alpha), 1.7))
                    p.drawEllipse(spot, r + 3.2, r + 3.2)
                bright = n.key in lit or n.state != "idle" or (not n.team and bool(n.project))
                fill = mixed(tint, look.GROUND, 0.12 if bright else 0.24)
                p.setBrush(tinted(fill.name(), alpha))
                if n.key == self.hovered:
                    p.setPen(QPen(tinted(look.TEXT, 0.92 * alpha), 1.4))
                elif n.lead:  # a lead: a crisp subtle edge
                    p.setPen(QPen(tinted(mixed(tint, "#ffffff", 0.25).name(), 0.78 * alpha), 1.1))
                else:
                    p.setPen(Qt.PenStyle.NoPen)
                draw_shape(p, n.cli, spot, r)
                # Crisp emerald "online" badge on live idle/stopped nodes (working/needs already have status rings)
                if n.state in ("idle", "stopped") and r >= 4.0:
                    badge = QPointF(spot.x() + r * 0.72, spot.y() - r * 0.72)
                    br = max(2.1, r * 0.30)
                    p.setBrush(QColor(look.GROUND))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawEllipse(badge, br + 1.2, br + 1.2)
                    p.setBrush(tinted(look.GREEN, alpha))
                    p.drawEllipse(badge, br, br)
                # Context fullness arc for live nodes at >= 50% (subtle 50-74%, amber 75-84%, red 85%+)
                if n.context is not None and n.context >= 0.50 and r >= 4.0:
                    pct = clamp(n.context)
                    arc_r = r + (7.2 if n.state in ("working", "needs", "stopped") else 4.2)
                    arc_rect = QRectF(spot.x() - arc_r, spot.y() - arc_r, 2 * arc_r, 2 * arc_r)
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QPen(tinted(look.TEXT, 22 * n.shade), 1.3))
                    p.drawEllipse(arc_rect)
                    if pct >= 0.85:
                        arc_col, arc_w, arc_a = look.RED, 2.0, 0.95
                    elif pct >= 0.75:
                        arc_col, arc_w, arc_a = look.AMBER, 1.9, 0.90
                    else:
                        arc_col, arc_w, arc_a = mixed(tint, look.TEXT, 0.35).name(), 1.5, 0.58
                    p.setPen(QPen(tinted(arc_col, arc_a * alpha), arc_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    p.drawArc(arc_rect, 90 * 16, -round(pct * 360 * 16))
            else:
                # Closed / dormant session: hollow dark-obsidian interior + muted outline, slightly smaller
                rc = r * 0.84
                if n.state == "stopped":
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QPen(tinted(look.AMBER, 0.82 * alpha), 1.4, Qt.PenStyle.DashLine))
                    p.drawEllipse(spot, rc + 3.6, rc + 3.6)
                is_lit = n.key in lit or n.key == self.chosen
                if is_lit:
                    p.setBrush(tinted(mixed(tint, "#0b0d14", 0.78).name(), 0.95 * alpha))
                    rim = look.TEXT if n.key == self.hovered else tint
                    p.setPen(QPen(tinted(rim, 0.92 * alpha), 1.6))
                else:
                    p.setBrush(QColor(11, 13, 20, int(0.92 * alpha)))
                    rim = mixed(tint, look.MUTED, 0.32).name()
                    p.setPen(QPen(tinted(rim, 0.68 * alpha), 1.5))
                draw_shape(p, n.cli, spot, rc)
            if n.key == self.chosen:
                ring_r = (r if n.live else r * 0.84) + 7
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(tinted(look.TEXT, alpha), 1.2, Qt.PenStyle.DotLine))
                p.drawEllipse(spot, ring_r, ring_r)
        # Magnetic drag-to-team tether + target ring when dragging a lone node over a merge target
        if self.dragging and self.drop_target:
            src = self.space.nodes.get(self.dragging)
            tgt = self.space.nodes.get(self.drop_target)
            if src is not None and tgt is not None:
                mcol = look.GREEN if tgt.team else "#d97757"
                p.setPen(QPen(tinted(mcol, 180), 1.4, Qt.PenStyle.DashLine))
                p.drawLine(QPointF(src.x, src.y), QPointF(tgt.x, tgt.y))
                tr = tgt.radius + 8.0
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(tinted(mcol, 210), 1.5, Qt.PenStyle.DashLine))
                p.drawEllipse(QPointF(tgt.x, tgt.y), tr, tr)
        # Drag-to-detach severance indicator when pulling a team member far outside its cluster
        if self.dragging and self.detaching:
            src = self.space.nodes.get(self.dragging)
            if src is not None and src.team:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(tinted(look.RED, 210), 1.5, Qt.PenStyle.DashLine))
                p.drawEllipse(QPointF(src.x, src.y), src.radius + 7.0, src.radius + 7.0)
        p.resetTransform()
        self.draw_words(p, now, order, lit)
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
        elif self.dragging and self.detaching:
            src = self.space.nodes.get(self.dragging)
            if src is not None and src.team:
                badge_txt = f"× Detach from {src.team}"
                tip_pt = self.to_screen(src.x, src.y - src.radius - 14)
                f = ui_px(11, True)
                fm = QFontMetricsF(f)
                bw = fm.horizontalAdvance(badge_txt) + 18.0
                bh = 22.0
                bx = max(8.0, min(self.width() - bw - 8.0, tip_pt.x() - bw / 2.0))
                by = max(72.0, tip_pt.y() - bh - 4.0)
                rect = QRectF(bx, by, bw, bh)
                p.setBrush(QColor(look.CARD))
                p.setPen(QPen(QColor("#3a282c"), 1.0))
                p.drawRoundedRect(rect, float(look.RADIUS_SMALL), float(look.RADIUS_SMALL))
                p.setFont(f)
                p.setPen(QColor(look.RED))
                p.drawText(rect, Qt.AlignmentFlag.AlignCenter, badge_txt)
        self.draw_foot(p)

    def rank(self, n: Node, lit: set[str]) -> int:
        """Whose words stay where two would sit on each other: lit (the hovered one first), needs you, a lead
        (and you), working, the rest."""
        if n.key in lit:
            return -1 if n.key == self.hovered else 0
        focus = self.focus_on()
        after = 10 if focus is not None and n.team != focus and n.key != YOU else 0  # the team in focus first
        if n.state == "needs":
            return RANKS["needs"] + after
        if n.lead or n.key == YOU:
            return RANKS["lead"] + after
        return RANKS.get(n.state, 4) + after

    def word_spots(self, now: float, order: list[Node], lit: set[str]) -> list[tuple[Node, tuple, QRectF, float]]:
        """Each dot's words to draw (runs, where, how seen): its name, then its model line, at their own size at
        any zoom; by rank, those that would sit on words already placed (or on a team's name) left out, the
        model line first. Fading out farther than NAMES_FROM, the lit ones' kept."""
        s = self.cam.s
        far = words_fade(s, self.space.tuning.fade)
        taken = [spot.adjusted(-2, -1, 2, 1) for spot in self.labels.values()]
        out = []
        for n in sorted(order, key=lambda n: (self.rank(n, lit), n.key)):
            g = self.grow(n, now)
            on = n.key in lit
            live_boost = 1.0 if (n.live or n.key == YOU or on) else 0.72
            seen = n.shade * min(1.0, g * 1.4) * (1.0 if n.lead or n.key == YOU or on else 0.88) * live_boost * (1.0 if on else far)
            if seen < 0.02:
                continue
            r_vis = n.radius * g * (1.0 if (n.live or n.key == YOU) else 0.84)
            under = self.to_screen(n.x, n.y + r_vis)
            big = n.lead or n.key == YOU
            if n.key == YOU:
                name_colour = mixed(look.TEXT, look.GROUND, 0.25).name()
            elif on:
                name_colour = look.TEXT
            elif not n.live:
                name_colour = look.MUTED
            else:
                name_colour = look.TEXT if (n.state != "idle" or big or not n.team) else mixed(look.TEXT, look.MUTED, 0.22).name()
            size = WORDS[YOU if n.key == YOU else "lead" if n.lead else "member"]
            name = ((n.name, size, n.key == self.hovered or (n.live and n.lead), False, name_colour),)
            _, name_spot = self.spot_of(name, QPointF(under.x(), under.y() + 3))
            parts = [(name, name_spot)]
            sub_text = n.activity if (n.live and n.state == "working" and n.activity) else n.model
            if sub_text:
                if n.live and n.state == "working" and n.activity:
                    base_col = mixed(look.BLUE, look.TEXT, 0.42).name()
                else:
                    base_col = n.colour
                colour = base_col if on else mixed(base_col, look.GROUND, 0.22 if n.live else 0.35).name()
                runs_sub: list[tuple[str, int, bool, bool, str]] = [(sub_text, WORDS["model"], False, True, colour)]
                if n.live and n.context is not None and n.context >= 0.75:
                    pct_col = look.RED if n.context >= 0.85 else look.AMBER
                    runs_sub.append((f" · {round(n.context * 100)}%", WORDS["model"], True, True, pct_col))
                sub_runs = tuple(runs_sub)
                parts.append((sub_runs, self.spot_of(sub_runs, QPointF(under.x(), name_spot.bottom() - 2 * HALO + 1))[1]))
            if not on:  # its model line goes first, then its name
                while parts and any(spot.intersects(other) for _, spot in parts for other in taken):
                    parts.pop()
            for runs, spot in parts:
                taken.append(spot.adjusted(HALO, HALO, -HALO, -HALO))
                out.append((n, runs, spot, seen))
        return out

    def draw_words(self, p: QPainter, now: float, order: list[Node], lit: set[str]) -> None:
        """Each dot's words (word_spots), from the sprites, the halo round them."""
        for _, runs, spot, seen in self.word_spots(now, order, lit):
            self.put(p, runs, QPointF(spot.center().x(), spot.top() + HALO), seen)

    def footer_words(self) -> str:
        """The foot's words: the dot picked ('shop · api'; a lone session by its title alone), else the hint."""
        chosen = self.space.nodes.get(self.chosen) if self.chosen else None
        if chosen is None:
            return (f"{self.focused} · Esc or a click on the ground: all teams" if self.focused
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
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(look.MUTED))
            draw_shape(p, cli, QPointF(x - 7, mid), 3.5)
            x -= 22
        said = self.footer_words()
        room = x - 8
        if room > 40:
            p.setPen(QColor(look.DIM))
            p.drawText(QRectF(6, top, room, FOOT), Qt.AlignmentFlag.AlignVCenter,
                       metrics.elidedText(said, Qt.TextElideMode.ElideRight, int(room)))

    def draw_flights(self, p: QPainter, now: float) -> None:
        self.world(p)
        for f in self.flights:
            a, b = self.space.nodes.get(f.a), self.space.nodes.get(f.b)
            if a is None or b is None or not f.start <= now < f.lands:
                continue
            path = QPainterPath(QPointF(a.x, a.y))
            path.lineTo(QPointF(b.x, b.y))
            comet(p, path, in_out((now - f.start) / f.seconds), f.colour, False, 0.8)

    def layer(self, draw, now: float) -> QPixmap:
        ratio = self.devicePixelRatioF()
        out = QPixmap(QSize(math.ceil(self.width() * ratio), math.ceil(self.height() * ratio)))
        out.setDevicePixelRatio(ratio)
        out.fill(Qt.GlobalColor.transparent)
        p = QPainter(out)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        draw(p, now)
        p.end()
        return out

    def paintEvent(self, event) -> None:
        self.paints += 1
        now = self.now()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        if self.full:  # reshaping: all of it, each frame
            self.draw_under(p, now)
            self.draw_auras(p, now)
            self.draw_over(p, now)
            self.draw_flights(p, now)
            return
        if self.cache is None:  # still (messages may fly over it): the picture once, then only where asked
            self.cache = (self.layer(self.draw_under, now), self.layer(self.draw_over, now))
        area = QRectF(event.rect())
        ratio = self.devicePixelRatioF()
        source = QRectF(area.x() * ratio, area.y() * ratio, area.width() * ratio, area.height() * ratio)
        p.drawPixmap(area, self.cache[0], source)
        self.draw_auras(p, now)
        p.resetTransform()
        p.drawPixmap(area, self.cache[1], source)
        self.draw_flights(p, now)

    # --- the pointer -------------------------------------------------------------------------------------

    def _emit_hover(self, key: str | None) -> None:
        n = self.space.nodes.get(key) if key else None
        if n is not None and n.key != YOU and n.session:
            has_rel = any(n.session in p for p in self.related_links)
            can_unlink = bool(n.team) or has_rel
            team_live = sum(1 for m in self.space.alive() if n.team and m.team == n.team and m.live)
            can_intro = bool(n.team) and team_live >= 2
            self.node_hovered.emit(n.team, n.session, self.to_screen(n.x, n.y), n.live,
                                   float(n.context or 0.0), can_unlink, can_intro)
        else:
            self.node_hovered.emit("", "", QPointF(), False, 0.0, False, False)

    def mousePressEvent(self, event) -> None:
        point = event.position()
        self.pressed = point
        key = self.node_at(point)
        if key is not None and key != YOU and event.button() == Qt.MouseButton.LeftButton:
            self.dragging = key
            self.fitting = False  # the view holds still under the pointer while a dot is dragged
            self._emit_hover(None)
            n = self.space.nodes[key]
            n.fx, n.fy = n.x, n.y
            if not n.team and n.session:
                # Dragging a lone node: ghost it from physics so target orbs stay rock-steady for drag-to-team
                self.space.ghost_key = key
                self.space.target = 0.0
            else:
                self.space.ghost_key = None
                self.space.target = WAKE
                self.space.wake()
        else:
            self.panning = point
            self._emit_hover(None)
        self.wake(physics=False)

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

    def _far_from_team(self, node: Node, point: QPointF) -> bool:
        """True when a team member is dragged >165px away from its teammates' centroid (drag-to-detach)."""
        if not node.team:
            return False
        mates = [m for m in self.space.alive() if m.team == node.team and m.key != node.key]
        if not mates:
            return False
        cx = sum(m.x for m in mates) / len(mates)
        cy = sum(m.y for m in mates) / len(mates)
        cp = self.to_screen(cx, cy)
        return math.hypot(point.x() - cp.x(), point.y() - cp.y()) > 165.0

    def mouseMoveEvent(self, event) -> None:
        point = event.position()
        if self.dragging is not None:
            n = self.space.nodes.get(self.dragging)
            if n is not None:
                wx, wy = self.to_world(point)
                n.fx, n.fy = wx, wy
                if self.space.ghost_key == self.dragging:
                    n.x, n.y, n.vx, n.vy = wx, wy, 0.0, 0.0
                    self.drop_target = self._find_drop_target(self.dragging, point)
                    self.detaching = False
                    self.cache = None
                    self.update()
                else:
                    target = self._find_drop_target(self.dragging, point)
                    detach = self._far_from_team(n, point)
                    if target != self.drop_target or detach != self.detaching:
                        self.drop_target = target
                        self.detaching = detach
                        self.redraw()
            return
        if self.panning is not None:
            dx, dy = point.x() - self.panning.x(), point.y() - self.panning.y()
            self.panning = point
            self.fitting = False
            for c in (self.cam, self.aim):
                c.x -= dx / self.cam.s
                c.y -= dy / self.cam.s
            self.cache = None
            self.update()
            self.viewport_changed.emit()
            return
        key = self.node_at(point)
        if key != self.hovered:
            self.hovered = key
            self._emit_hover(key)
            self.redraw()
        team = self.team_at(point)
        self.setCursor(Qt.CursorShape.PointingHandCursor if (key and key != YOU) or team
                       else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, event) -> None:
        point = event.position()
        click = self.pressed is not None and math.hypot(point.x() - self.pressed.x(), point.y() - self.pressed.y()) < 4
        merged: tuple[str, str, str, QPoint] | None = None
        detached: tuple[str, str] | None = None
        if self.dragging is not None:
            was_ghost = self.space.ghost_key == self.dragging
            was_detaching = self.detaching
            self.space.ghost_key = None
            n = self.space.nodes.get(self.dragging)
            if n is not None:
                n.fx = n.fy = None
                if click:
                    self.clicked(n)
                elif was_detaching and n.team and n.session:
                    detached = (n.team, n.session)
                elif self.drop_target and not n.team and n.session:
                    tgt = self.space.nodes.get(self.drop_target)
                    if tgt is not None:
                        merged = (n.session, tgt.team, tgt.session, self.mapToGlobal(point.toPoint()))
                elif was_ghost:
                    self.space.wake(0.22)
            self.dragging = None
            self.drop_target = None
            self.detaching = False
            self.space.target = 0.0
            if not self.lively():
                self.settle()
            self.cache = None
        elif click and event.button() == Qt.MouseButton.LeftButton:
            team = self.team_at(point)
            if team is not None:
                self.focus(team)
                self.team_picked.emit(team)
            elif self.node_at(point) is None:
                if self.focused is not None or self.spotlight is not None:  # the ground: back to them all
                    self.spotlight = None
                    self.focus(None)
                self.chosen = None
                self.background_clicked.emit()
        self.panning = self.pressed = None
        self.wake(physics=False)
        self.update()
        self.viewport_changed.emit()
        if detached is not None:
            self.detach_asked.emit(*detached)
        elif merged is not None:
            self.drop_merge.emit(*merged)

    def clicked(self, n: Node) -> None:
        """A dot clicked: a lead of a team not in focus eases onto its team (its card in the Preview); any
        other member is picked (the Preview follows it, d and H act on it), its team in focus; a lone
        session picked, the focus let go."""
        if n.lead and n.team and n.team != self.focused:
            self.focus(n.team)
            self.team_picked.emit(n.team)
            return
        self.chosen = n.key
        self.focus(n.team or None)
        self.picked.emit(n.team, n.session)

    def contextMenuEvent(self, event) -> None:
        key = self.node_at(QPointF(event.pos()))
        n = self.space.nodes.get(key) if key is not None else None
        if n is not None and key != YOU and n.session:
            self.chosen = n.key
            self.redraw()
            self.menu_asked.emit(n.team, n.session, event.globalPos())
        elif n is None:
            self.background_menu.emit(event.globalPos())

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
        self.fitting = False
        self.aim = Camera(self.aim.x, self.aim.y, s)
        self.cache = None
        self.wake(physics=False)
        self.update()
        self.zoom_changed.emit(self.zoom_percent())
        self.viewport_changed.emit()

    def pan_to_world(self, wx: float, wy: float) -> None:
        """Jump/pan camera centre directly to world coordinates (used by MinimapHud)."""
        self.fitting = False
        self.cam = Camera(wx, wy, self.cam.s)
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

    def leaveEvent(self, event) -> None:
        if self.hovered is not None and self.dragging is None:
            self.hovered = None
            self._emit_hover(None)
            self.redraw()

    def wheelEvent(self, event) -> None:
        point = event.position()
        wx, wy = self.to_world(point)
        s = max(0.2, min(4.0, self.aim.s * 1.0015 ** event.angleDelta().y()))
        self.fitting = False
        self.aim = Camera(wx - (point.x() - self.width() / 2) / s, wy - (point.y() - self.view_height() / 2) / s, s)
        self.cache = None
        self.wake(physics=False)
        self.update()
        self.zoom_changed.emit(self.zoom_percent())
        self.viewport_changed.emit()

    def fit(self) -> None:
        """Every team in view again (a double click on the ground): any focus or spotlight let go."""
        self.focused = None
        self.spotlight = None
        self.fitting = True
        self.redraw()
        self.zoom_changed.emit(self.zoom_percent())
        self.viewport_changed.emit()


# --- the dashboard's teams, told to the space ------------------------------------------------------------


def lone_state(tone: str) -> str:
    """A lone session's state in the space, by its row's tone: needs you (a prompt, a permission) rings; one
    that waits for you after its turn does not (it is tied to you instead); a background command is idle,
    as a member's is."""
    if tone.startswith("your-turn!"):
        return "needs"
    if tone == "working":
        return "working"
    return "stopped" if tone.startswith("to-continue") else "idle"


def clip(words: str, most: int) -> str:
    return words if len(words) <= most else words[:most - 1].rstrip() + "…"


def lone_of(snap: DashSnapshot, *, include_recent: bool = False,
            recent_limit: int = 12) -> tuple[list[Member], dict[tuple[str, str], tuple[str, int]]]:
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
            st = lone_state(view.tone)
            sub = VM.model_words(told) + (" ↓" if fell else "")
            sub_col = look.AMBER if fell else look.TEXT
            label = clip(view.title or view.project or "(no title yet)", LONE_MOST)
        else:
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
        act = getattr(session, "last_action", "") if (view.open and st == "working" and session is not None) else ""
        ctx = getattr(view, "context", None) if view.open else None
        member = Member("", label, False, st, view.cli, sub, sub_col, view.id, view.project or "",
                        live=view.open, context=ctx, activity=act)
        members.append(member)
        if view.open and view.tone.startswith("your-turn"):
            links[pair(member.key, YOU)] = ("you", 0)
    return members, links


def members_of(snap: DashSnapshot, *, include_recent: bool = False) -> tuple[list[Member], dict[tuple[str, str], tuple[str, int]]]:
    """Each open member of every team (as the table says its model), and the wires: two members who
    talked (bus), a member and you; then the lone sessions (lone_of)."""
    members: list[Member] = []
    links: dict[tuple[str, str], tuple[str, int]] = {}
    for view in snap.view.teams:
        opened: set[str] = set()
        for m in view.members:
            state = standing(m)
            if state == "closed":
                if not include_recent or not m.session:
                    continue
                opened.add(m.name)
                sess = snap.sessions.get(m.session)
                last_at = getattr(sess, "last_active", None) if sess is not None else None
                age = VM.ago(last_at) if last_at else ""
                words = f"closed · {age}" if age else "closed"
                members.append(Member(view.name, m.name, m.lead and not view.peers, "idle", m.cli, words,
                                      look.MUTED, m.session, getattr(view, "project", "") or "", live=False))
                continue
            opened.add(m.name)
            sess = snap.sessions.get(m.session) if m.session else None
            live = (sess.exit is Exit.RUNNING) if sess is not None else (state != "stopped")
            words = VM.model_words(m) + (" ↓" if m.fell_back else "")
            if not live and m.label:
                short_st = m.label.lstrip("●▲◐✓‖○×? ").strip()
                words = short_st or words
            sub_col = look.AMBER if (m.fell_back or (not live and state == "stopped")) else (look.TEXT if live else look.MUTED)
            act = getattr(sess, "last_action", "") if (live and STATES[state] == "working" and sess is not None) else ""
            ctx = getattr(m, "context", None) if live else None
            members.append(Member(view.name, m.name, m.lead and not view.peers, STATES[state], m.cli, words,
                                  sub_col, m.session or "", getattr(view, "project", "") or "", live=live,
                                  context=ctx, activity=act))
        for (x, y), count in pairs_of(view).items():
            a, b = key_of(view.name, x, opened), key_of(view.name, y, opened)
            if a is None or b is None or a == b:
                continue
            links[pair(a, b)] = ("you" if YOU in (a, b) else "bus", count)
    lone, ties = lone_of(snap, include_recent=include_recent)
    return members + lone, links | ties


def key_of(team: str, name: str, opened: set[str]) -> str | None:
    """A name in a team's messages as the space's key: its open member's, or you."""
    node = node_of(name, opened)
    return None if node is None else node if node == YOU else f"{team}/{node}"


class Messages:
    """What each team said, seen once: the messages new since the last look fly (the first look only
    takes note), between two open members or a member and you."""

    def __init__(self) -> None:
        self.seen: dict[str, set] = {}

    def new(self, snap: DashSnapshot, members: list[Member]) -> list[tuple[str, str]]:
        opened: dict[str, set[str]] = {}
        for m in members:
            opened.setdefault(m.team, set()).add(m.name)
        out = []
        for name, state in snap.team_states.items():
            said = list(getattr(state, "said", None) or [])
            keys = {(m.sender, m.receiver, m.text) for m in said}
            if name not in self.seen:
                self.seen[name] = keys
                continue
            seen = self.seen[name]
            for message in said:
                key = (message.sender, message.receiver, message.text)
                if key in seen:
                    continue
                a = key_of(name, message.sender, opened.get(name, set()))
                b = key_of(name, message.receiver, opened.get(name, set()))
                if a is not None and b is not None and a != b:
                    out.append((a, b))
            self.seen[name] = keys
        for gone in set(self.seen) - set(snap.team_states):
            del self.seen[gone]
        return out


class TeamsSpace(QWidget):
    """The Teams panel: the graph space, and the Teams cards in its place while it is too narrow for it."""

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.setObjectName("teamsspace")
        self.space = GraphSpace()
        self.cards = TeamsPanel(accent)
        self.teams, self.none = self.cards.teams, self.cards.none
        self.narrow = NARROW
        self.include_recent = False
        self.messages = Messages()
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
        self.space.set_members(members, links, len(snap.view.teams))
        for a, b in self.messages.new(snap, members):
            self.space.send(a, b)
        self.none.setVisible(not snap.view.teams)
        if self.cards_shown():
            self.feed_cards()

    def feed_cards(self) -> None:
        if self.snap is not None and self.fed is not self.snap:
            self.fed = self.snap
            self.cards.set(self.snap)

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
