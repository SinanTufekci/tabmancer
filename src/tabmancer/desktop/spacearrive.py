"""A team just made comes into Space: its members' heads go from the window you made it in to where they will stand, the
lead last. There they doze until their sessions are open, and are those sessions' heads from then on."""

from __future__ import annotations

import math
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF

from .paint import clamp, ease_out

if TYPE_CHECKING:
    from .graphspace import Member

FLIES, APART = 0.75, 0.25  # seconds a head is on its way, and from the first one's start to the last one's
RISES = 0.4  # and till its name and its links stand, once it is there
WAITS = 90.0  # its session is not open this long after: it goes again
BEND = 0.12  # how far off the straight way, as a share of it


@dataclass(frozen=True)
class Coming:
    """A head on its way, in this widget's pixels: the same way whatever the view does meanwhile."""

    start: float
    at: QPointF
    radius: float

    @property
    def lands(self) -> float:
        return self.start + FLIES

    def share(self, now: float) -> float:
        u = clamp((now - self.start) / FLIES)
        return u * u * (3 - 2 * u)

    def spot(self, now: float, home: QPointF) -> QPointF:
        u = self.share(now)
        way = home - self.at
        bend = math.sin(math.pi * u) * BEND
        return self.at + way * u + QPointF(way.y(), -way.x()) * (bend if way.x() >= 0 else -bend)

    def size(self, now: float, home: float) -> float:
        return self.radius + (home - self.radius) * self.share(now)

    def words(self, now: float) -> float:
        """How far its name is up."""
        return ease_out((now - self.lands) / RISES)

    def over_with(self, now: float) -> bool:
        return now >= self.lands + RISES


@dataclass
class Expected:
    member: Member
    till: float


@dataclass
class Arrivals:
    """Those on their way, and those whose sessions are not open yet; both by their node's key."""

    coming: dict[str, Coming] = field(default_factory=dict)
    expected: dict[str, Expected] = field(default_factory=dict)
    known: set[str] = field(default_factory=set)  # the teams of theirs a reading had: gone from one, they are too

    def expect(self, members: Iterable[Member], now: float) -> None:
        for m in members:
            self.expected[m.key] = Expected(m, now + WAITS)
            self.known.discard(m.team)

    def still(self, here: Collection[str], teams: Collection[str] | None, now: float) -> list[Member]:
        """Those still to be shown dozing beside the ones a reading has (here). teams: every team it knows."""
        if teams is not None:
            self.known |= {one.member.team for one in self.expected.values()} & set(teams)
        for key, one in list(self.expected.items()):
            if key in here or now > one.till or (teams is not None and one.member.team in self.known - set(teams)):
                del self.expected[key]
        return [one.member for one in self.expected.values()]

    def send(self, heads: Iterable[tuple[str, QPointF, float]], now: float) -> None:
        """Off they go, in this order."""
        heads = list(heads)
        for i, (key, at, radius) in enumerate(heads):
            self.coming[key] = Coming(now + i * APART / max(1, len(heads) - 1), at, radius)

    def flying(self, key: str, now: float) -> bool:
        return key in self.coming and now < self.coming[key].lands

    def words(self, key: str, now: float) -> float:
        return self.coming[key].words(now) if key in self.coming else 1.0
