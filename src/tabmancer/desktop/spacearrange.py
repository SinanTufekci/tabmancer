"""The whole space arranged at a click (spacewhole), as GraphSpace does it: an arrangement looked at on the map before
it is kept, kept, and the way back; and all of them worked out ahead, a little at a time, for the panel that offers
them (arrangepanel) and the menus.

Only a click arranges. Afterwards everyone lives where the arrangement put them, as if dragged there."""

from __future__ import annotations

import time
from collections.abc import Generator, Mapping
from dataclasses import dataclass, replace

from PySide6.QtCore import QObject, QRectF, QTimer, Signal

from .spaceformation import Dot, Home, Spot
from .spacewhole import SUITS, WHOLE, drained, steps
from .teamgraph import YOU

NAMES = {"grid": "Grid", "round": "Round you", "columns": "Columns", "rows": "Rows", "needs": "Who needs you",
         "projects": "By project", "middle": "Largest in the middle", "tight": "Close together"}
TIPS = {
    "grid": "The teams in even cells, the lone sessions beside them",
    "round": "You in the middle, the lone sessions round you, the teams round them",
    "columns": "The teams in columns, the lone sessions in theirs",
    "rows": "The teams in rows, the lone sessions under them",
    "needs": "Next to you who needs you, then who works, then who rests; the closed ones at the edge",
    "projects": "The teams and the lone sessions of one project together",
    "middle": "The largest team in the middle, the others round it",
    "tight": "As near each other as their names allow",
}
SLICE = 0.005  # seconds at a time for what is worked out ahead: the window goes on moving meanwhile
MAP_FROM = 16  # from so many heads on the minimap is always there (spacecanvas.MinimapHud)
CLEAR = 8.0  # pixels between it and what stands beside it


@dataclass
class Looked:
    """The space as it is while an arrangement is only looked at."""

    spots: dict[str, Spot]
    pins: dict[str, Spot]
    fitting: bool
    aim: object
    focused: str | None
    spotlight: str | None


@dataclass
class Before:
    """The space before it was arranged, and as it was arranged."""

    homes: dict[str, Home]
    pins: dict[str, Spot]
    after: dict[str, Home]


@dataclass(frozen=True)
class Told:
    """All an arrangement goes by. Whoever moves, comes, goes or is pinned makes it another; words and messages do not."""

    at: dict[str, Spot]
    dots: dict[str, Dot]
    talks: dict[tuple[str, str], int]
    size: Spot
    ranks: dict[str, int]

    def same(self, other: Told | None) -> bool:
        return other is not None and self.size == other.size and self.at == other.at and all(
            (d.team, d.lead, d.pinned is None) == (o.team, o.lead, o.pinned is None)
            for d, o in ((dot, other.dots[key]) for key, dot in self.dots.items()))


def rank(node) -> int:
    """How soon a head wants you: 0 now, 1 at work, 2 resting, 3 closed."""
    if node.key == YOU:
        return 2
    if not node.live or node.state == "stopped":
        return 3
    return 0 if node.state in ("needs", "asks", "waiting") else 1 if node.state in ("working", "aside") else 2


class Arranged:
    """GraphSpace's part that arranges all of it."""

    def told(self) -> Told:
        """What an arrangement would go by now: where everyone lives, not where one looked at has them."""
        alive = self.space.alive()
        spots = self.tried.spots if self.tried is not None else self.space.spots
        dots = {n.key: n.dot() for n in alive if n.key in spots}
        return Told({k: spots[k] for k in dots}, dots, self.space.talks(), self.whole_ground(), {n.key: rank(n) for n in alive})

    def map_box(self) -> QRectF:
        """The minimap, where it takes some of the open sky for good; empty else."""
        if self.corner.isEmpty() or not self.canvas_mode or len(self.space.alive()) < MAP_FROM:
            return QRectF()
        box = self.corner.adjusted(-CLEAR, -CLEAR, CLEAR, CLEAR)
        left, right = self.hud_margins or (0.0, 0.0)
        return box if box.right() > left + 2 * CLEAR and box.left() < self.width() - right - 2 * CLEAR else QRectF()

    def rooms(self, room: QRectF) -> list[QRectF]:
        """This room as it is; with the minimap in it, what of it is over that and what beside it."""
        box = self.map_box()
        if box.isEmpty() or not box.intersects(room):
            return [room]
        over = QRectF(room.left(), room.top(), room.width(), box.top() - room.top())
        beside = (QRectF(box.right(), room.top(), room.right() - box.right(), room.height()) if box.center().x() < room.center().x()
                  else QRectF(room.left(), room.top(), box.left() - room.left(), room.height()))
        return [room, over, beside]

    def whole_ground(self) -> Spot:
        """The ground an arrangement fills: between the panels, and clear of the minimap."""
        wide, tall = self.open_ground()
        left = (self.hud_margins or (0.0, 0.0))[0] if self.canvas_mode else 0.0
        rooms = self.rooms(QRectF(left, self.view_height() - self.sky_below() - tall, wide, tall))
        most = max(rooms[1:] or rooms, key=lambda r: r.width() * r.height())
        return max(260.0, most.width()), max(140.0, most.height())

    def try_whole(self, new: Mapping[str, Spot] | None = None) -> None:
        """An arrangement shown and not kept yet: everyone glides there; None: back again, the view too."""
        space = self.space
        if self.tried is None:
            if new is None:
                return
            self.tried = Looked(dict(space.spots), {n.key: (n.x, n.y) for n in space.alive() if n.pinned}, self.fitting,
                                replace(self.aim), self.focused, self.spotlight)
        was = self.tried
        space.spots = was.spots | dict(new or {})
        for key, at in was.pins.items():
            if (n := space.nodes.get(key)) is not None and n.pinned:
                n.bound = (new or {}).get(key, at)
        if new is None:
            self.fitting, self.aim, self.focused, self.spotlight = was.fitting, was.aim, was.focused, was.spotlight
            self.tried = None
        else:
            self.fitting, self.focused, self.spotlight = True, None, None
        self.laid = self.standing()
        space.waits.clear()
        self.clear_ways()
        self.changed()
        self.tell_zoom()
        self.viewport_changed.emit()

    def arrange_whole(self, new: Mapping[str, Spot]) -> bool:
        """Kept: they live there from now on; those pinned that were taken along are pinned there."""
        space = self.space
        new = {k: at for k, at in new.items() if (n := space.nodes.get(k)) is not None and n.gone is None}
        if not new:
            return False
        homes, pins = self.homes_now(), dict(self.pinned_positions)
        if self.tried is not None:  # from where they were before it was looked at
            space.spots, self.tried = dict(self.tried.spots), None
        first = self.arranged
        space.waits.clear()
        space.put(new)
        for key, (x, y) in new.items():
            node = space.nodes[key]
            if node.pinned:
                node.bound = space.spots[key] = round(x, 1), round(y, 1)
                if node.session:
                    self.pinned_positions[node.session] = node.bound
        self.focused = self.spotlight = None
        self.fitting = True
        self.laid = self.standing()
        self.put_down("the new arrangement", homes, pins)
        # one arrangement after another: the way back is to before the first
        again = first is not None and first.after == homes
        self.arranged = Before(first.homes if again else homes, first.pins if again else pins, self.homes_now())
        return True

    def can_unarrange(self) -> bool:
        """Whether an arrangement has a way back."""
        now = self.space.homes
        return self.arranged is not None and any(
            key in now and (abs(now[key].x - h.x) > 0.5 or abs(now[key].y - h.y) > 0.5) for key, h in self.arranged.homes.items())

    def unarrange(self) -> bool:
        """As it was before the space was arranged."""
        if self.tried is not None:
            self.try_whole()
        if not self.can_unarrange():
            return False
        was, homes, pins = self.arranged, self.homes_now(), dict(self.pinned_positions)
        self.arranged = None
        self.put_back({k: replace(h, order=list(h.order)) for k, h in was.homes.items()},
                      {sid: at for sid, at in was.pins.items() if sid in pins})
        self.fitting = True
        self.put_down("the way back", homes, pins)
        return True


class Ahead(QObject):
    """Every arrangement of a space, worked out one after another while the window goes on (the one asked for at once)."""

    ready = Signal(str)  # one of WHOLE

    def __init__(self, space: Arranged, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.space = space
        self.each, self.along = SUITS, False
        self.told: Told | None = None
        self.made: dict[str, dict[str, Spot]] = {}
        self.under_way: dict[str, Generator[None, None, dict[str, Spot]]] = {}
        self.timer = QTimer(self)
        self.timer.setInterval(0)
        self.timer.timeout.connect(self.go_on)

    def ask(self, each: str | None = None, along: bool | None = None) -> None:
        """All of them for how things are now; what is known of just that is kept."""
        told, each, along = self.space.told(), self.each if each is None else each, self.along if along is None else along
        if told.same(self.told) and (each, along) == (self.each, self.along):
            return
        self.told, self.each, self.along = told, each, along
        self.made = {}
        self.under_way = {kind: steps(kind, each, told.at, told.dots, told.talks, told.size, told.ranks, along) for kind in WHOLE}
        self.timer.start()

    def go_on(self) -> None:
        end = time.perf_counter() + SLICE
        while self.under_way and time.perf_counter() < end:
            kind, work = next(iter(self.under_way.items()))
            try:
                next(work)
            except StopIteration as done:
                self.keep(kind, done.value)
        if not self.under_way:
            self.timer.stop()

    def keep(self, kind: str, places: dict[str, Spot]) -> None:
        self.under_way.pop(kind, None)
        self.made[kind] = places
        self.ready.emit(kind)

    def of(self, kind: str) -> dict[str, Spot]:
        """This one, now: worked out to its end where it is not yet."""
        self.ask()
        if kind not in self.made:
            self.keep(kind, drained(self.under_way[kind]))
        return self.made[kind]

    def stop(self) -> None:
        self.timer.stop()
        self.under_way.clear()
        self.told = None
