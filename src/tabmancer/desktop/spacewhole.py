"""The whole space arranged at once: how the teams, the lone sessions and you stand to each other (WHOLE). No Qt here:
heads and their words as boxes in (spaceformation.Dot), places out.

Every team goes as one block: as it stands, or put into one of spaceformation.SHAPES first, with room over it for its
name. The blocks are laid for the window they are seen in, wide or tall, as near as they fit. What is seen from
farther out has its words larger on the ground (they keep their size on the screen), so an arrangement is laid for
the zoom it will be seen at. Those who talk stand near each other as far as the arrangement lets them.

It takes a while with many heads, so it can be worked out a little at a time (steps) while the window goes on moving.

An arrangement is not kept: its heads live where it put them, as if you had dragged each there. Those pinned stay
where they are and their team with them (in its new shape, if it gets one), and the others leave them their place."""

from __future__ import annotations

import math
from collections.abc import Callable, Generator, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace

from .spaceformation import NAME_HALF, TITLE, Dot, Spot, in_shape, overlap, shaped

WHOLE = ("grid", "round", "columns", "rows", "needs", "projects", "middle", "tight")
SUITS = ""  # each team as the arrangement has it best (SUITED)
KEPT = "kept"  # each team as it stands
SUITED = {"grid": ("grid",), "columns": ("column", "grid"), "rows": ("row", "grid")}  # the others: as it stands, or a grid
BETTER = 1.12  # the later of them only where it leaves everything this much larger
GAP = 16.0  # between two blocks, and what each keeps clear round it (Block.air) besides:
AIR, YOU_AIR = (30.0, 22.0), (14.0, 10.0)  # a team at each side, over and under it (its name has room of its own there); you
APART, LOOSE = (1.15, 0.3), 165.0  # another team's nearest head is so many times farther off than its own from each other: at
# least, and more with more air (its own no farther apart than this)
EACH = (110.0, 126.0)  # what two teams' boxes and GAP have between their heads already, across and down


@dataclass(frozen=True)
class Room:
    """How much there is between the teams: one of ROOMS, picked in the panel (arrangepanel)."""

    air: float  # so many times AIR
    out: float  # seen from no farther than this, while less air helps
    spread: float  # what room is left goes between them: at most this many times as far from the middle
    near: float  # a few are spread out rather than seen from nearer than this


ROOMS = (Room(0.2, 1.6, 1.0, 1.55), Room(0.55, 1.7, 1.15, 1.35), Room(1.0, 1.8, 1.35, 1.2), Room(1.5, 1.9, 1.6, 1.1),
         Room(2.1, 2.0, 2.0, 1.0))
USUAL = 2  # the one in the middle


def room_between(room: int) -> tuple[Spot, float]:
    """The same for one team put in a shape (spaceformation.in_shape): the clear ground, and how many times farther off."""
    air = ROOMS[room].air
    return (2 * AIR[0] * air, 2 * AIR[1] * air), APART[0] + APART[1] * min(1.8, air)


IN_LINE = 6.0  # blocks nearer than this to one line stand in it (opened)
TIDY, TIDY_APART, DRAWN = 0.2, (1.0, 0.3), (0.7, 0.8, 0.9)  # tidied up: so much of it, no more than each other's own spacing
# apart (APART), and each team drawn in so far, the first at which nobody of it is on another
CLOSE = 0.5  # so much of it where they are to stand close together
LESS, FEW = (1.0, 0.7, 0.45, 0.25, 0.1), 1.35  # and where all of it is seen only from farther out than FEW, before the words get too small
GROUPS = 1.7  # and so many times it round the teams of a project
WORDS = 37.0  # how much of a head's box under its middle is words: they grow on the ground with the way out
FAR_MOST = 2.0  # with more than fits from so far out some of a team's words wait till you come closer
VIEW_PAD = 14.0  # round all of it in the view (graphspace.FIT_PAD)
READ_FROM = 2.2  # farther out than this the names of the heads fade out (graphspace.NAMES_FROM)
NAME_SHORT, SHORT_FROM = 42.0, 1.65  # half a team's name from so far out, where the words after it go (graphspace.LABEL_FROM)
NAME_CLEAR = 10.0  # and between it and the words of who stands over it
STEPS = 5


@dataclass
class Block:
    """What is moved as one: a team, a lone session, you. at: its heads from the middle of its box."""

    key: str
    at: dict[str, Spot]
    wide: float
    tall: float
    team: bool = False
    you: bool = False
    rank: int = 2  # how soon it wants you: 0 now, 1 at work, 2 resting, 3 closed
    project: str = ""
    now: Spot = (0.0, 0.0)  # where it is
    air: Spot = (0.0, 0.0)  # of its width and height, what is kept clear at each side


Names = Mapping[str, tuple[float, float]]
Places = dict[str, Spot]  # a block: the middle of its box
Steps = Generator[None, None, Places]  # places worked out a little at a time


def drained(steps: Generator[None, None, dict[str, Spot]]) -> dict[str, Spot]:
    """All of it at once."""
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


def seen_from(dot: Dot, far: float) -> Dot:
    """A head's box from so far out: its words take more of the ground."""
    return dot if far <= 1.0 else replace(dot, half=dot.half * far, below=dot.below + WORDS * (far - 1.0))


def block(key: str, at: Mapping[str, Spot], dots: Mapping[str, Dot], far: float, airy: float = 1.0,
          name: tuple[float, float] | None = None, named: float = 0.0, ratio: Spot = APART, **more) -> Block:
    """These heads as one block, with room for a team's name over them and clear ground round it (airy: how much).
    name: how wide that is on the screen, near by and far out; named: seen from so far out, where not from far."""
    boxes = {k: seen_from(dots[k], far) for k in at}
    team = bool(more.get("team"))
    left, right = min(at[k][0] - b.half for k, b in boxes.items()), max(at[k][0] + b.half for k, b in boxes.items())
    top, bottom = min(at[k][1] - b.above for k, b in boxes.items()), max(at[k][1] + b.below for k, b in boxes.items())
    if team:
        middle = sum(x for x, _ in at.values()) / len(at)
        named = named or far
        top -= (TITLE + NAME_CLEAR) * named
        near_by = named < SHORT_FROM
        half = (NAME_HALF if near_by else NAME_SHORT) if name is None else name[0 if near_by else 1] / 2 + 8.0
        half *= named
        left, right = min(left, middle - half), max(right, middle + half)
    cx, cy = (left + right) / 2, (top + bottom) / 2
    apart = 0.0
    if team and len(at) > 1:
        apart = min(LOOSE, max(min(math.dist(at[a], at[b]) for b in at if b != a) for a in at)) * (ratio[0] + ratio[1] * min(1.8, airy))
    air = AIR if team else YOU_AIR if more.get("you") else (0.0, 0.0)
    air = air[0] * airy, air[1] * airy
    if apart:  # heads that stand loose have others farther off
        air = max(air[0], apart - EACH[0] - air[0]), max(air[1], apart - EACH[1] - air[1])
    return Block(key, {k: (x - cx, y - cy) for k, (x, y) in at.items()}, right - left + 2 * air[0], bottom - top + 2 * air[1],
                 now=(cx, cy), air=air, **more)


def roomy(at: Mapping[str, Spot], dots: Mapping[str, Dot], far: float) -> bool:
    """Whether nobody of a team is on another, as seen from so far out."""
    keys, boxes = list(at), {k: seen_from(dots[k], far) for k in at}
    return all(overlap(at[a], boxes[a], at[b], boxes[b], 0.0) is None for i, a in enumerate(keys) for b in keys[i + 1:])


def loosened(at: Mapping[str, Spot], dots: Mapping[str, Dot], far: float) -> dict[str, Spot]:
    """A team as it stands, drawn out as little as its words need from so far out."""
    if far <= 1.0 or len(at) < 2:
        return dict(at)
    keys, boxes = sorted(at), {k: seen_from(dots[k], far) for k in at}
    grown = 1.0
    while grown < far and any(overlap(at[a], dots[a], at[b], dots[b], 0.0) is None and overlap(
            (at[a][0] * grown, at[a][1] * grown), boxes[a], (at[b][0] * grown, at[b][1] * grown), boxes[b], 0.0)
            for i, a in enumerate(keys) for b in keys[i + 1:]):
        grown += 0.08
    return {k: (x * grown, y * grown) for k, (x, y) in at.items()}


def drawn_in(at: Mapping[str, Spot], dots: Mapping[str, Dot]) -> dict[str, Spot]:
    """Each team drawn in toward its middle, as far as its heads and their words have room."""
    teams: dict[str, list[str]] = {}
    for key in at:
        if dots[key].team:
            teams.setdefault(dots[key].team, []).append(key)
    out = dict(at)
    for keys in teams.values():
        x0, y0 = sum(at[k][0] for k in keys) / len(keys), sum(at[k][1] for k in keys) / len(keys)
        for much in DRAWN:
            new = {k: (x0 + (at[k][0] - x0) * much, y0 + (at[k][1] - y0) * much) for k in keys}
            if roomy(new, dots, 1.0):
                out |= new
                break
    return out


def far_out(at: Mapping[str, Spot], dots: Mapping[str, Dot], size: Spot) -> float:
    """From how far out all of it is in view, its words as large as they are there (as GraphSpace.view_in has it)."""
    far = 1.0
    for _ in range(10 if at else 0):
        boxes = [(x, y, seen_from(dots[k], far)) for k, (x, y) in at.items()]
        needs = share(max(x + b.half for x, _, b in boxes) - min(x - b.half for x, _, b in boxes) + 2 * VIEW_PAD,
                      max(y + b.below for _, y, b in boxes) - min(y - b.above for _, y, b in boxes) + 2 * VIEW_PAD + TITLE * far, size)
        if needs < far + 0.002:
            break
        far = needs
    return far


# --- ways to lay blocks ---------------------------------------------------------------------------------------------


def extent(blocks: Iterable[Block], at: Places) -> tuple[float, float, float, float]:
    """What they take, without the clear ground round the outermost."""
    halves = [(*at[b.key], b.wide / 2 - b.air[0], b.tall / 2 - b.air[1]) for b in blocks]
    boxes = [(x - w, y - h, x + w, y + h) for x, y, w, h in halves]
    if not boxes:
        return 0.0, 0.0, 0.0, 0.0
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def share(wide: float, tall: float, size: Spot) -> float:
    """How much of the window something takes: over 1, more than it has."""
    return max(wide / size[0], tall / size[1])


def of(blocks: Sequence[Block], at: Places, size: Spot) -> float:
    left, top, right, bottom = extent(blocks, at)
    return share(right - left, bottom - top, size)


def spread(blocks: Sequence[Block], at: Places, room: Spot, most_out: float) -> Places:
    """Farther from each other, each way as far as this room lets them: what is left of it stands between them all."""
    def grown(across: float, down: float) -> Places:
        return {k: (x * across, y * down) for k, (x, y) in at.items()}

    out = []
    for way in (0, 1):
        least, most = 1.0, most_out
        for _ in range(7):
            half = (least + most) / 2
            box = extent(blocks, grown(half, half))
            least, most = (half, most) if box[way + 2] - box[way] <= room[way] else (least, half)
        out.append(least)
    return grown(*out)


def in_cells(blocks: Sequence[Block], columns: int) -> Places:
    """Even rows and columns, each as wide and as tall as its largest; a last row not full stands in the middle."""
    wide = [max((b.wide for b in blocks[c::columns]), default=0.0) for c in range(columns)]
    rows = [blocks[i:i + columns] for i in range(0, len(blocks), columns)]
    out, y = {}, 0.0
    whole = sum(wide) + GAP * (columns - 1)
    for row in rows:
        tall = max(b.tall for b in row)
        if len(row) < columns and len(rows) > 1:
            x = (whole - sum(b.wide for b in row) - GAP * (len(row) - 1)) / 2
            for b in row:
                out[b.key] = x + b.wide / 2, y + tall / 2
                x += b.wide + GAP
        else:
            x = 0.0
            for b, w in zip(row, wide, strict=False):
                out[b.key] = x + w / 2, y + tall / 2
                x += w + GAP
        y += tall + GAP
    return out


def in_lines(blocks: Sequence[Block], lines: int, down: bool = False) -> Places:
    """So many rows one under another (down: columns side by side), in turn, about as long as each other."""
    along, across = (lambda b: b.tall, lambda b: b.wide) if down else (lambda b: b.wide, lambda b: b.tall)
    aim, rows, left = sum(along(b) + GAP for b in blocks) / lines, [[]], 0.0
    for i, b in enumerate(blocks):
        more = along(b) + GAP
        if rows[-1] and len(rows) < lines and (left + more / 2 > aim or len(blocks) - i <= lines - len(rows)):
            rows.append([])
            left = 0.0
        rows[-1].append(b)
        left += more
    out, y = {}, 0.0
    for row in rows:
        deep, x = max(across(b) for b in row), -sum(along(b) for b in row) / 2 - GAP * (len(row) - 1) / 2
        for b in row:
            spot = x + along(b) / 2, y + deep / 2
            out[b.key] = (spot[1], spot[0]) if down else spot
            x += along(b) + GAP
        y += deep + GAP
    return out


def best(ways: Iterable[Places], blocks: Sequence[Block], size: Spot) -> Places:
    return min(ways, key=lambda at: of(blocks, at, size))


def next_to(blocks: Sequence[Block], at: Places, more: Sequence[Block], size: Spot, sides: str) -> Places:
    """These and the lone ones in even cells beside them: under them (v) or at their right (>), whichever leaves both larger."""
    if not more:
        return at
    left, top, right, bottom = extent(blocks, at)
    ways = []
    for side in sides:
        for columns in range(1, len(more) + 1):
            strip = in_cells(more, columns)
            a, b, c, d = extent(more, strip)
            if side == "v":
                dx, dy = (left + right - a - c) / 2, bottom + GAP - b
            else:
                dx, dy = right + GAP - a, (top + bottom - b - d) / 2
            ways.append(at | {k: (x + dx, y + dy) for k, (x, y) in strip.items()})
    return best(ways, [*blocks, *more], size)


def told(at: Places, said: Mapping[tuple[str, str], float], blocks: Mapping[str, Block]) -> float:
    """How far those who talk are from each other, a little of how far everyone goes, and lines that run over a block."""
    total = 0.0
    for (a, b), much in said.items():
        if a in at and b in at:
            total += much * math.dist(at[a], at[b])
            total += 140.0 * sum(1 for k, (x, y) in at.items() if k not in (a, b) and near_line(at[a], at[b], (x, y))
                                 < min(blocks[k].wide, blocks[k].tall) / 2.5)
    return total + 0.12 * sum(math.dist(at[k], blocks[k].now) for k in at)


def near_line(a: Spot, b: Spot, c: Spot) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    along = max(0.0, min(1.0, ((c[0] - a[0]) * dx + (c[1] - a[1]) * dy) / max(1.0, dx * dx + dy * dy)))
    return math.dist((a[0] + dx * along, a[1] + dy * along), c)


def in_turn(blocks: list[Block], lay: Callable[[list[Block]], Places], said: Mapping[tuple[str, str], float],
            size: Spot) -> Generator[None, None, list[Block]]:
    """The blocks in the order that has those who talk side by side, the way there short, and takes no more room."""
    by = {b.key: b for b in blocks}

    def cost(order: list[Block]) -> float:
        at = lay(order)
        return told(at, said, by) + 2600.0 * of(order, at, size)

    order = sorted(blocks, key=lambda b: (round(b.now[1] / 260), b.now[0], b.key))
    least = cost(order)
    for _ in range(3):
        before = least
        for i in range(len(order)):
            yield
            for j in range(i + 1, len(order)):
                order[i], order[j] = order[j], order[i]
                if (now := cost(order)) < least - 1e-6:
                    least = now
                else:
                    order[i], order[j] = order[j], order[i]
        if least == before:
            break
    return order


def one_by_one(blocks: Sequence[Block], size: Spot, said: Mapping[tuple[str, str], float],
               cost: Callable[[Block, Spot, Places], float], ways: Callable[[Block], Sequence[Block]] | None = None) -> Steps:
    """Each beside those already there, where it costs least. ways: a block turned the ways it may stand; it is left the
    one that costs least."""
    out: Places = {}
    there: list[tuple[float, float, float, float]] = []
    ties: dict[str, list[tuple[str, float]]] = {}
    for (a, b), much in said.items():
        ties.setdefault(a, []).append((b, much))
        ties.setdefault(b, []).append((a, much))
    for one in blocks:
        yield
        least, where, how = math.inf, (0.0, 0.0), one
        near = [(out[k], much) for k, much in ties.get(one.key, ()) if k in out]
        for way in ways(one) if ways is not None else (one,):
            half_w, half_h = way.wide / 2, way.tall / 2
            w, h = half_w + GAP, half_h + GAP
            spots = [(0.0, 0.0)] if not there else []
            for left, top, right, bottom in there:
                across = ((left + right) / 2, left + half_w, right - half_w)
                down = ((top + bottom) / 2, top + half_h, bottom - half_h)
                spots += [(x, y) for x in across for y in (top - h, bottom + h)]
                spots += [(x, y) for y in down for x in (left - w, right + w)]
            w, h = w - 1.0, h - 1.0
            for x, y in spots:
                total = cost(way, (x, y), out)
                if total >= least:
                    continue
                for spot, much in near:
                    total += 0.10 * much * math.dist((x, y), spot)
                if total < least and not any(left - w < x < right + w and top - h < y < bottom + h for left, top, right, bottom in there):
                    least, where, how = total, (x, y), way
        one.at, one.wide, one.tall = how.at, how.wide, how.tall
        out[one.key] = where
        x, y = where
        there.append((x - one.wide / 2, y - one.tall / 2, x + one.wide / 2, y + one.tall / 2))
    return out


def out_from(at: Spot, size: Spot) -> float:
    """How far from the middle, an oval as wide and tall as the window."""
    lean = math.sqrt(size[0] / size[1])
    return math.hypot(at[0] / lean, at[1] * lean)


# --- the arrangements -----------------------------------------------------------------------------------------------


@dataclass
class Told:
    """What an arrangement is made of."""

    teams: list[Block]
    lone: list[Block]
    you: list[Block]  # one, or nobody
    size: Spot
    said: Mapping[tuple[str, str], float]
    ranks: Mapping[str, int] = field(default_factory=dict)  # each head's own
    turned: Callable[[Block], Sequence[Block]] = lambda b: (b,)  # a team as it is, and mirrored where it may be

    @property
    def strip(self) -> list[Block]:
        """The lone ones side by side: you at their head, next to you who needs you, then those of a project together."""
        return [*self.you, *sorted(self.lone, key=lambda b: (b.rank == 3, b.rank != 0, b.project.casefold(), b.rank, b.key))]


def grid(t: Told) -> Steps:
    if not t.teams:
        return next_to([], {}, t.strip, t.size, "v")
    ways = []
    for columns in range(1, len(t.teams) + 1):
        ways.append((of(t.teams, in_cells(t.teams, columns), t.size), columns))
    columns = min(ways)[1]
    order = yield from in_turn(t.teams, lambda blocks: in_cells(blocks, columns), t.said, t.size)
    return best((next_to(order, in_cells(order, n), t.strip, t.size, "v>") for n in {columns, max(1, columns - 1), min(len(order), columns + 1)}),
                [*order, *t.strip], t.size)


def lines(t: Told, down: bool) -> Steps:
    if not t.teams:
        return next_to([], {}, t.strip, t.size, ">" if down else "v")
    side = ">" if down else "v"
    many = min(range(1, len(t.teams) + 1), key=lambda n: of([*t.teams, *t.strip], next_to(
        t.teams, in_lines(t.teams, n, down), t.strip, t.size, side), t.size))
    order = yield from in_turn(t.teams, lambda blocks: in_lines(blocks, many, down), t.said, t.size)
    return next_to(order, in_lines(order, many, down), t.strip, t.size, side)


def on_ring(blocks: Sequence[Block], size: Spot, inner: Sequence[tuple[float, float, float, float]], step: float = 14.0) -> Places:
    """Round the middle, as near as they and those inside have room; each takes as much of the way round as it is large."""
    if not blocks:
        return {}
    lean = math.sqrt(min(2.2, max(0.45, size[0] / size[1])))
    if len(blocks) == 1:
        turns = [-math.pi / 2]
    else:
        big = [math.hypot(b.wide / lean, b.tall * lean) for b in blocks]
        turns, gone = [], -math.pi / 2 - math.pi * big[0] / sum(big)
        for much in big:
            turns.append(gone + math.pi * much / sum(big))
            gone += 2 * math.pi * much / sum(big)
    reach = max(40.0, 0.8 * sum(math.hypot(b.wide / lean, b.tall * lean) for b in blocks) / (2 * math.pi))  # no nearer than they have room
    while True:
        at = [(reach * lean * math.cos(turn), reach / lean * math.sin(turn)) for turn in turns]
        boxes = [box_of(b, spot) for b, spot in zip(blocks, at, strict=True)]
        if not any(touches(a, [*boxes[i + 1:], *inner]) for i, a in enumerate(boxes)):
            return {b.key: spot for b, spot in zip(blocks, at, strict=True)}
        reach += step


def around(t: Told) -> Steps:
    """You in the middle, the lone ones close round you, the teams round them, each drawn in till it touches."""
    order = [*t.you, *sorted(t.lone, key=lambda b: (b.rank, b.project.casefold(), b.key))]
    out = yield from one_by_one(order, t.size, {}, lambda one, spot, at: out_from(spot, t.size))
    if not t.teams:
        return out
    inner = [box_of(b, out[b.key]) for b in order]
    hole = [(min(b[0] for b in inner), min(b[1] for b in inner), max(b[2] for b in inner), max(b[3] for b in inner))] if inner else []
    teams = (yield from in_turn(t.teams, lambda blocks: on_ring(blocks, t.size, hole, 60.0), t.said, t.size)) if len(t.teams) > 2 else t.teams
    ring = on_ring(teams, t.size, inner)
    for _ in range(2):
        for b in teams:
            others = [*inner, *(box_of(o, ring[o.key]) for o in teams if o is not b)]
            x, y = ring[b.key]
            for part in range(1, 40):
                spot = x * (1 - part / 40), y * (1 - part / 40)
                if touches(box_of(b, spot), others):
                    break
                ring[b.key] = spot
    return out | ring


def box_of(b: Block, at: Spot) -> tuple[float, float, float, float]:
    return at[0] - b.wide / 2, at[1] - b.tall / 2, at[0] + b.wide / 2, at[1] + b.tall / 2


def touches(a: tuple[float, float, float, float], boxes: Iterable[tuple[float, float, float, float]]) -> bool:
    return any(a[0] < b[2] + GAP and b[0] < a[2] + GAP and a[1] < b[3] + GAP and b[1] < a[3] + GAP for b in boxes)


def by_need(t: Told) -> Steps:
    """You in the middle; next to you who needs you now (of a team, that member: the team stands so that it is on your
    side), then who works, then who rests, the closed ones at the edge."""
    order = [*t.you, *sorted([*t.teams, *t.lone], key=lambda b: (b.rank, b.team if not b.rank else not b.team, -b.wide * b.tall, b.key))]
    ranks = {b.key: b.rank for b in order}
    wanting: dict[int, list[Spot]] = {}  # a team's heads that need you, from its middle
    least = ("", 0.0)  # how far out those are who go before this one

    def cost(one: Block, spot: Spot, at: Places) -> float:
        nonlocal least
        off = out_from(spot, t.size)
        if one.team and not one.rank:
            if id(one.at) not in wanting:
                wanting[id(one.at)] = [o for k, o in one.at.items() if not t.ranks.get(k, 2)] or [(0.0, 0.0)]
            return min(out_from((spot[0] + x, spot[1] + y), t.size) for x, y in wanting[id(one.at)]) + 0.25 * off
        if least[0] != one.key:
            before = [out_from(o, t.size) for k, o in at.items() if ranks[k] < one.rank]
            least = one.key, sum(before) / len(before) if before else 0.0
        return off + 2.0 * max(0.0, least[1] - off)

    return (yield from one_by_one(order, t.size, t.said, cost, lambda b: t.turned(b) if b.team and not b.rank else (b,)))


def by_project(t: Told) -> Steps:
    """The teams and the lone ones of a project together; those alone in theirs in a strip."""
    groups: dict[str, list[Block]] = {}
    for b in [*t.teams, *t.lone]:
        groups.setdefault(b.project.casefold() or b.key, []).append(b)
    alone = [g[0] for g in groups.values() if len(g) == 1 and not g[0].team]
    inside: dict[str, Places] = {}
    whole: list[Block] = []
    for name, group in groups.items():
        if len(group) == 1 and not group[0].team:
            continue
        teams, lone = [b for b in group if b.team], sorted((b for b in group if not b.team), key=lambda b: (b.rank, b.key))
        room = (1.4, 1.0)
        at = best((in_cells(teams, n) for n in range(1, len(teams) + 1)), teams, room) if teams else {}
        at = next_to(teams, at, lone, room, "v>")
        left, top, right, bottom = extent(group, at)
        inside[name] = {k: (x - (left + right) / 2, y - (top + bottom) / 2) for k, (x, y) in at.items()}
        near = [b.now for b in group]
        air = GROUPS * max(b.air[0] for b in group), GROUPS * max(b.air[1] for b in group)
        whole.append(Block(name, {}, right - left + 2 * air[0], bottom - top + 2 * air[1],
                           air=air, now=(sum(x for x, _ in near) / len(near), sum(y for _, y in near) / len(near))))
    strip = replace_lone(t, alone)
    if not whole:
        return next_to([], {}, strip, t.size, "v")
    name_of = {k: name for name, at in inside.items() for k in at}
    said: dict[tuple[str, str], float] = {}
    for (a, b), much in t.said.items():
        one, two = name_of.get(a), name_of.get(b)
        if one and two and one != two:
            said[one, two] = said.get((one, two), 0.0) + much
    many = min(range(1, len(whole) + 1), key=lambda n: of([*whole, *strip], next_to(whole, in_lines(whole, n), strip, t.size, "v>"), t.size))
    order = yield from in_turn(whole, lambda blocks: in_lines(blocks, many), said, t.size)
    at = next_to(order, in_lines(order, many), strip, t.size, "v>")
    out = {b.key: at[b.key] for b in strip}
    for name, places in inside.items():
        cx, cy = at[name]
        out |= {k: (cx + x, cy + y) for k, (x, y) in places.items()}
    return out


def replace_lone(t: Told, lone: list[Block]) -> list[Block]:
    return replace(t, lone=lone).strip


def largest_middle(t: Told) -> Steps:
    """The largest team in the middle, the others round it by their size, the lone ones outside."""
    teams = sorted(t.teams, key=lambda b: (-len(b.at), b.key))
    lone = sorted(t.lone, key=lambda b: (b.rank, b.key))
    return (yield from one_by_one([*teams[:1], *t.you, *teams[1:], *lone], t.size, t.said, lambda one, spot, at: out_from(spot, t.size)))


def together(t: Told) -> Steps:
    """As near as the names let it be: whatever leaves the whole largest in this window."""
    order = [*sorted([*t.teams, *t.lone, *t.you], key=lambda b: (-b.wide * b.tall, b.key))]
    by = {b.key: b for b in order}
    box = [0.0, 0.0, 0.0, 0.0]
    seen = 0

    def cost(one: Block, spot: Spot, at: Places) -> float:
        nonlocal seen
        if len(at) != seen:
            seen, box[:] = len(at), extent([by[k] for k in at], at)
        left, right = min(box[0], spot[0] - one.wide / 2), max(box[2], spot[0] + one.wide / 2)
        top, bottom = min(box[1], spot[1] - one.tall / 2), max(box[3], spot[1] + one.tall / 2)
        return 4000.0 * share(right - left, bottom - top, t.size) + 0.3 * out_from(spot, t.size)

    return (yield from one_by_one(order, t.size, t.said, cost))


LAID: dict[str, Callable[[Told], Steps]] = {
    "grid": grid, "round": around, "columns": lambda t: lines(t, True), "rows": lambda t: lines(t, False),
    "needs": by_need, "projects": by_project, "middle": largest_middle, "tight": together}


# --- a space arranged ------------------------------------------------------------------------------------------------


def told_of(shape: str, at: Mapping[str, Spot], dots: Mapping[str, Dot], talks: Mapping[tuple[str, str], int],
            size: Spot, ranks: Mapping[str, int], far: float, seen: float, mirrored: bool = False, airy: float = 1.0,
            names: Names | None = None, named: float = 0.0, ratio: Spot = APART) -> Told:
    """The heads as blocks, as they are seen from so far out (seen; a team's own words as from far). mirrored: a team may be turned about."""
    teams: dict[str, list[str]] = {}
    for key in sorted(at):
        teams.setdefault(dots[key].team, []).append(key)
    lone_keys = teams.pop("", [])
    blocks, whose = [], {}
    for team, keys in sorted(teams.items()):
        here = {k: at[k] for k in keys}
        if shape != KEPT and len(keys) > 1:
            put = shaped(shape, [seen_from(dots[k], far) for k in keys], here, talks)
        else:
            put = here
        projects = [dots[k].project.casefold() for k in keys if dots[k].project]
        one = block(f"team:{team}", loosened(put, dots, far), dots, seen, airy, name=(names or {}).get(team), named=named, ratio=ratio, team=True, rank=min(ranks.get(k, 2) for k in keys),
                    project=max(sorted(set(projects)), key=projects.count) if projects else "")
        one.now = sum(at[k][0] for k in keys) / len(keys), sum(at[k][1] for k in keys) / len(keys)
        blocks.append(one)
        whose |= dict.fromkeys(keys, one.key)
    lone, you = [], []
    for key in lone_keys:
        (you if dots[key].you else lone).append(block(key, {key: at[key]}, dots, max(seen, named), airy, you=dots[key].you, rank=ranks.get(key, 2),
                                                      project=dots[key].project))
        whose[key] = key
    said: dict[tuple[str, str], float] = {}
    for (a, b), count in sorted(talks.items()):
        one, two = whose.get(a), whose.get(b)
        if count > 0 and one and two and one != two:
            pair = (one, two) if one < two else (two, one)
            said[pair] = min(3.0, said.get(pair, 0.0) + 1.0 + min(1.0, count / 10))

    def turned(b: Block) -> list[Block]:
        ways = [b]
        for dx, dy in ((-1, 1), (1, -1), (-1, -1)) if mirrored else ():
            put = {k: (x * dx, y * dy) for k, (x, y) in b.at.items()}
            if dy > 0 or roomy(put, dots, far) or not roomy(b.at, dots, far):  # upside down a name can come on the head under it
                ways.append(block(b.key, put, dots, seen, airy, name=(names or {}).get(b.key.removeprefix("team:")), named=named, ratio=ratio, team=True, rank=b.rank))
        return ways

    return Told(blocks, lone, you, (size[0] * seen, size[1] * seen), said, ranks, turned)


def opened(t: Told, projects: bool = False) -> Generator[None, None, Places | None]:
    """Everyone as they stand to each other, who is in a line with whom and who is at which side of whom, with just the
    room between them they are to have. projects: more of it between those of different ones. None: two stand on one spot."""
    blocks = [*t.teams, *t.lone, *t.you]
    now = []
    for b in blocks:  # its heads' middle stays where it is, wherever that is in its box
        now.append((b.now[0] - sum(x for x, _ in b.at.values()) / len(b.at), b.now[1] - sum(y for _, y in b.at.values()) / len(b.at)))
    lines: tuple[list[int], list[int]] = [0] * len(blocks), [0] * len(blocks)  # which line each is in, across and down
    for way in (0, 1):
        first, line = -math.inf, -1
        for i in sorted(range(len(blocks)), key=lambda i, way=way: now[i][way]):
            if now[i][way] > first + IN_LINE:
                first, line = now[i][way], line + 1
            lines[way][i] = line
    apart: tuple[dict[tuple[int, int], float], dict[tuple[int, int], float]] = {}, {}  # two lines, and how far from each other
    for i, a in enumerate(blocks):
        for j in range(i + 1, len(blocks)):
            b = blocks[j]
            more = GROUPS - 1.0 if projects and (a.project.casefold() or a.key) != (b.project.casefold() or b.key) else 0.0
            wants = ((a.wide + b.wide) / 2 + GAP + more * (a.air[0] + b.air[0]), (a.tall + b.tall) / 2 + GAP + more * (a.air[1] + b.air[1]))
            shares = [abs(now[i][way] - now[j][way]) / wants[way] if lines[way][i] != lines[way][j] else 0.0 for way in (0, 1)]
            if not max(shares):
                return None
            way = 0 if shares[0] >= shares[1] else 1
            pair = min(lines[way][i], lines[way][j]), max(lines[way][i], lines[way][j])
            apart[way][pair] = max(apart[way].get(pair, 0.0), wants[way])
    yield
    where = []
    for way in (0, 1):
        many = max(lines[way]) + 1
        near, far = [0.0] * many, [0.0] * many  # as near the first line as can be, and as near the last: between the two
        for (one, two), much in sorted(apart[way].items(), key=lambda it: it[0][1]):
            near[two] = max(near[two], near[one] + much)
        for (one, two), much in sorted(apart[way].items(), key=lambda it: -it[0][0]):
            far[one] = max(far[one], far[two] + much)
        where.append([(a + max(near) - b) / 2 for a, b in zip(near, far, strict=True)])
    return {b.key: (where[0][lines[0][i]], where[1][lines[1][i]]) for i, b in enumerate(blocks)}


def whole(kind: str, each: str, at: Mapping[str, Spot], dots: Mapping[str, Dot], talks: Mapping[tuple[str, str], int] | None = None,
          size: Spot = (1200.0, 760.0), ranks: Mapping[str, int] | None = None, along: bool = False,
          names: Names | None = None, room: int = USUAL, still: bool = False, tidy: bool = False) -> dict[str, Spot]:
    """Where everyone goes for one of WHOLE, in a window of this size: each, the shape of every team (SUITS, KEPT, or one
    of spaceformation.SHAPES). ranks: how soon each wants you (Block.rank). Those pinned stay, unless they are taken along:
    only those who go are told. names: how wide each team's name is on the screen, near by and far out.
    room: which of ROOMS. still: they stand so already, and only draw apart or together.
    tidy: near each other, each team drawn in a little and with little more than room of its own."""
    return drained(steps(kind, each, at, dots, talks, size, ranks, along, names, room, still, tidy))


def steps(kind: str, each: str, at: Mapping[str, Spot], dots: Mapping[str, Dot], talks: Mapping[tuple[str, str], int] | None = None,
          size: Spot = (1200.0, 760.0), ranks: Mapping[str, int] | None = None, along: bool = False,
          names: Names | None = None, room: int = USUAL, still: bool = False, tidy: bool = False) -> Generator[None, None, dict[str, Spot]]:
    """The same a little at a time: it stops for others a millisecond or so after it went on."""
    best_of, least = {}, math.inf
    for less in range(room, -1, -1):  # no wider than where the names are still to be read
        new = yield from laid_out(kind, each, at, dots, talks, size, ranks, along, names, less, still, tidy)
        needs = far_out(at | new, dots, size)
        if needs < least:
            best_of, least = new, needs
        if needs <= READ_FROM:
            break
    return best_of


def laid_out(kind: str, each: str, at: Mapping[str, Spot], dots: Mapping[str, Dot], talks: Mapping[tuple[str, str], int] | None = None,
          size: Spot = (1200.0, 760.0), ranks: Mapping[str, int] | None = None, along: bool = False,
          names: Names | None = None, room: int = USUAL, still: bool = False, tidy: bool = False) -> Generator[None, None, dict[str, Spot]]:
    """The same for just this room."""
    ranks, talks = ranks or {}, talks or {}
    staying = set() if along else {dots[k].team for k in at if dots[k].team and dots[k].pinned is not None}
    held = {k: spot for k, spot in at.items() if dots[k].team in staying or not along and dots[k].pinned is not None}
    round_them: dict[str, Spot] = {}
    for team in sorted(staying) if each not in (SUITS, KEPT) else ():
        round_them |= in_shape(each, team, held | round_them, dots, talks)
    held |= round_them
    goes = {k: spot for k, spot in at.items() if k not in held}
    if not goes:
        return round_them
    laid: dict[tuple[str, float, float], tuple[float, list[Block], Places]] = {}
    has = ROOMS[room]
    airy = has.air * (TIDY if tidy else CLOSE if kind == "tight" else 1.0)
    if tidy:
        goes = drawn_in(goes, dots)
    shapes = (each,) if each else SUITED.get(kind, (KEPT, "grid"))

    def lay(shape: str, far: float, seen: float, named: float = 0.0) -> Generator[None, None, float]:
        """Laid as seen from so far out, the teams themselves as from far: how far out it takes to see all of it."""
        if (shape, far, seen) in laid:
            return laid[shape, far, seen][0]
        t = told_of(shape, goes, dots, talks, size, ranks, far, seen, mirrored=not each, airy=airy, names=names, named=named, ratio=TIDY_APART if tidy else APART)
        yield
        places = (yield from opened(t, kind == "projects")) if still else None
        if places is None:
            places = yield from LAID[kind](t)
        blocks = [*t.teams, *t.lone, *t.you]
        left, top, right, bottom = extent(blocks, places)
        x0, y0 = (left + right) / 2, (top + bottom) / 2
        needs = share(right - left, bottom - top, size)
        laid[shape, far, seen] = needs, blocks, {k: (x - x0, y - y0) for k, (x, y) in places.items()}
        return needs

    def nearest(shape: str, whole_words: bool) -> Generator[None, None, tuple[tuple[str, float, float], float]]:
        """From how far out all of it is seen as it is laid for just that; FAR_MOST at the most."""
        near, seen = 1.0, FAR_MOST
        needs = yield from lay(shape, seen if whole_words else 1.0, seen)
        if needs > seen and not whole_words:  # nor so: the words at its edge wait too, the names have their room
            needs = yield from lay(shape, 1.0, 1.0, FAR_MOST)
            for half in (1.6, 1.4, 1.2):
                if (now := (yield from lay(shape, 1.0, half, FAR_MOST))) <= FAR_MOST:
                    return (shape, 1.0, half), now
            return (shape, 1.0, 1.0), needs
        if needs > seen:
            return (shape, seen, seen), needs
        for _ in range(STEPS):
            half = (near + seen) / 2
            if (yield from lay(shape, half if whole_words else 1.0, half)) <= half:
                seen = half
            else:
                near = half
        return (shape, seen if whole_words else 1.0, seen), seen

    def fitted() -> Generator[None, None, tuple[tuple[str, float, float], float]]:
        """Which of them, laid for the zoom it is seen at, and how far out that is."""
        best_of, least = (KEPT, 1.0, 1.0), math.inf
        for shape in shapes:
            # seen from farther out the words are larger on the ground: the nearest zoom at which all of it fits so
            way, needs = (shape, 1.0, 1.0), (yield from lay(shape, 1.0, 1.0))
            if needs > 1.0:
                way, needs = yield from nearest(shape, True)
                if needs > FAR_MOST:  # not with every word: some of a team's own wait till you come closer
                    way, needs = yield from nearest(shape, False)
            if needs * (BETTER if best_of in laid else 1.0) < least:
                best_of, least = way, needs
        return best_of, least

    wanted = airy
    for part in LESS:  # less round each team, before the words get too small
        airy, out = wanted * part, FEW if part == 1.0 else has.out
        laid.clear()
        needs = math.inf
        for shape in shapes:
            needs = min(needs, (yield from lay(shape, 1.0, out)))
        if needs <= out:
            break
    best_of, least = yield from fitted()
    if best_of[1] < best_of[2]:  # some words would wait: rather every word and less between them, where that is enough
        kept = dict(laid)
        for less in (LESS[-1], *(p for p in LESS[1:-1] if p < part)):  # the least of it first: with that they may not fit either
            airy = wanted * less
            laid.clear()
            closer, near = yield from fitted()
            if closer[1] == closer[2] and near <= has.out:
                best_of, least, kept = closer, near, dict(laid)
                if less != LESS[-1]:
                    break
            elif less == LESS[-1]:
                break
        laid.clear()
        laid.update(kept)
    _, blocks, places = laid[best_of]
    if not held and kind != "tight":
        out_by = least if least > 1.0 else max(least, 1.0 / has.near)
        places = spread(blocks, places, (size[0] * out_by, size[1] * out_by), has.spread)
    clear_of(blocks, places, held, dots, best_of[2], size)
    return round_them | {k: (places[b.key][0] + x, places[b.key][1] + y) for b in blocks for k, (x, y) in b.at.items()}


def clear_of(blocks: list[Block], places: Places, held: Mapping[str, Spot], dots: Mapping[str, Dot], far: float, size: Spot) -> None:
    """The whole of it over, under or beside those that stay, wherever all together are seen largest; blocks still on one
    of them go to the nearest free ground beside it."""
    if not held:
        return
    teams: dict[str, dict[str, Spot]] = {}
    for key, spot in held.items():
        teams.setdefault(dots[key].team or key, {})[key] = spot
    fixed = []
    for own in teams.values():
        one = block("", own, dots, far, team=bool(dots[next(iter(own))].team))
        fixed.append(box_of(one, one.now))

    def hit(one: Block, x: float, y: float) -> bool:
        w, h = one.wide / 2, one.tall / 2
        return any(x - w < c and a < x + w and y - h < d and b < y + h for a, b, c, d in fixed)

    left, top, right, bottom = extent(blocks, places)
    a, b, c, d = min(f[0] for f in fixed), min(f[1] for f in fixed), max(f[2] for f in fixed), max(f[3] for f in fixed)
    mid_x, mid_y = (a + c) / 2, (b + d) / 2

    def cost(shift: Spot) -> float:
        x, y = shift
        on = sum(hit(one, places[one.key][0] + x, places[one.key][1] + y) for one in blocks)
        return share(max(right + x, c) - min(left + x, a), max(bottom + y, d) - min(top + y, b), (size[0] * far, size[1] * far)) + 0.12 * on

    dx, dy = min([(0.0, 0.0), (mid_x, mid_y), *((x, y) for x in (0.0, mid_x) for y in (b - GAP - bottom, d + GAP - top)),
                  *((x, y) for y in (0.0, mid_y) for x in (a - GAP - right, c + GAP - left))], key=cost)
    for key, (x, y) in places.items():
        places[key] = x + dx, y + dy

    def free(one: Block, x: float, y: float) -> bool:
        w, h = one.wide / 2, one.tall / 2
        return not hit(one, x, y) and not any(
            abs(x - places[o.key][0]) < w + o.wide / 2 and abs(y - places[o.key][1]) < h + o.tall / 2 for o in blocks if o is not one)

    for one in sorted(blocks, key=lambda o: -o.wide * o.tall):
        x, y = places[one.key]
        if hit(one, x, y):
            spots = ((x + ring * 24.0 * math.cos(turn), y + ring * 20.0 * math.sin(turn)) for ring in range(1, 200)
                     for turn in (2 * math.pi * i / (6 + 2 * ring) for i in range(6 + 2 * ring)))
            places[one.key] = next((spot for spot in spots if free(one, *spot)), (x, y))
