"""The graph space: every active team in one space that moves, like Obsidian's graph view (the Teams panel).

Each open member is a dot with its name under it, the lead larger, its shape its CLI (Claude Code a circle,
agy a rounded square, Codex a hexagon) and its model in a quiet monospace line under the name; a team is a
cluster in its own quiet tint, its name over it with a few words on how it stands. Links: the lead to each
member, the bus wires between two members who messaged each other, and a faint one to you once a member
told you something. Every team is a body with a steady shape of its own (spaceformation): its lead in the
middle, its members in slots of their own round it, the bodies never on each other, you in the middle with
clear ground round you. The dots glide to their places on springs and settle fully still: then nothing runs but
the needs-you pulse and the working arcs, on teamgraph's shared Beat, drawn only round those members over a
still picture of the rest. A member coming or going, a drag, a setting wakes it; a message or a state does not.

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
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QCursor,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication, QStackedLayout, QWidget

from .. import accounts, clis
from .. import viewmodel as VM
from ..sessions import Exit
from ..store import DashSnapshot
from . import look, signs
from .rail import NO_TEAMS, TeamsPanel
from .spaceflights import (  # noqa: F401  (some only for those who import them from here)
    Flight,
    Flights,
    SmokePuff,
    SpaceRing,
    StreamMote,
    UserShot,
    _draw_glow,
)
from .spaceformation import Body, Dot, Home, forces, plan
from .spacemessages import EVERYONE, Messages, Wire, cross_wires, key_of, pair, said_in, waiting_mail
from .spacetune import BUTTON_TIP, BUTTON_WORDS, TunePopover, Tuning, head_button
from .spacetune import load as load_tuning
from .teamgraph import (
    ASK,
    ASK_INK,
    ASK_PERIOD,
    ASK_SIGN,
    GLOW_SECONDS,
    LIT_SECONDS,
    NEEDS_PERIOD,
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

FRAME_MS = 16  # 60 a second, only while something moves
RESETTLE_MS = 90  # calm or no motion: a setting's new rest this long after its slider last moved
TINTS = ["#4db6a8", "#a08ce0", "#9cc05a", "#d48fc0", "#c9b38a", "#8fa8c8"]  # a team's (not a state's colour)
READING = "Reading your teams…"  # before the first reading: not yet known to be none
LONE_TINT = "#a3a3ad"  # a lone session of no project: a quiet grey
# a lone session's project's (by its name: the same each time): brighter than the teams', none of theirs, none
# near look.RED (needs you)
LONE_TINTS = ["#ffb38a", "#4fc3f7", "#b57cf2", "#5ed6a0", "#e9c46a", "#e879c0"]
_ACCOUNT_FALLBACKS = ("#8b5cf6", "#f97316", "#06b6d4", "#10b981", "#ec4899", "#eab308")
LONE_MOST = 22  # a lone session's title, in characters (its name under the dot)
RADIUS = {"lead": 10.0, "member": 7.0, YOU: 9.5}  # 20 and 14 pixels across at 1.0: a shape reads as its shape
APPEAR, VANISH = 0.6, 0.5  # seconds a member takes to grow in, to shrink away
FADE_SECONDS = 0.18  # hover: the rest fading, the lit coming up
FADED = 0.16  # what is left of a dot hover leaves out
# the springs to each dot's place (spaceformation): how hard they pull a frame, how much of a speed is kept
SPRING, SPEED_KEEP = 0.034, 0.79
GLIDE = 0.16  # a share of a ring's way to its place made each frame
LEAN = 0.16  # how much of a dragged member's way its team leans after it
CANVAS_SHAPE = 1.3  # the canvas is laid out for an open sky about this wide for its height, whatever the window is now
AT_REST = 0.05  # world units: nearer its place than this is there
STILL_SPEED = 0.03  # world units a frame: slower than this is no move anyone sees
CALM_FRAMES = 10
SAID_STATES = ("working", "aside", "needs", "asks")  # the line under the name says what it does, or needs, not its model
BREATHES = ("working", "needs", "aside", "asks")
# A question's bubble (teamgraph.ASK: warm white, as nothing else here but you; dark words on it).
BUBBLE_TALL, BUBBLE_MOST = 20.0, 30  # pixels; characters of the question in it
BUBBLE_WAYS = ((0.8, -1.0), (-0.8, -1.0), (0.0, -1.0), (1.0, 0.0), (-1.0, 0.0))  # from the dot, the first clear one
BUBBLE_LIFTS = (0.0, 14.0, 30.0)  # farther off when nothing nearer is clear
BOB, BOB_SECONDS, POP_SECONDS = 1.6, 2.8, 0.35
ARROWS = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
PICK_MORE = Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier  # with a click: one more
LINK_TIP = "Tied by hand. Right-click: remove this link"
CHIP_SPOTS = (0.5, 0.6, 0.4, 0.68, 0.32, 0.76, 0.24, 0.84)  # along a link, from the dot hovered
# How much two said to each other: their link's width, in steps the eye tells apart (messages from, pixels more).
WEIGHTS = ((50, 2.4), (20, 1.6), (5, 0.9), (1, 0.35))
# How long since they last did: how bright it is (seconds up to, share); a link nobody's time is known for between.
FRESH = ((600.0, 1.0), (3600.0, 0.8), (6 * 3600.0, 0.6))
FRESH_LEAST, FRESH_UNKNOWN = 0.42, 0.75
# The ways a link that would run through dots may take round them: how far it bows, of its length (0: straight).
TITLE_HALF = 80.0  # half a team's title ('shop · 1 needs you · 2 working'), for the links to keep clear of
BOWS = (0.0, 0.2, -0.2, 0.38, -0.38, 0.6, -0.6, 0.85, -0.85)
WAKE = 0.35  # alpha a change wakes it to; a drag holds it here
WORDS = {"lead": 13, "member": 12, YOU: 12, "model": 11}  # pixels, at any zoom: words are never scaled
NAMES_FROM = 0.45  # farther out than this the dots' words fade out (the hovered one's and its neighbours' stay)
NAMES_FADE = 0.07  # over this much zoom under NAMES_FROM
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
TEAM_PX = 12  # a team's name, the same size at any zoom
RING_GAP, RING_OPEN = 4.0, 0.9  # pixels free beside a name on its ring; the most of a ring's width it opens
TEAM_ABOVE = 36.0  # pixels from its highest dot's top to its name's (clears aura + context bar)
NARROW = QSize(160, 150)  # under this the Teams cards stand in for the space
CLIS = {cli: clis.short(cli) for cli in ("claude", "agy", "codex")}  # the foot's key to the shapes
STATES = {"asks": "asks", "needs": "needs", "waiting": "waiting", "working": "working", "aside": "aside", "stopped": "stopped", "resting": "idle"}  # teamgraph.standing's
NEEDS_OK = VM.LIVE["permission"][0]  # 'needs your OK'
# what a team's name says of its members, two at most, in this order: for one, for more
TEAM_WORDS = (("asks", "asks you", "ask you"), ("needs", "needs you", "need you"),
              ("waiting", "waits for you", "wait for you"), ("working", "working", "working"), ("aside", "bg", "bg"),
              ("stopped", "stopped", "stopped"))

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
    context: float | None = None  # 0..1 context fullness (drawn as outer arc when >= 0.50)
    activity: str = ""  # compact live tool trace while working (e.g. "Edit auth.ts")
    account: str = ""  # configured multi-account profile name (e.g. "Work"), "" for default single-dir
    account_color: str = ""  # profile hex accent color when configured
    mark: str = ""  # stopped: the sign the table gives why (◐ a limit, ▲ cut off, ○ unanswered, × an error)
    asks: str = ""  # state asks: the question it put to you, in a few words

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
    room: float = 10.0  # half the width its body keeps for it: steady while its words change with its work
    scale: float = 1.0  # the settings' node size
    project: str = ""  # a lone session's (its hue)
    live: bool = True  # True while its session is open; False for closed sessions in "All nodes" mode
    context: float | None = None  # 0..1 context fullness
    activity: str = ""  # live tool trace while working
    pinned: bool = False  # user-pinned position in Canvas Space: physics leaves it locked in place
    account: str = ""  # configured multi-account profile name (e.g. "Work"), "" for single-dir
    account_color: str = ""  # configured profile hex accent color
    mark: str = ""  # why it stopped, as a sign (Member.mark)
    asks: str = ""  # its question to you (Member.asks), in a bubble at the dot
    asked: float = -math.inf  # since when: the bubble pops up from then

    @property
    def radius(self) -> float:
        return (RADIUS[YOU] if self.key == YOU else RADIUS["lead" if self.lead else "member"]) * self.scale

    def measure(self) -> None:
        """Its box at zoom 1: its dot, its name and its model/activity line under it."""
        if self.key == YOU:
            self.half, self.below = 16.0, 2 * self.radius + 18
            return
        sub = self.activity if (self.live and self.state in SAID_STATES and self.activity) else self.model
        if self.account:
            acct_tag = clip(self.account, 12)
            sub = f"{sub} · {acct_tag}" if sub else acct_tag
        sub_w = QFontMetricsF(px_font(WORDS["model"])).horizontalAdvance(sub) if sub else 0.0
        if sub and self.live and self.context is not None and self.context >= 0.75:
            pct_tag = f" · {round(self.context * 100)}%"
            sub_w += QFontMetricsF(word_font(WORDS["model"], True, True)).horizontalAdvance(pct_tag)
        wide = max(QFontMetricsF(ui_px(WORDS["lead" if self.lead else "member"], True)).horizontalAdvance(self.name),
                   sub_w)
        self.half, self.below = max(self.radius + 2, wide / 2 + 2), 2 * self.radius + (35 if sub else 20)
        name = QFontMetricsF(ui_px(WORDS["lead" if self.lead else "member"], True)).horizontalAdvance(self.name) / 2
        line = 0.0 if not self.model else 44.0 if len(self.model) <= 13 else 54.0
        self.room = max(self.radius + 2, math.ceil((name + 2) / 6) * 6.0, line)

    def dot(self) -> Dot:
        """Itself as its body's plan is told of it (above and below from its middle)."""
        return Dot(self.key, self.name if self.team else self.session or self.name, self.team, self.lead, self.live,
                   self.room, self.radius + 13.0, self.radius + 35.0, max(14.0, self.radius * 1.4), self.project,
                   (self.x, self.y) if self.pinned else None)


@dataclass
class Bubble:
    """A question where it is drawn: its words, its box and what its tail points at, in screen pixels."""

    key: str
    words: str  # after the '?'; '' when there is room for that alone
    box: QRectF
    tip: QPointF
    way: tuple[int, int] = (0, 0)  # which way from the dot (BUBBLE_WAYS) and how far off: kept while it is clear

    def reach(self) -> QRectF:
        """All it may draw on, its bob with it."""
        return self.box.united(QRectF(self.tip.x() - 1, self.tip.y() - 1, 2, 2)).adjusted(-5, -5, 5, 5)


@dataclass
class Link:
    a: str
    b: str
    kind: str  # lead, bus, kin (a team nobody leads: drawn not), you, cross (between teams), rel (tied by hand)
    born: float
    count: int = 0
    lit_at: float = -math.inf  # a message landed: the link glows in its colour, then fades
    lit: str = look.TEXT
    at: float = 0.0  # the last message, in epoch seconds (0: not known)
    last: str = ""  # who said it: a dot's key, or YOU
    fresh: float = FRESH_UNKNOWN  # how bright, by how long ago that was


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


@functools.lru_cache(maxsize=256)
def _n5_core_sprite(cli: str, tint: str, r_half: int) -> QPixmap:
    """Pre-rendered 2x supersampled N5 bioluminescent core shape (eliminates per-node radial gradients)."""
    r = max(2.0, r_half * 0.5)
    pad = 2.0
    side = math.ceil((r + pad) * 2.0)
    scale = 2.0
    pm = QPixmap(int(side * scale), int(side * scale))
    pm.setDevicePixelRatio(scale)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    spot = QPointF(side / 2.0, side / 2.0)
    grad = QRadialGradient(spot, r * 1.15)
    grad.setColorAt(0.0, QColor("#ffffff"))
    grad.setColorAt(0.38, mixed(tint, "#ffffff", 0.35))
    grad.setColorAt(0.85, QColor(tint))
    grad.setColorAt(1.0, mixed(tint, look.GROUND, 0.35))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(grad)
    draw_shape(p, cli, spot, r)
    p.end()
    return pm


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
    """The nodes and links, the bodies they make up (spaceformation) and the springs that take each dot there."""

    nodes: dict[str, Node] = field(default_factory=dict)
    links: dict[tuple[str, str], Link] = field(default_factory=dict)
    alpha: float = 1.0  # over 0: moving, till every dot is at its place
    target: float = 0.0  # over 0: a drag holds it awake
    aspect: float = 1.0  # the view's width over its height: new bodies placed to fill it (the classic dock)
    tuning: Tuning = field(default_factory=Tuning)  # the settings: each a share of the space's own
    cluster_projects: bool = True  # lone sessions sharing the same project stand together
    ghost_key: str | None = None  # dragged lone node: nothing makes way for it, so targets stay still
    canvas_mode: bool = False  # True in full-bleed Canvas Space (its homes are kept)
    bodies: dict[str, Body] = field(default_factory=dict)  # each team, project and lone session: where it stands
    body_of: dict[str, str] = field(default_factory=dict)  # each dot's body
    discs: dict[str, list[float]] = field(default_factory=dict)  # each body as drawn now (x, y, reach), gliding there
    homes: dict[str, Home] = field(default_factory=dict)  # where each lives, here now or not
    rosters: dict[str, tuple[str, list[str]]] = field(default_factory=dict)  # a team: when made, everyone on it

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

    def arrange(self, held: str = "", keep: bool = True) -> None:
        """Every body to its place (spaceformation.plan), the dots to follow on their springs. held: the body
        being dragged, which stays under the pointer. keep: those moved over live there from now on."""
        t = self.tuning
        dots = [n.dot() for n in self.alive() if n.key != YOU]
        talks = {k: link.count for k, link in self.links.items() if link.kind in ("lead", "bus", "cross")}
        aspect = CANVAS_SHAPE if self.canvas_mode else self.aspect
        self.bodies = plan(dots, self.homes, rosters=self.rosters, talks=talks,
                           set_by=forces(t.link, t.distance, t.repel, t.centre),
                           shape=math.sqrt(min(2.5, max(0.4, aspect))), cluster=self.cluster_projects, held=held,
                           keep=keep)
        self.body_of = {k: key for key, body in self.bodies.items() for k in body.offsets}
        for key in set(self.discs) - set(self.bodies):
            del self.discs[key]
        for key, body in self.bodies.items():
            self.discs.setdefault(key, [body.x, body.y, body.r])

    def spread(self) -> float:
        """How far the settings hold the homes apart: 1 as built."""
        t = self.tuning
        return forces(t.link, t.distance, t.repel, t.centre).spread

    def carry(self, body: str, x: float, y: float) -> None:
        """A body dragged: its home where the pointer has it, the others making way."""
        home, spread = self.homes.get(body), self.spread()
        if home is not None:
            home.x, home.y = x / spread, y / spread
            self.arrange(held=body, keep=False)

    def place_of(self, key: str) -> tuple[float, float] | None:
        """Where a dot belongs: its slot in its body."""
        body = self.bodies.get(self.body_of.get(key, ""))
        if body is None or key not in body.offsets:
            return None
        dx, dy = body.offsets[key]
        return body.x + dx, body.y + dy

    def aims(self) -> dict[str, tuple[float, float]]:
        """Where each dot is going: its place, leaning after a team-mate you drag."""
        out = {k: at for k in self.body_of if (at := self.place_of(k)) is not None}
        for n in self.nodes.values():
            if n.fx is None or n.lead or not n.team or n.key not in out:
                continue
            lean = ((n.fx - out[n.key][0]) * LEAN, ((n.fy or 0.0) - out[n.key][1]) * LEAN)
            for k in self.bodies[self.body_of[n.key]].offsets:
                if k in out:
                    out[k] = (out[k][0] + lean[0], out[k][1] + lean[1])
        return out

    def tick(self) -> None:
        pull = SPRING * (0.4 + 1.33 * min(2.0, self.tuning.link))  # 1 as built (the links' pull at its default)
        aims, far = self.aims(), 0.0
        for n in self.alive():
            if n.fx is not None and n.fy is not None:
                n.x, n.y, n.vx, n.vy = n.fx, n.fy, 0.0, 0.0
                continue
            aim = aims.get(n.key)
            if n.pinned or n.key in (YOU, self.ghost_key) or aim is None:
                n.vx = n.vy = 0.0
                continue
            dx, dy = aim[0] - n.x, aim[1] - n.y
            n.vx, n.vy = (n.vx + dx * pull) * SPEED_KEEP, (n.vy + dy * pull) * SPEED_KEEP
            n.x += n.vx
            n.y += n.vy
            far = max(far, abs(dx), abs(dy), abs(n.vx) / STILL_SPEED * AT_REST, abs(n.vy) / STILL_SPEED * AT_REST)
        for key, disc in self.discs.items():
            body = self.bodies[key]
            for i, aim_at in enumerate((body.x, body.y, body.r)):
                off = aim_at - disc[i]
                disc[i] += off * GLIDE
                far = max(far, abs(off))
        if far < AT_REST and self.target == 0:
            self.rest()  # still to the eye: still in fact (nothing runs after)

    def rest(self) -> None:
        """Every dot at its place, at once and exactly."""
        aims = self.aims()
        for n in self.alive():
            n.vx = n.vy = 0.0
            if n.fx is not None and n.fy is not None:
                n.x, n.y = n.fx, n.fy
            elif not n.pinned and n.key not in (YOU, self.ghost_key) and n.key in aims:
                n.x, n.y = aims[n.key]
        for key, body in self.bodies.items():
            self.discs[key] = [body.x, body.y, body.r]
        if self.target == 0:
            self.alpha = 0.0


class GraphSpace(Flights, QWidget):
    """The space. set_members() gives it the open members and the wires each poll, send() a message to fly."""

    picked = Signal(str, str)  # a member's team and its session: the Preview follows it
    team_picked = Signal(str)  # a click on a team's name, or on a lead of a team not in focus: the team's card
    menu_asked = Signal(str, str, QPoint)  # a right-click on a dot: its team, its session, where
    team_menu_asked = Signal(str, QPoint)  # a right-click on a team's header (or unstarted member): team, where
    background_clicked = Signal()  # a left-click on blank canvas space (dismiss contextual preview)
    background_menu = Signal(QPoint)  # a right-click on blank canvas space (canvas actions)
    zoom_changed = Signal(int)  # zoom percentage for floating ZoomHud
    node_hovered = Signal(str, str, QPointF, bool, float, bool, bool)  # team, sid, pos, live, ctx, can_unlink, can_intro
    drop_merge = Signal(str, str, str, QPoint)  # source_sid, target_team, target_sid, global_pos
    pins_changed = Signal(object)  # dict[str, tuple[float, float]] of pinned session positions
    homes_changed = Signal(object)  # {body: {"x", "y", "order", "made", "seen"}}: where the canvas's bodies live
    moved_by_hand = Signal(str, object, object)  # what, the homes and the pins as they were before (put_back)
    many_changed = Signal(object)  # the sessions picked together (Shift+click), in the order picked
    undo_asked = Signal()  # Ctrl+Z
    message_asked = Signal()  # Ctrl+Enter: words to those picked together
    answer_asked = Signal(str, str)  # a click on a question's bubble: its dot's team and session, to go to its tab
    link_menu_asked = Signal(str, str, QPoint)  # a right-click on a link tied by hand: its two sessions, where
    viewport_changed = Signal()  # camera or node layout updated (for smart auto MinimapHud)

    def __init__(self, now: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self.now = now
        self.clock: Callable[[], float] = time.time  # the time of day messages are told in
        self.bows: dict[tuple[str, str], float] = {}  # how far each link bows round what is in its way
        self.mode = motion()
        self.space = Space()
        self.cam, self.aim = Camera(), Camera()
        self.canvas_mode = False  # True in Option B full-bleed Canvas Space (spatial dot grid, no legacy foot)
        self.zoom_told = 0  # the percent last told (zoom_changed)
        self.many: list[str] = []  # the sessions picked together
        self.bubbles: dict[str, Bubble] = {}  # the questions put to you, where they were drawn last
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
        self.focused: str | None = None  # the team eased onto (focus): the rest dimmed
        self.spotlight: str | None = None  # project spotlighted from PROJECTS rail (Canvas Mode)
        self.search_matches: set[str] | None = None  # session IDs matching live search spotlight (None = off)
        self.dragging: str | None = None
        self.drop_target: str | None = None  # magnetic merge target node key while dragging a lone node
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
        self.unplaced: set[str] = set()  # new dots with nobody of their team here: at their place once it is known
        self.classic_homes: dict[str, Home] = self.space.homes  # the classic dock's, for as long as it is up
        self.canvas_homes: dict[str, Home] = {}  # the canvas's: kept across restarts (homes_changed)
        self.homes_told: dict = {}
        self.laid: tuple = ()  # what the bodies were last arranged for: the same again moves nothing
        self.laid_shape = 1.0
        self.carrying: tuple[str, float, float] | None = None  # a body being dragged, and where in it it is held
        self.cache: tuple[QPixmap, ...] | None = None  # the still picture: under the auras, over them, over the messages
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
        self.resettle.timeout.connect(self.lay_again)

    # --- the world changing -------------------------------------------------------------------------

    def lively(self) -> bool:
        return self.mode == "full"

    def tint(self, team: str) -> str:
        if not team:  # a lone session: no team's tint
            return LONE_TINT
        if team not in self.tints:
            used = {self.tints[t] for t in self.teams() if t in self.tints}
            home = self.canvas_homes.get(f"team:{team}")
            free = [t for t in TINTS if t not in used]
            if home is not None and home.tint in free:  # the one it had before the restart
                self.tints[team] = home.tint
            else:
                self.tints[team] = free[0] if free else TINTS[len(self.tints) % len(TINTS)]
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
                    if self.chosen == key:
                        self.chosen = new_key
                    self.drop(key)
                    touched.add(node.team)
                else:
                    if self.hovered == key:
                        self.hovered = None
                        hover_refresh = True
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
            prev_state = node.state
            prev_live = node.live
            prev_ctx = node.context
            prev_session = node.session
            if (node.state, node.cli, node.model, node.colour, node.lead, node.session, node.project, node.live,
                    node.context, node.activity, node.account, node.account_color, node.mark, node.asks) != (
                    m.state, m.cli, m.model, m.colour, m.lead, m.session, m.project, m.live, m.context, m.activity,
                    m.account, m.account_color, m.mark, m.asks):
                if m.asks and node.asks != m.asks:
                    node.asked = now if animate else -math.inf
                if node.lead != m.lead:
                    touched.add(m.team)
                (node.state, node.cli, node.model, node.colour, node.lead, node.session, node.project, node.live,
                 node.context, node.activity, node.account, node.account_color, node.mark, node.asks) = (
                    m.state, m.cli, m.model, m.colour, m.lead, m.session, m.project, m.live, m.context, m.activity,
                    m.account, m.account_color, m.mark, m.asks)
                node.measure()
                restyled = True
                if (key == self.hovered
                        and (prev_live != m.live or prev_state != m.state
                             or prev_session != m.session or prev_ctx != m.context)):
                    hover_refresh = True
                if animate:
                    if not prev_live and m.live:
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
            nodes[YOU] = Node(YOU, "", YOU, False, 0.0, 0.0, -math.inf, scale=self.space.tuning.size)
            nodes[YOU].measure()
        elif not wanted and YOU in nodes:
            del nodes[YOU]
            self.space.links = {k: v for k, v in self.space.links.items() if YOU not in k}
        told = {pair(a, b) for a, b in (links or {})}
        for k, link in list(self.space.links.items()):  # a lone session's tie to you: only while it waits for you
            if k not in told and (link.kind == "cross"
                                  or link.kind == "you" and any(end.startswith("/") for end in k)):
                del self.space.links[k]
                restyled = True
        here = set(self.teams())
        for team in sorted(here - before):  # back again, its colour another's by now: a free one
            if any(self.tint(team) == self.tint(other) for other in here - {team}):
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
        for key, joined in arrived:  # once each has its place
            (self._spawn_team_join_fx if joined else self._spawn_arrival_fx)(nodes[key], now)
        if set(self.teams()) != before:
            self.fitting = True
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
                    account=m.account, account_color=m.account_color, mark=m.mark, asks=m.asks,
                    asked=now if m.asks and self.lively() else -math.inf)
        node.measure()
        nodes[m.key] = node
        self.tint(m.team)

    # --- the bodies: where the teams stand ------------------------------------------------------------------

    def arrange(self, force: bool = False, keep: bool = True) -> bool:
        """The bodies laid out again if who is here changed (or force): True when they were. The dots go there
        on their springs, a new one alone in its body starts there."""
        space = self.space
        wants = (frozenset((n.key, n.lead, n.room, n.radius, n.project, (n.x, n.y) if n.pinned else None)
                           for n in space.alive() if n.key != YOU),
                 tuple(sorted((t, made, *names) for t, (made, names) in space.rosters.items())),
                 space.cluster_projects)
        if wants == self.laid and not force and not self.unplaced:
            return False
        self.laid = wants
        if not space.homes:
            self.laid_shape = space.aspect
        space.arrange(keep=keep)
        self.bows.clear()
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
        for key, body in self.space.bodies.items():
            self.canvas_homes[key].seen = today
            if body.team:
                self.canvas_homes[key].tint = self.tint(body.team)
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
        """Every body placed afresh, those who talk side by side (the ones pinned by hand stay)."""
        self.moved_by_hand.emit("the tidying up", self.homes_now(), {})
        self.space.homes.clear()
        if self.space.alive():
            self.arrange(force=True)
            self.fitting = True
            self.changed()

    def set_pinned_positions(self, pins: dict[str, tuple[float, float]]) -> None:
        """Load saved session node pin positions and lock matching alive nodes in place."""
        self.pinned_positions = {sid: (float(x), float(y)) for sid, (x, y) in pins.items() if sid}
        for n in self.space.nodes.values():
            if n.key == YOU:
                continue
            pos = self.pinned_positions.get(n.session) if n.session else None
            if pos is not None:
                n.x, n.y = pos
                n.vx = n.vy = 0.0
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
        """Lock a session node at its current world coordinates so physics leaves it still."""
        if not session_id:
            return False
        node = next((n for n in self.space.alive() if n.session == session_id), None)
        if node is None:
            return False
        node.pinned = True
        node.vx = node.vy = 0.0
        self.pinned_positions[session_id] = (round(node.x, 1), round(node.y, 1))
        self.pins_changed.emit(dict(self.pinned_positions))
        if self.arrange():
            self.changed()
        else:
            self.redraw()
        return True

    def unpin_session(self, session_id: str) -> bool:
        """Release a pinned session node back to the space's layout forces."""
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
        """Unpin every pinned node in Canvas Space and let the layout settle naturally."""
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
            self.chosen = None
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
                if animate and kind in ("bus", "you"):
                    src = ends[0] if ends[0] is not None and ends[0].key != YOU else ends[1]
                    link.lit_at = now
                    link.lit = self.colour_of(src) if src is not None else look.accent()
                self.space.links[k] = link
                changed = True
            told = (count, at, last, fresh_of(at, clock))
            if told != (link.count, link.at, link.last, link.fresh):
                link.count, link.at, link.last, link.fresh = told
                changed = True
        return changed

    def set_state(self, key: str, state: str) -> None:
        node = self.space.nodes.get(key)
        if node is not None and node.state != state:
            node.state = state
            self.redraw()

    def tie(self, a: str, b: str, kind: str, alpha: float = 0.0) -> Link:
        """The link between two dots, made now when there is none: drawn from now on, moving nobody (alpha: how
        much it once woke the space by)."""
        k = pair(a, b)
        link = self.space.links.get(k)
        if link is None:
            link = self.space.links[k] = Link(k[0], k[1], kind, self.now() if self.lively() else -math.inf)
            self.cache = None
        return link

    def lay_again(self) -> None:
        self.arrange(force=True, keep=False)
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
            self.arrange(force=True, keep=False)
            self.changed()
        else:
            self.resettle.start()
            self.redraw()

    def set_motion(self, mode: str) -> None:
        if mode == self.mode:
            return
        self.mode = mode
        if not self.lively():
            self.clear_flights()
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
        return self.reshaping(now) or self.flying(now) or self.popping(now)

    def popping(self, now: float) -> bool:
        """A question's bubble coming up."""
        return any(0.0 <= now - n.asked < POP_SECONDS for n in self.space.alive())

    def reshaping(self, now: float) -> bool:
        """Anything that changes the still picture itself: the springs, a drag, a member growing in or
        shrinking away, hover's fade, the view moving. Each frame then draws the whole of it. Not a new link:
        it is in the picture at once, under the glow of the message that made it."""
        if self.dragging is not None or self.carrying is not None or (self.space.running() and self.space.alive()):
            return True
        if any(now - n.born < APPEAR or n.gone is not None for n in self.space.nodes.values()):
            return True
        if any(abs(n.shade - self.shade_aim(n)) > 0.004 for n in self.space.nodes.values()):
            return True
        if self.fitting and self.space.alive():
            self.aim_fit()
        c, a = self.cam, self.aim
        return abs(c.x - a.x) * c.s > 0.3 or abs(c.y - a.y) * c.s > 0.3 or abs(c.s - a.s) / a.s > 0.002

    def breathing(self) -> bool:
        return self.lively() and any(
            n.state in BREATHES
            or (n.live and n.context is not None and n.context >= 0.85)
            for n in self.space.alive()
        )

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
        if self.full or self.flying(now) or self.popping(now):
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
        self.step_flights(now, dt)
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
            self._last_flight_rects = []
            self.update()
        else:  # only messages & smoke: repaint current + previous flight rects so drifting smoke never smears
            cur_rects = [*self.flight_rects(), *self.lit_rects(now)]
            if self.popping(now):
                cur_rects += [bubble.reach().toAlignedRect() for bubble in self.bubbles.values()]
            for rect in (*self._last_flight_rects, *cur_rects):
                self.update(rect)
            self._last_flight_rects = cur_rects
        if cam_moved:
            self.viewport_changed.emit()
        if full != self.full or not self.moving(now):
            if not full:
                self.cam.x, self.cam.y, self.cam.s = self.aim.x, self.aim.y, self.aim.s
                for n in self.space.nodes.values():
                    n.shade = self.shade_aim(n)
                self.viewport_changed.emit()
            self.wake(physics=False)

    def aura_rect(self, n: Node):
        spot, reach = self.to_screen(n.x, n.y), (n.radius + 17) * self.cam.s + 3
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
        """Only round the members whose auras move: the working arc and glow, the needs-you pulse."""
        if not self.can_move() or not self.breathing():
            self.wake(physics=False)
            return
        for n in self.space.alive():
            if n.state in BREATHES or (n.live and n.context is not None and n.context >= 0.85):
                self.update(self.aura_rect(n))
        for bubble in self.bubbles.values():
            self.update(bubble.reach().toAlignedRect())

    def showEvent(self, event) -> None:
        self.wake(physics=False)

    def hideEvent(self, event) -> None:
        self.frames.stop()
        self.breaths.stop()

    def resizeEvent(self, event) -> None:
        self.space.aspect = self.width() / max(1.0, self.view_height())
        self.cache = None
        if self.space.alive():
            if self.fitting:
                was, now = self.laid_shape, self.space.aspect
                if not self.canvas_mode and not 0.75 < now / max(0.01, was) < 1.33:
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
        """Toggle soft spatial clustering of lone sessions sharing the same project."""
        if self.space.cluster_projects != on:
            self.space.cluster_projects = on
            self.arrange()
            self.changed()

    def set_hud_margins(self, left: float = 0.0, right: float = 0.0) -> None:
        """Inform aim_fit() how many pixels on the left and right edges are occluded by side HUDs."""
        next_m = (max(0.0, float(left)), max(0.0, float(right)))
        if next_m != self.hud_margins:
            self.hud_margins = next_m
            if self.fitting and self.space.alive():
                self.redraw()

    def team_has_closed(self, team: str) -> bool:
        """Whether any alive node in `team` is currently closed or unstarted."""
        return bool(team) and any(n.team == team and not n.live for n in self.space.alive())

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
        if self.canvas_mode:  # the teams' rings whole, their names on them
            rings = [self.space.discs[key] for key in {f"team:{n.team}" for n in nodes if n.team} & set(self.space.discs)]
            left = min([left, *(x - r - 4 for x, _, r in rings)])
            right = max([right, *(x + r + 4 for x, _, r in rings)])
            top = min([top, *(y - r - 4 for _, y, r in rings)])
            bottom = max([bottom, *(y + r + 4 for _, y, r in rings)])
            above = 12.0 if rings else 0.0
        # In full-bleed Canvas Mode, frame safely inside the open centre sky between floating side HUDs
        pad_left, pad_right = (self.hud_margins or (0.0, 0.0)) if self.canvas_mode else (0.0, 0.0)
        if self.canvas_mode and self.hud_margins is None and self.width() > 1040:  # not told yet: room for both
            pad_left = pad_right = 320.0
        usable_w = max(240.0, self.width() - pad_left - pad_right)
        usable_h = max(200.0, self.view_height() - above - (136.0 if self.canvas_mode and self.height() > 480 else 0.0))
        s = min(usable_w / max(1.0, right - left), usable_h / max(1.0, bottom - top))
        top_s = FOCUS_MOST if (focus is not None or spot is not None) else (1.55 if self.canvas_mode else FIT_MOST)
        s = max(0.2, min(top_s, s))
        cx = (left + right) / 2 - (pad_left - pad_right) / (2.0 * s)
        self.aim = Camera(cx, (top + bottom) / 2 - above / 2 / s, s)
        self.tell_zoom()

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

    def shade_aim(self, node: Node) -> float:
        if self.hovered is not None:
            return 1.0 if node.key in self.neighbours(self.hovered) else FADED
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

    def ring_of(self, team: str, alive: list[Node]) -> tuple[float, float, float]:
        """A team's ground as it is drawn now: its middle and how far it reaches."""
        disc = self.space.discs.get(f"team:{team}")
        if disc is not None:
            return disc[0], disc[1], disc[2]
        cx, cy = sum(n.x for n in alive) / len(alive), sum(n.y for n in alive) / len(alive)
        return cx, cy, max(math.hypot(n.x - cx, n.y - cy) for n in alive) + 34

    def name_on_ring(self, team: str, alive: list[Node]) -> QPointF:
        """Where a team's name goes: its top's middle, on the ring's highest point."""
        cx, cy, reach = self.ring_of(team, alive)
        high = self.to_screen(cx, cy - reach)
        return QPointF(high.x(), high.y() - TEAM_PX * 0.75)

    def ring_path(self, team: str, alive: list[Node]) -> QPainterPath:
        """A team's ring, open as wide as its name on it (a small one, far out: RING_OPEN of its width)."""
        cx, cy, reach = self.ring_of(team, alive)
        _, name = self.spot_of(self.team_runs(team, alive), self.name_on_ring(team, alive))
        middle, r = self.to_screen(cx, cy).x(), max(1.0, reach * self.cam.s)
        before, after = (math.degrees(math.asin(clamp_to((side + RING_GAP) / r, 0.0, RING_OPEN)))
                         for side in (middle - name.left(), name.right() - middle))
        around = QRectF(cx - reach, cy - reach, 2 * reach, 2 * reach)
        out = QPainterPath()
        out.arcMoveTo(around, 90.0 + before)
        out.arcTo(around, 90.0 + before, 360.0 - before - after)
        return out

    def team_runs(self, team: str, alive: list[Node]) -> tuple:
        tint, s, size = self.tint(team), self.cam.s, TEAM_PX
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
        """The ground, each team's ring and its name, the links (lit a moment in calm)."""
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
        for team in self.teams():
            alive = [n for n in nodes.values() if n.team == team and n.gone is None]
            any_live = any(n.live for n in alive)
            shade = max(n.shade for n in alive) * (1.0 if any_live else 0.42)
            tint = self.tint(team)
            if self.canvas_mode:  # its ring: the edge of its ground, its name on it
                orbit_pen = QPen(tinted(tint, (88 if any_live else 40) * shade), 1.0, Qt.PenStyle.DashLine)
                orbit_pen.setDashPattern([2.5, 5.5])
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(orbit_pen)
                p.drawPath(self.ring_path(team, alive))
        lit_calm = self.mode == "calm"
        leads = {n.team: n for n in nodes.values() if n.team and n.lead and n.gone is None}
        for link in self.space.links.values():
            a, b = nodes.get(link.a), nodes.get(link.b)
            if a is None or b is None or link.kind == "kin":
                continue
            grown = min(self.grow(a, now), self.grow(b, now))
            if self.full:  # growing with the rest of a moving picture; in a still one it is there at once
                grown *= ease_out(clamp((now - link.born) / APPEAR))
            shade = min(a.shade, b.shade)
            on = self.hovered is not None and self.hovered in (link.a, link.b)
            colour = self.colour_of(a if a.key != YOU else b)
            if lit_calm and 0 <= now - link.lit_at < LIT_SECONDS:
                colour, on = link.lit, True
            both_closed = a.key != YOU and b.key != YOU and not a.live and not b.live
            seen = min(1.0, self.space.tuning.thickness) * (0.55 if both_closed and not on else 1.0)
            alpha = 255 * grown * (1.0 if on else shade * link.fresh) * seen
            path = self._link_path(link, a, b, leads)
            width = self.width_of(link)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if link.kind == "rel":  # tied by hand: grey dashes
                colour = "#c8d0de" if on else "#768094"
                alpha = 230 * grown * (1.0 if on else shade)
                pen = QPen(tinted(colour, alpha), 1.25 + weight_of(link.count) * 0.5 + (0.45 if on else 0.0))
                pen.setStyle(Qt.PenStyle.DashLine)
                p.setPen(pen)
                p.drawPath(path)
            elif link.kind == "lead":
                # Member <-> Lead: crisp solid straight structural spoke with subtle halo glow
                base = mixed(colour, look.GROUND, 0.36)
                width += 0.65 if on else 0.0
                if not both_closed:
                    p.setPen(QPen(tinted(colour, alpha * (0.28 if on else 0.14)), width + 2.6,
                                  Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    p.drawPath(path)
                p.setPen(QPen(tinted((QColor(colour) if on else base).name(), alpha), width,
                              Qt.PenStyle.DashLine if both_closed else Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawPath(path)
            elif link.kind == "bus":
                # Member <-> Member: outward-curved soft dashed peer link (brightens cleanly on hover)
                base = mixed(colour, "#8d93a8", 0.45)
                width += 0.45 if on else 0.0
                alpha *= 1.0 if on else 0.8
                pen = QPen(tinted((QColor(colour) if on else base).name(), alpha), width)
                pen.setDashPattern([4.5, 4.5])
                p.setPen(pen)
                p.drawPath(path)
            elif link.kind == "cross":  # between two teams: from the one's colour to the other's, quiet inside them
                width += 0.5 if on else 0.0
                p.setPen(QPen(QBrush(self._blend(a, b, alpha, 1.0 if on else 0.4)), width,
                              Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawPath(path)
                colour = tone(self.colour_of(a), self.colour_of(b), 0.5)
            else:
                pen = QPen(QColor(colour) if on else QColor("#4a4a56"), width + (0.6 if on else 0))
                pen.setColor(tinted(pen.color().name(), 255 * grown * (shade if not on else 1) * seen * max(0.7, link.fresh)))
                if link.kind == "you":
                    pen.setStyle(Qt.PenStyle.DotLine)
                elif both_closed:
                    pen.setStyle(Qt.PenStyle.DashLine)
                p.setPen(pen)
                p.drawPath(path)
            if link.last in (link.a, link.b) and not both_closed and grown > 0.25:
                self._draw_ticks(p, path, link.last == link.a, tone(colour, "#ffffff", 0.38 if on else 0.22),
                                 alpha, max(1.1, width * 0.7), 4.2 if on else 3.4)
        p.resetTransform()
        for team in self.teams():  # its name over it, how it stands after
            alive = [n for n in nodes.values() if n.team == team and n.gone is None]
            if self.canvas_mode:  # on its ring's edge: no dot stands there and no link goes through
                top = self.name_on_ring(team, alive)
            else:
                cx = sum(n.x for n in alive) / len(alive)
                high = self.to_screen(cx, min(n.y - n.radius for n in alive))
                top = QPointF(high.x(), high.y() - TEAM_ABOVE)
            shade = max(n.shade for n in alive)
            self.labels[team] = self.put(p, self.team_runs(team, alive), top, 0.85 * shade)

    def _blend(self, a: Node, b: Node, alpha: float, inside: float) -> QLinearGradient:
        """The one's colour going over into the other's along the way, so much of it seen inside their own rings."""
        far = max(1.0, math.hypot(b.x - a.x, b.y - a.y))
        ends = []
        for n in (a, b):
            disc = self.space.discs.get(self.space.body_of.get(n.key, "")) if n.team else None
            ends.append(min(0.42, max(0.02, (disc[2] * 0.8 if disc is not None else n.radius) / far)))
        out = QLinearGradient(QPointF(a.x, a.y), QPointF(b.x, b.y))
        one, two = self.colour_of(a), self.colour_of(b)
        for at, share, seen in ((0.0, 0.0, inside), (ends[0], 0.12, 1.0), (1.0 - ends[1], 0.88, 1.0), (1.0, 1.0, inside)):
            out.setColorAt(at, tinted(tone(one, two, share), alpha * seen))
        return out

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

    def _link_path(self, link: Link, a: Node, b: Node, leads: dict[str, Node] | None = None) -> QPainterPath:
        """A lead's links and those tied by hand are straight; two members' bow gently outward, clear of their lead;
        one between teams is an arc, and one to you too when a dot is in its way (best_bow)."""
        path = QPainterPath(QPointF(a.x, a.y))
        dx, dy = b.x - a.x, b.y - a.y
        dist = math.hypot(dx, dy)
        if dist > 4.0 and (link.kind in ("you", "cross") or (link.kind == "bus" and a.team)):
            nx, ny = -dy / dist, dx / dist
            mx, my = (a.x + b.x) * 0.5, (a.y + b.y) * 0.5
            if link.kind == "bus":
                bow = min(26.0, dist * 0.16)
                lead = (leads.get(a.team) if leads is not None
                        else next((n for n in self.space.alive() if n.team == a.team and n.lead), None))
                if lead is not None:
                    off = nx * (mx - lead.x) + ny * (my - lead.y)
                    if off < -1.0 or (off <= 1.0 and ny > 0):  # right through it: over it, its words are under
                        nx, ny, off = -nx, -ny, -off
                    along = abs((dx * (lead.x - mx) + dy * (lead.y - my)) / dist)
                    if along < dist / 2:
                        bow = max(bow, 2.0 * (lead.radius + 26.0 - off))
            else:
                bow = self.bow_of(link, a, b) * dist
            if bow:
                path.quadTo(QPointF(mx + nx * bow, my + ny * bow), QPointF(b.x, b.y))
                return path
        path.lineTo(QPointF(b.x, b.y))
        return path

    def bow_of(self, link: Link, a: Node, b: Node) -> float:
        """How far a link bows, chosen once for where everyone stands: a drag passing by does not make it jump."""
        k = (link.a, link.b)
        if k not in self.bows:
            self.bows[k] = self.best_bow(link, a, b)
        return self.bows[k]

    def best_bow(self, link: Link, a: Node, b: Node) -> float:
        """The way with the least on it: other dots, their words, you, other teams' ground; then the straightest,
        then the outer one. One between teams is never quite straight: it is no spoke."""
        def spot(n: Node) -> tuple[float, float]:
            return self.space.place_of(n.key) or (n.x, n.y)

        (ax, ay), (bx, by) = spot(a), spot(b)
        dx, dy = bx - ax, by - ay
        dist = max(1.0, math.hypot(dx, dy))
        mx, my = (ax + bx) / 2, (ay + by) / 2
        near = [(*spot(n), n) for n in self.space.alive() if n is not a and n is not b]
        near = [(x, y, n) for x, y, n in near if math.hypot(x - mx, y - my) < dist + 60]
        own = {self.space.body_of.get(a.key), self.space.body_of.get(b.key)}
        grounds = [body for key, body in self.space.bodies.items() if key not in own and len(body.offsets) > 1]
        titles = [(body.x, body.y - body.r - TEAM_PX * 0.75) for body in self.space.bodies.values() if body.team]
        best, least = 0.0, math.inf
        for bow in BOWS if link.kind == "you" else BOWS[1:]:
            cx, cy = mx - dy * bow, my + dx * bow
            way = [((1 - t) ** 2 * ax + 2 * t * (1 - t) * cx + t * t * bx, (1 - t) ** 2 * ay + 2 * t * (1 - t) * cy + t * t * by)
                   for t in (i / 20 for i in range(1, 20))]
            cost = 12.0 * bow * bow + (0.4 if mx * (cx - mx) + my * (cy - my) < 0 else 0.0)
            for x, y, n in near:
                reach = n.radius + 9.0
                if any((px - x) ** 2 + (py - y) ** 2 < reach * reach for px, py in way):
                    cost += 10.0
                elif any(abs(px - x) < n.room and 0 < py - y < n.radius + 35.0 for px, py in way):
                    cost += 3.0
            cost += 8.0 * sum(any(abs(px - x) < TITLE_HALF and abs(py - y) < 10.0 for px, py in way) for x, y in titles)
            cost += sum(2.0 for g in grounds if any((px - g.x) ** 2 + (py - g.y) ** 2 < g.r * g.r for px, py in way))
            if cost < least - 1e-6:
                best, least = bow, cost
        return best

    def width_of(self, link: Link) -> float:
        """A link's width: its kind's own, more in steps by how much was said along it."""
        return ({"lead": 1.5, "cross": 1.2}.get(link.kind, 1.0) + weight_of(link.count)) * self.space.tuning.thickness

    def draw_auras(self, p: QPainter, now: float, clip_world: QRectF | None = None) -> None:
        """What moves round a member: the working arc and its glow, the needs-you pulse, a message's ripple.
        Calm and no motion: the arc stands still, no pulse (the needs-you ring is in draw_over)."""
        self.world(p)
        nodes = self.space.nodes
        lively = self.lively()
        leads: dict[str, Node] | None = None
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
            if leads is None:
                leads = {n.team: n for n in nodes.values() if n.team and n.lead and n.gone is None}
            fade = 1.0 - ease_out(since / GLOW_SECONDS)
            w = self.width_of(link)
            path = self._link_path(link, a, b, leads)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(tinted(link.lit, 95 * fade), w + 4.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawPath(path)
            p.setPen(QPen(tinted(link.lit, 235 * fade), w + 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawPath(path)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for n in self.space.alive():
            high_ctx = n.live and n.context is not None and n.context >= 0.85
            if n.state not in BREATHES and not high_ctx:
                continue
            r = n.radius * self.grow(n, now)
            if clip_world is not None:
                pad = r + 20.0
                if not clip_world.intersects(QRectF(n.x - pad, n.y - pad, 2.0 * pad, 2.0 * pad)):
                    continue
            spot = QPointF(n.x, n.y)
            if high_ctx and n.state not in ("needs", "asks"):
                c_pulse = 0.5 - 0.5 * math.cos(2 * math.pi * now / 2.6) if lively else 0.5
                _draw_glow(p, spot, r * 0.52, r + 9.5 + (4.2 * c_pulse if lively else 1.2),
                           "#e879c0", (26 + 26 * c_pulse) * n.shade)
                warn_r = r + 2.6 + (1.7 * c_pulse if lively else 0.8)
                warn_col = "#e879c0" if c_pulse >= 0.35 else look.AMBER
                warn_pen = QPen(tinted(warn_col, (145 + 75 * c_pulse) * n.shade), 1.35)
                warn_pen.setDashPattern([4.0, 2.6])
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(warn_pen)
                p.drawEllipse(spot, warn_r, warn_r)
            if n.state == "working":
                b = 0.5 - 0.5 * math.cos(2 * math.pi * now / 3.2) if lively else 0.5
                _draw_glow(p, spot, r * 0.6, r + 10 + 5 * b, look.BLUE, (34 + 34 * b) * n.shade)
                ring = QRectF(spot.x() - r - 4, spot.y() - r - 4, 2 * r + 8, 2 * r + 8)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(tinted(look.BLUE, 70 * n.shade), 1.6))
                p.drawEllipse(ring)
                p.setPen(QPen(tinted(look.BLUE, 255 * n.shade), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                turn = signs.phase_at(now) if lively else 0.0
                p.drawArc(ring, int((90 - turn) * 16), -110 * 16)
            elif n.state == "aside":
                b = 0.5 - 0.5 * math.cos(2 * math.pi * now / 4.2) if lively else 0.5
                _draw_glow(p, spot, r * 0.55, r + 9 + 4 * b, look.CYAN, (28 + 26 * b) * n.shade)
                ring = QRectF(spot.x() - r - 4, spot.y() - r - 4, 2 * r + 8, 2 * r + 8)
                p.setBrush(Qt.BrushStyle.NoBrush)
                pen = QPen(tinted(look.CYAN, 215 * n.shade), 1.8, Qt.PenStyle.DashLine, Qt.PenCapStyle.RoundCap)
                pen.setDashPattern([3.2, 4.0])
                p.setPen(pen)
                turn = (signs.phase_at(now) * 0.45) if lively else 0.0
                p.drawArc(ring, int((90 - turn) * 16), -360 * 16)
            elif n.state == "needs" and lively:
                share = (now / NEEDS_PERIOD) % 1
                reach = r + 3 + ease_out(share) * 12
                _draw_glow(p, spot, r * 0.6, r + 12, look.RED, 42 * n.shade)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(tinted(look.RED, 210 * (1 - share) ** 1.4 * n.shade), 1.6))
                p.drawEllipse(spot, reach, reach)
            elif n.state == "asks" and lively:  # slower and softer than a permission's: it can wait a moment
                share = (now / ASK_PERIOD) % 1
                reach = r + 3.5 + ease_out(share) * 10
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(tinted(ASK, 150 * (1 - share) ** 1.3 * n.shade), 1.3))
                p.drawEllipse(spot, reach, reach)
        self.draw_rings(p, now, clip_world)

    def draw_over(self, p: QPainter, now: float) -> None:
        """The dots (their words: draw_tops): nothing here moves while the space is still.
        Live (open) sessions draw as luminous solid shapes with an ambient glow (and emerald live indicator
        when idle); closed sessions draw as hollow dark-centered outlines so open vs closed reads instantly."""
        self.world(p)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        lit = self.neighbours(self.hovered) if self.hovered else set()
        order = sorted(self.space.nodes.values(), key=lambda n: (n.key in lit, n.live, n.lead))
        for n in order:
            g = self.grow(n, now)
            r = n.radius * g
            if r <= 0.3:
                continue
            spot = QPointF(n.x, n.y)
            alpha = 255 * n.shade * min(1.0, g * 1.4)
            if n.key == YOU:  # the middle: bioluminescent anchor ring with glowing white nucleus
                _draw_glow(p, spot, r * 0.5, r + (16 if self.canvas_mode else 12), "#ffffff", (42 if self.canvas_mode else 22) * n.shade)
                p.setBrush(QColor("#161a27" if self.canvas_mode else look.GROUND))
                p.setPen(QPen(tinted("#ffffff" if self.canvas_mode else look.TEXT, (0.92 if self.canvas_mode else 0.8) * alpha), 1.8))
                p.drawEllipse(spot, r, r)
                p.setBrush(tinted("#ffffff" if self.canvas_mode else look.TEXT, (0.95 if self.canvas_mode else 0.8) * alpha))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(spot, r * 0.42, r * 0.42)
                continue
            tint = self.colour_of(n)
            if n.live:
                if self.canvas_mode:
                    aura_col = (look.BLUE if n.state == "working" else look.RED if n.state == "needs"
                                else look.CYAN if n.state == "aside" else ASK if n.state == "asks"
                                else look.AMBER if n.state == "stopped" else tint)
                    aura_a = (62 if n.state not in ("idle", "waiting") else 30) * n.shade * min(1.0, g * 1.4)
                    _draw_glow(p, spot, r * 0.55, r + 12.5, aura_col, aura_a)
                p.setBrush(Qt.BrushStyle.NoBrush)
                if n.state == "stopped":
                    p.setPen(QPen(tinted(look.AMBER, 0.9 * alpha), 1.5))
                    p.drawEllipse(spot, r + 4, r + 4)
                elif n.state == "needs":  # clearly red when still: the pulse goes out from it
                    p.setPen(QPen(tinted(look.RED, 0.92 * alpha), 1.7))
                    p.drawEllipse(spot, r + 3.2, r + 3.2)
                elif n.state == "asks":
                    p.setPen(QPen(tinted(ASK, 0.85 * alpha), 1.6))
                    p.drawEllipse(spot, r + 3.5, r + 3.5)
                elif n.state == "waiting":  # its turn done: a ring closed and still, beside a working one's turning arc
                    p.setPen(QPen(tinted(look.GREEN, 0.5 * alpha), 1.2))
                    p.drawEllipse(spot, r + 4, r + 4)
                elif n.state == "aside" and not self.lively():  # crisp static cyan dashed ring when calm/off
                    pen_bg = QPen(tinted(look.CYAN, 0.88 * alpha), 1.5, Qt.PenStyle.DashLine)
                    pen_bg.setDashPattern([3.0, 3.6])
                    p.setPen(pen_bg)
                    p.drawEllipse(spot, r + 3.8, r + 3.8)
                elif (not self.lively() and n.state not in ("needs", "asks")
                      and n.context is not None and n.context >= 0.85):
                    pen_ctx = QPen(tinted("#e879c0", 0.82 * alpha), 1.35)
                    pen_ctx.setDashPattern([4.0, 2.6])
                    p.setPen(pen_ctx)
                    p.drawEllipse(spot, r + 3.0, r + 3.0)
                if self.canvas_mode:
                    # N5 Bioluminescent Soft Aura core: pre-rendered supersampled sprite + crisp stroke
                    core = _n5_core_sprite(n.cli, tint, max(4, round(r * 2.0)))
                    half_w = core.deviceIndependentSize().width() / 2.0
                    prev_op = p.opacity()
                    p.setOpacity(prev_op * clamp(alpha / 255.0))
                    p.drawPixmap(QRectF(spot.x() - half_w, spot.y() - half_w, half_w * 2.0, half_w * 2.0),
                                 core, QRectF(0, 0, core.width(), core.height()))
                    p.setOpacity(prev_op)
                    if n.key == self.hovered:
                        p.setBrush(Qt.BrushStyle.NoBrush)
                        p.setPen(QPen(tinted("#ffffff", 0.95 * alpha), 1.5))
                        draw_shape(p, n.cli, spot, r)
                    elif n.lead:
                        p.setBrush(Qt.BrushStyle.NoBrush)
                        p.setPen(QPen(tinted(tone(tint, "#ffffff", 0.35), 0.80 * alpha), 1.1))
                        draw_shape(p, n.cli, spot, r)
                else:
                    bright = n.key in lit or n.state != "idle" or (not n.team and bool(n.project))
                    fill = mixed(tint, look.GROUND, 0.12 if bright else 0.24)
                    p.setBrush(tinted(fill.name(), alpha))
                    if n.key == self.hovered:
                        p.setPen(QPen(tinted(look.TEXT, 0.95 * alpha), 1.5))
                    elif n.lead:  # a lead: a crisp subtle edge
                        p.setPen(QPen(tinted(tone(tint, "#ffffff", 0.35), 0.80 * alpha), 1.1))
                    else:
                        p.setPen(Qt.PenStyle.NoPen)
                    draw_shape(p, n.cli, spot, r)
                # Crisp emerald "online" badge on live idle nodes, why it stopped on a stopped one, red "!" on needs-you
                if n.state == "stopped" and r >= 4.0:
                    self.draw_mark(p, n, r, alpha)
                elif n.state in ("idle", "waiting") and r >= 4.0:
                    badge = QPointF(spot.x() + r * 0.72, spot.y() - r * 0.72)
                    br = max(2.1, r * 0.30)
                    p.setBrush(QColor(look.GROUND))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawEllipse(badge, br + 1.2, br + 1.2)
                    p.setBrush(tinted(look.GREEN, alpha))
                    p.drawEllipse(badge, br, br)
                elif n.state == "aside" and r >= 4.0:
                    # Crisp cyan background-command badge (dark halo + cyan pill + play triangle)
                    badge = QPointF(spot.x() + r * 0.78, spot.y() - r * 0.78)
                    br = max(3.5, r * 0.42)
                    p.setBrush(QColor(look.GROUND))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawEllipse(badge, br + 1.2, br + 1.2)
                    p.setBrush(tinted(look.CYAN, alpha))
                    p.drawEllipse(badge, br, br)
                    tri = QPolygonF([
                        QPointF(badge.x() - br * 0.28, badge.y() - br * 0.42),
                        QPointF(badge.x() + br * 0.48, badge.y()),
                        QPointF(badge.x() - br * 0.28, badge.y() + br * 0.42),
                    ])
                    p.setBrush(QColor(look.GROUND))
                    p.drawPolygon(tri)
                elif n.state == "needs" and r >= 4.0:
                    badge = QPointF(spot.x() + r * 0.78, spot.y() - r * 0.78)
                    br = max(3.6, r * 0.44)
                    p.setBrush(QColor(look.GROUND))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawEllipse(badge, br + 1.2, br + 1.2)
                    p.setBrush(tinted(look.RED, alpha))
                    p.drawEllipse(badge, br, br)
                    p.setFont(word_font(max(7, round(br * 1.6)), True, False))
                    p.setPen(tinted("#ffffff", alpha))
                    p.drawText(QRectF(badge.x() - br, badge.y() - br, 2 * br, 2 * br),
                               Qt.AlignmentFlag.AlignCenter, "!")
                # Compact horizontal context fuel bar above live nodes at >= 50% (never red: reserved for needs-you)
                if n.context is not None and n.context >= 0.50 and r >= 4.0:
                    pct = clamp(n.context)
                    bar_w = max(18.0, r * 2.5)
                    bar_h = 3.0
                    gap = 8.5 if n.state != "idle" else 5.5
                    bar_rect = QRectF(spot.x() - bar_w / 2.0, spot.y() - r - gap - bar_h, bar_w, bar_h)
                    p.setPen(QPen(tinted(look.TEXT, 32 * n.shade), 0.7))
                    p.setBrush(QColor(11, 13, 20, int(0.88 * alpha)))
                    p.drawRoundedRect(bar_rect, bar_h / 2.0, bar_h / 2.0)
                    if pct >= 0.85:
                        bar_col, bar_a = "#e879c0", 0.96
                    elif pct >= 0.75:
                        bar_col, bar_a = look.AMBER, 0.92
                    else:
                        bar_col, bar_a = tone(tint, look.TEXT, 0.35), 0.72
                    fill_w = max(bar_h, bar_w * pct)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(tinted(bar_col, bar_a * alpha))
                    p.drawRoundedRect(QRectF(bar_rect.left(), bar_rect.top(), fill_w, bar_h),
                                      bar_h / 2.0, bar_h / 2.0)
            else:
                # Closed / dormant session: hollow dark-obsidian interior + muted outline, slightly smaller
                rc = r * 0.84
                if n.state == "stopped":
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QPen(tinted(look.AMBER, 0.82 * alpha), 1.4, Qt.PenStyle.DashLine))
                    p.drawEllipse(spot, rc + 3.6, rc + 3.6)
                is_lit = n.key in lit or n.key == self.chosen
                if is_lit:
                    p.setBrush(tinted(tone(tint, "#0b0d14", 0.78), 0.95 * alpha))
                    rim = look.TEXT if n.key == self.hovered else tint
                    p.setPen(QPen(tinted(rim, 0.92 * alpha), 1.6))
                else:
                    p.setBrush(QColor(11, 13, 20, int(0.92 * alpha)))
                    rim = tone(tint, look.MUTED, 0.32)
                    p.setPen(QPen(tinted(rim, 0.68 * alpha), 1.5))
                draw_shape(p, n.cli, spot, rc)
                if n.state == "stopped" and r >= 4.0:
                    self.draw_mark(p, n, rc, alpha)
            if n.pinned and r >= 4.0:
                pin_r = r if n.live else r * 0.84
                pin_pt = QPointF(spot.x() - pin_r * 0.76, spot.y() - pin_r * 0.76)
                pr = max(2.2, pin_r * 0.30)
                halo_poly = QPolygonF([
                    QPointF(pin_pt.x(), pin_pt.y() - (pr + 1.3)),
                    QPointF(pin_pt.x() + (pr + 1.3), pin_pt.y()),
                    QPointF(pin_pt.x(), pin_pt.y() + (pr + 1.3)),
                    QPointF(pin_pt.x() - (pr + 1.3), pin_pt.y()),
                ])
                pin_poly = QPolygonF([
                    QPointF(pin_pt.x(), pin_pt.y() - pr),
                    QPointF(pin_pt.x() + pr, pin_pt.y()),
                    QPointF(pin_pt.x(), pin_pt.y() + pr),
                    QPointF(pin_pt.x() - pr, pin_pt.y()),
                ])
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(look.GROUND))
                p.drawPolygon(halo_poly)
                p.setBrush(tinted(look.AMBER, alpha))
                p.drawPolygon(pin_poly)
            if n.account and r >= 4.0:
                acct_r = r if n.live else r * 0.84
                acct_pt = QPointF(spot.x() - acct_r * 0.74, spot.y() + acct_r * 0.74)
                ar = max(2.2, acct_r * 0.28)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(look.GROUND))
                p.drawEllipse(acct_pt, ar + 1.1, ar + 1.1)
                p.setBrush(tinted(self._account_colour(n), alpha * (0.95 if n.live else 0.78)))
                p.drawEllipse(acct_pt, ar, ar)
            if self._is_search_match(n):
                s_ring = (r if n.live else r * 0.84) + 5.2
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(tinted(look.ACCENT, 225 * clamp(alpha / 255.0)), 1.6))
                p.drawEllipse(spot, s_ring, s_ring)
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

    def draw_picks(self, p: QPainter) -> None:
        """A quiet ring round the dot picked; round those picked together, one in the window's colour and a tick."""
        self.world(p)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for n in self.space.alive():
            together = n.session in self.many if n.session else False
            if n.key == self.chosen and not together:
                p.setPen(QPen(tinted("#ffffff", 150), 1.2))
                p.drawEllipse(QPointF(n.x, n.y), n.radius + 7.0, n.radius + 7.0)
            elif together:
                accent = look.accent()
                p.setPen(QPen(QColor(accent), 1.8))
                p.drawEllipse(QPointF(n.x, n.y), n.radius + 7.0, n.radius + 7.0)
                x, y = n.x - (n.radius + 7.0) * 0.71, n.y - (n.radius + 7.0) * 0.71
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(accent))
                p.drawEllipse(QPointF(x, y), 5.0, 5.0)
                signs.draw(p, "✓", x, y, 8.0, look.GROUND)
                p.setBrush(Qt.BrushStyle.NoBrush)
        p.resetTransform()

    def draw_mark(self, p: QPainter, n: Node, r: float, alpha: float) -> None:
        """Why it stopped, in amber at its shoulder, with the table's own sign: a limit, cut off, unanswered, an error."""
        x, y, size = n.x + r * 0.95, n.y - r * 0.95, max(8.0, r * 1.15)
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(look.GROUND))
        p.drawEllipse(QPointF(x, y), size * 0.62, size * 0.62)
        p.setOpacity(p.opacity() * clamp(alpha / 255.0))
        signs.draw(p, n.mark or "◐", x, y, size, look.AMBER)
        p.restore()

    def draw_talk(self, p: QPainter, key: str, words_at: list[QRectF]) -> list[QRectF]:
        """At each of a hovered dot's links: how many messages, and how long ago the last, where on the link it
        covers no word and no dot. Returns where they went."""
        nodes, clock = self.space.nodes, self.clock()
        taken = [spot.adjusted(HALO, HALO, -HALO, -HALO) for spot in words_at]
        for n in self.space.alive():
            spot, reach = self.to_screen(n.x, n.y), (n.radius + 4.0) * self.cam.s
            taken.append(QRectF(spot.x() - reach, spot.y() - reach, 2 * reach, 2 * reach))
        chips: list[QRectF] = []
        p.setFont(ui_px(10, True))
        metrics = QFontMetricsF(p.font())
        for link in sorted(self.space.links.values(), key=lambda link: -link.count):
            a, b = nodes.get(link.a), nodes.get(link.b)
            words = talk_words(link.count, link.at, clock) if key in (link.a, link.b) and link.kind != "kin" else ""
            if not words or a is None or b is None:
                continue
            path = self._link_path(link, a, b)
            wide = metrics.horizontalAdvance(words) + 12.0
            best, least = None, math.inf
            for at in CHIP_SPOTS:
                mid = path.pointAtPercent(at if link.a == key else 1.0 - at)
                spot = self.to_screen(mid.x(), mid.y())
                box = QRectF(spot.x() - wide / 2, spot.y() - 8.0, wide, 16.0)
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

    # --- the questions put to you ------------------------------------------------------------------------

    def place_bubbles(self, words_at: list[QRectF]) -> None:
        """Each question's bubble where it covers no dot, no word and no other bubble: the whole question at one of
        BUBBLE_WAYS, else farther off, else its '?' alone, small and round (so too when the view is far out, or its words cannot be read). One already clear
        stays where it is."""
        before, self.bubbles = self.bubbles, {}
        asking = sorted((n for n in self.space.alive() if n.state == "asks" and n.live), key=lambda n: n.key)
        if not asking:
            return
        s, now = self.cam.s, self.now()
        boxes = [spot.adjusted(HALO, HALO, -HALO, -HALO) for spot in words_at] + list(self.labels.values())
        dots, bars = [], {}
        for n in self.space.alive():
            spot, r = self.to_screen(n.x, n.y), n.radius * self.grow(n, now)
            dots.append((spot, (r + 5.0) * s))
            if n.context is not None and n.context >= 0.5:  # its bar of context over it
                half = max(9.0, r * 1.25) * s
                bars[n.key] = QRectF(spot.x() - half, spot.y() - (r + 12.0) * s, 2 * half, 4.0 * s)
                boxes.append(bars[n.key])
        left, right = self.hud_margins or (0.0, 0.0)
        sky = QRectF(self.rect()).adjusted(4.0, 4.0, -4.0, -4.0)
        if self.canvas_mode and self.width() - left - right > 200:
            sky = QRectF(left + 4.0, 50.0, self.width() - left - right - 8.0, max(60.0, self.height() - 110.0))

        def covered(box: QRectF) -> float:
            """How much of what is there it would sit on; what sticks out of the open sky counts too."""
            out = sum(hit.width() * hit.height() for other in boxes if not (hit := box.intersected(other)).isEmpty())
            for spot, reach in dots:
                x, y = clamp_to(spot.x(), box.left(), box.right()), clamp_to(spot.y(), box.top(), box.bottom())
                out += 100.0 * max(0.0, reach - math.hypot(x - spot.x(), y - spot.y()))
            inside = box.intersected(sky)
            return out + 0.5 * (box.width() * box.height() - max(0.0, inside.width()) * max(0.0, inside.height()))

        metrics = QFontMetricsF(ui_px(11))
        for n in asking:
            spot, reach = self.to_screen(n.x, n.y), (n.radius + 5.0) * s
            said = clip(" ".join(question(n.asks).split()), BUBBLE_MOST) if s >= LABEL_FROM else ""
            was, best, least = before.get(n.key), None, math.inf
            for words in dict.fromkeys((said, "")):
                wide = BUBBLE_TALL if not words else 24.0 + metrics.horizontalAdvance(words) + 7.0
                ways = [(way, lift) for lift in range(len(BUBBLE_LIFTS)) for way in range(len(BUBBLE_WAYS))]
                if was is not None:
                    ways.sort(key=lambda at: at != was.way)
                for way, lift in ways:
                    box = self.bubble_box(spot, reach, wide, BUBBLE_WAYS[way], BUBBLE_LIFTS[lift])
                    near_x, near_y = clamp_to(spot.x(), box.left(), box.right()), clamp_to(spot.y(), box.top(), box.bottom())
                    off = max(1.0, math.hypot(near_x - spot.x(), near_y - spot.y()))
                    tip = QPointF(spot.x() + (near_x - spot.x()) / off * (reach - 1.0),
                                  spot.y() + (near_y - spot.y()) / off * (reach - 1.0))
                    over = covered(box.adjusted(0.0, -BOB - 1.0, 0.0, BOB + 1.0))  # wherever its bob takes it
                    for along in (0.35, 0.6, 0.85):  # its tail crosses no words and no other dot either (its own bar it may)
                        x, y = tip.x() + (near_x - tip.x()) * along, tip.y() + (near_y - tip.y()) * along
                        over += sum(20.0 for other in boxes if other is not bars.get(n.key)
                                    and other.adjusted(-1.0, -1.0, 1.0, 1.0).contains(x, y))
                        over += sum(20.0 for at, clear in dots if at != spot and math.hypot(x - at.x(), y - at.y()) < clear)
                    if over < least - 0.01:
                        best, least = Bubble(n.key, words, box, tip, (way, lift)), over
                    if over < 0.01:
                        break
                if least < 0.01:
                    break
            if best is not None:
                self.bubbles[n.key] = best
                boxes.append(best.box.adjusted(-3.0, -3.0, 3.0, 3.0))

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
        """Whose question is under the pointer."""
        key = next((key for key, bubble in self.bubbles.items() if bubble.box.adjusted(-2, -3, 2, 3).contains(point)), None)
        return self.space.nodes.get(key) if key is not None else None

    def question_of(self, session: str) -> str:
        """What a session asks you ('' when nothing)."""
        return next((n.asks for n in self.space.alive() if n.session == session and n.state == "asks"), "") if session else ""

    def draw_bubbles(self, p: QPainter, now: float) -> None:
        """The questions, over everything: a soft bob each at its own moment (still in calm and no motion)."""
        p.resetTransform()
        lively = self.lively()
        for i, (key, bubble) in enumerate(self.bubbles.items()):
            n = self.space.nodes.get(key)
            if n is None or n.gone is not None:
                continue
            box, tip = bubble.box, bubble.tip
            up = clamp((now - n.asked) / POP_SECONDS) if lively else 1.0
            p.save()
            p.setOpacity(clamp(max(0.35, n.shade) * min(1.0, up * 2.0)))
            if up < 1.0:  # out of the dot, a little past its size and back
                size = 1.0 + 2.2 * (up - 1.0) ** 3 + 1.2 * (up - 1.0) ** 2
                p.translate(tip)
                p.scale(max(0.05, size), max(0.05, size))
                p.translate(-tip)
            if lively:
                box = box.translated(0.0, BOB * math.sin(2 * math.pi * (now / BOB_SECONDS + i * 0.37)))
            shape = speech(box, tip)
            p.setPen(QPen(QColor(look.GROUND), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(QColor(ASK))
            p.drawPath(shape)
            p.fillPath(shape, QColor(ASK))
            p.setFont(ui_px(13, True))
            p.setPen(QColor(ASK_SIGN))
            p.drawText(QRectF(box.left(), box.top(), 20.0 if bubble.words else box.width(), box.height()), Qt.AlignmentFlag.AlignCenter, "?")
            if bubble.words:
                p.setFont(ui_px(11))
                p.setPen(QColor(ASK_INK))
                p.drawText(box.adjusted(19.0, 0.0, 0.0, 0.0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                           bubble.words)
            p.restore()

    def draw_tops(self, p: QPainter, now: float) -> None:
        """What nothing passes over, not even a message on its way: the dots' words, what a drop would do, the foot."""
        p.resetTransform()
        lit = self.neighbours(self.hovered) if self.hovered else set()
        if self.chosen or self.many:
            self.draw_picks(p)
        spots = self.word_spots(now, sorted(self.space.nodes.values(), key=lambda n: (n.key in lit, n.live, n.lead)), lit)
        said = [spot for _, _, spot, _ in spots]
        if self.hovered and self.dragging is None:
            said += self.draw_talk(p, self.hovered, said)
        self.place_bubbles(said)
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
        taken = [(spot.left() - 2, spot.top() - 1, spot.right() + 2, spot.bottom() + 1) for spot in self.labels.values()]
        out = []
        for n in sorted(order, key=lambda n: (self.rank(n, lit), n.key)):
            g = self.grow(n, now)
            on = n.key in lit or self._is_search_match(n)
            live_boost = 1.0 if (n.live or n.key == YOU or on) else 0.72
            seen = n.shade * min(1.0, g * 1.4) * (1.0 if n.lead or n.key == YOU or on else 0.88) * live_boost * (1.0 if on else far)
            if seen < 0.02:
                continue
            r_vis = n.radius * g * (1.0 if (n.live or n.key == YOU) else 0.84)
            under = self.to_screen(n.x, n.y + r_vis)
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
            sub_text = n.activity if (n.live and n.state in SAID_STATES and n.activity) else n.model
            if sub_text or n.account:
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
                if n.account:
                    acct_tag = clip(n.account, 12)
                    tag_col = tone(
                        self._account_colour(n),
                        look.TEXT if (n.live or on) else look.MUTED,
                        0.22 if (n.live or on) else 0.45,
                    )
                    runs_sub.append((f" · {acct_tag}" if runs_sub else acct_tag, WORDS["model"], False, True, tag_col))
                if n.live and n.context is not None and n.context >= 0.75:
                    pct_col = "#e879c0" if n.context >= 0.85 else look.AMBER
                    runs_sub.append((f" · {round(n.context * 100)}%", WORDS["model"], True, True, pct_col))
                sub_runs = tuple(runs_sub)
                parts.append((sub_runs, self.spot_of(sub_runs, QPointF(under.x(), name_spot.bottom() - 2 * HALO + 1))[1]))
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

    def draw_words(self, p: QPainter, spots: list[tuple[Node, tuple, QRectF, float]]) -> None:
        """Each dot's words (word_spots), from the sprites, the halo round them."""
        for _, runs, spot, seen in spots:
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
        has_flights = bool(self.flights or self.user_shots or self.smoke)
        if self.full:  # reshaping: all of it, each frame
            self.draw_under(p, now)
            self.draw_auras(p, now)
            self.draw_over(p, now)
            if has_flights:
                self.draw_flights(p, now)
            self.draw_tops(p, now)
            self.draw_bubbles(p, now)
            return
        if self.cache is None:  # still (messages may fly over it): the picture once, then only where asked
            self.cache = tuple(self.layer(draw, now) for draw in (self.draw_under, self.draw_over, self.draw_tops))
        area = QRectF(event.rect())
        ratio = self.devicePixelRatioF()
        source = QRectF(area.x() * ratio, area.y() * ratio, area.width() * ratio, area.height() * ratio)
        p.drawPixmap(area, self.cache[0], source)
        wx0, wy0 = self.to_world(area.topLeft())
        wx1, wy1 = self.to_world(area.bottomRight())
        clip_world = QRectF(QPointF(wx0, wy0), QPointF(wx1, wy1)).normalized()
        self.draw_auras(p, now, clip_world)
        p.resetTransform()
        p.drawPixmap(area, self.cache[1], source)
        if has_flights:
            self.draw_flights(p, now)
            p.resetTransform()
            p.setOpacity(1.0)
        p.drawPixmap(area, self.cache[2], source)
        self.draw_bubbles(p, now)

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
        self.pressed = point
        key = self.node_at(point)
        if event.button() == Qt.MouseButton.LeftButton and event.modifiers() & PICK_MORE:
            named = self.team_at(point) if key is None else None
            if named is not None or (key is not None and key != YOU):
                self.adding = key or f"team:{named}"
                return
        if event.button() == Qt.MouseButton.LeftButton and (asker := self.bubble_at(point)) is not None:
            self.answering = asker.key
            return
        self.before_hand = (self.homes_now(), dict(self.pinned_positions))
        team = self.team_at(point) if key is None and event.button() == Qt.MouseButton.LeftButton else None
        if team is not None and f"team:{team}" in self.space.bodies:  # a team's name: the whole team is dragged by it
            self.carry_from(f"team:{team}", point)
            self._emit_hover(None)
        elif key is not None and key != YOU and event.button() == Qt.MouseButton.LeftButton:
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
                if n.lead and not n.pinned:  # a lead takes its team with it
                    self.carry_from(self.space.body_of.get(key, ""), point)
        else:
            self.panning = point
            self._emit_hover(None)
        self.wake(physics=False)

    def carry_from(self, body: str, point: QPointF) -> None:
        """A body taken hold of at a point: it goes with the pointer once that has moved."""
        at = self.space.bodies.get(body)
        if at is not None:
            wx, wy = self.to_world(point)
            self.fitting = False
            self.carrying = (body, at.x - wx, at.y - wy)

    def carry_to(self, point: QPointF) -> None:
        """The body held brought along, unless the pointer has hardly moved (a click)."""
        if self.carrying is None or (self.pressed is not None and self.space.target == 0
                                     and math.hypot(point.x() - self.pressed.x(), point.y() - self.pressed.y()) < 4):
            return
        body, dx, dy = self.carrying
        wx, wy = self.to_world(point)
        self.space.carry(body, wx + dx, wy + dy)
        self.space.target = WAKE
        self.space.wake()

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
        if best is None:  # on a team's ground, near nobody: its nearest member stands for it
            wx, wy = self.to_world(point)
            for body in self.space.bodies.values():
                if body.team and math.hypot(wx - body.x, wy - body.y) <= body.r:
                    mates = [n for n in self.space.alive() if n.team == body.team]
                    return min(mates, key=lambda n: math.hypot(n.x - wx, n.y - wy)).key if mates else None
        return best

    def mouseMoveEvent(self, event) -> None:
        self._left_while_pill = False
        point = event.position()
        if self.adding is not None or self.answering is not None:
            return
        if self.carrying is not None:
            self.carry_to(point)
            if self.dragging is None:
                self.wake(physics=False)
                return
        if self.dragging is not None:
            n = self.space.nodes.get(self.dragging)
            if n is not None:
                wx, wy = self.to_world(point)
                n.fx, n.fy = wx, wy
                if self.space.ghost_key == self.dragging:
                    n.x, n.y, n.vx, n.vy = wx, wy, 0.0, 0.0
                    self.drop_target = self._find_drop_target(self.dragging, point)
                    self.cache = None
                    self.update()
                else:
                    target = self._find_drop_target(self.dragging, point)
                    if target != self.drop_target:
                        self.drop_target = target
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
        asker = self.bubble_at(point)
        key = asker.key if asker is not None else self.node_at(point)
        if key != self.hovered:
            self.hovered = key
            self._emit_hover(key)
            self.redraw()
        team = self.team_at(point)
        tied = self.link_at(point) if key is None and team is None else None
        self.setCursor(Qt.CursorShape.PointingHandCursor if (key and key != YOU) or team or tied
                       else Qt.CursorShape.ArrowCursor)
        tip = f"{question(asker.asks) or 'It asks you something'}\nClick: go to its tab and answer" if asker else LINK_TIP if tied else ""
        if self.toolTip() != tip:
            self.setToolTip(tip)

    def mouseReleaseEvent(self, event) -> None:
        point = event.position()
        if self.adding is not None:
            adding, self.adding, self.pressed = self.adding, None, None
            self.pick_more(adding)
            return
        if self.answering is not None:
            asker, self.answering, self.pressed = self.bubble_at(point), None, None
            if asker is not None and asker.session:
                self.chosen = asker.key
                self.redraw()
                self.answer_asked.emit(asker.team, asker.session)
            return
        click = self.pressed is not None and math.hypot(point.x() - self.pressed.x(), point.y() - self.pressed.y()) < 4
        merged: tuple[str, str, str, QPoint] | None = None
        pins_updated = False
        if self.dragging is not None:
            was_ghost = self.space.ghost_key == self.dragging
            self.space.ghost_key = None
            n = self.space.nodes.get(self.dragging)
            if n is not None:
                n.fx = n.fy = None
                if click:
                    self.clicked(n)
                elif self.drop_target and not n.team and n.session:
                    tgt = self.space.nodes.get(self.drop_target)
                    if tgt is not None:
                        merged = (n.session, tgt.team, tgt.session, self.mapToGlobal(point.toPoint()))
                elif n.pinned and n.session:
                    n.vx = n.vy = 0.0
                    self.pinned_positions[n.session] = (round(n.x, 1), round(n.y, 1))
                    pins_updated = True
                    self.arrange()
                elif was_ghost:  # let go on open ground: it lives here now, its project's others with it
                    body = self.space.bodies.get(self.space.body_of.get(n.key, ""))
                    if body is not None:
                        dx, dy = body.offsets[n.key]
                        self.space.carry(body.key, n.x - dx, n.y - dy)
                        self.space.arrange()
                    self.space.wake()
            self.dragging = None
            self.drop_target = None
            self.space.target = 0.0
            if not self.lively():
                self.settle()
            self.cache = None
        elif click and event.button() == Qt.MouseButton.LeftButton:
            self.carrying, self.space.target = None, 0.0
            team = self.team_at(point)
            if team is not None:
                self.focus(team)
                self.team_picked.emit(team)
            elif self.node_at(point) is None:
                if self.focused is not None or self.spotlight is not None:  # the ground: back to them all
                    self.spotlight = None
                    self.focus(None)
                self.chosen = None
                self.pick_together([])
                self.background_clicked.emit()
        if self.carrying is not None:  # a team put down: it lives here now
            self.carrying, self.space.target = None, 0.0
            if not click:
                self.space.arrange()
                self.space.wake()
                if not self.lively():
                    self.settle()
            self.cache = None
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
        if n.session:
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
            self.cache = None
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

    def tell_moved(self) -> None:
        """What a drag moved, as it was before: Ctrl+Z puts it back."""
        homes, pins = self.before_hand
        changed = {key: home for key, home in homes.items() if (now := self.space.homes.get(key)) is not None
                   and math.hypot(now.x - home.x, now.y - home.y) > 0.5}
        pinned = {sid: at for sid, at in pins.items() if self.pinned_positions.get(sid) != at}
        if changed or pinned:
            self.moved_by_hand.emit("the move", changed, pinned)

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
            if at is not None:
                n.x, n.y = at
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
        self.tell_zoom()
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
        self.tell_zoom()
        self.viewport_changed.emit()

    def fit(self) -> None:
        """Every team in view again (a double click on the ground): any focus or spotlight let go."""
        self.focused = None
        self.spotlight = None
        self.fitting = True
        if self.space.alive():
            self.aim_fit()
        self.redraw()
        self.viewport_changed.emit()


# --- the dashboard's teams, told to the space ------------------------------------------------------------


def mark_of(label: str, tone: str) -> str:
    """The table's sign for why a session stopped; '' for one that did not."""
    return label[:1] if tone.startswith("to-continue") and label[:1] in "◐▲○×" else ""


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


def needs_words(label: str) -> str:
    """What one that needs you needs, as the table's column says it ('needs your OK')."""
    return label.lstrip("●▲◐✓‖○×!? ").strip()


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
            raw_act = str(getattr(session, "last_action", "") or "").strip()
            act = clip(raw_act, 28) if raw_act else ""
        else:
            act = ""
        ctx = getattr(view, "context", None) if view.open else None
        acct, acct_col, profiles = _account_info(session, profiles)
        member = Member("", label, False, st, view.cli, sub, sub_col, view.id, view.project or "",
                        live=view.open, context=ctx, activity=act, account=acct, account_color=acct_col,
                        mark=mark_of(view.label, view.tone), asks=asks)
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
                raw_act = str(getattr(sess, "last_action", "") or "").strip()
                act = clip(raw_act, 28) if raw_act else ""
            else:
                act = ""
            ctx = getattr(m, "context", None) if live else None
            acct, acct_col, profiles = _account_info(sess, profiles)
            members.append(Member(view.name, m.name, m.lead and not view.peers, node_state, m.cli, words,
                                  sub_col, m.session or "", getattr(view, "project", "") or "", live=live,
                                  context=ctx, activity=act, account=acct, account_color=acct_col,
                                  mark=mark_of(m.label, m.tone),
                                  asks=m.asks if node_state == "asks" else ""))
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

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.setObjectName("teamsspace")
        self.space = GraphSpace()
        self.cards = TeamsPanel(accent)
        self.teams, self.none = self.cards.teams, self.cards.none
        self.narrow = NARROW
        self.include_recent = False
        self.messages = Messages()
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
        self.space.set_members(members, self.talks.wires(snap, members, links), len(snap.view.teams), rosters_of(snap))
        self.space.set_mail(waiting_mail(snap, members))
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

    def set_search_matches(self, matched: set[str] | None) -> None:
        self.space.set_search_matches(matched)
