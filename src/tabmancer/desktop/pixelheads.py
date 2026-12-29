"""Small scenes of squares at the heads and between them, each for something tabmancer really knows:

- what a busy one has not read yet stands in a stack beside it, and it swallows it when it has time;
- so do the notes left for you beside your ring, till you have dealt with them: one goes back with your answer;
- one that has slept for long is tickled awake by the squares of its message;
- a question nobody answers has a snail on its way to who asked, the further the longer it takes;
- a message to one at its limit is the sand of a glass: it runs down till the limit lifts;
- between two teams three pieces of a bridge lay themselves before the message and behind it;
- to all is one cell that parts until each has its own;
- the first word to all of a new team is seed: a flower opens on each hat.

Scenes is one flowing.Scene for all of them and says which message goes with one (pick). know() tells it how things stand,
from each reading. A moment of a scene follows from the time alone. What stands (a stack, a glass, a snail between two
steps) is worked out once and wants no frame: the space's own timer wakes it when it goes on (wants)."""

from __future__ import annotations

import math
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, NamedTuple

from PySide6.QtCore import QRect, QRectF
from PySide6.QtGui import QColor, QPainter

from . import jobgear, look
from .faces import wearing
from .flowing import specials_on
from .pixelflow import ARRIVALS, KINDS, LEAVES, SIDE, Compass, Door, Flow, Line, Now, paint
from .pixelpictures import CELL, Square, cell_at, chance, clamp, full_at, stamp, tone, whole
from .pixelspecials import SPECIALS, Snail
from .reacts import Held, between, mix, ring, rise, smooth, wag
from .teamgraph import YOU

if TYPE_CHECKING:
    from .flowing import Going, Way
    from .graphspace import GraphSpace
    from .poses import Pose
    from .spacemessages import Spoken, Unread

sin, cos, pi = math.sin, math.cos, math.pi
GROUND = QColor(look.GROUND)
BUSY = ("working", "aside", "needs", "asks")  # in the middle of a turn: what comes waits
SLEEPS = 600.0  # seconds at rest after which one is tickled awake
WOKE = 10.0  # and so long after it woke a word of yours may still be what woke it
ASKED = 60.0  # seconds a question waits before its snail sets out,
NAMED = 0.38  # farther out than this no head has words (graphspace.NO_NAMES)
TELLING = ("waits", "wakes", "runs down", "fetches")  # how things stand: they come whenever it is so (Flows.telling)
STEP = 25.0  # from one step of it to the next,
FORGOTTEN = 1800.0  # and after which it is taken off the map
PILED = 140.0  # pixels from its head: no blocks and no glass are farther
SNAILS = 5  # at the most, the newest questions'


Box = tuple[float, float, float, float]  # left, top, right, bottom, on the screen


class Spot(NamedTuple):
    """A head on the screen, in pixels."""

    x: float
    y: float
    r: float


class Known(NamedTuple):
    """How things stand, of a reading: times are the wall clock's, in seconds."""

    unread: Mapping[str, Sequence[Unread]] = {}  # each head's messages it has not read yet, the oldest first
    lifts: Mapping[str, float] = {}  # those at a limit, and when it lifts
    rested: Mapping[str, float] = {}  # those at rest, since when
    asked: Mapping[tuple[str, str], float] = {}  # who asked whom with no answer yet, when
    fresh: frozenset[str] = frozenset()  # teams just made that no word to all was said in yet
    written: Mapping[str, float] = {}  # when you last wrote to each, before what is new now; 0: never; not in it: not known


# --- where a message ends beside a head ------------------------------------------------------------------------------


def _perch(seconds: float, spot, by, over: bool = True) -> Door:
    """An arriving that ends at a place of its own beside the head or over it. spot, by: from the head's radius to
    (right, down) from its middle, both in pixels: the place, and what the message leaps by."""
    def points(r: float, way: Compass) -> list[tuple[float, float, float]]:
        def along(q: tuple[float, float]) -> tuple[float, float]:
            x, y = q[0] / r, q[1] / r
            return x * way.x + y * way.y, x * way.up_x + y * way.up_y

        (cx, cy), (ax, ay), out = along(by(r)), along(spot(r)), []
        for i in range(7):
            g, h = i / 6, 1 - i / 6
            out.append((h * h + 2 * h * g * cx + g * g * ax, 2 * h * g * cy + g * g * ay, mix(1.1, 0.5, g)))
        return out

    return Door(0, points, lambda u, out, up, before: Now(mix(1, 0.8, u), over=over), turned=True, seconds=seconds)


MOST = 5  # blocks in one
LEFT, RIGHT = -1, 1  # of a head: where they stand, and where when a name or a head is in the way there
RISES, DROPS, FARTHEST = 2, 2, 42  # or so many places higher or lower at the most, and so many pixels farther out when lower


def _stack_spot(r: float, level: float, scale: float = 1.0, cell: float = CELL) -> tuple[float, float]:
    """cell: a square's on this screen, scale and all."""
    return -(r + 13.5 * scale), r - scale - 1.5 * cell - level * (3 * cell + scale)


def _note_spot(r: float, level: float, scale: float = 1.0, cell: float = CELL) -> tuple[float, float]:
    """Beside your ring: farther apart than on a head's stack, there is an edge round some."""
    return -(r + 15 * scale), r - scale - 1.5 * cell - level * (3 * cell + 4 * scale)


def _glass_spot(r: float, scale: float = 1.0) -> tuple[float, float]:
    return -(r + 21 * scale), r - 1.5 * scale


class Place(NamedTuple):
    """Where beside a head they stand: which side, how many blocks lower (-: higher), and how much farther out."""

    side: int = LEFT
    drop: int = 0
    out: int = 0

    @property
    def far(self) -> float:
        """How much less it is wanted than beside the head, at the left."""
        return (self.side == RIGHT) + abs(self.drop) + (self.out / 5 if self.out > 0 else -self.out / 9)


BESIDE = Place()
HATTED = 1.75  # radii: how high over a head's middle its hat and its context's line are passed


def _door(level: int, place: Place, yours: bool = False) -> str:
    """The arriving at that block's place, by its name in ARRIVALS."""
    name = f"{'beside you' if yours else 'on the stack'} {level}" + ("" if place == BESIDE else f" {tuple(place)}")
    if name not in ARRIVALS:
        spot, (x, y) = _note_spot if yours else _stack_spot, (-0.6, -3.6) if yours else (-0.5, -4.6)

        def there(r: float) -> tuple[float, float]:
            across, down = spot(r, level - place.drop)
            return place.side * (place.out - across), down

        ARRIVALS[name] = _perch(0.62, there, lambda r: (-place.side * x * r, y * r))
    return name


ARRIVALS["over a sleeper"] = _perch(0.5, lambda r: (0, -2.7 * r), lambda r: (0, -2.6 * r))
ARRIVALS["into the glass"] = _perch(0.6, lambda r: (_glass_spot(r)[0], r - 34), lambda r: (-10, -3 * r), over=False)
ARRIVALS["into the glass at the right"] = _perch(0.6, lambda r: (-_glass_spot(r)[0], r - 34), lambda r: (10, -3 * r), over=False)
ARRIVALS["on the hat"] = _perch(0.46, lambda r: (0, -1.5 * r), lambda r: (0, -4.2 * r))
CELLS = 2.15  # radii: how far from the speaker its cells stand before they go
LEAVES["from a cell"] = Door(0, lambda r, way: [(CELLS, 0, 0.5), (CELLS - 0.05, 0, 0.5)], seconds=0.2)
DIVIDES = 3.0  # seconds till the cells go


def _plain(**more):
    return replace(KINDS["plain"], like="plain", quicker=True, **more)


def _over_the_bridge(gap: float) -> list[tuple[float, float, float]]:
    pace = max(1.0, gap / (105 * 4.5))  # a long way takes no longer than that many seconds
    return [(0, 8, pace), (gap, 8, pace)]


def _waits(level: int, place: Place) -> Way:
    return _plain(arrive=_door(level, place), lasts=(0.3, 0.3), part=0.7)


def _tells(level: int, place: Place, needs: bool) -> Way:
    """To you: it goes as plain words do, or as a question."""
    arrive = _door(level, place, True)
    return replace(KINDS["question"], like="question", arrive=arrive, lasts=(0.3, 0.3), part=0.8) if needs else \
        _plain(arrive=arrive, lasts=(0.3, 0.3), part=0.7)


WAKES = _plain(arrive="over a sleeper", lasts=(0.34, 0.34), part=0.8)
RUNS_DOWN = {side: _plain(arrive=f"into the glass{end}", lasts=(0.3, 0.3), part=0.8) for side, end in ((LEFT, ""), (RIGHT, " at the right"))}
BRIDGE = replace(KINDS["plain"], like="plain", breath=0.95, lasts=(0.34, 0.34), part=0.85, speed=105, points=_over_the_bridge, quicker=False)
DIVIDED = replace(KINDS["all"], like="all", leave="from a cell", breath=DIVIDES, lasts=(0.36, 0.36), part=0.8, points=KINDS["plain"].points,
                  aimed=lambda gap, site: [(CELLS * site.ra - site.ra, 0, 0.6), (0.4 * gap, 12, 1.1), (0.7 * gap, 5, 1), (gap, 0, 0.7)])
SEEDS = replace(KINDS["all"], like="all", leave="hop", arrive="on the hat", lasts=(0.26, 0.26), part=0.6, points=KINDS["plain"].points)


# --- a scene ------------------------------------------------------------------------------------------------------------


@dataclass
class Shown:
    under: list[Square] = field(default_factory=list)
    over: list[Square] = field(default_factory=list)

    def box(self) -> QRect | None:
        """What of the screen they touch."""
        every = [*self.under, *self.over]
        if not every:
            return None
        xs, ys, half = [q[0] for q in every], [q[1] for q in every], max(q[2] for q in every) / 2 + 2
        left, top = min(xs) - half, min(ys) - half
        return QRectF(left, top, max(xs) + half - left, max(ys) + half - top).toAlignedRect()


class Stage:
    """The map as the scenes see it."""

    def __init__(self, space: GraphSpace) -> None:
        self.space = space

    def spot(self, key: str) -> Spot | None:
        n = self.space.space.nodes.get(key)
        if n is None or n.gone is not None:
            return None
        at = self.space.to_screen(n.x, n.y)
        return Spot(at.x(), at.y(), n.radius * self.space.cam.s)

    def hat(self, key: str) -> float:
        """How far over a head's middle what it wears ends."""
        n, at = self.space.space.nodes[key], self.spot(key)
        r = at.r if at is not None else 0.0
        return r * (1.55 if wearing(key, n.lead) in jobgear.TALL else 1.16)

    def words(self, key: str) -> tuple[float, float, float, float] | None:
        """Where a head's name is and what it does, at their own size at any zoom: left, top, right, bottom. None: too far
        away for them."""
        n, at = self.space.space.nodes[key], self.spot(key)
        if at is None or self.space.cam.s <= NAMED:
            return None
        return at.x - n.half, at.y + at.r, at.x + n.half, at.y + at.r + n.below - 2 * n.radius

    def others(self, keys: Iterable[str]) -> list[tuple[float, float, float, float]]:
        """Where all heads but these are, and their words: left, top, right, bottom."""
        out = []
        for key in self.space.space.nodes.keys() - set(keys):
            if (at := self.spot(key)) is not None:
                out.append((at.x - at.r, at.y - at.r, at.x + at.r, at.y + at.r))
                if (words := self.words(key)) is not None:
                    out.append(words)
        return out

    def colour(self, key: str) -> str:
        n = self.space.space.nodes.get(key)
        return self.space.colour_of(n) if n is not None else look.MUTED

    def line(self, a: str, b: str) -> Line | None:
        if self.spot(a) is None or self.spot(b) is None:
            return None
        way = self.space.way_of(a, b)
        return Line([(q.x(), q.y()) for q in (self.space.to_screen(x, y) for x, y in way)]) if len(way) > 1 else None

    @property
    def ratio(self) -> float:
        return self.space.devicePixelRatioF()

    @property
    def scale(self) -> float:
        return self.space.flows.size()

    def stands(self, keys: Iterable[str]) -> tuple:
        """All that a scene's places depend on but the time."""
        cam, nodes = self.space.cam, self.space.space.nodes
        return (cam.x, cam.y, cam.s, self.ratio, *((n.x, n.y, n.half, n.below) for key in keys if (n := nodes.get(key)) is not None))


def _over(a: Box, b: Box) -> float:
    """How much of each other two boxes cover."""
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def _square(x: float, y: float, ink: QColor, size: float, scale: float, ratio: float) -> Square:
    return Square(x, y, full_at(ratio, scale) if size >= 1 else SIDE * scale * size, ink)


class Act:
    """One small scene; its times are the space's clock's."""

    keys: tuple[str, ...] = ()  # the heads it depends on
    start = 0.0
    end = math.inf  # and then it is let go

    def moves(self, now: float) -> bool:
        return True

    def next(self, now: float) -> float:
        """When it moves again, while it does not."""
        return math.inf

    def stands(self, stage: Stage) -> tuple:
        """All that its places depend on but the time."""
        return stage.stands(self.keys)

    def heads(self, now: float) -> Iterable[str]:
        """Those that do something in it just now."""
        return ()

    def show(self, now: float, stage: Stage) -> Shown:
        return Shown()

    def hold(self, key: str, q: Held, now: float, state: str) -> None:
        """What it does to a head."""


# --- 1. not read yet: a stack beside a busy head -----------------------------------------------------------------------


def _block(weight: float) -> tuple[str, ...]:
    n = 3 + round(3 * weight)  # the longer the message, the broader
    return "3" + "4" * (n - 2) + "3", "2" + "3" * (n - 2) + "2", "1" + "2" * (n - 2) + "1"


GULP, GOES = 0.62, 0.34  # seconds from one that is swallowed to the next, and what one takes
GLANCE = 0.8  # it looks at one that has just come


def _land(t: float) -> float:
    """What has just come down gives a little."""
    return ring(t, 2.6, 8)


@dataclass(eq=False)
class Block:
    unread: Unread
    ink: str
    into: float | None = None  # its squares gather from then; None: its message has not set out yet
    on: float = -math.inf  # it lies
    read: bool = False  # before it was seen to come
    beside: bool = True  # its message ends here and not in the head
    gone: float = math.inf  # it is swallowed from then
    called: bool = False  # its message knows its place
    ride: Going | None = None  # it goes with this one of yours

    @property
    def leaves(self) -> bool:
        return self.gone < math.inf or self.ride is not None


class Stack(Act):
    spot = staticmethod(_stack_spot)

    def __init__(self, key: str) -> None:
        self.key, self.keys = key, (key,)
        self.blocks: list[Block] = []  # from below
        self.where = BESIDE
        self.end = math.inf

    def stands(self, stage: Stage) -> tuple:
        return self.where, *super().stands(stage)

    def covers(self, at: Spot, where: Place, stage: Stage) -> Box:
        """What it covers there, still."""
        s, cell = stage.scale, cell_at(stage.ratio, stage.scale)
        many = min(MOST, len(self.lying()))
        (x, low), (_, high) = self.spot(at.r, -where.drop, s, cell), self.spot(at.r, max(0, many - 1) - where.drop, s, cell)
        half = max((len(_block(b.unread.weight)[0]) for b in self.blocks), default=3) * cell / 2 + s
        x = where.side * (where.out - x)
        return at.x + x - half, at.y + high - 1.5 * cell - s, at.x + x + half, at.y + low + 1.5 * cell

    def tell(self, unread: Sequence[Unread], colour, now: float, quiet: bool) -> None:
        """What is not read now. quiet: nothing of it is shown happening."""
        if quiet:
            self.blocks = [b for b in self.blocks if b.gone == math.inf and b.into is not None]
        kept, left = {u.id for u in unread}, max((b.gone + GULP for b in self.blocks if b.gone < math.inf), default=0.0)
        for b in list(self.blocks):
            if b.unread.id in kept or b.leaves:
                continue
            if quiet or (b.into is not None and b.into > now and not b.beside):
                self.blocks.remove(b)  # it went into the head and was read there
            elif b.into is None:
                b.read = True
            else:
                b.gone = left = max(left, now + 0.35, b.on + 0.35)
                left += GULP
        known = {b.unread.id for b in self.blocks}
        for u in unread:
            if u.id not in known:
                self.blocks.append(Block(u, colour(u.sender) if u.sender else look.MUTED, now - 1 if quiet else None))
        if self.blocks and not quiet and all(b.gone < math.inf for b in self.blocks):
            self.end = max(b.gone for b in self.blocks) + 3.0
        else:
            self.end = math.inf if self.blocks else now

    def swallow(self, b: Block, now: float) -> None:
        b.gone = max(now + 0.35, b.on + 0.35, max((o.gone + GULP for o in self.blocks if o.gone < math.inf), default=0.0))
        self.end = max(b.gone + 3.0, self.end if self.end < math.inf else 0.0) if all(o.gone < math.inf for o in self.blocks) else math.inf

    def level(self, sender: str) -> int:
        """Which place the next message of this one is to have."""
        for k, b in enumerate(self.lying()):
            if b.into is None and b.unread.sender == sender and not b.called:
                return k
        return -1

    def brings(self, g: Going, b: Block) -> bool:
        """Whether this message on its way may be that one."""
        return g.b == self.key and g.a == b.unread.sender

    def lying(self) -> list[Block]:
        return [b for b in self.blocks if not b.leaves]

    def claim(self, going: Sequence[Going], taken: set[Going], now: float) -> None:
        """Each new one lies there once its message is: that comes to the stack, or, to one that was at rest, went in."""
        for b in list(self.blocks):
            if b.into is not None:
                continue
            g = next((g for g in going if self.brings(g, b) and g not in taken), None)
            if g is not None:
                taken.add(g)
                if g.flow is None:
                    continue
            b.beside = g is None or g.special.startswith("waits")
            if b.read and (g is None or not b.beside):
                self.blocks.remove(b)
                continue
            if g is None:
                b.into, b.on = now, now + 0.3
            elif b.beside:
                b.into, b.on = g.flow.lands + 0.86 * g.flow.bodies[0].path.into, g.flow.end + 0.02
            else:  # it went into the head: only if it is not read then either
                b.into = g.flow.end + (5.0 if g.special == "wakes" else 0.6)
                b.on = b.into + 0.3
            if b.read:
                self.swallow(b, now)
        if not self.blocks:
            self.end = now

    def moves(self, now: float) -> bool:
        return any(b.into is None or now < b.on + GLANCE + 0.2 or b.leaves for b in self.blocks)

    def heads(self, now: float) -> Iterable[str]:
        return (self.key,) if any((b.into or math.inf) < now < b.on + GLANCE + 0.2 or b.gone - 0.6 < now for b in self.blocks) else ()

    def takes(self, b: Block) -> float:
        """Seconds one that goes is seen."""
        return GOES

    def goes(self, b: Block, x: float, y: float, at: Spot, now: float, stage: Stage) -> tuple[float, float, float]:
        """Where one that goes is, from the head's middle, and how far it is gone."""
        u = (now - b.gone) / GOES
        return mix(x, 2 * self.where.side, smooth(u)), mix(y, 2, smooth(u)) - 30 * u * (1 - u), u

    def edge(self, b: Block) -> QColor | None:
        """What is round it."""
        return None

    def show(self, now: float, stage: Stage) -> Shown:
        at, out, s = stage.spot(self.key), Shown(), stage.scale
        if at is None:
            return out
        came = max((b.on for b in self.blocks if b.on < now), default=-math.inf)
        lean, hidden, cell = 1.1 * wag(now - came, 1.7, 2.2), 0, cell_at(stage.ratio, s)
        for i, b in enumerate(self.blocks):
            if b.into is None or now < b.into or now > b.gone + self.takes(b):
                continue
            level, fall = float(i), 0.0
            for under in self.blocks[:i]:  # the lowest was there first and goes first: the others drop
                d = now - under.gone - 0.12
                level -= clamp(d / 0.16) ** 2
                fall = max(fall, abs(_land(d - 0.16)))
            if level > MOST - 0.5:
                hidden += 1
                continue
            x, y = self.spot(at.r, level - self.where.drop, s, cell)
            x = self.where.side * (self.where.out - x)
            on, soft, u = clamp((now - b.into) / max(0.05, b.on - b.into)), _land(now - b.on) * 1.6 + fall * 1.6, 0.0
            if now > b.gone:
                x, y, u = self.goes(b, x, y, at, now, stage)
            rows = _block(b.unread.weight)
            wide = len(rows[0])
            if (edge := self.edge(b)) is not None and on >= 1 and not u:
                side = cell + 2 * max(1, whole(EDGE * s * stage.ratio)) / stage.ratio  # the same on all sides of it
                out.under += [Square(at.x + x + lean * i + (c - (wide - 1) / 2) * cell, at.y + y + soft + (j - 1) * cell,
                                     side, edge) for j in range(3) for c in range(wide) if j != 1 or c in (0, wide - 1)]
            for j, row in enumerate(rows):
                for c, mark in enumerate(row):
                    seen = smooth((on * 1.35 - chance(c * 31 + j * 977) * 0.9 - (2 - j) * 0.05) / 0.3) * (1 - 0.45 * u) if on < 1 or u else 1.0
                    if seen > 0.2:
                        out.under.append(_square(at.x + x + lean * i + (c - (wide - 1) / 2) * cell, at.y + y + soft + (j - 1) * cell,
                                                 tone(b.ink, int(mark)), seen, s, stage.ratio))
        if hidden:  # there are more
            x, y = self.spot(at.r, MOST - self.where.drop, s, cell)
            out.under += [_square(at.x + self.where.side * (self.where.out - x) + k * 2 * cell, at.y + y + 1.5 * cell, tone(look.MUTED, 3), 1, s, stage.ratio) for k in (-1, 0, 1)]
        return out

    def hold(self, key: str, q: Held, now: float, state: str) -> None:
        for b in self.blocks:
            if b.into is not None and b.on > -math.inf:
                t = now - b.on
                g = between(-0.05, 0.1, 0.55, GLANCE, t)  # a glance: later
                q.look(self.where.side, 0.4, g)
                q.tilt += 3 * g * self.where.side
                q.y += 0.03 * _land(t)
        gone = [b.gone for b in self.blocks if b.gone < math.inf]
        if not gone:
            return
        first, last = min(gone), max(gone)
        on = between(first - 0.5, first - 0.25, last + 0.2, last + 0.5, now)  # now it has time
        q.look(0.95 * self.where.side, 0.5, on)
        q.tilt, q.x, q.lid = q.tilt + 8 * on * self.where.side, q.x + 0.10 * on * self.where.side, mix(q.lid, 1, on)
        for at in gone:
            t = now - at
            q.x += self.where.side * 0.16 * between(-0.12, 0.02, 0.1, 0.3, t)
            q.tall += 0.10 * between(-0.12, 0.04, 0.16, 0.26, t) - 0.22 * ring(t - 0.26, 2.6, 8)
            q.wide += 0.06 * between(0.2, 0.3, 0.4, 0.6, t)
            q.toss(t - 0.26, 0.3, 0.26)
        done = now - last - 0.62
        q.hop(done, 0.42, 0.3)
        q.toss(done - 0.12, 0.45, 0.36)
        q.be("glad", between(-0.05, 0.1, 1.5, 1.9, done))


# --- the notes left for you: a stack beside your ring ------------------------------------------------------------------

EDGE = 1.4  # pixels of red round one that needs something


class Notes(Stack):
    """Yours stay till you have dealt with them. One you answered goes back with your message, the others go into your ring."""

    spot = staticmethod(_note_spot)
    RED = QColor(look.RED)

    def tell(self, unread: Sequence[Unread], colour, now: float, quiet: bool) -> None:
        super().tell(unread, colour, now, quiet)
        for b in self.blocks:
            if b.into is None and b.unread.stands:
                b.into, b.on = now, now + 0.3
        self.end = math.inf if self.blocks else now

    def swallow(self, b: Block, now: float) -> None:
        super().swallow(b, now)
        self.end = math.inf

    def brings(self, g: Going, b: Block) -> bool:
        return g.special == "waits" and super().brings(g, b)

    def call(self, sender: str) -> int:
        """The place of this one's next note, for its message; -1: none is free that is seen."""
        k = self.level(sender)
        if k >= 0:
            self.lying()[k].called = True
        return k if k < MOST else -1

    def answer(self, going: Going, now: float) -> None:
        """A message of yours to one whose note you have just put away takes it along."""
        for b in self.blocks:
            if b.unread.sender == going.b and b.ride is None and now < b.gone < math.inf:
                b.ride, b.gone = going, math.inf

    def claim(self, going: Sequence[Going], taken: set[Going], now: float) -> None:
        for b in self.blocks:
            if b.ride is None or b.gone < math.inf:
                continue
            if (flow := b.ride.flow) is not None:
                b.gone = flow.start + flow.bodies[0].out + self.behind(flow) - 0.3
            elif b.ride not in going:  # it was not seen on its way
                b.ride, b.gone = None, now
        self.blocks = [b for b in self.blocks if now < b.gone + self.takes(b) + 0.8]  # they come and go all day: none is kept
        super().claim(going, taken, now)

    @staticmethod
    def behind(flow: Flow) -> float:
        """So long after your message's nose, just after its tail."""
        return flow.bodies[0].lasts + 0.06

    def takes(self, b: Block) -> float:
        return GOES if b.ride is None or b.ride.flow is None else 0.3 + b.ride.flow.bodies[0].path.seconds

    def goes(self, b: Block, x: float, y: float, at: Spot, now: float, stage: Stage) -> tuple[float, float, float]:
        if b.ride is None or b.ride.flow is None:
            return super().goes(b, x, y, at, now, stage)
        t, seconds = now - b.gone - 0.3, b.ride.flow.bodies[0].path.seconds
        to, k = stage.space.flows.along(b.ride, max(0.0, t)), smooth((now - b.gone) / 0.5)
        return mix(x, to[0] - at.x, k), mix(y, to[1] - at.y, k), clamp((t - seconds + 0.25) / 0.25)

    def edge(self, b: Block) -> QColor | None:
        return self.RED if b.unread.needs else None

    def heads(self, now: float) -> Iterable[str]:
        return ()  # your ring has no face


# --- 2. long asleep: tickled awake ---------------------------------------------------------------------------------------

PILE = [(i, j) for j, (a, b) in enumerate(((-4, 4), (-3, 3), (-2, 2), (-1, 0))) for i in range(a, b + 1)]


class Wake(Act):
    def __init__(self, g: Going, flow: Flow, stage: Stage) -> None:
        self.a, self.b, self.keys, self.ink = g.a, g.b, (g.b,), stage.colour(g.a)
        self.start = flow.start
        self.falls = flow.lands + 0.8 * flow.bodies[0].path.into
        self.sneeze = self.falls + 2.25
        self.back = self.sneeze + 1.0  # what was said goes in at last
        self.end = self.back + 3.0

    def lands(self, k: int) -> float:
        return self.falls + 0.05 + 0.72 * k / len(PILE) + 0.12 * chance(k + 5)

    def moves(self, now: float) -> bool:
        return now < self.end

    def heads(self, now: float) -> Iterable[str]:
        return (*((self.b,) if now > self.start else ()), *((self.a,) if now > self.sneeze - 0.05 else ()))

    def show(self, now: float, stage: Stage) -> Shown:
        at, out, s, ds = stage.spot(self.b), Shown(), stage.scale, now - self.sneeze
        if at is None or now < self.falls - 0.3 or now > self.back + 1.0:
            return out
        r, top = at.r, -stage.hat(self.b)
        breath = 0.06 * between(-0.95, -0.7, -0.6, -0.5, ds) + 0.16 * between(-0.45, -0.1, -0.02, 0.02, ds)
        itch = between(-1.25, -0.9, -0.1, 0, ds)
        into = out.under if now > self.back - 0.02 else out.over
        rims = []
        for k, (i, j) in enumerate(PILE):
            t = now - self.lands(k)
            if t < -0.34:
                continue
            h, e = chance(k * 7 + 1), chance(k * 7 + 2)
            px, py, size = (i + (0.5 if j % 2 else 0)) * CELL * s, top - (j * CELL - 0.09 * i * i) * s, 1.0
            if ds < 0:  # it falls, lies there and wriggles
                u = clamp((t + 0.34) / 0.34)
                x = px + ((h - 0.5) * 16 * -t / 0.34 if t < 0 else 0.0) + 1.3 * itch * sin(now * 34 + k * 2)
                y = py + (-(1.5 * r + 6 - j * CELL) * (1 - u * u) if t < 0 else -1.6 * abs(_land(t)))
                y -= 2.2 * itch * max(0.0, sin(now * 27 + k * 1.7)) + breath * r * 1.9
                size = smooth((t + 0.34) / 0.12)
                rims.append(Square(at.x + x, at.y + y, SIDE * s * size + 1.6, GROUND))
            else:  # blown away, and then in
                u, a = clamp(ds / (self.back - self.sneeze)), -pi / 2 + i / 4.5 * 1.35 + (e - 0.5) * 0.5
                far, gone = r * (1.7 + 1.5 * h), smooth((now - self.back - 0.5 * h) / 0.34)
                if gone >= 1:
                    continue
                out_ = 1 - (1 - u) ** 3
                x = mix(px + cos(a) * far * out_ * 1.25, 0, gone)
                y = mix(py + sin(a) * far * out_ * 0.8 + 15 * u * u, 0.1 * r, gone)
                size = 1 - 0.5 * gone
            into.append(_square(at.x + x, at.y + y, tone(self.ink, 1 + (k + j) % 4), size, s, stage.ratio))
        out.over[:0] = rims
        return out

    def hold(self, key: str, q: Held, now: float, state: str) -> None:
        s = now - self.sneeze
        if key == self.a:
            q.be("startled", 0.8 * between(0, 0.1, 0.5, 0.7, s))
            q.hop(s - 0.04, 0.22, 0.22)
            q.be("glad", between(0.7, 0.9, 2.2, 2.6, s))
            return
        if s < 0 and state != "idle":  # at work already, it says: its eyes open with the sneeze all the same
            asleep = 1 - rise(-0.02, 0.05, s)
            q.lid, q.tilt = min(q.lid, 1 - asleep), mix(q.tilt, -5, asleep)
            q.look(0, 0, asleep)
        for k in range(len(PILE)):
            t = now - self.lands(k)
            if 0 < t < 0.6:
                q.tall -= 0.012 * _land(t)
        itch, draws = between(-1.25, -0.9, -0.5, -0.3, s), between(-0.45, -0.1, -0.02, 0.03, s)
        q.tilt += 2.6 * itch * sin(now * 30) + 7 * draws
        q.x += 0.025 * itch * sin(now * 37)
        q.tall += 0.10 * between(-0.95, -0.7, -0.6, -0.5, s) + 0.24 * draws - 0.42 * ring(s, 2.2, 5)
        q.y += 0.14 * ring(s, 2.2, 6) - 0.06 * draws
        q.tilt -= 10 * ring(s, 1.8, 5)
        q.toss(s, 1.0, 0.55)
        if s <= 0:
            return
        up = rise(0.03, 0.12, s) * (1 - rise(3.0, 3.6, s))
        q.be("woken", up)
        q.tilt += 5 * up
        q.be("startled", between(0.03, 0.1, 0.75, 0.95, s))
        if s > 0.1:
            q.lid = min(q.lid, 1 - between(0.72, 0.78, 0.8, 0.88, s) - between(0.95, 1.0, 1.02, 1.1, s))
        q.look(sin(now * 7) * 0.6, -0.5, between(0.2, 0.4, 0.9, 1.1, s))
        g = now - self.back - 0.25
        if g > 0:
            on = 1 - rise(0.65, 0.8, g)
            q.tall -= 0.09 * on * abs(sin(pi * 4.6 * g))
            q.wide += 0.06 * on
        q.hop(g - 0.8, 0.4, 0.3)
        q.toss(g - 0.9, 0.4, 0.34)
        q.be("glad", between(0.75, 0.9, 2.0, 2.4, g))


# --- 3. a question nobody answers: a snail --------------------------------------------------------------------------------


ROOM = 16.0  # the least a snail has to go, pixels


class Crawl(Act):
    """A snail on the way from who owes the answer to who asked, a step now and then (pixelspecials.Snail)."""

    def __init__(self, asker: str, owing: str, start: float) -> None:
        self.asker, self.owing, self.keys, self.start = asker, owing, (asker, owing), start
        self.answer: Flow | None = None
        self.snail: Snail | None = None
        self.laid: tuple = ()
        self.hit = self.end = math.inf

    def stands(self, stage: Stage) -> tuple:
        return stage.stands(stage.space.space.nodes)  # it keeps off those it passes too

    def at(self, stage: Stage) -> Snail | None:
        """It, over the map as it is now."""
        stands = self.stands(stage)
        if self.laid != stands:
            self.laid, line, one, other = stands, stage.line(self.owing, self.asker), stage.spot(self.owing), stage.spot(self.asker)
            self.snail = None
            if line is not None and one is not None and other is not None and line.long - one.r - other.r > 75:
                words = [box for key in self.keys if (box := stage.words(key)) is not None]
                snail = Snail([row[:2] for row in line.rows], (one.r, other.r), stage.colour(self.owing), self.start, STEP, words,
                              stage.others(self.keys), stage.scale)
                if snail.room >= ROOM:  # else there is only the words to stand on
                    self.snail = snail
                    if self.answer is not None:
                        snail.answered(self.answer)
        return self.snail

    def answered(self, flow: Flow, stage: Stage) -> None:
        self.answer = flow
        snail = self.at(stage)
        if snail is None:
            self.end = flow.start
        else:
            snail.answered(flow)
            self.hit, self.end = snail.hit, snail.end + 2.5

    def _step(self, now: float) -> tuple[int, float]:
        since = now - self.start - Snail.WAKES
        done = int(max(0.0, since) // STEP)
        return done, since - done * STEP

    def moves(self, now: float) -> bool:
        done, at = self._step(now)
        return self.answer is not None or now - self.start < Snail.WAKES or done < Snail.STEPS and at < 1.3

    def next(self, now: float) -> float:
        done, _ = self._step(now)
        return min(self.end, self.start + Snail.WAKES + (done + 1) * STEP if done + 1 < Snail.STEPS else math.inf)

    def heads(self, now: float) -> Iterable[str]:
        return (self.asker,) if self.moves(now) else ()

    def show(self, now: float, stage: Stage) -> Shown:
        snail = self.at(stage)
        return Shown(snail.squares(now, stage.ratio)) if snail is not None else Shown()

    def hold(self, key: str, q: Held, now: float, state: str) -> None:
        if key != self.asker or self.snail is None:
            return
        row, there = self.snail.line.rows[0], self.snail.line.rows[-1]
        d = math.hypot(row[0] - there[0], row[1] - there[1]) or 1.0
        done, at = self._step(now)
        if self.answer is None and done < Snail.STEPS:  # a look at it as it moves, and a sigh once it has waited for long
            on = between(0.05, 0.3, 0.9, 1.3, at)
            q.look((row[0] - there[0]) / d, (row[1] - there[1]) / d, on)
            if done > 3:
                q.lid = mix(q.lid, 0.62, on)
                q.tall += 0.06 * between(0.3, 0.6, 0.7, 1.1, at)
        t = now - self.snail.end
        if t > 0:
            q.hop(t - 0.5, 0.4, 0.3)
            q.toss(t - 0.6, 0.4, 0.32)


# --- 4. at its limit: the message is the sand of a glass ------------------------------------------------------------------

BULB = [(i, j) for j, w in ((9, 2), (8, 2), (7, 2), (6, 1)) for i in (0, -1, 1, -2, 2) if abs(i) <= w]  # the lower bulb, from below
FALL = 0.42  # seconds a grain takes
GLASS = "#b9b9c4"


class Glass(Act):
    STAND, FILLS = 0.7, 0.75  # seconds to be built, and to be filled

    def __init__(self, key: str, start: float, quiet: bool) -> None:
        self.key, self.keys, self.start = key, (key,), start
        self.into = -math.inf if quiet else math.inf  # the sand comes; inf: its message is still on its way
        self.from_, self.till = start, start + 60.0  # it runs
        self.inks: list[str] = [look.MUTED]
        self.over = math.inf  # the limit has lifted
        self.quiet = quiet
        self.where = BESIDE

    def stands(self, stage: Stage) -> tuple:
        return self.where, *super().stands(stage)

    def lying(self) -> list[str]:
        return self.inks if self.over == math.inf else []

    def covers(self, at: Spot, where: Place, stage: Stage) -> Box:
        s, cell = stage.scale, cell_at(stage.ratio, stage.scale)
        x, y = _glass_spot(at.r, s)
        x *= -where.side
        return at.x + x - 4.5 * cell, at.y + y - 12 * cell, at.x + x + 4.5 * cell, at.y + y

    @property
    def full(self) -> float:
        return self.into + self.FILLS

    @property
    def goes(self) -> float:
        return self.over + 0.45

    def turn(self, k: int) -> float:
        """When a grain is through: evenly over the time till the limit lifts, the first one from where it stands."""
        return max(self.full if self.into > -math.inf else -math.inf, self.from_ + (k + 0.2) / len(BULB) * (self.till - self.from_))

    def lift(self, now: float) -> None:
        if self.over == math.inf:
            self.over = max(now, self.full if self.into < math.inf else now)
            self.end = self.over + 4.0

    def moves(self, now: float) -> bool:
        if self.over < math.inf or self.into == math.inf or now < max(self.full, self.start + self.STAND) + 0.1:
            return True
        return any(turn - FALL <= now <= turn + 0.05 for turn in map(self.turn, range(len(BULB))))

    def next(self, now: float) -> float:
        return min((turn - FALL for turn in map(self.turn, range(len(BULB))) if turn - FALL > now), default=math.inf)

    def heads(self, now: float) -> Iterable[str]:
        return (self.key,) if self.over < math.inf or self.into - 0.3 < now < self.into + 1.5 else ()

    def show(self, now: float, stage: Stage) -> Shown:
        at, out, s = stage.spot(self.key), Shown(), stage.scale
        if at is None:
            return out
        x0, y0 = _glass_spot(at.r, s)
        x0, y0, cell = at.x - self.where.side * x0, at.y + y0, cell_at(stage.ratio, s)
        t = now - self.over
        shake, bump, away = 4.4 * wag(t - 0.02, 3.2, 5) * s, 5 * between(0, 0.1, 0.12, 0.28, t) * s, smooth((now - self.goes - 0.5) / 0.35)
        built = 1.0 if self.quiet else clamp((now - self.start - 0.1) / self.STAND)
        if away < 1:
            out.under += stamp("s-hourglass", x0 + shake, y0 - bump, GLASS, frame=0, built=built, home=lambda i: (x0, y0 - 13 * s), fall=away,
                               ratio=stage.ratio, scale=s)
        for k, (i, j) in enumerate(BULB):  # the same squares all the time: into the upper bulb, down one by one, and home
            h, e = chance(k * 3 + 1), chance(k * 3 + 2)
            up, low = (x0 + i * cell, y0 - j * cell), (x0 + i * cell, y0 + (j - 10) * cell)
            u = (now - self.into - 0.5 * (1 - (j - 6) / 4) - 0.12 * h) / 0.2
            if u <= 0:
                continue
            x, y, size = mix(x0 + (h - 0.5) * 12, up[0], smooth(u)), mix(y0 - 42 * s, up[1], min(1.0, u) ** 2), 1.0
            f = clamp((now - self.turn(k) + FALL) / FALL)
            if f > 0:
                neck, g, d = (x0, y0 - 5 * cell), clamp(f / 0.4), clamp((f - 0.4) / 0.6)
                x = mix(up[0], neck[0], smooth(g)) if f < 0.4 else mix(neck[0], low[0], smooth((d - 0.6) / 0.4))
                y = mix(up[1], neck[1], g) if f < 0.4 else mix(neck[1], low[1], d * d)
            go = (now - self.goes - 0.35 * e) / 0.42
            if go >= 1:
                continue
            if go > 0:
                v = smooth(go)
                x, y, size = mix(x, at.x, v), mix(y, at.y, v) - 60 * go * (1 - go), 1 - 0.3 * go
            else:
                y -= bump
            out.under.append(_square(x + shake, y, tone(self.inks[k % len(self.inks)], (3, 3, 2)[k % 3]), size, s, stage.ratio))
        return out

    def hold(self, key: str, q: Held, now: float, state: str) -> None:
        sees = now - self.into
        peek = clamp(between(-0.2, 0, 1.1, 1.4, sees) + between(-0.1, 0.1, 0.95, 1.25, now - self.over))
        q.be("woken", rise(0, 0.2, peek))
        q.look(self.where.side, 0.2, peek)
        q.tilt += 5 * peek * self.where.side
        t = now - self.over
        if t <= 0:
            return
        q.be("startled", between(0, 0.08, 0.4, 0.55, t))
        q.hop(t, 0.3, 0.3)
        g = now - self.goes - 0.5
        q.wide += 0.05 * ring(g, 3, 5)
        q.hop(g - 0.4, 0.45, 0.32)
        q.toss(g - 0.5, 0.45, 0.36)
        q.be("glad", between(0.3, 0.45, 2, 2.4, g))
        q.be("woken", between(-0.6, -0.5, 2.6, 3, g))


# --- 5. between two teams: a bridge that lays itself --------------------------------------------------------------------------

TILE, HELD = 26.0, 3  # pixels of one piece, and how many there are


class Bridge(Act):
    def __init__(self, g: Going, flow: Flow, stage: Stage) -> None:
        self.a, self.b, self.keys, self.start = g.a, g.b, (g.a, g.b), flow.start
        self.inks = stage.colour(g.a), stage.colour(g.b)
        line, (ra, rb) = flow.line, flow.rims
        self.room = max(40.0, line.long - ra - rb - 10)
        self.many = max(HELD, int(self.room // (TILE * stage.scale)))
        body = flow.bodies[0]
        zero, rows = flow.start + body.out, body.path.rows
        self.lift, self.land = [], []
        i = 0
        for j in range(self.many):
            if j + HELD < self.many:  # it leaps ahead once the message is past it
                far = (ra + 10 + (j + 1) * self.room / self.many) / line.long
                while i < len(rows) - 1 and rows[i][8] < far:
                    i += 1
                self.lift.append(zero + i / 60 + 0.45 * body.lasts)
            else:
                self.lift.append(flow.lands + 0.55 + (j - self.many + HELD) * 0.10)
            self.land.append(flow.start + 0.12 + 0.15 * j if j < HELD else self.lift[j - HELD] + 0.34)
        self.end = max(self.lift) + 0.6

    def show(self, now: float, stage: Stage) -> Shown:
        line, one, other, out, s = stage.line(self.a, self.b), stage.spot(self.a), stage.spot(self.b), Shown(), stage.scale
        if line is None or one is None or other is None:
            return out
        first = one.r + 5 * s
        size = (line.long - first - other.r - 5 * s) / self.many
        if size < 6:
            return out

        def middle(j: float) -> tuple[float, ...]:
            return line.at(first + (j + 0.5) * size)

        for j in range(self.many):
            landed, lifted, last = self.land[j], self.lift[j], j + HELD >= self.many
            if now < (landed - 0.3 if j < HELD else self.lift[j - HELD]) or now >= lifted and not last:
                continue
            if j >= HELD and now < landed:
                u = smooth((now - self.lift[j - HELD]) / 0.34)
                x, y, dx, dy, *_ = line.at(first + (mix(j - HELD, j, u) + 0.5) * size)
                self.tile(out.under, x, y - 136 * u * (1 - u) * s, j, size, dx, dy, 1.0, 0.0, s, stage.ratio)
                continue
            fall = clamp((now - lifted) / 0.5) if last else 0.0
            if fall < 1:
                x, y, dx, dy, *_ = middle(j)
                self.tile(out.under, x, y - 2 * abs(ring(now - landed, 3, 9)), j, size, dx, dy, clamp((now - landed + 0.3) / 0.3) if j < HELD else 1.0, fall, s, stage.ratio)
        return out

    def tile(self, out: list[Square], x: float, y: float, j: int, size: float, dx: float, dy: float, seen: float, fall: float, s: float,
             ratio: float) -> None:
        """One piece: a slab with a pier under it, along the way; where that is steep it is laid across."""
        cell = cell_at(ratio, s)
        n = max(3, round(size / cell))
        ink = _between(*self.inks, smooth(j / max(1, self.many - 1)))
        side = 1 if dx >= 0 else -1
        nx, ny = -dy * side, dx * side  # down from the way
        for i in range(n):
            for k in range(7):
                mid, pier = abs(i - (n - 1) / 2), n / 2 - 2 < i < n / 2 + 1
                if not (k < 2 or pier or k == 2 and mid < 3 or k == 6 and mid < 2.6):
                    continue
                h = chance(i * 17 + k * 5 + j * 101)
                there = 1 - smooth((fall * 1.3 - 0.3 * h) ** 2) if fall > 0.3 * h / 1.3 else smooth(seen * 1.5 - 0.5 * h)
                if there < 0.2:
                    continue
                along, down = (i - (n - 1) / 2) * cell, k * cell + 1.5 * s
                out.append(_square(x + dx * along + nx * down + (h - 0.5) * 24 * fall, y + dy * along + ny * down + 42 * fall * fall,
                                   tone(ink, 4 if k == 0 else 2 if k == 1 else 1), there, s, ratio))


def _between(a: str, b: str, u: float) -> str:
    one, two = QColor(a), QColor(b)
    u = round(u * 12) / 12  # a few steps: each is kept as its own colour
    return QColor(*(round(mix(x, y, u)) for x, y in zip(one.getRgb()[:3], two.getRgb()[:3]))).name()


# --- 6. to all: one cell that parts again and again ----------------------------------------------------------------------------


class Cells(Act):
    def __init__(self, g: Going, flow: Flow, stage: Stage) -> None:
        self.key, self.keys, self.start, self.turn = g.a, (g.a,), flow.start, g.turn
        self.ink, self.ways = stage.colour(g.a), [flow.toward]
        self.goes = flow.start + DIVIDES
        self.end = self.goes + 2.2

    def join(self, flow: Flow) -> None:
        self.ways = sorted((*self.ways, flow.toward))

    def at(self, i: int, t: float, r: float) -> tuple[float, float, float]:
        """Where a cell is, and how far it is there."""
        u1, u2, left = smooth((t - 0.95) / 0.7), smooth((t - 1.75) / 0.8), i < len(self.ways) / 2
        x, y = mix(0.8, -1.1 if left else 2.0, u1) * r, mix(-2.2, -1.95, u1) * r
        if u2 <= 0:
            return x, y, 0.0
        a0, a1 = math.atan2(y, x or 1e-3), math.atan2(self.ways[i][1], self.ways[i][0])
        d = (a1 - a0 + pi) % (2 * pi) - pi
        a, far = a0 + d * u2, mix(math.hypot(x, y), CELLS * r, u2) + 0.5 * r * sin(pi * u2) * (0.6 if abs(d) > 1 else 0.0)
        return cos(a) * far, sin(a) * far, u2

    def heads(self, now: float) -> Iterable[str]:
        return (self.key,)

    def show(self, now: float, stage: Stage) -> Shown:
        now = math.floor(now * 30) / 30  # it flows slowly: every other frame does
        at, out, t, s = stage.spot(self.key), Shown(), now - self.start, stage.scale
        gone = smooth((now - self.goes - 0.05) / 0.28)
        if at is None or t < 0.15 or gone >= 1:
            return out
        born, many, r, cell = smooth((t - 0.15) / 0.5), len(self.ways), at.r, cell_at(stage.ratio, s)
        cells = []
        for i in range(many):
            x, y, u = self.at(i, t, r)
            cells.append((x, mix(y, -0.6 * r, 1 - born), mix(230 / many, 78, u) * (1 + 0.10 * sin(t * 9 + i) * (1 - u)) * born * (1 - gone) * s * s))
        cores = set()
        if born > 0.7 and gone < 0.4:
            early = t + 0.13 * between(0.7, 1.1, 2.5, 2.8, t)
            for i in range(many):
                x, y, _ = self.at(i, early, r)
                gx, gy = round((x + 2) / cell), round((y - 2) / cell)
                cores.update((gx + a, gy + b) for a in (-1, 0, 1) for b in (-1, 0, 1))
        inks, field_ = (tone(self.ink, 0), tone(self.ink, 3), tone(self.ink, 2)), {}
        for x, y, much in cells:  # each reaches only so far: what more it would add is not seen
            reach = math.sqrt(much / 0.045)
            for gy in range(math.floor((y - reach) / cell), math.ceil((y + reach) / cell) + 1):
                e = (gy * cell - y) ** 2 + 0.5
                for gx in range(math.floor((x - reach) / cell), math.ceil((x + reach) / cell) + 1):
                    field_[gx, gy] = field_.get((gx, gy), 0.0) + much / ((gx * cell - x) ** 2 + e)
        for (gx, gy), f in field_.items():
            size = smooth((f - 0.78) / 0.35)
            if size >= 0.25:
                out.under.append(_square(at.x + gx * cell, at.y + gy * cell, inks[0 if (gx, gy) in cores else 1 if f < 1.75 else 2], size, s, stage.ratio))
        return out

    def hold(self, key: str, q: Held, now: float, state: str) -> None:
        t, last = now - self.start, len(self.ways) - 1
        on = between(0.2, 0.5, 2.6, 3, t)
        x, y, _ = self.at(0 if sin(t * 3.2) > 0 else last, t, 1.0)
        q.look(0 if t < 1 else clamp(x, -1, 1), -1 if t < 1.8 else clamp(y, -1, 1), on)
        q.tall += 0.06 * on
        for at in (1.3, 2.15, DIVIDES):
            q.tall -= 0.08 * ring(t - at, 2.6, 7)
        q.be("glad", between(0.3, 0.5, 1.6, 2, t - DIVIDES))


# --- 7. the first word of a new team: it blooms ----------------------------------------------------------------------------------


class Flower(Act):
    OPENS = (0.0, 0.55, 1.15, 1.75)  # seconds: from one of its pictures to the next

    def __init__(self, g: Going, flow: Flow, stage: Stage) -> None:
        self.key, self.keys, self.ink = g.b, (g.b,), stage.colour(g.a)
        self.start = flow.lands + flow.bodies[0].path.into  # the seed is there
        self.falls = self.start + 4.0 + 0.9 * flow.seed + 0.5 * chance(sum(map(ord, g.b)))
        self.end = self.falls + 2.0

    def heads(self, now: float) -> Iterable[str]:
        return (self.key,) if now > self.start - 0.1 else ()

    def show(self, now: float, stage: Stage) -> Shown:
        at, t, fall = stage.spot(self.key), now - self.start, clamp((now - self.falls) / 1.1)
        if at is None or t < -0.12 or fall >= 1:
            return Shown()
        n = sum(t >= x for x in self.OPENS[1:])
        pop, s = t - self.OPENS[n], stage.scale
        x = at.x + (1.4 * sin(t * 2.6) * (1 if n == 3 else 0.5) if n else 0.0) * s
        return Shown(over=stamp("s-flower", x, at.y - stage.hat(self.key) - 1.6 * ring(pop, 3, 7) * s, self.ink, frame=n, built=clamp((t + 0.12) / 0.3),
                                home=lambda i: (at.x, at.y - 1.7 * at.r), fall=fall, ratio=stage.ratio, scale=s))

    def hold(self, key: str, q: Held, now: float, state: str) -> None:
        t = now - self.start
        q.tall -= 0.16 * ring(t, 2.6, 7)
        for at in self.OPENS[1:]:
            q.tall += 0.05 * ring(t - at, 2.8, 7)
        up = between(0.2, 0.4, 2.2, 2.5, t)
        q.be("woken", between(0, 0.15, 5.4, 5.9, t))
        q.look(0, -1, up)
        q.be("glad", between(1.85, 2.05, 3.8, 4.2, t))


# --- all of them -----------------------------------------------------------------------------------------------------------------


class Scenes:
    """The scenes on the map (a flowing.Scene), and which messages go with one."""

    def __init__(self, space: GraphSpace) -> None:
        self.space, self.stage = space, Stage(space)
        self.known, self.on, self.told = Known(), False, False
        self.ahead = 0.0  # how far the wall clock is ahead of the space's
        self.stacks: dict[str, Stack] = {}
        self.glasses: dict[str, Glass] = {}
        self.snails: dict[tuple[str, str], Crawl] = {}  # who asked, whom
        self.acts: list[Act] = []
        self.met: set[Going] = set()
        self.kept: dict[Act, tuple[object, Shown]] = {}
        self.chose: dict[str, Place] = {}  # where at each head stands what it has not read, blocks or glass
        self.sided: tuple | None = None  # what the sides were last looked at for
        self.slept: dict[str, tuple[float, float]] = {}  # who was at rest: since when, and till when (inf: it still is)

    # --- what is known

    def sleeps(self, key: str) -> bool:
        """Whether one has been asleep for long, or was till just now: what wakes it is often read when it is at work already."""
        since, till = self.slept.get(key, (math.inf, math.inf))
        now = self.space.now() + self.ahead
        return min(now, till) - since > SLEEPS and now - min(now, till) < WOKE

    def know(self, known: Known, wall: float | None = None) -> None:
        """How things stand now, before what is new is said."""
        now, first = self.space.now(), not self.told
        self.ahead = (time.time() if wall is None else wall) - now
        wall = now + self.ahead
        self.slept = ({key: (since, wall if till == math.inf else till) for key, (since, till) in self.slept.items() if min(wall, till) > wall - WOKE}
                      | {key: (since, math.inf) for key, since in known.rested.items()})
        was, on = {act: kept[1] for act, kept in self.kept.items()}, self.on
        self.known, self.told, self.on = known, True, specials_on()
        if self.on != on:  # the letters of mail not read stand in its place
            self.space.redraw()
        quiet = first or not self.space.lively() or not self.space.can_move()
        if not self.on:
            self.clear()
            self.space.snail_goes()
            return
        if self.space.lively():
            self.sand(known, now, quiet)
            self.ask(known, now)
        else:
            self.glasses, self.snails, self.acts = {}, {}, []
        for key in self.stacks.keys() | known.unread.keys():
            sand = key in self.glasses  # that is where they are
            unread = [] if sand else known.unread.get(key, [])
            if unread or key in self.stacks:
                if key not in self.stacks:
                    self.stacks[key] = Notes(key) if key == YOU else Stack(key)
                    self.stacks[key].where = self.chose.get(key, BESIDE)
                self.stacks[key].tell(unread, self.stage.colour, now, quiet or sand)
        self.settle(was, now)

    def settle(self, was: dict[Act, Shown], now: float) -> None:
        self.stacks = {key: stack for key, stack in self.stacks.items() if stack.blocks}
        self.kept = {}
        self.tidy(was, now)
        self.wants(now)
        self.space.snail_goes()

    def know_yours(self, unread: Sequence[Unread]) -> None:
        """The notes that wait for you, between two readings: you have just dealt with one, or it is back."""
        if not (self.told and self.on) or not (unread or YOU in self.stacks):
            return
        now, was = self.space.now(), {act: kept[1] for act, kept in self.kept.items()}
        if YOU not in self.stacks:
            self.stacks[YOU] = Notes(YOU)
            self.stacks[YOU].where = self.chose.get(YOU, BESIDE)
        self.stacks[YOU].tell(unread, self.stage.colour, now, not self.space.lively() or not self.space.can_move())
        self.settle(was, now)

    def answers(self, going: Going) -> None:
        """A message of yours sets out."""
        if isinstance(notes := self.stacks.get(YOU), Notes):
            notes.answer(going, self.space.now())

    def yours(self) -> QRect | None:
        """Where on the screen the notes stand that wait for you."""
        notes = self.stacks.get(YOU)
        return self.shown(notes, self.space.now()).box() if notes is not None else None

    def snail_at(self, x: float, y: float) -> tuple[str, str] | None:
        """The question whose snail is at that place of the screen, by who asked and whom; none once its answer comes."""
        best, near = None, math.inf
        for pair in self.snails:
            if (box := self.snail_box(pair)) is not None and box.contains(x, y):
                off = math.hypot(box.center().x() - x, box.center().y() - y)
                if off < near:
                    best, near = pair, off
        return best

    def snail_box(self, pair: tuple[str, str]) -> QRectF | None:
        """Where on the screen the snail of a question is that still waits."""
        now, crawl = self.space.now(), self.snails.get(pair)
        if crawl is None or crawl.answer is not None or crawl.end < math.inf or now < crawl.start or (snail := crawl.at(self.stage)) is None:
            return None
        left, top, right, bottom = snail.box(now)
        return QRectF(left, top, right - left, bottom - top)

    def pile_at(self, x: float, y: float) -> str | None:
        """Whose messages not read yet lie at that place of the screen, as blocks or as the sand of its hourglass. Not
        yours: they have a tip and a click of their own."""
        best, near = None, math.inf
        for key in self.stacks.keys() | self.glasses.keys():
            if (spot := self.stage.spot(key)) is None or math.hypot(spot.x - x, spot.y - y) > PILED:
                continue
            if (box := self.pile_box(key)) is not None and box.contains(x, y):
                off = math.hypot(box.center().x() - x, box.center().y() - y)
                if off < near:
                    best, near = key, off
        return best

    def pile_box(self, key: str) -> QRectF | None:
        """Where on the screen they are, while there is one it has not read."""
        glass, stack = self.glasses.get(key), self.stacks.get(key)
        act = glass if glass is not None and glass.over == math.inf else stack
        if act is None or key == YOU or not self.known.unread.get(key):
            return None
        box = self.shown(act, self.space.now()).box()
        return QRectF(box) if box is not None else None

    def lifts(self, key: str) -> float | None:
        """When its limit lifts, in epoch seconds; None: it is at none."""
        till = self.known.lifts.get(key)
        return till if till is not None and till - self.ahead > self.space.now() else None

    def places(self, act: Stack | Glass, at: Spot) -> Iterable[Place]:
        """Where it may stand: beside its head, higher there, over it, or a little lower, past its words."""
        yield from (Place(side) for side in (LEFT, RIGHT))
        if not isinstance(act, Stack):
            return
        yield from (Place(side, -up) for up in range(1, RISES + 1) for side in (LEFT, RIGHT))
        scale, cell = self.stage.scale, cell_at(self.stage.ratio, self.stage.scale)
        (across, low), (_, next_) = act.spot(at.r, 0, scale, cell), act.spot(at.r, 1, scale, cell)
        yield Place(LEFT, -math.ceil((low + 1.5 * cell + HATTED * at.r) / (low - next_)), round(across))
        words, (left, *_) = self.stage.words(act.key), act.covers(at, Place(RIGHT), self.stage)
        out = max(0, math.ceil(words[2] - left + 3)) if words is not None else 0
        if out <= FARTHEST:
            yield from (Place(side, drop, out) for drop in range(1, DROPS + 1) for side in (LEFT, RIGHT))

    def sides(self, now: float) -> None:
        """Each head's blocks, or its glass, at its left; at its right where a name or a head is in the way at the left and
        less is there. One that something is happening to stays where it is, and one that has chosen moves over only for
        more than a touch."""
        acts = [act for act in (*self.stacks.values(), *self.glasses.values()) if act.lying()]
        if not acts:
            self.sided = None
            return
        space = self.space
        names = [(box.left() + 2, box.top() + 4, box.right() - 2, box.bottom() - 4) for box in space.labels.values()]
        spots = {n.key: spot for n in space.space.alive() if (spot := self.stage.spot(n.key)) is not None}
        still = tuple((act.key, act.where, len(act.lying()), act.moves(now)) for act in acts)
        key = space.cam.x, space.cam.y, space.cam.s, still, tuple(names), tuple(spots.values())
        if key == self.sided:
            return
        self.sided = key
        heads = {k: (at.x - at.r, at.y - at.r, at.x + at.r, at.y + at.r) for k, at in spots.items()}
        there = [(k, box, 1.5) for k, box in heads.items()]
        there += [(k, words, 1.0) for k in spots if (words := self.stage.words(k)) is not None]
        there += [("", name, 1.2) for name in names]
        placed = {act: act.covers(spots[act.key], act.where, self.stage) for act in acts if act.key in spots}
        wide, tall = space.width(), space.view_height()

        for act, here in list(placed.items()):
            if act.key in self.chose and act.moves(now) and space.lively():
                continue

            def cover(box: Box, near: list[tuple[Box, float]]) -> float:
                left, top, right, bottom = box
                out = 3.0 * (max(0.0, -left, right - wide) * (bottom - top) + max(0.0, -top, bottom - tall) * (right - left))
                return out + sum(much * _over(box, other) for other, much in near)

            around = [(other, much) for k, other, much in there if k != act.key or other is not heads[k]]
            around += [(other, 0.7) for one, other in placed.items() if one is not act]
            touch = 0.05 * (here[2] - here[0]) * (here[3] - here[1])
            covered = cover(here, around)
            if act.where == BESIDE and covered <= touch:
                continue
            boxes = {where: act.covers(spots[act.key], where, self.stage) for where in self.places(act, spots[act.key])}
            reach = tuple(pick(box[k] for box in boxes.values()) for k, pick in enumerate((min, min, max, max)))
            around = [(other, much) for other, much in around if _over(reach, other)]
            known = any(where[:2] == act.where[:2] and abs(where.out - act.where.out) <= 6 for where in boxes)
            least = covered + touch * act.where.far if known else math.inf  # not one at this zoom, with these words
            best = None
            for where, box in boxes.items():
                if (covers := cover(box, around) + touch * where.far) < least - touch / 2:
                    best, least = (where, box), covers
            if best is not None:
                act.where, placed[act] = best
                for box in (here, best[1]):  # a frame draws only round what moves
                    space.update(QRectF(box[0] - 8, box[1] - 16, box[2] - box[0] + 16, box[3] - box[1] + 24).toAlignedRect())
        for act in placed:
            self.chose[act.key] = act.where
        self.chose = {k: place for k, place in self.chose.items() if k in spots}

    def tidy(self, was: dict[Act, Shown], now: float) -> None:
        """What stood and is gone or another now is drawn anew: no frame does it."""
        still = {act: self.shown(act, now) for act in self.every() if not self.space.lively() or not act.moves(now)}
        for act in was.keys() | still.keys():
            old, new = was.get(act), still.get(act)
            if old != new:
                for box in (shown.box() for shown in (old, new) if shown is not None):
                    if box is not None:
                        self.space.update(box)

    def sand(self, known: Known, now: float, quiet: bool) -> None:
        for key, till in known.lifts.items():
            if not (unread := known.unread.get(key)) or till - self.ahead <= now:
                continue
            glass = self.glasses.get(key)
            if glass is None or glass.over < math.inf:
                glass = self.glasses[key] = Glass(key, now, quiet)
                glass.where = Place(self.chose.get(key, BESIDE).side)
                glass.from_ = unread[0].at - self.ahead
            glass.till = till - self.ahead
            glass.inks = [self.stage.colour(u.sender) if u.sender else look.MUTED for u in unread]
        for key, glass in self.glasses.items():
            if key not in known.lifts or not known.unread.get(key) or glass.till <= now:
                glass.lift(now)

    def ask(self, known: Known, now: float) -> None:
        old = {pair: at - self.ahead for pair, at in known.asked.items() if at - self.ahead > now - FORGOTTEN and at - self.ahead + ASKED <= now
               and all((n := self.space.space.nodes.get(key)) is not None and n.live and n.gone is None for key in pair)}
        newest = sorted(old, key=lambda pair: -old[pair])[:SNAILS]
        for pair in newest:
            if pair not in self.snails:
                self.snails[pair] = Crawl(*pair, old[pair] + ASKED if now - old[pair] > ASKED + 10 else now)
        going = self.space.flows.going
        fetched = {(g.b, g.a) for g in going if g.special == "fetches"}
        for pair, crawl in list(self.snails.items()):
            if crawl.answer is not None or pair in fetched:
                continue
            if pair not in known.asked and crawl.end == math.inf:
                crawl.end = now + 0.6  # its answer comes just now (pick), or nobody waits any more
            elif pair in known.asked and pair not in newest:
                del self.snails[pair]

    def pick(self, a: str, b: str, said: Spoken, now: float) -> Way | None:
        """The special way of a message, if a scene goes with it."""
        nodes = self.space.space.nodes
        if b == YOU and said.note and self.on and isinstance(notes := self.stacks.get(YOU), Notes) and (level := notes.call(a)) >= 0:
            return "waits", _tells(level, notes.where, said.kind == "question")
        if YOU in (a, b) or a not in nodes or b not in nodes or not self.on:
            return None
        one, n = nodes[a], nodes[b]
        if said.many > 1:
            return ("seeds", SEEDS) if one.team in self.known.fresh else ("cells", DIVIDED)
        if not n.live:
            return None
        if (crawl := self.snails.get((b, a))) is not None and crawl.answer is None and said.kind != "question":
            return "fetches", SPECIALS["answer.fetches"]
        if b in self.glasses and self.glasses[b].into == math.inf:
            return "runs down", RUNS_DOWN[self.glasses[b].where.side]
        if n.state == "idle" and said.kind in ("plain", "question", "answer") and now + self.ahead - self.known.rested.get(b, math.inf) > SLEEPS:
            return "wakes", WAKES
        if n.state in BUSY and b in self.stacks and 0 <= (level := self.stacks[b].level(a)) < MOST:
            return "waits", _waits(level, self.stacks[b].where)
        if one.team and n.team and one.team != n.team:
            return "bridge", BRIDGE
        return None

    # --- flowing.Scene

    def step(self, now: float) -> None:
        going = self.space.flows.going
        taken: set[Going] = set()
        for stack in self.stacks.values():
            stack.claim(going, taken, now)
        self.met &= set(going)
        for g in going:
            if g.special and g.flow is not None and g not in self.met:
                self.met.add(g)
                self.begin(g, g.flow)
        for key, glass in self.glasses.items():
            if glass.into == math.inf and not any(g.b == key and g.special == "runs down" for g in going):
                glass.into = max(now, glass.start + glass.STAND)  # its message is not seen
        self.stacks = {key: stack for key, stack in self.stacks.items() if stack.blocks and now < stack.end and self.stage.spot(key) is not None}
        self.glasses = {key: glass for key, glass in self.glasses.items() if now < glass.end and self.stage.spot(key) is not None}
        self.snails = {pair: crawl for pair, crawl in self.snails.items() if now < crawl.end and all(self.stage.spot(key) is not None for key in pair)}
        self.acts = [act for act in self.acts if now < act.end]
        every = set(self.every())
        for act in self.kept.keys() - every:
            if (box := self.kept.pop(act)[1].box()) is not None:
                self.space.update(box)
        if not self.busy():
            self.wants(now)
        self.space.snail_goes()

    def begin(self, g: Going, flow: Flow) -> None:
        if g.special == "wakes":
            self.acts.append(Wake(g, flow, self.stage))
        elif g.special == "bridge":
            self.acts.append(Bridge(g, flow, self.stage))
        elif g.special == "seeds":
            self.acts.append(Flower(g, flow, self.stage))
        elif g.special == "cells":
            whole = next((act for act in self.acts if isinstance(act, Cells) and act.turn == g.turn), None)
            if whole is None:
                self.acts.append(Cells(g, flow, self.stage))
            else:
                whole.join(flow)
        elif g.special == "runs down" and g.b in self.glasses:
            self.glasses[g.b].into = flow.lands + 0.8 * flow.bodies[0].path.into
        elif g.special == "fetches" and (g.b, g.a) in self.snails:
            self.snails[g.b, g.a].end = math.inf
            self.snails[g.b, g.a].answered(flow, self.stage)

    def every(self) -> Iterable[Act]:
        yield from self.stacks.values()
        yield from self.glasses.values()
        yield from self.snails.values()
        yield from self.acts

    def busy(self) -> bool:
        now = self.space.now()
        return self.space.lively() and any(act.moves(now) for act in self.every())

    def wants(self, now: float) -> None:
        """The space woken when something that stands goes on."""
        at = now if self.busy() else min((act.next(now) for act in self.every()), default=math.inf)
        self.space.call_again(at)

    def shown(self, act: Act, now: float) -> Shown:
        """A scene as it is now; one that does not move, as it was."""
        key = now if self.space.lively() and act.moves(now) else None, act.stands(self.stage)
        kept = self.kept.get(act)
        if kept is None or kept[0] != key:
            kept = self.kept[act] = key, act.show(now, self.stage)
        return kept[1]

    def rects(self) -> list[QRect]:
        now = self.space.now()
        return [box for act in self.every() if act.moves(now) and (box := self.shown(act, now).box()) is not None]

    def draw(self, p: QPainter, now: float, over: bool) -> None:
        if not over:
            self.sides(now)
        for act in self.every():
            shown = self.shown(act, now)
            if squares := shown.over if over else shown.under:
                nodes = self.space.space.nodes
                p.setOpacity(min((nodes[key].shade for key in act.keys if key in nodes), default=1.0))
                paint(p, squares)
                p.setOpacity(1.0)

    def pose(self, key: str, q: Pose, now: float) -> Pose:
        return q  # they have their say before (hold), with what the messages do

    # --- the heads

    def heads(self, now: float) -> set[str]:
        return {key for act in self.every() for key in act.heads(now)}

    def hold(self, key: str, q: Held, now: float, state: str) -> None:
        for act in self.every():
            if key in act.heads(now):
                act.hold(key, q, now, state)

    def clear(self) -> None:
        self.stacks, self.glasses, self.snails, self.acts, self.kept, self.met = {}, {}, {}, [], {}, set()
