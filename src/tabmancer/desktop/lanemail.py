"""A message that comes while the Preview shows its team (msglanes): a small body of squares runs along its row from the
one's lane to the other's, by what is said (messagekind), as in Space (pixelflow), and leaves the arrow behind it. Its
words are there from the first moment. Low enough for a row, and under every word.

The first look at a team or a member only takes note. With motion reduced, or while the row is out of sight, the arrow
stands there at once. It is a place to read in: a body is slim and quick there, slips out and in without a turn round
anything, and there are no special ways. The clock runs only while something is on its way."""

from __future__ import annotations

import dataclasses
import itertools
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from .. import messagekind, teams
from . import pixelflow
from .pixelflow import KINDS, Flow, Frame, Kind, Point
from .teamgraph import motion

SIZE = 2 / 3  # of Space's bodies: a square is 2 pixels
RISES, SINKS = 8.0, 5.0  # how far a body goes over its row and under it, in Space's pixels
FASTER, FULL = 1.6, 0.6  # than in Space; and how much of a body there it is
END = 6.0  # a lane's end of the row, as a head's radius
MOST, APART = 3, 0.45  # messages read at once that go, the newest, and seconds from one to the next
FRAME_MS = 16

Key = tuple[object, str, str, str]


def key_of(m: teams.Message) -> Key:
    return m.at, m.sender, m.receiver, m.text


def low(kind: Kind) -> Kind:
    """A kind's own way, flat enough for a row, and quick."""
    def points(gap: float) -> Sequence[Point]:
        way = kind.points(gap)
        up = min(1.0, RISES / max(1.0, *(p[1] for p in way)))
        down = min(1.0, SINKS / max(1.0, *(-p[1] for p in way)))
        return [(p[0], p[1] * (up if p[1] > 0 else down), *p[2:]) for p in way]
    return dataclasses.replace(kind, points=points, leave="shot", arrive="slip", breath=0.08, speed=FASTER * kind.speed, part=FULL,
                               lasts=(kind.lasts[0] / FASTER, kind.lasts[1] / FASTER), train=False)


LOW = {name: low(kind) for name, kind in KINDS.items()}
LOW["report"] = dataclasses.replace(LOW["report"], lasts=(0.5, 0.5))  # one long body: a row has no room for several


@dataclass(eq=False)
class Coming:
    """One on its way: a flow to each side it goes to (more than one: to everyone)."""

    message: teams.Message
    kind: str
    start: float
    flows: list[tuple[Flow, float, float, float]] = field(default_factory=list)  # with its two ends and its row as they were
    reach: dict[bool, float] = field(default_factory=dict)  # how far its arrow is drawn, to the right and to the left

    def lands(self) -> float:
        return max((flow.lands for flow, *_ in self.flows), default=self.start)

    def end(self) -> float:
        return max((flow.end for flow, *_ in self.flows), default=self.start)


class Mail(QObject):
    """The messages of one Lanes that are on their way. ends: from which x to which a message goes, and at which y
    (None: it has no row); tint: a name's colour; changed: this part is to be drawn anew; seen: whether that y is in sight."""

    def __init__(self, parent: QWidget, now: Callable[[], float],
                 ends: Callable[[teams.Message], tuple[float, list[float], float] | None],
                 tint: Callable[[str], str], changed: Callable[[QRect], None], seen: Callable[[float], bool]) -> None:
        super().__init__(parent)
        self.lanes = parent
        self.now, self.ends, self.tint, self.changed, self.seen = now, ends, tint, changed, seen
        self.known: set[Key] | None = None  # None: nothing seen yet
        self.newest: object = None
        self.talks = messagekind.Talks()
        self.going: list[Coming] = []
        self.dirty = QRect()
        self.frames = QTimer(self)
        self.frames.setTimerType(Qt.TimerType.PreciseTimer)
        self.frames.setInterval(FRAME_MS)
        self.frames.timeout.connect(self.step)

    def forget(self) -> None:
        """Another team's or member's messages come next: they stand."""
        self.known, self.newest, self.talks = None, None, messagekind.Talks()
        self.stop()

    def stop(self) -> None:
        self.going = []
        self.frames.stop()

    def heard(self, said: Sequence[teams.Message]) -> list[tuple[teams.Message, str]]:
        """Of those shown (newest first) the ones that are new, oldest first, each with what it is. More of the older
        ones being shown are not."""
        first, before = self.known is None, self.known or set()
        new = [m for m in reversed(said) if key_of(m) not in before and (self.newest is None or m.at >= self.newest)]
        self.known = before | {key_of(m) for m in said}
        if said:
            self.newest = max([m.at for m in said] + ([self.newest] if self.newest is not None else []))
        out = []
        for m in new:
            to_all = m.receiver in ("*", "all")
            meant = self.talks.hear(m.sender, m.receiver, m.at.timestamp(), m.text, m.summary, to_all=to_all)
            out.append((m, "own" if m.sender == teams.YOU else "all" if to_all else meant.kind))
        return [] if first else out

    def come(self, new: list[tuple[teams.Message, str]]) -> None:
        """They set out one after the other; more than MOST at once: the older stand there already."""
        if not new or motion() != "full":
            return
        now = self.now()
        start = max([now, *(c.start + APART for c in self.going)])
        for k, (m, kind) in enumerate(new[-MOST:]):
            self.going.append(Coming(m, kind, start + k * APART))
        self.frames.start()

    def make(self, c: Coming) -> None:
        """Its flows, as its row lies now."""
        found = self.ends(c.message)
        if found is None or not self.seen(found[2]):
            return
        x, tos, y = found
        mine = self.tint(c.message.sender)
        theirs = mine if len(tos) > 1 or c.kind == "all" else self.tint(c.message.receiver)
        for to in tos:
            way = [(x / SIZE, y / SIZE), (to / SIZE, y / SIZE)]
            c.flows.append((Flow("plain" if c.kind == "all" else c.kind, way, (END, END), (mine, theirs), c.start, own=c.kind == "own", many=len(tos),
                                 weight=pixelflow.weighs(len(c.message.text), c.kind), how=LOW.get(c.kind, LOW["plain"]),
                                 seed=pixelflow.chance(len(c.message.text))), x, to, y))

    def step(self) -> None:
        now = self.now()
        for c in self.going:
            if not c.flows and now >= c.start:
                self.make(c)
        over = [c for c in self.going if now >= c.start and (not c.flows or now >= c.end())]
        self.going = [c for c in self.going if c not in over]
        area = QRect()
        for c in self.going:
            for flow, x, to, _ in c.flows:
                if (nose := flow.nose(now)) is not None:
                    right, at = to > x, nose[0] * SIZE
                    was = c.reach.get(right, x)
                    c.reach[right] = max(was, min(at, to)) if right else min(was, max(at, to))
            area = area.united(self.row_of(c))
            for frame in self.squares(c, now):
                for left, top, right_, bottom in frame.boxes:
                    area = area.united(QRectF(left, top, right_ - left, bottom - top).toAlignedRect())
        for c in over:
            area = area.united(self.row_of(c))
        self.changed(area.united(self.dirty))
        self.dirty = area
        if not self.going:
            self.frames.stop()
            self.dirty = QRect()

    def row_of(self, c: Coming) -> QRect:
        """Where its arrow is drawn."""
        found = self.ends(c.message)
        if found is None:
            return QRect()
        x, tos, y = found
        return QRectF(min([x, *tos]) - 8, y - 6, max([x, *tos]) - min([x, *tos]) + 16, 12).toAlignedRect()

    def squares(self, c: Coming, now: float) -> list[Frame]:
        """Its squares, where its row lies now: one that came after it moved it down, or the panel is wider."""
        found = self.ends(c.message)
        if found is None or len(found[1]) != len(c.flows):
            return []
        x, tos, y = found
        return [flow.frame(now, (SIZE, 0.0, 0.0), ((x - x0, y - y0), (to - to0, y - y0)), self.lanes.devicePixelRatioF(), SIZE)
                for (flow, x0, to0, y0), to in zip(c.flows, tos, strict=True)]

    def drawn(self, m: teams.Message) -> dict[bool, float] | None:
        """How far the arrow of a message goes just now, to the right and to the left; None: all of it is there."""
        now = self.now()
        c = next((c for c in self.going if key_of(c.message) == key_of(m)), None)
        return None if c is None or c.flows and now >= c.lands() else c.reach

    def draw(self, p: QPainter) -> None:
        now = self.now()
        squares = [f for c in self.going for f in self.squares(c, now)]
        if squares:
            pixelflow.paint(p, itertools.chain.from_iterable([*f.under, *f.over] for f in squares))
