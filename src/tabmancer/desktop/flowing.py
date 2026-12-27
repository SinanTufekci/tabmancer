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
MADE = 2  # paths worked out in one frame


def wanted() -> bool:
    return os.environ.get("TABMANCER_FLOW") != "0"


@dataclass(eq=False)
class Going:
    """One message from a dot to another."""

    a: str
    b: str
    kind: str
    weight: float
    start: float
    many: int = 1
    seed: float = 0.5
    flow: Flow | None = None
    zoom: float = 1.0  # the map as it was when its path was made: how large, what was in its corner, where the two stood
    corner: Spot = (0.0, 0.0)
    ends: tuple[Spot, Spot] = ((0.0, 0.0), (0.0, 0.0))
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

    def clear(self) -> None:
        self.going = []

    def send(self, a: str, b: str, said: Spoken | None, now: float) -> Going | None:
        """A message begins; None: too many are on their way already."""
        kind, weight, many = ("plain", 0.35, 1) if said is None else (said.kind, said.weight, said.many)
        if a == YOU:
            kind, many = "own", 1
        lively = self.space.lively()
        # With motion reduced no frame lets those go that are over, and a new one takes the place of the one before it.
        self.going = [g for g in self.going if not (g.flow is not None and now >= g.flow.end) and (lively or (g.a, g.b) != (a, b))]
        same = [g for g in self.going if (g.a, g.b) == (a, b)]
        if len(self.going) >= AT_ONCE + many - 1 or len(same) >= SAME_WAY:
            return None
        start = now
        if many > 1 and lively and said is not None and said.nth:  # to all: they leave as one
            start = max((g.start for g in self.going if g.a == a and g.many > 1), default=now)
        else:
            self.said += 1
            if lively and self.going and (last := max(g.start for g in self.going)) > now - APART:
                start = last + APART
        if same:
            start = max(start, same[-1].start + pixelflow.passes(same[-1].kind, same[-1].weight) + BEHIND)
        g = Going(a, b, kind, weight, start, many, pixelflow.chance(self.said))
        self.going.append(g)
        if not lively:
            self.make(g)
        return g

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

    def step(self, now: float) -> None:
        """One frame: paths made for those that begin, those over or without a head let go, and where each is."""
        nodes, made = self.space.space.nodes, 0
        for g in self.going:
            to, one = nodes.get(g.b), nodes.get(g.a)
            g.landed = to is None or to.gone is not None or (one is None and g.a != YOU) or (g.flow is not None and now >= g.flow.end)
            if g.landed:
                g.frame, g.nose = NOTHING, None
            elif g.flow is None:
                if now >= g.start and made < MADE:
                    made += 1
                    self.make(g)
            else:
                self.place(g, now)
        self.going = [g for g in self.going if not g.landed]

    def place(self, g: Going, now: float) -> None:
        """Where it is on the map as it stands now: this moved and grew, or a head was dragged, since its path was made."""
        assert g.flow is not None
        sp, nodes = self.space, self.space.space.nodes
        zoom, corner = sp.cam.s, sp.to_screen(*g.corner)
        pull = tuple(((n.x - x) * zoom, (n.y - y) * zoom) if (n := nodes.get(key)) is not None else (0.0, 0.0)
                     for key, (x, y) in zip((g.a, g.b), g.ends, strict=True))
        view = zoom / g.zoom, corner.x(), corner.y()
        g.frame = g.flow.frame(now, view, (pull[0], pull[1]), sp.devicePixelRatioF())
        g.nose = g.flow.nose(now, view)

    def busy(self) -> bool:
        """Something moves. A still body does not."""
        return any(g.flow is None or not g.flow.still for g in self.going)

    def rects(self) -> list[QRect]:
        return [QRectF(left, top, right - left, bottom - top).toAlignedRect()
                for g in self.going for left, top, right, bottom in g.frame.boxes]

    def draw(self, p: QPainter, now: float, over: bool) -> None:
        for g in self.going:
            if g.flow is not None and g.flow.still:
                self.place(g, now)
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
