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
    QCursor,
    QFont,
    QFontMetricsF,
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
    ease,
    ease_out,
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
_ACCOUNT_FALLBACKS = ("#8b5cf6", "#f97316", "#06b6d4", "#10b981", "#ec4899", "#eab308")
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
PAD = 4.0  # between two boxes in the compact classic Teams dock
CANVAS_PAD = 9.0  # between two boxes in Canvas Space (breathing room for bioluminescent auras & context bars)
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
RANKS = {"needs": 1, "lead": 2, "working": 3, "aside": 3}  # 0: lit; the rest 4
LABEL_FROM = 0.6  # a team's name says only who needs you ('1 !') when the view is farther out than this
HALO = 1.5  # the ground round each word: a link passing under it stays under it
FOOT = 20.0
FIT_PAD = 10.0  # world units round the boxes when the view fits them
FIT_MOST = 1.0  # a fit never zooms in past this: one small team's words stay at their size (the wheel can)
FOCUS_MOST = 1.6  # a focused team is eased onto, in to this at most
DIMMED = 0.22  # what is left of the dots a focus leaves out (hover still lights any)
TEAM_PX = 12  # a team's name, the same size at any zoom
TEAM_ABOVE = 36.0  # pixels from its highest dot's top to its name's (clears aura + context bar)
NARROW = QSize(160, 150)  # under this the Teams cards stand in for the space
CLIS = {cli: clis.short(cli) for cli in ("claude", "agy", "codex")}  # the foot's key to the shapes
STATES = {"needs": "needs", "working": "working", "aside": "aside", "stopped": "stopped", "resting": "idle"}  # teamgraph.standing's
TEAM_WORDS = (("needs", "needs you"), ("working", "working"), ("aside", "bg"), ("stopped", "stopped"))  # two at most, in this order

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
    account: str = ""  # configured multi-account profile name (e.g. "Work"), "" for default single-dir
    account_color: str = ""  # profile hex accent color when configured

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
    pinned: bool = False  # user-pinned position in Canvas Space: physics leaves it locked in place
    account: str = ""  # configured multi-account profile name (e.g. "Work"), "" for single-dir
    account_color: str = ""  # configured profile hex accent color

    @property
    def radius(self) -> float:
        return (RADIUS[YOU] if self.key == YOU else RADIUS["lead" if self.lead else "member"]) * self.scale

    def measure(self) -> None:
        """Its box at zoom 1: its dot, its name and its model/activity line under it."""
        if self.key == YOU:
            self.half, self.below = 16.0, 2 * self.radius + 18
            return
        sub = self.activity if (self.live and self.state in ("working", "aside") and self.activity) else self.model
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


@dataclass
class Link:
    a: str
    b: str
    kind: str  # lead, bus, kin (a team nobody leads: drawn not), you
    born: float
    count: int = 0
    lit_at: float = -math.inf  # a message landed: the link glows in its colour, then fades
    lit: str = look.TEXT


def _draw_tapered_trail(p: QPainter, pts: list[tuple[float, float]], max_w: float, colour: str, alpha: float) -> None:
    """Variable-width tapered polygon trail (0 at tail, swelling toward head)."""
    n = len(pts)
    if n < 2 or alpha <= 1:
        return
    left_pts: list[QPointF] = []
    right_pts: list[QPointF] = []
    for i, (px, py) in enumerate(pts):
        f = i / (n - 1)
        if i == 0:
            dx, dy = pts[1][0] - px, pts[1][1] - py
        elif i == n - 1:
            dx, dy = px - pts[i - 1][0], py - pts[i - 1][1]
        else:
            dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        d = max(1e-4, math.hypot(dx, dy))
        nx, ny = -dy / d, dx / d
        hw = max_w * (f ** 1.55)
        left_pts.append(QPointF(px + nx * hw, py + ny * hw))
        right_pts.append(QPointF(px - nx * hw, py - ny * hw))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(tinted(colour, alpha))
    p.drawPolygon(QPolygonF(left_pts + list(reversed(right_pts))))


_GLOW_SIZE = 64
_GLOW_RECT = QRectF(0, 0, _GLOW_SIZE, _GLOW_SIZE)


@functools.lru_cache(maxsize=256)
def _glow_sprite(colour: str, inner_tenths: int = 3) -> QPixmap:
    """Pre-rendered soft radial glow disc (avoids per-frame CPU QRadialGradient rasterization)."""
    pm = QPixmap(_GLOW_SIZE, _GLOW_SIZE)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = _GLOW_SIZE / 2.0
    g = QRadialGradient(QPointF(c, c), c)
    inner = max(0.0, min(0.85, inner_tenths / 10.0))
    g.setColorAt(0.0, tinted(colour, 255))
    if inner > 0.02:
        g.setColorAt(inner, tinted(colour, 255))
    g.setColorAt(1.0, tinted(colour, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawEllipse(QPointF(c, c), c, c)
    p.end()
    return pm


def _draw_glow(p: QPainter, spot: QPointF, inner: float, outer: float, colour: str, alpha: float) -> None:
    if alpha <= 1.0 or outer <= 0.2:
        return
    ratio = max(0, min(8, round((inner / max(0.01, outer)) * 10)))
    spr = _glow_sprite(colour, ratio)
    prev = p.opacity()
    p.setOpacity(prev * clamp(alpha / 255.0))
    p.drawPixmap(QRectF(spot.x() - outer, spot.y() - outer, 2.0 * outer, 2.0 * outer), spr, _GLOW_RECT)
    p.setOpacity(prev)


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


@functools.lru_cache(maxsize=64)
def _nebula_sprite(colour_hex: str, size: int = 64) -> QPixmap:
    """Feathered multi-lobe vapor cloud sprite for silky M3-B nebula mist (zero hard circle edges)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = size / 2.0
    p.setPen(Qt.PenStyle.NoPen)
    for lx, ly, lr, peak in (
        (c, c, c * 0.96, 118),
        (c - size * 0.14, c - size * 0.08, c * 0.66, 84),
        (c + size * 0.14, c + size * 0.09, c * 0.58, 76),
    ):
        g = QRadialGradient(QPointF(lx, ly), lr)
        g.setColorAt(0.0, tinted(colour_hex, peak))
        g.setColorAt(0.42, tinted(colour_hex, peak * 0.48))
        g.setColorAt(0.76, tinted(colour_hex, peak * 0.12))
        g.setColorAt(1.0, tinted(colour_hex, 0))
        p.setBrush(g)
        p.drawEllipse(QPointF(lx, ly), lr, lr)
    p.end()
    return pm


def _draw_tapered_ribbon(p: QPainter, pts: list[tuple[float, float, float, float]],
                         max_hw: float, colour: str, alpha: float) -> None:
    """Variable-width tapered ribbon polygon along (px, py, tx, ty) samples."""
    n = len(pts)
    if n < 2 or alpha <= 1:
        return
    left_pts: list[QPointF] = []
    right_pts: list[QPointF] = []
    for i, (px, py, tx, ty) in enumerate(pts):
        f = i / (n - 1)
        hw = max_hw * (f ** 1.35) * (1.0 - 0.16 * (f ** 6))
        nx, ny = -ty, tx
        left_pts.append(QPointF(px + nx * hw, py + ny * hw))
        right_pts.append(QPointF(px - nx * hw, py - ny * hw))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(tinted(colour, alpha))
    p.drawPolygon(QPolygonF(left_pts + list(reversed(right_pts))))


def _draw_star(p: QPainter, spot: QPointF, arm: float, colour: str, alpha: float, rot: float = 0.0) -> None:
    if alpha <= 2 or arm <= 0.4:
        return
    p.save()
    p.translate(spot)
    p.rotate(rot)
    p.setPen(Qt.PenStyle.NoPen)
    thin = arm * 0.22
    poly = QPolygonF([
        QPointF(0, -arm), QPointF(thin, -thin), QPointF(arm, 0), QPointF(thin, thin),
        QPointF(0, arm), QPointF(-thin, thin), QPointF(-arm, 0), QPointF(-thin, -thin),
    ])
    p.setBrush(tinted(colour, alpha))
    p.drawPolygon(poly)
    p.restore()


@dataclass
class StreamMote:
    """One sleek tapered micro-comet in a team-to-team T8-B particle river."""

    delay: float
    dur: float
    lane: float
    lane2: float
    colour: str
    size: float
    wobble_amp: float
    wobble_freq: float
    wobble_phase: float
    trail: list[tuple[float, float]] = field(default_factory=list)


@dataclass
class StarMote:
    """One 3D-depth orbiting tapered stardust comet in a user-sent M3-B stream."""

    delay: float
    dur: float
    orbit_r: float
    orbit_freq: float
    orbit_phase: float
    colour: str
    size: float
    twinkle_freq: float
    twinkle_phase: float
    star_head: bool = False
    depth: float = 0.0  # -1 (back) .. +1 (front) for true 3D depth sorting
    trail: list[tuple[float, float]] = field(default_factory=list)


@dataclass
class Flight:
    a: str
    b: str
    colour: str
    start: float
    seconds: float
    motes: list[StreamMote] = field(default_factory=list)

    @property
    def lands(self) -> float:
        return self.start + self.seconds


@dataclass
class UserShot:
    """User-sent M3-B animation: luminous N5 lead orb + 24 orbiting 3D-depth stardust comets + nebula mist."""

    a: str
    b: str
    colour: str
    start: float
    seconds: float
    arc: float  # primary S-curve perpendicular offset in world units
    wave_freq: float
    wave_phase: float
    arc2: float = 0.0  # secondary S-curve offset
    ox: float = 0.0  # fallback launch origin if node `a` is absent
    oy: float = 0.0
    last_emit: float = -math.inf
    landed: bool = False
    motes: list[StarMote] = field(default_factory=list)

    @property
    def lands(self) -> float:
        return self.start + self.seconds


@dataclass
class SmokePuff:
    """Silky curling nebula mist cloud or twinkling impact star emitted by an M3-B UserShot."""

    x: float
    y: float
    vx: float
    vy: float
    r: float
    grow: float
    born: float
    life: float
    colour: str
    ember: bool = False
    wisp_dx: float = 0.0
    wisp_dy: float = 0.0
    cool_colour: str = "#a69ed8"
    angle: float = 0.0
    spin: float = 0.0
    turb: float = 0.0


@dataclass
class SpaceRing:
    """Time-bounded expanding or contracting luminous halo ring in world coordinates."""

    x: float
    y: float
    r0: float
    r1: float
    born: float
    life: float
    colour: str
    width: float = 1.6
    alpha: float = 210.0
    glow_alpha: float = 0.0
    dashed: bool = False
    key: str = ""  # if non-empty, tracks the live node's (x, y) while layout settles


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
    canvas_mode: bool = False  # True in full-bleed Canvas Space (extra aura/context-bar clearance)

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
        team_sizes: dict[str, int] = {}
        for n in nodes:
            if n.team:
                team_sizes[n.team] = team_sizes.get(n.team, 0) + 1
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
                mult = 1.6 if (a.key == YOU or b.key == YOU) else 1.0
                if a.team and a.team == b.team and team_sizes.get(a.team, 0) > 4:
                    mult *= min(2.4, 1.0 + (team_sizes[a.team] - 4) * 0.20)
                f = charge * alpha / d2 * mult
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
            if link.kind in ("lead", "bus", "kin") and a.team and a.team == b.team:
                extra = max(0, team_sizes.get(a.team, 0) - 4)
                if extra:
                    rest *= min(2.3, 1.0 + extra * 0.18)
                    if link.kind == "bus":
                        strength /= 1.0 + extra * 0.24
            dx, dy = b.x + b.vx - a.x - a.vx, b.y + b.vy - a.y - a.vy
            length = math.hypot(dx, dy) or 1.0
            pull = (length - rest) / length * alpha * strength
            dx, dy = dx * pull, dy * pull
            bias = degree[link.a] / (degree[link.a] + degree[link.b])
            b.vx -= dx * bias
            b.vy -= dy * bias
            a.vx += dx * (1 - bias)
            a.vy += dy * (1 - bias)
        pad = CANVAS_PAD if self.canvas_mode else PAD
        top_pad = 8.0 if self.canvas_mode else 0.0
        for i, a in enumerate(nodes):  # two boxes overlapping: apart along the way they overlap least
            if a.key == ghost:
                continue
            for b in nodes[i + 1:]:
                if b.key == ghost:
                    continue
                dx = b.x + b.vx - a.x - a.vx
                over_x = a.half + b.half + pad - abs(dx)
                if over_x <= 0:
                    continue
                top_a, top_b = a.y + a.vy - a.radius - top_pad, b.y + b.vy - b.radius - top_pad
                dy = (top_b + (b.below + top_pad) / 2) - (top_a + (a.below + top_pad) / 2)
                over_y = (a.below + b.below + 2.0 * top_pad) / 2 + pad - abs(dy)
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
            elif n.pinned or n.key == YOU:
                n.vx = n.vy = 0.0
            else:
                n.vx *= VELOCITY_KEEP
                n.vy *= VELOCITY_KEEP
                n.x += n.vx
                n.y += n.vy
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
    team_menu_asked = Signal(str, QPoint)  # a right-click on a team's header (or unstarted member): team, where
    background_clicked = Signal()  # a left-click on blank canvas space (dismiss contextual preview)
    background_menu = Signal(QPoint)  # a right-click on blank canvas space (canvas actions)
    zoom_changed = Signal(int)  # zoom percentage for floating ZoomHud
    node_hovered = Signal(str, str, QPointF, bool, float, bool, bool)  # team, sid, pos, live, ctx, can_unlink, can_intro
    drop_merge = Signal(str, str, str, QPoint)  # source_sid, target_team, target_sid, global_pos
    pins_changed = Signal(object)  # dict[str, tuple[float, float]] of pinned session positions
    viewport_changed = Signal()  # camera or node layout updated (for smart auto MinimapHud)

    def __init__(self, now: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self.now = now
        self.mode = motion()
        self.space = Space()
        self.cam, self.aim = Camera(), Camera()
        self.canvas_mode = False  # True in Option B full-bleed Canvas Space (spatial dot grid, no legacy foot)
        self.hud_margins: tuple[float, float] = (0.0, 0.0)  # (left_px, right_px) occluded by side HUDs in Canvas Mode
        self.fitting = True  # the view follows the teams until you zoom, pan or drag
        self.flights: list[Flight] = []
        self.user_shots: list[UserShot] = []  # user-sent smoke-wave projectile shots
        self.smoke: list[SmokePuff] = []  # billowing smoke waves & embers behind UserShots
        self.ripples: list[tuple[str, float, str]] = []  # receiver, when, colour
        self.space_rings: list[SpaceRing] = []  # lifecycle halo rings (spawn, leave, needs ping, team join)
        self._last_user_shot: dict[str, float] = {}  # target key -> last shoot_to_session timestamp (dedup poll)
        self._last_flight_rects: list[QRect] = []  # previous frame's dirty rects to avoid particle smears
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
        activity_pulses: list[tuple[str, str]] = []
        restyled = False
        hover_refresh = False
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
                if animate and created.live:
                    if mig is not None and m.team:
                        self._spawn_team_join_fx(created, now)
                    elif mig is None:
                        self._spawn_arrival_fx(created, now)
                continue
            prev_activity = node.activity
            prev_state = node.state
            prev_live = node.live
            prev_ctx = node.context
            prev_session = node.session
            if (node.state, node.cli, node.model, node.colour, node.lead, node.session, node.project, node.live,
                    node.context, node.activity, node.account, node.account_color) != (
                    m.state, m.cli, m.model, m.colour, m.lead, m.session, m.project, m.live, m.context, m.activity,
                    m.account, m.account_color):
                if node.lead != m.lead:
                    touched.add(m.team)
                (node.state, node.cli, node.model, node.colour, node.lead, node.session, node.project, node.live,
                 node.context, node.activity, node.account, node.account_color) = (
                    m.state, m.cli, m.model, m.colour, m.lead, m.session, m.project, m.live, m.context, m.activity,
                    m.account, m.account_color)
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
                    elif m.live and prev_state != "needs" and m.state == "needs":
                        self._spawn_needs_ping(node, now)
                    elif m.live and prev_state not in ("working", "aside") and m.state in ("working", "aside"):
                        self._spawn_active_pulse(node, m.state, now)
                if (m.team and m.live and m.activity and m.activity != prev_activity
                        and m.activity.startswith("Msg → ")):
                    peer = m.activity[len("Msg → "):].strip()
                    if peer == "all":
                        for other in wanted.values():
                            if other.team == m.team and other.key != key:
                                activity_pulses.append((key, other.key))
                    elif peer:
                        activity_pulses.append((key, f"{m.team}/{peer}"))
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
            self.relink(team, now, animate=animate)
        born = self.wires(links or {}, now, animate=animate)
        if self._sync_related(now, animate=animate):
            born = True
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
        elif touched or born:
            if wanted:
                self.shown_once = True
            self.changed()
        elif restyled:
            self.redraw()
        if hover_refresh:
            if self.hovered is not None:
                cur = self.space.nodes.get(self.hovered)
                if cur is None or cur.gone is not None:
                    self.hovered = None
            self._emit_hover(self.hovered)
        for src_k, dst_k in activity_pulses:
            if dst_k in nodes and nodes[dst_k].gone is None:
                self.send(src_k, dst_k)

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
        else:  # by its team's (a lone session: by itself)
            home = next((n for n in nodes.values() if m.team and n.team == m.team and n.gone is None), None)
            if home is not None:
                at = (home.x + self.rng.uniform(-14, 14), home.y + self.rng.uniform(-14, 14))
            else:  # a new team: past the others, on a turn of its own
                reach = max((math.hypot(n.x, n.y) for n in nodes.values()), default=0.0) + 90
                angle = self.rng.uniform(0, 2 * math.pi)
                at = (reach * math.cos(angle), reach * math.sin(angle))
        born = -math.inf if (from_pos is not None or not self.lively()) else now
        node = Node(m.key, m.team, m.name, m.lead, at[0], at[1], born, m.state,
                    m.cli, m.model, m.colour, m.session, scale=self.space.tuning.size, project=m.project, live=m.live,
                    context=m.context, activity=m.activity, pinned=pinned_at is not None,
                    account=m.account, account_color=m.account_color)
        node.measure()
        nodes[m.key] = node
        self.tint(m.team)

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
        if self._sync_related(self.now(), animate=self.lively() and self.shown_once):
            self.changed()
        else:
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
            if k not in self.space.links:
                born_link = Link(k[0], k[1], "rel", now if self.lively() else -math.inf)
                if animate:
                    born_link.lit_at = now
                    born_link.lit = "#c8d0de"
                self.space.links[k] = born_link
                changed = True
        return changed

    def wires(self, links: dict[tuple[str, str], tuple[str, int]], now: float, *, animate: bool = False) -> bool:
        """The bus wires and those to you, with their counts; True when one is new."""
        born = False
        for (a, b), (kind, count) in links.items():
            k = pair(a, b)
            ends = [self.space.nodes.get(a), self.space.nodes.get(b)]
            if any(n is None or n.gone is not None for n in ends):
                continue
            link = self.space.links.get(k)
            if link is None:
                born_link = Link(k[0], k[1], kind, now if self.lively() else -math.inf, count)
                if animate and kind in ("bus", "you"):
                    src = ends[0] if ends[0] is not None and ends[0].key != YOU else ends[1]
                    born_link.lit_at = now
                    born_link.lit = self.colour_of(src) if src is not None else look.accent()
                self.space.links[k] = born_link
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
        """A message from a to b: agent-to-agent messages send a crisp packet pulse along their link;
        messages from YOU launch a curved smoke-wave projectile shot."""
        nodes, now = self.space.nodes, self.now()
        if a == b or b not in nodes or nodes[b].gone is not None:
            return
        if self.mode == "off":
            return
        if a == YOU:
            if now - self._last_user_shot.get(b, -math.inf) < 3.0:
                return
            self._launch_user_shot(nodes[b], look.accent(), now)
            return
        if a not in nodes or nodes[a].gone is not None:
            return
        k = pair(a, b)
        new_link = k not in self.space.links
        if new_link:
            kind = "you" if YOU in k else "lead" if nodes[a].lead or nodes[b].lead else "bus"
            self.space.links[k] = Link(k[0], k[1], kind, now if self.lively() else -math.inf)
            self.space.wake(0.15)
        link = self.space.links[k]
        colour = self.colour_of(nodes[a])
        if not self.lively():  # calm: the link lit a moment instead
            link.lit_at, link.lit = now, colour
            self.unlit.start(int(LIT_SECONDS * 1000) + 30)
            self.redraw()
            return
        length = math.hypot(nodes[a].x - nodes[b].x, nodes[a].y - nodes[b].y) * self.cam.s
        seconds = max(0.75, min(1.35, 0.56 + length / 760.0))
        motes: list[StreamMote] = []
        for i in range(16):
            delay = min(seconds * 0.34, (i ** 1.15) * 0.016 + self.rng.uniform(0.0, 0.012))
            dur = max(0.38, (seconds - delay) * self.rng.uniform(0.84, 1.0))
            lane = self.rng.uniform(-10.5, 10.5)
            motes.append(StreamMote(
                delay=delay, dur=dur, lane=lane, lane2=lane * 0.35,
                colour=mixed(colour, "#ffffff", 0.58 if i < 5 else self.rng.uniform(0.15, 0.50)).name(),
                size=self.rng.uniform(1.35, 2.35) if i < 6 else self.rng.uniform(0.95, 1.65),
                wobble_amp=self.rng.uniform(0.9, 2.2), wobble_freq=self.rng.uniform(9.0, 13.0),
                wobble_phase=self.rng.uniform(0.0, 2.0 * math.pi),
            ))
        self.flights.append(Flight(a, b, colour, now, seconds, motes))
        if new_link:
            self.cache = None
        self.wake(physics=False)

    def shoot_to_session(self, session_id: str, colour: str = "") -> bool:
        """Fire a distinctive user-sent M3-B luminous core + orbiting stardust stream from YOU to session_id."""
        if not session_id or self.mode == "off":
            return False
        target = next((n for n in self.space.alive() if n.session == session_id), None)
        if target is None:
            return False
        now = self.now()
        self._last_user_shot[target.key] = now
        self._launch_user_shot(target, colour or look.accent(), now)
        return True

    def _launch_user_shot(self, target: Node, colour: str, now: float) -> None:
        nodes = self.space.nodes
        you = nodes.get(YOU)
        new_link = False
        if you is not None and you.gone is None:
            ox, oy = you.x, you.y
            k = pair(YOU, target.key)
            if k not in self.space.links:
                self.space.links[k] = Link(k[0], k[1], "you", now if self.lively() else -math.inf)
                self.space.wake(0.12)
                new_link = True
            link = self.space.links[k]
        else:
            ox, oy = self.to_world(QPointF(self.width() / 2.0, max(24.0, self.view_height() - 28.0)))
            link = None
        if not self.lively():  # calm: light the link quietly without particles
            if link is not None:
                link.lit_at, link.lit = now, colour
                self.unlit.start(int(LIT_SECONDS * 1000) + 30)
            self.redraw()
            return
        dx, dy = target.x - ox, target.y - oy
        dist_w = math.hypot(dx, dy)
        dist_px = dist_w * self.cam.s
        seconds = max(0.78, min(1.22, 0.64 + dist_px / 600.0))
        sgn = self.rng.choice((-1.0, 1.0))
        arc1 = sgn * max(24.0, min(74.0, dist_w * 0.30)) * self.rng.uniform(0.85, 1.18)
        arc2 = -sgn * max(14.0, min(46.0, dist_w * 0.19)) * self.rng.uniform(0.82, 1.15)
        palette = ("#f4b962", "#ffe6b0", colour, "#ffffff", "#c084fc", "#f08ab8")
        motes: list[StarMote] = []
        for i in range(24):
            delay = min(seconds * 0.34, 0.02 + (i ** 1.12) * 0.010 + self.rng.uniform(0.0, 0.012))
            dur = max(0.42, (seconds - delay) * self.rng.uniform(0.82, 1.0))
            motes.append(StarMote(
                delay=delay, dur=dur,
                orbit_r=self.rng.uniform(4.5, 16.0),
                orbit_freq=self.rng.uniform(9.5, 15.0),
                orbit_phase=self.rng.uniform(0.0, 2.0 * math.pi),
                colour=palette[i % len(palette)],
                size=self.rng.uniform(0.95, 2.0),
                twinkle_freq=self.rng.uniform(12.0, 20.0),
                twinkle_phase=self.rng.uniform(0.0, 2.0 * math.pi),
                star_head=(i % 4 == 0),
            ))
        shot = UserShot(
            YOU, target.key, colour, now, seconds, arc1,
            wave_freq=self.rng.uniform(10.0, 15.0),
            wave_phase=self.rng.uniform(0.0, 2.0 * math.pi),
            arc2=arc2, ox=ox, oy=oy, last_emit=now, motes=motes,
        )
        self.user_shots.append(shot)
        self._spawn_muzzle_puffs(shot, ox, oy, target.x, target.y, now)
        if new_link:
            self.cache = None
        self.wake(physics=False)

    def _shot_ends(self, shot: UserShot) -> tuple[float, float, float, float] | None:
        tgt = self.space.nodes.get(shot.b)
        if tgt is None:
            return None
        src = self.space.nodes.get(shot.a)
        if src is not None and src.gone is None:
            return src.x, src.y, tgt.x, tgt.y
        return shot.ox, shot.oy, tgt.x, tgt.y

    @staticmethod
    def _shot_curve(shot: UserShot, ax: float, ay: float, bx: float, by: float,
                    u: float) -> tuple[float, float, float, float]:
        """Position (px, py) and unit tangent (tx, ty) along the graceful cubic S-curve spine."""
        dx, dy = bx - ax, by - ay
        dist = max(1e-4, math.hypot(dx, dy))
        nx, ny = -dy / dist, dx / dist
        c1x, c1y = ax + dx * 0.30 + nx * shot.arc, ay + dy * 0.30 + ny * shot.arc
        c2x, c2y = ax + dx * 0.72 + nx * shot.arc2, ay + dy * 0.72 + ny * shot.arc2
        om = 1.0 - u
        px = om**3 * ax + 3 * om**2 * u * c1x + 3 * om * u**2 * c2x + u**3 * bx
        py = om**3 * ay + 3 * om**2 * u * c1y + 3 * om * u**2 * c2y + u**3 * by
        dpx = 3 * om**2 * (c1x - ax) + 6 * om * u * (c2x - c1x) + 3 * u**2 * (bx - c2x)
        dpy = 3 * om**2 * (c1y - ay) + 6 * om * u * (c2y - c1y) + 3 * u**2 * (by - c2y)
        tl = max(1e-4, math.hypot(dpx, dpy))
        return px, py, dpx / tl, dpy / tl

    @staticmethod
    def _shot_progress(t: float) -> float:
        t = clamp(t)
        return 0.35 * ease_out(t) + 0.65 * in_out(t)

    def _spawn_muzzle_puffs(self, shot: UserShot, ax: float, ay: float, bx: float, by: float, now: float) -> None:
        _, _, tx, ty = self._shot_curve(shot, ax, ay, bx, by, 0.0)
        nx, ny = -ty, tx
        warm = mixed(shot.colour, "#ffe6be", 0.45).name()
        cool = mixed("#c084fc", "#92a2c8", 0.45).name()
        for _ in range(4):
            spread = self.rng.uniform(-14.0, 14.0)
            kick = self.rng.uniform(6.0, 18.0)
            self.smoke.append(SmokePuff(
                ax + tx * 3.0 + nx * self.rng.uniform(-3.0, 3.0),
                ay + ty * 3.0 + ny * self.rng.uniform(-3.0, 3.0),
                tx * kick + nx * spread, ty * kick + ny * spread,
                r=self.rng.uniform(5.5, 9.5), grow=self.rng.uniform(12.0, 20.0),
                born=now, life=self.rng.uniform(0.58, 0.96),
                colour=warm, cool_colour=cool,
                angle=self.rng.uniform(0.0, 360.0), spin=self.rng.uniform(-24.0, 24.0),
                turb=self.rng.uniform(0.0, 2.0 * math.pi),
            ))

    def _spawn_trail_puffs(self, shot: UserShot, ax: float, ay: float, bx: float, by: float,
                           u: float, now: float) -> None:
        px, py, tx, ty = self._shot_curve(shot, ax, ay, bx, by, u)
        nx, ny = -ty, tx
        off = self.rng.uniform(-9.0, 9.0)
        warm = mixed(shot.colour, "#ffe6be", 0.45).name()
        cool = mixed("#c084fc", "#92a2c8", 0.45).name()
        self.smoke.append(SmokePuff(
            px - tx * 4.0 + nx * off, py - ty * 4.0 + ny * off,
            -tx * self.rng.uniform(5.0, 12.0) + nx * self.rng.uniform(-8.0, 8.0),
            -ty * self.rng.uniform(5.0, 12.0) + ny * self.rng.uniform(-8.0, 8.0),
            r=self.rng.uniform(6.5, 11.5), grow=self.rng.uniform(13.0, 22.0),
            born=now, life=self.rng.uniform(0.72, 1.18),
            colour=warm, cool_colour=cool,
            angle=self.rng.uniform(0.0, 360.0), spin=self.rng.uniform(-24.0, 24.0),
            turb=self.rng.uniform(0.0, 2.0 * math.pi),
        ))

    def _spawn_impact_burst(self, shot: UserShot, bx: float, by: float, now: float) -> None:
        warm = mixed(shot.colour, "#ffe6be", 0.45).name()
        cool = mixed("#c084fc", "#92a2c8", 0.45).name()
        for i in range(4):
            ang = (2.0 * math.pi * i / 4.0) + self.rng.uniform(-0.35, 0.35)
            spd = self.rng.uniform(12.0, 26.0)
            self.smoke.append(SmokePuff(
                bx + math.cos(ang) * 3.0, by + math.sin(ang) * 3.0,
                math.cos(ang) * spd, math.sin(ang) * spd,
                r=self.rng.uniform(6.0, 10.0), grow=self.rng.uniform(12.0, 20.0),
                born=now, life=self.rng.uniform(0.55, 0.90),
                colour=warm, cool_colour=cool,
                angle=self.rng.uniform(0.0, 360.0), spin=self.rng.uniform(-24.0, 24.0),
                turb=self.rng.uniform(0.0, 2.0 * math.pi),
            ))
        for _ in range(7):
            ang = self.rng.uniform(0.0, 2.0 * math.pi)
            spd = self.rng.uniform(18.0, 44.0)
            self.smoke.append(SmokePuff(
                bx, by, math.cos(ang) * spd, math.sin(ang) * spd,
                r=self.rng.uniform(1.1, 2.0), grow=-0.35,
                born=now, life=self.rng.uniform(0.32, 0.58),
                colour=self.rng.choice(("#f4b962", shot.colour, "#c084fc")), ember=True,
            ))

    def _add_ring(self, ring: SpaceRing) -> None:
        if len(self.space_rings) < 48:
            self.space_rings.append(ring)

    def _add_smoke(self, puff: SmokePuff) -> None:
        if len(self.smoke) < 160:
            self.smoke.append(puff)

    def _emit_burst_particles(self, x: float, y: float, now: float, colours: tuple[str, ...], *,
                              embers: int, puffs: int, speed: tuple[float, float],
                              ember_life: tuple[float, float], mist_cool: str,
                              upward_vy: float = 0.0) -> None:
        for i in range(embers):
            ang = (2.0 * math.pi * i / max(1, embers)) + self.rng.uniform(-0.35, 0.35)
            spd = self.rng.uniform(*speed)
            self._add_smoke(SmokePuff(
                x + math.cos(ang) * 2.0, y + math.sin(ang) * 2.0,
                math.cos(ang) * spd, math.sin(ang) * spd + upward_vy,
                r=self.rng.uniform(0.95, 1.55), grow=-0.35,
                born=now, life=self.rng.uniform(*ember_life),
                colour=colours[i % len(colours)], ember=True,
            ))
        for i in range(puffs):
            ang = self.rng.uniform(0.0, 2.0 * math.pi)
            spd = self.rng.uniform(5.0, 12.0)
            self._add_smoke(SmokePuff(
                x + math.cos(ang) * 2.5, y + math.sin(ang) * 2.5,
                math.cos(ang) * spd, math.sin(ang) * spd + upward_vy * 0.6,
                r=self.rng.uniform(4.2, 6.8), grow=self.rng.uniform(8.0, 13.5),
                born=now, life=self.rng.uniform(0.45, 0.64),
                colour=colours[i % len(colours)], cool_colour=mist_cool,
                angle=self.rng.uniform(0.0, 360.0), spin=self.rng.uniform(-22.0, 22.0),
                turb=self.rng.uniform(0.0, 2.0 * math.pi),
            ))

    def _spawn_arrival_fx(self, node: Node, now: float, *, resumed: bool = False) -> None:
        """Luminous warp-in bloom + stardust burst when a live session opens or resumes."""
        col = self.colour_of(node)
        bright = mixed(col, "#ffffff", 0.52).name()
        r = node.radius
        self._add_ring(SpaceRing(
            node.x, node.y, r * 0.35, r + 22.0, now, 0.62,
            col, width=1.8, alpha=215.0, glow_alpha=68.0, key=node.key,
        ))
        self._add_ring(SpaceRing(
            node.x, node.y, r * 0.55, r + 14.0, now + 0.08, 0.46,
            bright, width=1.3, alpha=210.0, key=node.key,
        ))
        self._emit_burst_particles(
            node.x, node.y, now, (bright, col, "#f4b962"),
            embers=5 if resumed else 6, puffs=2,
            speed=(16.0, 34.0), ember_life=(0.36, 0.56), mist_cool=col,
        )

    def _spawn_departure_fx(self, node: Node, now: float, *, dormant_only: bool = False) -> None:
        """Graceful stardust dissolve when a live session closes or leaves the space."""
        col = self.colour_of(node)
        muted = mixed(col, look.MUTED, 0.48).name()
        r = node.radius
        if dormant_only:
            self._add_ring(SpaceRing(
                node.x, node.y, r + 1.0, r + 15.0, now, 0.52,
                muted, width=1.3, alpha=160.0, dashed=True, key=node.key,
            ))
        else:
            self._add_ring(SpaceRing(
                node.x, node.y, r + 10.0, max(1.5, r * 0.2), now, 0.48,
                muted, width=1.4, alpha=165.0, glow_alpha=32.0, key="",
            ))
        self._emit_burst_particles(
            node.x, node.y, now, (muted, col, look.MUTED),
            embers=4, puffs=2,
            speed=(8.0, 18.0), ember_life=(0.34, 0.52), mist_cool=look.MUTED, upward_vy=-6.0,
        )

    def _spawn_needs_ping(self, node: Node, now: float) -> None:
        """Dual-wave red radar beckon when a live session transitions to needs-you."""
        r = node.radius
        bright_red = mixed(look.RED, "#ffffff", 0.38).name()
        self._add_ring(SpaceRing(
            node.x, node.y, r + 1.5, r + 25.0, now, 0.72,
            look.RED, width=1.9, alpha=230.0, glow_alpha=64.0, key=node.key,
        ))
        self._add_ring(SpaceRing(
            node.x, node.y, r + 1.5, r + 17.0, now + 0.16, 0.52,
            bright_red, width=1.3, alpha=205.0, key=node.key,
        ))
        self._emit_burst_particles(
            node.x, node.y, now, (bright_red, look.RED),
            embers=4, puffs=0,
            speed=(18.0, 32.0), ember_life=(0.30, 0.44), mist_cool=look.RED,
        )

    def _spawn_active_pulse(self, node: Node, state: str, now: float) -> None:
        """Crisp blue/cyan ignition ring when a session starts working or a background command."""
        col = look.CYAN if state == "aside" else look.BLUE
        r = node.radius
        self._add_ring(SpaceRing(
            node.x, node.y, r + 1.0, r + 16.0, now, 0.50,
            col, width=1.6, alpha=190.0, glow_alpha=42.0, dashed=(state == "aside"), key=node.key,
        ))

    def _spawn_team_join_fx(self, node: Node, now: float) -> None:
        """Cohesive convergence + expansion fusion ring when a session joins or forms a team."""
        col = self.tint(node.team)
        bright = mixed(col, "#ffffff", 0.45).name()
        r = node.radius
        self._add_ring(SpaceRing(
            node.x, node.y, r + 16.0, r + 2.0, now, 0.32,
            bright, width=1.4, alpha=185.0, key=node.key,
        ))
        self._add_ring(SpaceRing(
            node.x, node.y, r + 2.0, r + 21.0, now + 0.14, 0.54,
            col, width=1.8, alpha=215.0, glow_alpha=56.0, key=node.key,
        ))
        self._emit_burst_particles(
            node.x, node.y, now, (bright, col),
            embers=5, puffs=0,
            speed=(14.0, 28.0), ember_life=(0.34, 0.52), mist_cool=col,
        )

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
            self.flights, self.user_shots, self.smoke, self.ripples, self.space_rings = [], [], [], [], []
            self._last_flight_rects = []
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
        """A message on its way, a user smoke-wave shot, billowing smoke puffs, a glowing link, or a ripple."""
        return (
            any(f.lands + GLOW_SECONDS > now for f in self.flights)
            or any(s.lands + GLOW_SECONDS > now for s in self.user_shots)
            or any(now - sp.born < sp.life for sp in self.smoke)
            or any(now - t < RIPPLE_SECONDS for _, t, _ in self.ripples)
            or any(sr.born + sr.life > now for sr in self.space_rings)
            or (self.lively() and any(0.0 <= now - link.lit_at < GLOW_SECONDS for link in self.space.links.values()))
        )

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
        return self.lively() and any(
            n.state in ("working", "needs", "aside")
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
            a_node, b_node = self.space.nodes.get(f.a), self.space.nodes.get(f.b)
            if a_node is not None and b_node is not None and f.motes:
                dx, dy = b_node.x - a_node.x, b_node.y - a_node.y
                dist = max(1e-4, math.hypot(dx, dy))
                nx, ny = -dy / dist, dx / dist
                for m in f.motes:
                    mt = (now - (f.start + m.delay)) / max(1e-4, m.dur)
                    if 0.0 <= mt < 1.0:
                        u = in_out(mt)
                        c1x, c1y = a_node.x + dx * 0.32 + nx * m.lane, a_node.y + dy * 0.32 + ny * m.lane
                        c2x, c2y = a_node.x + dx * 0.68 + nx * m.lane2, a_node.y + dy * 0.68 + ny * m.lane2
                        om = 1.0 - u
                        px = om**3 * a_node.x + 3 * om**2 * u * c1x + 3 * om * u**2 * c2x + u**3 * b_node.x
                        py = om**3 * a_node.y + 3 * om**2 * u * c1y + 3 * om * u**2 * c2y + u**3 * b_node.y
                        wob = math.sin(u * m.wobble_freq + m.wobble_phase) * m.wobble_amp * math.sin(u * math.pi)
                        m.trail.append((px + nx * wob, py + ny * wob))
                        if len(m.trail) > 9:
                            m.trail.pop(0)
            if f.lands <= now and not any(r[0] == f.b and r[1] == f.lands for r in self.ripples):
                self.ripples.append((f.b, f.lands, f.colour))
                if b_node is not None:
                    self._add_ring(SpaceRing(
                        b_node.x, b_node.y, b_node.radius + 1.5, b_node.radius + 14.0,
                        f.lands + 0.06, 0.44, mixed(f.colour, "#ffffff", 0.55).name(),
                        width=1.3, alpha=210.0, glow_alpha=45.0, key=f.b,
                    ))
                link = self.space.links.get(pair(f.a, f.b))
                if link is not None:
                    link.lit_at, link.lit = f.lands, f.colour
        for shot in self.user_shots:
            ends = self._shot_ends(shot)
            if ends is None:
                shot.landed = True
                continue
            ax, ay, bx, by = ends
            if shot.start <= now < shot.lands:
                t = (now - shot.start) / shot.seconds
                u = self._shot_progress(t)
                if now - shot.last_emit >= 0.022:
                    shot.last_emit = now
                    self._spawn_trail_puffs(shot, ax, ay, bx, by, u, now)
            elif now >= shot.lands and not shot.landed:
                shot.landed = True
                self.ripples.append((shot.b, shot.lands, "#f4b962"))
                self.ripples.append((shot.b, shot.lands + 0.10, "#ffffff"))
                link = self.space.links.get(pair(shot.a, shot.b))
                if link is not None:
                    link.lit_at, link.lit = shot.lands, shot.colour
                self._spawn_impact_burst(shot, bx, by, now)
            for m in shot.motes:
                mt = (now - (shot.start + m.delay)) / max(1e-4, m.dur)
                if 0.0 <= mt < 1.0:
                    mu = 0.25 * ease_out(mt) + 0.75 * in_out(mt)
                    spx, spy, stx, sty = self._shot_curve(shot, ax, ay, bx, by, mu)
                    snx, sny = -sty, stx
                    env = math.sin(mu * math.pi) ** 0.72
                    ang_o = mu * m.orbit_freq + m.orbit_phase
                    lat = math.sin(ang_o) * m.orbit_r * env
                    m.depth = math.cos(ang_o)
                    m.trail.append((spx + snx * lat, spy + sny * lat))
                    if len(m.trail) > 11:
                        m.trail.pop(0)
        drag = math.exp(-dt * 2.1)
        for sp in self.smoke:
            age = now - sp.born
            if not sp.ember:
                curl = math.sin(age * 3.8 + sp.turb) * 10.0
                sp.x += (sp.vx + curl * 0.4) * dt
                sp.y += (sp.vy - 5.5 + math.cos(age * 3.2 + sp.turb) * 5.5) * dt
                sp.angle += sp.spin * dt
            else:
                sp.x += sp.vx * dt
                sp.y += sp.vy * dt
            sp.vx *= drag
            sp.vy *= drag
        for sr in self.space_rings:
            if sr.key:
                n = self.space.nodes.get(sr.key)
                if n is not None:
                    sr.x, sr.y = n.x, n.y
        self.flights = [f for f in self.flights if f.lands + GLOW_SECONDS > now]
        self.user_shots = [s for s in self.user_shots if s.lands + GLOW_SECONDS > now]
        self.smoke = [sp for sp in self.smoke if now - sp.born < sp.life]
        self.ripples = [r for r in self.ripples if now - r[1] < RIPPLE_SECONDS]
        self.space_rings = [sr for sr in self.space_rings if sr.born + sr.life > now]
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
            cur_rects = self.flight_rects()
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

    def flight_rects(self) -> list:
        out, s, now = [], self.cam.s, self.now()
        for f in self.flights:
            a, b = self.space.nodes.get(f.a), self.space.nodes.get(f.b)
            if a is not None and b is not None:
                pa, pb = self.to_screen(a.x, a.y), self.to_screen(b.x, b.y)
                reach = 28 * s + 8
                out.append(QRectF(pa, pb).normalized().adjusted(-reach, -reach, reach, reach).toAlignedRect())
        for shot in self.user_shots:
            ends = self._shot_ends(shot)
            if ends is not None:
                ax, ay, bx, by = ends
                pts = [self.to_screen(ax, ay), self.to_screen(bx, by)]
                for sample_u in (0.25, 0.5, 0.75):
                    sx, sy, _, _ = self._shot_curve(shot, ax, ay, bx, by, sample_u)
                    pts.append(self.to_screen(sx, sy))
                min_x = min(pt.x() for pt in pts)
                max_x = max(pt.x() for pt in pts)
                min_y = min(pt.y() for pt in pts)
                max_y = max(pt.y() for pt in pts)
                reach = 30 * s + 10
                out.append(QRectF(min_x - reach, min_y - reach,
                                  (max_x - min_x) + 2 * reach, (max_y - min_y) + 2 * reach).toAlignedRect())
        for sp in self.smoke:
            age = max(0.0, now - sp.born)
            rad = max(2.0, sp.r + sp.grow * age)
            spot = self.to_screen(sp.x, sp.y)
            reach = (rad * 1.45 + 4.0) * s + 4.0
            out.append(QRectF(spot.x() - reach, spot.y() - reach, 2 * reach, 2 * reach).toAlignedRect())
        for key, _, _ in self.ripples:
            n = self.space.nodes.get(key)
            if n is not None:
                out.append(self.aura_rect(n))
        for sr in self.space_rings:
            if now < sr.born or now - sr.born >= sr.life:
                continue
            n = self.space.nodes.get(sr.key) if sr.key else None
            cx, cy = (n.x, n.y) if n is not None else (sr.x, sr.y)
            spot = self.to_screen(cx, cy)
            reach = (max(sr.r0, sr.r1) + sr.width + 6.0) * s + 4.0
            out.append(QRectF(spot.x() - reach, spot.y() - reach, 2 * reach, 2 * reach).toAlignedRect())
        if self.lively():
            for link in self.space.links.values():
                if 0.0 <= now - link.lit_at < GLOW_SECONDS:
                    a, b = self.space.nodes.get(link.a), self.space.nodes.get(link.b)
                    if a is not None and b is not None:
                        pa, pb = self.to_screen(a.x, a.y), self.to_screen(b.x, b.y)
                        reach = 32.0 * s + 8.0
                        out.append(QRectF(pa, pb).normalized().adjusted(-reach, -reach, reach, reach).toAlignedRect())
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
            if (n.state in ("working", "needs", "aside")
                    or (n.live and n.context is not None and n.context >= 0.85)):
                self.update(self.aura_rect(n))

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
                self.aim_fit()
                self.changed()  # the pull to the middle has a new shape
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
        # In full-bleed Canvas Mode, frame safely inside the open centre sky between floating side HUDs
        pad_left, pad_right = self.hud_margins if self.canvas_mode else (0.0, 0.0)
        if self.canvas_mode and pad_left == 0.0 and pad_right == 0.0 and self.width() > 1040:
            pad_left = pad_right = 320.0
        usable_w = max(240.0, self.width() - pad_left - pad_right)
        usable_h = max(200.0, self.view_height() - above - (136.0 if self.canvas_mode and self.height() > 480 else 0.0))
        s = min(usable_w / max(1.0, right - left), usable_h / max(1.0, bottom - top))
        top_s = FOCUS_MOST if (focus is not None or spot is not None) else (1.55 if self.canvas_mode else FIT_MOST)
        s = max(0.2, min(top_s, s))
        cx = (left + right) / 2 - (pad_left - pad_right) / (2.0 * s)
        self.aim = Camera(cx, (top + bottom) / 2 - above / 2 / s, s)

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
            self.space.canvas_mode = on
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
        """The ground, each team's quiet tint and its name, the links (lit a moment in calm)."""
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
            cx, cy = sum(n.x for n in alive) / len(alive), sum(n.y for n in alive) / len(alive)
            reach = max(math.hypot(n.x - cx, n.y - cy) for n in alive) + 34
            any_live = any(n.live for n in alive)
            shade = max(n.shade for n in alive) * (1.0 if any_live else 0.42)
            tint = self.tint(team)
            if len(alive) >= 2:
                neb_r = reach + 26.0
                neb = QRadialGradient(QPointF(cx, cy), neb_r)
                neb.setColorAt(0.0, tinted(tint, 28 * shade))
                neb.setColorAt(0.45, tinted(tint, 15 * shade))
                neb.setColorAt(0.78, tinted(tint, 5 * shade))
                neb.setColorAt(1.0, QColor(0, 0, 0, 0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(neb)
                p.drawEllipse(QPointF(cx, cy), neb_r, neb_r)
                if self.canvas_mode:
                    orbit_pen = QPen(tinted(tint, (42 if any_live else 22) * shade), 0.9, Qt.PenStyle.DashLine)
                    orbit_pen.setDashPattern([2.5, 5.5])
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(orbit_pen)
                    orbit_r = max(12.0, reach - 8.0)
                    p.drawEllipse(QPointF(cx, cy), orbit_r, orbit_r)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.setOpacity(shade)
            p.drawPixmap(QRectF(cx - reach, cy - reach, 2 * reach, 2 * reach), haze(tint), HAZE_RECT)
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
        leads = {n.team: n for n in nodes.values() if n.team and n.lead and n.gone is None}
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
            seen = min(1.0, self.space.tuning.thickness) * (0.55 if both_closed and not on else 1.0)
            link_path = self._link_path(link, a, b, leads)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if link.kind == "lead":
                # Member <-> Lead: crisp solid straight structural spoke with subtle halo glow & directional ticks
                base = mixed(colour, look.GROUND, 0.36)
                width = self.width_of(link) + (0.65 if on else 0.0)
                alpha_l = 255 * grown * (shade if not on else 1.0) * seen
                if not both_closed:
                    p.setPen(QPen(tinted(colour, alpha_l * (0.28 if on else 0.14)), width + 2.6,
                                  Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    p.drawPath(link_path)
                pen = QPen(tinted((QColor(colour) if on else base).name(), alpha_l), width,
                           Qt.PenStyle.DashLine if both_closed else Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                p.setPen(pen)
                p.drawPath(link_path)
                if not both_closed and grown > 0.25:
                    src, dst = (a, b) if a.lead else (b, a) if b.lead else (a, b)
                    dx, dy = dst.x - src.x, dst.y - src.y
                    dist = math.hypot(dx, dy)
                    if dist >= 18.0:
                        ux, uy = dx / dist, dy / dist
                        nx, ny = -uy, ux
                        tick_col = mixed(colour, "#ffffff", 0.38 if on else 0.22).name()
                        p.setPen(QPen(tinted(tick_col, alpha_l * (0.88 if on else 0.50)),
                                      max(1.0, width * 0.85), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                        tick_t = (0.44, 0.68) if dist >= 44.0 else (0.56,)
                        arm = 3.2 if on else 2.6
                        for t in tick_t:
                            tx, ty = src.x + dx * t, src.y + dy * t
                            bx, by = tx - ux * arm, ty - uy * arm
                            chev = QPolygonF([
                                QPointF(bx + nx * (arm * 0.72), by + ny * (arm * 0.72)),
                                QPointF(tx, ty),
                                QPointF(bx - nx * (arm * 0.72), by - ny * (arm * 0.72)),
                            ])
                            p.drawPolyline(chev)
            elif link.kind == "bus":
                # Member <-> Member: outward-curved soft dashed peer link (brightens cleanly on hover)
                base = mixed(colour, "#8d93a8", 0.45)
                width = self.width_of(link) * (0.85 if not on else 1.05) + (0.45 if on else 0.0)
                alpha_b = 255 * grown * (1.0 if on else shade * 0.56) * seen
                pen = QPen(tinted((QColor(colour) if on else base).name(), alpha_b), width)
                pen.setDashPattern([4.5, 4.5])
                p.setPen(pen)
                p.drawPath(link_path)
            else:
                base = QColor("#3a3a44")
                pen = QPen(QColor(colour) if on else base, self.width_of(link) + (0.6 if on else 0))
                pen.setColor(tinted(pen.color().name(), 255 * grown * (shade if not on else 1) * seen))
                if link.kind == "you":
                    pen.setStyle(Qt.PenStyle.DotLine)
                elif both_closed:
                    pen.setStyle(Qt.PenStyle.DashLine)
                p.setPen(pen)
                p.drawPath(link_path)
        p.resetTransform()
        for team in self.teams():  # its name over it, how it stands after
            alive = [n for n in nodes.values() if n.team == team and n.gone is None]
            cx = sum(n.x for n in alive) / len(alive)
            high = self.to_screen(cx, min(n.y - n.radius for n in alive))
            top = QPointF(high.x(), high.y() - TEAM_ABOVE)
            shade = max(n.shade for n in alive)
            self.labels[team] = self.put(p, self.team_runs(team, alive), top, 0.85 * shade)

    def _link_path(self, link: Link, a: Node, b: Node, leads: dict[str, Node] | None = None) -> QPainterPath:
        """Lead/you/rel links are straight; peer-to-peer bus links bow gently outward away from the team lead
        so member-to-member links never clutter the central hub-and-spoke skeleton."""
        path = QPainterPath(QPointF(a.x, a.y))
        if link.kind == "bus" and a.team:
            dx, dy = b.x - a.x, b.y - a.y
            dist = math.hypot(dx, dy)
            if dist > 4.0:
                nx, ny = -dy / dist, dx / dist
                mx, my = (a.x + b.x) * 0.5, (a.y + b.y) * 0.5
                lead = (leads.get(a.team) if leads is not None
                        else next((n for n in self.space.alive() if n.team == a.team and n.lead), None))
                if lead is not None and nx * (mx - lead.x) + ny * (my - lead.y) < 0.0:
                    nx, ny = -nx, -ny
                bow = min(26.0, dist * 0.16)
                path.quadTo(QPointF(mx + nx * bow, my + ny * bow), QPointF(b.x, b.y))
                return path
        path.lineTo(QPointF(b.x, b.y))
        return path

    def width_of(self, link: Link) -> float:
        built = (1.6 if link.kind == "lead" else 1.0) + min(1.2, 0.25 * math.sqrt(link.count))
        return built * self.space.tuning.thickness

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
                lbox = QRectF(QPointF(a.x, a.y), QPointF(b.x, b.y)).normalized().adjusted(-32, -32, 32, 32)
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
            if n.state not in ("working", "needs", "aside") and not high_ctx:
                continue
            r = n.radius * self.grow(n, now)
            if clip_world is not None:
                pad = r + 20.0
                if not clip_world.intersects(QRectF(n.x - pad, n.y - pad, 2.0 * pad, 2.0 * pad)):
                    continue
            spot = QPointF(n.x, n.y)
            if high_ctx and n.state != "needs":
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
        for key, at, colour in self.ripples:
            n = self.space.nodes.get(key)
            if n is None or now < at:
                continue
            rad = n.radius + 16.0
            if clip_world is not None and not clip_world.intersects(QRectF(n.x - rad, n.y - rad, 2 * rad, 2 * rad)):
                continue
            e = ease_out(clamp((now - at) / RIPPLE_SECONDS))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(tinted(colour, 200 * (1 - e)), 1.5))
            p.drawEllipse(QPointF(n.x, n.y), n.radius + 2 + e * 14, n.radius + 2 + e * 14)
        for sr in self.space_rings:
            if now < sr.born or now - sr.born >= sr.life:
                continue
            n = nodes.get(sr.key) if sr.key else None
            cx, cy = (n.x, n.y) if n is not None else (sr.x, sr.y)
            frac = (now - sr.born) / max(1e-4, sr.life)
            e = ease_out(frac)
            rad = sr.r0 + (sr.r1 - sr.r0) * e
            if rad <= 0.2:
                continue
            reach = max(sr.r0, sr.r1) + sr.width + 6.0
            if clip_world is not None and not clip_world.intersects(QRectF(cx - reach, cy - reach, 2 * reach, 2 * reach)):
                continue
            fade = (1.0 - frac) ** 1.35
            alpha = sr.alpha * fade
            if alpha <= 1.0:
                continue
            spot = QPointF(cx, cy)
            if sr.glow_alpha > 0.0:
                _draw_glow(p, spot, rad * 0.45, rad + 5.5, sr.colour, sr.glow_alpha * fade)
            p.setBrush(Qt.BrushStyle.NoBrush)
            pen = QPen(tinted(sr.colour, alpha), sr.width,
                       Qt.PenStyle.DashLine if sr.dashed else Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            if sr.dashed:
                pen.setDashPattern([3.2, 3.8])
            p.setPen(pen)
            p.drawEllipse(spot, rad, rad)

    def draw_over(self, p: QPainter, now: float) -> None:
        """The dots and their words (and the foot): nothing here moves while the space is still.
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
                                else look.CYAN if n.state == "aside"
                                else look.AMBER if n.state == "stopped" else tint)
                    aura_a = (62 if n.state != "idle" else 46) * n.shade * min(1.0, g * 1.4)
                    _draw_glow(p, spot, r * 0.55, r + 12.5, aura_col, aura_a)
                p.setBrush(Qt.BrushStyle.NoBrush)
                if n.state == "stopped":
                    p.setPen(QPen(tinted(look.AMBER, 0.9 * alpha), 1.5))
                    p.drawEllipse(spot, r + 4, r + 4)
                elif n.state == "needs":  # clearly red when still: the pulse goes out from it
                    p.setPen(QPen(tinted(look.RED, 0.92 * alpha), 1.7))
                    p.drawEllipse(spot, r + 3.2, r + 3.2)
                elif n.state == "aside" and not self.lively():  # crisp static cyan dashed ring when calm/off
                    pen_bg = QPen(tinted(look.CYAN, 0.88 * alpha), 1.5, Qt.PenStyle.DashLine)
                    pen_bg.setDashPattern([3.0, 3.6])
                    p.setPen(pen_bg)
                    p.drawEllipse(spot, r + 3.8, r + 3.8)
                elif (not self.lively() and n.state != "needs"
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
                        p.setPen(QPen(tinted(mixed(tint, "#ffffff", 0.35).name(), 0.80 * alpha), 1.1))
                        draw_shape(p, n.cli, spot, r)
                else:
                    bright = n.key in lit or n.state != "idle" or (not n.team and bool(n.project))
                    fill = mixed(tint, look.GROUND, 0.12 if bright else 0.24)
                    p.setBrush(tinted(fill.name(), alpha))
                    if n.key == self.hovered:
                        p.setPen(QPen(tinted(look.TEXT, 0.95 * alpha), 1.5))
                    elif n.lead:  # a lead: a crisp subtle edge
                        p.setPen(QPen(tinted(mixed(tint, "#ffffff", 0.35).name(), 0.80 * alpha), 1.1))
                    else:
                        p.setPen(Qt.PenStyle.NoPen)
                    draw_shape(p, n.cli, spot, r)
                # Crisp emerald "online" badge on live idle/stopped nodes, and crisp red "!" badge on needs-you
                if n.state in ("idle", "stopped") and r >= 4.0:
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
                    gap = 8.5 if n.state in ("working", "needs", "stopped", "aside") else 5.5
                    bar_rect = QRectF(spot.x() - bar_w / 2.0, spot.y() - r - gap - bar_h, bar_w, bar_h)
                    p.setPen(QPen(tinted(look.TEXT, 32 * n.shade), 0.7))
                    p.setBrush(QColor(11, 13, 20, int(0.88 * alpha)))
                    p.drawRoundedRect(bar_rect, bar_h / 2.0, bar_h / 2.0)
                    if pct >= 0.85:
                        bar_col, bar_a = "#e879c0", 0.96
                    elif pct >= 0.75:
                        bar_col, bar_a = look.AMBER, 0.92
                    else:
                        bar_col, bar_a = mixed(tint, look.TEXT, 0.35).name(), 0.72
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
                    p.setBrush(tinted(mixed(tint, "#0b0d14", 0.78).name(), 0.95 * alpha))
                    rim = look.TEXT if n.key == self.hovered else tint
                    p.setPen(QPen(tinted(rim, 0.92 * alpha), 1.6))
                else:
                    p.setBrush(QColor(11, 13, 20, int(0.92 * alpha)))
                    rim = mixed(tint, look.MUTED, 0.32).name()
                    p.setPen(QPen(tinted(rim, 0.68 * alpha), 1.5))
                draw_shape(p, n.cli, spot, rc)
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
        if n.state == "needs":
            return RANKS["needs"] + after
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
        taken = [spot.adjusted(-2, -1, 2, 1) for spot in self.labels.values()]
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
            sub_text = n.activity if (n.live and n.state in ("working", "aside") and n.activity) else n.model
            if sub_text or n.account:
                runs_sub: list[tuple[str, int, bool, bool, str]] = []
                if sub_text:
                    if n.live and n.state == "working" and n.activity:
                        base_col = mixed(look.BLUE, look.TEXT, 0.42).name()
                    elif n.live and n.state == "aside" and n.activity:
                        base_col = mixed(look.CYAN, look.TEXT, 0.35).name()
                    else:
                        base_col = n.colour
                    colour = base_col if on else mixed(base_col, look.GROUND, 0.22 if n.live else 0.35).name()
                    runs_sub.append((sub_text, WORDS["model"], False, True, colour))
                if n.account:
                    acct_tag = clip(n.account, 12)
                    tag_col = mixed(
                        self._account_colour(n),
                        look.TEXT if (n.live or on) else look.MUTED,
                        0.22 if (n.live or on) else 0.45,
                    ).name()
                    runs_sub.append((f" · {acct_tag}" if runs_sub else acct_tag, WORDS["model"], False, True, tag_col))
                if n.live and n.context is not None and n.context >= 0.75:
                    pct_col = "#e879c0" if n.context >= 0.85 else look.AMBER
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
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        # 1. Agent-to-agent T8-B Pulsing Micro-Comet Particle River
        for f in self.flights:
            a, b = self.space.nodes.get(f.a), self.space.nodes.get(f.b)
            if a is None or b is None:
                continue
            wf = (now - f.start) / max(1e-4, f.seconds)
            if 0.0 <= wf <= 1.25:
                u1 = clamp(wf)
                u0 = max(0.0, u1 - 0.48)
                fade = min(1.0, wf / 0.14) * clamp(1.0 - max(0.0, wf - 0.85) / 0.40)
                p0 = QPointF(a.x + (b.x - a.x) * u0, a.y + (b.y - a.y) * u0)
                p1 = QPointF(a.x + (b.x - a.x) * u1, a.y + (b.y - a.y) * u1)
                p.setPen(QPen(tinted(f.colour, 95 * fade), 4.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(p0, p1)
                p.setPen(QPen(tinted(f.colour, 195 * fade), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(p0, p1)
                if wf <= 1.02:
                    _draw_glow(p, p1, 0.8, 7.5, f.colour, 175 * fade)
                    _draw_glow(p, p1, 1.0, 3.2, "#ffffff", 220 * fade)
            for m in f.motes:
                if not m.trail:
                    continue
                after = max(0.0, now - (f.start + m.delay + m.dur))
                if after >= 0.22:
                    continue
                m_fade = 1.0 if after == 0.0 else clamp(1.0 - after / 0.22)
                if len(m.trail) >= 2:
                    _draw_tapered_trail(p, m.trail, m.size * 1.1, m.colour, 145 * m_fade)
                    _draw_tapered_trail(p, m.trail[-5:], m.size * 0.45, "#ffffff", 215 * m_fade)
                if after == 0.0:
                    hx, hy = m.trail[-1]
                    _draw_glow(p, QPointF(hx, hy), 0.35, m.size * 3.6, m.colour, 160)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor("#ffffff"))
                    p.drawEllipse(QPointF(hx, hy), m.size * 0.68, m.size * 0.68)
        # 2. Silky curling nebula mist & twinkling impact stars emitted by M3-B UserShots
        p.setPen(Qt.PenStyle.NoPen)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for sp in self.smoke:
            age = now - sp.born
            if age < 0.0 or age >= sp.life:
                continue
            frac = age / sp.life
            vis = min(1.0, frac / 0.08) * ((1.0 - frac) ** 1.45)
            rad = max(0.8, sp.r + sp.grow * age)
            spot = QPointF(sp.x, sp.y)
            if sp.ember:
                _draw_glow(p, spot, 0.3, rad * 3.0, sp.colour, 160 * vis)
                _draw_star(p, spot, rad * 2.5, "#ffffff", 230 * vis, rot=age * 110.0)
            else:
                col = sp.colour if frac < 0.30 else sp.cool_colour
                spr = _nebula_sprite(col)
                p.save()
                p.translate(sp.x, sp.y)
                p.rotate(sp.angle)
                p.setOpacity(clamp(vis * 0.44))
                p.drawPixmap(QRectF(-rad, -rad, 2 * rad, 2 * rad), spr, QRectF(0, 0, spr.width(), spr.height()))
                p.restore()
        # 3. User-sent M3-B Luminous N5 Core + 24 Orbiting 3D-Depth Tapered Stardust Comets
        for shot in self.user_shots:
            ends = self._shot_ends(shot)
            # Layer A: back-hemisphere stardust motes (depth < 0)
            for m in shot.motes:
                if m.depth < 0.0:
                    self._draw_star_mote(p, shot, m, now)
            # Layer B: luminous tapered spine ribbon & N5 incandescent lead orb
            if ends is not None and shot.start <= now < shot.lands:
                ax, ay, bx, by = ends
                t = (now - shot.start) / shot.seconds
                u = self._shot_progress(t)
                s0 = max(0.0, u - 0.34)
                pts = [self._shot_curve(shot, ax, ay, bx, by, s0 + (u - s0) * (i / 18)) for i in range(19)]
                _draw_tapered_ribbon(p, pts, 4.0, shot.colour, 92)
                _draw_tapered_ribbon(p, pts, 1.75, "#ffffff", 225)
                px, py, _, _ = pts[-1]
                head = QPointF(px, py)
                _draw_glow(p, head, 1.6, 15.5, "#f4b962", 195)
                _draw_glow(p, head, 2.2, 5.4, "#ffffff", 255)
            # Layer C: front-hemisphere stardust motes (depth >= 0) passing OVER the core
            for m in shot.motes:
                if m.depth >= 0.0:
                    self._draw_star_mote(p, shot, m, now)

    @staticmethod
    def _draw_star_mote(p: QPainter, shot: UserShot, m: StarMote, now: float) -> None:
        if not m.trail:
            return
        after = max(0.0, now - (shot.start + m.delay + m.dur))
        if after >= 0.24:
            return
        fade = 1.0 if after == 0.0 else clamp(1.0 - after / 0.24)
        depth_01 = m.depth * 0.5 + 0.5
        d_scale = 0.72 + 0.38 * depth_01
        d_alpha = 0.55 + 0.45 * depth_01
        twinkle = 0.65 + 0.35 * math.sin(now * m.twinkle_freq + m.twinkle_phase)
        vis = fade * d_alpha * twinkle
        sz = m.size * d_scale
        if len(m.trail) >= 2:
            _draw_tapered_trail(p, m.trail, sz * 1.08, m.colour, 145 * vis)
            _draw_tapered_trail(p, m.trail[-5:], sz * 0.45, "#ffffff", 220 * vis)
        if after == 0.0:
            hx, hy = m.trail[-1]
            spot = QPointF(hx, hy)
            _draw_glow(p, spot, 0.35, sz * 4.0, m.colour, 165 * vis)
            if m.star_head:
                _draw_star(p, spot, sz * 2.6, "#ffffff", 240 * vis, rot=now * 90.0 + m.orbit_phase * 50.0)
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(tinted("#ffffff", 240 * vis))
                p.drawEllipse(spot, sz * 0.65, sz * 0.65)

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
            return
        if self.cache is None:  # still (messages may fly over it): the picture once, then only where asked
            self.cache = (self.layer(self.draw_under, now), self.layer(self.draw_over, now))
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

    # --- the pointer -------------------------------------------------------------------------------------

    def _emit_hover(self, key: str | None) -> None:
        n = self.space.nodes.get(key) if key else None
        if n is not None and n.key != YOU and (n.session or n.team):
            has_rel = bool(n.session) and any(n.session in p for p in self.related_links)
            can_unlink = bool(n.session and (n.team or has_rel))
            team_live = sum(1 for m in self.space.alive() if n.team and m.team == n.team and m.live)
            can_intro = bool(n.team and n.session and team_live >= 2)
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

    def mouseMoveEvent(self, event) -> None:
        self._left_while_pill = False
        point = event.position()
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
                elif was_ghost:
                    self.space.wake(0.22)
            self.dragging = None
            self.drop_target = None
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
        if pins_updated:
            self.pins_changed.emit(dict(self.pinned_positions))
        if merged is not None:
            self.drop_merge.emit(*merged)

    def clicked(self, n: Node) -> None:
        """A dot clicked: a lead of a team not in focus eases onto its team (its card in the Preview); any
        other member is picked (the Preview follows it, d and H act on it), its team in focus; a lone
        session picked, the focus let go."""
        if n.lead and n.team and n.team != self.focused and n.session:
            self.focus(n.team)
            self.team_picked.emit(n.team)
            return
        self.chosen = n.key
        self.focus(n.team or None)
        self.picked.emit(n.team, n.session)

    def contextMenuEvent(self, event) -> None:
        pos = QPointF(event.pos())
        key = self.node_at(pos)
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
    that waits for you after its turn does not (it is tied to you instead); a background command or
    background session shows as cyan 'aside' so it stands out clearly from idle nodes."""
    if tone.startswith("your-turn!"):
        return "needs"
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
        if view.open and st == "aside":
            act = _aside_activity(session)
        elif view.open and st == "working" and session is not None:
            raw_act = str(getattr(session, "last_action", "") or "").strip()
            act = clip(raw_act, 28) if raw_act else ""
        else:
            act = ""
        ctx = getattr(view, "context", None) if view.open else None
        acct, acct_col, profiles = _account_info(session, profiles)
        member = Member("", label, False, st, view.cli, sub, sub_col, view.id, view.project or "",
                        live=view.open, context=ctx, activity=act, account=acct, account_color=acct_col)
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
            elif live and node_state == "working" and sess is not None:
                raw_act = str(getattr(sess, "last_action", "") or "").strip()
                act = clip(raw_act, 28) if raw_act else ""
            else:
                act = ""
            ctx = getattr(m, "context", None) if live else None
            acct, acct_col, profiles = _account_info(sess, profiles)
            members.append(Member(view.name, m.name, m.lead and not view.peers, node_state, m.cli, words,
                                  sub_col, m.session or "", getattr(view, "project", "") or "", live=live,
                                  context=ctx, activity=act, account=acct, account_color=acct_col))
        for (x, y), count in pairs_of(view).items():
            a, b = key_of(view.name, x, opened), key_of(view.name, y, opened)
            if a is None or b is None or a == b:
                continue
            links[pair(a, b)] = ("you" if YOU in (a, b) else "bus", count)
    lone, ties = lone_of(snap, include_recent=include_recent, profiles=profiles)
    return members + lone, links | ties


def key_of(team: str, name: str, opened: set[str]) -> str | None:
    """A name in a team's messages as the space's key: its open member's, or you."""
    node = node_of(name, opened)
    return None if node is None else node if node == YOU else f"{team}/{node}"


class Messages:
    """What each team said, seen once: the messages new since the last look fly (the first look only
    takes note), between two open members or a member and you; plus lone sessions receiving a new prompt."""

    def __init__(self) -> None:
        self.seen: dict[str, set] = {}
        self.seen_lone: dict[str, str] = {}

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
                if a is None:
                    continue
                if message.receiver == "all":
                    for target in sorted(opened.get(name, set())):
                        b = key_of(name, target, opened.get(name, set()))
                        if b is not None and a != b:
                            out.append((a, b))
                    continue
                b = key_of(name, message.receiver, opened.get(name, set()))
                if b is not None and a != b:
                    out.append((a, b))
            self.seen[name] = keys
        for gone in set(self.seen) - set(snap.team_states):
            del self.seen[gone]
        active_lone: set[str] = set()
        sessions = getattr(snap, "sessions", None) or {}
        for m in members:
            if not (m.key.startswith("/") and m.live and m.session):
                continue
            active_lone.add(m.session)
            sess = sessions.get(m.session)
            prompt = str(getattr(sess, "last_prompt", "") or "").strip() if sess is not None else ""
            if m.session not in self.seen_lone:
                self.seen_lone[m.session] = prompt
                continue
            prev = self.seen_lone[m.session]
            self.seen_lone[m.session] = prompt
            if prompt and prompt != prev:
                out.append((YOU, m.key))
        for gone in set(self.seen_lone) - active_lone:
            del self.seen_lone[gone]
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

    def set_search_matches(self, matched: set[str] | None) -> None:
        self.space.set_search_matches(matched)
