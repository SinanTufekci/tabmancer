"""The whole space arranged at a click (spacewhole), as GraphSpace does it: an arrangement looked at on the map before
it is kept, kept, and the way back; and all of them worked out ahead, a little at a time, for the panel that offers
them (arrangepanel) and the menus.

Only a click arranges. Afterwards everyone lives where the arrangement put them, as if dragged there."""

from __future__ import annotations

import math
import time
from collections.abc import Generator, Iterable, Mapping
from dataclasses import dataclass, field, replace

from PySide6.QtCore import QObject, QRectF, QTimer, Signal

from ..config import merge_json, read_json
from .spaceformation import SHAPES, Dot, Home, Spot, home_key
from .spacewhole import KEPT, ROOMS, SUITS, USUAL, WHOLE, drained, steps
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
ROOM_KEY = "space_room"  # config.json's: how much room there is between the teams (which of ROOMS)
PLACES, STOOD_KEY = "desktop.json", "space_arranged"  # beside the canvas's homes (frame.LAYOUT_FILE): what they are arranged as
SLICE = 0.005  # seconds at a time for what is worked out ahead: the window goes on moving meanwhile
MAP_FROM = 16  # from so many heads on the minimap is always there (spacecanvas.MinimapHud)
KNOWN = 20  # arrangements one after another that are still known as such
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
    after: list[tuple[str, dict[str, Home], int]]  # which one, where it put them, and its room; the ones before it (Ctrl+Z goes there)


@dataclass(frozen=True)
class Told:
    """All an arrangement goes by. Whoever moves, comes, goes or is pinned makes it another; words and messages do not."""

    at: dict[str, Spot]
    dots: dict[str, Dot]
    talks: dict[tuple[str, str], int]
    size: Spot
    ranks: dict[str, int]
    names: dict[str, tuple[float, float]] = field(default_factory=dict)  # how wide each team's name is, near by and far out

    def same(self, other: Told | None) -> bool:
        return other is not None and self.size == other.size and self.at == other.at and all(
            (d.team, d.lead, d.pinned is None) == (o.team, o.lead, o.pinned is None)
            for d, o in ((dot, other.dots[key]) for key, dot in self.dots.items()))


def load_room() -> int:
    """The saved room between the teams; the usual one where there is none, or it is broken."""
    saved = read_json("config.json", tries=1)
    room = saved.get(ROOM_KEY) if isinstance(saved, dict) else None
    return room if isinstance(room, int) and not isinstance(room, bool) and 0 <= room < len(ROOMS) else USUAL


def save_room(room: int) -> bool:
    return merge_json("config.json", **{ROOM_KEY: room})


def load_stood() -> tuple[str, str, dict[str, Spot]] | None:
    """The arrangement last kept: which one, the shape of its teams, where it put everyone; None: none, or it is broken."""
    saved = read_json(PLACES, tries=1)
    kept = saved.get(STOOD_KEY) if isinstance(saved, dict) else None
    if not isinstance(kept, dict) or kept.get("kind") not in WHOLE or kept.get("each") not in (SUITS, KEPT, *SHAPES):
        return None
    at = kept.get("at")
    if not isinstance(at, dict) or not all(isinstance(spot, list) and len(spot) == 2 and all(
            isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v) for v in spot) for spot in at.values()):
        return None
    return kept["kind"], kept["each"], {key: (float(x), float(y)) for key, (x, y) in at.items()}


def save_stood(kind: str, each: str, homes: Mapping[str, Home]) -> bool:
    return merge_json(PLACES, **{STOOD_KEY: {"kind": kind, "each": each, "at": {
        key: [round(h.x, 1), round(h.y, 1)] for key, h in sorted(homes.items()) if not key.startswith("team:")}}})


def rank(node) -> int:
    """How soon a head wants you: 0 now, 1 at work, 2 resting, 3 closed."""
    if node.key == YOU:
        return 2
    if not node.live or node.state == "stopped":
        return 3
    return 0 if node.state in ("needs", "asks", "waiting") else 1 if node.state in ("working", "aside") else 2


class Arranged:
    """GraphSpace's part that arranges all of it."""

    room = USUAL  # which of ROOMS there is between the teams
    stood: tuple[str, dict[str, Spot]] | None = None  # the arrangement last kept when tabmancer was up before

    def told(self) -> Told:
        """What an arrangement would go by now: where everyone lives, not where one looked at has them."""
        alive = self.space.alive()
        spots = self.tried.spots if self.tried is not None else self.space.spots
        dots = {n.key: n.dot() for n in alive if n.key in spots}
        return Told({k: spots[k] for k in dots}, dots, self.space.talks(), self.whole_ground(), {n.key: rank(n) for n in alive},
                    {team: self.name_widths(team, [n for n in alive if n.team == team]) for team in sorted({n.team for n in alive} - {""})})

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
        left, right = (self.hud_margins or (0.0, 0.0)) if self.canvas_mode else (0.0, 0.0)
        if self.canvas_mode and self.hud_margins is not None:  # in a narrow window too: the view is fitted between them (aim_fit)
            wide = self.width() - left - right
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

    def arranged_as(self) -> str:
        """Which arrangement everyone still stands in; empty when none, or once anyone was moved by hand."""
        return self.arranged_in()[0]

    def arranged_in(self) -> tuple[str, int]:
        """The same, and the room between its teams."""
        now = self.space.homes
        for kind, homes, room in reversed(self.arranged.after if self.arranged is not None else ()):
            if all(abs(now[key].x - h.x) <= 0.5 and abs(now[key].y - h.y) <= 0.5 for key, h in homes.items()
                   if key in now and not key.startswith("team:")):
                return kind, room
        if self.arranged is None and self.stood is not None:
            kind, at = self.stood
            here = [key for n in self.space.alive() if (key := home_key(n.key)) in at and key in now]
            if len(here) > 1 and all(math.dist((now[key].x, now[key].y), at[key]) <= 0.5 for key in here):
                return kind, self.room
        return "", self.room

    def arrange_whole(self, new: Mapping[str, Spot], kind: str = "") -> bool:
        """Kept: they live there from now on; those pinned that were taken along are pinned there. kind: which it is."""
        space = self.space
        new = {k: at for k, at in new.items() if (n := space.nodes.get(k)) is not None and n.gone is None}
        if not new:
            return False
        homes, pins = self.homes_now(), dict(self.pinned_positions)
        if self.tried is not None:  # from where they were before it was looked at
            space.spots, self.tried = dict(self.tried.spots), None
        first = self.arranged if self.arranged_as() else None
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
        self.arranged = Before(homes if first is None else first.homes, pins if first is None else first.pins,
                               [*(first.after[1 - KNOWN:] if first is not None else ()), (kind or "?", self.homes_now(), self.room)])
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
        self.each, self.along, self.room = SUITS, False, space.room
        self.told: Told | None = None
        self.still = ""  # the arrangement that only opens and closes: its slider moves
        self.made: dict[str, dict[str, Spot]] = {}
        self.shown: dict[str, dict[str, Spot]] = {}  # for the small maps: the last ones till the new ones are made
        self.under_way: dict[str, Generator[None, None, dict[str, Spot]]] = {}
        self.timer = QTimer(self)
        self.timer.setInterval(0)
        self.timer.timeout.connect(self.go_on)

    def ask(self, each: str | None = None, along: bool | None = None, first: Iterable[str] = (),
            still: str | None = None) -> None:
        """All of them for how things are now; what is known of just that is kept. first: those wanted soonest.
        still: the one everyone stands in, only to be opened or closed."""
        told, each, along = self.space.told(), self.each if each is None else each, self.along if along is None else along
        still = self.still if still is None else still
        room, first = self.space.room, [kind for kind in first if kind in WHOLE]
        if not told.same(self.told) or (each, along, room, still) != (self.each, self.along, self.room, self.still):
            if self.told is None or told.at.keys() != self.told.at.keys():
                self.shown = {}
            self.told, self.each, self.along, self.room, self.still = told, each, along, room, still
            self.made = {}
            self.under_way = {kind: steps(kind, each, told.at, told.dots, told.talks, told.size, told.ranks, along, told.names,
                                          room, kind == still) for kind in WHOLE}
            self.timer.start()
        if first:
            self.under_way = {kind: self.under_way[kind] for kind in dict.fromkeys([*first, *self.under_way]) if kind in self.under_way}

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
        self.made[kind] = self.shown[kind] = places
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


class RoomSlide(QObject):
    """The room between the teams while its slider moves. An arrangement everyone still stands in, or one looked at,
    opens and closes with it on the map as soon as it is worked out; let go, it is kept, as one step to undo."""

    def __init__(self, space: Arranged, ahead: Ahead, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.space, self.ahead = space, ahead
        self.kind = self.looking = ""  # the arrangement that goes with it; the one looked at
        self.kept = self.saved = space.room  # what they stand by, and in config.json
        if (stood := load_stood()) is not None:  # as they stand since before
            space.stood, ahead.each = (stood[0], stood[2]), stood[1]
        self.moving = self.wanted = False  # not let go yet; let go, and what it is to be kept as not worked out yet
        ahead.ready.connect(self.made)

    def to(self, room: int) -> None:
        if room == self.space.room:
            return
        if not self.moving:
            if not self.wanted:
                self.kind = kind if (kind := self.space.arranged_as()) in WHOLE else ""
            self.moving, self.wanted = True, False
        self.space.room = room
        self.ahead.ask(first=(self.looking, self.kind), still=self.kind)
        self.show()

    def look(self, kind: str) -> None:
        """An arrangement looked at (empty: none any more): shown as soon as it is there."""
        self.looking = kind
        if kind:
            self.ahead.ask(first=(kind,))
        self.show()

    def made(self, kind: str) -> None:
        if kind in (self.looking, self.kind):
            self.show()

    def show(self) -> None:
        """On the map: the one looked at, else the one that goes with the slider, else everyone where they live."""
        if self.wanted and self.kind in self.ahead.made:
            self.keep()
        busy = self.moving or self.wanted
        kind = self.looking or (self.kind if busy else "")
        if not kind:
            self.space.try_whole()
        elif (new := self.ahead.made.get(kind)) is not None:
            self.space.try_whole(new)

    def let_go(self) -> None:
        if not self.moving:
            return
        self.moving = False
        if self.space.room != self.saved:
            self.saved = self.space.room
            save_room(self.saved)
        self.wanted = bool(self.kind) and self.space.room != self.kept
        if not self.kind:
            self.kept = self.space.room
        elif not self.wanted:
            self.ahead.ask(first=(self.looking,), still="")
        self.show()

    def keep(self) -> None:
        kind, self.kind, self.wanted, self.kept = self.kind, "", False, self.space.room
        if self.space.arrange_whole(self.ahead.made[kind], kind):
            self.remember(kind)
        self.ahead.ask(first=(self.looking,), still="")  # from where they are now

    def undone(self) -> None:
        """A step is undone: the room is as it was for the arrangement they stand in again."""
        kind, room = self.space.arranged_in()
        if not kind or room == self.space.room or self.moving:
            return
        self.space.room = self.kept = self.saved = room
        self.wanted, self.kind = False, ""
        save_room(room)
        self.ahead.ask(still="")

    def remember(self, kind: str) -> None:
        """This one is kept: known again when tabmancer is next up."""
        save_stood(kind, self.ahead.each, self.space.homes_now())

    def drop(self) -> None:
        """Another arrangement is picked, or the way back: that one counts."""
        self.kind, self.looking, self.wanted = "", "", False
        self.let_go()
        self.ahead.ask(still="")
