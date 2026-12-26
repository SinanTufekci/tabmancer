"""docs/banner.svg: the banner of the README and the GitHub profile, 1720x340 (the height of a row of the profile's
two-column project table at full width), a loop of 27.5 seconds. Bit comes flying from far away on its jetpack, lands,
goes through what it does on its floor, and is off again: a figure eight in the air with its flames' line behind it, and
away. Beside it the Sessions list (Claude Code, Antigravity and Codex), a team in Space with its messages and yours, and
14 days of tokens.

Bit is the window's own (desktop/bitfine.py, moved by desktop/bitpet.py's Life and bitbody.py), as vectors
(bit_vectors.py); the heads are Space's (desktop/faces.py), your message its squares (desktop/spacepixels.py). An SVG that
GitHub shows as a picture: no script, no font or file from outside. Where less motion is asked for: a still picture.

--without-bit: the same without Bit, for a page that has it elsewhere: the name large, and Space in its room, two teams and
a question that you answer.

usage: uv run python scripts/banner_svg.py [out.svg | --without-bit out.svg]   (needs the desktop extra)"""

from __future__ import annotations

import itertools
import math
import os
import random
import re
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import bit_vectors
from bit_stage import FPS, MIDDLE, K, Spot, Step, bit, follow, in_air, way
from bit_vectors import Clock, Pen, Seen, moved, num, row
from PySide6.QtCore import QPointF

from tabmancer import facemarks
from tabmancer.desktop import bitair, bitfine, bitpet, faces, look, poses, spacepixels
from tabmancer.desktop.bitacts import ease, eyes, hang
from tabmancer.desktop.bitbody import Body
from tabmancer.desktop.graphspace import TINTS
from tabmancer.desktop.paint import ASK, ASK_INK, ASK_SIGN, mixed
from tabmancer.desktop.statshues import FILLS

W, H = 1720, 340
MONO = "ui-monospace, 'Cascadia Mono', 'SF Mono', Menlo, Consolas, monospace"
SANS = "'Segoe UI', system-ui, -apple-system, 'Helvetica Neue', Arial, sans-serif"
ACCENT = (217, 119, 87)
FRAMES = 825  # 27.5 seconds
HOME_X, LEDGE_Y = 198.0, 268.0
STILL = 4.1  # the second that stands for the whole where nothing may move: it waves
TEAM = TINTS[0]
LONE = TINTS[1]


# --- Bit's 27.5 seconds ---------------------------------------------------------------------------------------------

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


# --- the sessions ---------------------------------------------------------------------------------------------------

def head_shape(cli: str, x: float, y: float, r: float, colour: str) -> str:
    """A CLI's shape: round, square, six-sided."""
    verbs, points = bit_vectors.verbs_of(faces.shape(cli))
    return f'<path transform="translate({num(x)} {num(y)})scale({num(r)})" d="{bit_vectors.words_of(verbs, tuple(points), True)}" fill="{colour}"/>'


def sessions(px: int, py: int, pw: int, ph: int, at: tuple[int, int, int] = (110, 232, 656), name: str = "") -> str:
    """at: where a row's project, title and state begin; name: its own, where tabmancer's stands beside it."""
    project_at, title_at, state_at = at
    rows = [
        ("claude", "web-app", "Fix the login redirect loop", "waiting for you", look.RED, "dot"),
        ("agy", "api-server", "Rate limiting for the public API", "working", look.BLUE, "arc"),
        ("team", "shop", "Checkout sprint · 4 members", "2 working", look.BLUE, "arc"),
        ("codex", "pcb-router", "Route the power plane, 4 layers", "limit · 20:00", look.AMBER, "◐"),
        ("claude", "docs-site", "Rewrite the getting-started guide", "done", "#7d8590", "✓"),
    ]
    lines = []
    for i, (cli, project, title, words, colour, glyph) in enumerate(rows):
        y, sx = py + 102 + i * 37, px + state_at
        if i == 1:
            lines.append(f'<rect x="{px + 14}" y="{y - 24}" width="{pw - 28}" height="34" rx="3" fill="#d97757" fill-opacity=".14"/>'
                         f'<rect x="{px + 14}" y="{y - 24}" width="3" height="34" fill="#d97757"/>')
        if cli == "team":
            lines.append("".join(head_shape(one, px + 31 + n * 6, y - 5, 4.6, tone) for n, (one, tone) in
                                 enumerate((("claude", "#2f7a70"), ("agy", "#3e9a8d"), ("codex", TEAM)))))
            aside = 53
        else:
            lines.append(head_shape(cli, px + 32, y - 5, 5.6, "#8f8f98"))
            aside = 45
        lines.append(f'<text x="{px + aside}" y="{y - 1}" fill="#9aa3ad" font-size="12.5">{cli}</text>')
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
        lines.append(f'<text x="{px + project_at}" y="{y}" fill="#e6e3dd" font-size="15" font-weight="600">{project}</text>'
                     f'<text x="{px + title_at}" y="{y}" fill="#9aa3ad" font-size="15">{title}</text>'
                     f'{mark}<text x="{sx + 18}" y="{y}" fill="{colour}" font-size="14.5">{words}</text>')
    heads = "".join(f'<text x="{px + x}" y="{py + 67}" font-size="11.5" font-weight="600" letter-spacing="1.4" fill="#6e7681">{words}</text>'
                    for x, words in ((26, "CLI"), (project_at, "PROJECT"), (title_at, "SESSION"), (state_at, "STATUS")))
    return f'''{panel(px, py, pw, ph)}
<path d="M{px} {py + 44}V{py + 4}a4 4 0 0 1 4-4H{px + pw - 4}a4 4 0 0 1 4 4V{py + 44}Z" fill="#19191d"/>
<path d="M{px} {py + 44}H{px + pw}" stroke="#fff" stroke-opacity=".07"/>
<g font-family="{MONO}">
<text x="{px + 24}" y="{py + 28}" font-size="16" font-weight="700" fill="#e6e3dd">{name or MARK}</text>
<text x="{px + 166}" y="{py + 28}" font-size="13.5" fill="#8b949e">3 open · 13 sessions</text>
<text x="{px + pw - 320}" y="{py + 28}" font-size="13" fill="#8b949e">5h</text>
<rect x="{px + pw - 296}" y="{py + 18}" width="78" height="9" rx="2" fill="#2a2a31"/><rect x="{px + pw - 296}" y="{py + 18}" width="28" height="9" rx="2" fill="{look.GREEN}"/>
<text x="{px + pw - 210}" y="{py + 28}" font-size="13" fill="{look.GREEN}">36%</text>
<circle cx="{px + pw - 88}" cy="{py + 23}" r="4.2" fill="{look.GREEN}"><animate attributeName="opacity" values="1;.35;1" dur="2.6s" repeatCount="indefinite"/></circle>
<text x="{px + pw - 76}" y="{py + 28}" font-size="13.5" fill="#8b949e">live</text>
{heads}{"".join(lines)}
</g>'''


MARK = '<tspan fill="#d97757">◆</tspan> tabmancer'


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
    r: float = R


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


@dataclass
class Scene:
    """What goes on between the heads, over and over."""

    seconds: float
    sent: list[Message]
    yours: float  # when your own message leaves...
    to: str  # ...and whose it is
    asks: float = 0.0  # when that one put its question to you (0: it did not)


SMALL = Scene(SPACE, SENT, YOURS, "lead")
POINT = f'<circle r="7" fill="{look.GROUND}" stroke="#fff" stroke-opacity=".9" stroke-width="1.8"/><circle r="3.2" fill="#fff"/>'  # you


SHADES: dict[str, str] = {}  # the heads' gradients, each with its name; a name of their own, or they took Bit's


def pictured(draw) -> str:
    """What faces.py draws, as it stands."""
    pen = Pen(SHADES, "bh")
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


def marks(head: Head) -> facemarks.Own:
    """What it wears of its own, as in Space; but no band over its top, which is a line cut off half way: Pen cuts nothing."""
    own = facemarks.of(f"shop/{head.name}")
    return replace(own, top="") if own.top == "band" else own


def stands_there(head: Head) -> str:
    """A head with the eyes of its state."""
    at, r = QPointF(0, 0), head.r
    return (pictured(lambda p: faces.head(p, at, r, head.cli, head.tint, head.state, lead=head.lead, own=marks(head)))
            + pictured(lambda p: faces.eyes(p, at, r, head.state)))


def face(head: Head, heads: dict[str, Head], clock: Clock, scene: Scene = SMALL) -> str:
    """A head, its eyes after what it does, on what comes to it, and glad as it is there."""
    at, r = QPointF(0, 0), head.r
    out = pictured(lambda p: faces.head(p, at, r, head.cli, head.tint, head.state, lead=head.lead, own=marks(head)))
    comes = [(m.at + m.long, heads[m.a]) for m in scene.sent if m.b == head.name]
    glad = [(t, t + 1.0) for t, _ in comes]
    looks = [(t - 1.0, t, math.atan2(other.y - head.y, other.x - head.x)) for t, other in comes]
    if head.name == scene.to:
        lands = scene.yours + spacepixels.MEETS
        glad.append((lands, lands + 1.1))
        looks.append((scene.yours + 0.6, lands, -math.pi / 2))
    gaze, wide = [], []
    for i in range(clock.frames):
        t = i / FPS
        coming = next((a for start, end, a in looks if start <= t < end), None)
        if coming is not None:
            spot = math.cos(coming) * 0.16 * r, math.sin(coming) * 0.14 * r
        elif head.state == "working" and t < scene.seconds - 0.3:
            dx, dy = poses.looking(head.name, t)
            spot = dx * 0.15 * r, dy * 0.12 * r
        else:
            spot = 0.0, 0.0
        gaze.append(spot)
        wide.append((1.0, max(0.12, faces.openness(head.name, t)) if 0.3 < t < scene.seconds - 0.3 else 1.0))
    open_ = [(a, b) for a, b, _ in looks]
    own = head.state
    pair = "".join(f'<ellipse cx="{num(side * 0.31 * r)}" rx="{num(0.15 * r)}" ry="{num(0.19 * r)}" fill="{faces.EYE}"/>' for side in (-1, 1))
    pair = f'<g transform="translate(0 {num(-0.03 * r)})">{moved(clock, pair, "scale", wide, 0.08)}</g>'
    pair = moved(clock, pair, "translate", gaze, 0.12)
    arches = pictured(lambda p: faces.eyes(p, at, r, own, gaze=(0, 0, 1.0), smile=1.0))
    if scene.asks and head.name == scene.to:  # its question's eyes, till it has your answer
        waits = [(scene.asks, scene.yours + 0.6)]
        out += on_off(clock, pair, glad + waits, other=True) + on_off(clock, pictured(lambda p: faces.eyes(p, at, r, "asks")), waits)
    elif own == "working":
        out += on_off(clock, pair, glad, other=True)
    else:  # its own eyes, till something comes
        stands = pictured(lambda p: faces.eyes(p, at, r, own))
        out += on_off(clock, stands, open_ + glad, other=True) + on_off(clock, pair, open_)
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
    x0, y0, x1, y1 = a.x + ux * (a.r + 3), a.y + uy * (a.r + 3), b.x - ux * (b.r + 3), b.y - uy * (b.r + 3)
    cx, cy = (x0 + x1) / 2 - uy * bend, (y0 + y1) / 2 + ux * bend
    spots = [((1 - u) ** 2 * x0 + 2 * u * (1 - u) * cx + u * u * x1, (1 - u) ** 2 * y0 + 2 * u * (1 - u) * cy + u * u * y1)
             for u in (n / 40 for n in range(41))]
    return (f"M{row((x0, y0), 1)}Q{row((cx, cy), 1)} {row((x1, y1), 1)}", sum(math.dist(p, q) for p, q in itertools.pairwise(spots)))


BENDS = {("lead", "api"): 7, ("lead", "ui"): -7, ("ui", "qa"): 8, ("lead", "qa"): 6}


def flight(m: Message, heads: dict[str, Head], clock: Clock, bends: dict[tuple[str, str], int] = BENDS, seconds: float = SPACE) -> str:
    """A message on its way: a bright line that runs along it, a white point at its head, a letter between two teams."""
    a, b = heads[m.a], heads[m.b]
    bend = bends.get((m.a, m.b)) or -bends.get((m.b, m.a), 0) or 9
    path, long = wire(a, b, bend)
    into = b.tint
    start, end, over = (s / seconds for s in (m.at, m.at + m.long, m.at + m.long + 0.3))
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


def yours(you: Head, lead: Head, clock: Clock, leaves: float = YOURS) -> str:
    """Your own message: your point goes to pieces, they put a heart together over the lead's head, it drops in."""
    cell, picture = 4.0, spacepixels.HEART
    over, into = (lead.x, lead.y - lead.r - 25), (lead.x, lead.y - 2)
    films = [spacepixels.squares(i / FPS - leaves, picture, 5, (you.x, you.y), over, into, cell=cell) for i in range(clock.frames)]
    count = max(len(film) for film in films)
    out = ""
    for n in range(count):
        ways = bit_vectors.held([(film[n].x, film[n].y) if film else None for film in films])
        sizes = bit_vectors.held([(film[n].size / cell,) * 2 if film else None for film in films])
        low = next(film[n].low for film in films if film)
        square = f'<rect x="-2" y="-2" width="4" height="4" fill="{"#c3c8d6" if low else "#fff"}"/>'
        out += moved(clock, moved(clock, square, "scale", sizes, 0.08), "translate", ways, 0.5)
    left = [(spacepixels.yours(max(0.0, i / FPS - leaves)),) * 2 for i in range(clock.frames)]
    return (f'<g transform="translate({num(you.x)} {num(you.y)})">{moved(clock, POINT, "scale", left, 0.04)}</g>'
            + on_off(clock, out, [(leaves + 0.03, leaves + spacepixels.LANDS)]))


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
    names = "".join(f'<text x="{num(h.x)}" y="{num(h.y + h.r + 13)}" fill="{"#e6e3dd" if h.lead else "#b9bfc8"}"'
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
    """A colour is a project. (A narrow one has their names on a line of their own.)"""
    narrow = rw < 400
    cx, cy, cw, ch = rx + 22, ty + (50 if narrow else 36), rw - 44, th - (64 if narrow else 50)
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
    x, names, down = rx + 20 if narrow else rx + 158, "", 18 if narrow else 0
    for name, colour in PROJECTS if narrow else PROJECTS[:3]:
        names += (f'<rect x="{num(x, 1)}" y="{ty + 16 + down}" width="7" height="7" rx="1" fill="{colour}"/>'
                  f'<text x="{num(x + 11, 1)}" y="{ty + 23.5 + down}" fill="#8b949e">{name}</text>')
        x += 22 + len(name) * 6.2
    return f'''{panel(rx, ty, rw, th)}
<text x="{rx + 20}" y="{ty + 24}" font-family="{SANS}" font-size="11.5" font-weight="600" letter-spacing="1.6" fill="#8b949e">TOKENS · 14 DAYS</text>
<g font-family="{MONO}" font-size="10.5">{names}</g>
<text x="{rx + rw - 20}" y="{ty + 24}" text-anchor="end" font-family="{MONO}" font-size="12" fill="#e6e3dd">1.4B</text>
{bars}<path d="M{cx} {cy + ch + 1}H{cx + cw}" stroke="#fff" stroke-opacity=".1"/>'''


# --- without Bit: Space has its room ------------------------------------------------------------------------------------------

QUESTION = "Dark or light?"
WIDE = Scene(16.0, [Message("lead", "api", 0.5, 1.0), Message("guide", "pages", 1.5, 0.9), Message("lead", "ui", 2.1, 0.9), Message("review", "guide", 4.4, 0.9),
                    Message("guide", "lead", 5.9, 1.5, True), Message("lead", "qa", 7.7, 0.8), Message("api", "lead", 9.0, 1.0), Message("pages", "review", 9.6, 1.0),
                    Message("ui", "lead", 11.2, 0.9), Message("lead", "guide", 12.5, 1.5, True), Message("guide", "review", 14.4, 0.9)], 7.6, "ui", 4.1)
WIDE_BENDS = {("lead", "api"): 9, ("lead", "ui"): -8, ("ui", "qa"): 26, ("lead", "qa"): 8, ("guide", "pages"): -8, ("guide", "review"): 8,
              ("pages", "review"): -22, ("guide", "lead"): 16, ("lead", "guide"): 16}


def question(at: Head, clock: Clock, scene: Scene) -> str:
    """The bubble of what a session asks you: up from its head, till your answer is there."""
    wide, high = 122.0, 23.0
    x, y = 26.0, -at.r - 31.0  # its left and top, from the head's middle
    shape = (f'<path d="M{num(x)} {num(y + 4)}q0-4 4-4h{num(wide - 8)}q4 0 4 4v{num(high - 8)}q0 4-4 4h{num(-wide + 22)}l-15 8l6-8h-5q-4 0-4-4Z" '
             f'fill="{ASK}"/><text x="{num(x + 9)}" y="{num(y + 16.5)}" font-size="14" font-weight="700" fill="{ASK_SIGN}">?</text>'
             f'<text x="{num(x + 22)}" y="{num(y + 16)}" font-size="13" fill="{ASK_INK}">{QUESTION}</text>')
    ends, sizes = scene.yours + spacepixels.MEETS, []
    for i in range(clock.frames):
        t = i / FPS
        up = max(0.0, min(1.0, (t - scene.asks) / 0.3))
        big = 1.0 + 2.2 * (up - 1.0) ** 3 + 1.2 * (up - 1.0) ** 2 if up else 0.0
        big *= 1.0 - max(0.0, min(1.0, (t - ends) / 0.22))
        sizes.append((max(0.001, big),) * 2)
    return (f'<g transform="translate({num(at.x)} {num(at.y)})" font-family="{SANS}">'
            + either(on_off(clock, moved(clock, shape, "scale", sizes, 0.02), [(scene.asks, ends + 0.25)]), shape) + "</g>")


def two_teams(rx: int, gy: int, rw: int, gh: int) -> str:
    """Two teams in Space, a question, and your answer to it."""
    clock, scene = Clock(round(WIDE.seconds * FPS), FPS), WIDE
    heads = {h.name: h for h in (
        Head("lead", "claude", rx + 164, gy + 150, "working", lead=True, r=20), Head("api", "agy", rx + 62, gy + 92, "working", r=17),
        Head("ui", "claude", rx + 262, gy + 92, "working", r=17), Head("qa", "codex", rx + 252, gy + 214, "idle", r=17),
        Head("guide", "claude", rx + 428, gy + 158, "working", LONE, lead=True, r=20), Head("pages", "agy", rx + 520, gy + 88, "waiting", LONE, r=17),
        Head("review", "codex", rx + 524, gy + 216, "working", LONE, r=17))}
    you = Head("you", "", rx + 72, gy + 222, "")
    ties = "".join(f'<path d="{wire(heads[a], heads[b], bend)[0]}" fill="none" stroke="{heads[a].tint}" stroke-opacity=".42" stroke-width="1.7"/>'
                   for (a, b), bend in WIDE_BENDS.items() if heads[a].tint == heads[b].tint)
    names = "".join(f'<text x="{num(h.x)}" y="{num(h.y + h.r + 16)}" fill="{"#e6e3dd" if h.lead else "#b9bfc8"}"'
                    f'{" font-weight=" + chr(34) + "600" + chr(34) if h.lead else ""}>{h.name}</text>' for h in heads.values())
    still = "".join(f'<g transform="translate({num(h.x)} {num(h.y)})">{stands_there(replace(h, state="asks") if h.name == scene.to else h)}</g>'
                    for h in heads.values())
    return f'''{panel(rx, gy, rw, gh)}
<text x="{rx + 24}" y="{gy + 30}" font-family="{SANS}" font-size="13" font-weight="600" letter-spacing="2" fill="#8b949e">TEAMS</text>
<text x="{rx + rw - 24}" y="{gy + 30}" text-anchor="end" font-family="{MONO}" font-size="13" fill="#6e7681"><tspan fill="{TEAM}">shop</tspan> · <tspan fill="{LONE}">docs</tspan> · live</text>
{ties}{either("".join(flight(m, heads, clock, WIDE_BENDS, scene.seconds) for m in scene.sent) + "".join(face(h, heads, clock, scene) for h in heads.values()), still)}
<g font-family="{MONO}" font-size="13" text-anchor="middle">{names}<text x="{num(you.x)}" y="{num(you.y + 25)}" fill="#8b949e">you</text></g>
{question(heads[scene.to], clock, scene)}
{either(yours(you, heads[scene.to], clock, scene.yours), f'<g transform="translate({num(you.x)} {num(you.y)})">{POINT}</g>')}'''


def brand(x: int, y: int) -> str:
    """The name, large, and the CLIs by their heads' shapes."""
    at, clis = x, ""
    for cli, words in (("claude", "Claude Code"), ("agy", "Antigravity"), ("codex", "Codex")):
        clis += f'{head_shape(cli, at + 6, y + 60.5, 5.8, "#8f8f98")}<text x="{num(at + 17)}" y="{y + 65}">{words}</text>'
        at += 34 + len(words) * 7.9
    return (f'<path d="M{x + 14} {y - 30}l14 14l-14 14l-14-14Z" fill="#d97757"/>'
            f'<text x="{x + 42}" y="{y}" font-family="{MONO}" font-size="52" font-weight="700" fill="#e6e3dd" textLength="274">tabmancer</text>'
            f'<text x="{x}" y="{y + 34}" font-family="{SANS}" font-size="13" font-weight="600" letter-spacing="2.4" fill="#7d8590">DESKTOP &amp; CLI</text>'
            f'<g font-family="{MONO}" font-size="13.5" fill="#9aa3ad">{clis}</g>')


def with_bit() -> tuple[str, str, str]:
    """(what it says to who cannot see it, its gradients, the picture)."""
    defs, moving, stands = bit(performance(), STILL)
    rx, rw = 1284, 408
    said = "Bit, tabmancer's robot, comes flying on its jetpack, lands, waves, works at its laptop, has an idea, cheers and dances, then flies a figure eight and away, over and over; beside it a list of Claude Code, Antigravity and Codex sessions, a team in Space whose members send each other messages, and a chart of 14 days of tokens, a colour a project."
    return (said,
            f'<clipPath id="over"><path d="M0 0H420V{num(LEDGE_Y + 1)}H0Z"/></clipPath>\n{defs}', f'''<path d="M42 {num(LEDGE_Y)}H386" stroke="#3a3a44" stroke-width="1.5"/>
<text x="214" y="302" text-anchor="middle" font-family="{SANS}" font-size="11.5" font-weight="600" letter-spacing="2.2" fill="#7d8590">DESKTOP &amp; CLI</text>
<text x="214" y="322" text-anchor="middle" font-family="{MONO}" font-size="12.5" fill="#9aa3ad">Claude Code · Antigravity · Codex</text>
{either(f'<g clip-path="url(#over)">{moving}</g>', stands)}
{sessions(420, 28, 842, 284)}
{team(rx, 28, rw, 166)}
{tokens(rx, 208, rw, 104)}''')


def without_bit() -> tuple[str, str, str]:
    """The same three: for where Bit stands elsewhere on the page."""
    said = ("tabmancer: a list of Claude Code, Antigravity and Codex sessions, two teams in Space whose members send each other messages, one of them "
            "with a question that you answer, and a chart of 14 days of tokens, a colour a project.")
    return (said, "", f'''{brand(34, 92)}
{tokens(28, 184, 352, 128)}
{sessions(396, 28, 690, 284, (100, 206, 524), "Sessions")}
{two_teams(1102, 28, 590, 284)}''')


def main(out_path: str | Path, bit_too: bool = True) -> None:
    said, defs, picture = with_bit() if bit_too else without_bit()
    shades = "".join(re.sub(r"^<(\w+)", rf'<\1 id="{name}"', shade) for shade, name in SHADES.items())
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t d">
<title id="t">tabmancer</title>
<desc id="d">{said}</desc>
<style>@media (prefers-reduced-motion:reduce){{.still{{display:inline!important}}.moving{{display:none!important}}}}</style>
<defs><linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0d0e11"/><stop offset="1" stop-color="#08080a"/></linearGradient>
<pattern id="grid" width="36" height="36" patternUnits="userSpaceOnUse"><path d="M36 0H0V36" fill="none" stroke="#fff" stroke-opacity=".022"/></pattern>
{defs}{shades}</defs>
<rect width="{W}" height="{H}" fill="url(#bg)"/><rect width="{W}" height="{H}" fill="url(#grid)"/>
{picture}
</svg>
'''
    Path(out_path).write_text(svg, encoding="utf-8", newline="\n")
    print(f"wrote {out_path} ({len(svg.encode()) // 1024} KB)")


if __name__ == "__main__":
    asked = [a for a in sys.argv[1:] if a != "--without-bit"]
    whole = len(asked) == len(sys.argv) - 1
    if not whole and not asked:
        sys.exit("--without-bit: say where to")
    main(asked[0] if asked else Path(__file__).resolve().parent.parent / "docs" / "banner.svg", whole)
