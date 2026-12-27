"""Your own messages in the Space. Each day's sets out of your ring: that comes apart into the squares that go, and grows
again behind them. And what one is on an occasion of its own: an answer knocks the question's mark out and stands
there as a tick; your OK lifts the bar before the one that waited for it; thanks burst into small hearts over a
head; one word to several opens over them as one firework, and each has its share of it.

Which one a message is, Spoken.own says (spacemessages, spaceflights): only what tabmancer knows, else it is the
everyday one. How each goes is in OWN, special ways as pixelway's; what their listeners do is told to reacts."""

from __future__ import annotations

import functools
import itertools
import math
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING

from PySide6.QtGui import QColor

from . import look, reacts
from .paint import ASK_SIGN
from .pixelflow import CREAM, HAT, LEAVES, SIDE, Brush, Door, Flow, Form, Kind, Line, Now, Path, Point, Site
from .pixelflow import ring as round_
from .pixelpictures import Spot, Square, chance, clamp, mix, smooth, stamp, tone, whole
from .reacts import between, rise, wag

if TYPE_CHECKING:
    from .reacts import Heard, Held
    from .spacemessages import Spoken

Waits = list[tuple[float, float]]
TAU = 2 * math.pi
ASKS, ROSE, BAR, POST, SPARK = "#ffb224", "#ee93ad", "#d9656a", "#8f8f98", "#a08ce0"


def back(u: float) -> float:
    """To 1, a little past it and back."""
    v = clamp(u) - 1
    return 1 + 2.7 * v * v * v + 1.7 * v * v


@functools.lru_cache(maxsize=16)
def placed(line: Line, x: float, y: float) -> tuple[float, float]:
    """A place on the screen as a point of the way: how far along it (from the speaker's middle), and how far up from it."""
    n = min(range(len(line.rows)), key=lambda i: (line.rows[i][0] - x) ** 2 + (line.rows[i][1] - y) ** 2)
    ax, ay, dx, dy, nx, ny = line.rows[n]
    return line.long * n / line.n + (x - ax) * dx + (y - ay) * dy, (x - ax) * nx + (y - ay) * ny


ROUND = 70.0  # pixels before and after a bend: so long does it take


def rounded(spots: Sequence[Spot]) -> list[Spot]:
    """A way without its corners: where it goes round somebody it leaves the straight softly. Its ends stay."""
    rows = [(x, y) for x, y, *_ in Line(spots).rows]
    n, much = len(rows) - 1, round(ROUND / Line.STEP)
    if n < 4 or len(spots) < 3:
        return list(spots)
    for _ in range(2):  # the mean of what is about it, and again: a curve without a corner of its own
        sums = [(0.0, 0.0), *itertools.accumulate(rows, lambda a, b: (a[0] + b[0], a[1] + b[1]))]
        rows = [((sums[i + k + 1][0] - sums[i - k][0]) / (2 * k + 1), (sums[i + k + 1][1] - sums[i - k][1]) / (2 * k + 1))
                for i in range(n + 1) for k in (min(much // 2, i, n - i),)]
    return rows


# --- each day's: out of your ring ---------------------------------------------------------------------------------------

PIECES = 16  # your ring comes apart into

LEAVES["unwind"] = Door(150, lambda r, way: [(1, 0, 0.5), *round_(0, 0, 0.93, 20, 340), (1, 0, 1)],
                        lambda u, out, up, before: Now(mix(0.22, 0.7, u * u), light=0.9 * (1 - u), over=True))
LEAVES["from within"] = Door(0, lambda r, way: [(0, 0, 0.5), (0.05, 0, 0.5)], seconds=0.1)


def _looping(gap: float) -> Sequence[Point]:
    h, r = min(26.0, 8 + 0.1 * gap), min(17.0, 0.1 * gap + 5)
    return [(0, 0, 0.9), (0.14 * gap, 0.45 * h, 1), (0.32 * gap, 0.95 * h, 1.05), *round_(0.5 * gap, h + r, r, -90, 270),
            (0.66 * gap, 0.55 * h, 1.05), (0.86 * gap, 0.05 * h, 1.1), (gap, 0, 0.9)]


def _grows(flow: Flow) -> float:
    """When, in seconds since the message began, your ring begins to grow again."""
    b = flow.bodies[0]
    return b.out + b.path.out + b.lasts - 0.12


def apart(flow: Flow, now: float) -> bool:
    """Whether your ring is in pieces for this message."""
    return flow.how is OWN["own.ring"] and not flow.still and 0.0 <= now - flow.start <= _grows(flow) + 0.85


def ring_of(flows: Iterable[Flow], at: Spot, r: float, now: float, scale: float = 1.0) -> tuple[list[Square], float]:
    """Your ring in its squares, for the messages that take it apart just then; and how large its middle is (1: as ever)."""
    size, far, light, middle = [1.0] * PIECES, [1.0] * PIECES, [False] * PIECES, 1.0
    out, turn, base = (0.0, 0.0), 1, 0.0
    for flow in flows:
        b, t, (dx, dy) = flow.bodies[0], now - flow.start, flow.toward
        _, _, _, _, nx, ny = flow.line.at(flow.rims[0])
        base, turn, grows = math.atan2(dy, dx), 1 if nx * -dy + ny * dx > 0 else -1, _grows(flow)
        breath = between(0, b.out, b.out, b.out + 0.15, t)
        middle += 0.3 * between(grows, grows + 0.12, grows + 0.2, grows + 0.5, t) - 0.15 * breath
        out = dx * 2 * breath, dy * 2 * breath
        for n in range(PIECES):
            share = (n + 0.5) / PIECES
            goes, comes = b.out + 0.12 + (b.path.out + 0.7 * b.lasts) * share, grows + 0.05 + 0.42 * share
            far[n] += 0.10 * breath * (1 + 0.6 * math.sin(t * 40 + n))
            if t > comes:
                u = clamp((t - comes) / 0.22)
                size[n], far[n] = min(size[n], u), min(far[n], back(u))
                light[n] = light[n] or t < comes + 0.25
            elif t > goes:
                size[n] = 0.0
    squares = []
    for n in range(PIECES):
        if size[n] >= 0.15:
            a = base + turn * (n + 0.5) / PIECES * TAU
            squares.append(Square(at[0] + out[0] + math.cos(a) * r * far[n], at[1] + out[1] + math.sin(a) * r * far[n],
                                  3 * scale * size[n], tone(CREAM, 3) if light[n] else QColor(look.TEXT)))
    return squares, middle


# --- an answer: the mark goes, a tick stands -----------------------------------------------------------------------------

ANSWERED = 1.75  # seconds the tick stands over a hat;
KNOCKS = 0.2  # before that the bubble's own mark is out of it already
DROPS = 0.75  # over a bubble it drops into it after so long, where the mark was,
SAYS = 1.8  # and the bubble says your answer for so long


def mark_of(site: Site) -> Spot:
    """Where the mark stands, from the listener's middle: over what asks there, else over its hat."""
    return site.mark or (0.0, -site.hat)


def _to_the_mark(gap: float, site: Site) -> Sequence[Point]:
    x, y = mark_of(site)
    (x, up), h = site.beside(x, y - 9 * site.scale), 10 * site.scale
    near = max(0.55 * x, x - 90)  # it keeps to its line till here: that goes clear of the others and of their names
    return [(0, 0, 0.8), (0.3 * x, 7, 1), (0.7 * near, 3, 1.05), (near, 5, 1.05), (mix(near, x, 0.55), mix(5, up + h, 0.6), 1.05),
            (max(0.9 * x, x - 8), up + 3, 0.9),
            (x, up, 0.7, ANSWERED), (x, up, 2), (gap, 0, 4)]


def _tick(site: Site, path: Path, waits: Waits) -> list[Form]:
    hit, stop, bubble = waits[0][0], waits[0][1] - 0.32, site.mark is not None
    x, y = mark_of(site)
    bx, by = site.line.rows[-1][:2]

    def mark(t: float, brush: Brush) -> list[Square]:
        fall = max(0.0, (t - hit) / 0.8)
        # Its own mark is there to be seen all along; one a bubble has comes out of that just before.
        built = clamp((t - hit + 0.34) / 0.22) if bubble else clamp((t + 0.1) / 0.4)
        if fall >= 1 or built <= 0:
            return []
        mx, my = brush.spot((bx + x, by + y), 1.0)
        home = brush.spot((bx + x, by + y + 14) if bubble else (bx, by), 1.0)
        return stamp("mark-ask", mx, my + 1.5 * math.sin(t * 4) * brush.scale, ASK_SIGN if bubble else ASKS, built=built, home=lambda i: home, fall=fall,
                     ratio=brush.ratio, scale=brush.scale, more=-0.6)

    def up(t: float) -> float:
        if bubble:
            return -9 - 24 * clamp((t - hit - DROPS) / 0.16) ** 2
        return 5 * abs(math.sin(math.pi * clamp((t - hit - 0.75) / 0.3))) - 9

    return [Form(paint=mark), Form("mark-tick", hit, hit + DROPS + 0.16 if bubble else stop, "in", 0.5, 0.32, at=hit + 0.05, up=up, flip=False)]


def _relieved(q: Held, h: Heard, listener: bool, now: float) -> None:
    """It wonders till your answer is there, then nods twice and is glad."""
    if h.flow is None or not listener:
        return
    t, side = now - h.flow.lands, -1 if h.whence[0] > 0 else 1
    asks = rise(0, 0.2, now - h.flow.start) * (1 - rise(0, 0.15, t))
    q.be("wonder", asks)
    q.tilt += side * 9 * asks
    q.look(0.4 * h.whence[0], -0.8, max(asks, between(-0.1, 0.05, 0.4, 0.6, t)))
    q.be("startled", 0.5 * between(-0.05, 0, 0.1, 0.25, t))
    for at in (0.80, 1.10):
        down = between(at, at + 0.1, at + 0.13, at + 0.27, t)
        q.y, q.ly, q.tall = q.y + 0.16 * down, q.ly + 0.9 * down, q.tall - 0.05 * down
    q.be("glad", between(0.4, 0.55, 2.4, 2.8, t))


# --- your OK: the bar goes up --------------------------------------------------------------------------------------------

BEFORE = 24.0  # pixels: how far from its rim the bar stands


def _held_up(gap: float, site: Site) -> Sequence[Point]:
    """Up to the bar, a moment there, and through."""
    at = max(0.3 * gap, gap - (math.hypot(*site.mark) - site.rb if site.mark is not None else BEFORE))
    stop = max(0.2 * gap, at - 10)
    near = max(0.75 * stop, stop - 14)  # so that it comes right up to it
    return [(0, 0, 0.8), (0.3 * stop, 10, 1), (0.6 * stop, 14, 1.1), (near, 2, 0.6), (stop, 0, 0.12, 0.34), (min(gap, stop + 14), 0, 0.8), (gap, 0, 1.2)]


def _bar(site: Site, path: Path, waits: Waits) -> list[Form]:
    up, long = waits[0][0] + 0.12, site.line.long
    s = max(site.ra, long - (math.hypot(*site.mark) if site.mark is not None else site.rb + BEFORE))
    x0, y0, dx, dy, *_ = site.line.at(s)
    side, gone = 1 if dx < 0 else -1, path.seconds + 0.25
    x0 -= side * 14 * site.scale * abs(dy)  # across a way that is upright, at the end of one that is level

    def bar(t: float, brush: Brush) -> list[Square]:
        f, off, k = clamp((t + 0.15) / 0.4), clamp((t - gone) / 0.3), brush.scale
        if off >= 1:
            return []
        x, y = brush.spot((x0, y0), s / long)
        y += 14 * k
        angle = mix(0, 82, back((t - up) / 0.42)) + 2.4 * wag(t - up - 0.42, 3, 5)
        turn = -math.radians(whole(angle / 6) * 6)
        out = [Square(x, y - 3 * k * i, 3 * k, tone(POST, 3 if i == 4 else 2 if i else 1)) for i in range(5) if off <= i / 5 <= f]
        cos, sin = math.cos(turn), math.sin(turn)
        for i in range(9):
            if not (off < 1 - i / 9 and i / 9 <= f * 1.4 - 0.4):
                continue
            far = 3.2 * (i + 1)
            for across in (-1.55, 1.55):
                ink = tone(BAR, 2) if i // 2 % 2 else tone(CREAM, 4 if across < 0 else 3)
                out.append(Square(x + side * (cos * far - sin * across) * k, y + (sin * far + cos * across - 12) * k, 3.3 * k, ink))
        return out

    return [Form(paint=bar)]


def _off(q: Held, t: float, x: float) -> None:
    """Let go: a dash away from you, and back to work."""
    away = -1 if x > 0 else 1
    q.tall -= 0.15 * between(0, 0.08, 0.1, 0.2, t)
    dash = between(0.12, 0.26, 0.6, 1.15, t)
    q.x += away * 0.85 * dash
    q.tilt += away * 12 * between(0.08, 0.24, 0.45, 0.85, t)
    q.be("woken", between(0, 0.1, 1.6, 2.2, t))
    q.be("glad", between(0.5, 0.7, 1.6, 2.0, t))


# --- thanks: small hearts -------------------------------------------------------------------------------------------------

THANKED = 2.35  # seconds
HEARTS = ((-25, -17, 0.0), (24, -20, 0.10), (-10, -38, 0.2), (13, -42, 0.3), (-34, 3, 0.36), (34, 0, 0.42))  # where from its middle, when


def _over_it(gap: float, site: Site) -> Sequence[Point]:
    (x, up), g = site.beside(0, -site.hat - 14 * site.scale), gap
    return [(0, 0, 0.8), (0.2 * g, 16, 1), (0.42 * g, 6, 1), (0.6 * g, 24, 1), (mix(0.6 * g, x, 0.6), up + 12, 1.1), (x, up, 0.5, THANKED), (x, up, 2),
            (gap, 0, 4)]


def _hearts(site: Site, path: Path, waits: Waits) -> list[Form]:
    there, (bx, by) = waits[0][0], site.line.rows[-1][:2]
    wide = max(1.0, site.rb / 14)

    def hearts(t: float, brush: Brush) -> list[Square]:
        out: list[Square] = []
        home, k = brush.at(there), brush.scale
        for i, (x, y, late) in enumerate(HEARTS):
            s = t - there - late
            if s <= 0:
                continue
            u, fall = back(s / 0.3), clamp((s - 1.2) / 0.7)
            hx, hy = brush.spot((bx, by), 1.0)
            hx += (x * wide * (0.5 + 0.5 * u) + 2 * math.sin(s * 4 + i)) * k
            hy += (y * wide * (0.4 + 0.6 * u) - 5 * s) * k
            out += stamp("heart", hx, hy, CREAM if i % 3 == 2 else ROSE, built=clamp(s / 0.3), home=lambda i: home, fall=fall,
                         ratio=brush.ratio, scale=k)
        return out

    return [Form(start=there, stop=99.0, end="in", rise=0.3, hides=True), Form(paint=hearts)]


def _pleased(q: Held, t: float, x: float) -> None:
    """It smiles, sways, and hops twice."""
    t += 0.3
    q.be("glad", between(0.05, 0.2, 2.4, 2.8, t))
    q.tilt += 8 * math.sin(TAU * 1.1 * t) * between(0, 0.3, 1.8, 2.3, t)
    q.hop(t - 0.1, 0.4, 0.34)
    q.hop(t - 0.8, 0.25, 0.28)
    q.toss(t - 0.2, 0.4, 0.4)


# --- to several at once: one firework --------------------------------------------------------------------------------------


def _by_the_burst(gap: float, site: Site) -> Sequence[Point]:
    """All of them run the same way to where it opens, whatever their own link is; from there each to its own."""
    (ax, ay), (bx, by), line = site.line.rows[0][:2], site.line.rows[-1][:2], site.line
    ox, oy = site.mark or (0.0, -site.hat - 40)
    ox, oy, out = bx + ox, by + oy, []
    for u, high, pace in ((0.0, 0, 0.7), (0.3, 12, 1), (0.7, 10, 1.05)):
        s, up = placed(line, mix(ax, ox, u), mix(ay, oy, u) - high)
        out.append((s - site.ra, up, pace))
    s, up = placed(line, ox, oy)
    x = s - site.ra
    return [*out, (x, up, 0.5, 0.10), (mix(x, gap, 0.3), up + 12, 0.8), (mix(x, gap, 0.7), 0.3 * up + 10, 1), (gap, 0, 1.1)]


def _opens(x: float, up: float, site: Site) -> Now:
    """It opens where it bursts."""
    (bx, by), (mx, my) = site.line.rows[-1][:2], site.mark or (0.0, -site.hat - 40)
    s, high = placed(site.line, bx + mx, by + my)
    near = 1 - smooth((abs(site.ra + x - s) + abs(up - high)) / 32)
    return Now(0.95, 0.62 * near, 0.7 * near)


def _firework(site: Site, path: Path, waits: Waits) -> list[Form]:
    opens, (bx, by), (mx, my) = waits[0][0], site.line.rows[-1][:2], site.mark or (0.0, -site.hat - 40)
    share = clamp(placed(site.line, bx + mx, by + my)[0] / site.line.long)

    def sparks(t: float, brush: Brush) -> list[Square]:
        out, k = [], brush.scale
        if not opens < t < opens + 1:
            return out
        x, y = brush.spot((bx + mx, by + my), share)
        for i in range(26):
            a, g = i / 26 * TAU + 0.3 * chance(i), chance(i * 3 + 1)
            u = (t - opens - 0.05 - 0.06 * g) / (0.55 + 0.3 * g)
            if 0 < u < 1:
                far = (24 if i % 2 else 40) * (1 - (1 - u) ** 2.4) * k
                out.append(Square(x + math.cos(a) * far, y + math.sin(a) * far + 12 * u * u * k, SIDE * k * ((1 - u) / 0.3 if u > 0.7 else 1),
                                  tone(CREAM if i % 4 else SPARK, 4 if u < 0.4 else 2)))
        return out

    return [Form(paint=sparks)]


CLEAR = 46.0  # pixels: how far from any head it opens, where there is room


def burst_spot(you: Spot, heads: Sequence[tuple[float, float, float]]) -> Spot:
    """Where one word to several opens: in the middle of them (x, y, radius), as far towards you as no head is in the way."""
    x, y = sum(h[0] for h in heads) / len(heads), sum(h[1] for h in heads) / len(heads)
    best, most = (x, y), -math.inf
    for step in range(9):
        spot = mix(x, you[0], step / 12), mix(y, you[1], step / 12)
        room = min(math.dist(spot, h[:2]) - h[2] for h in heads)
        if room > most + 1:
            best, most = spot, room
        if room >= CLEAR:
            break
    return best


def _all_leap(q: Held, t: float, x: float) -> None:
    q.hop(t, 0.5, 0.36)
    q.toss(t - 0.12, 0.4, 0.42)
    q.hop(t - 0.62, 0.2, 0.24)
    q.be("glad", between(0.05, 0.2, 1.7, 2.1, t))


# --- all of them -----------------------------------------------------------------------------------------------------------


def _none(gap: float) -> Sequence[Point]:
    return []


OWN = {
    "own.ring": Kind("unwind", "splash", 0.34, (0.6, 0.6), 250, _looping, lambda u, pace: Now(1.12), like="own"),
    "own.answer": Kind("wind", "in", 0.3, (0.36, 0.36), 300, _none, aimed=_to_the_mark, forms=_tick, like="own", there=0),
    "own.ok": Kind("wind", "dive", 0.3, (0.5, 0.5), 300, _none, aimed=_held_up, forms=_bar, like="own"),
    "own.thanks": Kind("wind", "in", 0.3, (0.3, 0.3), 235, _none, lambda u, pace: Now(1.15), aimed=_over_it, forms=_hearts, like="own", there=0),
    # the first of them has the sparks, the others only their share
    "own.many": Kind("from within", "dive", 0.32, (0.3, 0.3), 250, _none, aimed=_by_the_burst, forms=_firework, like="own", where=_opens),
    "own.many.too": Kind("from within", "dive", 0.32, (0.3, 0.3), 250, _none, aimed=_by_the_burst, like="own", where=_opens),
}
assert HAT > 0

reacts.WHOLE["own.answer"] = _relieved
reacts.THEN.update({"own.ok": _off, "own.thanks": _pleased, "own.many": _all_leap, "own.many.too": _all_leap})


def way_of(said: Spoken | None, occasions: bool) -> tuple[str, Kind]:
    """How a message of yours goes. occasions: those are shown too, else each is the everyday one."""
    name = f"own.{said.own}" if occasions and said is not None and said.own else "own.ring"
    if name == "own.many" and said is not None and said.nth:
        name = "own.many.too"
    return name, OWN[name]
