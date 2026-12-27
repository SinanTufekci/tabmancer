"""What flies in the space (graphspace): messages between dots, your own shots, a burst's sparks, and the halo rings:
thin and crisp all of it, nothing that lights the ground behind a dot or a team.

A message goes along the link of its two dots, as a comet in its sender's colour. One between two teams (or a lone
session and a member) makes no link, which would pull the two together: it lights the link that stands there, or
goes over a bridge of its own that fades after it, as a letter that comes into its receiver's colour on the way.
Yours is made of squares (spacepixels): your dot goes to pieces, they put a small picture together over the
receiver's head and drop into it. An answer to its question is a tick that drops into the question's bubble
(answer). Yours are drawn over everything, words too (draw_yours). A receiver out of the open sky, or under a panel:
the picture stands at the sky's edge nearest to it and drops its way.
That is so with TABMANCER_FLOW=0, and for answers with motion reduced or special ones off; else all of yours are bodies
of squares too, and pixelown has how each goes (goes, mark_of, unwound).
Mail nobody read yet stays as a small letter at its dot (set_mail), in every motion setting. Calm: nothing
travels: the way of a message lights and its receiver has a still ring for a moment, your picture comes up over the
head and drops in; no motion: nothing.

Flights is GraphSpace's part for it: launching (send, shoot_to_session, the _spawn_ effects), stepping them each
frame (step_flights), where they are on the screen (flight_rects) and drawing them (draw_rings under the dots,
draw_flights over them). The space gives it its nodes and links, its camera and its clock.
"""

from __future__ import annotations

import functools
import itertools
import math
import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING, NamedTuple

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)

from . import faces, flowing, jobgear, look, pixelflow, pixelheads, pixelown, poses, reacts, spacepixels
from .paint import clamp, ease_out, mixed, tinted
from .pixelflow import weighs
from .spacemessages import Spoken, pair, yours
from .teamgraph import (
    GLOW_SECONDS,
    LIT_SECONDS,
    RIPPLE_SECONDS,
    YOU,
    in_out,
)

if TYPE_CHECKING:
    from .graphspace import Bubble, Camera, Link, Node, Space

WINDUP = 0.12  # seconds the sender's ring draws in before its message leaves
JOIN = 0.6  # a message between the same two this soon after the last joins it: one comet, thicker
IN_AIR = 12  # messages in flight at the most: past it a link only lights
TAIL = 0.42  # of its way: how long a comet's tail is
SOAK = 0.28  # seconds the tail takes to run into the receiver
WAY_POINTS = 24  # a way is this many straight pieces
BRIDGE_IN = 0.25  # seconds a bridge takes to come...
BRIDGE_FADE = 1.4  # ...and to fade once its message is there
SHOT_ECHO = 600.0  # seconds: a prompt sent from here flew at once; its session's own word of it, by then, does not
YOURS_IN_AIR = 24  # yours at the most, all receivers together; and to one head, those that wait for their turn:
YOURS_WAIT = 2
YOURS_GAP = 0.75  # seconds between two to one head: the picture before has dropped in as the next one's squares come
TOLD_FOR = 1.15  # seconds a bubble says your answer, then it folds into its head
FOLDS = 0.28
LOOKS = 0.35  # seconds before a message is there its receiver looks at it...
GLAD = 0.40  # ...and after it, a short glad blink
LETTER = 5.8  # half as wide as a letter is, in world units (never under LETTER_LEAST pixels)
LETTER_LEAST = 4.2

Point = tuple[float, float]


class Letters(NamedTuple):
    """Seconds since a message was there (under 0: until it is) and where it comes from; the same for one sent."""

    came: float = 99.0
    way: Point = (0.0, 0.0)
    went: float = 99.0
    out: Point = (0.0, 0.0)


NO_LETTERS = Letters()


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
    colour: str
    size: float
    wobble_amp: float
    wobble_freq: float
    wobble_phase: float
    trail: list[tuple[float, float]] = field(default_factory=list)


@dataclass
class Flight:
    a: str
    b: str
    colour: str
    start: float
    seconds: float
    motes: list[StreamMote] = field(default_factory=list)
    to: str = ""  # the colour it comes into on its way (between two teams)
    letter: bool = False  # between two teams, or a lone session and a member
    weight: int = 1  # how many messages it is
    landed: bool = False
    way: list[Point] = field(default_factory=list)  # as of the last frame, with where its tail and head are on it
    tail: float = 0.0
    head: float = 0.0
    into: float = 1.0  # where its receiver's ring is on it

    @property
    def lands(self) -> float:
        return self.start + self.seconds

    @property
    def size(self) -> float:
        return min(1.9, 1.0 + 0.22 * (self.weight - 1))


class Passing(NamedTuple):
    """The way between two that no link ties, as _link_path takes one."""

    a: str
    b: str
    kind: str = "cross"


@dataclass
class Still:
    """Calm motion's message: its way and its receiver lit for a moment, nothing moving."""

    a: str
    b: str
    colour: str
    until: float


def on_way(way: list[Point], u: float) -> tuple[float, float, float, float]:
    """A place u (0 to 1) along a way, and the way it goes there (a unit step)."""
    at = clamp(u) * (len(way) - 1)
    i = min(int(at), len(way) - 2)
    (x0, y0), (x1, y1) = way[i], way[i + 1]
    dx, dy = x1 - x0, y1 - y0
    long = max(1e-4, math.hypot(dx, dy))
    return x0 + dx * (at - i), y0 + dy * (at - i), dx / long, dy / long


def way_long(way: list[Point]) -> float:
    return max(1.0, sum(math.dist(a, b) for a, b in itertools.pairwise(way)))


def _draw_letter(p: QPainter, spot: QPointF, half: float, colour: str, alpha: float, tilt: float = 0.0) -> None:
    """A small closed letter in a team's colour."""
    if alpha <= 2:
        return
    p.save()
    p.translate(spot)
    p.rotate(tilt)
    tall = half * 0.7
    box = QRectF(-half, -tall, 2 * half, 2 * tall)
    p.setPen(QPen(tinted(look.GROUND, alpha), half * 0.42))
    p.setBrush(tinted(mixed(colour, "#ffffff", 0.72).name(), alpha))
    p.drawRoundedRect(box, half * 0.22, half * 0.22)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(box, half * 0.22, half * 0.22)
    p.setPen(QPen(tinted(mixed(colour, look.GROUND, 0.25).name(), alpha), half * 0.24, Qt.PenStyle.SolidLine,
                  Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPolyline(QPolygonF([QPointF(-half * 0.82, -tall * 0.62), QPointF(0, tall * 0.22),
                              QPointF(half * 0.82, -tall * 0.62)]))
    p.restore()


@dataclass
class UserShot:
    """Something of yours on its way to a session: a message, an answer to its question, a permission given or
    refused."""

    a: str
    b: str
    start: float
    picture: tuple[str, ...]
    seed: int
    kind: str = ""  # "": a message; "answer", "given", "refused"
    still: bool = False  # calm motion, or a refusal: it only comes up where it stands
    ox: float = 0.0  # where it leaves from when there is no dot for you
    oy: float = 0.0
    landed: bool = False
    gone: bool = False  # its receiver is

    @property
    def cell(self) -> float:
        return spacepixels.SMALL if self.kind in ("given", "refused") else spacepixels.CELL

    @property
    def lands(self) -> float:
        return self.start + (spacepixels.CALM_LANDS if self.still else spacepixels.LANDS)

    @property
    def over(self) -> float:
        return self.lands if self.still or self.kind else self.start + spacepixels.MEETS + spacepixels.FELT


@dataclass
class Answered:
    """A question you answered: its bubble stays till your tick drops into it, says the answer for a moment, and
    folds into its head."""

    words: str  # yours, "" when they are not known
    lands: float
    folds: bool = True  # else it only goes (calm, no motion)
    says: float = TOLD_FOR  # seconds
    signed: float = 0.0  # from when after it the tick stands in it
    knocked: float = math.inf  # from when its "?" is out of it: your squares stand over it then, and drop in as the tick
    going: flowing.Going | None = None  # your answer on its way: lands is known once its own way is

    @property
    def leaves(self) -> float:
        return self.lands + self.says

    @property
    def over(self) -> float:
        """Once it has folded and its head was glad of it for a moment."""
        return self.leaves + (FOLDS + GLAD if self.folds else 0.0)


@dataclass
class SmokePuff:
    """A twinkling spark of a burst (a session opening, a letter there): a small star, no cloud round it."""

    x: float
    y: float
    vx: float
    vy: float
    r: float
    grow: float
    born: float
    life: float
    colour: str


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
    dashed: bool = False
    key: str = ""  # if non-empty, tracks the live node's (x, y) while layout settles


class Flights:
    """GraphSpace's messages in flight, your shots, bursts of sparks, and the halo rings."""

    # the space's own, which these use
    mode: str
    space: Space
    cam: Camera
    now: Callable[[], float]
    rng: random.Random
    unlit: QTimer
    watched: tuple[float, float] | None  # where Bit is on its way down, at the first reading
    bubbles: dict[str, Bubble]
    cache: tuple[QPixmap, ...] | None
    unsaid: QTimer  # calm, no motion: an answered question's bubble goes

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
        def open_sky(self) -> QRectF: ...
        def devicePixelRatioF(self) -> float: ...
        def can_move(self) -> bool: ...
        def mapToGlobal(self, spot: QPoint) -> QPoint: ...
        def update(self, *where) -> None: ...
        def _link_path(self, link: Link | Passing, a: Node, b: Node) -> QPainterPath: ...

    mail: Mapping[str, int] = MappingProxyType({})  # the dots with mail not read yet (set_mail)
    # Told of each message as it leaves (Bit's bitpet.Pet.mail): its kind ("team", "cross", "you": yours, "back": to
    # you), its sender's dot, whom it is for in words, and where it and its receiver are on the screen (None: not seen).
    on_mail: Callable[[str, str, str, Callable[[], QPoint | None], Callable[[], QPoint | None]], None] | None = None

    flows: flowing.Flows | None = None  # messages as bodies of squares, in place of the comets and of your pictures (None:
    # those of before, TABMANCER_FLOW=0)

    def clear_flights(self) -> None:
        """Nothing in the air: at the start, and when the motion setting goes to calm or none."""
        self.flows = flowing.Flows(self) if flowing.wanted() else None  # type: ignore[arg-type]
        self.talk = reacts.Talk()  # what the heads still feel of them
        self.scenes = getattr(self, "scenes", None) or pixelheads.Scenes(self)  # type: ignore[arg-type]
        self.scenes.clear()
        if self.flows is not None:
            self.flows.scenes.append(self.scenes)
            self.flows.pickers.insert(0, self.scenes.pick)
            self.flows.telling.update(pixelheads.TELLING)
        self.flights: list[Flight] = []
        self.user_shots: list[UserShot] = []  # yours, on their way or being taken in
        self.answered: dict[str, Answered] = {}  # the questions you answered whose bubbles still stand
        self.sprung: frozenset[str] = frozenset()  # the dots your squares move, YOU too: drawn anew each frame
        self.smoke: list[SmokePuff] = []  # the sparks of bursts
        self.ripples: list[tuple[str, float, str]] = []  # receiver, when, colour
        self.stills: list[Still] = []
        # Your shots flown as you sent them, their sessions not told of them yet: when each was sent.
        self._shots_owed: dict[str, list[float]] = {}
        self.space_rings: list[SpaceRing] = []  # lifecycle halo rings (spawn, leave, needs ping, team join)
        self._last_flight_rects: list[QRect] = []  # previous frame's dirty rects to avoid particle smears

    def send(self, a: str, b: str, said: Spoken | None = None) -> None:
        """A message from a to b, seen on its way; one from YOU is your shot. said: what it is."""
        nodes, now = self.space.nodes, self.now()
        if a == b or b not in nodes or nodes[b].gone is not None or self.mode == "off":
            return
        if a == YOU:
            owed = [sent for sent in self._shots_owed.pop(b, []) if sent > now - SHOT_ECHO]
            if owed[1:]:  # one word of its session is one shot's
                self._shots_owed[b] = owed[1:]
            if owed or now - self._last_user_shot.get(b, -math.inf) < 3.0:
                return  # sent from here, flown then: this is its session telling of it
            self._launch_user_shot(nodes[b], look.accent(), now, said=said)
            return
        if a not in nodes or (nodes[a].gone is not None and self.flows is None):
            return
        src, dst = nodes[a], nodes[b]
        across = YOU not in (a, b) and (src.team != dst.team or not src.team)
        colour = self.colour_of(src)
        if across or src.gone is not None:
            link = self.space.links.get(pair(a, b))
        else:
            link = self.tie(a, b, "you" if YOU in (a, b) else "lead" if src.lead or dst.lead else "bus", 0.0)
        if self.flows is not None:
            self.flow(a, b, said, now)
            return
        flying = [f for f in self.flights if not f.landed]
        if not self.lively() or (len(flying) >= IN_AIR and self.can_move()):
            if link is not None:
                link.lit_at, link.lit = now, colour
            if not self.lively():
                self.stills = [s for s in self.stills if s.until > now and (s.a, s.b) != (a, b)]
                self.stills.append(Still(a, b, colour, now + LIT_SECONDS))
                self.unlit.start(int(LIT_SECONDS * 1000) + 30)
                self.redraw()
            else:
                self.ripples.append((b, now, colour))
                self.wake(physics=False)
            self.tell_mail(a, b)
            return
        joined = next((f for f in flying if (f.a, f.b) == (a, b) and now - f.start < JOIN - WINDUP), None)
        if joined is not None:
            joined.weight += 1
            self.tell_mail(a, b, joined)
            return
        self.flights = [f for f in self.flights if f.lands + GLOW_SECONDS > now]  # none pile up out of sight
        length = math.hypot(src.x - dst.x, src.y - dst.y) * self.cam.s
        seconds = max(0.75, min(1.7 if across else 1.35, 0.56 + length / (620.0 if across else 760.0)))
        motes: list[StreamMote] = []
        for i in range(9 if across else 7):
            delay = 0.03 + i * 0.026 + self.rng.uniform(0.0, 0.012)
            motes.append(StreamMote(
                delay=delay, dur=seconds,  # behind the head all the way
                lane=self.rng.uniform(3.0, 8.5) * (1 if i % 2 else -1),
                colour=mixed(colour, "#ffffff", self.rng.uniform(0.25, 0.6)).name(),
                size=self.rng.uniform(0.95, 1.75),
                wobble_amp=self.rng.uniform(0.6, 1.6), wobble_freq=self.rng.uniform(9.0, 13.0),
                wobble_phase=self.rng.uniform(0.0, 2.0 * math.pi),
            ))
        self.flights.append(Flight(a, b, colour, now + WINDUP, seconds, motes,
                                   to=self.colour_of(dst) if across else "", letter=across))
        self.tell_mail(a, b, self.flights[-1])
        self._add_ring(SpaceRing(src.x, src.y, src.radius + 9.0, src.radius + 1.0, now, WINDUP + 0.04, colour,
                                 width=1.5, alpha=190.0, key=a))
        self._add_ring(SpaceRing(src.x, src.y, src.radius + 1.0, src.radius + 8.0, now + WINDUP, 0.30, colour,
                                 width=1.1, alpha=140.0, key=a))
        self.wake(physics=False)

    def flow(self, a: str, b: str, said: Spoken | None, now: float) -> None:
        """A message as a body of squares: seen where the space is, else only told of."""
        going = self.flows.send(a, b, said, now) if self.flows is not None and self.can_move() else None
        if going is not None and not self.lively():
            self.put_out()
        self.tell_mail(a, b, going)
        self.wake(physics=False)

    def put_out(self) -> None:
        """Calm: a lit link and a still body go back to nothing, each in its time."""
        rests = self.flows.rests(self.now()) if self.flows is not None else None
        if rests is not None:
            self.unlit.start(int(rests * 1000) + 30)
        self.redraw()

    def tell_mail(self, a: str, b: str, flying: Flight | UserShot | flowing.Going | None = None) -> None:
        """A message leaving, for whoever listens (on_mail)."""
        nodes = self.space.nodes
        if self.on_mail is None or b not in nodes:
            return
        src, dst = nodes.get(a), nodes[b]
        kind = "you" if a == YOU else "back" if b == YOU else "cross" if (
            src is None or not src.team or src.team != dst.team) else "team"

        def on_screen(x: float, y: float) -> QPoint | None:
            return self.mapToGlobal(self.to_screen(x, y).toPoint()) if self.can_move() else None

        def there() -> QPoint | None:
            n = nodes.get(b)
            return on_screen(n.x, n.y) if n is not None else None

        def where() -> QPoint | None:
            if flying is None or flying.landed:
                return None
            if isinstance(flying, flowing.Going):
                return self.mapToGlobal(QPointF(*flying.nose).toPoint()) if flying.nose and self.can_move() else None
            if isinstance(flying, Flight):
                return on_screen(*on_way(flying.way, flying.head)[:2]) if len(flying.way) > 1 else there()
            made = self.squares_of(flying, self.now())
            return self.mapToGlobal(QPoint(round(sum(sq.x for sq in made) / len(made)),
                                           round(sum(sq.y for sq in made) / len(made)))) if made and self.can_move() else None

        self.on_mail(kind, a, (dst.team or dst.project or dst.name) if kind == "cross" else dst.name, where, there)

    def way_of(self, a: str, b: str) -> list[Point]:
        """The way from one dot to another: their link's, else the one a link between teams would go (_link_path:
        clear of the dots and words in between)."""
        src, dst = self.space.nodes.get(a), self.space.nodes.get(b)
        if src is None or dst is None:
            return []
        ends = pair(a, b)
        link = self.space.links.get(ends) or Passing(*ends)
        path = self._link_path(link, self.space.nodes[link.a], self.space.nodes[link.b])
        if path.elementCount() <= 2:  # straight
            return [(src.x, src.y), (dst.x, dst.y)]
        spots = [path.pointAtPercent(i / WAY_POINTS) for i in range(WAY_POINTS + 1)]
        way = [(spot.x(), spot.y()) for spot in spots]
        return way if link.a == a else way[::-1]

    def set_mail(self, waiting: dict[str, int]) -> None:
        """The dots with mail not read yet (a dot's key: how many): a small letter at each until it is read."""
        if waiting == self.mail:
            return
        before, self.mail = self.mail, dict(waiting)
        self.cache = None  # it is in the still picture
        now = self.now()
        for key in before.keys() | waiting.keys():
            n = self.space.nodes.get(key)
            if n is None or before.get(key, 0) == waiting.get(key, 0):
                continue
            self.update(self.mail_rect(n))
            if self.scenes.on:  # they stand in a stack beside it
                continue
            if key not in waiting and n.gone is None and n.live and self.lively() and self.can_move():  # read
                x, y = self.mail_spot(n)
                colour = self.colour_of(n)
                self._emit_burst_particles(x, y, now, (colour, "#ffffff"), embers=5, speed=(12.0, 26.0),
                                           ember_life=(0.28, 0.46))
                self.wake(physics=False)

    def mail_spot(self, n: Node) -> Point:
        """Over its dot to the left, clear of what it wears: its open light is on the right."""
        reach = n.radius + 2.0  # beside its context's bar
        x, y = jobgear.ASIDE.get(faces.wearing(n.key, n.lead), (0.0, 0.0))
        return n.x - reach * 0.8 - 3.5 + x, n.y - reach * 0.8 - 1.5 + y

    def mail_rect(self, n: Node) -> QRect:
        spot, reach = self.to_screen(*self.mail_spot(n)), 2.6 * self.letter_half() * self.cam.s + 4
        return QRectF(spot.x() - reach, spot.y() - reach, 2 * reach, 2 * reach).toAlignedRect()

    def letter_half(self) -> float:
        return max(LETTER, LETTER_LEAST / max(0.05, self.cam.s))

    def shoot_to_many(self, sessions: list[str], colour: str = "", words: str = "") -> None:
        """One message of yours to all of these at once; those that are not on the map do not count."""
        here = {n.session for n in self.space.alive()}
        there = [session_id for session_id in dict.fromkeys(sessions) if session_id and session_id in here]
        for nth, session_id in enumerate(there):
            self.shoot_to_session(session_id, colour, words, len(there), nth)

    def shoot_to_session(self, session_id: str, colour: str = "", words: str = "", many: int = 1, nth: int = 0) -> bool:
        """Your message to a session, sent from here: it leaves at once. `colour`: its link's when many fly already;
        words: how it goes is told from them (pixelown), and nothing of them is kept."""
        if not session_id or self.mode == "off":
            return False
        target = next((n for n in self.space.alive() if n.session == session_id), None)
        if target is None:
            return False
        now = self.now()
        self._last_user_shot[target.key] = now
        self._shots_owed.setdefault(target.key, []).append(now)
        self._launch_user_shot(target, colour or look.accent(), now, said=yours(target.key, words, many, nth))
        return True

    def _launch_user_shot(self, target: Node, colour: str, now: float, kind: str = "",
                          said: Spoken | None = None) -> UserShot | None:
        """Yours to a dot (UserShot.kind): None when it is not seen on its way, and only its link lights (colour)."""
        you = self.space.nodes.get(YOU)
        if you is not None and you.gone is None:
            ox, oy = you.x, you.y
            link = self.tie(YOU, target.key, "you", 0.12) if not kind else None
        else:
            ox, oy = self.to_world(QPointF(self.width() / 2.0, max(24.0, self.view_height() - 28.0)))
            link = None
        if self.flows is not None and not kind:
            self.flow(YOU, target.key, said, now)
            return None
        ours = [shot for shot in self.user_shots if shot.b == target.key]
        waiting = [shot for shot in ours if shot.start > now]
        if (not self.can_move() or len(waiting) >= YOURS_WAIT
                or sum(1 for shot in self.user_shots if not shot.landed) >= YOURS_IN_AIR):
            if link is not None:  # out of sight, or many at once: none pile up
                link.lit_at, link.lit = now, colour
            if not kind:
                self.tell_mail(YOU, target.key)
            self.wake(physics=False)
            return None
        start = max([now, *(shot.start + YOURS_GAP for shot in ours)])  # one after the other over one head
        if kind:
            picture = spacepixels.CROSS if kind == "refused" else spacepixels.TICK
        else:
            picture = spacepixels.TURNS[self.turn % len(spacepixels.TURNS)]
            self.turn += 1
        shot = UserShot(YOU, target.key, start, picture, self.rng.randrange(1 << 30), kind,
                        kind == "refused" or not self.lively(), ox, oy)
        self.user_shots.append(shot)
        self.spring(now)
        if not kind:
            self.tell_mail(YOU, target.key, shot)
        self.wake(physics=False)
        return shot

    turn = 0  # which picture your next message is

    def answer(self, key: str, kind: str, words: str = "") -> None:
        """You answered a session's question ("answer", in these words), gave it a permission ("given") or refused it
        ("refused")."""
        n, now = self.space.nodes.get(key), self.now()
        if n is None or n.gone is not None:
            return
        going = self.goes(key, kind, words, now) if kind != "refused" else None
        if going is not None:
            if kind == "answer" and key in self.bubbles:
                self.answered[key] = Answered(words, math.inf, says=pixelown.SAYS, signed=0.12, going=going)
            self.redraw()
            return
        shot = self._launch_user_shot(n, look.accent(), now, kind) if self.mode != "off" else None
        if kind != "answer" or key not in self.bubbles or not self.can_move():
            return
        said = self.answered[key] = Answered(words, now if shot is None else shot.lands, self.lively())
        if not self.lively():
            self.unsaid.start(int((said.over - now) * 1000) + 30)
        self.redraw()

    def goes(self, key: str, kind: str, words: str, now: float) -> flowing.Going | None:
        """Your answer or your OK as a body of squares; None: a tick as before (calm, those turned off, no room)."""
        if self.flows is None or not self.can_move() or not self.lively() or not flowing.specials_on():
            return None
        return self.flows.send(YOU, key, Spoken(YOU, key, "own", weighs(len(words)), own="answer" if kind == "answer" else "ok"), now)

    def answers_come(self, now: float) -> None:
        """When each of your answers drops into its bubble, as soon as its own way is known; from then the bubble says it."""
        for said in self.answered.values():
            if (going := said.going) is None:
                continue
            if going.flow is not None and going.broken is None:
                said.lands, said.knocked = going.flow.lands + pixelown.DROPS, going.flow.lands - pixelown.KNOCKS
            elif self.flows is None or going not in self.flows.going:  # it was not seen on its way
                said.lands = min(said.lands, now)
            if now >= said.lands:
                said.going, self.cache = None, None

    def mark_of(self, g: flowing.Going) -> Point | None:
        """The place of its own a message of yours goes by, from its receiver's middle on the screen: the top of the
        bubble it answers, the bar before one that waited, where one word to several opens."""
        n = self.space.nodes[g.b]
        spot, r = self.to_screen(n.x, n.y), n.radius * self.cam.s
        if g.special == "own.answer" and (bubble := self.bubbles.get(g.b)) is not None:
            return bubble.box.left() + 10.0 - spot.x(), bubble.box.top() - 4.0 - spot.y()
        if g.special == "own.ok":  # clear of the words under it
            way = self.way_of(g.a, g.b)
            words = self.scenes.stage.words(g.b)
            if len(way) < 2 or words is None:
                return None
            line, far = pixelflow.Line(pixelown.rounded([(q.x(), q.y()) for q in (self.to_screen(x, y) for x, y in way)])), r + pixelown.BEFORE
            left, top, right, bottom = words
            while far < line.long - 40:
                x, y = line.at(line.long - far)[:2]
                if not (left - 16 < x < right + 16 and top - 16 < y < bottom + 16):
                    break
                far += 3
            return x - spot.x(), y - spot.y()
        if g.special.startswith("own.many"):
            you = self.space.nodes.get(YOU)
            heads = [(at.x(), at.y(), o.radius * self.cam.s) for e in self.flows.going if e.turn == g.turn
                     and (o := self.space.nodes.get(e.b)) is not None for at in (self.to_screen(o.x, o.y),)]
            foot = QPointF(self.width() / 2, max(24.0, self.view_height() - 28.0)) if you is None else self.to_screen(you.x, you.y)
            x, y = pixelown.burst_spot((foot.x(), foot.y()), heads)
            return x - spot.x(), y - spot.y()
        return None

    def unwound(self, now: float) -> list[pixelflow.Flow]:
        """The messages your ring is in pieces for."""
        return [] if self.flows is None else [flow for g, flow in self.flows.moving() if g.a == YOU and pixelown.apart(flow, now)]

    def draw_unwound(self, p: QPainter, n: Node, flows: list[pixelflow.Flow], now: float) -> None:
        """You while your ring is in pieces."""
        spot, scale = self.to_screen(n.x, n.y), self.flows.size()
        squares, middle = pixelown.ring_of(flows, (spot.x(), spot.y()), n.radius * self.cam.s, now, scale)
        faces.you(p, QPointF(n.x, n.y), n.radius, 255.0 * n.shade, ring=False, middle=middle)
        pixelflow.paint(p, squares)

    def spring(self, now: float) -> None:
        """The dots your squares move are drawn anew each frame, the rest stay as they stand. All of them till the last
        one is still: the still picture is made again for each change, and never in the middle of a flight."""
        moved: set[str] = set()
        if self.lively():
            if self.unwound(now):
                moved.add(YOU)
            for shot in self.user_shots:
                if shot.still:
                    continue
                if now < shot.start + 1.0:
                    moved.add(YOU)
                n = self.space.nodes.get(shot.b)
                if not shot.kind and n is not None and n.live and now < shot.over:
                    moved.add(shot.b)
        if moved:
            moved |= self.sprung
        if moved != self.sprung:
            for n in (self.space.nodes.get(key) for key in moved | self.sprung):
                if n is not None:
                    self.update(self.aura_rect(n))
            self.sprung = frozenset(moved)
            self.cache = None

    def felt(self, key: str, now: float) -> spacepixels.Felt:
        """What a dot does of your message: its size, its squash, its smile."""
        if key == YOU:
            size = min((spacepixels.yours(now - shot.start) for shot in self.user_shots if shot.start <= now and not shot.still), default=1.0)
            return spacepixels.Felt(size)
        ours = [shot.start for shot in self.user_shots if shot.b == key and shot.start <= now and not shot.kind and not shot.still]
        out = [spacepixels.felt(now - start) for start in ours]
        return max(out, key=lambda f: abs(f.big - 1.0) + abs(f.tall - 1.0) + f.smile, default=spacepixels.Felt())

    def picture_at(self, shot: UserShot) -> tuple[Point, Point]:
        """Where a picture of yours stands and what it drops into, on the screen: over its head (over the bubble it
        answers, or one that is in its way), inside the open sky, never on the head itself."""
        n = self.space.nodes[shot.b]
        spot, r = self.to_screen(n.x, n.y), n.radius * self.cam.s
        half = spacepixels.high(shot.picture, shot.cell) / 2
        x, y, into = spot.x(), spot.y() - r - (27.0 if n.lead else 17.0) - half, (spot.x(), spot.y() - 0.1 * r)
        bubble = self.bubbles.get(shot.b)
        if bubble is not None and shot.kind == "answer":
            x, y = bubble.box.center().x(), bubble.box.top() - 9.0 - half
            into = bubble.box.center().x(), bubble.box.center().y()
        elif bubble is not None and bubble.box.adjusted(-half, -half, half, half).contains(QPointF(x, y)):
            y = bubble.box.top() - 9.0 - half
        sky = self.open_sky()
        room = half + 4.0
        at_x = min(max(x, sky.left() + room), max(sky.left() + room, sky.right() - room))
        at_y = min(max(y, sky.top() + room), max(sky.top() + room, sky.bottom() - room))
        if (at_x, at_y) != (x, y) and math.hypot(at_x - spot.x(), at_y - spot.y()) < r + half + 6.0:  # no room over it
            at_x = spot.x() + (r + half + 12.0) * (1.0 if spot.x() < sky.center().x() else -1.0)
        return (at_x, at_y), into

    def squares_of(self, shot: UserShot, now: float) -> list[spacepixels.Square]:
        """Its squares on the screen now."""
        if shot.b not in self.space.nodes:
            return []
        over, into = self.picture_at(shot)
        t = now - shot.start
        if shot.still:
            return spacepixels.standing(t, shot.picture, over, None if shot.kind == "refused" else into, cell=shot.cell)
        src = self.space.nodes.get(shot.a)
        you = self.to_screen(src.x, src.y) if src is not None and src.gone is None else self.to_screen(shot.ox, shot.oy)
        part = None
        if any(other is not shot and abs(other.start - shot.start) < 0.1 for other in self.user_shots):  # to several
            part = math.atan2(over[1] - you.y(), over[0] - you.x()) / math.tau, 0.3
        return spacepixels.squares(t, shot.picture, shot.seed, (you.x(), you.y()), over, into, cell=shot.cell, part=part)

    @staticmethod
    def rim(n: Node | None) -> float:
        """How far from a dot's middle what flies leaves it and comes to it: its state's ring, your own rim."""
        if n is None or n.gone is not None:
            return 0.0
        return n.radius + 2.0 if n.key == YOU else faces.ring_at(n.radius, n.cli)

    def rims(self, f: Flight) -> tuple[float, float]:
        """Where on its way it leaves its sender's ring and where it comes to its receiver's (0 to 1): never over a
        face, a letter's corners neither."""
        long, ends = way_long(f.way), [self.space.nodes.get(key) for key in (f.a, f.b)]
        half = self.letter_half() * min(1.35, f.size) * 1.3 if f.letter else 0.0
        out, into = (max(self.rim(n), n.radius + half if n is not None else 0.0) for n in ends)
        return min(0.4, out / long), 1.0 - min(0.4, into / long)

    def between(self, f: Flight) -> list[Point]:
        """Its way from ring to ring."""
        out, into = self.rims(f)
        return [on_way(f.way, out + (into - out) * i / WAY_POINTS)[:2] for i in range(WAY_POINTS + 1)]

    def glow_room(self, f: Flight, x: float, y: float) -> float:
        """How large a glow at this spot can be and not light up the ring of either end."""
        ends = (self.space.nodes.get(key) for key in (f.a, f.b))
        return max(0.0, min((math.dist((x, y), (n.x, n.y)) - self.rim(n) for n in ends if n is not None), default=99.0))

    def gaze_of(self, key: str, now: float) -> tuple[float, float, float] | None:
        """Where a head looks for a message of its own, and how glad it is: a unit step from it toward the nearest one
        coming in, and 0 to 1 and back once it is there; up at the squares of yours; else toward Bit coming down, the
        awake ones (watch). None: nothing comes, or nobody is in to look."""
        n = self.space.nodes.get(key)
        if n is None or key == YOU or not n.live or n.gone is not None or not self.lively():
            return None
        coming = [(f.lands, f.way, f.head) for f in self.flights if f.b == key and f.way]
        coming = [c for c in coming if -LOOKS <= now - c[0] < GLAD]
        flows = [] if self.flows is None else [(flow.lands, g.nose, flow.whence) for g, flow in self.flows.moving()
                                               if g.b == key and -LOOKS <= now - flow.lands < GLAD]
        said = self.answered.get(key)
        if said is not None and said.folds and now >= said.leaves + FOLDS / 2:  # your answer is in
            return 0.0, -1.0, 1.0
        for shot in self.user_shots:
            t = now - shot.start
            if shot.b != key or shot.still or not 0.3 < t < spacepixels.MEETS + 1.0:
                continue
            if t >= spacepixels.MEETS:
                if shot.kind:
                    continue
                return 0.0, -1.0, 1.0
            you = self.space.nodes.get(YOU)
            x, y = 0.3 * ((you.x if you is not None else shot.ox) - n.x) * self.cam.s if t < 0.8 else 0.0, -60.0
            far = math.hypot(x, y)
            return x / far, y / far, 0.0
        if flows:
            lands, nose, whence = min(flows, key=lambda c: abs(now - c[0]))
            spot = self.to_screen(n.x, n.y)
            if nose is not None and now < lands:
                x, y = nose[0] - spot.x(), nose[1] - spot.y()
                far = max(1e-4, math.hypot(x, y))
                return x / far, y / far, 0.0
            return *whence, math.sin(math.pi * clamp((now - lands) / GLAD))
        if not coming:
            if self.watched is None or n.state not in faces.ALIVE:
                return None
            far = max(1e-4, math.hypot(self.watched[0] - n.x, self.watched[1] - n.y))
            return (self.watched[0] - n.x) / far, (self.watched[1] - n.y) / far, 0.0
        lands, way, head = min(coming, key=lambda c: abs(now - c[0]))
        x, y, *_ = on_way(way, min(head, 0.9))  # there: it still looks where it came from
        far = max(1e-4, math.hypot(x - n.x, y - n.y))
        return (x - n.x) / far, (y - n.y) / far, math.sin(math.pi * clamp((now - lands) / GLAD))

    def letters_of(self, key: str, now: float) -> Letters:
        """The message coming to a head or just there, and the one it sends, while it holds itself for them (poses)."""
        if not self.flights and (self.flows is None or not self.flows.going):
            return NO_LETTERS
        came, way, went, out = NO_LETTERS
        n = self.space.nodes.get(key)
        if n is None or key == YOU or not n.live or not self.lively():
            return NO_LETTERS
        for f in self.flights:
            if not f.way:
                continue
            if f.b == key and -poses.COMES < now - f.lands < poses.FELT and abs(now - f.lands) < abs(came):
                x, y, *_ = on_way(f.way, min(f.head, 0.9))  # there: it still knows where it came from
                far = max(1e-4, math.hypot(x - n.x, y - n.y))
                came, way = now - f.lands, ((x - n.x) / far, (y - n.y) / far)
            if f.a == key and -poses.LEAVES < now - f.start < poses.SENT and abs(now - f.start) < abs(went):
                x, y, *_ = on_way(f.way, max(f.head, 0.1))
                far = max(1e-4, math.hypot(x - n.x, y - n.y))
                went, out = now - f.start, ((x - n.x) / far, (y - n.y) / far)
        for g, flow in self.flows.moving() if self.flows is not None else ():
            if g.b == key and -poses.COMES < now - flow.lands < poses.FELT and abs(now - flow.lands) < abs(came):
                came, way = now - flow.lands, flow.whence
            if g.a == key and -poses.LEAVES < now - flow.leaves < poses.SENT and abs(now - flow.leaves) < abs(went):
                went, out = now - flow.leaves, flow.toward
        return Letters(came, way, went, out) if min(came, went) < 99.0 else NO_LETTERS

    def _add_ring(self, ring: SpaceRing) -> None:
        if len(self.space_rings) < 48:
            self.space_rings.append(ring)

    def _add_smoke(self, puff: SmokePuff) -> None:
        if len(self.smoke) < 160:
            self.smoke.append(puff)

    def _emit_burst_particles(self, x: float, y: float, now: float, colours: tuple[str, ...], *,
                              embers: int, speed: tuple[float, float], ember_life: tuple[float, float],
                              upward_vy: float = 0.0, rim: float = 2.0) -> None:
        """Sparks that go out from a spot, or from the ring round it (`rim`): none over a face."""
        for i in range(embers):
            ang = (2.0 * math.pi * i / max(1, embers)) + self.rng.uniform(-0.35, 0.35)
            spd = self.rng.uniform(*speed)
            self._add_smoke(SmokePuff(
                x + math.cos(ang) * rim, y + math.sin(ang) * rim,
                math.cos(ang) * spd, math.sin(ang) * spd + upward_vy,
                r=self.rng.uniform(0.95, 1.55), grow=-0.35,
                born=now, life=self.rng.uniform(*ember_life),
                colour=colours[i % len(colours)]
            ))

    def _spawn_arrival_fx(self, node: Node, now: float, *, resumed: bool = False) -> None:
        """Luminous warp-in bloom + stardust burst when a live session opens or resumes."""
        col = self.colour_of(node)
        bright = mixed(col, "#ffffff", 0.52).name()
        r = node.radius
        self._add_ring(SpaceRing(
            node.x, node.y, r * 0.35, r + 22.0, now, 0.62,
            col, width=1.8, alpha=215.0, key=node.key,
        ))
        self._add_ring(SpaceRing(
            node.x, node.y, r * 0.55, r + 14.0, now + 0.08, 0.46,
            bright, width=1.3, alpha=210.0, key=node.key,
        ))
        self._emit_burst_particles(
            node.x, node.y, now, (bright, col, "#f4b962"),
            embers=5 if resumed else 6,
            speed=(16.0, 34.0), ember_life=(0.36, 0.56), rim=self.rim(node),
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
                muted, width=1.4, alpha=165.0, key="",
            ))
        self._emit_burst_particles(
            node.x, node.y, now, (muted, col, look.MUTED),
            embers=4,
            speed=(8.0, 18.0), ember_life=(0.34, 0.52), upward_vy=-6.0,
        )

    def _spawn_needs_ping(self, node: Node, now: float) -> None:
        """Dual-wave red radar beckon when a live session transitions to needs-you."""
        r = node.radius
        bright_red = mixed(look.RED, "#ffffff", 0.38).name()
        self._add_ring(SpaceRing(
            node.x, node.y, r + 1.5, r + 25.0, now, 0.72,
            look.RED, width=1.9, alpha=230.0, key=node.key,
        ))
        self._add_ring(SpaceRing(
            node.x, node.y, r + 1.5, r + 17.0, now + 0.16, 0.52,
            bright_red, width=1.3, alpha=205.0, key=node.key,
        ))
        self._emit_burst_particles(
            node.x, node.y, now, (bright_red, look.RED),
            embers=4,
            speed=(18.0, 32.0), ember_life=(0.30, 0.44), rim=self.rim(node),
        )

    def _spawn_active_pulse(self, node: Node, state: str, now: float) -> None:
        """Crisp blue/cyan ignition ring when a session starts working or a background command."""
        col = look.CYAN if state == "aside" else look.BLUE
        r = node.radius
        self._add_ring(SpaceRing(
            node.x, node.y, r + 1.0, r + 16.0, now, 0.50,
            col, width=1.6, alpha=190.0, dashed=(state == "aside"), key=node.key,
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
            col, width=1.8, alpha=215.0, key=node.key,
        ))
        self._emit_burst_particles(
            node.x, node.y, now, (bright, col),
            embers=5,
            speed=(14.0, 28.0), ember_life=(0.34, 0.52), rim=self.rim(node),
        )

    @staticmethod
    def flight_after(f: Flight) -> float:
        """Seconds a message is kept once it is there."""
        return max(GLOW_SECONDS, BRIDGE_FADE) if f.letter else GLOW_SECONDS

    def flying(self, now: float) -> bool:
        """A message on its way, yours too, a burst's sparks, a glowing link, or a ripple."""
        return (
            any(f.lands + self.flight_after(f) > now for f in self.flights)
            or (self.flows is not None and (self.flows.busy() or bool(self.talk.heads(now)) or bool(self.scenes.heads(now))))
            or bool(self.user_shots)  # one frame more lets go those that were over while nobody looked
            or (self.lively() and bool(self.answered))
            or any(now - sp.born < sp.life for sp in self.smoke)
            or any(now - t < RIPPLE_SECONDS for _, t, _ in self.ripples)
            or any(sr.born + sr.life > now for sr in self.space_rings)
            or (self.lively() and any(0.0 <= now - link.lit_at < GLOW_SECONDS for link in self.space.links.values()))
        )

    def step_flights(self, now: float, dt: float) -> None:
        """One frame of all that flies: moved on, landed, and what is over let go."""
        for f in self.flights:
            f.way = self.way_of(f.a, f.b)
            if not f.way:
                f.landed = True
                continue
            out, f.into = self.rims(f)
            f.head = out + (f.into - out) * in_out(clamp((now - f.start) / f.seconds))
            f.tail = max(out, f.head - TAIL)
            f.tail += (f.into - f.tail) * ease_out(clamp((now - f.lands) / SOAK))
            for m in f.motes:
                mt = (now - (f.start + m.delay)) / max(1e-4, m.dur)
                if 0.0 <= mt < 1.0:
                    u = in_out(mt)
                    x, y, tx, ty = on_way(f.way, out + (f.into - out) * u)
                    off = math.sin(u * math.pi) * (m.lane + math.sin(u * m.wobble_freq + m.wobble_phase) * m.wobble_amp)
                    m.trail.append((x - ty * off, y + tx * off))
                    if len(m.trail) > 8:
                        m.trail.pop(0)
                elif mt >= 1.0 and m.trail:
                    m.trail.pop(0)
            if f.lands <= now and not f.landed:
                f.landed = True
                self._land(f)
        for shot in self.user_shots:
            n = self.space.nodes.get(shot.b)
            shot.gone = n is None or n.gone is not None
            if now >= shot.lands and not shot.landed:
                shot.landed = True
                if shot.kind == "answer":
                    self.cache = None  # its bubble says the answer from here
        self.let_go(now)
        if self.flows is not None:
            self.flows.step(now)
            self.talk.note(self.flows.going)
            self.talk.step(now)
        self.answers_come(now)
        drag = math.exp(-dt * 2.1)
        for sp in self.smoke:
            sp.x += sp.vx * dt
            sp.y += sp.vy * dt
            sp.vx *= drag
            sp.vy *= drag
        for sr in self.space_rings:
            if sr.key:
                n = self.space.nodes.get(sr.key)
                if n is not None:
                    sr.x, sr.y = n.x, n.y
        self.flights = [f for f in self.flights if f.lands + self.flight_after(f) > now]
        self.user_shots = [s for s in self.user_shots if not s.gone and s.over > now]
        self.spring(now)
        self.smoke = [sp for sp in self.smoke if now - sp.born < sp.life]
        self.ripples = [r for r in self.ripples if now - r[1] < RIPPLE_SECONDS]
        self.space_rings = [sr for sr in self.space_rings if sr.born + sr.life > now]

    def let_go(self, now: float) -> None:
        """The answered questions' bubbles that have had their time go; one that asks again has its new question."""
        for key, said in list(self.answered.items()):
            n = self.space.nodes.get(key)
            if now >= said.over or n is None or n.gone is not None or n.state == "asks":
                del self.answered[key]
                self.cache = None

    def _land(self, f: Flight) -> None:
        """A message there: a ring, a second one a moment later, its link glowing. At a closed session's dot, one
        quiet ring: nobody is in."""
        n, colour = self.space.nodes[f.b], f.to or f.colour
        if not n.live and n.key != YOU:
            self._add_ring(SpaceRing(n.x, n.y, n.radius + 1.5, n.radius + 9.0, f.lands, 0.7, colour, width=1.0,
                                     alpha=110.0, dashed=True, key=f.b))
            return
        self.ripples.append((f.b, f.lands, colour))
        self._add_ring(SpaceRing(n.x, n.y, n.radius * 0.5, n.radius + 14.0 * f.size, f.lands + 0.06, 0.44,
                                 mixed(colour, "#ffffff", 0.55).name(), width=1.3, alpha=210.0, key=f.b))
        if f.letter:
            self._emit_burst_particles(n.x, n.y, f.lands, (colour, "#ffffff", f.colour), embers=6,
                                       speed=(18.0, 38.0), ember_life=(0.32, 0.52), rim=self.rim(n))
        link = self.space.links.get(pair(f.a, f.b))
        if link is not None:
            link.lit_at, link.lit = f.lands, f.colour

    def bridge_left(self, f: Flight, now: float) -> float:
        """How much of a message's own bridge shows: none when a link stands there."""
        if not f.letter or pair(f.a, f.b) in self.space.links:
            return 0.0
        return clamp((now - f.start + WINDUP) / BRIDGE_IN) * clamp(1.0 - (now - f.lands) / BRIDGE_FADE)

    def flight_rects(self) -> list:
        out, s, now = [], self.cam.s, self.now()
        for f in self.flights:
            if not f.way:
                continue
            if (now < f.start - WINDUP + BRIDGE_IN or now >= f.lands) and self.bridge_left(f, now) > 0.0:
                # Its bridge comes or goes: a narrow rect for each piece of the way, not one around all of it.
                for i in range(0, len(f.way) - 1, 3):
                    ends = [self.to_screen(*spot) for spot in f.way[i:i + 4]]
                    piece = QPolygonF(ends).boundingRect()
                    out.append(piece.adjusted(-3 * s - 2, -3 * s - 2, 3 * s + 2, 3 * s + 2).toAlignedRect())
            # What moves: from its tail to its head, and its motes.
            spots = [on_way(f.way, f.tail + (f.head - f.tail) * i / 6)[:2] for i in range(7)] if f.tail < f.into else []
            spots += [spot for m in f.motes for spot in m.trail]
            if not spots:
                continue
            xs, ys = [x for x, _ in spots], [y for _, y in spots]
            reach = max(12.0 * f.size, 2.0 * self.letter_half()) * s + 6
            out.append(QRectF(self.to_screen(min(xs), min(ys)), self.to_screen(max(xs), max(ys)))
                       .adjusted(-reach, -reach, reach, reach).toAlignedRect())
        for shot in self.user_shots:
            out += [QRectF(sq.x - sq.size / 2 - 3, sq.y - sq.size / 2 - 3, sq.size + 6, sq.size + 6).toAlignedRect()
                    for sq in self.squares_of(shot, now)]
        for key in self.sprung:
            if (n := self.space.nodes.get(key)) is not None:
                out.append(self.aura_rect(n))
        for key in self.answered:
            if (bubble := self.bubbles.get(key)) is not None and (n := self.space.nodes.get(key)) is not None:
                spot = self.to_screen(n.x, n.y)
                out.append(bubble.reach().united(QRectF(spot.x() - 2, spot.y() - 2, 4, 4)).toAlignedRect())
        for key in {end for f in self.flights for end in (f.a, f.b)} | {s.b for s in self.user_shots} | self.answered.keys():
            if key in self.space.nodes and self.gaze_of(key, now) is not None or self.letters_of(key, now) is not NO_LETTERS:  # it moves
                out.append(self.aura_rect(self.space.nodes[key]))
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
        return out if self.flows is None else out + self.flows.rects()

    def draw_mail(self, p: QPainter) -> None:
        """Mail not read yet, in the world's coordinates: it stands still, so it is in the still picture."""
        if self.scenes.on:  # they stand in a stack beside it
            return
        half = self.letter_half()
        for key, many in self.mail.items():
            n = self.space.nodes.get(key)
            if n is None or n.gone is not None:
                continue
            x, y = self.mail_spot(n)
            for k in range(min(3, many) - 1, -1, -1):  # up to three on a pile
                _draw_letter(p, QPointF(x - k * half * 0.42, y - k * half * 0.42), half, self.colour_of(n), 235 * n.shade,
                             tilt=-8.0)

    def draw_rings(self, p: QPainter, now: float, clip_world: QRectF | None = None) -> None:
        """The landing ripples, the halo rings and calm motion's lit ways, in the world's coordinates."""
        nodes = self.space.nodes
        for still in self.stills:
            n = nodes.get(still.b)
            if n is None or now >= still.until:
                continue
            if pair(still.a, still.b) not in self.space.links:
                self._draw_bridge(p, self.way_of(still.a, still.b), still.colour, still.colour, 170)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(tinted(still.colour, 210), 1.5))
            p.drawEllipse(QPointF(n.x, n.y), n.radius + 5.0, n.radius + 5.0)
        for key, at, colour in self.ripples:
            n = self.space.nodes.get(key)
            if n is None or now < at:
                continue
            rad = n.radius + 16.0
            if clip_world is not None and not clip_world.intersects(QRectF(n.x - rad, n.y - rad, 2 * rad, 2 * rad)):
                continue
            e, rim = ease_out(clamp((now - at) / RIPPLE_SECONDS)), self.rim(n)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(tinted(colour, 200 * (1 - e)), 1.5))
            p.drawEllipse(QPointF(n.x, n.y), rim + (rad - rim) * e, rim + (rad - rim) * e)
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
            p.setBrush(Qt.BrushStyle.NoBrush)
            pen = QPen(tinted(sr.colour, alpha), sr.width,
                       Qt.PenStyle.DashLine if sr.dashed else Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            if sr.dashed:
                pen.setDashPattern([3.2, 3.8])
            p.setPen(pen)
            p.drawEllipse(spot, rad, rad)
        if self.flows is not None:
            self.flows.draw(p, now, over=False)

    def draw_flights(self, p: QPainter, now: float) -> None:
        self.world(p)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        # 1. Messages: a comet along its way, a letter at its head between two teams
        for f in self.flights:
            if not f.way:
                continue
            into = f.to or f.colour
            left = self.bridge_left(f, now)
            if left > 0.0:
                self._draw_bridge(p, self.between(f), f.colour, into, 120 * left)
            colour = mixed(f.colour, into, f.head).name()
            for m in f.motes:
                if len(m.trail) >= 2:
                    _draw_tapered_trail(p, m.trail, m.size * f.size, m.colour, 130)
            if f.head - f.tail < 1e-4:
                continue
            pts = [on_way(f.way, f.tail + (f.head - f.tail) * i / 12) for i in range(13)]
            fade = clamp((f.into - f.tail) / TAIL) if f.landed else 1.0  # running into its receiver
            _draw_tapered_ribbon(p, pts, 3.6 * f.size, colour, 105 * fade)
            _draw_tapered_ribbon(p, pts, 1.5 * f.size, mixed(colour, "#ffffff", 0.7).name(), 225 * fade)
            if f.landed:
                continue
            x, y, tx, _ = pts[-1]
            head = QPointF(x, y)
            _draw_glow(p, head, 1.0, min(10.5 * f.size, self.glow_room(f, x, y)), colour, 190)
            if f.letter:
                half = self.letter_half() * min(1.35, f.size)
                _draw_letter(p, head, half, colour, 255, tilt=8.0 * tx + 7.0 * math.sin(f.head * 11.0))
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#ffffff"))
                p.drawEllipse(head, 2.1 * f.size, 2.1 * f.size)
        # 2. The sparks of bursts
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
            _draw_star(p, spot, rad * 2.5, mixed(sp.colour, "#ffffff", 0.55).name(), 235 * vis, rot=age * 110.0)
        if self.flows is not None:
            self.flows.draw(p, now, over=True)

    def draw_yours(self, p: QPainter, now: float) -> None:
        """Your squares, over everything, in screen pixels."""
        if not self.user_shots:
            return
        p.save()
        p.resetTransform()
        p.setOpacity(1.0)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for shot in self.user_shots:
            spacepixels.draw(p, self.squares_of(shot, now), self.devicePixelRatioF())
        p.restore()

    @staticmethod
    def _draw_bridge(p: QPainter, way: list[Point], colour: str, into: str, alpha: float) -> None:
        """A passing way between two teams: dashed, from the one's colour into the other's."""
        if len(way) < 2 or alpha <= 2:
            return
        (x0, y0), (x1, y1) = way[0], way[-1]
        blend = QLinearGradient(QPointF(x0, y0), QPointF(x1, y1))
        blend.setColorAt(0.0, tinted(colour, alpha))
        blend.setColorAt(1.0, tinted(into, alpha))
        pen = QPen(QBrush(blend), 1.2, Qt.PenStyle.CustomDashLine, Qt.PenCapStyle.RoundCap)
        pen.setDashPattern([3.0, 4.5])
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in way]))
