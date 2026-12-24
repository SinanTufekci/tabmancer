"""Where everything stands in the space (graphspace): each team a body with a steady shape of its own, not a
handful of loose dots. No Qt here: numbers in, numbers out, the same for the same teams whatever order they
are told in, so a restart moves nothing.

A team is a formation: its lead in the middle, each member in a slot of its own on a ring round it (a second
ring from the eleventh), the ring as wide as its words need; with nobody leading, the ring alone. Two members who
talk most get slots side by side when the shape is first made; after that a slot is kept, and one who leaves
leaves it open. Lone sessions of one project stand together in a small block (an island), the others alone.

Each body has a home, kept across restarts (frame.save_canvas_homes): the first time it is seen, the free spot
nearest the middle that keeps the whole in balance; after that where it was, or where you dragged it. Bodies
never overlap: one that grew moves its neighbours over, just as far as it needs. You stand in the middle with clear ground all round."""

from __future__ import annotations

import functools
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from itertools import combinations

RING_WHOLE = 10  # as many as this stand on one ring; more: RING_ONE of them, the rest on a second round it
RING_ONE = 8
RING_FROM = 62.0  # a ring is never tighter than this
RING_STEP = 3.0
WORD_GAP = 8.0  # between two dots' boxes on a ring as built
WORD_TIGHT = 2.0  # and at the least, with the settings' distance turned down
BODY_PAD = 9.0  # from the farthest corner of its words to a body's edge
HEAD = 14.0  # more over its dots: the team's name sits on the edge there
BODY_LEAST = 58.0
ABSENT = 44.0  # half as wide as a member who is not here is taken to be
YOU_CLEAR = 54.0  # the ground round you that no body enters
TOUCH = 0.4  # an overlap smaller than this is none (homes are kept to a tenth)
GAP = 20.0  # between two bodies' edges
SPOT_STEP, SPOT_TURNS = 14.0, 36  # the spots tried for a new home: rings this far apart, this many on each
BALANCE = 0.45  # how much a new home minds where the others are: opposite them, not behind them
NEAR = 0.5  # how much it minds the teams its own talks to: beside them
APART_PASSES = 160


@dataclass(frozen=True)
class Dot:
    """What the plan is told of a dot in the space."""

    key: str
    name: str  # its slot is kept by this: a member's name, a lone session's id
    team: str = ""
    lead: bool = False
    live: bool = True
    half: float = ABSENT  # its box: half as wide as its words
    above: float = 20.0  # from its middle up (its dot and context bar)
    below: float = 45.0  # and down (its dot and words)
    top_half: float = 14.0  # half as wide as its dot and context bar
    project: str = ""
    pinned: tuple[float, float] | None = None


@dataclass
class Home:
    """Where a body lives, in the settings' own measure (spread 1), and the order of its slots."""

    x: float
    y: float
    order: list[str] = field(default_factory=list)
    made: str = ""  # when its team was made: a new team of an old name starts fresh
    tint: str = ""  # its team's colour, the same each time
    seen: str = ""  # the last day it was in the space: one long gone is let go


@dataclass
class Body:
    key: str
    team: str
    x: float
    y: float
    r: float
    offsets: dict[str, tuple[float, float]]  # each dot's place from the body's middle
    fixed: bool = False


@dataclass(frozen=True)
class Forces:
    """The settings as the plan uses them, 1 each as built."""

    ring: float = 1.0  # a ring's width
    gap: float = 1.0  # the ground between bodies

    @property
    def spread(self) -> float:
        return self.ring ** 0.6 * self.gap ** 0.3


def forces(link: float, distance: float, repel: float, centre: float) -> Forces:
    """The panel's sliders: a slack link lets its ring out, a long one more so, the push does both, and the
    middle's pull closes the ground between the bodies."""
    slack = 1.135 - 0.3 * min(1.0, link)
    return Forces(distance * slack * repel ** 0.25, max(0.2, repel ** 0.5 * (1.6 - 0.6 * min(1.0, centre)
                                                                          - 0.25 * max(0.0, centre - 1.0))))


def body_key(dot: Dot, cluster: bool) -> str:
    if dot.team:
        return f"team:{dot.team}"
    if cluster and dot.project:
        return f"project:{dot.project.casefold()}"
    return f"lone:{dot.name}"


# --- a team's shape ------------------------------------------------------------------------------------------


def chain(names: Iterable[str], talks: Mapping[tuple[str, str], int]) -> list[str]:
    """The names in an order round the ring that puts those who talked most side by side, as far as a ring
    can; without talk, as they came."""
    names = list(names)
    rank = {name: i for i, name in enumerate(names)}
    pairs = sorted(((count, a, b) for (a, b), count in talks.items() if a in rank and b in rank and a != b and count > 0),
                   key=lambda item: (-item[0], *sorted((rank[item[1]], rank[item[2]]))))
    runs = {name: [name] for name in names}  # each name's run, shared by all in it
    for _, a, b in pairs:
        one, two = runs[a], runs[b]
        if one is two or a not in (one[0], one[-1]) or b not in (two[0], two[-1]):
            continue
        if one[-1] != a:
            one.reverse()
        if two[0] != b:
            two.reverse()
        one.extend(two)
        for name in two:
            runs[name] = one
    out: list[str] = []
    for name in names:
        if name not in out:
            out.extend(runs[name])
    return out


def turns(n: int) -> list[float]:
    """n slots round a ring, in radians (0 right, a quarter turn straight down), evenly, none straight over or
    under the middle: the team's name and the lead's words are there."""
    if n <= 0:
        return []
    first = 90 + (180 / n if n % 2 == 0 else 90 / n)
    return sorted((math.radians((first + 360 * i / n) % 360) for i in range(n)),
                  key=lambda turn: (turn - math.pi) % (2 * math.pi))


def ring_slots(n: int) -> list[tuple[int, float]]:
    """Each slot's ring (0 or 1) and its turn; the second ring's look out between the first's."""
    inner = n if n <= RING_WHOLE else RING_ONE
    out = [(0, turn) for turn in turns(inner)]
    outer = n - inner
    if outer > 0:
        half = math.pi / inner
        out += [(1, turns(inner)[0] + half + 2 * math.pi * i / max(outer, inner)) for i in range(outer)]
    return out


def boxes_meet(a: tuple[float, float], one: Dot, b: tuple[float, float], two: Dot, gap: float) -> bool:
    if abs(a[0] - b[0]) >= one.half + two.half + gap:
        return False
    return a[1] - one.above < b[1] + two.below + gap and b[1] - two.above < a[1] + one.below + gap


def ring_fit(placed: list[tuple[tuple[float, float], Dot]], dots: list[tuple[float, Dot]], start: float,
             gap: float) -> float:
    """The smallest ring from start out on which these dots' words clear each other's and those placed already."""
    reach = start
    while reach < start + 900:
        spots = [((reach * math.cos(turn), reach * math.sin(turn)), dot) for turn, dot in dots]
        if not any(boxes_meet(a, one, b, two, gap) for (a, one), (b, two) in combinations(spots, 2)) and not any(
                boxes_meet(a, one, b, two, gap) for a, one in spots for b, two in placed):
            return reach
        reach += RING_STEP
    return reach


def formation(dots: list[Dot], order: list[str], ring: float) -> dict[str, tuple[float, float]]:
    """Each dot's place from the middle of the circle round them all. order: everyone on the
    team but the lead, here or not; a slot whose member is not here stays open, and while half of them are here
    the ring is as wide as with all of them: one leaving moves nobody."""
    lead = next((d for d in dots if d.lead), None)
    here = {d.name: d for d in dots if d is not lead}
    slots = dict(zip(order, ring_slots(len(order)), strict=True))
    whole = 2 * len(here) >= len(order)
    out: dict[str, tuple[float, float]] = {}
    placed: list[tuple[tuple[float, float], Dot]] = []
    if lead is not None:
        out[lead.key] = (0.0, 0.0)
        placed.append(((0.0, 0.0), lead))
    reach = RING_FROM * (1.0 if lead is not None or len(order) > 2 else 0.8)
    for level in (0, 1):
        on = [(turn, here.get(name) or Dot("", name)) for name, (at, turn) in slots.items()
              if at == level and (whole or name in here)]
        if not on:
            continue
        built = ring_fit(placed, on, reach, WORD_GAP)
        tight = ring_fit(placed, on, reach * 0.75, WORD_TIGHT)
        reach = max(tight, built * ring)
        for turn, dot in on:
            at = (reach * math.cos(turn), reach * math.sin(turn))
            placed.append((at, dot))
            if dot.key:
                out[dot.key] = at
        reach += RING_FROM * 0.6
    cx, cy = middle_of(tuple((round(x, 3), round(y, 3)) for (x, y), _ in placed))
    return {k: (x - cx, y - cy) for k, (x, y) in out.items()}


@functools.lru_cache(maxsize=256)
def middle_of(spots: tuple[tuple[float, float], ...]) -> tuple[float, float]:
    """The middle of the smallest circle round these slots, each with a box of the usual size: the ring hugs them,
    and it does not shift when a member goes or its words change."""
    usual = Dot("", "")
    corners = [(x + side * usual.half, y + end) for x, y in spots for side in (-1, 1) for end in (-usual.above, usual.below)]
    cx, cy = sum(x for x, _ in corners) / len(corners), sum(y for _, y in corners) / len(corners)
    for step in range(1, 400):  # ever smaller steps towards the farthest corner
        x, y = max(corners, key=lambda at: (round(math.hypot(at[0] - cx, at[1] - cy), 6), at))
        cx, cy = cx + (x - cx) / (step + 1), cy + (y - cy) / (step + 1)
    return cx, cy


def island(dots: list[Dot], ring: float) -> dict[str, tuple[float, float]]:
    """A project's lone sessions in a small block, row by row, each row in the middle."""
    across = 1 if len(dots) == 1 else 2 if len(dots) <= 4 else math.ceil(math.sqrt(len(dots)))
    gap = WORD_TIGHT + (WORD_GAP - WORD_TIGHT) * ring
    rows = [dots[i:i + across] for i in range(0, len(dots), across)]
    wide = max(d.half for d in dots) * 2 + gap
    above, tall = max(d.above for d in dots), max(d.above + d.below for d in dots) + gap
    top = -(tall * len(rows) - gap) / 2 + above
    return {dot.key: ((j - (len(row) - 1) / 2) * wide, top + i * tall)
            for i, row in enumerate(rows) for j, dot in enumerate(row)}


def make_body(key: str, dots: list[Dot], order: list[str], ring: float) -> Body:
    """A body round nothing yet: its dots' places from its middle, and how far it reaches."""
    team = dots[0].team
    if team:
        offsets = formation(dots, order, ring)
    else:
        rank = {name: i for i, name in enumerate(order)}
        offsets = island(sorted(dots, key=lambda d: rank.get(d.name, len(rank))), ring)
    by_key = {d.key: d for d in dots}
    reach = 0.0
    for k, (x, y) in offsets.items():
        dot = by_key[k]
        reach = max(reach, math.hypot(abs(x) + dot.half, y + dot.below) + BODY_PAD,
                    math.hypot(abs(x) + dot.top_half, y - dot.above) + (HEAD if team else BODY_PAD))
    return Body(key, team, 0.0, 0.0, max(BODY_LEAST if team else 0.0, reach), offsets)


# --- the bodies among each other -------------------------------------------------------------------------------


def free_spot(body: Body, others: list[Body], shape: float, gap: float, clear: float, near: Mapping[str, float]) -> tuple[float, float]:
    """The best free spot for a body with no home yet: near the middle, across from the others, beside the teams
    its own talks to (near: their body's key, how much of its talk)."""
    mass = sum(o.r * o.r for o in others)
    cx, cy = (sum(o.x * o.r * o.r for o in others), sum(o.y * o.r * o.r for o in others)) if others else (0.0, 0.0)
    own = body.r * body.r
    pulls = [(o, near[o.key]) for o in others if near.get(o.key)]
    best, least = (0.0, 0.0), math.inf
    first = clear + body.r
    found_at: float | None = None
    for step in range(600):
        reach = first + step * SPOT_STEP
        if found_at is not None and reach > found_at + 180:
            break
        for k in range(SPOT_TURNS):
            turn = math.pi + 2 * math.pi * k / SPOT_TURNS
            x, y = reach * math.cos(turn) * shape, reach * math.sin(turn) / shape
            if math.hypot(x, y) < first or any(
                    math.hypot(o.x - x, o.y - y) < o.r + body.r + gap for o in others):
                continue
            if found_at is None:
                found_at = reach
            cost = reach + BALANCE * math.hypot((cx + x * own) / (mass + own) / shape, (cy + y * own) / (mass + own) * shape)
            cost += sum(NEAR * 2 * share * (math.hypot(o.x - x, o.y - y) - o.r - body.r) for o, share in pulls)
            if cost < least - 1e-6:
                best, least = (x, y), cost
    return best


def push_apart(bodies: list[Body], gap: float, clear: float) -> None:
    """The bodies moved the least that leaves none on another, nor on you. The same whatever order they come in."""
    bodies = sorted(bodies, key=lambda b: b.key)
    for step in range(APART_PASSES * 3):
        still = True
        for i, a in enumerate(bodies):
            if not a.fixed:
                away = math.hypot(a.x, a.y)
                need = clear + a.r
                if away < need - TOUCH:
                    still = False
                    ux, uy = (a.x / away, a.y / away) if away > 0.01 else (-1.0, 0.0)
                    a.x, a.y = ux * need, uy * need
            for b in bodies[i + 1:]:
                if a.fixed and b.fixed:
                    continue
                dx, dy = b.x - a.x, b.y - a.y
                away, need = math.hypot(dx, dy), a.r + b.r + gap
                if away >= need - TOUCH:
                    continue
                still = False
                ux, uy = (dx / away, dy / away) if away > 0.01 else (1.0, 0.0)
                short = need - away + 0.02
                share = 1.0 if a.fixed else 0.0 if b.fixed else 0.5
                a.x, a.y = a.x - ux * short * (1 - share), a.y - uy * short * (1 - share)
                b.x, b.y = b.x + ux * short * share, b.y + uy * short * share
        if still:
            return
        if step >= APART_PASSES and step % 10 == 0:  # wedged between others: all of it a little wider
            for body in bodies:
                if not body.fixed:
                    body.x, body.y = body.x * 1.04, body.y * 1.04


def plan(dots: list[Dot], homes: dict[str, Home], *, rosters: Mapping[str, tuple[str, list[str]]] | None = None,
         talks: Mapping[tuple[str, str], int] | None = None, set_by: Forces | None = None, shape: float = 1.0,
         cluster: bool = True, held: str = "", keep: bool = True) -> dict[str, Body]:
    """Every body and where it stands. homes is what is remembered: a body without one gets it here, and a slot
    for each new member, and one that had to make way lives where it went. keep: not that last (a drag passing by,
    a slider on its way: those moved over come back). rosters: team -> (when it was made, everyone on it, here or
    not). talks: how much each two dots (by key) said to each other. held: the body being dragged, which the
    others make way for."""
    rosters, talks, set_by = rosters or {}, talks or {}, set_by or Forces()
    groups: dict[str, list[Dot]] = {}
    for dot in sorted(dots, key=lambda d: d.key):
        groups.setdefault(body_key(dot, cluster), []).append(dot)
    spread, gap, clear = set_by.spread, GAP * set_by.gap, YOU_CLEAR * min(1.6, max(0.8, set_by.gap))
    bodies: dict[str, Body] = {}
    fresh: list[str] = []
    said = {(a, b): n for (a, b), n in talks.items()}
    for key, group in groups.items():
        team = group[0].team
        made, roster = rosters.get(team, ("", [])) if team else ("", [])
        home = homes.get(key)
        if home is not None and team and made and home.made and home.made != made:
            home = None  # another team of the same name
        names = {d.key: d.name for d in group}
        lead = next((d.name for d in group if d.lead), None)
        order = [n for n in home.order if n != lead] if home is not None else []
        wanted = [*roster, *(d.name for d in group if d.name not in roster)]
        wanted = [n for n in wanted if n != lead]
        if home is None and team:
            order = chain(wanted, {(names[a], names[b]): n for (a, b), n in said.items() if a in names and b in names})
        elif team:
            if roster:  # one taken off the team gives up its slot
                order = [n for n in order if n in wanted]
            order += [n for n in wanted if n not in order]
        else:
            order = [n for n in order if n in wanted] + [n for n in wanted if n not in order]
        body = bodies[key] = make_body(key, group, order, set_by.ring)
        pins = {d.key: d.pinned for d in group if d.pinned is not None}
        anchor = next((d.key for d in group if d.lead and d.key in pins), None) or (
            next(iter(pins)) if pins and (not team or len(pins) == len(group)) else None)
        if anchor is not None:  # pinned by hand: the body stands where that dot does
            (px, py), (ox, oy) = pins[anchor], body.offsets[anchor]
            body.x, body.y, body.fixed = px - ox, py - oy, True
            if home is None:
                home = Home(body.x / spread, body.y / spread)
        elif home is not None:
            body.x, body.y = home.x * spread, home.y * spread
        else:
            home = Home(0.0, 0.0)
            fresh.append(key)
        home.order = order
        home.made = made or home.made
        homes[key] = home
    if held in bodies:
        bodies[held].fixed = True
    standing = [b for k, b in bodies.items() if k not in fresh]
    push_apart(standing, gap, clear)
    # the teams first, the larger nearer the middle; then the open lone sessions, the closed ones outside them
    fresh.sort(key=lambda k: (not bodies[k].team, not any(d.live for d in groups[k]), -round(bodies[k].r), k))
    whose = {d.key: k for k, group in groups.items() for d in group}
    for key in fresh:
        body = bodies[key]
        near: dict[str, float] = {}
        for (a, b), count in said.items():
            one, two = whose.get(a), whose.get(b)
            if one is None or two is None or one == two or key not in (one, two):
                continue
            other = two if one == key else one
            near[other] = near.get(other, 0.0) + count
        whole = sum(near.values())
        body.x, body.y = free_spot(body, standing, shape, gap, clear, {k: n / whole for k, n in near.items()} if whole else {})
        homes[key].x, homes[key].y = body.x / spread, body.y / spread
        standing.append(body)
    if keep:
        for key, body in bodies.items():
            homes[key].x, homes[key].y = body.x / spread, body.y / spread
    return bodies
