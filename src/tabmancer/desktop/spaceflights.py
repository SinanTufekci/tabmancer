"""What flies in the space (graphspace): messages between dots, your own shots, their smoke and the halo rings.

Flights is GraphSpace's part for it: launching (send, shoot_to_session, the _spawn_ effects), stepping them each
frame (step_flights), where they are on the screen (flight_rects) and drawing them (draw_rings under the dots,
draw_flights over them). The space gives it its nodes and links, its camera and its clock.
"""

from __future__ import annotations

import functools
import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QPolygonF, QRadialGradient

from . import look
from .spacemessages import pair
from .teamgraph import (
    GLOW_SECONDS,
    LIT_SECONDS,
    RIPPLE_SECONDS,
    YOU,
    clamp,
    ease_out,
    in_out,
    mixed,
    tinted,
)

if TYPE_CHECKING:
    from .graphspace import Camera, Link, Node, Space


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


class Flights:
    """GraphSpace's messages in flight, your shots, their smoke and the halo rings."""

    # the space's own, which these use
    mode: str
    space: Space
    cam: Camera
    now: Callable[[], float]
    rng: random.Random
    unlit: QTimer

    if TYPE_CHECKING:
        def lively(self) -> bool: ...
        def tint(self, team: str) -> str: ...
        def colour_of(self, n: Node) -> str: ...
        def tie(self, a: str, b: str, kind: str, alpha: float) -> Link: ...
        def redraw(self) -> None: ...
        def wake(self, physics: bool = True) -> None: ...
        def world(self, p: QPainter) -> None: ...
        def to_screen(self, x: float, y: float) -> QPointF: ...
        def to_world(self, point: QPointF) -> tuple[float, float]: ...
        def view_height(self) -> float: ...
        def width(self) -> int: ...
        def aura_rect(self, n: Node) -> QRect: ...

    def clear_flights(self) -> None:
        """Nothing in the air: at the start, and when the motion setting goes to calm or none."""
        self.flights: list[Flight] = []
        self.user_shots: list[UserShot] = []  # user-sent smoke-wave projectile shots
        self.smoke: list[SmokePuff] = []  # billowing smoke waves & embers behind UserShots
        self.ripples: list[tuple[str, float, str]] = []  # receiver, when, colour
        self.space_rings: list[SpaceRing] = []  # lifecycle halo rings (spawn, leave, needs ping, team join)
        self._last_flight_rects: list[QRect] = []  # previous frame's dirty rects to avoid particle smears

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
        kind = "you" if YOU in (a, b) else "lead" if nodes[a].lead or nodes[b].lead else "bus"
        link = self.tie(a, b, kind, 0.15)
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
        if you is not None and you.gone is None:
            ox, oy = you.x, you.y
            link = self.tie(YOU, target.key, "you", 0.12)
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

    def step_flights(self, now: float, dt: float) -> None:
        """One frame of all that flies: moved on, landed, and what is over let go."""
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

    def draw_rings(self, p: QPainter, now: float, clip_world: QRectF | None = None) -> None:
        """The landing ripples and the halo rings, in the world's coordinates."""
        nodes = self.space.nodes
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
