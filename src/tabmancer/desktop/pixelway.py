"""Messages that become something small on their way: work that is done a flag, a cup when it is in git too, a long report
a train, an answer the piece that fits its question, trouble a bug out of a torn picture, work handed over a gear in a box
that one pushes and the other pulls; two who talk back and forth play ping-pong, and one who sends
short word after short word sends a snake. Which one a message is, Talk says (one of Flows' pickers); how each goes is in
SPECIALS, special ways of the kinds of pixelflow."""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Sequence
from typing import TYPE_CHECKING, NamedTuple

from . import reacts
from .pixelflow import HAT, Brush, Form, Kind, Path, Point, Site, weighs
from .pixelpictures import Spot, Square, chance, clamp, mix, smooth, stamp, tone, whole
from .reacts import between, ring

if TYPE_CHECKING:
    from .reacts import Heard, Held
    from .spacemessages import Spoken

Waits = list[tuple[float, float]]
TAU = 2 * math.pi


def _none(gap: float) -> Sequence[Point]:
    return []


def _straight(pace: float):
    return lambda gap: [(0, 0, pace), (gap / 3, 0, pace), (gap * 2 / 3, 0, pace), (gap, 0, pace)]


# --- done: a flag, or a cup -------------------------------------------------------------------------------------------

STANDS = 1.75  # seconds


def _planted(gap: float, site: Site) -> Sequence[Point]:
    """One high leap onto the listener's hat, and it stands there."""
    h = min(40.0, 20 + 0.14 * gap)
    (x, up), (x1, up1) = site.beside(0, -site.hat), site.beside(0, -site.hat - 16)
    return [(0, 0, 0.7), (0.12 * gap, 0.6 * h, 1.1), (0.4 * gap, 1.2 * h, 0.95), (0.75 * gap, max(h, up1), 0.9), (x1, up1, 0.6),
            (x, up, 0.3, STANDS), (x, up, 2), (gap, 0, 4)]


def _stands(pic: str, dx: float):
    def forms(site: Site, path: Path, waits: Waits) -> list[Form]:
        start, stop = waits[0]
        return [Form(pic, start - 0.04, stop - 0.36, "fall", at=start + 0.1, dx=dx, flip=False)]

    return forms


# --- a long report: a train ---------------------------------------------------------------------------------------------

NEXT_CAR = 0.29  # seconds behind the one before


def carriages(weight: float) -> int:
    """With its engine: the longer the report, the more."""
    return 5 if weight > 0.8 else 4 if weight > 0.4 else 3


def _train(site: Site, path: Path, waits: Waits) -> list[Form]:
    n, away = carriages(site.weight), path.seconds - path.into

    def rattles(i: int):
        return lambda t: 1.0 if i and math.sin(t * 23 + i) > 0.82 else 0.0

    def smoke(t: float, brush: Brush) -> list[Square]:
        out, way = [], -1 if site.leftward else 1
        for i in range(max(0, math.floor((t - 1) / 0.15)), math.ceil(t / 0.15)):
            born = i * 0.15
            age = (t - born) / 0.95
            if born < path.out + 0.12 or born > away - 0.1 or not 0 <= age < 1:
                continue
            x, y = brush.at(born)
            side = (3 if age < 0.25 else 6 if age < 0.7 else 3) * (0.5 if age > 0.9 else 1)
            out.append(Square(x + brush.scale * (way * (13 - 9 * age) + (chance(i * 7 + 3) - 0.5) * 8 * age), y - brush.scale * (31 + 17 * age),
                              side * brush.scale, tone(brush.colour(path.at(born)[8]), 3 if age < 0.4 else 1)))
        return out

    cars = [Form("wagon" if i else "loco", path.out * 0.7, away - 0.10, "in", 0.24, 0.22, up=rattles(i), lag=i / (n - 1)) for i in range(n)]
    return [*cars, Form(paint=smoke)]


# --- an answer: the piece that fits -------------------------------------------------------------------------------------


def _fitting(gap: float, site: Site) -> Sequence[Point]:
    """Over the listener, where its own piece waits: near it for a moment, then in."""
    side, y = (1 if site.leftward else -1), -(site.hat + 16)
    (x0, u0), (x1, u1) = site.beside(side * 25, y), site.beside(side * 12, y)
    return [(0, 0, 0.8), (0.2 * gap, max(6, 0.5 * u0), 1), (0.5 * gap, max(12, 0.95 * u0), 1.1), (x0 - 14, u0, 0.6), (x0, u0, 0.12, 0.30),
            (x0, u0, 0.2), (x1, u1, 0.5, 0.95), (x1, u1, 2), (gap, 0, 4)]


def _puzzle(site: Site, path: Path, waits: Waits) -> list[Form]:
    fit, side = waits[1], 1 if site.leftward else -1
    end, there = fit[1] - 0.12, fit[0] + 0.05
    x, y = site.line.rows[-1][:2]

    def flash(t: float) -> float:
        return 0.55 * math.exp(-7 * (t - fit[0])) if t > fit[0] else 0.0

    def nudge(t: float) -> float:
        return -side * 3 * math.exp(-9 * (t - fit[0])) * math.cos(26 * (t - fit[0])) if t > fit[0] else 0.0

    def sparks(t: float, brush: Brush) -> list[Square]:
        u = (t - fit[0]) / 0.42
        if not 0 < u < 1:
            return []
        (px, py), far = brush.at(there), (9 + 15 * (1 - (1 - u) ** 2)) * brush.scale
        ink = tone(brush.colour(path.at(there)[8]), 4)
        return [Square(px + math.cos(TAU * (i + 0.5) / 8) * far, py + math.sin(TAU * (i + 0.5) / 8) * far, 3 * (1 - 0.6 * u) * brush.scale, ink)
                for i in range(8)]

    return [Form("piece-a", 0.02, end, "in", 0.42, 0.34, at=there, dx=lambda t: -side * 12 + nudge(t), flip=side < 0, home=(x, y - 6),
                 more=lambda t: flash(t) - 0.20, beside=True),
            Form("piece-b", path.out + 0.02, end, "in", 0.26, 0.34, dx=nudge, flip=side < 0, more=flash), Form(paint=sparks)]


# --- trouble: a bug -----------------------------------------------------------------------------------------------------

JERK = 0.15  # seconds it stands still between two steps


def _creeping(gap: float) -> Sequence[Point]:
    x = 0.42 * gap
    return [(0, 0, 0.8), (0.2 * gap, 6, 1.2), (x, 3, 0.1, 0.85), (x + 6, 4, 0.28), (x + 26, 7, 0.5), (x + 34, -5, 0.08, 0.16),
            (mix(x, gap, 0.72), -6, 0.5), (gap - 24, 5, 0.1, 0.2), (gap - 10, 2, 0.4), (gap, 0, 0.4)]


def _vermin(site: Site, path: Path, waits: Waits) -> list[Form]:
    torn, out, end = waits[0][0] - 0.04, waits[0][1], path.seconds - path.into - 0.02
    left, stands = site.leftward, waits[0][0] + 0.05

    def tear(t: float, brush: Brush) -> list[Square]:
        """The message as on a broken screen: its rows slip, its light and its dark part company."""
        if not torn < t < out + 0.3:
            return []
        k, beat, squares = brush.scale, math.floor(t * 15), []
        (x, y), colour = brush.at(stands), brush.colour(path.at(stands)[8])
        wild = between(torn, torn + 0.12, out - 0.1, out + 0.3, t)
        gap = 13 * between(torn + 0.22, torn + 0.42, out + 0.02, out + 0.26, t)
        for r in range(-4, 5):
            if chance(r * 91 + beat * 7) > 0.55 + 0.5 * wild:
                continue
            slip, n = whole((chance(r * 37 + beat * 101) - 0.5) * 13 * wild), 6 - math.floor(abs(r) * 0.8)
            apart = 1 + whole(3 * wild * chance(r * 11 + beat))
            for aside, n_tone in ((apart, 0), (-apart, 4), (0, 2)):
                ink = tone(colour, n_tone)
                squares += [Square(x + 3 * k * (i + slip + aside), y + 3 * k * r, 3 * k, ink) for i in range(-n, n + 1) if abs(i * 3) >= gap - abs(r) * 2]
        return squares

    def bug(t: float, brush: Brush) -> list[Square]:
        if not out - 0.30 <= t <= end + 0.22:
            return []
        k, squares = brush.scale, []
        step = out if t < out else out + math.floor((t - out) / JERK) * JERK
        (x, y), late = brush.at(min(step, end)), t - step
        colour, going = brush.colour(path.at(stands)[8]), t > out + JERK
        built = clamp((t - out + 0.30) / 0.24) if t < out else 1 - (t - end) / 0.22 if t > end else 1.0
        home = brush.at(path.seconds) if t > end else brush.at(stands)
        if going and late < 0.07:  # where it was a moment ago a few squares are left
            px, py = brush.at(max(out, step - JERK))
            squares = [Square(px + (chance(i * 13 + whole(step * 100)) - 0.5) * 34 * k, py + (chance(i * 17 + whole(step * 60)) - 0.5) * 22 * k, 3 * k,
                              tone(colour, 1 if i % 3 else 4)) for i in range(9)]
        jolt = (3 if left else -3) * k if going and late < 0.045 else 0.0
        return squares + stamp("vermin", x + jolt, y, colour, frame=whole((step - out) / JERK) % 2, flip=left, built=built, home=lambda i: home,
                               ratio=brush.ratio, scale=k, mixed=True)

    return [Form(start=torn - 0.02, stop=99.0, end="in", rise=0.1, hides=True), Form(paint=tear), Form(paint=bug)]


# --- work handed over: a gear in a box ----------------------------------------------------------------------------------

PUSHED, HOLD, TURNS = 1.15, 0.4, 2.35  # seconds: till it is pushed, both hold it, and it stands with its new owner
BESIDE = 19.0  # pixels from a head's rim to the middle of the box


def _carried(gap: float, site: Site) -> Sequence[Point]:
    """Beside the one, half way, beside the other: the longer the link, the longer the push and the pull."""
    side, mid = min(BESIDE, gap / 2 - 1), gap / 2
    return [(0, 0, 1), (side, 0, 0.6, PUSHED), (mid, 0, 0.6, HOLD), (gap - side, 0, 0.6, TURNS), (gap, 0, 4)]


class Handover(NamedTuple):
    """When what happens, in seconds since it began."""

    push: float  # the box begins to go
    held: float  # it is half way, both hold it
    pull: float
    here: float  # it stands by its new owner

    @property
    def jumps(self) -> float:  # the gear, into the box
        return self.push - 0.55

    @property
    def shut(self) -> float:
        return self.push - 0.17

    @property
    def out(self) -> float:  # and out of it
        return self.here + 0.18

    @property
    def sits(self) -> float:
        return self.here + 0.60

    @property
    def end(self) -> float:
        return self.here + 1.98


def _acts(waits: Waits) -> Handover:
    return Handover(waits[0][1], *waits[1], waits[2][0])


def _land(t: float) -> float:
    return ring(t, 2.6, 8)


def _handover(site: Site, path: Path, waits: Waits) -> list[Form]:
    at, line, gap = _acts(waits), site.line, site.line.long - site.ra - site.rb
    a, b = line.rows[0][:2], line.rows[-1][:2]
    first, mid = site.ra + min(BESIDE, gap / 2 - 1), site.ra + gap / 2
    last = 2 * mid - first

    def box(t: float, brush: Brush) -> Spot:
        far = mix(first, mid, smooth((t - at.push) / (at.held - at.push))) if t < at.held else mix(mid, last, smooth((t - at.pull) / (at.here - at.pull)))
        x, y = brush.spot(line.at(far)[:2], far / line.long)
        shakes = between(at.push, at.push + 0.05, at.held - 0.05, at.held, t) + between(at.pull, at.pull + 0.05, at.here - 0.05, at.here, t)
        return x, y + (6 - 3 * abs(math.sin(t * 16)) * shakes) * brush.scale

    def over(head: Spot, radius: float, share: float, brush: Brush, up: float) -> Spot:
        x, y = brush.spot(head, share)
        return x, y - (radius + up) * brush.scale

    def crate(t: float, brush: Brush) -> list[Square]:
        fold = clamp((t - at.sits) / 0.4)
        if t <= 0.35 or fold >= 1:
            return []
        shut, home = at.shut <= t <= at.out - 0.08, brush.spot(a, 0.0)
        return stamp("box", *box(t, brush), brush.colour(0.0), frame=int(shut), built=clamp((t - 0.35) / 0.4), home=lambda i: home, fall=fold,
                     ratio=brush.ratio, scale=brush.scale)

    def gear(t: float, brush: Brush) -> list[Square]:
        k, floor = brush.scale, math.inf
        x, y = box(t, brush)
        one, other = over(a, site.ra, 0.0, brush, HAT + 13), over(b, site.rb, 1.0, brush, HAT + 13)
        built, home = 1.0, brush.spot(a, 0.0)

        def leaps(p: Spot, q: Spot, u: float, high: float) -> Spot:
            return mix(p[0], q[0], u), mix(p[1], q[1], u) - high * 4 * u * (1 - u) * k

        if t < at.jumps:
            (gx, gy), built = one, clamp((t - 0.02) / 0.4)
        elif t < at.shut:
            u = (t - at.jumps) / 0.36
            if u >= 1:
                return []
            gx, gy = leaps(one, (x, y - 12 * k), u, 14)
            floor = y - 21 * k if u > 0.5 else math.inf  # behind the box's front
        elif at.out < t < at.end + 0.3:
            u = clamp((t - at.out) / 0.42)
            gx, gy = leaps((x, y - 12 * k), other, u, 16)
            gy -= 2 * abs(_land(t - at.sits)) * k
            floor = y - 21 * k if u < 0.45 else math.inf
            built, home = 1 - clamp((t - at.end) / 0.3), over(b, site.rb, 1.0, brush, 0.0)
        else:
            return []
        return [q for q in stamp("gear", gx, gy, brush.colour(0.0), t=t, built=built, home=lambda i: home, ratio=brush.ratio, scale=k, more=0.1)
                if q.y + q.side / 2 <= floor]

    return [Form(start=-1.0, stop=99.0, end="in", rise=0.01, hides=True), Form(paint=crate), Form(paint=gear)]


def handed(q: Held, h: Heard, listener: bool, now: float) -> None:
    """What the two do at it, in place of all else: the one leans into the box, the other takes hold and pulls; then they
    nod to each other, and the one is rid of it."""
    flow = getattr(h, "flow", None)
    if flow is None or len(flow.waits) < 3:
        return
    at, t = _acts(flow.waits), now - flow.start - flow.bodies[0].out
    x, y = h.whence if listener else h.out
    see = between(1.2, 1.6, at.sits, at.sits + 0.2, t) if listener else between(0.5, 0.7, at.sits + 0.05, at.sits + 0.4, t)
    q.look(x, y, see)
    q.lid = mix(q.lid, 1, see)
    q.be("woken", between(0.2, 0.4, at.here + 2.2, at.here + 2.6, t))
    if listener:
        reach, much = between(at.held - 0.1, at.held + 0.12, at.pull + 0.05, max(at.here, at.pull + 0.25), t), 0.34
        back = between(at.pull, at.pull + 0.2, at.here, at.here + 0.2, t)
        q.x, q.tilt = q.x - 0.14 * x * back, q.tilt - 8 * x * back
        up = between(at.sits + 0.1, at.sits + 0.2, at.sits + 0.35, at.sits + 0.5, t)
        q.ly, q.tall = mix(q.ly, -1, up), q.tall - 0.12 * abs(_land(t - at.sits))
    else:
        reach, much = between(at.push - 0.12, at.held - 0.05, at.pull, at.pull + 0.2, t), 0.42
        q.x -= 0.1 * x * between(at.push - 0.3, at.push - 0.15, at.push - 0.12, at.push, t)
        q.tall -= 0.08 * abs(_land(t - at.shut))
        q.y += 0.05 * between(at.here + 0.73, at.here + 0.93, at.here + 1.03, at.here + 1.13, t)
    q.x, q.y, q.tilt, q.tall = q.x + much * x * reach, q.y + much * y * reach, q.tilt + 12 * x * reach, q.tall - 0.06 * reach
    turned = at.here + (1.13 if listener else 1.08)
    for nod in (1.31, 1.61) if listener else (1.18, 1.48):
        u = between(at.here + nod, at.here + nod + 0.1, at.here + nod + 0.13, at.here + nod + 0.27, t)
        q.y, q.ly, q.tall, q.tilt = q.y + 0.15 * u, q.ly + 0.9 * u, q.tall - 0.06 * u, q.tilt + 3 * x * u
    q.lx = mix(q.lx, x, between(turned - 0.1, turned, at.here + 1.83, at.here + 2.13, t))
    q.be("glad", between(at.here + 1.03, at.here + 1.23, at.here + 2.18, at.here + 2.48, t))


reacts.WHOLE["handover.box"] = handed


# --- back and forth: ping-pong -------------------------------------------------------------------------------------------

BOUNCES = (17, 12, 24, 10, 15)  # how high each stroke goes


def _rallying(gap: float) -> Sequence[Point]:
    a, b = 9.0, gap - 9
    out: list[Point] = [(0, 0, 1), (0.25 * gap, 13, 1.1)]
    for i, high in enumerate(BOUNCES):
        to, last = (a if i % 2 else b), i == len(BOUNCES) - 1
        out.append((0.5 * gap + (0.1 if i % 2 else -0.1) * gap, high, 1.15))
        if not last:
            out += [(to, 2, 1.05), (to, 0, 1), (to, 2, 1.05)]
    return [*out, (gap - 10, 3, 1.1), (gap, 0, 1)]


def _rally(site: Site, path: Path, waits: Waits) -> list[Form]:
    away = path.seconds - path.into
    shares = [path.at(path.out + 0.1 + i / 60)[8] for i in range(max(0, math.floor((away - path.out - 0.15) * 60)))]
    hits = [(path.out + 0.1 + i / 60, shares[i] > shares[i - 1]) for i in range(1, len(shares) - 1)  # when it turns, and whether at the listener's
            if (shares[i] - shares[i - 1]) * (shares[i + 1] - shares[i]) < 0 or shares[i + 1] == shares[i] != shares[i - 1]]
    last = away - 0.16

    def bats(t: float, brush: Brush) -> list[Square]:
        out = []
        ball = brush.at(t)
        for far, radius in ((False, site.ra), (True, site.rb)):
            s = site.line.long - radius - 5 if far else radius + 5
            x, y, dx, dy, nx, ny = site.line.at(s)
            x, y = brush.spot((x, y), s / site.line.long)
            kick = sum(math.exp(-13 * (t - when)) for when, there in hits if there is far and t > when)
            if not far and t > path.out:
                kick += math.exp(-13 * (t - path.out))
            back = 5 * kick * (-1 if far else 1) * brush.scale
            up = clamp((ball[0] - x) * nx + (ball[1] - y) * ny, -15 * brush.scale, 15 * brush.scale) * 0.8
            built = min(clamp((t + 0.02) / 0.3), clamp((last + (0 if far else 0.1) - t) / 0.2))
            head = brush.spot(site.line.rows[-1 if far else 0][:2], float(far))
            out += stamp("pad-v" if abs(dx) > abs(dy) else "pad-h", x + nx * up + dx * back, y + ny * up + dy * back, brush.colour(float(far)),
                         built=built, home=lambda i, head=head: head, more=0.3 * kick, ratio=brush.ratio, scale=brush.scale)
        return out

    return [Form("ball", path.out - 0.02, away, "in", 0.12, 0.10, flip=False), Form(paint=bats)]


# --- one short word after the other: a snake ------------------------------------------------------------------------------

STEP = 6.0  # pixels from one of its squares to the next


def _cells(site: Site) -> list[tuple[Spot, float]]:
    """The link as a snake sees it, from square to square, never slantwise; and how far along each is."""
    step = STEP * site.scale
    x0, y0 = site.line.rows[0][:2]
    out: list[tuple[int, int, float]] = []
    s = site.ra - 8
    while s <= site.line.long - site.rb + 10:
        x, y = site.line.at(s)[:2]
        to = round((x - x0) / step), round((y - y0) / step)
        if not out:
            out.append((*to, s))
        while out[-1][:2] != to:
            at = out[-1]
            dx, dy = to[0] - at[0], to[1] - at[1]
            out.append((at[0] + (dx > 0) - (dx < 0), at[1], s) if abs(dx) >= abs(dy) else (at[0], at[1] + (dy > 0) - (dy < 0), s))
        s += 1
    return [((x0 + x * step, y0 + y * step), clamp(s / site.line.long)) for x, y, s in out]


def _snake(site: Site, path: Path, waits: Waits) -> list[Form]:
    cells = _cells(site)
    n = len(cells)
    food = [i for i in range(n) if 4 < i < n - 3 and i % 5 == 2]
    rate = n / (path.seconds - path.into)

    def crawls(t: float, brush: Brush) -> list[Square]:
        k, out = brush.scale, []
        spots = [brush.spot(spot, share) for spot, share in cells]
        go = math.floor(t * rate)
        eaten = [i for i in food if i <= go]
        long, just = 4 + 2 * len(eaten), go - eaten[-1] if eaten else -1  # what it ate wanders down through it

        def ink(i: int, n_tone: int, more: float = 0.0):
            return tone(brush.colour(i / n), n_tone, more)

        for j, i in enumerate(food):
            grown = smooth((t + 0.1 - j * 0.05) / 0.15)
            if i > go and grown > 0.2:
                out.append(Square(*spots[i], 4 * grown * k, ink(i, 4)))
        for q in range(min(go, n - 1), max(-1, go - long), -1):
            back, (x, y) = go - q, spots[q]
            side = 8 if back == just and just < long else 6 if back else 7
            out.append(Square(x, y, side * k, ink(q, 2 if back % 2 else 3, -0.06 if back else 0.1)))
            if back == 0:
                px, py = spots[max(0, q - 1)]
                dx, dy = (x > px) - (x < px), (y > py) - (y < py)
                out.append(Square(x + (dx - dy * 2) * k, y + (dy - dx * 2) * k, 2 * k, ink(q, 0)))  # its eye
                if q + 1 in food or q + 2 in food:
                    out.append(Square(x + dx * 4 * k, y + dy * 4 * k, 2 * k, ink(q, 4)))  # and its tongue
        return out

    return [Form(start=-1.0, stop=99.0, end="in", rise=0.01, hides=True, paint=crawls)]


# --- all of them -----------------------------------------------------------------------------------------------------------

SPECIALS = {
    # a chequered flag on the listener's hat, then confetti
    "done.flag": Kind("hop", "in", 0.36, (0.2, 0.2), 215, _none, aimed=_planted, forms=_stands("flag", -14), like="done", there=0),
    # the same leap, and a cup that shines
    "done.cup": Kind("hop", "in", 0.36, (0.2, 0.2), 215, _none, aimed=_planted, forms=_stands("cup", 0), like="done", there=0),
    # an engine with smoke, and its wagons
    "report.train": Kind("shot", "dive", 0.34, (0, 0), 130, _straight(1), forms=_train, like="report",
                         long=lambda weight: NEXT_CAR * (carriages(weight) - 1)),
    # the question's piece waits over the one who asked; the answer comes and fits
    "answer.puzzle": Kind("shot", "in", 0.16, (0.2, 0.2), 260, _none, aimed=_fitting, forms=_puzzle, like="answer", part=0.9, there=1),
    # the message tears like a broken screen; out of the tear comes a bug, and jerks along
    "trouble.vermin": Kind("push", "in", 0.2, (0.24, 0.24), 300, _creeping, forms=_vermin, like="trouble"),
    # work handed over: a gear goes into a box, one pushes it half way, the other pulls it home; there the gear turns now
    "handover.box": Kind("shot", "in", 0.05, (0.05, 0.05), 250, _none, aimed=_carried, forms=_handover, like="handover", there=2, alone=True),
    # a bat before each of the two, and a ball
    "plain.rally": Kind("shot", "dive", 0.28, (0.1, 0.1), 270, _rallying, forms=_rally, like="plain", part=0.5),
    # it eats what lies on the link and grows
    "plain.snake": Kind("shot", "dive", 0.28, (0.5, 0.5), 85, _straight(1), forms=_snake, like="plain"),
}

# --- which one -------------------------------------------------------------------------------------------------------------

RALLY, MINUTE = 4, 60.0  # so many between two within so many seconds
IN_A_ROW, PAUSE = 3, 600.0  # so many short ones with no word back, none longer than so many seconds after the one before
SHORT = weighs(800)  # letters: about 130 words


class Talk:
    """What says which special way fits a message. It hears every message, in the order they are said."""

    def __init__(self) -> None:
        self.said: dict[frozenset[str], deque[tuple[float, str]]] = {}  # between two: when the last ones were said, and by whom
        self.row: dict[tuple[str, str], tuple[int, float]] = {}  # from, to: how many short ones in a row, and the last

    def pick(self, a: str, b: str, said: Spoken, now: float) -> tuple[str, Kind] | None:
        name = self.name(a, b, said, now)
        return (name, SPECIALS[name]) if name else None

    def name(self, a: str, b: str, said: Spoken, now: float) -> str:
        if said.kind in ("all", "own"):
            return ""
        last = self.said.setdefault(frozenset((a, b)), deque(maxlen=RALLY))
        last.append((now, a))
        n, when = self.row.pop((a, b), (0, now))
        self.row.pop((b, a), None)
        n = 0 if said.weight >= SHORT or said.kind == "report" else 1 if now - when > PAUSE else n + 1
        self.row[a, b] = n, now
        if said.kind == "done":
            return "done.cup" if said.kept else "done.flag"
        if said.kind == "report":
            return "report.train"
        if said.kind == "trouble":
            return "trouble.vermin"
        if said.kind == "handover":
            return "handover.box"
        if said.kind == "answer" and said.fits:
            return "answer.puzzle"
        if said.kind == "plain":
            if n >= IN_A_ROW:
                self.row[a, b] = 0, now
                return "plain.snake"
            if len(last) == RALLY and now - last[0][0] <= MINUTE and len({who for _, who in last}) == 2:
                return "plain.rally"
        return ""
