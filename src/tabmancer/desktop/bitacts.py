"""What Bit does in the window, move by move: the pose each wants at every moment, in real seconds. bitbody brings its
parts there, so a move says where they go and when, not how they get there. The terminal's moves (bitmoves) are theirs
own; a move that is not here yet is still taken from there.

A move gathers itself before it goes (it sinks before a hop, it looks before it turns), and ends in its own time: Now
says how long it has still to go."""

from __future__ import annotations

import functools
import math
from collections.abc import Callable
from dataclasses import dataclass, replace

from .. import bitmoves
from ..bitart import PINK, Arm, Effect, Frame, Pose
from . import bitfine
from .bitfine import EYES, Eye, Fine, Mark
from .bitlooks import raising

TAU = math.tau
PIXELS = ((77, 182, 172), (255, 213, 79), (149, 117, 205), (79, 195, 247), (240, 98, 146))  # a present's squares
LONG = 10.0 ** 6  # seconds: a move that ends when something else begins


@dataclass
class Now:
    """What a move knows this frame."""
    t: float = 0.0  # seconds into it
    left: float = LONG  # and still to go
    lived: float = 0.0  # seconds lived: what goes on from one move to the next (breath)
    way: int = 1  # facing right (1) or left
    side: int = 1  # the side it took as it started
    call: str = "wave"
    slim: bool = False  # on a floor too narrow to lean out of


# --- times and places ---------------------------------------------------------------------------------

WINDS_S, FALLS_S, HOLDS_S = 0.32, 0.067, 0.034  # its staff: this long before the strike it goes up, and comes down; pressed flat after it
RAISE_S = 0.24  # up at closed sessions: so long there before it
CONJURE_S = 0.45  # standing, the strike comes this long after it begins


def ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def mix(a: float, b: float, k: float) -> float:
    return a + (b - a) * k


def during(t: float, start: float, end: float, soft: float = 0.16) -> float:
    """1 between two times, eased in and out."""
    return min(ease((t - start) / soft), ease((end - t) / soft))


def breath(t: float) -> float:
    return math.sin(t * TAU / 3.4)


def hang(out: float, front: bool = False) -> Arm:
    return Arm("hang", out, front=front)


def up(swing: float = 0.0) -> Arm:
    """An arm raised beside the head, its forearm swung out so far."""
    return Arm("raise", swing)


def reach(x: float, y: float, front: bool = True) -> Arm:
    return Arm("reach", to=(x, y), front=front)


def eyes(left: str, right: str | None = None) -> tuple[Eye, Eye]:
    return EYES[left], EYES[right or left]


def dust(k: float, size: float = 1.0) -> list[Effect]:
    """Dust to both sides of its feet, k of the way gone."""
    if not 0 <= k < 1:
        return []
    return [Effect("dust", 55 + side * (15 + 13 * k), 76.0 - 2.5 * k, size=size * (0.7 + 0.8 * k), alpha=0.7 * (1 - k))
            for side in (-1, 1)]


def hop(u: float, high: float, long: float) -> tuple[dict, list[Effect]]:
    """One hop, u seconds into it: it sinks and draws its arms back, pushes off, tucks its legs, and lands in its
    knees."""
    down, push, after = 0.16, 0.05, 0.16
    air = long - down - push - after
    if u < down:
        k = ease(u / down)
        return {"squash": 1 - 0.13 * k, "head_y": 1.6 * k, "left": hang(8 + 26 * k), "right": hang(8 + 26 * k)}, []
    if u < down + push:
        return {"squash": 1.07, "left": hang(80), "right": hang(80), "head_y": -0.6}, []
    v = (u - down - push) / air
    if v < 1:
        wave = 10 * math.sin(v * 9)
        return {"lift": high * 4 * v * (1 - v), "squash": 1.05 - 0.03 * ease(v * 2), "knees": math.sin(math.pi * v) ** 0.7,
                "left": up(2 + wave), "right": up(2 + wave), "head_y": 1.5 * (v - 0.5)}, []
    k = (u - down - push - air) / after
    return {"squash": 0.86, "head_y": 2.6, "left": hang(46), "right": hang(46)}, dust(k * 0.8, 0.9)


# --- nothing going on ---------------------------------------------------------------------------------

def _stand(n: Now) -> Fine:
    """Standing in the middle of a move: it breathes from the chest, its head a little after."""
    b = breath(n.lived)
    return Fine(squash=1 + 0.010 * b, head_y=-0.45 * breath(n.lived - 0.35), left=hang(9 + 1.6 * b),
                right=hang(9 + 1.6 * b), chest=0.58 + 0.12 * b)


def wave(n: Now) -> Frame:
    """Its weight goes to the other foot and it waves from the elbow, glad to see you."""
    on = during(n.t, 0.0, n.t + n.left - 0.2, 0.14)
    s = math.sin((n.t - 0.16) * TAU * 2.5)
    pose = replace(_stand(n), hip=(-1.7 * on, 0.0), lean=-2.2 * on, tilt=(-5 + 1.8 * s) * on, turn=6 * on, left=hang(14),
                   right=up(-2 + 27 * s) if n.left > 0.16 else hang(14), lids=eyes("happy"), blush=n.t > 0.25,
                   head_y=-0.6 * abs(s) * on)
    return Frame(pose)


def jump(n: Now) -> Frame:
    long = min(0.74, max(0.5, n.t + n.left))
    if n.t >= long:
        return Frame(replace(_stand(n), lids=eyes("happy")))
    made, fx = hop(n.t, 11.0, long)
    return Frame(replace(_stand(n), lids=eyes("squint") if n.t < 0.14 else eyes("happy"), **made), fx)


def coffee(n: Now) -> Frame:
    """The mug up to its face, a sip with its eyes shut, down again, and a content breath out."""
    round_ = 2.5
    u = n.t % round_
    sip = during(u, 0.45, 1.25, 0.26)
    ahh = during(u, 1.45, 2.05, 0.2)
    x, y = mix(71.5, 65.5, sip), mix(66.5, 55.5, sip)
    pose = replace(_stand(n), prop="mug", prop_at=(x + 0.5, y - 1.5), prop_turn=-24 * sip, right=reach(x, y),
                   left=hang(12), tilt=-6 * sip + 3.5 * ahh, turn=8 * (1 - sip) * n.way, head_y=-1.2 * sip + 0.9 * ahh,
                   hip=(0.9, 0.0), lean=0.8, blush=ahh > 0.4,
                   lids=eyes("closed") if sip > 0.75 else eyes("happy") if ahh > 0.3 else eyes("soft") if sip > 0.2
                   else eyes("open"), look=(1.6 * (1 - sip), 1.4 * (1 - sip) - 0.4 * sip))
    steam = []
    if sip < 0.5:
        for i in range(3):
            a = (n.lived * 0.65 + i / 3) % 1
            steam.append(Effect("steam", x + 0.6 + math.sin((n.lived + i) * 3.1) * 1.6 * a, y - 6 - 13 * a,
                                size=0.5 + 0.8 * a, alpha=0.55 * math.sin(math.pi * a) * (1 - 2 * sip)))
    return Frame(pose, steam)


def sit(n: Now) -> Frame:
    """Down on the floor, its feet out in front: it wiggles them, looks about, leans back on its hands."""
    if n.t < 0.12:  # sinks first
        return Frame(replace(_stand(n), squash=0.88, head_y=2.0, left=hang(26), right=hang(26), look=(0, 2)))
    if n.left < 0.12:
        return Frame(replace(_stand(n), squash=0.9, left=hang(24), right=hang(24)))
    u = n.t % 4.4
    wiggle = during(u, 0.9, 2.3, 0.2)
    a, b = math.sin(u * TAU * 1.5), math.sin(u * TAU * 1.5 + 2.2)
    at = during(u, 2.5, 3.6, 0.2) * n.way
    bob = breath(n.lived)
    pose = Fine(sitting=True, squash=1 + 0.012 * bob, head_y=-0.5 * breath(n.lived - 0.35), left=hang(17 + 2 * bob),
                right=hang(17 + 2 * bob), left_foot=1.9 * max(0.0, a) * wiggle, right_foot=1.9 * max(0.0, b) * wiggle,
                tilt=2.5 * a * wiggle * 0.5 + 4 * at, turn=12 * at, body=2 * at, lean=-1.2 * at,
                look=(2.4 * at, 1.6 * wiggle - 0.8 * abs(at)), lids=eyes("happy") if wiggle > 0.5 else eyes("open"))
    return Frame(pose)


# --- at work ------------------------------------------------------------------------------------------

def work(n: Now) -> Frame:
    """At its laptop: its hands on the keys one after the other, in bursts; it reads, now and then it looks up; and once
    it is done, a proud look."""
    if n.left < 0.9 and n.t > 1.5:
        k = ease((0.9 - n.left) / 0.2)
        return Frame(replace(_stand(n), prop="laptop", left=reach(44, 72), right=reach(66, 72), lids=eyes("proud"),
                             look=(0, -1.2), head_y=-0.9 * k, tilt=-4 * n.way * k, chest=1.0))
    u = n.t % 4.6
    typing = during(u, 0.0, 2.7, 0.1) + during(u, 3.4, 4.6, 0.1)
    glance = during(u, 2.8, 3.35, 0.1)

    def tap(o: float) -> float:
        beat = math.sin((n.t + o) * TAU * 3.3) * (0.7 + 0.3 * math.sin(n.t * 5.1 + o * 9))
        return 2.1 * max(0.0, beat) * typing

    a, b = tap(0.0), tap(0.15)
    line = (n.t * 0.9) % 1
    pose = replace(_stand(n), prop="laptop", left=reach(48.5 - 0.8 * math.sin(n.t * 2.3), 73 - a),
                   right=reach(61.5 + 0.8 * math.sin(n.t * 1.9), 73 - b),
                   look=((-1.8 + 3.6 * line) * (1 - glance) + 2.2 * n.way * glance, 3.6 - 4.2 * glance),
                   head_y=1.3 - 1.8 * glance + 0.18 * (a - b), tilt=1.8 * math.sin(n.t * 1.1) + 3.0 * glance * n.way,
                   turn=9 * glance * n.way, lids=eyes("open") if glance > 0.5 else eyes("soft"),
                   chest=0.45 + 0.4 * max(a, b) / 2)
    return Frame(pose)


def box(n: Now, low: float, squash: float, look: float, lids: tuple[Eye, Eye]) -> Fine:
    return replace(_stand(n), prop="box", prop_at=(55.0, low), left=reach(43, low + 1), right=reach(67, low + 1),
                   squash=squash, look=(0.0, look), lids=lids)


def catch(n: Now) -> Frame:
    """Down to what it is to carry, and up with it: heavy at first."""
    whole = n.t + n.left
    k = ease(n.t / max(0.1, whole * 0.8))
    return Frame(replace(box(n, mix(72, 63.6, k), mix(0.89, 1.03, k), 3.4 - 2 * k, eyes("squint")),
                         head_y=2.6 * (1 - k)))


def drop(n: Now) -> Frame:
    """Down with it, from the knees, not to let it fall."""
    whole = n.t + n.left
    k = ease(n.t / max(0.1, whole * 0.85))
    return Frame(replace(box(n, mix(63.6, 71.5, k), mix(1.0, 0.89, k), 4.0, eyes("soft")), head_y=2.8 * k))


def pixels(t: float, count: int, born: Callable[[int], float], out: Callable[[int], tuple[float, float]], lasts: float = 1.1,
           colours: tuple[tuple[int, int, int], ...] = PIXELS) -> list[Effect]:
    """Squares that jump out of the present's middle and fall: when each does, and how fast it goes across and up."""
    found = []
    for i in range(count):
        k = t - born(i)
        if 0 <= k < lasts:
            (across, high), wall = out(i), 1 - k / lasts
            found.append(Effect("pixel", 55 + across * k, 64 - high * k + 125 * k * k, size=0.75 + 0.35 * (i * 7 % 3) / 2,
                                alpha=min(1.0, 2.5 * wall), colour=colours[i % len(colours)]))
    return found


def gift(n: Now) -> Frame:
    """The week's present (Wrapped): it has one in its hands, puts it down, cannot wait, and the lid flies off; squares
    jump out, and at the end the box goes in squares itself."""
    t = n.t
    if t < 0.95:  # down with it, from the knees
        k = ease((t - 0.45) / 0.45)
        pose = replace(box(n, mix(62.5, 67.8, k), mix(1.0, 0.9, k), mix(1.5, 4.0, k), eyes("happy" if t < 0.4 else "soft")),
                       prop="present", head_y=2.6 * k, blush=True)
        return Frame(pose)
    down = (55.0, 68.6)
    if t < 1.75:  # what is in it: it rattles
        k = (t - 0.95) / 0.8
        shake = math.sin(t * TAU * 7) * 5 * k
        return Frame(replace(_stand(n), prop="opened", prop_at=down, prop_turn=shake, squash=mix(0.92, 0.88, k), head_y=2.2 + k,
                             left=reach(36 - 2 * k, 60), right=reach(74 + 2 * k, 60), look=(0.0, 4.0), lids=eyes("wide"), tilt=0.5 * shake))
    u = t - 1.75
    fx = pixels(u, 22, lambda i: 0.0 if i < 10 else 0.12 * (i - 9), lambda i: ((1 if i % 2 else -1) * (38.0 + (i * 37) % 11 * 3.6), 120.0 + (i * 23) % 7 * 11))  # past its face, to both sides
    kept = u < 1.85
    if not kept:  # the box itself, in squares
        fx += pixels(u - 1.85, 9, lambda i: 0.0, lambda i: ((i % 3 - 1) * 26.0 + i, 22.0 + i // 3 * 16), 0.5, (bitfine.PRESENT, bitfine.PRESENT, bitfine.RIBBON))
    back = max(0.0, 1 - u / 0.35)  # it starts back
    s = math.sin(u * TAU * 1.9)
    joy = n.left > 0.35
    lids = None if 0.1 < u < 0.75 else eyes("happy")
    pose = replace(_stand(n), prop="opened" if kept else None, prop_at=down, lid=min(1.0, u / 0.6 + 0.02), blush=True, lids=lids,
                   eyes="star" if lids is None else "open", squash=1.0 + 0.05 * back + 0.02 * abs(s), lean=0.0, head_y=-1.6 * back - 0.8 * abs(s),
                   tilt=3.0 * s * (1 - back), look=(0.0, -2.5 if u < 0.9 else 0.0), hip=(1.2 * s * (1 - back), 0.0),
                   left=up(-2 + 14 * s) if joy else hang(12), right=up(-2 - 14 * s) if joy else hang(12))
    return Frame(pose, fx)


# --- things that happen -------------------------------------------------------------------------------

def cheer(n: Now) -> Frame:
    """Two hops, the second one higher, stars in its eyes at the top of it, and it stands there, arms up, beaming."""
    first, second = 0.56, 0.68
    base = _stand(n)
    if n.t < first + second:
        u, high, long = (n.t, 8.0, first) if n.t < first else (n.t - first, 13.0, second)
        made, fx = hop(u, high, long)
        star = n.t > first + 0.2 and n.t < first + second - 0.06
        if star:
            fx = [Mark("star", 55 + side * (34 + 26 * k), 20 - 22 * k + 16 * k * k, size=0.8, alpha=1 - k,
                       turn=side * 120 * k) for side in (-1, 1)
                  for k in (min(1.0, (n.t - first - 0.2) / 0.5),)]
        return Frame(replace(base, lids=None if star else eyes("happy"), eyes="star" if star else "open", blush=True, **made), fx)
    s = math.sin(n.t * TAU * 2.6)
    here = n.left > 0.18
    return Frame(replace(base, lids=eyes("happy"), blush=True, left=up(-4 + 16 * s) if here else hang(14),
                         right=up(-4 - 16 * s) if here else hang(14), tilt=3.5 * s, head_y=-0.8 * abs(s), hip=(1.4 * s, 0.0)))


def dance(n: Now) -> Frame:
    """From one foot to the other in time, its hips leading, the arm on that side up, a clap of the heels between."""
    beat = 0.47  # seconds a step
    whole = n.t / beat
    side = 1 if int(whole) % 2 == 0 else -1
    if n.way < 0:
        side = -side
    k = whole % 1
    bounce = math.sin(math.pi * k)
    foot = 3.4 * math.sin(math.pi * min(1.0, k * 1.6)) if k < 0.62 else 0.0
    high, low = up(-12 + 20 * k), hang(52 - 14 * k)
    end = n.left < 0.2
    pose = replace(_stand(n), hip=(3.0 * side, 0.8 * (1 - bounce)), lean=5.5 * side, tilt=-5.0 * side + 2 * side * bounce,
                   turn=13 * side, body=20 * side, squash=0.96 + 0.06 * bounce, head_y=-1.2 * bounce,
                   left=hang(12) if end else high if side < 0 else low, right=hang(12) if end else high if side > 0 else low,
                   left_foot=foot if side > 0 else 0.0, right_foot=foot if side < 0 else 0.0,
                   pitch=(-16.0 * foot / 3.4 if side > 0 else 0.0, 16.0 * foot / 3.4 if side < 0 else 0.0),
                   lids=eyes("happy"), blush=True)
    notes = []
    for i in range(2):
        a = (n.t * 0.75 + i / 2) % 1
        out = 1 if (int(n.t * 0.75 + i / 2) + i) % 2 else -1
        notes.append(Mark("note", 51 + out * (41 + 5 * math.sin(a * 5)), 22 - 24 * a, size=0.85, alpha=math.sin(math.pi * a) ** 0.6,
                          turn=14 * math.sin(a * 8 + i)))
    return Frame(pose, notes)


def spin(n: Now) -> Frame:
    """Once round on its toes, its head first and the body after it, arms out; it winds up the other way before."""
    whole = n.t + n.left
    wind, turn = ease(n.t / 0.14), ease((n.t - 0.14) / max(0.3, whole - 0.34))
    late = ease((n.t - 0.20) / max(0.3, whole - 0.36))
    fast = math.sin(math.pi * turn)
    land = during(n.t, whole - 0.2, whole + 1, 0.08)
    return Frame(replace(_stand(n), turn=(-16 * wind * (1 - turn) + 360 * turn) * n.way,
                         body=(-20 * wind * (1 - late) + 360 * late) * n.way, lift=3.6 * fast,
                         squash=1 - 0.08 * wind * (1 - turn) + 0.05 * fast - 0.05 * land, left=hang(14 + 58 * fast),
                         right=hang(14 + 58 * fast), lids=eyes("happy"), head_y=-0.8 * fast + 0.8 * land),
                 dust((n.t - whole + 0.2) / 0.3, 0.7))


def dizzy(n: Now) -> Frame:
    """It staggers round in a ring, stars going round its head, slower and slower; a shake, and it can see again."""
    clear = ease((0.5 - n.left) / 0.12)
    on = (1 - clear) * min(1.0, 0.5 + n.left)
    a = n.t * 5.2
    shake = math.sin(n.t * TAU * 4.2) * clear * ease(n.left / 0.12)
    stars = [Mark("star", 51 + 27 * math.cos(b), 9 + 5.5 * math.sin(b), size=0.75 + 0.2 * math.sin(b),
                  alpha=(0.62 + 0.38 * math.sin(b)) * (1 - clear), turn=math.degrees(b))
             for b in (n.t * 6.4 + k * TAU / 3 for k in range(3))]
    pose = replace(_stand(n), hip=(3.0 * math.cos(a) * on, 0.6 * math.sin(a) * on), lean=5 * math.sin(a) * on,
                   tilt=9 * math.sin(a - 0.7) * on + 3 * shake, turn=8 * math.cos(a - 0.7) * on + 22 * shake,
                   left=hang(30 + 16 * math.sin(a + 1.2) * on - 16 * clear), right=hang(30 - 16 * math.sin(a + 1.2) * on - 16 * clear),
                   left_foot=2.2 * max(0.0, math.sin(a)) * on, right_foot=2.2 * max(0.0, -math.sin(a)) * on)
    return Frame(replace(pose, lids=eyes("squint")) if clear > 0.3 else replace(pose, eyes="dizzy"), stars)


def petted(n: Now) -> Frame:
    """It leans its head into the hand, eyes shut with bliss, a foot going; hearts come up."""
    on = during(n.t, 0.0, n.t + n.left, 0.2)
    s, purr = math.sin(n.t * TAU * 0.85), math.sin(n.t * TAU * 2.2)
    hearts = []
    for i in range(3):
        a = (n.t - 0.12 - 0.42 * i) / 0.95
        if 0 < a < 1:
            side = (1, -1, 1)[i]
            hearts.append(Mark("heart", 51 + side * (24 + 7 * a) + 2 * math.sin(a * 8), 16 - 24 * a, size=0.55 + 0.5 * ease(a * 3),
                               alpha=min(1.0, 6 * a) * (1 - a) ** 0.6, turn=side * 10 * math.sin(a * 7)))
    loving = 0.35 < n.t < 0.9
    pose = replace(_stand(n), squash=1 - 0.045 * on + 0.012 * purr * on, head_y=(1.5 - 0.4 * purr) * on, tilt=8 * s * on,
                   turn=9 * s * on, lean=-1.5 * s * on, hip=(-1.4 * s * on, 0.0), left=hang(15 + 5 * on + 3 * purr),
                   right=hang(15 + 5 * on - 3 * purr), right_foot=1.9 * max(0.0, purr) * on, pitch=(0.0, -12.0 * max(0.0, purr) * on),
                   blush=True, beacon=0.95, beacon_colour=PINK, chest=0.95)
    return Frame(replace(pose, eyes="heart") if loving else replace(pose, lids=eyes("happy")), hearts)


def call(n: Now) -> Frame:
    """It calls you, another way each time: a wave on its toes, a finger at what it means, or hopping with both arms."""
    on = during(n.t, 0.0, n.t + n.left - 0.12, 0.2)
    up_ = n.t > 0.10 and n.left > 0.22
    base = replace(_stand(n), lids=eyes("wide"), chest=0.9)
    if n.t < 0.10:
        return Frame(replace(base, squash=0.91, head_y=1.6, left=hang(20), right=hang(20)))
    s = math.sin(n.t * TAU * 2.4)
    if n.call == "point":
        jab = max(0.0, math.sin(n.t * TAU * 1.9))
        marks = [Mark("bang", 82, 4 - 3 * jab, size=1.0 + 0.15 * jab, alpha=on, turn=10)] if on > 0.05 else []
        return Frame(replace(base, right=reach(98 + 5 * jab, 42 - 5 * jab, front=False) if up_ else hang(12), left=reach(38, 69, front=False) if up_ else hang(12),
                             tilt=-6 * on, lean=1.8 * on, hip=(1.6 * on, 0.0), turn=10 * on, head_y=-1.0 * jab * on,
                             squash=1 + 0.02 * jab * on), marks)
    if n.call == "bounce":
        u = (n.t - 0.10) / 0.36 % 1
        air = max(0.0, math.sin(math.pi * (u - 0.22) / 0.78)) if u > 0.22 else 0.0
        return Frame(replace(base, lift=6.0 * air * on, knees=0.6 * air * on, squash=1 + (0.05 * min(1.0, 3 * air) if air else -0.09) * on,
                             left=up(2 + 18 * s) if up_ else hang(16), right=up(2 - 18 * s) if up_ else hang(16),
                             head_y=(0.0 if air else 1.4) * on, tilt=2.5 * s * on))
    return Frame(replace(base, right=up(2 + 28 * s) if up_ else hang(12), left=hang(16), tilt=(-6 + 2 * s) * on, lean=-2.4 * on,
                         hip=(-1.8 * on, 0.0), turn=7 * on, head_y=-1.2 * abs(s) * on, squash=1 + 0.03 * on))


def ask(n: Now) -> Frame:
    """It wonders: its head over to one side, a hand at its chin, one eye large; then to the other. The mark sways."""
    whole = n.t + n.left
    side = n.way if n.t < whole * 0.52 else -n.way
    on = during(n.t, 0.0, whole - 0.1, 0.2)
    mark = ease((n.t - 0.2) / 0.22) * ease((whole - 0.12 - n.t) / 0.2)
    pose = replace(_stand(n), tilt=10 * side * on, lean=2.2 * side * on, hip=(1.4 * side * on, 0.0), turn=11 * side * on,
                   body=4 * side * on, look=(2.4 * side * on, -2.2 * on), left=reach(53, 69) if 0.06 < n.t < whole - 0.25 else hang(11),
                   right=reach(64, 59) if 0.06 < n.t < whole - 0.25 else hang(11), head_y=-0.4 * on,
                   lids=(EYES["big"], EYES["small"]) if side < 0 else (EYES["small"], EYES["big"]), antenna=7.0 * side * on)
    return Frame(pose, [Mark("ask", 82, 5 - 8 * mark - 0.9 * math.sin(n.t * 4.6), size=1.0 + 1.3 * mark, alpha=mark,
                             turn=8 * math.sin(n.t * 3.1))] if mark > 0 else [])


def yes(n: Now) -> Frame:
    """Two nods, the second one smaller, glad."""
    whole = n.t + n.left
    x = n.t / whole
    down = max(0.0, math.sin(x * 2 * TAU - 0.9)) * (1.0 if x < 0.55 else 0.65) * ease(n.left / 0.15)
    return Frame(replace(_stand(n), head_y=4.0 * down - 0.8 * (1 - down) * ease(n.left / 0.2), tilt=-2.5 * n.way * down,
                         squash=1 - 0.03 * down, lids=eyes("happy"), look=(0.0, 1.6 * down), left=hang(12 + 4 * down),
                         right=hang(12 + 4 * down), blush=True))


def bow(n: Now) -> Frame:
    """After its show: a hand on its chest, the other out to the side, and down for a moment."""
    down = during(n.t, 0.12, n.t + n.left - 0.15, 0.3)
    return Frame(replace(_stand(n), squash=1 - 0.05 * down, head_y=6 * down, tilt=5 * down * n.way, look=(0.0, 3 * down), lids=eyes("happy"),
                         left=reach(47, 66) if down > 0.1 else hang(12), right=hang(12 + 38 * down), blush=True))


def conjure(n: Now) -> Frame:
    """Sessions open: its staff up for a moment, where it stands."""
    pose = struck(n.t - CONJURE_S, n.t, n.way)
    away = ease((n.left - 0.05) / 0.25)
    return Frame(replace(pose, turn=pose.turn * away, body=pose.body * away, **{"lids": eyes("happy")} if n.left < 0.6 else {}))


def struck(since: float, t: float, way: int) -> Fine:
    """Its staff brought down, so many seconds since that (before it: less than 0): it reaches up with it and grows long, has it
    down in four frames, is pressed flat by it for two, and comes up again. Its cape goes after it by itself (bitbody)."""
    if since < -FALLS_S:  # up, slower at the top
        k = ease((since + WINDS_S) / (WINDS_S - FALLS_S - 0.04))
        pose = raising(k, t)
        return replace(pose, squash=1 + 0.11 * k, lift=3.5 * k, head_y=-3.0 * k, turn=13.0 * way, body=8.0 * way, blown=(0.0, -0.75 * k), flare=1 + 0.75 * k)
    if since < 0:
        k = clamp01((since + FALLS_S) / FALLS_S) ** 1.6
        pose = raising(1 - k, t)
        return replace(pose, right=at_foot(pose.right, 5 * k), squash=1.11 - 0.05 * k, lift=3.5 * (1 - k), head_y=-3.0 + 5.0 * k, turn=13.0 * way, body=9.0 * way,
                       lean=2.0 * k, left=hang(52 + 14 * k), blown=(0.0, -0.9), flare=1.75)
    held, up_ = since < HOLDS_S, ease((since - HOLDS_S) / 0.16)
    spring = 0.0 if held else math.exp(-(since - HOLDS_S) * 9) * math.cos((since - HOLDS_S) * 21)
    flat = 1.0 if held else spring
    burst = max(0.0, 1 - since / 0.22)
    waits = math.sin(t * TAU * 0.7)
    pose = raising(0.0, t)
    return replace(pose, right=at_foot(pose.right, 5 * max(0.0, flat)), squash=1 - 0.19 * flat, head_y=4.5 * flat, lean=2.0 * (1 - up_), turn=13.0 * way, body=9.0 * way,
                   left=hang(mix(66, 14 + 2 * waits, ease((since - 0.05) / 0.35))), blown=(0.0, 0.5 * burst - 0.02),
                   lids=eyes("squint") if since < 0.14 else eyes("focused" if since < 1.2 else "open"), look=(2.4 * way * up_, 1.6 * (1 - up_) + 0.4),
                   flare=2.1 * burst + 0.55 + 0.45 * ease((since - 0.25) / 0.35), beacon=1.0, chest=1.0)


def at_foot(arm: Arm, down: float) -> Arm:
    """The arm with the staff, so much lower."""
    return replace(arm, to=(arm.to[0], arm.to[1] + down), elbow=(arm.elbow[0] + 0.3 * down, arm.elbow[1] + 0.5 * down))


# --- small things ---------------------------------------------------------------------------------------

def look(n: Now) -> Frame:
    """Its eyes go first, then the head, then a little of the body; it leans nearer to see, narrows an eye, comes back."""
    whole = n.t + n.left
    on = ease((n.t - 0.10) / 0.2) * ease((whole - 0.08 - n.t) / 0.2)
    near = during(n.t, 0.5, whole - 0.3, 0.22)
    gaze = ease(n.t / 0.08) * ease((whole - 0.2 - n.t) / 0.12)
    keen = (EYES["small"], EYES["big"]) if n.side > 0 else (EYES["big"], EYES["small"])
    return Frame(replace(_stand(n), look=(3.0 * n.side * gaze, 0.3 - 0.9 * near), turn=(15 + 5 * near) * n.side * on,
                         body=(3 + 4 * near) * n.side * on, tilt=(3 - 7 * near) * n.side * on, lean=2.4 * n.side * near,
                         hip=(1.2 * n.side * near, 0.0), lids=keen if near > 0.4 else eyes("open"), antenna=-6 * n.side * on))


def tap(n: Now) -> Frame:
    """Waiting: hands on its hips, a foot tapping on its heel, eyes up to the ceiling; now and then it lets out a sigh."""
    u = n.t % 2.6
    sigh = during(u, 1.75, 2.45, 0.2)
    beat = max(0.0, math.sin(n.t * TAU * 2.2)) * (1 - sigh)
    rolled = during(u, 0.7, 1.7, 0.14)
    return Frame(replace(_stand(n), left=reach(37, 69.5, front=False), right=reach(73, 69.5, front=False), hip=(-1.5, 0.0), lean=-1.2,
                         pitch=(0.0, -20.0 * beat), right_foot=1.4 * beat, tilt=3.5 - 5 * rolled, turn=6 - 10 * rolled,
                         look=(1.5 - 3 * rolled, 0.8 - 3.4 * rolled), head_y=-0.3 - 0.8 * rolled + 2.2 * sigh, squash=1 - 0.035 * sigh,
                         lids=eyes("closed") if sigh > 0.6 else eyes("soft")))


def stretch(n: Now) -> Frame:
    """Both arms up and up on its toes, over to one side, over to the other, and all of it drops with a sigh."""
    whole = n.t + n.left
    on = during(n.t, 0.12, whole - 0.42, 0.26)
    over = math.sin(ease((n.t - 0.4) / max(0.4, whole - 1.0)) * TAU) * on
    drop_ = during(n.t, whole - 0.38, whole + 1, 0.12)
    high = n.t > 0.14 and n.left > 0.44
    return Frame(replace(_stand(n), squash=1 - 0.08 * during(n.t, -1, 0.14, 0.1) + 0.075 * on - 0.05 * drop_, lift=0.8 * on,
                         left=up(-12 - 8 * over) if high else hang(20), right=up(-12 + 8 * over) if high else hang(20),
                         lean=5 * over, tilt=5 * over, hip=(-2.0 * over, 0.0), pitch=(14.0 * on, 14.0 * on),
                         head_y=-1.8 * on + 2.4 * drop_, lids=eyes("closed") if on > 0.4 else eyes("happy") if drop_ > 0.3 else eyes("soft"),
                         chest=0.6 + 0.3 * on))


def whistle(n: Now) -> Frame:
    """Hands behind its back, rocking from heel to toe, looking anywhere but here; notes float off."""
    s = math.sin(n.t * TAU * 0.75)
    ease_in = ease(n.t / 0.3) * ease(n.left / 0.25)
    notes = []
    for i in range(2):
        a = (n.t * 0.42 + i / 2) % 1
        if a * 2.4 < n.t:  # none before the first was whistled
            notes.append(Mark("note", 97 + 7 * a + 2.5 * math.sin(a * 8), 34 - 38 * a, size=0.55 + 0.45 * a,
                              alpha=min(1.0, 6 * a) * (1 - a) ** 0.6 * ease_in, turn=15 * math.sin(a * 9 + i)))
    return Frame(replace(_stand(n), left=hang(3), right=hang(3), hip=(2.2 * s * ease_in, 0.0), lean=2.6 * s * ease_in,
                         tilt=(-3 - 4 * s) * ease_in, turn=8 * ease_in, look=(1.6, -2.2 * ease_in), head_y=-0.5 * abs(s),
                         left_foot=1.2 * max(0.0, s) * ease_in, right_foot=1.2 * max(0.0, -s) * ease_in,
                         lids=eyes("closed") if n.t % 2.6 > 1.7 else eyes("half")), notes)


def dangle(n: Now) -> Frame:
    """Sitting on an edge, its legs over it, swinging one after the other; it looks down, and is happy there."""
    s = math.sin(n.t * 2.5)
    down = during(n.t % 5.0, 2.2, 3.9, 0.22)
    if n.t < 0.12 or n.left < 0.12:
        return Frame(replace(_stand(n), squash=0.9, head_y=1.8, left=hang(24), right=hang(24)))
    return Frame(Fine(sitting=True, dangle=True, swing=(24 * s, 24 * math.sin(n.t * 2.5 + 2.4)), left=hang(17), right=hang(17),
                      lean=1.6 * s, tilt=-1.6 * s * (1 - down) + 6 * n.way * down, look=(2.4 * n.way * down, 0.4 + 2.8 * down),
                      turn=10 * n.way * down, squash=1 + 0.012 * breath(n.lived), head_y=-0.5 * breath(n.lived - 0.35),
                      lids=eyes("happy") if 0.6 < n.t % 5.0 < 1.9 else eyes("open"), chest=0.6 + 0.12 * breath(n.lived)))


# --- at work, away from the laptop ------------------------------------------------------------------------

def think(n: Now) -> Frame:
    """A hand at its chin and the other under the elbow, eyes up at the wheel that turns there, then at the dots."""
    u = n.t % 2.0
    slow = math.sin(n.t * 1.7)
    here = n.t > 0.12 and n.left > 0.2
    turning = int(n.t / 1.0) % 2 == 0
    return Frame(replace(_stand(n), right=reach(64, 58) if here else hang(12), left=reach(52, 69) if here else hang(12),
                         tilt=-5 + 2.5 * slow, lean=-1.2, hip=(-1.2, 0.0), turn=9 + 3 * slow, body=3,
                         look=(2.4, -2.6 + 0.5 * slow), lids=eyes("squint") if 1.3 < u < 1.75 else (EYES["small"], EYES["big"]),
                         prop="gear" if turning else "dots", prop_at=(82.0, 13.0),
                         prop_turn=140 * n.t + 18 * math.sin(n.t * 7) if turning else 1 + (n.t % 1.0) * 3.2,
                         antenna=5 * slow, chest=0.5 + 0.35 * abs(slow)))


def idea(n: Now) -> Frame:
    """It looks up, thinking; and there it is: a hop, a finger up, the lamp over its head, and it is proud of it."""
    on = n.t - 0.42  # seconds since it came to it
    if on < 0:
        k = ease(n.t / 0.25)
        return Frame(replace(_stand(n), look=(1.8 * k, -2.8 * k), tilt=-5 * k, turn=8 * k, right=reach(64, 59), lids=(EYES["small"], EYES["big"]),
                             squash=1 - 0.09 * ease((on + 0.14) / 0.14)))
    air = math.sin(math.pi * min(1.0, on / 0.36))
    away = ease(n.left / 0.16)
    glad = on > 0.5
    lit = on > 0.05 and not 0.12 < on < 0.17 and n.left > 0.1  # it flickers as it comes on
    rays = []
    for i in range(6):
        a, k = i * TAU / 6 + 0.26, (on % 0.9) / 0.6
        if k < 1 and lit:
            rays.append(Effect("spark", 80 + (10 + 7 * k) * math.cos(a), 9 + (10 + 7 * k) * math.sin(a), size=0.9 - 0.4 * k, alpha=(1 - k) * away))
    return Frame(replace(_stand(n), lift=6.5 * air, knees=0.7 * air, squash=1.05 - 0.05 * ease(on / 0.4), right=up(0 + 5 * math.sin(on * 9)) if away > 0.5 else hang(12),
                         left=reach(38, 69, front=False) if glad and away > 0.5 else hang(14 + 40 * air), blush=True,
                         eyes="star" if not glad else "open", lids=eyes("proud") if glad else None, tilt=-4 * ease((on - 0.4) / 0.2) * away,
                         look=(0.0, -1.4), prop="bulb" if lit else None, prop_at=(80.0, 13.0 - 4 * ease(on / 0.2)), antenna=8 * air, chest=1.0),
                 rays)


def read(n: Now) -> Frame:
    """Line by line, its head going along a little; at the page's end a nod, and the next one."""
    line, page = 0.95, 3
    at = n.t / line
    along, row = at % 1, int(at) % page
    back = ease((along - 0.86) / 0.14)  # to the next line's start
    x = along / 0.86 if along < 0.86 else 1 - back
    over = during(n.t % (line * page), line * page - 0.34, line * page, 0.1)
    return Frame(replace(_stand(n), prop="clipboard", prop_at=(55.0, 64.5 - 1.6 * over), left=reach(47.5, 68 - 1.6 * over),
                         right=reach(62.5, 68 - 1.6 * over), look=(-2.4 + 4.8 * x, 1.6 + 0.8 * row), turn=-5 + 10 * x,
                         tilt=1.6 * math.sin(n.t * 0.9) + 2.5 * over, head_y=0.8 + 0.35 * row + 1.5 * over,
                         lids=eyes("closed") if over > 0.6 else eyes("focused") if row == 1 else eyes("soft")))


def fix(n: Now) -> Frame:
    """The wrench back, slowly; down, fast; it bounces, sparks fly. After three of them it has a close look."""
    round_, hit = 3.1, 0.72
    u = n.t % round_
    k = u / hit % 1 if u < 3 * hit else 0.0
    back, strike = ease(k / 0.55), ease((k - 0.6) / 0.12)
    peer = during(u, 3 * hit, round_, 0.16)
    turn = -20 - 34 * back + 112 * strike - 46 * ease((k - 0.74) / 0.26) if u < 3 * hit else -20 + 62 * peer - 6 * math.sin(u * 5)
    since = (k - 0.70) * hit
    sparks = []
    if u < 3 * hit and 0 <= since < 0.24:
        v = since / 0.24
        for a in (-150, -110, -70, -30):
            sparks.append(Effect("spark", 87 + 15 * v * math.cos(math.radians(a)), 71 + 15 * v * math.sin(math.radians(a)) + 5 * v * v,
                                 size=1.2 - 0.6 * v, alpha=1 - v * v))
    jolt = max(0.0, 1 - since / 0.16) if since >= 0 and u < 3 * hit else 0.0
    return Frame(replace(_stand(n), prop="wrench", prop_at=(75.0, 65.5 - 2.5 * back * (1 - strike)), prop_turn=turn,
                         right=reach(75, 65.5 - 2.5 * back * (1 - strike)), left=hang(16), squash=1 + 0.02 * back * (1 - strike) - 0.05 * jolt,
                         head_y=1.4 * jolt + 1.4 * peer, turn=11, body=5, tilt=3 * strike - 2 * back + 4 * peer, lean=0.8 + 1.4 * peer,
                         look=(2.4, 2.4), lids=eyes("squint") if jolt > 0.1 else (EYES["small"], EYES["big"]) if peer > 0.5 else eyes("focused")),
                 sparks)


def worried(n: Now) -> Frame:
    """It wrings its hands and looks from one side to the other; a drop runs down its brow."""
    s, wring = math.sin(n.t * 2.4), math.sin(n.t * TAU * 1.6)
    a = (n.t / 1.15) % 1
    return Frame(replace(_stand(n), left=reach(51 + 0.9 * wring, 67 - 0.8 * wring), right=reach(59 + 0.9 * wring, 67 + 0.8 * wring),
                         squash=0.985 + 0.006 * wring, head_y=1.1, tilt=2.2 * s, turn=9 * s, look=(2.4 * s, 0.6), hip=(0.8 * s, 0.0),
                         lids=eyes("worried"), antenna=-6 * s, chest=0.4),
                 [Effect("sweat", 84 + 1.5 * a, 20 + 20 * a * a, size=0.6 + 0.4 * ease(a * 3), alpha=min(1.0, 6 * a) * (1 - a) ** 0.5)])


# --- dozing off, and back -----------------------------------------------------------------------------

def yawn(n: Now) -> Frame:
    """A long breath in, one arm stretched up and the other hand before its face; then all of it sinks."""
    whole = n.t + n.left
    k = during(n.t, 0.15, whole - 0.25, 0.32)
    out = ease((n.t - whole + 0.35) / 0.3)
    s = math.sin(n.t * 5.0) * k
    pose = replace(_stand(n), squash=1 + 0.06 * k - 0.05 * out, tilt=-6 * k * n.way, lean=1.6 * k * n.way,
                   head_y=-1.6 * k + 2.0 * out, left=up(4 + 5 * s) if k > 0.35 else hang(14),
                   right=reach(64, 53) if k > 0.35 else hang(14),
                   lids=eyes("closed") if k > 0.45 else eyes("sleepy"), beacon=0.45, chest=0.45 + 0.4 * k)
    return Frame(pose)


def nod(n: Now) -> Frame:
    """Sitting, its lids grow heavy, its head sinks; it starts, pretends nothing was, and off it goes."""
    if n.t < 0.12:
        return Frame(replace(_stand(n), squash=0.88, head_y=2.0, left=hang(26), right=hang(26), lids=eyes("sleepy")))
    whole = n.t + n.left
    caught = whole * 0.55  # the moment it starts
    first = ease((n.t - 0.45) / (caught - 0.6))
    if n.t < caught:
        sunk = first
    elif n.t < caught + 0.5:
        sunk = -0.12
    else:
        sunk = ease((n.t - caught - 0.5) / max(0.2, whole - caught - 0.7))
    up_ = caught <= n.t < caught + 0.4
    lid = "wide" if up_ else "closed" if sunk > 0.62 else "sleepy" if sunk > 0.12 or n.t > caught else "soft"
    pose = Fine(sitting=True, head_y=4.2 * sunk, tilt=-9 * sunk * n.way, lean=-1.5 * sunk * n.way, left=hang(16),
                right=hang(16), lids=eyes(lid), look=(0.0, 1.2 * max(0.0, sunk)), beacon=0.35, chest=0.35,
                squash=1 + 0.012 * breath(n.lived), antenna=9.0 if up_ else -10 * sunk * n.way)
    return Frame(pose)


def sleep(n: Now) -> Frame:
    """Slow, deep breaths, its head over to one side; a Z goes up with each one or two."""
    b = math.sin(n.lived * TAU / 4.0)
    late = math.sin((n.lived - 0.45) * TAU / 4.0)
    zs = []
    for i in range(3):
        a = (n.lived / 4.4 + i / 3) % 1
        zs.append(Mark("z", 78 + 20 * a + 1.6 * math.sin(a * 9), 17 - 31 * a, size=0.5 + 0.7 * a,
                       alpha=min(1.0, 5 * a) * (1 - a) ** 0.7, turn=9 * math.sin(a * 7)))
    pose = Fine(sitting=True, squash=1 + 0.024 * b, head_y=4.2 - 1.0 * late, tilt=-9 + 1.1 * b, lean=-1.5, left=hang(16 + 1.5 * b),
                right=hang(16 + 1.5 * b), lids=eyes("closed"), look=(0.0, 1.2), beacon=0.22 + 0.10 * b, chest=0.30 + 0.16 * b,
                antenna=-10.0)
    return Frame(pose, zs)


def wake(n: Now) -> Frame:
    """Up with a start, off the ground; then it shakes the sleep out of its head and blinks."""
    if n.t < 0.40:
        v = n.t / 0.40
        pose = replace(_stand(n), lift=7 * 4 * v * (1 - v), knees=0.7 * math.sin(math.pi * v), squash=1.06, lids=eyes("wide"),
                       left=hang(74), right=hang(74), antenna=-14.0)
        return Frame(pose, [Mark("bang", 80, 2 - 3 * ease(v * 2), size=1.1, alpha=1.0)])
    if n.t < 0.50:
        return Frame(replace(_stand(n), squash=0.87, head_y=2.2, lids=eyes("wide"), left=hang(34), right=hang(34)),
                     dust((n.t - 0.40) / 0.16, 0.8))
    s = math.sin((n.t - 0.5) * TAU * 4.2) * during(n.t, 0.5, max(0.6, n.t + n.left - 0.05), 0.08)
    return Frame(replace(_stand(n), turn=24 * s, body=5 * s, tilt=4 * s, lids=eyes("squint") if abs(s) > 0.2 else eyes("open")))


ACTS: dict[str, Callable[[Now], Frame]] = {
    "wave": wave, "jump": jump, "coffee": coffee, "sit": sit, "work": work, "catch": catch, "drop": drop, "cheer": cheer,
    "dance": dance, "spin": spin, "dizzy": dizzy, "petted": petted, "call": call, "ask": ask, "yes": yes, "look": look, "tap": tap,
    "stretch": stretch, "whistle": whistle, "dangle": dangle, "think": think, "idea": idea, "read": read, "fix": fix, "worried": worried,
    "yawn": yawn, "nod": nod, "sleep": sleep, "wake": wake, "gift": gift, "bow": bow, "conjure": conjure,
}
OWN_HOPS = frozenset(("jump", "cheer", "wake"))  # moves that leave the floor by themselves
FRAMES = {"jump": (24, 24), "cheer": (54, 54), "dance": (72, 72), "yawn": (48, 48), "wake": (30, 30),
          "coffee": (76, 112), "stretch": (62, 62), "spin": (34, 34), "dizzy": (56, 56), "look": (44, 60), "idea": (62, 62), "read": (86, 115),
          "fix": (93, 93), "gift": (130, 130), "bow": (42, 42), "conjure": (48, 48)}  # how long, where it is not as long as the terminal's


def frames(name: str) -> tuple[int, int]:
    """How many frames a move takes in the window, at random between the two."""
    return FRAMES.get(name) or bitmoves.TRAITS[name].frames


def frame(name: str, now: Now, context: bitmoves.Context) -> Frame:
    """The move this frame, with what its life adds (bitmoves.frame for one that has none of its own here): the eyes it
    has, unless the move has its own; its lamp."""
    act = ACTS.get(name)
    if name.startswith("spell "):
        from . import bitspells  # it is made of these acts
        act = functools.partial(bitspells.act, name[6:])
    if act is None:
        return bitmoves.frame(name, context)
    made = act(now)
    pose: Pose = made.pose
    if now.slim:
        pose = replace(pose, tilt=max(-6.0, min(6.0, pose.tilt)), lean=max(-1.0, min(1.0, pose.lean)),
                       squash=max(0.98, pose.squash))
    pose = replace(bitfine.fine(pose), antenna=pose.antenna + context.antenna,
                   beacon=context.beacon if context.beacon_red or pose.beacon == 0.6 else pose.beacon,
                   beacon_colour=bitmoves.RED if context.beacon_red else pose.beacon_colour)
    return Frame(pose, made.effects)
