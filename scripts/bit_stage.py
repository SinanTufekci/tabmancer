"""Bit on a stage of its own: what the banners' pictures (banner_svg.py, and a profile's header) make their films with. A
Performer goes through a script, frame by frame: flown along a way, standing and hopping on floors by its life in the
window (desktop/bitpet.py's Life, with bitbody's weight), or by hand, a pose a moment; bit() makes the drawing of it
(bit_vectors.py), with the line its flames leave behind it."""

from __future__ import annotations

import math
import os
import random
from collections.abc import Callable
from dataclasses import dataclass, replace
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import bit_vectors
from bit_vectors import Clock, Seen, moved, num, row

from tabmancer import bitart
from tabmancer.desktop import bitair, bitfine, bitpet
from tabmancer.desktop.bitacts import eyes, hang
from tabmancer.desktop.bitbody import Body

ACCENT = (217, 119, 87)
FPS = 30
K = 4.0  # how many times as large as in the window Bit is at size 1
MIDDLE = 82.0  # from its feet's middle up to its own, at size 1


@dataclass
class Step:
    seen: Seen
    x: float = 34.0  # its middle, in the banner
    y: float = 40.0
    size: float = 0.16
    clear: float = 0.0


Spot = tuple[float, float, float, float]  # when (seconds), x, y, size


def way(spots: list[Spot], t: float) -> tuple[float, float, float]:
    """Where it is on a way through these spots: a smooth one, each reached at its time."""
    i = max(0, min(len(spots) - 2, sum(t >= s[0] for s in spots) - 1))

    def slope(n: int, axis: int) -> float:
        a, b = spots[max(0, n - 1)], spots[min(len(spots) - 1, n + 1)]
        return (b[axis] - a[axis]) / (b[0] - a[0]) if n not in (0, len(spots) - 1) else 0.0

    (t0, *a), (t1, *b) = spots[i], spots[i + 1]
    long = t1 - t0
    u = max(0.0, min(1.0, (t - t0) / long))
    out = []
    for axis in range(3):
        m0, m1 = slope(i, axis + 1) * long, slope(i + 1, axis + 1) * long
        out.append((2 * u ** 3 - 3 * u ** 2 + 1) * a[axis] + (u ** 3 - 2 * u ** 2 + u) * m0
                   + (3 * u ** 2 - 2 * u ** 3) * b[axis] + (u ** 3 - u ** 2) * m1)
    return out[0], out[1], max(0.08, out[2])


def in_air(spots: list[Spot], t: float, before: float) -> tuple[bitfine.Fine, list, float]:
    """How it holds itself on a way at a moment, and how hard its rockets push."""
    (x0, _, s0), (x1, _, s1) = way(spots, t - 0.05), way(spots, t + 0.05)
    lean = bitair.within((x1 - x0) / 0.1 / (0.5 * (s0 + s1)) * 0.055, 21)
    b = SimpleNamespace(waiting=False, direction=1 if lean >= 0 else -1, beat=round(before * FPS), hover_spin=0)
    pose = replace(bitair.cruise(b, lean, t), lids=eyes("happy"))
    return pose, b, 1.12


def follow(body: Body, pose: bitfine.Fine, quick: float = 1.15) -> tuple[bitfine.Fine, list]:
    """The pose a frame on, each part after its own fashion (bitbody)."""
    pose = bitart.themed(pose, ACCENT)
    if body.now:
        body.step(pose, quick=quick, hard=("lift",))
    else:
        body.snap(pose)
    return bitfine.fine(body.show(pose)), []


@dataclass(frozen=True)
class Floor:
    """Something it stands on: from where to where its middle goes, how high, and how large Bit is there."""

    left: float
    right: float
    y: float
    size: float


Cue = tuple[float, Callable[["Performer"], None]]  # a second of the film, and what begins then
Moment = tuple[bitfine.Fine, list, float, float, float, float | None]  # pose, marks, x, its feet's y, size, jet


class Performer:
    """Bit going through a script; steps: a Step a frame."""

    def __init__(self, floors: dict[str, Floor], x: float = 0.0, seed: int = 3) -> None:
        self.steps: list[Step] = []
        self.floors, self.rng, self.from_x = floors, random.Random(seed), x
        self.body = Body()
        self.life: bitpet.Life | None = None
        self.rise = 0.0  # pixels a hop goes over the straight way (0: as in the window)
        self.unit = 1.0  # pixels of the picture to one of its life's, where it stands now

    @property
    def at(self) -> int:
        return len(self.steps)

    @property
    def now(self) -> float:
        """Seconds so far."""
        return self.at / FPS

    @property
    def x(self) -> float:
        return self.steps[-1].x if self.steps else self.from_x

    def put(self, step: Step) -> None:
        self.steps.append(step)

    def wait(self, seconds: float) -> None:
        """Not there, for so long."""
        for _ in range(round(seconds * FPS)):
            self.put(Step(Seen(bitfine.Fine(), shown=False)))

    # --- in the air

    def fly(self, spots: list[Spot], *, lands: bool = False, stars: tuple[tuple[float, float], ...] = (),
            glitter: tuple[float, float] = (0.0, 0.0), fades: tuple[float, float] = (0.0, 0.0), off: bool = False) -> None:
        """Along a way (its feet go through the spots) to its end. lands: braking at the last; off: it has just left a
        floor; stars: when its eyes are stars; fades: seconds it takes to be seen, and to be gone."""
        way_ = [(t, x, y - MIDDLE * size, size) for t, x, y, size in spots]
        first, last = spots[0][0], spots[-1][0]
        while self.at < round(last * FPS):
            t = self.at / FPS
            x, y, size = way(way_, t)
            pose, b, push = in_air(way_, t, t)
            left, marks = last - t, []
            if lands and left < 0.5:
                b.direction = 1 if way(way_, last)[0] >= way(way_, last - 0.5)[0] else -1
                pose, push = bitair.brake(b, 1 - left / 0.5), 0.98
            elif off and t < first + 0.5:
                pose = replace(pose, lids=eyes("focused"), look=(pose.look[0], -2.6), left=hang(16), right=hang(16))
            elif any(a <= t < b_ for a, b_ in stars):
                pose = replace(pose, eyes="star", lids=None)
            if glitter[0] <= t < glitter[1]:
                marks = bitair.glitter(b, t)
            seen, _ = follow(self.body, pose)
            clear = min(1.0, (t - first) / fades[0] if fades[0] else 1.0, left / fades[1] if fades[1] else 1.0)
            self.put(Step(Seen(seen, marks, push, False), x, y, size, max(0.0, clear)))
        self.life = None

    def crouch(self, seconds: float, way_: int = 1) -> None:
        """Down into its knees before it takes off."""
        x, floor = self.x, self.floor
        b, count = SimpleNamespace(waiting=False, direction=way_, beat=0), round(seconds * FPS)
        for i in range(count):
            k = i / count
            made = bitair.crouch(b, k)
            seen, _ = follow(self.body, made.pose)
            self.put(Step(Seen(seen, made.effects, 0.75 + 0.3 * k if k > 0.25 else 0.0), x, floor.y - MIDDLE * floor.size, floor.size, 1.0))

    # --- on its floors

    @property
    def floor(self) -> Floor:
        return self.floors[self.on]

    def stand(self, on: str, x: float, impact: float = 1.0) -> None:
        """Down on a floor."""
        floor = self.floors[on]
        self.unit, self.on = bitpet.OCTANT * K * floor.size, on
        life = self.life = bitpet.Life(self.rng)
        life.set_ledges(bitpet.Ledge(name, f.y / self.unit, f.left / self.unit, f.right / self.unit)
                        for name, f in self.floors.items() if f.size == floor.size)
        life.x, life.y, life.on = x / self.unit, floor.y / self.unit, on
        life.rest()
        life.body, life.land_bounce, life.land_impact = self.body, bitpet.LAND_FRAMES, impact

    def play(self, until: float, cues: list[Cue]) -> None:
        """Its own life on the floors, till then; what a cue says at its second."""
        life, cues = self.life, sorted(cues, key=lambda cue: cue[0])
        while self.at < round(until * FPS):
            while cues and cues[0][0] <= self.at / FPS + 1e-6:
                cues.pop(0)[1](self)
            life.advance(10_000.0, 10_000.0)
            life.fx_events = []
            self.on = life.on or self.on
            if self.rise and life.action == "hop" and life.hop:
                (_, y0), (_, y1), _ = life.hop
                u = min(1.0, life.beat / max(1, life.hop_for))
                life.y = y0 + (y1 - y0) * u - 4 * (self.rise / self.unit + max(0.0, y0 - y1) * 0.3) * u * (1 - u)
            frame, size = life.picture(ACCENT), self.floor.size
            self.put(Step(Seen(bitfine.fine(frame.pose), frame.effects, shadow=life.on is not None), life.seen() * self.unit,
                          life.y * self.unit - MIDDLE * size, size, 1.0))

    def run(self, x: float, pace: str = "hurry") -> None:
        """Along its floor to x, till it is there."""
        self.life.run_to((x / self.unit, self.life.y), bitpet.REST, pace)
        while self.life.goal is not None:
            self.play((self.at + 1) / FPS, [])

    def by_hand(self, seconds: float, moment: Callable[[float], Moment], quick: float = 1.6) -> None:
        """A pose a moment, for so long; moment is asked with 0 to 1."""
        count = round(seconds * FPS)
        for i in range(count):
            pose, marks, x, y, size, jet = moment(i / count)
            seen, _ = follow(self.body, pose, quick)
            self.put(Step(Seen(seen, marks, jet, False), x, y - MIDDLE * size, size, 1.0))


def act(name: str, seconds: float, *, eyes_: str = "", jumps: int = 0, facing: int = 0) -> Callable[[Performer], None]:
    """One of its moves, for so long."""
    def begin(p: Performer) -> None:
        if facing:
            p.life.face(facing)
            p.life.heading = (float(facing), 0.0)
        p.life.start(name, round(seconds * FPS))
        if eyes_:
            p.life.look(eyes_, round(seconds * FPS))
        p.life.jumps_left = jumps
    return begin


def hop(on: str, x: float, seconds: float) -> Callable[[Performer], None]:
    """A jump onto a floor."""
    def begin(p: Performer) -> None:
        p.life.hop_to((x / p.unit, p.floors[on].y / p.unit), on, jetpack=False)
        p.life.hop_for = p.life.left = max(4, round(seconds * FPS))
    return begin


def trail(steps: list[Step], clock: Clock) -> str:
    """The line its two flames leave in the air: pale, and darker and thinner behind it."""
    ends: list[list[tuple[float, float]] | None] = []
    for step in steps:
        if step.seen.jet is None or step.seen.jet < 0.9 or not step.seen.shown or step.clear < 0.3:
            ends.append(None)
            continue
        lean, big = math.radians(step.seen.pose.lean), step.size * K
        long = 7.5
        ends.append([(step.x + (at.x() - bitfine.BOX[0] / 2 - math.sin(lean) * long) * big,
                      step.y + MIDDLE * step.size + (at.y() - bitfine.BOX[1] + 1 + math.cos(lean) * long) * big)
                     for at in bitfine.nozzles(step.seen.pose)])
    out, every = [], 3
    for i in range(0, len(steps) - every, every):
        spots = ends[i:i + every + 1]
        if any(spot is None for spot in spots) or math.dist(spots[0][0], spots[-1][0]) < 2.0 or steps[i].size > 0.93:
            continue
        line = "".join("M" + "L".join(row(spot[side], 1) for spot in spots) for side in (0, 1))
        a, wide = (i + 1) / clock.frames, steps[i].size * 7.0
        lasts = 2.6 / clock.seconds
        when = ";".join(num(v, 4) for v in (0, a, a + 0.0004, a + lasts * 0.35, a + lasts, 1) if v <= 1)
        n = when.count(";") + 1
        shown = ";".join(["0", "0", ".9", ".5", "0", "0"][:n])
        tones = ";".join(["#e8fff6", "#e8fff6", "#96facd", "#5ae2ac", "#1e9678", "#1e9678"][:n])
        thin = ";".join(num(v, 1) for v in (wide, wide, wide, wide * 0.7, wide * 0.25, wide * 0.25)[:n])
        out.append(f'<path d="{line}" opacity="0"><animate attributeName="opacity" values="{shown}" keyTimes="{when}" {clock.tail()}/>'
                   f'<animate attributeName="stroke" values="{tones}" keyTimes="{when}" {clock.tail()}/>'
                   f'<animate attributeName="stroke-width" values="{thin}" keyTimes="{when}" {clock.tail()}/></path>')
    return f'<g fill="none" stroke-linejoin="round">{"".join(out)}</g>'


def bit(steps: list[Step], still: float, near: float = 0.0) -> tuple[str, str, str]:
    """(gradients, Bit moving, Bit as it stands at a second). near: the size it is drawn exactly for; seen smaller, with
    fewer keys."""
    clock = Clock(len(steps), FPS)
    defs, inner = bit_vectors.film([s.seen for s in steps], FPS, slack=[
        min(3.0, max(1.0, near / s.size)) if s.seen.shown else 9.0 for s in steps] if near else ())

    def placed(inner: str, some: list[Step], clock: Clock) -> str:
        made = f'<g transform="translate(0 {num(MIDDLE)})scale({num(K)})">{inner}</g>'
        made = moved(clock, made, "scale", [(s.size, s.size) for s in some], 0.004)
        return moved(clock, made, "translate", [(s.x, s.y) for s in some], 0.4)

    made = placed(inner, steps, clock)
    fades = clock.animate("opacity", [(s.clear,) for s in steps], 0.03, lambda v: num(v[0]))
    one = steps[round(still * FPS)]
    more, stands = bit_vectors.film([one.seen], FPS, "s")
    return defs + more, trail(steps, clock) + f'<g opacity="0">{fades}{made}</g>', placed(stands, [one], Clock(1, FPS))
