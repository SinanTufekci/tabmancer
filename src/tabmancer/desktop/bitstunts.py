"""The flights Bit makes with bitflight: thrown, and its tricks on the jetpack, laid out in the room there is. Nothing here
knows of the window: a Sky is the room for the middle of Bit's box, in pixels, and the floors in it. A flight that has no
room is not made, and one that is ends standing on a floor."""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from .bitflight import MOST, PUSH, G, Now, Plan, Spot, against, heading, upright

HARD = 1800.0  # pixels a second: thrown harder, it takes up the speed and goes once round before it lands
OWN_PACE = 0.7  # how fast it does a trick by itself, of what it does when asked to
HALF = (33.0, 24.0)  # from the middle of Bit's box to its sides
AIR = 45.0  # it stops so far from a wall...
OVER_FLOOR = 12.0  # ...and so far over a floor it does not land on yet
TOSS = (216.0, -252.0)  # let go upwards, so fast at the least and no more to the side: it catches itself up there
LONGEST = 0.9  # seconds it is off by itself after a throw
MOST_S = 3.0  # and a throw is over after so many, all of it
LEAST = 0.5  # a trick smaller than this, of its full size, is not worth it
ON_FACES = 0.45  # seconds a trick may be over what is not to be covered
TRICKS = ("figure8", "barrel", "loop", "cork", "dive", "cut")
SHOWS = (("dive", "loop", "cork"), ("loop", "cork"), ("dive", "cut"), ("cork", "dive"), ("barrel", "loop"))
Box = tuple[float, float, float, float]  # left, top, right, bottom


@dataclass(frozen=True)
class Floor:
    name: str
    y: float  # Bit's middle, standing there
    left: float
    right: float
    slim: bool = False

    def holds(self, x: float) -> float:
        return max(self.left, min(self.right, x))


@dataclass(frozen=True)
class Sky:
    wide: float
    high: float
    floors: tuple[Floor, ...]

    def under(self, at: Spot) -> Floor:
        """The floor it comes down on from there: the nearest under it, else the nearest at all."""
        below = [one for one in self.floors if one.left - HALF[0] <= at[0] <= one.right + HALF[0] and one.y >= at[1] - 1]
        if below:
            return min(below, key=lambda one: one.y)
        return min(self.floors, key=lambda one: math.dist((one.holds(at[0]), one.y), at))

    def room(self, start: Spot, air: float = AIR) -> Box:
        """Where a flight may take it: off the walls, unless it begins nearer to one."""
        x, y = start
        return (min(x, HALF[0] + air, self.wide / 2), min(y, HALF[1] + air / 2), max(x, self.wide - HALF[0] - air, self.wide / 2),
                max(y, self.high - HALF[1]))

    def through(self, a: Spot, b: Spot) -> bool:
        """Whether that takes it down onto a floor, or past it."""
        return b[1] > a[1] and any(a[1] + OVER_FLOOR <= one.y < b[1] + OVER_FLOOR and one.left - HALF[0] <= b[0] <= one.right + HALF[0]
                                   for one in self.floors)


def clear(sky: Sky, box: Box, spots: Iterable[Spot]) -> bool:
    was: Spot | None = None
    for at in spots:
        if not (box[0] - 0.5 <= at[0] <= box[2] + 0.5 and box[1] - 0.5 <= at[1] <= box[3] + 0.5) or was is not None and sky.through(was, at):
            return False
        was = at
    return True


def spots_of(plan: Plan, first: int = 0, each: float = 1 / 90) -> list[Spot]:
    return [piece.where(piece.long * n / many) for piece in plan.pieces[first:] for many in (max(3, math.ceil(piece.long / each)),)
            for n in range(many + 1)]


# --- thrown ---------------------------------------------------------------------------------------------------------

def capped(speed: Spot, most: float = MOST) -> Spot:
    quick = math.hypot(*speed)
    return speed if quick <= most else (speed[0] * most / quick, speed[1] * most / quick)


def landing(plan: Plan, sky: Sky, on: float = 0.0) -> str:
    """Down onto the floor under where it is, so far along; which one."""
    floor = sky.under(plan.at)
    to = (floor.holds(plan.at[0] + on), floor.y)
    plan.to(to, (0.0, 0.0), max(0.55, min(1.25, 0.5 + math.dist(plan.at, to) / 750)), "down", upright)
    return floor.name


def tossed(speed: Spot) -> bool:
    return speed[1] <= TOSS[1] and abs(speed[0]) <= TOSS[0]


def throw(at: Spot, speed: Spot, sky: Sky) -> tuple[Plan, str | None]:
    """Let go at that speed: startled, then it takes it for a flight, turns its feet to where it goes and brakes in time.
    The floor it lands on; None: tossed up, it is to stay in the air where the flight ends."""
    speed = capped(speed)
    quick, up = math.hypot(*speed), tossed(speed)
    if quick >= HARD and not up and (made := round_once(at, speed, sky)) is not None:
        return made, landing(made, sky, -math.copysign(95.0, speed[0]))
    stop, box = (0.0, 0.0) if up else (0.0, -60.0), sky.room(at)
    longest = min(-speed[1] / G, 1.4) if up else min(LONGEST, 0.35 + quick / MOST * 0.6)
    free, was = -1.0, at
    for n in range(round(longest * 60) + 1):  # as long as it can still stop in time
        t = n / 60
        now = (at[0] + speed[0] * t, at[1] + speed[1] * t + G * t * t / 2)
        if not clear(sky, box, (was, now)):
            break
        if clear(sky, box, spots_of(Plan(now, (speed[0], speed[1] + G * t)).change(stop, "brake", 0.3), each=1 / 40)):
            free = t
        was = now
    plan = Plan(at, speed)
    if free < 0:  # let go right by a wall or a floor: harder on its jetpack, and no faster than that can hold
        for share in (1.0, 0.85, 0.7, 0.55, 0.4, 0.28, 0.16, 0.08, 0.0):
            plan = Plan(at, (speed[0] * share, speed[1] * share)).change((0.0, 0.0), "brake", 0.12, push=2 * PUSH)
            if clear(sky, box, spots_of(plan)):
                break
    else:
        begin = (speed[0], speed[1] + G * free)
        push = [(to - now) / max(1.0, math.dist(stop, begin)) * PUSH for now, to in zip(begin, stop, strict=True)]
        feet = max(-150.0, min(150.0, math.degrees(math.atan2(push[0], G - push[1]))))
        side = 10.0 * math.copysign(min(1.0, abs(speed[0]) / 300), speed[0])
        startled = min(0.16, free * 0.4)
        turn = min(0.30, (free - startled) * 0.75)
        if startled > 0.01:
            plan.free(startled, "startled", lambda now: side)
        if free - startled - turn > 0.01:
            plan.free(free - startled - turn, "glide", heading if quick > 500 else lambda now: side)
        if turn > 0.01:
            plan.free(turn, "turn", lambda now: feet)
        plan.change(stop, "brake", 0.3)
    if quick >= HARD and not up:
        longer = Plan(plan.at, plan.speed, list(plan.pieces))
        if round_back(longer, speed, sky):
            onto = landing(longer, sky)
            if sum(piece.long for piece in longer.pieces) <= MOST_S:
                return longer, onto
    return plan, None if up else landing(plan, sky, -math.copysign(min(95.0, quick * 0.08), speed[0]))


def round_once(at: Spot, speed: Spot, sky: Sky) -> Plan | None:
    """Thrown hard: the harder, the more it puts to it and the wider it goes round. None: no room for that."""
    box, quick = sky.room(at, 20.0), math.hypot(*speed)
    open_ = Sky(sky.wide, sky.high, ())  # it goes round in front of the panels, as in its tricks: their floors are not in its way
    much = (quick - HARD) / (MOST - HARD)
    ahead, way = (speed[0] / quick, speed[1] / quick), 1 if speed[0] >= 0 else -1
    for size, boost in ((1.0, True), (0.85, False), (0.7, False), (0.6, False)):  # the less room, the sooner and the smaller
        plan = Plan(at, speed).free(0.07 if boost else 0.03, "startled", lambda now: 10.0 * way)
        if boost and much > 0.1:
            faster = quick + 320 * much
            plan.change((ahead[0] * faster, ahead[1] * faster - 200 * much), "boost", 0.12, heading, push=11000.0)
            plan.pieces[-1].burn = 2.0
        slower = (900 + 350 * much) * math.sqrt(size)
        plan.change((ahead[0] * slower, ahead[1] * slower), "slow", 0.18 if boost else 0.1, heading, push=11000.0 if boost else 17000.0)
        plan.loop((120 + 45 * much) * size, way)
        plan.change((0.0, -60.0), "brake", 0.3 if boost else 0.18)
        if clear(open_, box, spots_of(plan)):
            return plan
    return None


def round_back(plan: Plan, speed: Spot, sky: Sky) -> bool:
    """Thrown hard with the wall too near for that: it has braked before it, and goes round on its way back. Whether there is
    room."""
    kept, at, now = list(plan.pieces), plan.at, plan.speed
    much, way = (math.hypot(*speed) - HARD) / (MOST - HARD), -1 if speed[0] >= 0 else 1
    for size in (1.0, 0.8, 0.6):
        quick = (750 + 250 * much) * math.sqrt(size)
        plan.change((way * quick, -60.0), "boost", 0.2, heading)
        plan.loop((95 + 35 * much) * size, way)
        plan.change((0.0, -60.0), "brake", 0.2)
        if clear(Sky(sky.wide, sky.high, ()), sky.room(at, 20.0), spots_of(plan, len(kept))):
            return True
        plan.pieces, plan.at, plan.speed = list(kept), at, now
    return False


def settle(at: Spot, speed: Spot, sky: Sky) -> tuple[Plan, str]:
    """The flight is off (the room changed, or something wants it): it brakes where it is and lands."""
    x0, y0, x1, y1 = HALF[0], HALF[1], max(HALF[0], sky.wide - HALF[0]), max(HALF[1], sky.high - HALF[1])
    at = max(x0, min(x1, at[0])), max(y0, min(y1, at[1]))
    speed = capped(speed)
    for share in (1.0, 0.7, 0.45, 0.25, 0.1, 0.0):
        plan = Plan(at, (speed[0] * share, speed[1] * share)).change((0.0, 0.0), "brake", 0.2, push=PUSH if share == 1 else 2 * PUSH)
        if clear(sky, (x0, y0, x1, y1), spots_of(plan)):
            break
    return plan, landing(plan, sky)


# --- its tricks -----------------------------------------------------------------------------------------------------

def lean(most: float) -> Callable[[Now], float]:
    return lambda now: max(-most, min(most, against(now)))


def faster_low(top: float, y: float, k: float, pull: float = 900.0) -> Callable[[Spot], float]:
    """Slow at the top of what it does, quicker the lower it is."""
    return lambda at: math.sqrt(top * top + 2 * pull * max(0.0, at[1] - y) / k) * math.sqrt(k)


def climb(plan: Plan, to: Spot, speed: Spot, most: float = 60.0) -> Plan:
    far = math.dist(plan.at, to)
    return plan.to(to, speed, max(0.7, min(1.7, 0.45 + far / 850)), "climb", lean(most))


def begin(plan: Plan, curve: Callable[[float], Spot], pace: Callable[[Spot], float]) -> Plan:
    a, b = curve(0.0), curve(2e-3)
    quick = pace(a) / math.dist(a, b)
    return climb(plan, a, ((b[0] - a[0]) * quick, (b[1] - a[1]) * quick))


def figure8(plan: Plan, box: Box, x: float, k: float, d: int, rng: random.Random) -> None:
    a, b = 250 * k, 120 * k
    y = between(rng, box[1] + b, box[3] - b - 130 * k, 0.4)
    pace = faster_low(330.0, y - b, k)

    def curve(u: float) -> Spot:
        return x + d * a * math.sin(math.tau * u), y - b * math.sin(2 * math.tau * u)
    begin(plan, curve, pace).follow(curve, pace, "eight", lean(62), 0.8)


def barrel(plan: Plan, box: Box, x: float, k: float, d: int, rng: random.Random) -> None:
    """Out high and back low, a turn on its own axis each way."""
    a, b = 260 * k, 115 * k
    y = between(rng, box[1] + b, box[3] - b - 130 * k, 0.4)
    pace = faster_low(430.0, y - b, k, 700.0)

    def curve(u: float) -> Spot:
        return x - d * a * math.cos(math.tau * u), y - b * math.sin(math.tau * u)
    begin(plan, curve, pace).follow(curve, pace, "barrel", lean(55), 0.8)


def loop(plan: Plan, box: Box, x: float, k: float, d: int, rng: random.Random) -> None:
    r = 185 * k
    low = between(rng, box[1] + 2 * r, box[3] - 120 * k, 0.6)
    climb(plan, (x, low), (d * 950 * math.sqrt(k), -60.0), 70.0).loop(r, d, 0.5)
    plan.change((d * 120.0, -120.0), "brake", 0.35)


def cork(plan: Plan, box: Box, x: float, k: float, d: int, rng: random.Random) -> None:
    """All the way across, turning on its own axis as a screw does; from the end nearer to it."""
    d = 1 if plan.at[0] < (box[0] + box[2]) / 2 else -1
    first, last = (box[0], box[2]) if d > 0 else (box[2], box[0])
    y, quick = between(rng, box[1] + 40, box[3] - 200 * k, 0.35), 700 * math.sqrt(k)
    climb(plan, (first, y + 10), (0.0, 0.0))
    plan.to((first + d * quick * 0.157, y), (d * quick, 0.0), 0.35, "boost", heading)
    here, long = plan.at[0], abs(last - plan.at[0]) - quick * 0.19
    bob = 30 * k * min(1.0, long / 900) ** 2

    def curve(u: float) -> Spot:
        return here + d * long * u, y - bob * math.sin(2 * math.tau * u) * math.sin(math.pi * u)
    plan.follow(curve, lambda at: quick + 250 * math.sqrt(k) * math.sin(math.pi * min(1.0, abs(at[0] - here) / long)), "cork", lambda now: 90.0 * d, 1.5)
    plan.pieces[-1].turns = d * max(1, round(long / 250))
    plan.change((0.0, -40.0), "brake", 0.35)


def dive(plan: Plan, box: Box, x: float, k: float, d: int, rng: random.Random) -> None:
    """Up, a look down, and head first almost to the floor, where its jetpack catches it."""
    top = box[1] + 15
    down = min(728.0, box[3] - 44 - top)
    size = down / 728
    x -= d * 330 * size
    root = math.sqrt(size)

    def curve(u: float) -> Spot:
        return x + d * (40 + 620 * u ** 1.7) * size, top + down * math.sin(min(1.0, u / 0.8) * math.pi / 2) ** 1.5

    def pace(at: Spot) -> float:
        return min(1350.0 * root, math.sqrt(160 ** 2 + 2 * 1500 * max(0.0, at[1] - top)))
    climb(plan, (x, top + 5), (d * 60.0, 0.0), 50.0)
    a, b = curve(0.0), curve(2e-3)
    quick = pace(a) / math.dist(a, b)
    plan.to(a, ((b[0] - a[0]) * quick, (b[1] - a[1]) * quick), 0.35, "peek", lambda now: d * 100.0)
    plan.follow(curve, pace, "dive", heading)
    plan.to((plan.at[0] + d * 260 * size, plan.at[1] - 230 * size), (d * 80.0, -160.0), 0.55 * root, "pull", lean(60))


def cut(plan: Plan, box: Box, x: float, k: float, d: int, rng: random.Random) -> None:
    """Its jetpack off on the way up: over the top by itself, once round, and it lights it again."""
    root = math.sqrt(k)
    climb(plan, (x, max(box[1] + 262 * k, box[3] - 560 * k)), (d * 70.0, -520.0 * root), 20.0)

    def round_(now: Now) -> float:
        return d * 360 * now.done * now.done * (3 - 2 * now.done)
    plan.free(1.5 * root, "cut", round_)
    plan.change((d * 50.0, -40.0), "relight", 0.35, upright)


# What each trick takes at its full size, across and down.
MADE: dict[str, tuple[Callable[[Plan, Box, float, float, int, random.Random], None], float, float]] = {
    "figure8": (figure8, 520.0, 380.0), "barrel": (barrel, 540.0, 370.0), "loop": (loop, 420.0, 500.0),
    "cork": (cork, 700.0, 300.0), "dive": (dive, 960.0, 780.0), "cut": (cut, 240.0, 570.0)}


def between(rng: random.Random, low: float, high: float, most_at: float) -> float:
    return low if high <= low else rng.triangular(low, high, low + (high - low) * most_at)


def seconds_over(spots: Sequence[Spot], each: float, taken: Sequence[Box]) -> float:
    """How long it is over any of these (faces, a bubble)."""
    return each * sum(any(x0 - HALF[0] < x < x1 + HALF[0] and y0 - HALF[1] < y < y1 + HALF[1] for x0, y0, x1, y1 in taken) for x, y in spots)


def trick(names: Sequence[str], at: Spot, sky: Sky, rng: random.Random, taken: Sequence[Box] = (),
          rather_not: Sequence[Box] = (), *, from_floor: bool = True,
          pace: float = 1.0, tries: int = 10, asked: bool = False) -> tuple[Plan, str] | None:
    """These tricks one after another from there, and down on a floor with room for it; which. rather_not: panels, whose words
    it is not in front of where there is a way beside them. None: no room for them, or no way that is not over a face (taken)
    for long; asked for by you, it takes the best way there is."""
    box, roomy = sky.room(at), tuple(one for one in sky.floors if not one.slim)
    wide, high = box[2] - box[0], box[3] - box[1]
    k = min(1.0, *(min(wide / MADE[name][1], high / MADE[name][2]) for name in names))
    if k < LEAST or not roomy:
        return None
    best: tuple[float, Plan, str] | None = None
    for n in range(tries):
        plan, d = Plan(at, (0.0, 0.0)), rng.choice((-1, 1))
        size, aside = k * (1 - 0.08 * (n % 5)), 260 + 60 * n  # each time a little further off
        if size < LEAST * 0.9:
            break
        if from_floor:
            plan.to(at, (0.0, 0.0), 0.3, "crouch", upright)
        for name in names:
            make, across, _down = MADE[name]
            half = min(wide, across * size) / 2
            near = max(box[0] + half, min(box[2] - half, plan.at[0] + rng.uniform(-aside, aside)))
            make(plan, box, near, size, d, rng)
            d = 1 if plan.at[0] < (box[0] + box[2]) / 2 else -1
        drift = max(-190.0, min(190.0, plan.speed[0] * 0.24))
        floor = Sky(sky.wide, sky.high, roomy).under((plan.at[0] + drift, plan.at[1]))
        to = floor.holds(plan.at[0] + drift), floor.y
        plan.to(to, (0.0, 0.0), max(0.9, min(1.6, 0.65 + math.dist(plan.at, to) / 650)), "down", upright)
        spots = spots_of(plan, each=1 / 30)
        if not all(HALF[0] <= x <= sky.wide - HALF[0] and HALF[1] <= y <= sky.high - HALF[1] + 1 for x, y in spots):
            continue
        over = seconds_over(spots, 1 / 30 / pace, taken) if taken else 0.0
        if over > ON_FACES * len(names) and not asked:
            continue
        over = 4 * over + (seconds_over(spots, 1 / 30 / pace, rather_not) if rather_not else 0.0)
        if best is None or over < best[0]:
            best = over, plan, floor.name
        if over < 0.4:
            break
    return None if best is None else best[1:]


__all__ = ["HARD", "OWN_PACE", "SHOWS", "TRICKS", "Floor", "Sky", "settle", "throw", "tossed", "trick"]
