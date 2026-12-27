"""What a message does to the two heads it goes between: its speaker draws breath and throws it, its listener sees it
come, swallows it, and then does what its kind asks for: nods, wonders, starts, leaps. Only numbers, on top of the pose
a head has of its own (poses); faces draws them.

A Talk remembers what each message did when, also for the moments after it is in, when nothing of it is left on the
map. All of it follows from the time: a frame can be left out or asked for again."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, NamedTuple

from .poses import Pose, Way, lean

if TYPE_CHECKING:
    from .flowing import Going
    from .pixelflow import Flow

sin, cos, exp, pi = math.sin, math.cos, math.exp, math.pi
AFTER = 3.0  # seconds a head goes on about a message once all of it is in, or out
NEAR = 140.0  # pixels: from here on a listener crouches for what comes
NEED = {"trouble": 1.35, "own": 1.25, "report": 1.15, "done": 1.1}  # how much more it takes of a head than a plain one


def smooth(x: float) -> float:
    x = 0.0 if x < 0 else min(x, 1.0)
    return x * x * (3 - 2 * x)


def mix(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def rise(a: float, b: float, t: float) -> float:
    """0 before a, 1 after b."""
    return smooth((t - a) / (b - a))


def between(a: float, b: float, c: float, d: float, t: float) -> float:
    """Up from a to b, down again from c to d."""
    return rise(a, b, t) * (1 - rise(c, d, t)) if a < t < d else 0.0


def ring(t: float, turns: float, dies: float) -> float:
    """A spring let go at 0."""
    return rise(0, 0.06, t) * exp(-dies * t) * cos(2 * pi * turns * t) if 0 < t < 60 else 0.0


def wag(t: float, turns: float, dies: float) -> float:
    return exp(-dies * t) * sin(2 * pi * turns * t) if 0 < t < 60 else 0.0


class Held:
    """A pose while it is put together: lengths in the head's radii, turns in degrees."""

    __slots__ = ("glad", "hat", "hat_turn", "lid", "lx", "ly", "of", "spin", "startled", "tall", "tilt", "wide", "woken", "wonder", "x", "y")

    def __init__(self, q: Pose) -> None:
        self.of, self.x, self.y, self.tilt, self.wide, self.tall = q, q.x, q.y, q.tilt, q.wide, q.tall
        self.lx, self.ly, self.lid, self.glad, self.woken = q.look_x, q.look_y, q.lid, q.glad, q.woken
        self.startled, self.wonder, self.spin, self.hat, self.hat_turn = q.startled, q.wonder, q.spin, q.hat, q.hat_turn

    def look(self, x: float, y: float, u: float) -> None:
        self.lx, self.ly = mix(self.lx, x, u), mix(self.ly, y, u)

    def be(self, what: str, much: float) -> None:
        """At least so glad, woken, startled or wondering."""
        if much > getattr(self, what):
            setattr(self, what, min(1.0, much))

    def hop(self, t: float, high: float, air: float) -> None:
        """Down, up, and a soft landing; air: seconds off the ground."""
        if t <= 0:
            return
        k, go = min(1.0, high * 1.6 + 0.25), 0.13
        self.tall -= 0.22 * k * between(0, go, go, go + 0.07, t)
        u = (t - go) / air
        if 0 < u < 1:
            self.y -= high * 4 * u * (1 - u)
            self.tall += 0.16 * k * (rise(0, 0.15, u) * (1 - rise(0.25, 0.6, u)) + 0.6 * between(0.6, 0.8, 0.86, 1, u))
        if u >= 0.97:
            self.tall -= 0.26 * k * ring(t - go - 0.97 * air, 2.9, 7)

    def toss(self, t: float, high: float, air: float, turn: float = 0.0) -> None:
        """What it wears leaves its head and comes back a moment later."""
        u = t / air
        if u <= 0:
            return
        if u < 1:
            self.hat -= high * 4 * u * (1 - u)
            self.hat_turn += turn * smooth(u)
        else:
            self.hat_turn += 9 * wag(t - air, 3, 6)

    def pose(self, seen: float = 99.0) -> Pose:
        """The pose it comes to: what is lost in height is gained in breadth."""
        q, tall = self.of, max(0.62, min(1.4, self.tall))
        hat, turn, spin = (0.0 if abs(v) < least else v for v, least in ((self.hat, 0.004), (self.hat_turn, 0.3), (self.spin % 360, 0.3)))
        return replace(q, x=self.x, y=self.y, tilt=q.tilt + (self.tilt - q.tilt) * lean(seen), tall=tall,
                       wide=max(0.75, min(1.4, self.wide + (1 - self.tall) * 0.5)), look_x=max(-1.0, min(1.0, self.lx)),
                       look_y=max(-1.0, min(1.0, self.ly)), lid=max(0.0, mix(self.lid, 1.0, self.startled)), glad=self.glad, woken=self.woken,
                       startled=self.startled, wonder=self.wonder, spin=spin, hat=hat, hat_turn=turn)


# --- once all of a message is in: t seconds after it, x the side it came from ----------------------------------------


def _plain(q: Held, t: float, x: float) -> None:
    q.ly += 0.8 * between(0, 0.1, 0.16, 0.3, t)
    q.y += 0.07 * between(0, 0.1, 0.16, 0.34, t)
    q.be("glad", 0.9 * between(0.1, 0.25, 1.1, 1.5, t))


def _question(q: Held, t: float, x: float) -> None:
    """Left with its head to one side and one eye raised, thinking."""
    on, side = between(0.05, 0.3, 2.1, 2.6, t), -1 if x > 0 else 1
    q.tilt += side * (17 * on + 5 * wag(t - 0.1, 2.2, 3.5))
    q.be("wonder", on)
    q.x += 0.06 * side * on
    q.look(mix(-0.7 * side, 0.75 * side, rise(0.95, 1.2, t)), -0.7, on)
    q.hat_turn += side * 8 * on


def _answer(q: Held, t: float, x: float) -> None:
    """Now it knows: a small hop and two nods."""
    q.hop(t - 0.02, 0.32, 0.3)
    for at in (0.62, 0.92):
        down = between(at, at + 0.1, at + 0.13, at + 0.27, t)
        q.y, q.ly, q.tall = q.y + 0.13 * down, q.ly + 0.9 * down, q.tall - 0.05 * down
    q.be("glad", between(0.06, 0.2, 1.9, 2.3, t))
    q.toss(t - 0.16, 0.3, 0.36)


def _done(q: Held, t: float, x: float) -> None:
    """Up, once round, and the hat comes down after it."""
    q.hop(t, 0.95, 0.52)
    q.spin += (-360 if x > 0 else 360) * rise(0.1, 0.68, t)
    q.toss(t - 0.1, 1.0, 0.74)
    q.hop(t - 0.98, 0.2, 0.24)
    q.be("glad", between(0.05, 0.15, 2.3, 2.7, t))


def _trouble(q: Held, t: float, x: float) -> None:
    """It starts, then shakes its head."""
    q.hop(t, 0.3, 0.2)
    q.be("startled", between(0, 0.12, 1.5, 1.9, t))
    q.toss(t - 0.1, 0.55, 0.34)
    s = t - 0.42
    if s > 0:
        v = sin(2 * pi * 4.2 * s) * rise(0, 0.1, s) * exp(-1.5 * s)
        q.x, q.tilt, q.hat_turn = q.x + 0.24 * v, q.tilt + 9 * v, q.hat_turn - 12 * v
        q.lx = mix(q.lx, v, rise(0, 0.14, s) * exp(-1.2 * s))


def _all(q: Held, t: float, x: float) -> None:
    q.hop(t, 0.45, 0.34)
    q.toss(t - 0.12, 0.35, 0.42)
    q.be("glad", between(0.05, 0.2, 1.4, 1.8, t))


def _report(q: Held, t: float, x: float) -> None:
    """Full: it sits heavy, blinks slowly, lets it down in two gulps and nods."""
    full = rise(0, 0.16, t) * (1 - rise(0.5, 1.7, t))
    q.wide, q.tall = q.wide + 0.24 * full, q.tall + 0.05 * full
    for at in (0.45, 1.0):
        q.tall -= 0.13 * ring(t - at, 2.6, 6.5)
    q.lid = min(q.lid, 1 - 0.8 * between(0.1, 0.3, 0.45, 0.7, t))
    down = between(1.55, 1.75, 1.85, 2.15, t)
    q.y, q.ly = q.y + 0.12 * down, q.ly + 0.9 * down
    q.be("glad", between(1.3, 1.6, 2.5, 2.9, t))


def _own(q: Held, t: float, x: float) -> None:
    """Your word: the highest leap, the hat thrown up and round, and a second hop."""
    q.hop(t, 0.8, 0.46)
    q.toss(t - 0.1, 1.35, 0.86, -360 if x > 0 else 360)
    q.hop(t - 0.74, 0.42, 0.32)
    q.hop(t - 1.22, 0.16, 0.2)
    q.tilt += 9 * wag(t - 0.1, 1.6, 1.8)
    q.be("glad", between(0.02, 0.12, 2.6, 2.95, t))


THEN: dict[str, Callable[[Held, float, float], None]] = {
    "plain": _plain, "question": _question, "answer": _answer, "done": _done, "trouble": _trouble, "all": _all, "report": _report, "own": _own}
# A special way's own (by its name): what its listener does once it is in, in place of its kind's; and what either of the two
# does by the message's clock, on top of the rest: (the pose, the message, whether this one is its listener, now).
ALSO: dict[str, Callable[[Held, Heard, bool, float], None]] = {}
# The same, in place of everything else, for both from the message's start till a while after it.
WHOLE: dict[str, Callable[[Held, Heard, bool, float], None]] = {}
LONGEST = 0.9  # seconds a breath takes at the most: a way that is built first (a bridge) is begun long before


# --- a message, by the clock ---------------------------------------------------------------------------------------------


@dataclass(eq=False)
class Heard:
    """What a message does when, in seconds of the space's clock."""

    a: str
    b: str
    kind: str
    turn: int  # one for all the words of a message to all
    start: float  # its speaker draws breath
    leaves: float  # the first of it is out
    told: float  # all of it is
    lands: float  # the first of it is at its listener
    heard: float  # all of it is in
    out: Way  # a unit step from its speaker to where it leaves, and from its listener to where it comes from
    whence: Way
    inside: bool = True  # it goes into its listener; else a scene shows what becomes of it (pixelheads)
    nose: Way | None = None  # where the first of it is on the screen
    gone: bool = False  # one of the two closed
    special: str = ""  # the special way it goes
    flow: Flow | None = None  # and all of its way


OUTSIDE = ("waits", "wakes", "runs down")  # special ways that end beside a head (pixelheads)


class Talk:
    """The messages the heads still feel."""

    def __init__(self) -> None:
        self.all: list[Heard] = []
        self.known: dict[Going, Heard] = {}

    def note(self, going: Iterable[Going]) -> None:
        """What is on its way just now."""
        known = {}
        for g in going:
            if g.flow is None or g.flow.still:
                continue
            h = self.known.get(g)
            if h is None:
                flow, last = g.flow, g.flow.bodies[-1]
                h = Heard(g.a, g.b, g.kind, g.turn, flow.start if g.special in WHOLE else max(flow.start, flow.leaves - LONGEST), flow.leaves,
                          flow.start + last.out + last.path.out + last.lasts, flow.lands,
                          getattr(flow, "taken", flow.start + last.end - 0.5 * last.path.into),
                          flow.toward, flow.whence, not g.special.startswith(OUTSIDE),
                          special=g.special, flow=flow)
                self.all.append(h)
            h.nose = g.nose
            h.gone = h.gone or g.broken is not None
            known[g] = h
        for g, h in self.known.items():
            if g not in known:
                h.nose = None
        self.known = known

    def noses(self) -> list[tuple[Heard, Way]]:
        return [(h, h.nose) for h in self.known.values() if h.nose is not None]

    def step(self, now: float) -> None:
        self.all = [h for h in self.all if not h.gone and now < max(h.heard, h.told) + AFTER]

    def of(self, key: str, now: float) -> list[Heard]:
        return [h for h in self.all if key == h.a and h.start < now < self.till(h) or key == h.b and self.sees(h) < now < self.over(h)]

    def heads(self, now: float) -> set[str]:
        """Those that do something about one just now."""
        out: set[str] = set()
        for h in self.all:
            if h.start < now < self.till(h):
                out.add(h.a)
            if self.sees(h) < now < self.over(h):
                out.add(h.b)
        return out

    @staticmethod
    def till(h: Heard) -> float:
        """How long its speaker feels it,"""
        return (h.heard if h.special in WHOLE else h.told) + AFTER

    @staticmethod
    def over(h: Heard) -> float:
        """and its listener."""
        return h.heard + AFTER if h.inside or h.special in WHOLE else h.lands + 0.5

    @staticmethod
    def sees(h: Heard) -> float:
        """From when on its listener knows of it: half way."""
        return h.start if h.special in WHOLE else h.leaves + (h.lands - h.leaves) / 2


class Spot(NamedTuple):
    """Where a head is on the screen, in pixels, and its radius."""

    x: float
    y: float
    r: float


def react(q: Held, key: str, state: str, at: Spot, heard: Iterable[Heard], now: float) -> None:
    """What a head's messages do to it."""
    told: set[int] = set()
    for h in heard:
        if h.special in WHOLE:
            WHOLE[h.special](q, h, h.a != key, now)
        elif h.a != key:
            _hears(q, h, state, at, now)
        elif h.turn not in told:  # said to several at once: one breath
            told.add(h.turn)
            _speaks(q, h, now)
        if h.special in ALSO:
            ALSO[h.special](q, h, h.a != key, now)


def _speaks(q: Held, h: Heard, now: float) -> None:
    (x, y), k = h.out, NEED.get(h.kind, 1.0)
    about, first, last = now - h.start, now - h.leaves, now - h.told
    breath = smooth(about / max(0.01, h.leaves - h.start)) if first < 0 else 1 - rise(0, 0.09, first)  # it fills itself, leaning back
    q.tall, q.wide, q.tilt = q.tall + 0.17 * k * breath, q.wide + 0.07 * k * breath, q.tilt - 9 * k * x * breath
    q.x, q.y, q.hat = q.x - 0.15 * k * x * breath, q.y - 0.05 * y * breath, q.hat - 0.10 * breath
    out = ring(first, 2.3, 6.5) * k  # and lets go, its whole weight behind it
    q.x, q.y, q.tilt, q.tall = q.x + 0.27 * x * out, q.y + 0.2 * y * out, q.tilt + 11 * x * out, q.tall - 0.17 * out
    if first > 0:
        on, beat = rise(0, 0.1, first) * (1 - rise(-0.02, 0.2, last)), sin(2 * pi * 6.5 * first)
        share = min(1.0, first / max(0.05, h.told - h.leaves))
        q.tall, q.x = q.tall + on * (0.045 * beat - 0.05 * share), q.x + 0.05 * x * on
        q.hat, q.hat_turn = q.hat - 0.06 * on * abs(beat), q.hat_turn + 5 * x * on * sin(2 * pi * 3.2 * first)
        q.toss(first - 0.02, 0.28 * k, 0.34)
    q.tall += 0.10 * ring(last, 2.6, 6)
    q.look(x, y, rise(0, 0.25, about) * (1 - rise(0.7, 1.2, last)))  # its eyes go with what it said
    q.be("woken", rise(0, 0.2, about) * (1 - rise(1.6, 2.6, last)))
    if h.kind == "question":
        waits = between(-0.2, 0.15, 1.3, 1.8, last)
        q.be("wonder", waits)
        q.tilt += 9 * (1 if x > 0 else -1) * waits
    elif h.kind == "trouble":
        q.be("startled", rise(0, 0.2, about) * (1 - rise(0.6, 1, last)))
    elif h.kind in ("done", "own"):
        q.be("glad", between(-0.1, 0.15, 0.9, 1.3, last))


def _hears(q: Held, h: Heard, state: str, at: Spot, now: float) -> None:
    (x, y), k = h.whence, NEED.get(h.kind, 1.0)
    about, first, last = now - Talk.sees(h), now - h.lands, now - h.heard
    see = rise(0, 0.28, about) * (1 - rise(0.15, 0.5, last if h.inside else first))
    if not h.inside:
        see *= 0.0 if state == "idle" else 0.6  # asleep it notices nothing
    gx, gy, near = x, y, 1.0
    if h.nose is not None and first < 0.12:
        dx, dy = h.nose[0] - at.x, h.nose[1] - at.y
        d = math.hypot(dx, dy) or 1.0
        far = smooth((d - 0.5 * at.r) / at.r) * (1 - rise(-0.02, 0.11, first))
        gx, gy = mix(x, dx / d, far), mix(y, dy / d, far)
        near = 1.0 if first >= 0 else 1 - max(0.0, min(1.0, (d - at.r) / NEAR))
    elif first < 0:
        near = 0.0
    q.look(gx, gy, see)
    q.lid = mix(q.lid, 1, see)
    if h.inside:
        q.be("woken", rise(0, 0.2, about) * (1 - rise(2.3, 2.95, last)))
    wait = see * (1 - rise(0, 0.08, first))  # it leans to it, and crouches the closer it is
    q.x, q.y, q.tilt = q.x + 0.13 * x * wait, q.y + 0.08 * y * wait, q.tilt + 7 * x * wait
    q.tall -= 0.13 * wait * rise(0.45, 1, near)
    if not h.inside:
        return
    if first > 0:  # it takes it: pushed back, fuller with every gulp
        push = ring(first, 2.4, 6) * k
        q.x, q.y, q.tilt, q.tall = q.x - 0.24 * x * push, q.y - 0.18 * y * push, q.tilt - 10 * x * push, q.tall - 0.12 * push
        on, gulp = rise(0, 0.08, first) * (1 - rise(0, 0.12, last)), abs(sin(pi * 4.6 * first))
        full = min(1.0, first / max(0.05, h.heard - h.lands)) * (1 - rise(0, 0.16, last))
        q.wide, q.tall = q.wide + 0.20 * k * full + 0.05 * on * gulp, q.tall + 0.13 * k * full - 0.09 * on * gulp
        q.hat, q.hat_turn = q.hat - 0.13 * on * gulp, q.hat_turn + 6 * x * on * sin(2 * pi * 2.3 * first)
    if last > 0:
        if last < 0.5 and h.kind != "report":
            q.tall -= 0.10 * ring(last, 3, 8)
        (THEN.get(h.special) or THEN.get(h.kind, _plain))(q, last, x)


SEES, AROUND = 125.0, 50.0  # pixels: how far off one it is not for looks after a message, and over how many that fades


def watch(q: Held, at: Spot, noses: Iterable[Way]) -> None:
    """One a message is not for looks after it as it goes by."""
    for nx, ny in noses:
        dx, dy = nx - at.x, ny - at.y
        d = math.hypot(dx, dy) or 1.0
        on = smooth((SEES - d) / AROUND) * smooth((d - at.r) / 14)
        if on > 0.01:
            q.look(dx / d, dy / d, on)
            q.tilt = mix(q.tilt, 5 * dx / d, on)
