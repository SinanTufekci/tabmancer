"""docs/banner.svg: the banner of the README and the GitHub profile, 1720x340 (the height of a row of the profile's
two-column project table at full width), a loop of 27.5 seconds. Bit comes flying from far away on its jetpack, lands,
goes through what it does on its floor, and is off again: a figure eight in the air with its flames' line behind it, and
away. Beside it the Sessions list (Claude Code, Antigravity and Codex), a team in Space with its messages and yours, and
14 days of tokens.

Bit is the window's own (desktop/bitfine.py, moved by desktop/bitpet.py's Life and bitbody.py), as vectors
(bit_vectors.py); the heads are Space's (desktop/faces.py), your message its squares (desktop/spacepixels.py). An SVG that
GitHub shows as a picture: no script, no font or file from outside. Where less motion is asked for: a still picture.

usage: uv run python scripts/banner_svg.py [out.svg]   (needs the desktop extra)"""

from __future__ import annotations

import itertools
import math
import os
import random
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import bit_vectors
from bit_vectors import Clock, Pen, Seen, moved, num, row
from PySide6.QtCore import QPointF

from tabmancer import bitart
from tabmancer.desktop import bitair, bitfine, bitpet, faces, look, spacepixels
from tabmancer.desktop.bitacts import ease, eyes, hang
from tabmancer.desktop.bitbody import Body
from tabmancer.desktop.graphspace import TINTS
from tabmancer.desktop.paint import mixed
from tabmancer.desktop.statshues import FILLS

W, H = 1720, 340
MONO = "ui-monospace, 'Cascadia Mono', 'SF Mono', Menlo, Consolas, monospace"
SANS = "'Segoe UI', system-ui, -apple-system, 'Helvetica Neue', Arial, sans-serif"
ACCENT = (217, 119, 87)
FPS = 30
FRAMES = 825  # 27.5 seconds
K = 4.0  # how many times as large as in the window Bit is, near
HOME_X, LEDGE_Y = 198.0, 268.0
MIDDLE = 82.0  # from its feet's middle up to its own, at K
STILL = 4.1  # the second that stands for the whole where nothing may move: it waves
TEAM = TINTS[0]
LONE = TINTS[1]


# --- Bit's 27.5 seconds ---------------------------------------------------------------------------------------------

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


STAGE = LEDGE_Y - MIDDLE
COMES: list[Spot] = [(0.0, 34, 40, 0.10), (0.55, 92, 74, 0.26), (1.1, 196, 112, 0.50), (1.65, 268, 98, 0.74), (2.2, 226, 128, 0.94),
                     (2.93, HOME_X, STAGE, 1.0)]
LANDS, OFF, GONE = 2.93, 20.2, 26.7


def goes() -> list[Spot]:
    """Off the floor, once round a figure eight, and away into the distance."""
    middle, wide, tall, start, long = (212.0, 122.0), 104.0, 44.0, 21.5, 3.6
    eight = [(start + long * n / 16, middle[0] + wide * math.sin(math.tau * n / 16), middle[1] + tall * math.sin(2 * math.tau * n / 16),
              0.50 - 0.04 * n / 16) for n in range(17)]
    return [(OFF, HOME_X, STAGE, 1.0), (OFF + 0.35, HOME_X - 2, STAGE - 16, 0.97), (OFF + 0.85, 168, 126, 0.70), *eight,
            (start + long + 0.45, 292, 128, 0.36), (GONE - 0.35, 356, 70, 0.17), (GONE, 392, 38, 0.08)]


# what it does between, by its life's own moves: (seconds after it landed, the move, for how long, more)
ACTS = [(0.5, "wave", 1.6, {}), (2.75, "walk", 0.75, {"way": 1}), (3.75, "work", 3.0, {}), (6.8, "think", 1.6, {}), (8.45, "idea", 2.07, {}),
        (10.55, "cheer", 1.75, {"jumps": 2, "eyes": "happy"}), (12.5, "walk", 0.75, {"way": -1}), (13.6, "dance", 2.3, {"eyes": "happy"}),
        (16.0, "look", 1.1, {"eyes": "up"})]


def in_air(spots: list[Spot], t: float, before: float) -> tuple[bitfine.Fine, list, float]:
    """How it holds itself on a way at a moment, and how hard its rockets push."""
    (x0, _, s0), (x1, _, s1) = way(spots, t - 0.05), way(spots, t + 0.05)
    lean = bitair.within((x1 - x0) / 0.1 / (0.5 * (s0 + s1)) * 0.055, 21)
    b = SimpleNamespace(waiting=False, direction=1 if lean >= 0 else -1, beat=round(before * FPS), hover_spin=0)
    pose = replace(bitair.cruise(b, lean, t), lids=eyes("happy"))
    return pose, b, 1.12


def performance() -> list[Step]:
    """Every frame of it."""
    out = [Step(Seen(bitfine.Fine(), shown=False)) for _ in range(FRAMES)]
    body = Body()
    comes_down = LANDS - 0.55
    for i in range(round(LANDS * FPS)):
        t = i / FPS
        x, y, size = way(COMES, t)
        pose, b, push = in_air(COMES, t, t)
        if t > comes_down:
            b.direction = -1
            pose, push = bitair.brake(b, (t - comes_down) / (LANDS - comes_down)), 0.98
        elif 0.5 < t < 1.5:
            pose = replace(pose, eyes="star", lids=None)
        seen, marks = follow(body, pose)
        out[i] = Step(Seen(seen, marks, push, False), x, y, size, min(1.0, t / 0.25))

    life = bitpet.Life(random.Random(3))
    life.set_ledges((bitpet.Ledge("floor", 16.0, 0.0, 200.0),))
    life.put_on("floor", 0.3)
    life.rest()
    life.body, life.land_bounce, life.land_impact = body, bitpet.LAND_FRAMES, 1.0
    from_x, todo = life.x, list(ACTS)
    first, last = round(LANDS * FPS), round((OFF - 0.55) * FPS)
    x = HOME_X
    for i in range(first, last):
        while todo and LANDS + todo[0][0] <= i / FPS:
            _, name, long, more = todo.pop(0)
            life.start(name, round(long * FPS))
            if "way" in more:
                life.heading = (float(more["way"]), 0.0)
                life.face(more["way"])
            if "eyes" in more:
                life.look(more["eyes"], round(long * FPS))
            life.jumps_left = more.get("jumps", 0)
        life.advance(260.0, 60.0)
        life.fx_events = []
        frame = life.picture(ACCENT)
        x = HOME_X + (life.seen() - from_x) * bitpet.OCTANT * K
        out[i] = Step(Seen(bitfine.fine(frame.pose), frame.effects), x, STAGE, 1.0, 1.0)

    spots = [(t, sx + (x - HOME_X) * (1 - ease((t - OFF) / 1.3)), y, size) for t, sx, y, size in goes()]
    for i in range(last, round(GONE * FPS)):
        t = i / FPS
        b = SimpleNamespace(waiting=False, direction=1, beat=i)
        if t < OFF:
            k = (t - OFF + 0.55) / 0.55
            made = bitair.crouch(b, k)
            seen, _ = follow(body, made.pose)
            out[i] = Step(Seen(seen, made.effects, 0.75 + 0.3 * k if k > 0.25 else 0.0), x, STAGE, 1.0, 1.0)
            continue
        at_x, y, size = way(spots, t)
        pose, b, push = in_air(spots, t, t)
        marks = []
        if t < OFF + 0.6:
            pose = replace(pose, lids=eyes("focused"), look=(1.0, -2.6), left=hang(16), right=hang(16))
        elif 21.6 < t < 25.0:
            marks = bitair.glitter(b, t)
            if math.sin(math.tau * (t - 21.5) / 3.6) > 0.75:
                pose = replace(pose, eyes="star", lids=None)
        seen, _ = follow(body, pose)
        out[i] = Step(Seen(seen, marks, push, t < OFF + 0.12), at_x, y, size, min(1.0, (GONE - t) / 0.45))
    return out


def follow(body: Body, pose: bitfine.Fine) -> tuple[bitfine.Fine, list]:
    """The pose a frame on, each part after its own fashion (bitbody)."""
    pose = bitart.themed(pose, ACCENT)
    if body.now:
        body.step(pose, quick=1.15, hard=("lift",))
    else:
        body.snap(pose)
    return bitfine.fine(body.show(pose)), []


def trail(steps: list[Step], clock: Clock) -> str:
    """The line its two flames leave in the air: hot, and cooling behind it."""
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
        tones = ";".join(["#ffe08a", "#ffe08a", "#ffd070", "#ff8a3c", "#c8402c", "#c8402c"][:n])
        thin = ";".join(num(v, 1) for v in (wide, wide, wide, wide * 0.7, wide * 0.25, wide * 0.25)[:n])
        out.append(f'<path d="{line}" opacity="0"><animate attributeName="opacity" values="{shown}" keyTimes="{when}" {clock.tail()}/>'
                   f'<animate attributeName="stroke" values="{tones}" keyTimes="{when}" {clock.tail()}/>'
                   f'<animate attributeName="stroke-width" values="{thin}" keyTimes="{when}" {clock.tail()}/></path>')
    return f'<g fill="none" stroke-linejoin="round">{"".join(out)}</g>'


def bit(steps: list[Step]) -> tuple[str, str, str]:
    """(gradients, Bit moving, Bit still)."""
    clock = Clock(len(steps), FPS)
    defs, inner = bit_vectors.film([s.seen for s in steps], FPS)

    def placed(inner: str, some: list[Step], clock: Clock) -> str:
        made = f'<g transform="translate(0 {num(MIDDLE)})scale({num(K)})">{inner}</g>'
        made = moved(clock, made, "scale", [(s.size, s.size) for s in some], 0.004)
        return moved(clock, made, "translate", [(s.x, s.y) for s in some], 0.4)

    made = placed(inner, steps, clock)
    fades = clock.animate("opacity", [(s.clear,) for s in steps], 0.03, lambda v: num(v[0]))
    one = steps[round(STILL * FPS)]
    more, stands = bit_vectors.film([one.seen], FPS, "s")
    return defs + more, trail(steps, clock) + f'<g opacity="0">{fades}{made}</g>', placed(stands, [one], Clock(1, FPS))


# --- the sessions ---------------------------------------------------------------------------------------------------

def head_shape(cli: str, x: float, y: float, r: float, colour: str) -> str:
    """A CLI's shape: round, square, six-sided."""
    verbs, points = bit_vectors.verbs_of(faces.shape(cli))
    return f'<path transform="translate({num(x)} {num(y)})scale({num(r)})" d="{bit_vectors.words_of(verbs, tuple(points), True)}" fill="{colour}"/>'


def sessions(px: int, py: int, pw: int, ph: int) -> str:
    rows = [
        ("claude", "web-app", "Fix the login redirect loop", "waiting for you", look.RED, "dot"),
        ("agy", "api-server", "Rate limiting for the public API", "working", look.BLUE, "arc"),
        ("team", "shop", "Checkout sprint · 4 members", "2 working", look.BLUE, "arc"),
        ("codex", "pcb-router", "Route the power plane, 4 layers", "limit · 20:00", look.AMBER, "◐"),
        ("claude", "docs-site", "Rewrite the getting-started guide", "done", "#7d8590", "✓"),
    ]
    lines = []
    for i, (cli, project, title, words, colour, glyph) in enumerate(rows):
        y, sx = py + 102 + i * 37, px + 656
        if i == 1:
            lines.append(f'<rect x="{px + 14}" y="{y - 24}" width="{pw - 28}" height="34" rx="3" fill="#d97757" fill-opacity=".14"/>'
                         f'<rect x="{px + 14}" y="{y - 24}" width="3" height="34" fill="#d97757"/>')
        if cli == "team":
            lines.append("".join(head_shape(one, px + 31 + n * 6, y - 5, 4.6, tone) for n, (one, tone) in
                                 enumerate((("claude", "#2f7a70"), ("agy", "#3e9a8d"), ("codex", TEAM)))))
            name = 53
        else:
            lines.append(head_shape(cli, px + 32, y - 5, 5.6, "#8f8f98"))
            name = 45
        lines.append(f'<text x="{px + name}" y="{y - 1}" fill="#9aa3ad" font-size="12.5">{cli}</text>')
        if glyph == "dot":
            point = f'<circle cx="{sx + 5}" cy="{y - 5}" r="4.6" fill="{colour}"'
            mark = either(f'{point}><animate attributeName="opacity" values="1;.35;1" dur="2.4s" repeatCount="indefinite"/></circle>', f"{point}/>")
        elif glyph == "arc":
            arc = (f'<circle r="5.5" fill="none" stroke="{colour}" stroke-opacity=".22" stroke-width="1.8"/><path d="M0-5.5A5.5 5.5 0 0 1 '
                   f'5.5 0" fill="none" stroke="{colour}" stroke-width="2" stroke-linecap="round"/>')
            turns = ('<animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="1.4s" repeatCount="indefinite"/>')
            mark = f'<g transform="translate({sx + 5} {y - 5})">{either(f"<g>{arc}{turns}</g>", arc)}</g>'
        else:
            mark = f'<text x="{sx}" y="{y}" fill="{colour}" font-size="15">{glyph}</text>'
        lines.append(f'<text x="{px + 110}" y="{y}" fill="#e6e3dd" font-size="15" font-weight="600">{project}</text>'
                     f'<text x="{px + 232}" y="{y}" fill="#9aa3ad" font-size="15">{title}</text>'
                     f'{mark}<text x="{sx + 18}" y="{y}" fill="{colour}" font-size="14.5">{words}</text>')
    heads = "".join(f'<text x="{px + x}" y="{py + 67}" font-size="11.5" font-weight="600" letter-spacing="1.4" fill="#6e7681">{words}</text>'
                    for x, words in ((26, "CLI"), (110, "PROJECT"), (232, "SESSION"), (656, "STATUS")))
    return f'''{panel(px, py, pw, ph)}
<path d="M{px} {py + 44}V{py + 4}a4 4 0 0 1 4-4H{px + pw - 4}a4 4 0 0 1 4 4V{py + 44}Z" fill="#19191d"/>
<path d="M{px} {py + 44}H{px + pw}" stroke="#fff" stroke-opacity=".07"/>
<g font-family="{MONO}">
<text x="{px + 24}" y="{py + 28}" font-size="16" font-weight="700" fill="#e6e3dd"><tspan fill="#d97757">◆</tspan> tabmancer</text>
<text x="{px + 166}" y="{py + 28}" font-size="13.5" fill="#8b949e">3 open · 13 sessions</text>
<text x="{px + 522}" y="{py + 28}" font-size="13" fill="#8b949e">5h</text>
<rect x="{px + 546}" y="{py + 18}" width="78" height="9" rx="2" fill="#2a2a31"/><rect x="{px + 546}" y="{py + 18}" width="28" height="9" rx="2" fill="{look.GREEN}"/>
<text x="{px + 632}" y="{py + 28}" font-size="13" fill="{look.GREEN}">36%</text>
<circle cx="{px + 754}" cy="{py + 23}" r="4.2" fill="{look.GREEN}"><animate attributeName="opacity" values="1;.35;1" dur="2.6s" repeatCount="indefinite"/></circle>
<text x="{px + 766}" y="{py + 28}" font-size="13.5" fill="#8b949e">live</text>
{heads}{"".join(lines)}
</g>'''


def panel(x: int, y: int, w: int, h: int) -> str:
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="{look.CARD}" stroke="#fff" stroke-opacity=".08"/>'


# --- the team, in Space -----------------------------------------------------------------------------------------------

SPACE = 13.75  # seconds: twice in the banner's loop
R = 15.0


@dataclass
class Head:
    name: str
    cli: str
    x: float
    y: float
    state: str
    tint: str = TEAM
    lead: bool = False


@dataclass
class Message:
    a: str
    b: str
    at: float
    long: float
    letter: bool = False


SENT = [Message("lead", "api", 0.6, 1.0), Message("api", "lead", 3.2, 1.0), Message("lead", "ui", 4.7, 1.0), Message("docs", "lead", 6.4, 1.3, True),
        Message("ui", "qa", 8.3, 0.9), Message("qa", "lead", 12.0, 1.0)]
YOURS = 9.9  # when your own message leaves
POINT = f'<circle r="7" fill="{look.GROUND}" stroke="#fff" stroke-opacity=".9" stroke-width="1.8"/><circle r="3.2" fill="#fff"/>'  # you


def pictured(draw) -> str:
    """What faces.py draws, as it stands."""
    pen = Pen({})
    draw(pen)
    return "".join(bit_vectors.still(s) for s in pen.shapes)


def either(moving: str, stands: str) -> str:
    """What moves; and what is there instead where nothing may, or can (a program that knows no SMIL shows that too)."""
    return f'<g class="moving">{moving}</g><g class="still"><set attributeName="display" to="none"/>{stands}</g>'


def on_off(clock: Clock, inner: str, times: list[tuple[float, float]], other: bool = False) -> str:
    """Seen from one second to another (other: but then)."""
    seen = [any(a <= i / FPS < b for a, b in times) != other for i in range(clock.frames)]
    said = ["visible" if one else "hidden" for one in seen]
    return f'<g visibility="{said[0]}">{clock.steps("visibility", said)}{inner}</g>' if len(set(said)) > 1 else inner if seen[0] else ""


def stands_there(head: Head) -> str:
    """A head with the eyes of its state."""
    at = QPointF(0, 0)
    return (pictured(lambda p: faces.head(p, at, R, head.cli, head.tint, head.state, lead=head.lead))
            + pictured(lambda p: faces.eyes(p, at, R, head.state)))


def face(head: Head, heads: dict[str, Head], clock: Clock) -> str:
    """A head, its eyes after what it does, on what comes to it, and glad as it is there."""
    at = QPointF(0, 0)
    out = pictured(lambda p: faces.head(p, at, R, head.cli, head.tint, head.state, lead=head.lead))
    plate = pictured(lambda p: (p.setPen(faces.NO), p.setBrush(faces.tinted(faces.FACE, 255)),
                                p.drawRoundedRect(faces.QRectF(-0.70 * R, -0.46 * R, 1.40 * R, 0.86 * R), 0.36 * R, 0.36 * R)))
    comes = [(m.at + m.long, heads[m.a]) for m in SENT if m.b == head.name]
    glad = [(t, t + 1.0) for t, _ in comes]
    looks = [(t - 1.0, t, math.atan2(other.y - head.y, other.x - head.x)) for t, other in comes]
    if head.name == "lead":
        lands = YOURS + spacepixels.MEETS
        glad.append((lands, lands + 1.1))
        looks.append((YOURS + 0.6, lands, -math.pi / 2))
    gaze, wide = [], []
    for i in range(clock.frames):
        t = i / FPS
        coming = next((a for start, end, a in looks if start <= t < end), None)
        if coming is not None:
            spot = math.cos(coming) * 0.16 * R, math.sin(coming) * 0.14 * R
        elif head.state == "working" and t < SPACE - 0.3:
            dx, dy = faces.looking(head.name, t)
            spot = dx * 0.15 * R, dy * 0.12 * R
        else:
            spot = 0.0, 0.0
        gaze.append(spot)
        wide.append((1.0, max(0.12, faces.openness(head.name, t)) if 0.3 < t < SPACE - 0.3 else 1.0))
    open_ = [(a, b) for a, b, _ in looks]
    own = head.state
    pair = "".join(f'<ellipse cx="{num(side * 0.31 * R)}" rx="{num(0.15 * R)}" ry="{num(0.19 * R)}" fill="{faces.EYE}"/>' for side in (-1, 1))
    pair = f'<g transform="translate(0 {num(-0.03 * R)})">{moved(clock, pair, "scale", wide, 0.08)}</g>'
    pair = moved(clock, pair, "translate", gaze, 0.12)
    arches = pictured(lambda p: faces.eyes(p, at, R, own, gaze=(0, 0, 1.0), smile=1.0))
    if own == "working":
        out += plate + on_off(clock, pair, glad, other=True)
    else:  # its own eyes, till something comes
        stands = pictured(lambda p: faces.eyes(p, at, R, own))
        out += on_off(clock, stands, open_ + glad, other=True) + on_off(clock, plate + pair, open_)
    out += on_off(clock, arches, glad)
    hops = []
    for i in range(clock.frames):
        t = i / FPS
        size = (1.0, 1.0)
        for start, _ in glad:
            felt = spacepixels.felt(t - start + spacepixels.MEETS) if t >= start else spacepixels.Felt()
            if felt != spacepixels.Felt():
                size = felt.big * felt.wide, felt.big * felt.tall
        hops.append(size)
    return f'<g transform="translate({num(head.x)} {num(head.y)})">{moved(clock, out, "scale", hops, 0.012)}</g>'


def wire(a: Head, b: Head, bend: float = 0.0) -> tuple[str, float]:
    """The way between two, from edge to edge, bent aside; and how long it is."""
    far = math.dist((a.x, a.y), (b.x, b.y))
    ux, uy = (b.x - a.x) / far, (b.y - a.y) / far
    x0, y0, x1, y1 = a.x + ux * (R + 3), a.y + uy * (R + 3), b.x - ux * (R + 3), b.y - uy * (R + 3)
    cx, cy = (x0 + x1) / 2 - uy * bend, (y0 + y1) / 2 + ux * bend
    spots = [((1 - u) ** 2 * x0 + 2 * u * (1 - u) * cx + u * u * x1, (1 - u) ** 2 * y0 + 2 * u * (1 - u) * cy + u * u * y1)
             for u in (n / 40 for n in range(41))]
    return (f"M{row((x0, y0), 1)}Q{row((cx, cy), 1)} {row((x1, y1), 1)}", sum(math.dist(p, q) for p, q in itertools.pairwise(spots)))


BENDS = {("lead", "api"): 7, ("lead", "ui"): -7, ("ui", "qa"): 8, ("lead", "qa"): 6}


def flight(m: Message, heads: dict[str, Head], clock: Clock) -> str:
    """A message on its way: a bright line that runs along it, a white point at its head, a letter between two teams."""
    a, b = heads[m.a], heads[m.b]
    bend = BENDS.get((m.a, m.b)) or -BENDS.get((m.b, m.a), 0) or 9
    path, long = wire(a, b, bend)
    into = b.tint
    start, end, over = m.at / SPACE, (m.at + m.long) / SPACE, (m.at + m.long + 0.3) / SPACE
    when = ";".join(num(v, 4) for v in (0, start, end, over, 1))
    out = ""
    for tail, wide, tone, clear in ((0.42, 3.4, a.tint, 0.4), (0.30, 1.9, a.tint, 0.8), (0.16, 1.5, "#ffffff", 0.95)):
        dash = tail * long
        ways = ";".join(num(v, 1) for v in (dash, dash, dash - long, -long, -long))
        out += (f'<path d="{path}" fill="none" stroke="{tone}" stroke-width="{wide}" stroke-opacity="{clear}" '
                f'stroke-dasharray="{num(dash, 1)} {num(long * 2, 1)}" stroke-dashoffset="{num(dash, 1)}"><animate attributeName="stroke-dashoffset" '
                f'values="{ways}" keyTimes="{when}" {clock.tail()}/></path>')
    tip = '<circle r="2.1" fill="#fff"/>'
    if m.letter:
        ink = mixed(a.tint, look.GROUND, 0.25).name()
        tip = (f'<rect x="-6.5" y="-4.6" width="13" height="9.2" rx="1.4" fill="{mixed(a.tint, "#ffffff", 0.72).name()}" stroke="{look.CARD}"/>'
               f'<path d="M-5.3-2.9L0 1L5.3-2.9" fill="none" stroke="{ink}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>')
        bridge = (f'<path d="{path}" fill="none" stroke="{mixed(a.tint, into, 0.5).name()}" stroke-opacity=".55" stroke-width="1.2" '
                  'stroke-dasharray="3 4.5" stroke-linecap="round"/>')
        out = on_off(clock, bridge, [(m.at - 0.25, m.at + m.long + 0.5)]) + out
    go = (f'<animateMotion path="{path}" keyPoints="0;0;1;1" keyTimes="{";".join(num(v, 4) for v in (0, start, end, 1))}" calcMode="linear" '
          f'{clock.tail()}/>')
    return out + on_off(clock, f"<g>{go}{tip}</g>", [(m.at, m.at + m.long)])


def yours(you: Head, lead: Head, clock: Clock) -> str:
    """Your own message: your point goes to pieces, they put a heart together over the lead's head, it drops in."""
    cell, picture = 4.0, spacepixels.HEART
    over, into = (lead.x, lead.y - R - 25), (lead.x, lead.y - 2)
    films = [spacepixels.squares(i / FPS - YOURS, picture, 5, (you.x, you.y), over, into, cell=cell) for i in range(clock.frames)]
    count = max(len(film) for film in films)
    out = ""
    for n in range(count):
        ways = bit_vectors.held([(film[n].x, film[n].y) if film else None for film in films])
        sizes = bit_vectors.held([(film[n].size / cell,) * 2 if film else None for film in films])
        low = next(film[n].low for film in films if film)
        square = f'<rect x="-2" y="-2" width="4" height="4" fill="{"#c3c8d6" if low else "#fff"}"/>'
        out += moved(clock, moved(clock, square, "scale", sizes, 0.08), "translate", ways, 0.5)
    left = [(spacepixels.yours(max(0.0, i / FPS - YOURS)),) * 2 for i in range(clock.frames)]
    return (f'<g transform="translate({num(you.x)} {num(you.y)})">{moved(clock, POINT, "scale", left, 0.04)}</g>'
            + on_off(clock, out, [(YOURS + 0.03, YOURS + spacepixels.LANDS)]))


def team(rx: int, gy: int, rw: int, gh: int) -> str:
    clock = Clock(round(SPACE * FPS), FPS)
    heads = {h.name: h for h in (
        Head("lead", "claude", rx + 196, gy + 90, "working", lead=True), Head("api", "claude", rx + 72, gy + 62, "working"),
        Head("ui", "agy", rx + 298, gy + 58, "waiting"), Head("qa", "codex", rx + 268, gy + 124, "idle"),
        Head("docs", "agy", rx + 366, gy + 96, "working", LONE))}
    you = Head("you", "", rx + 108, gy + 126, "")
    ties = "".join(f'<path d="{wire(heads[a], heads[b], bend)[0]}" fill="none" stroke="{TEAM}" stroke-opacity=".42" stroke-width="1.5"/>'
                   for (a, b), bend in BENDS.items())
    ties += f'<path d="{wire(you, heads["lead"], 4)[0]}" fill="none" stroke="#fff" stroke-opacity=".2" stroke-width="1.2"/>'
    names = "".join(f'<text x="{num(h.x)}" y="{num(h.y + R + 13)}" fill="{"#e6e3dd" if h.lead else "#b9bfc8"}"'
                    f'{" font-weight=" + chr(34) + "600" + chr(34) if h.lead else ""}>{h.name}</text>' for h in heads.values())
    return f'''{panel(rx, gy, rw, gh)}
<text x="{rx + 20}" y="{gy + 26}" font-family="{SANS}" font-size="12" font-weight="600" letter-spacing="2" fill="#8b949e">TEAMS</text>
<text x="{rx + rw - 20}" y="{gy + 26}" text-anchor="end" font-family="{MONO}" font-size="12" fill="#6e7681"><tspan fill="{TEAM}">shop</tspan> · live</text>
{ties}{either("".join(flight(m, heads, clock) for m in SENT) + "".join(face(h, heads, clock) for h in heads.values()), "".join(
        f'<g transform="translate({num(h.x)} {num(h.y)})">{stands_there(h)}</g>' for h in heads.values()))}
<g font-family="{MONO}" font-size="11.5" text-anchor="middle">{names}<text x="{num(you.x)}" y="{num(you.y + 22)}" fill="#8b949e">you</text></g>
{either(yours(you, heads["lead"], clock), f'<g transform="translate({num(you.x)} {num(you.y)})">{POINT}</g>')}'''


# --- 14 days of tokens ---------------------------------------------------------------------------------------------------

PROJECTS = (("shop", FILLS[TINTS[0]]), ("api-server", FILLS[TINTS[5]]), ("web-app", FILLS[TINTS[1]]), ("docs-site", FILLS[TINTS[4]]))
DAYS = ((), (), (0.4, 0, 0.3), (0.8, 0.4, 0, 0.3), (0.5, 0, 0.7), (0, 0, 0, 0.2), (1.0, 0.8, 0.5), (1.8, 0.4, 0.6, 0.4), (1.1, 0.9, 0.7), (0, 0, 0.6),
        (1.6, 1.3, 0.6, 0.4), (2.4, 0.9, 1.4, 0.5), (1.7, 1.6, 0.8, 0.4), (2.9, 1.3, 1.2, 0.6))


def tokens(rx: int, ty: int, rw: int, th: int) -> str:
    """A colour is a project."""
    cx, cy, cw, ch = rx + 22, ty + 36, rw - 44, 54
    peak, pitch = max(sum(day) for day in DAYS), cw / len(DAYS)
    bars = ""
    for n, day in enumerate(DAYS):
        y = cy + ch
        for amount, (_, colour) in zip(day, PROJECTS, strict=False):
            high = amount / peak * ch
            if high:
                y -= high
                bars += (f'<rect x="{num(cx + n * pitch + 2.5, 1)}" y="{num(y, 1)}" width="{num(pitch - 5, 1)}" '
                         f'height="{num(max(1.5, high - 1.2), 1)}" rx="1" fill="{colour}"/>')
    x, names = rx + 158, ""
    for name, colour in PROJECTS[:3]:
        names += (f'<rect x="{num(x, 1)}" y="{ty + 16}" width="7" height="7" rx="1" fill="{colour}"/>'
                  f'<text x="{num(x + 11, 1)}" y="{ty + 23.5}" fill="#8b949e">{name}</text>')
        x += 22 + len(name) * 6.2
    return f'''{panel(rx, ty, rw, th)}
<text x="{rx + 20}" y="{ty + 24}" font-family="{SANS}" font-size="11.5" font-weight="600" letter-spacing="1.6" fill="#8b949e">TOKENS · 14 DAYS</text>
<g font-family="{MONO}" font-size="10.5">{names}</g>
<text x="{rx + rw - 20}" y="{ty + 24}" text-anchor="end" font-family="{MONO}" font-size="12" fill="#e6e3dd">1.4B</text>
{bars}<path d="M{cx} {cy + ch + 1}H{cx + cw}" stroke="#fff" stroke-opacity=".1"/>'''


def main(out_path: str | Path) -> None:
    defs, moving, stands = bit(performance())
    rx, rw = 1284, 408
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t d">
<title id="t">tabmancer</title>
<desc id="d">Bit, tabmancer's robot, comes flying on its jetpack, lands, waves, works at its laptop, has an idea, cheers and dances, then flies a figure eight and away, over and over; beside it a list of Claude Code, Antigravity and Codex sessions, a team in Space whose members send each other messages, and a chart of 14 days of tokens, a colour a project.</desc>
<style>@media (prefers-reduced-motion:reduce){{.still{{display:inline!important}}.moving{{display:none!important}}}}</style>
<defs><linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0d0e11"/><stop offset="1" stop-color="#08080a"/></linearGradient>
<pattern id="grid" width="36" height="36" patternUnits="userSpaceOnUse"><path d="M36 0H0V36" fill="none" stroke="#fff" stroke-opacity=".022"/></pattern>
<clipPath id="over"><path d="M0 0H420V{num(LEDGE_Y + 1)}H0Z"/></clipPath>
{defs}</defs>
<rect width="{W}" height="{H}" fill="url(#bg)"/><rect width="{W}" height="{H}" fill="url(#grid)"/>
<path d="M42 {num(LEDGE_Y)}H386" stroke="#3a3a44" stroke-width="1.5"/>
<text x="214" y="302" text-anchor="middle" font-family="{SANS}" font-size="11.5" font-weight="600" letter-spacing="2.2" fill="#7d8590">DESKTOP &amp; CLI</text>
<text x="214" y="322" text-anchor="middle" font-family="{MONO}" font-size="12.5" fill="#9aa3ad">Claude Code · Antigravity · Codex</text>
{either(f'<g clip-path="url(#over)">{moving}</g>', stands)}
{sessions(420, 28, 842, 284)}
{team(rx, 28, rw, 166)}
{tokens(rx, 208, rw, 104)}
</svg>
'''
    Path(out_path).write_text(svg, encoding="utf-8", newline="\n")
    print(f"wrote {out_path} ({len(svg.encode()) // 1024} KB, {FRAMES / FPS:g} s; Bit {len(moving) // 1024} KB)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "docs" / "banner.svg")
