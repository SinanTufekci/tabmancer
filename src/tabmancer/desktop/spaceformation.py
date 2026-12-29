"""Where everything stands in the space (graphspace): wherever you put it, and it stays there. No Qt here:
numbers in, numbers out, the same for the same teams whatever order they are told in.

Every head has a home of its own, kept across restarts (frame.save_canvas_homes, "spot:shop/api"). One seen for
the first time gets a place near its own: a new team a loose cloud round its lead on free ground, a new member a
free spot near its lead, a lone session one near its project's others. Those standing already do not move for it.
Room is made only where you put something down on another: the one under it goes aside to the nearest free spot
(step_aside). Nothing else moves anybody, but the settings' sliders (Forces), Tidy up and a shape (in_shape), which
you ask for. A shape is not kept: its heads live where it put them, as if you had dragged each there.

The first layout (lay_out) spreads the teams over the open ground, those who talk near each other, each a cloud
whose lines run through no head and no words, as far as a quick search finds one."""

from __future__ import annotations

import math
import random
import zlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace

Spot = tuple[float, float]

CLOUD = (98.0, 74.0)  # a team's cloud reaches so far each way, times the root of how many it has
ALONE = (92.0, 64.0)  # the ground a lone session is given
OWN = (52.0, 46.0)  # and you
FILL = 1.5  # the ground is this much more than the clouds on it
ROOMY = (0.72, 1.25)  # how far the clouds shrink or grow with the ground they have
LOOSE = 2.4  # a few alone take no more of a large ground than this many times what they need: not a corner each
PAD = 3.0  # between two heads' boxes, one put down beside the other
SLACK = 8.0  # two homes that overlap less than this were put so (words change a little): left as they are
NEAR_LEAD = (100.0, 135.0, 170.0, 210.0, 260.0, 320.0)  # how far from its lead a new member looks for a place
TRIES = 56  # spots a member tries in its cloud, each round
ROUNDS = 3  # a cloud's rounds after everyone has a first place
PASSES = 160
SHAPE_PAD = 12.0  # between two heads' boxes in a shape
BESIDE = 5.0  # and between a shape and those of others, where there is no room for more
NEARBY = 16  # rings a shape looks for free ground in with all its room, then with half of it, then as near as BESIDE
TITLE = 24.0  # the room a team's name takes over its heads
NAME_HALF = 100.0  # and to each side of its middle, where the words after it are as long as they mostly are
RING_MOST, FAN_MOST, TREE_MOST = 16, 7, 6  # more members than this: a second ring, arc, row
ROW_MOST, COLUMN_MOST = 4, 3  # and two rows or columns, the lead between them


@dataclass(frozen=True)
class Dot:
    """What the layout is told of a head: its box holds its words."""

    key: str
    name: str
    team: str = ""
    lead: bool = False
    half: float = 44.0  # half as wide as its words
    above: float = 25.0  # from its middle up (its head and context bar)
    below: float = 46.0  # and down (its head and words)
    project: str = ""
    pinned: Spot | None = None
    you: bool = False


@dataclass
class Home:
    """Where a head lives, in the settings' own measure (Forces 1); a team's ('team:shop'): its colour."""

    x: float = 0.0
    y: float = 0.0
    order: list[str] = field(default_factory=list)  # desktop.json's form asks for it (older: a ring's slots)
    made: str = ""  # when its team was made: a new team of an old name starts fresh
    tint: str = ""
    seen: str = ""  # the last day it was in the space: one long gone is let go


@dataclass(frozen=True)
class Forces:
    """The settings as the layout uses them, 1 each as built."""

    ring: float = 1.0  # how far a member stands from its lead
    spread: float = 1.0  # how far apart the teams and the lone ones do


def forces(link: float, distance: float, repel: float, centre: float) -> Forces:
    """The panel's sliders: a slack link lets a team out, a long one more so, the push does both, and the
    middle's pull brings the teams together."""
    ring = distance * (1.135 - 0.3 * min(1.0, link)) * repel ** 0.25
    gap = max(0.2, repel ** 0.5 * (1.6 - 0.6 * min(1.0, centre) - 0.25 * max(0.0, centre - 1.0)))
    return Forces(ring, ring ** 0.6 * gap ** 0.3)


def home_key(key: str) -> str:
    return f"spot:{key}"


# --- boxes and lines -------------------------------------------------------------------------------------------


def overlap(at: Spot, a: Dot, to: Spot, b: Dot, pad: float = PAD) -> tuple[float, float] | None:
    """How far two heads' boxes are into each other, across and down; None: not at all."""
    dx, dy = to[0] - at[0], to[1] - at[1]
    across = a.half + b.half + pad - abs(dx)
    if across <= 0:
        return None
    down = a.below + b.above + pad - dy if dy >= 0 else b.below + a.above + pad + dy
    return (across, down) if down > 0 else None


def through(ax: float, ay: float, bx: float, by: float, at: Spot, dot: Dot, pad: float = 0.0) -> bool:
    """Whether a straight line runs through a head or its words."""
    left, right = at[0] - dot.half + 6 - pad, at[0] + dot.half - 6 + pad
    top, bottom = at[1] - dot.above + 8 - pad, at[1] + dot.below - 3 + pad
    if max(ax, bx) < left or min(ax, bx) > right or max(ay, by) < top or min(ay, by) > bottom:
        return False
    dx, dy, enter, leave = bx - ax, by - ay, 0.0, 1.0
    for p, q in ((-dx, ax - left), (dx, right - ax), (-dy, ay - top), (dy, bottom - ay)):
        if p == 0:
            if q < 0:
                return False
        elif p < 0:
            enter = max(enter, q / p)
        else:
            leave = min(leave, q / p)
    return enter <= leave


def crossing(a: Spot, b: Spot, c: Spot, d: Spot) -> bool:
    def side(p: Spot, q: Spot, r: Spot) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def make_room(at: dict[str, Spot], dots: Mapping[str, Dot], held: Iterable[str]) -> dict[str, Spot]:
    """A layout's last touch: any two still on each other go apart the shorter way; those held stay, and the pinned.
    Only those who moved are told."""
    fixed = {k for k in held if k in at} | {k for k, dot in dots.items() if dot.pinned is not None}
    keys = sorted(at)
    now = dict(at)
    for turn in range(PASSES):
        still = True
        for i, a in enumerate(keys):
            for b in keys[i + 1:]:
                if a in fixed and b in fixed:
                    continue
                into = overlap(now[a], dots[a], now[b], dots[b])
                if into is None or (min(into) < SLACK and turn == 0 and a not in fixed and b not in fixed):
                    continue
                still = False
                (ax, ay), (bx, by) = now[a], now[b]
                share = 1.0 if a in fixed or b in fixed else 0.5
                if into[0] < into[1] * 1.1:
                    step = math.copysign((into[0] + 0.5) * share, bx - ax if bx != ax else 1.0)
                    ax, bx = (ax if a in fixed else ax - step), (bx if b in fixed else bx + step)
                else:
                    step = math.copysign((into[1] + 0.5) * share, by - ay if by != ay else 1.0)
                    ay, by = (ay if a in fixed else ay - step), (by if b in fixed else by + step)
                now[a], now[b] = (ax, ay), (bx, by)
        if still:
            break
    return {k: spot for k, spot in now.items() if spot != at[k]}


def step_aside(at: Mapping[str, Spot], dots: Mapping[str, Dot], held: Iterable[str]) -> dict[str, Spot]:
    """Those held were put down here: whoever they cover goes to the nearest free spot, away from them, and nobody else
    stirs. Only those who moved are told."""
    held = [k for k in held if k in at]
    now, out = dict(at), {}
    under: dict[str, str] = {}  # who is covered: by whom
    for key in sorted(k for k in at if k not in held and dots[k].pinned is None):
        over = next((h for h in held if overlap(at[h], dots[h], at[key], dots[key]) is not None), None)
        if over is not None:
            under[key] = over
    for key, over in sorted(under.items(), key=lambda pair: -math.dist(at[pair[0]], at[pair[1]])):
        now[key] = out[key] = free_near(dots[key], at[key], now, dots, away=at[over])
    return out


def free_near(dot: Dot, want: Spot, at: Mapping[str, Spot], dots: Mapping[str, Dot], pad: float = PAD,
              away: Spot | None = None) -> Spot:
    """The free spot nearest to where a head would stand; of those as near, the one farthest from away."""
    def free(spot: Spot) -> bool:
        return not any(overlap(spot, dot, other, dots[k], pad) for k, other in at.items() if k != dot.key)
    if free(want):
        return want
    first = math.atan2(want[1] - away[1], want[0] - away[0]) if away is not None and away != want else 0.0
    for ring in range(1, 60):
        turns = 8 + 2 * ring
        for i in range(turns):
            turn = first + 2 * math.pi * ((i + 1) // 2) * (1 if i % 2 else -1) / turns
            spot = (want[0] + ring * 16.0 * math.cos(turn), want[1] + ring * 14.0 * math.sin(turn))
            if free(spot):
                return spot
    return want


def names_over(at: Mapping[str, Spot], dots: Mapping[str, Dot], far: float = 1.0) -> tuple[dict[str, Spot], dict[str, Dot]]:
    """The boxes of the teams' names, over the middle of their heads: where, and how large. far: how far out all of it
    will be seen from (the words keep their size: farther out they take more of the ground)."""
    teams: dict[str, list[str]] = {}
    for key in at:
        if dots[key].team:
            teams.setdefault(dots[key].team, []).append(key)
    where, boxes = {}, {}
    for team, keys in teams.items():
        x, half = sum(at[k][0] for k in keys) / len(keys), NAME_HALF * far
        tops = {k: at[k][1] - dots[k].above for k in keys}
        under = [tops[k] for k in keys if abs(at[k][0] - x) < half + dots[k].half]
        where[f"name:{team}"] = x, min(under or tops.values())
        boxes[f"name:{team}"] = Dot(f"name:{team}", team, team, half=half, above=TITLE * far, below=0.0)
    return where, boxes


def off_names(at: Mapping[str, Spot], dots: Mapping[str, Dot], keys: Iterable[str], far: float = 1.0) -> dict[str, Spot]:
    """Those of these lone heads that stand on a team's name: the nearest free place off it. Only they are told."""
    names, boxes = names_over(at, dots, far)
    now, every, out = {**at, **names}, {**dots, **boxes}, {}
    for key in sorted(k for k in keys if not dots[k].team and dots[k].pinned is None):
        over = next((spot for name, spot in names.items() if overlap(at[key], dots[key], spot, boxes[name]) is not None), None)
        if over is not None:
            now[key] = out[key] = free_near(dots[key], at[key], now, every, away=over)
    return out


# --- a team's cloud ----------------------------------------------------------------------------------------------


def seeded(*names: str) -> random.Random:
    return random.Random(zlib.crc32("|".join(names).encode("utf-8")))


def cloud(dots: list[Dot], middle: Spot, reach: Spot, talks: Mapping[tuple[str, str], int],
          toward: Mapping[str, Spot] | None = None) -> dict[str, Spot]:
    """A team loosely round its lead, no two at the same distance: no words on others, no line of the lead's
    through a head, those who talk together near each other, one who talks to another team on that team's side."""
    dots = sorted(dots, key=lambda d: (not d.lead, d.key))
    rng, toward = seeded(*(d.key for d in dots)), toward or {}
    (cx, cy), (rx, ry) = middle, reach
    if len(dots) == 1:
        return {dots[0].key: middle}
    lead = dots[0] if dots[0].lead else None
    here = {d.key for d in dots}
    pairs = [k for k, n in talks.items() if n > 0 and k[0] in here and k[1] in here
             and (lead is None or lead.key not in k)]
    out: dict[str, Spot] = {}
    if lead is not None:
        turn = rng.uniform(0, 2 * math.pi)
        out[lead.key] = (cx + 0.16 * rx * math.cos(turn), cy + 0.16 * ry * math.sin(turn))
    far = {d.key: math.sqrt(0.2 + 0.8 * rng.random()) for d in dots}
    by_key = {d.key: d for d in dots}

    def cost(dot: Dot, spot: Spot) -> float:
        x, y = spot
        out_by = math.hypot((x - cx) / rx, (y - cy) / ry)
        total = 900.0 * max(0.0, out_by - 0.9) ** 2
        hub = out.get(lead.key) if lead is not None else (cx, cy)
        assert hub is not None
        total += 30.0 * (math.hypot((x - hub[0]) / rx, (y - hub[1]) / ry) - 0.95 * far[dot.key]) ** 2
        if (aim := toward.get(dot.key)) is not None:
            total += 14.0 * math.hypot((x - aim[0]) / rx, (y - aim[1]) / ry) / max(
                1.0, math.hypot((cx - aim[0]) / rx, (cy - aim[1]) / ry))
        for key, other in out.items():
            if key == dot.key:
                continue
            mate = by_key[key]
            if (into := overlap(spot, dot, other, mate, 8.0)) is not None:
                total += 60.0 + 1.5 * min(into)
            dx, dy = abs(x - other[0]), abs(y - other[1])
            total += 7.0 * (95.0 / (math.hypot(dx, dy * 1.25) + 20.0)) ** 2
            if lead is not None and key != lead.key:
                if through(*hub, *other, spot, dot):
                    total += 17.0
                if through(*hub, x, y, other, mate):
                    total += 17.0
        for a, b in pairs:
            if dot.key in (a, b):
                mate_at = out.get(b if a == dot.key else a)
                if mate_at is not None:
                    total += math.hypot(x - mate_at[0], y - mate_at[1]) / 55.0
                    total += sum(9.0 for key, other in out.items() if lead is not None
                                 and key not in (a, b, lead.key) and crossing(hub, other, spot, mate_at))
            elif a in out and b in out:
                total += 12.0 if through(*out[a], *out[b], spot, dot) else 0.0
                total += 9.0 if lead is not None and crossing(hub, spot, out[a], out[b]) else 0.0
        return total

    def tries(dot: Dot) -> list[Spot]:
        spots = [out[dot.key]] if dot.key in out else []
        for _ in range(TRIES):
            turn, off = rng.uniform(0, 2 * math.pi), math.sqrt(rng.uniform(0.05, 0.95))
            spots.append((cx + rx * off * math.cos(turn), cy + ry * off * math.sin(turn)))
        return spots

    mates = [d for d in dots if d is not lead]
    for _ in range(ROUNDS + 1):
        for dot in mates:
            out[dot.key] = min(tries(dot), key=lambda spot, dot=dot: cost(dot, spot))
    for key, spot in make_room(out, by_key, [lead.key] if lead is not None else []).items():
        out[key] = spot
    return out


# --- the first layout, and Tidy up -----------------------------------------------------------------------------


@dataclass
class Ground:
    """What one team, one lone session or you is given of the open ground: an oval."""

    key: str
    dots: list[Dot]
    rx: float
    ry: float
    x: float = 0.0
    y: float = 0.0


def grounds(dots: Iterable[Dot], roomy: float) -> list[Ground]:
    teams: dict[str, list[Dot]] = {}
    out = []
    for dot in sorted(dots, key=lambda d: d.key):
        if dot.team:
            teams.setdefault(dot.team, []).append(dot)
        else:
            rx, ry = OWN if dot.you else (max(ALONE[0], dot.half + 24), ALONE[1])
            out.append(Ground(dot.key, [dot], rx * min(1.0, roomy), ry * min(1.0, roomy)))
    for team, mates in teams.items():
        k = math.sqrt(len(mates)) * roomy
        out.append(Ground(f"team:{team}", mates, max(CLOUD[0] * k, max(d.half for d in mates) + 14), max(CLOUD[1] * k, 58.0)))
    return out


def lay_out(dots: list[Dot], talks: Mapping[tuple[str, str], int], size: Spot, *, cluster: bool = True,
            fixed: Mapping[str, Spot] | None = None, others: Mapping[str, Dot] | None = None) -> dict[str, Spot]:
    """Everyone told of over a ground of this size round (0, 0), clear of those who stand there already (fixed,
    others). More than it holds: a larger one of the same shape."""
    fixed, others = dict(fixed or {}), dict(others or {})
    wide, tall = max(320.0, size[0]), max(240.0, size[1])
    needed = FILL * math.pi * sum(g.rx * g.ry for g in grounds([*dots, *(others[k] for k in fixed)], 1.0))
    roomy = min(ROOMY[1], max(ROOMY[0], math.sqrt(wide * tall / max(1.0, needed))))
    needed *= roomy ** 2
    more = max(1.0 if fixed else min(1.0, math.sqrt(LOOSE * needed / (wide * tall))), math.sqrt(needed / (wide * tall)))
    half_w, half_h = wide * more / 2, tall * more / 2
    for x, y in fixed.values():
        half_w, half_h = max(half_w, abs(x) + 140), max(half_h, abs(y) + 110)
    whole = grounds(dots, roomy)
    whole.sort(key=lambda g: (g.dots[0].you, len(g.dots) == 1, -len(g.dots), g.key))
    whose = {d.key: g.key for g in whole for d in g.dots}
    own = {d.key for d in dots if d.you}
    said: dict[tuple[str, str], float] = {}
    for (a, b), count in talks.items():
        one, two = whose.get(a), whose.get(b)
        if count > 0 and one is not None and two is not None and one != two and not {one, two} & own:
            for k in ((one, two), (two, one)):
                said[k] = min(4.0, said.get(k, 0.0) + 1.0 + min(1.0, count / 10))
    rng = seeded(*whose)
    across = max(6, min(17, round(half_w * 2 / 95)))
    down = max(5, min(11, round(half_h * 2 / 85)))
    grid = [((i + rng.uniform(0.15, 0.85)) / across * 2 - 1, (j + rng.uniform(0.15, 0.85)) / down * 2 - 1)
            for i in range(across) for j in range(down)]
    solid = [(x, y, others[k].half + 8, (others[k].above + others[k].below) / 2 + 8) for k, (x, y) in fixed.items()]

    def cost(g: Ground, x: float, y: float, placed: list[Ground]) -> float:
        total = 0.0
        for ox, oy, rx, ry in solid:
            off = math.hypot((x - ox) / (g.rx + rx), (y - oy) / (g.ry + ry))
            if off < 1.0:
                total += 900.0 * (1.0 - off) + 25.0
        for o in placed:
            off = math.hypot((x - o.x) / (g.rx + o.rx), (y - o.y) / (g.ry + o.ry))
            if off < 1.02:
                total += 900.0 * (1.02 - off) + 25.0
            total += 14.0 / (off + 0.2) + 12.0 * said.get((g.key, o.key), 0.0) * max(0.0, off - 1.05)
            if len(g.dots) == 1 == len(o.dots):
                if cluster and g.dots[0].project and g.dots[0].project.casefold() == o.dots[0].project.casefold():
                    total += 7.0 * max(0.0, off - 1.05)
                total += (7.0 if abs(y - o.y) < 40 else 0.0) + (5.0 if abs(x - o.x) < 36 else 0.0)
        return total

    placed: list[Ground] = []
    for turn in range(3):
        for g in whole:
            if len(g.dots) == 1:
                continue  # once, after the teams
            rest = [o for o in placed if o is not g]
            room_x, room_y = max(0.0, half_w - g.rx), max(0.0, half_h - g.ry)
            g.x, g.y = min(((u * room_x, v * room_y) for u, v in grid), key=lambda at, g=g, rest=rest: cost(g, *at, rest))
            if g not in placed:
                placed.append(g)
    for g in whole:
        if g not in placed:
            room_x, room_y = max(0.0, half_w - g.rx), max(0.0, half_h - g.ry)
            if g.dots[0].you:
                break
            g.x, g.y = min(((u * room_x, v * room_y) for u, v in grid), key=lambda at, g=g: cost(g, *at, placed))
            placed.append(g)
    middles = {g.key: (g.x, g.y) for g in whole}
    out: dict[str, Spot] = {}
    for g in whole:
        toward = {}
        for (a, b), count in talks.items():
            for mine, theirs in ((a, b), (b, a)):
                if count > 0 and whose.get(mine) == g.key and whose.get(theirs, g.key) not in (g.key, *own):
                    toward[mine] = middles[whose[theirs]]
        if not g.dots[0].you:
            out |= cloud(g.dots, (g.x, g.y), (g.rx, g.ry), talks, toward)
    every = others | {d.key: d for d in dots}
    if (you := next((d for d in dots if d.you), None)) is not None:
        out[you.key] = yours(you, fixed | out, every, talks, (half_w - OWN[0], half_h - OWN[1]))
    out |= make_room(fixed | out, {k: every[k] for k in fixed.keys() | out.keys()}, fixed)
    out |= off_names(fixed | out, every, out, max(1.0, more))
    return {k: spot for k, spot in out.items() if k not in fixed}


def yours(you: Dot, at: Mapping[str, Spot], dots: Mapping[str, Dot], talks: Mapping[tuple[str, str], int], half: Spot) -> Spot:
    """Your own place: near those you write to, in the open, the lines to them through as little as can be."""
    ends = [k for pair in talks if you.key in pair for k in pair if k != you.key and k in at]
    leads = {dots[k].team: k for k in at if dots[k].lead}
    spokes = [(leads[dots[k].team], k) for k in at if dots[k].team in leads and leads[dots[k].team] != k]
    best, least = (0.0, half[1]), math.inf
    for i in range(27):
        for j in range(17):
            spot = ((i / 13 - 1) * half[0], (j / 8 - 1) * half[1])
            if any(overlap(spot, you, other, dots[k], 14.0) for k, other in at.items()):
                continue
            total = sum(26.0 / (0.3 + math.hypot(spot[0] - x, (spot[1] - y) * 1.2) / 100.0) ** 2 for x, y in at.values())
            total += sum(12.0 for a, b in spokes if through(*at[a], *at[b], spot, you))
            for end in ends:
                there = at[end]
                total += math.hypot(spot[0] - there[0], spot[1] - there[1]) / 32.0
                total += sum(9.0 for k, other in at.items() if k != end and through(*spot, *there, other, dots[k]))
                total += sum(5.0 for a, b in spokes if end not in (a, b) and crossing(spot, there, at[a], at[b]))
            if total < least:
                best, least = spot, total
    return best


# --- one who comes --------------------------------------------------------------------------------------------------


def beside(dot: Dot, at: Mapping[str, Spot], dots: Mapping[str, Dot], away: Mapping[str, Spot] | None = None,
           cluster: bool = True) -> Spot:
    """A new head's place: a member's near its lead (or its mates' middle), its line through nobody; a lone
    session's near its project's others, else at the edge of what is there. away: the homes of those not here,
    left open when it can."""
    mates = [k for k in at if dots[k].team == dot.team] if dot.team else [
        k for k in at if cluster and dot.project and not dots[k].team and dots[k].project.casefold() == dot.project.casefold()]
    if not at:
        return 0.0, 0.0
    hub_key = next((k for k in mates if dots[k].lead), None)
    if hub_key is not None:
        hub = at[hub_key]
    else:
        near = mates or list(at)
        hub = (sum(at[k][0] for k in near) / len(near), sum(at[k][1] for k in near) / len(near))
    spokes = [(at[k], at[m]) for k in at if dots[k].lead for m in at if m != k and dots[m].team == dots[k].team]
    start = seeded(dot.key).uniform(0, 2 * math.pi)
    reaches = NEAR_LEAD if mates else tuple(110.0 + 60.0 * i for i in range(16))
    best, least = None, math.inf
    for reach in reaches:
        turns = 18 if reach < 400 else 30
        for i in range(turns):
            turn = start + 2 * math.pi * i / turns
            spot = (hub[0] + reach * math.cos(turn), hub[1] + reach * 0.8 * math.sin(turn))
            if any(overlap(spot, dot, other, dots[k], 10.0) for k, other in at.items()):
                continue
            total = reach / 22.0
            total += sum(9.0 for a, b in spokes if through(*a, *b, spot, dot))
            if hub_key is not None:
                total += sum(9.0 for k, other in at.items() if k != hub_key and through(*hub, *spot, other, dots[k]))
            total += sum(3.0 for other in (away or {}).values() if abs(other[0] - spot[0]) < 80 and abs(other[1] - spot[1]) < 60)
            if total < least:
                best, least = spot, total
    return best if best is not None else free_near(dot, (hub[0] + 120.0, hub[1]), at, dots)


# --- a team put into a shape ----------------------------------------------------------------------------------------

SHAPES = ("ring", "fan", "tree", "row", "column", "grid", "cloud")


def spread_out(at: list[Spot], cell: Dot, hub: Dot | None, pad: float = SHAPE_PAD) -> bool:
    """Whether heads of this size at these places, and the lead at (0, 0), are all clear of each other."""
    return not any(overlap(a, cell, b, cell, pad) for i, a in enumerate(at) for b in at[i + 1:]) and (
        hub is None or not any(overlap((0.0, 0.0), hub, a, cell, pad) for a in at))


def on_arc(count: int, first: float, last: float, cell: Dot, hub: Dot | None, inner: list[Spot], flat: float) -> list[Spot]:
    """So many heads evenly from one angle to another round (0, 0), as near as they and those inside have room."""
    for step in range(400):
        reach = 60.0 + 6.0 * step
        turns = [first + (last - first) * (i / (count - 1) if count > 1 else 0.5) for i in range(count)]
        out = [(reach * math.cos(t), reach * flat * math.sin(t)) for t in turns]
        if spread_out([*inner, *out], cell, hub):
            return out
    return out


def in_rows(counts: list[int], wide: float, tall: float, top: float) -> list[Spot]:
    """Rows of so many each, every one in the middle under the one before."""
    return [((i - (count - 1) / 2) * wide, top + row * tall) for row, count in enumerate(counts) for i in range(count)]


def shares(count: int, rows: int) -> list[int]:
    """So many over so many rows, the longer ones last."""
    return [(count + i) // rows for i in range(rows)]


def slots(shape: str, count: int, cell: Dot, hub: Dot | None) -> list[Spot]:
    """The places a shape has for so many members; its lead (hub) is at (0, 0)."""
    wide, tall = 2 * cell.half + SHAPE_PAD, cell.above + cell.below + SHAPE_PAD
    if not count:
        return []
    if shape == "ring":  # nobody straight under the lead: its words are there
        inside = 0 if count <= RING_MOST else round(count * 0.38)
        out: list[Spot] = []
        for many in filter(None, (inside, count - inside)):
            step = 2 * math.pi / many
            first = -math.pi / 2 + (0.0 if many % 2 else step / 2)
            out += on_arc(many, first, first + step * (many - 1), cell, hub, out, 0.84)
        return out
    if shape == "fan":  # over the lead, a second arc through the first one's gaps
        inside = 0 if count <= FAN_MOST else (count - 1) // 2
        out = []
        for many in filter(None, (inside, count - inside)):
            half = min(math.pi * 0.47, math.pi / 7 * (many - 1)) if not inside else math.pi * (0.36 if many == inside else 0.47)
            out += on_arc(many, -math.pi / 2 - half, -math.pi / 2 + half, cell, hub, out, 0.9)
        return out
    down = (hub.below if hub is not None else 0.0) + cell.above + SHAPE_PAD
    if shape == "tree":  # more than one row: as far out as it takes for the lead's lines to go between those above
        rows = shares(count, math.ceil(count / TREE_MOST))
        if len(rows) == 1:
            return in_rows(rows, wide, tall, down + 12.0)

        def covered(at: list[Spot]) -> float:
            hits = sum(through(0.0, 0.0, *a, b, cell) for a in at for b in at if b[1] < a[1])
            return hits * wide * 0.8 + max(x for x, _ in at) - min(x for x, _ in at)

        return min(([(x * (1.0 + 0.1 * more * (y > down + 13.0) + 0.1 * out), y) for x, y in in_rows(rows, wide, tall, down + 12.0)]
                    for out in range(7) for more in range(8)), key=covered)
    if shape in ("row", "column"):
        along = shape == "row"
        step = wide if along else tall
        first = step if hub is None else (hub.half + cell.half + SHAPE_PAD if along
                                          else max(hub.above + cell.below, hub.below + cell.above) + SHAPE_PAD)
        if count <= (ROW_MOST if along else COLUMN_MOST):  # the lead in the middle of it
            before = count // 2
            off = [-(first + step * i) for i in reversed(range(before))] + [first + step * i for i in range(count - before)]
            return [(d, 0.0) if along else (0.0, d) for d in off]
        sides = [count - count // 2, count // 2]  # two of them, the lead between
        gap = (max(hub.above + cell.below, hub.below + cell.above) if along else hub.half + cell.half) if hub is not None else 0.0
        gap = max((tall if along else wide) / 2, gap + SHAPE_PAD)
        return [((i - (many - 1) / 2) * step, side * gap) if along else (side * gap, (i - (many - 1) / 2) * step)
                for side, many in zip((-1, 1), sides, strict=True) for i in range(many)]
    whole = count + (hub is not None)  # a grid, the lead as near its middle as can be, the longer rows there too
    counts = shares(whole, max(1, round(math.sqrt(whole))))
    counts = counts[::-2][::-1] + counts[-2::-2] if len(counts) > 2 else counts[::-1]
    wide, tall = max(wide, cell.half + (hub.half if hub is not None else 0.0) + SHAPE_PAD), max(tall, down)
    spots = in_rows(counts, wide, tall, 0.0)
    if hub is not None:
        row = (len(counts) - 1) // 2
        seat = spots.pop(sum(counts[:row]) + (counts[row] - 1) // 2)
        spots = [(x - seat[0], y - seat[1]) for x, y in spots]
    return spots


def seated(mates: list[Dot], places: list[Spot], at: Mapping[str, Spot], cell: Dot,
           talks: Mapping[tuple[str, str], int]) -> dict[str, Spot]:
    """Who gets which place: near where each is now, those who talk near each other with nobody between."""
    keys = [d.key for d in mates]
    mx, my = (sum(at[k][i] for k in keys) / len(keys) for i in (0, 1))
    px, py = (sum(p[i] for p in places) / len(places) for i in (0, 1))
    way = [[math.dist((at[k][0] - mx, at[k][1] - my), (p[0] - px, p[1] - py)) / 90.0 for p in places] for k in keys]
    apart = [[math.dist(a, b) / 45.0 + sum(4.0 for c in places if c not in (a, b) and through(*a, *b, c, cell))
              for b in places] for a in places]
    pairs = [(keys.index(a), keys.index(b)) for a, b in sorted(talks) if talks[a, b] > 0 and a in keys and b in keys]
    seat = list(range(len(keys)))

    def cost() -> float:
        return sum(way[i][s] for i, s in enumerate(seat)) + sum(apart[seat[a]][seat[b]] for a, b in pairs)

    least = cost()
    for _ in range(12):
        before = least
        for i in range(len(seat)):
            for j in range(i + 1, len(seat)):
                seat[i], seat[j] = seat[j], seat[i]
                if (now := cost()) < least - 1e-6:
                    least = now
                else:
                    seat[i], seat[j] = seat[j], seat[i]
        if least == before:
            break
    return {k: places[s] for k, s in zip(keys, seat, strict=True)}


def shaped(shape: str, dots: list[Dot], at: Mapping[str, Spot], talks: Mapping[tuple[str, str], int] | None = None,
           toward: Mapping[str, Spot] | None = None) -> dict[str, Spot]:
    """A team in one of SHAPES, wherever that lies: at tells who is near whom now."""
    dots, talks = sorted(dots, key=lambda d: (not d.lead, d.key)), talks or {}
    if shape == "cloud":
        k = math.sqrt(len(dots))
        reach = max(CLOUD[0] * k, max(d.half for d in dots) + 14), max(CLOUD[1] * k, 58.0)
        middle = tuple(sum(at[d.key][i] for d in dots) / len(dots) for i in (0, 1))
        return cloud(dots, middle, reach, talks, toward)
    hub = dots[0] if dots[0].lead else None
    mates = dots[1:] if hub is not None else dots
    out = {hub.key: (0.0, 0.0)} if hub is not None else {}
    if mates:
        cell = Dot("", "", half=max(d.half for d in mates), above=max(d.above for d in mates), below=max(d.below for d in mates))
        out |= seated(mates, slots(shape, len(mates), cell, hub), at, cell, talks)
    return out


def hull(spots: list[Spot]) -> list[Spot]:
    """The corners round these, in turn."""
    def side(way: list[Spot]) -> list[Spot]:
        out: list[Spot] = []
        for c in way:
            while len(out) > 1 and ((out[-1][0] - out[-2][0]) * (c[1] - out[-2][1])
                                    <= (out[-1][1] - out[-2][1]) * (c[0] - out[-2][0])):
                out.pop()
            out.append(c)
        return out[:-1]
    spots = sorted(set(spots))
    return side(spots) + side(spots[::-1])


def within(spot: Spot, corners: list[Spot]) -> bool:
    return len(corners) > 2 and all((b[0] - a[0]) * (spot[1] - a[1]) > (b[1] - a[1]) * (spot[0] - a[0])
                                    for a, b in zip(corners, [*corners[1:], corners[0]], strict=True))


def middle_of(at: Mapping[str, Spot], dots: Mapping[str, Dot]) -> Spot:
    """The middle of what these heads and their words cover."""
    return ((min(x - dots[k].half for k, (x, _) in at.items()) + max(x + dots[k].half for k, (x, _) in at.items())) / 2,
            (min(y - dots[k].above for k, (_, y) in at.items()) + max(y + dots[k].below for k, (_, y) in at.items())) / 2)


def titled(at: Mapping[str, Spot], dots: Mapping[str, Dot]) -> dict[str, Dot]:
    """The heads with room over each team's highest ones for its name."""
    tops: dict[str, float] = {}
    for key, (_, y) in at.items():
        if team := dots[key].team:
            tops[team] = min(tops.get(team, math.inf), y - dots[key].above)
    return {k: replace(dots[k], above=dots[k].above + TITLE) if dots[k].team and y - dots[k].above < tops[dots[k].team] + TITLE
            else dots[k] for k, (_, y) in at.items()}


def in_shape(shape: str, team: str, at: Mapping[str, Spot], dots: Mapping[str, Dot],
             talks: Mapping[tuple[str, str], int] | None = None, air: Spot = (0.0, 0.0), apart: float = 0.0) -> dict[str, Spot]:
    """Where a team's heads go for a shape: about where the team is, or on the nearest free ground, nobody else moved.
    Those pinned stay; a lead pinned has the shape round it. Only those who go are told.
    air: what is to be clear between it and other teams, across and down; apart: their heads so many times farther off
    than its own are from each other. Half of it, or none, where there is no such ground near."""
    mates = {k: dots[k] for k in at if dots[k].team == team}
    goes = {k for k, dot in mates.items() if dot.pinned is None}
    lead = next((k for k, dot in mates.items() if dot.lead), None)
    if not goes or len(mates) < 2:
        return {}
    here = {k: at[k] for k in mates if k in goes or k == lead}
    toward = {mine: at[other] for pair in talks or {} for mine, other in (pair, pair[::-1])
              if mine in here and other in at and dots[other].team != team and not dots[other].you}
    new = shaped(shape, [mates[k] for k in here], here, talks, toward)
    held = lead is not None and lead not in goes
    (fx, fy), (tx, ty) = (new[lead], at[lead]) if held and lead is not None else (middle_of(new, mates), middle_of(here, mates))
    new = {k: (x + tx - fx, y + ty - fy) for k, (x, y) in new.items() if k in goes}
    there = {k: spot for k, spot in at.items() if k not in goes}
    if held:  # it stays round its lead: those with no room there go beside it
        for key in sorted(new, key=lambda k: math.dist(new[k], at[lead or k])):
            there[key] = new[key] = free_near(dots[key], new[key], there, dots)
        return new
    others, own = titled(there, dots), titled(new, mates)
    boxes = [(spot, others[k]) for k, spot in there.items()]
    between = max((min(math.dist(a, b) for j, b in new.items() if j != k) for k, a in new.items()), default=0.0) if len(new) > 1 else 0.0

    def free(dx: float, dy: float, much: float) -> bool:
        for spot, dot in boxes:
            other = bool(dot.team)  # a lone one may stand nearer
            wide, tall = (air[0] * much, air[1] * much) if other else (0.0, 0.0)
            wider = replace(dot, half=dot.half + wide, above=dot.above + tall, below=dot.below + tall) if other and much else dot
            for k, (x, y) in new.items():
                here = x + dx, y + dy
                if overlap(here, own[k], spot, wider, BESIDE) or other and much and math.dist(here, spot) < between * apart * much:
                    return False
        return True

    round_them = hull(list(new.values()))
    tries = [(range(NEARBY), True, 1.0), (range(NEARBY), True, 0.7)] if air[0] or apart else []
    for rings, alone, much in (*tries, (range(NEARBY), True, 0.0), (range(160), False, 0.0)):  # nobody else among them, if that is not far off
        for ring in rings:
            turns = max(1, 6 * ring)
            for i in range(turns):
                turn = 2 * math.pi * i / turns
                dx, dy = ring * 22.0 * math.cos(turn), ring * 18.0 * math.sin(turn)
                if free(dx, dy, much) and not (alone and any(within((x - dx, y - dy), round_them) for (x, y), _ in boxes)):
                    return {k: (x + dx, y + dy) for k, (x, y) in new.items()}
    return new


def all_in_shape(shape: str, at: Mapping[str, Spot], dots: Mapping[str, Dot],
                 talks: Mapping[tuple[str, str], int] | None = None, air: Spot = (0.0, 0.0), apart: float = 0.0) -> dict[str, Spot]:
    """Every team in a shape of its own, the largest first, each on free ground; the lone ones and you stay."""
    teams: dict[str, int] = {}
    for key in at:
        if dots[key].team:
            teams[dots[key].team] = teams.get(dots[key].team, 0) + 1
    waiting = sorted(teams, key=lambda t: (-teams[t], t))
    out: dict[str, Spot] = {}
    for i, team in enumerate(waiting):
        later = set(waiting[i + 1:])  # they find their own ground after it: only their pinned are in its way
        now = {k: out.get(k, spot) for k, spot in at.items() if dots[k].team not in later or dots[k].pinned is not None}
        out |= in_shape(shape, team, now, dots, talks, air, apart)
    return out


# --- the homes and where they are drawn ----------------------------------------------------------------------------


def drawn(home: Spot, hub: Spot | None, by: Forces) -> Spot:
    """Where a home is with the settings' sliders as they are: hub, its lead's home."""
    if hub is None:
        return home[0] * by.spread, home[1] * by.spread
    return hub[0] * by.spread + (home[0] - hub[0]) * by.ring, hub[1] * by.spread + (home[1] - hub[1]) * by.ring


def undrawn(spot: Spot, hub: Spot | None, by: Forces) -> Spot:
    """The home a drawn place stands for: hub, where its lead is drawn."""
    if hub is None:
        return spot[0] / by.spread, spot[1] / by.spread
    return (hub[0] / by.spread + (spot[0] - hub[0]) / by.ring, hub[1] / by.spread + (spot[1] - hub[1]) / by.ring)


def plan(dots: list[Dot], homes: dict[str, Home], standing: Mapping[str, Spot], *,
         made: Mapping[str, str] | None = None, talks: Mapping[tuple[str, str], int] | None = None,
         by: Forces | None = None, size: Spot = (1200.0, 800.0), cluster: bool = True) -> dict[str, Spot]:
    """Where every head goes. standing: those here already and where they are drawn: they stay. The rest go home, or
    get a home here (homes is filled in). made: when each team was."""
    made, talks, by = made or {}, talks or {}, by or Forces()
    every = {d.key: d for d in dots}
    for team in sorted({d.team for d in dots if d.team}):
        whole = homes.setdefault(f"team:{team}", Home())
        born = made.get(team, "")
        if born and whole.made and whole.made != born:  # another team of the same name
            for key in [k for k in homes if k.startswith(home_key(f"{team}/"))]:
                del homes[key]
            whole.tint = ""
        whole.made = born or whole.made
    leads = {d.team: d.key for d in dots if d.team and d.lead}
    out = {k: spot for k, spot in standing.items() if k in every}
    first = not out  # nobody stands anywhere yet
    for dot in dots:
        if dot.pinned is not None:
            out[dot.key] = dot.pinned

    def hub_home(dot: Dot) -> Spot | None:
        lead = homes.get(home_key(leads[dot.team])) if dot.team in leads and leads[dot.team] != dot.key else None
        return None if lead is None else (lead.x, lead.y)

    back = sorted((d for d in dots if d.key not in out and home_key(d.key) in homes), key=lambda d: (not d.lead, d.key))
    built = by == Forces()
    for dot in back:
        home = homes[home_key(dot.key)]
        want = drawn((home.x, home.y), hub_home(dot), by)
        out[dot.key] = free_near(dot, want, out, every, -SLACK) if built else want
    if not built:
        out |= make_room(out, every, standing.keys())
    fresh = [d for d in dots if d.key not in out]
    if fresh and first and not back:
        laid = lay_out(fresh, talks, size, cluster=cluster, fixed=out, others=every)
        if not built:  # laid out in the settings' own measure, drawn by the sliders as they are
            for dot in sorted(fresh, key=lambda d: (not d.lead, d.key)):
                (x, y), hub = laid[dot.key], leads.get(dot.team)
                if hub is None or hub == dot.key or hub not in laid:
                    out[dot.key] = x * by.spread, y * by.spread
                else:
                    (hx, hy), (tx, ty) = laid[hub], out[hub]
                    out[dot.key] = tx + (x - hx) * by.ring, ty + (y - hy) * by.ring
            out |= make_room(out, every, ())
        else:
            out |= laid
        settle(homes, out, every, [d.key for d in fresh], by)
    elif fresh:
        there = {d.team for d in dots if d.team and d.key in out}
        whole_new = [d for d in fresh if d.team and d.team not in there] if out else fresh
        if whole_new:
            out |= lay_out(whole_new, talks, size, cluster=cluster, fixed=out, others=every)
        for dot in sorted((d for d in fresh if d.key not in out), key=lambda d: (d.you, not d.lead, d.key)):
            prefix = home_key(f"{dot.team}/") if dot.team else ""
            away = {k: (h.x, h.y) for k, h in homes.items() if prefix and k.startswith(prefix)
                    and k.removeprefix("spot:") not in every}
            if dot.you and out:
                out[dot.key] = yours(dot, out, every, talks, (max(abs(x) for x, _ in out.values()) + 90.0,
                                                              max(abs(y) for _, y in out.values()) + 70.0))
            else:
                out[dot.key] = beside(dot, out, every, away, cluster)
                out |= off_names(out, every, [dot.key], 1.2)
        settle(homes, out, every, [d.key for d in fresh], by)
    for dot in dots:
        if dot.pinned is not None:
            settle(homes, out, every, [dot.key], by)
    return out


def settle(homes: dict[str, Home], at: Mapping[str, Spot], dots: Mapping[str, Dot], keys: Iterable[str], by: Forces) -> None:
    """These live where they are drawn now. A lead that moved: its whole team's homes are told anew, so nobody of it
    is drawn elsewhere."""
    leads = {d.team: k for k, d in dots.items() if d.team and d.lead and k in at}
    keys = set(keys)
    moved = {dots[k].team for k in keys if dots[k].lead and dots[k].team}
    keys |= {k for k in at if dots[k].team in moved and dots[k].team}
    for key in keys:
        dot = dots[key]
        hub = leads.get(dot.team)
        x, y = undrawn(at[key], at[hub] if hub is not None and hub != key else None, by)
        home = homes.setdefault(home_key(key), Home())
        home.x, home.y = x, y
