"""How a session's head holds itself: each state's own way (reading along its lines, a hop for your OK, asleep on one
side), and on top of it what happens to it: a change of state, a message that comes or leaves. Only numbers, in the
head's own radii and degrees; faces.py draws them."""

from __future__ import annotations

import math
import zlib
from dataclasses import dataclass, replace

from .paint import clamp, ease_out

BLINK, LONG = 4.3, 0.2  # seconds: from one blink to the next, a blink
TURN = 1.0  # seconds a change of state is felt
COMES, FELT, LEAVES, SENT = 0.75, 1.35, 0.12, 0.7  # before a message is there and after it; before one leaves and after it
UPRIGHT, LEANS = 10.0, 16.0  # a head smaller than the first on the screen (pixels) stands straight, from the second on it leans
TOGETHER = 10  # so many at rest breathe at the same time
HOP = 0.10  # how high one that needs your OK hops, in its radii
Way = tuple[float, float]
sin, cos, exp = math.sin, math.cos, math.exp


def seed(key: str) -> int:
    """A number of its own for each session: no two blink or look about in step."""
    return zlib.crc32(key.encode("utf-8", "surrogatepass"))


def smooth(x: float) -> float:
    x = clamp(x)
    return x * x * (3 - 2 * x)


@dataclass(frozen=True)
class Pose:
    x: float = 0.0
    y: float = 0.0
    tilt: float = 0.0
    wide: float = 1.0
    tall: float = 1.0
    look_x: float = 0.0  # where it looks, -1 to 1: its face goes a little that way, its eyes further
    look_y: float = 0.0
    lid: float = 1.0  # how open its eyes are
    shaken: float = 0.0  # how a message that comes or goes shakes what it wears (jobgear.shake)
    glad: float = 0.0
    woken: float = 0.0  # how far the eyes of one at rest have opened, for a message
    since: float = 99.0  # seconds since its state changed, and what the clock says: for what it wears (jobgear)
    now: float = 0.0
    startled: float = 0.0  # how far its eyes have gone over to the wide ones of one that needs you, and to one raised
    wonder: float = 0.0
    spin: float = 0.0  # degrees its head has turned round under its hat
    hat: float = 0.0  # its hat off its head, up is less, and how far that has turned
    hat_turn: float = 0.0


STRAIGHT = Pose()
STILL = {
    "working": Pose(look_y=0.55),
    "aside": Pose(look_x=0.75, look_y=-0.7, tilt=3),
    "needs": STRAIGHT,
    "asks": Pose(tilt=6),
    "waiting": STRAIGHT,
    "idle": Pose(tilt=-5, y=0.05, tall=0.965, wide=1.02),
    "stopped": Pose(tilt=-7, y=0.03),
    "closed": STRAIGHT,
}


def lean(seen: float) -> float:
    """How much of its lean a head of this size shows: in a row of small ones none."""
    return clamp((seen - UPRIGHT) / (LEANS - UPRIGHT))


def still(state: str, seen: float = 99.0) -> Pose:
    """How it stands where nothing moves."""
    q = STILL.get(state, STILL["idle"])
    return replace(q, tilt=q.tilt * lean(seen)) if seen >= UPRIGHT else STRAIGHT


def hop(t: float, high: float) -> tuple[float, float]:
    """One hop from t = 0: how high (up is less) and how tall: down first, up, and a soft landing."""
    if t < 0 or t > 0.95:
        return 0.0, 1.0
    if t < 0.14:
        return 0.0, 1 - 0.09 * smooth(t / 0.14)
    if t < 0.50:
        u = (t - 0.14) / 0.36
        return -high * 4 * u * (1 - u), 0.91 + 0.13 * smooth(u * 3) - 0.04 * smooth((u - 0.6) / 0.4)
    soft = max(0.0, t - 0.57)
    return 0.0, 1 - 0.09 * smooth((t - 0.50) / 0.07) * exp(-9 * soft) * cos(17 * soft)


LINES = ((-0.85, 0.35), (-0.3, 0.35), (0.3, 0.35), (0.85, 0.35), (-0.85, 0.6), (-0.2, 0.6), (0.5, 0.6), (-0.85, 0.85),
         (-0.2, 0.85), (0.45, 0.85), (0.45, 0.85), (0.1, -0.55), (0.1, -0.55), (0.1, -0.55))


def looking(key: str, now: float) -> Way:
    """Where one at work looks (-1 to 1 each way): along a line in a few quick looks, back, the next line; after three
    of them up for a moment."""
    own = seed(key)
    step, part = divmod(now / (0.36 + own % 7 * 0.012) + own % 997 / 10.3, 1.0)
    a, b, go = LINES[int(step - 1) % 14], LINES[int(step) % 14], ease_out(clamp(part / 0.38))
    return a[0] + (b[0] - a[0]) * go, a[1] + (b[1] - a[1]) * go


GAZES = frozenset({(0.0, 0.0), *LINES, (0.75, -0.7), (-0.55, 0.35), (0.25, 0.0), (-0.15, 0.0)})  # where they look for a while


def gaze_at(q: Pose) -> Way | None:
    """Where its open eyes rest, one of a few places; None: they move, blink or are at something else."""
    at = round(q.look_x, 3) + 0.0, round(q.look_y, 3) + 0.0
    return at if q.lid >= 1 and not (q.woken or q.glad or q.startled or q.wonder) and at in GAZES else None


def openness(key: str, now: float, every: float = BLINK, long: float = LONG) -> float:
    """How open its eyes are: shut for a moment every few seconds, each at a time of its own; some blink twice."""
    own = seed(key)
    since = (now + own % 4300 / 1000.0) % every
    if own % 3 == 0 and long < 0.3 and 0.27 < since < 0.27 + long:
        since -= 0.27
    return abs(since - long / 2) / (long / 2) if since < long else 1.0


def own_way(state: str, key: str, now: float) -> Pose:
    """What it does by itself, over and over."""
    q, own = STILL.get(state, STILL["idle"]), seed(key)
    phase = own % 1000 / 1000.0
    if state == "working":  # reads
        lx, ly = looking(key, now)
        return replace(q, y=0.025 * ly, tilt=2.4 * lx, look_x=lx, look_y=ly, lid=openness(key, now),
                       tall=1 + 0.010 * sin(now * 2.6 + phase * 6))
    if state == "aside":  # keeps an eye on what runs beside it, and now and then looks at its own
        t = (now + phase * 5) % 5.2
        back = smooth(t / 0.2) - smooth((t - 1.1) / 0.25)
        return replace(q, look_x=q.look_x + (-0.55 - q.look_x) * back, look_y=q.look_y + (0.35 - q.look_y) * back, tilt=3 - 5 * back,
                       lid=openness(key, now), tall=1 + 0.012 * sin(now * 1.9 + phase * 6))
    if state == "needs":  # hops for your OK
        t = (now + phase * 0.8) % 2.5
        y, tall = hop(t, HOP)
        return replace(q, y=y, tall=tall, lid=openness(key, now),
                       tilt=4 * exp(-4 * (t - 0.5)) * sin(13 * (t - 0.5)) if t > 0.5 else 0.0)
    if state == "asks":  # its head to one side, then to the other
        t = (now + phase * 4) % 6.0
        over = smooth(t / 0.45) - smooth((t - 3.0) / 0.45)
        return replace(q, tilt=7 - 4 * over + 0.8 * sin(now * 1.7), look_x=0.25 - 0.4 * over, lid=openness(key, now),
                       tall=1 + 0.012 * sin(now * 1.8))
    if state == "waiting":  # breathes, and looks up whether you come
        turn, t = divmod(now + phase * 7, 7.4)
        up = smooth(t / 0.35) - smooth((t - 1.9) / 0.4)
        return replace(q, look_x=0.35 * sin(turn * 2.4) * up, look_y=-0.5 * up, lid=openness(key, now, 5.6, 0.34),
                       tall=1 + 0.020 * sin(now * 1.6 + phase * 6))
    if state == "idle":
        breath = sin(now * 1.25 + phase * 6)
        return replace(q, tall=q.tall + 0.034 * breath, tilt=q.tilt + 1.2 * breath)
    if state == "stopped":  # once in a while it tries
        t = (now + phase * 6) % 6.5
        return replace(q, tilt=q.tilt + 5 * sin(t * 26) * (1 - t / 0.6)) if t < 0.6 else q
    return q


def pose(state: str, key: str, now: float, *, seen: float = 99.0, stir: float = 1.0, since: float = 99.0,
         came: float = 99.0, way: Way = (0.0, 0.0), went: float = 99.0, out: Way = (0.0, 0.0)) -> Pose:
    """How it stands now. stir: how much of its own way it goes (0: it stands still). since: seconds since its state
    changed. came, went: since a message was there and since one left (under 0: until then); way and out: a unit step
    towards where that comes from and goes to."""
    q = own_way(state, key, now) if stir > 0 else STILL.get(state, STILL["idle"])
    q = mix(STILL.get(state, STILL["idle"]), q, stir)
    x, y, tilt, _, tall, lx, ly, lid, shaken, glad, woken = _parts(q)[:MOVES]
    if since < TURN:  # a quick gather and a soft let go
        soft = max(0.0, since - 0.08)
        tall -= 0.15 * smooth(since / 0.08) * exp(-7 * soft) * cos(15 * soft)
    if -COMES < came < FELT:
        wx, wy = way
        u = smooth((came + COMES) / 0.3) * (1 - smooth(came / 0.12))  # it sees it come, and leans to it
        x, y = x + 0.07 * wx * u, y + 0.05 * wy * u
        if came < 0:
            lx, ly, tilt, lid, woken = lx + (wx - lx) * u, ly + (wy - ly) * u, tilt + (4 * wx - tilt) * u, lid + (1 - lid) * u, u
        else:
            push = exp(-7 * came) * cos(13 * came) * smooth(came / 0.05)
            x, y = x - 0.15 * wx * push, y - 0.11 * wy * push
            tall -= 0.12 * exp(-7 * came) * cos(14 * came) * smooth(came / 0.05)
            hold = 1 - smooth((came - 1.0) / 0.35)
            lx, ly = lx + ((0.35 + 0.65 * u) * wx - lx) * hold, ly + (0.1 + (wy - 0.1) * u - ly) * hold
            tilt = tilt * (1 - hold) + hold * (4 * wx * u + 5 * sin(came * 9) * exp(-2.4 * came))
            glad, lid, woken = smooth(came / 0.12) * hold, lid + (1 - lid) * hold, hold
            shaken += 0.35 * exp(-3.2 * came) * sin(17 * came)
    if -LEAVES < went < SENT:
        wx, wy = out
        back = smooth((went + LEAVES) / LEAVES) * (1 - smooth(went / 0.08))
        thrown = smooth(went / 0.09) * exp(-5 * max(0.0, went - 0.09)) * (1 - smooth((went - 0.5) / 0.2))
        x, y, tilt = x + wx * (0.10 * thrown - 0.06 * back), y + wy * (0.09 * thrown - 0.05 * back), tilt + wx * (5 * thrown - 3 * back)
        u = smooth((went + LEAVES) / LEAVES) * (1 - smooth((went - 0.3) / 0.3))
        lx, ly, tall, woken = lx + (wx - lx) * u, ly + (wy - ly) * u, tall - 0.05 * back, max(woken, u)
        shaken -= 0.2 * wx * thrown
    return Pose(x, y, tilt * lean(seen), 1 + (1 - tall) * 0.75, tall, max(-1.0, min(1.0, lx)), max(-1.0, min(1.0, ly)), lid, shaken, glad, woken, min(since, 99.0), now)


def hops(key: str, now: float, seen: float) -> bool:
    """Whether one that needs your OK is in the middle of a hop that wants quick frames: a small one's is a pixel or two high,
    and the clock's own beat does."""
    return HOP * seen > 2.2 and 0.08 < (now + seed(key) % 1000 / 1000.0 * 0.8) % 2.5 < 0.75


def zed(key: str, now: float) -> float:
    """How far up the z of one asleep is (0 to 1; over 1: there is none): one every second breath or so."""
    return (now + seed(key) % 10000 / 1000.0) % 10.06 / 2.2


def in_turn(key: str, now: float, resting: int) -> float:
    """How much one at rest breathes (0 to 1): of many at rest TOGETHER at a time, the others hold still till it is their
    turn, a few breaths later. That keeps a full space as light as a small one."""
    if resting <= TOGETHER:
        return 1.0
    round_ = 4 * 5.03
    t, long = (now + seed(key) % 9973 / 9973.0 * round_) % round_, round_ * TOGETHER / resting
    return smooth(t / 1.2) * (1.0 - smooth((t - long + 1.2) / 1.2))


def beats(state: str, key: str, now: float, seen: float) -> int:
    """Every which beat of the clock (15 a second) a head is drawn anew: one that waits or rests only breathes most of
    the time, too slowly for the eye to miss the rest."""
    phase = seed(key) % 1000 / 1000.0
    if state == "waiting":
        t = (now + phase * 7) % 7.4
        quick = t < 0.45 or 1.8 < t < 2.4 or (now + 0.1 + seed(key) % 4300 / 1000.0) % 5.6 < 0.5
    elif state == "stopped":
        quick = (now + 0.1 + phase * 6) % 6.5 < 0.8
    elif state == "idle":
        if zed(key, now) < 1.09:  # its z goes up: less than a pixel at a time
            return 3
        quick = False
    else:
        return 1
    slow = 180.0 if state == "waiting" else 110.0
    return 1 if quick else max(1, min(12, round(slow / max(1.0, seen))))  # a third of a pixel at most


def mix(a: Pose, b: Pose, u: float) -> Pose:
    """From one pose to another."""
    if u <= 0 or u >= 1:
        return b if u >= 1 else a
    parts = [s + (m - s) * u for s, m in zip(_parts(a), _parts(b), strict=True)]
    return Pose(*parts[:MOVES], b.since, b.now, *parts[MOVES:])


MOVES = 11  # of the parts are what every head does; the others only one that hears something (reacts)


def _parts(q: Pose) -> tuple[float, ...]:
    return q.x, q.y, q.tilt, q.wide, q.tall, q.look_x, q.look_y, q.lid, q.shaken, q.glad, q.woken, q.startled, q.wonder, q.spin, q.hat, q.hat_turn


def turned_to(q: Pose, gaze: tuple[float, float, float] | None, smile: float = 0.0) -> Pose:
    """The same, but its eyes on something: gaze: a unit step towards it, and how glad it is of it (0 to 1)."""
    if gaze is None:
        return replace(q, glad=max(q.glad, smile)) if smile else q
    return replace(q, look_x=gaze[0], look_y=gaze[1], lid=1.0, woken=1.0, glad=max(q.glad, gaze[2], smile))
