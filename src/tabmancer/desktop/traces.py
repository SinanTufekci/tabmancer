"""What a message leaves on its way: small squares it lays behind it, that crumble from its sender's end on and are gone some
three seconds later. After that nothing is left on the map; who talked with whom comes back with the pointer (graphspace).

It is so between two teams and between two of one team. None where a line stands anyway (a member and its lead, two tied by
hand, yours), none for a message that crosses a bridge or parts on its way (pixelheads), which have pieces of their own,
and none with motion reduced.

Traces is a flowing.Scene: painted with the messages, over the still picture, so that one is not drawn again for it, and
once the last square is gone the space sleeps as before. When the message comes by each place is worked out once; a frame
follows from the time alone."""

from __future__ import annotations

import functools
import math
from typing import TYPE_CHECKING, NamedTuple

from PySide6.QtCore import QRect, QRectF
from PySide6.QtGui import QColor, QPainter

from . import look
from .pixelflow import HZ, paint
from .pixelheads import Stage
from .pixelpictures import CELL, Square, chance, clamp, full_at, mix, smooth, tint
from .spacemessages import pair
from .teamgraph import YOU

if TYPE_CHECKING:
    from .flowing import Going
    from .graphspace import GraphSpace
    from .poses import Pose

NEXT = 5.0  # pixels from one square to the next, along the way,
ASIDE = 2.5  # and how far one lies from it at the most
CLEAR = 8.0  # of a head's rim
BEHIND = 0.7  # of the seconds a body takes to pass: then what it lays is there,
COMES = 0.12  # in so many seconds,
LIES = 1.4, 2.6  # stays so long, each its own,
GOES = 0.7  # and falls in so many
FALL, DRIFT = 13.0, 5.0  # pixels
HUES, DIMS = 24, 4  # steps from the one's colour to the other's, and to the ground as one goes
STANDING = ("lead", "rel", "you")  # links that are there without a message
OWN_PIECES = ("bridge", "cells", "seeds")
TOGETHER = 16  # squares in one box of what is drawn anew: the way may be long and slanting


class Laid(NamedTuple):
    share: float  # how far along the link,
    aside: float  # pixels, up from it
    at: float  # when it comes,
    goes: float  # and when it begins to fall
    drift: float
    hue: int
    pale: float  # over 0 to white, under 0 to the ground


@functools.lru_cache(maxsize=4096)
def _ink(one: str, other: str, hue: int, pale: float, dim: int) -> QColor:
    c = tint(QColor(one), QColor(other), hue / HUES)
    c = tint(c, QColor("#ffffff" if pale > 0 else look.GROUND), abs(pale))
    return tint(c, QColor(look.GROUND), 0.15 + 0.7 * dim / DIMS)


class Trace:
    """One message's."""

    def __init__(self, g: Going, stage: Stage) -> None:
        assert g.flow is not None
        flow, body = g.flow, g.flow.bodies[0]
        self.going, self.keys = g, (g.a, g.b)
        self.inks = stage.colour(g.a), stage.colour(g.b)
        rows, (ra, rb), scale = body.path.rows, flow.rims, stage.scale
        self.laid: list[Laid] = []
        first, last = ra + CLEAR * scale, flow.line.long - rb - CLEAR * scale
        i = 0
        for n in range(max(0, math.floor((last - first) / (NEXT * scale)) + 1)):
            share = (first + n * NEXT * scale) / flow.line.long
            while i < len(rows) - 1 and rows[i][8] < share:
                i += 1
            h, k = chance(n * 13 + g.turn * 7), chance(n * 29 + g.turn * 11 + 5)
            at = flow.start + body.out + i / HZ + BEHIND * body.lasts
            pale = round((0.25 if h > 0.5 else 0.3) * (2 * h - 1), 1)
            self.laid.append(Laid(share, 2 * ASIDE * (h - 0.5), at, at + mix(*LIES, k), DRIFT * (k - 0.5),
                                  round(HUES * smooth((share - 0.15) / 0.7)), pale))
        self.whole = True  # its message came all the way, or may yet
        self._stands: object = None
        self._spots: list[tuple[float, float]] = []

    @property
    def end(self) -> float:
        return max((q.goes for q in self.laid), default=-math.inf) + GOES

    def stop(self, at: float) -> None:
        """Its message came no further than it was then: what it had not laid yet never comes."""
        n = sum(q.at <= at for q in self.laid)
        del self.laid[n:], self._spots[n:]
        self.whole = False

    def spots(self, stage: Stage) -> list[tuple[float, float]]:
        """Where each lies on the map as it is now; as they lay, once one of the two is gone."""
        if (stands := stage.stands(self.keys)) != self._stands and (line := stage.line(*self.keys)) is not None:
            self._stands, self._spots = stands, []
            for q in self.laid:
                x, y, _, _, nx, ny = line.at(q.share * line.long)
                self._spots.append((x + nx * q.aside * stage.scale, y + ny * q.aside * stage.scale))
        return self._spots

    def squares(self, now: float, stage: Stage) -> list[Square]:
        out, scale, full = [], stage.scale, full_at(stage.ratio, stage.scale)
        for q, (x, y) in zip(self.laid, self.spots(stage), strict=False):
            if not q.at < now < q.goes + GOES:
                continue
            gone = clamp((now - q.goes) / GOES)
            out.append(Square(x + q.drift * gone * scale, y + FALL * gone * gone * scale,
                              full * clamp((now - q.at) / COMES, 0.35) * (1 - 0.7 * gone),
                              _ink(*self.inks, q.hue, q.pale, math.ceil(gone * DIMS))))
        return out


def boxes(squares: list[Square]) -> list[QRect]:
    """What of the screen they touch, a piece of the way each."""
    out = []
    for i in range(0, len(squares), TOGETHER):
        some = squares[i:i + TOGETHER]
        left, top = min(q.x for q in some) - CELL, min(q.y for q in some) - CELL
        out.append(QRectF(left, top, max(q.x for q in some) + CELL - left, max(q.y for q in some) + CELL - top).toAlignedRect())
    return out


class Traces:
    """All of them (a flowing.Scene)."""

    def __init__(self, space: GraphSpace) -> None:
        self.space, self.stage = space, Stage(space)
        self.traces: list[Trace] = []
        self.met: set[Going] = set()
        self._now: tuple[object, list[tuple[Trace, list[Square]]]] = (None, [])

    def lays(self, g: Going) -> bool:
        """Whether this message leaves one."""
        if g.flow is None or g.flow.still or YOU in (g.a, g.b) or g.special in OWN_PIECES:
            return False
        link = self.space.space.links.get(pair(g.a, g.b))
        return link is None or link.kind not in STANDING

    # --- flowing.Scene

    def step(self, now: float) -> None:
        if not self.space.lively():
            self.traces, self.met = [], set()
            return
        going = self.space.flows.going
        self.met &= set(going)
        for g in going:
            if g.flow is not None and g not in self.met:
                self.met.add(g)
                if self.lays(g):
                    self.traces.append(Trace(g, self.stage))
        for trace in self.traces:
            if trace.whole and trace.going.broken is not None:  # its listener closed
                trace.stop(trace.going.broken)
        self.traces = [trace for trace in self.traces if now < trace.end]

    def busy(self) -> bool:
        return bool(self.traces) and self.space.lively()

    def shown(self, now: float) -> list[tuple[Trace, list[Square]]]:
        """Each one's squares: worked out once for what is drawn anew and for drawing."""
        key = now, self.space.flows.stands()
        if self._now[0] != key or len(self._now[1]) != len(self.traces):
            self._now = key, [(trace, trace.squares(now, self.stage)) for trace in self.traces]
        return self._now[1]

    def rects(self) -> list[QRect]:
        return [box for _, squares in self.shown(self.space.flows.at) for box in boxes(squares)]

    def draw(self, p: QPainter, now: float, over: bool) -> None:
        if over or not self.traces or not self.space.lively():
            return
        nodes = self.space.space.nodes
        for trace, squares in self.shown(now):
            p.setOpacity(min((nodes[key].shade for key in trace.keys if key in nodes), default=1.0))
            paint(p, squares)
        p.setOpacity(1.0)

    def pose(self, key: str, q: Pose, now: float) -> Pose:
        return q
