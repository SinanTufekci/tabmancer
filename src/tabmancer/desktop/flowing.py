"""The space's messages as bodies of squares (pixelflow): which are on their way now, whose turn it is, and where they
are on the map as it stands. Flights (spaceflights) hands each message on to it, steps it, and has it drawn: under the
heads and over them, never over names. With TABMANCER_FLOW=0 the space's comets and pictures of before are there again.

A path is worked out while its speaker draws breath, a few in a frame, so many at once hold no frame up. With motion
reduced a message is one still body for a moment."""

from __future__ import annotations

import itertools
import os
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple

from PySide6.QtCore import QPointF, QRect, QRectF
from PySide6.QtGui import QPainter

from . import pixelflow
from .pixelflow import NOTHING, Flow, Frame, Spot
from .teamgraph import YOU

if TYPE_CHECKING:
    from .graphspace import GraphSpace
    from .spacemessages import Spoken

AT_ONCE = 14  # messages on their way or waiting for it at the most, and between the same two:
SAME_WAY = 3
APART = 0.04  # seconds between two that come at once, each with its own words
BEHIND = 0.35  # and from the tail of one to the breath of the next on the same way
HEARD, IN_HASTE = 0.6, 0.3  # so much of a message is in its listener before what the other says back sets out,
CROWD = 3  # and so much while this many between the two wait for their turn
STALE = 20.0  # seconds: what has waited longer (the space was hidden) is not shown any more
TOGETHER = 0.25  # seconds within which the words of one message to all are handed on
SMALL = 0.7  # the map smaller than this: a body's squares are of 2 pixels, else it hides the heads
MADE = 2  # paths worked out in one frame
WEIGHTY = ("trouble", "question", "own", "all")  # never left out for a plain one that has not set out yet
MORE = 0.15  # what a plain one that is waiting grows by for each that finds no room


def wanted() -> bool:
    return os.environ.get("TABMANCER_FLOW") != "0"


@dataclass(eq=False)
class Going:
    """One message from a dot to another."""

    a: str
    b: str
    kind: str
    weight: float
    start: float  # not before it; when its turn comes, then
    turn: int  # one for all the words of a message to all
    many: int = 1
    begun: bool = False  # its turn has come
    seed: float = 0.5
    flow: Flow | None = None
    zoom: float = 1.0  # the map as it was when its path was made: how large, what was in its corner, where the two stood
    corner: Spot = (0.0, 0.0)
    ends: tuple[Spot, Spot] = ((0.0, 0.0), (0.0, 0.0))
    pull: tuple[Spot, Spot] = ((0.0, 0.0), (0.0, 0.0))  # how far, on the map, the two went since; a head that closed: its last
    broken: float | None = None  # its listener closed then: it falls apart
    frame: Frame = NOTHING
    nose: Spot | None = None  # on the screen
    landed: bool = False  # it is over


class News(NamedTuple):
    """What a head hears of a message: for its eyes and its pose."""

    going: Going
    speaks: bool  # it is its own, else one it gets
    share: float  # how much of it is out of the speaker, or in the listener


class Flows:
    def __init__(self, space: GraphSpace) -> None:
        self.space = space
        self.going: list[Going] = []
        self.said = 0
        self.last_all = ("", 0.0, 0)  # the last message to all: whose, when, and to how many of them it was handed on
        self.at = 0.0  # the moment everything stands at, and how the map was then
        self.stood = (0.0, 0.0, 0.0, 0.0)

    def clear(self) -> None:
        self.going = []

    def send(self, a: str, b: str, said: Spoken | None, now: float) -> Going | None:
        """A message begins, or waits for its turn; None: too many are on their way already."""
        kind, weight, many = ("plain", 0.35, 1) if said is None else (said.kind, said.weight, said.many)
        if a == YOU:
            kind, many = "own", 1
        lively = self.space.lively()
        # With motion reduced no frame lets those go that are over, and a new one takes the place of the one before it.
        self.going = [g for g in self.going if not (g.flow is not None and now >= g.flow.end) and (lively or (g.a, g.b) != (a, b))]
        start = now
        if many > 1 and said is not None:  # to all: they leave as one, also when the first of them finds no room
            speaker, when, nth = self.last_all
            if speaker != a or said.nth <= nth or now - when > TOGETHER:
                self.said, when = self.said + 1, now
            self.last_all, start = (a, when, said.nth), when
        else:
            self.said += 1
            if lively and self.going and (last := max(g.start for g in self.going)) > now - APART:
                start = last + APART
        if not self.room(a, b, kind, many):
            return None
        g = Going(a, b, kind, weight, start, self.said, many, seed=pixelflow.chance(self.said))
        self.going.append(g)
        if not lively:
            self.make(g)
        return g

    def room(self, a: str, b: str, kind: str, many: int) -> bool:
        """Whether one more may come. One that weighs takes the place of a plain one still waiting; a plain one that
        finds none makes the plain one waiting on its way longer."""
        full = len(self.going) >= AT_ONCE + many - 1
        same = [g for g in self.going if (g.a, g.b) == (a, b)]
        if not full and len(same) < SAME_WAY:
            return True
        waiting = [g for g in (same if len(same) >= SAME_WAY else self.going) if g.kind == "plain" and not g.begun and g.many == 1]
        if kind in WEIGHTY and waiting:
            self.going.remove(waiting[-1])
            return True
        if kind == "plain" and (own := [g for g in waiting if (g.a, g.b) == (a, b)]):
            own[-1].weight = min(1.0, own[-1].weight + MORE)
        return False

    def turns(self, now: float) -> None:
        """Whose turn has come: after those before it on the same way, and once what it answers is heard."""
        held = set()
        for i, g in enumerate(self.going):
            if g.begun:
                continue
            haste = sum(not e.begun and {e.a, e.b} == {g.a, g.b} for e in self.going) >= CROWD
            if now < g.start or any(self.before(e, g, now, IN_HASTE if haste else HEARD) for e in self.going[:i] if e.turn != g.turn):
                held.add(g.turn)
        for g in self.going:
            if not g.begun and g.turn not in held:
                g.begun = True
                if now - g.start > APART:
                    g.start = now

    @staticmethod
    def before(e: Going, g: Going, now: float, heard: float) -> bool:
        """Whether g has to wait for e, that was said before it."""
        if (e.a, e.b) == (g.a, g.b):
            return not e.begun or now < e.start + pixelflow.passes(e.kind, e.weight) + BEHIND
        return (e.a, e.b) == (g.b, g.a) and (e.flow is None or e.flow.heard(now) < heard)

    def make(self, g: Going) -> None:
        """Its path, over the map as it is now."""
        sp = self.space
        way, to = sp.way_of(g.a, g.b), sp.space.nodes[g.b]
        if not way:  # yours, and there is no dot for you: from the foot of the space
            foot = sp.to_world(QPointF(sp.width() / 2, max(24.0, sp.view_height() - 28.0)))
            way = [foot, (to.x, to.y)]
        spots = [(q.x(), q.y()) for q in (sp.to_screen(x, y) for x, y in way)]
        one, g.zoom = sp.space.nodes.get(g.a), sp.cam.s
        rims = (one.radius if one is not None else 8.0) * g.zoom, to.radius * g.zoom
        mine = sp.colour_of(to)
        g.corner, g.ends = sp.to_world(QPointF(0, 0)), (way[0], way[-1])
        g.flow = Flow(g.kind, spots, rims, (sp.colour_of(one) if one is not None else mine, mine), g.start, weight=g.weight,
                      own=g.kind == "own", many=g.many, seed=g.seed, still=not sp.lively())

    def stands(self) -> tuple[float, float, float, float]:
        """The map as it is on the screen."""
        cam = self.space.cam
        return cam.x, cam.y, cam.s, self.space.devicePixelRatioF()

    def step(self, now: float) -> None:
        """One frame: whose turn it is, paths made for those that begin, those over let go, and where each is."""
        nodes, made, self.at, self.stood = self.space.space.nodes, 0, now, self.stands()
        self.going = [g for g in self.going if g.begun or now - g.start < STALE]
        self.turns(now)
        for g in self.going:
            to = nodes.get(g.b)
            if g.flow is None:  # not seen yet: with either head it is gone
                g.landed = to is None or to.gone is not None or (g.a not in nodes and g.a != YOU)
                if g.begun and not g.landed and made < MADE:
                    made += 1
                    self.make(g)
                continue
            if g.broken is None and (to is None or to.gone is not None):
                g.broken = now
            g.landed = now >= (g.flow.end if g.broken is None else min(g.flow.end, g.broken + pixelflow.APART_IN))
            if g.landed:
                g.frame, g.nose = NOTHING, None
            else:
                self.place(g, now)
        self.going = [g for g in self.going if not g.landed]

    def place(self, g: Going, now: float) -> None:
        """Where it is on the map as it stands now: this moved and grew, or a head was dragged, since its path was made."""
        assert g.flow is not None
        sp, nodes = self.space, self.space.space.nodes
        zoom, corner = sp.cam.s, sp.to_screen(*g.corner)
        one, other = ((n.x - x, n.y - y) if (n := nodes.get(key)) is not None and n.gone is None else was
                      for key, (x, y), was in zip((g.a, g.b), g.ends, g.pull, strict=True))
        g.pull = one, other
        view = zoom / g.zoom, corner.x(), corner.y()
        pull = (one[0] * zoom, one[1] * zoom), (other[0] * zoom, other[1] * zoom)
        size = 1.0 if zoom >= SMALL else 2 / 3
        g.frame = g.flow.frame(now if g.broken is None else g.broken, view, pull, sp.devicePixelRatioF(), size)
        g.nose = g.flow.nose(now, view) if g.broken is None else None
        if g.broken is not None:
            g.frame = pixelflow.apart(g.frame, now - g.broken)

    def busy(self) -> bool:
        """Something moves. A still body does not."""
        return any(g.flow is None or not g.flow.still for g in self.going)

    def rects(self) -> list[QRect]:
        return [QRectF(left, top, right - left, bottom - top).toAlignedRect()
                for g in self.going for left, top, right, bottom in g.frame.boxes]

    def rests(self, now: float) -> float | None:
        """Seconds till the next still body is over."""
        return min((g.flow.end - now for g in self.going if g.flow is not None and g.flow.still and g.flow.end > now), default=None)

    def draw(self, p: QPainter, now: float, over: bool) -> None:
        dragged = self.stood != self.stands()  # the map, since the last step
        for g in self.going:
            if g.flow is not None and (dragged or g.flow.still):
                self.place(g, now if g.flow.still else self.at)
        if dragged:
            self.stood = self.stands()
        if any(g.frame.over if over else g.frame.under for g in self.going):
            pixelflow.paint(p, itertools.chain.from_iterable(g.frame.over if over else g.frame.under for g in self.going))

    def moving(self) -> Iterator[tuple[Going, Flow]]:
        """Those that are seen on their way."""
        for g in self.going:
            if g.flow is not None and not g.flow.still:
                yield g, g.flow

    def news(self, key: str, now: float) -> Iterator[News]:
        """What a head speaks and gets just now."""
        for g in self.going:
            if g.flow is not None and key in (g.a, g.b):
                yield News(g, key == g.a, g.flow.told(now) if key == g.a else g.flow.heard(now))
