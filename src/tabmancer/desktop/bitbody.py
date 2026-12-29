"""Bit's weight in the window: between the pose a move asks for and the one that is seen. Every part follows on a spring
of its own (SPRINGS), so a move comes out of the last one as one motion: the head first, the body after it, the arms
with a little swing past where they go, the antenna last. A part that is wanted somewhere else all at once sets off
slowly (SOFT). While it goes along the floor its legs are driven by the way gone: a foot on the floor stays where it is
(Gait), and it sets off and stops in small steps (Glide).

It costs nothing once everything is where it should be: Body.settled, and the very pose asked for is the picture."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace

from ..bitart import Arm, Pose
from . import bitfine
from .bitfine import EYES, LOOKS, SIGNS, Fine, fine

DT = 1 / 30  # a frame of Bit's life
PARTS = 4  # steps of a spring a frame
TAU = math.tau
Numbers = tuple[float, ...]

# how quick (turns a second) and how much it swings past (1: not at all)
SPRINGS: dict[str, tuple[float, float]] = {
    "turn": (3.6, 0.85), "body": (3.2, 0.85), "tilt": (3.2, 0.6), "head_y": (4.6, 0.6), "lean": (3.4, 0.7),
    "hip": (3.4, 0.75), "squash": (6.5, 0.55), "look": (7.5, 0.95), "left": (6.5, 0.66), "right": (6.5, 0.66),
    "lids": (9.0, 1.0), "sit": (5.0, 1.0), "knees": (6.0, 0.85), "lamps": (9.0, 1.0),
}
# a leap this large in what is wanted is taken slowly at first: so many seconds longer a unit of it, at most
SOFT: dict[str, tuple[float, float, float]] = {
    "left": (16, 0.0020, 0.52), "right": (16, 0.0020, 0.52), "turn": (12, 0.003, 0.26), "tilt": (4, 0.010, 0.24),
    "lean": (4, 0.010, 0.24), "lift": (3, 0.02, 0.22), "feet": (2.6, 0.02, 0.14),
}
CLOSE = {"turn": 0.4, "body": 0.4, "tilt": 0.2, "lean": 0.2, "left": 0.7, "right": 0.7, "squash": 0.002, "sit": 0.01,
         "knees": 0.01, "lamps": 0.02}  # nearer than this, and as slow, is there (the others: NEAR)
NEAR = 0.06
TWIST = 38.0  # degrees the body may be behind the head
CAPE = (1.5, 0.45)  # its cape: how often a second it would swing, and how soon that dies down
STAFF, GHOSTLY = 0.32, 0.9  # seconds its staff, and its ghost, takes to come or go
SAT = 3.0 + bitfine.UP  # how much lower the body is, sitting (bitfine.Drawing)
ANTENNA = (3.0, 0.26)
BLINK = 6  # frames: shut quickly, open again a little slower
SHUT = (0.55, 1.0, 1.0, 0.62, 0.25, 0.06)


def smooth(x: float) -> float:
    """0 to 1, slow to start and slow to stop (the springs take the last of a jolt out of it)."""
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def polar(side: int, arm: Arm, pose: Pose) -> Numbers:
    """An arm as where its upper and its lower half point (degrees out from straight down) and how long they are."""
    sx, sy = bitfine.shoulder(side)
    (ex, ey), (hx, hy) = bitfine.limb(side, arm, pose)

    def way(ax: float, ay: float, bx: float, by: float) -> tuple[float, float]:
        out = math.degrees(math.atan2(side * (bx - ax), by - ay))
        return out + 360 if out < -145 else out, math.hypot(bx - ax, by - ay)  # up is past the outside, never through it

    (upper, long), (lower, short) = way(sx, sy, ex, ey), way(ex, ey, hx, hy)
    return upper, lower, long, short


def placed(side: int, numbers: Numbers, front: bool) -> Arm:
    upper, lower, long, short = numbers
    sx, sy = bitfine.shoulder(side)
    ex, ey = sx + side * math.sin(math.radians(upper)) * long, sy + math.cos(math.radians(upper)) * long
    return Arm("bent", to=(ex + side * math.sin(math.radians(lower)) * short, ey + math.cos(math.radians(lower)) * short),
               elbow=(ex, ey), front=front)


def _eyes(pose: Fine) -> tuple[Numbers, Numbers]:
    if pose.lids is not None:
        return pose.lids[0].numbers(), pose.lids[1].numbers()
    if pose.eyes == "wink":
        return EYES["happy"].numbers(), EYES["open"].numbers()
    eye = EYES.get(pose.eyes, EYES["open"]).numbers()
    return eye, eye


def shut(eye: bitfine.Eye, share: float) -> bitfine.Eye:
    """An eye so far shut, whatever its shape: it goes flat, and a little down and wider. A smiling one stays one."""
    k = 1 - 0.8 * share
    return bitfine.Eye(eye.w + (5.0 - eye.w) * share, eye.h * k, eye.top * k, eye.tilt * k, eye.bow * k, eye.low * k,
                       eye.lbow * k, eye.y + (1.9 - eye.y) * share, eye.r + (1.0 - eye.r) * share,
                       eye.thick * (1 - 0.4 * share))


def _arched(lids: Sequence[float]) -> tuple[bool, ...]:
    """Which of the two eyes are an arc (glad, asleep), not a pane."""
    half = len(lids) // 2
    return tuple(bitfine.Eye(*eye).thick > 1.0 for eye in (lids[:half], lids[half:]))


class Glide:
    """How far Bit is seen behind where it is on its floor, in pixels: it gets under way and comes to a stop, where
    its life goes and stands from one frame to the next."""

    def __init__(self) -> None:
        self.off = self.speed = self.pace = 0.0

    def step(self, gone: float) -> float:
        """A frame in which it went this far; how far it was seen to go."""
        self.pace = max(abs(gone) / DT, self.pace * 0.85)  # running, it follows closer: not far behind
        stiff = TAU * max(3.0, min(9.0, self.pace / 32))
        h, seen = DT / PARTS, 0.0
        for _ in range(PARTS):
            self.speed += (-stiff * stiff * self.off - 2 * stiff * self.speed) * h
            self.off += self.speed * h - gone / PARTS
            seen += self.speed * h
        if not gone and abs(self.off) < 0.3 and abs(self.speed) < 6:
            seen -= self.off
            self.off = self.speed = self.pace = 0.0
        return seen


@dataclass(frozen=True)
class Step:
    """Its legs this frame: each foot ahead, lifted and turned; how far it is into walking (0 to 1), the swing of its
    arms (-1 to 1) and the bob of its body."""
    ahead: tuple[float, float] = (0.0, 0.0)
    lifted: tuple[float, float] = (0.0, 0.0)
    pitch: tuple[float, float] = (0.0, 0.0)
    walking: float = 0.0
    swing: float = 0.0
    bob: float = 0.0
    air: float = 0.0


class Gait:
    """The legs of a walk or a run. A foot on the floor goes back under the body as fast as Bit goes on, so it stays
    where it was set down; the faster it goes the longer its steps, and running, neither foot is down for a while."""
    STRIDE = 30.0  # design pixels two steps take, strolling
    DOWN = 0.56  # how much of a stride a foot is down, strolling...
    REACH = 11.0  # ...and how far ahead it can be set down at most
    LEAST = 9.5  # frames a stride takes at least

    def __init__(self) -> None:
        self.at = 0.0  # how far into a stride
        self.walking = 0.0
        self.way = 1

    def step(self, gone: float) -> Step:
        """A frame in which it was seen to go so many design pixels."""
        speed = abs(gone)
        if speed > 0.02:
            self.way = 1 if gone > 0 else -1
        goal = min(1.0, speed / 1.5)
        self.walking += (goal - self.walking) * (0.5 if goal > self.walking else 0.65)
        if goal == 0 and self.walking < 0.03:
            self.walking = 0.0
            self.at = 0.0 if self.at < 0.25 or self.at > 0.75 else 0.5  # sets off again on either foot
            return Step()
        amount = max(0.12, self.walking)
        stride = max(self.STRIDE, speed * self.LEAST)
        self.at = (self.at + min(1 / self.LEAST, speed / (stride * amount))) % 1
        down = min(self.DOWN, 2 * self.REACH / stride)
        reach = stride * down / 2 * self.walking
        high = 4.6 + 2.4 * min(1.0, max(0.0, stride / self.STRIDE - 1))
        ahead, lifted, pitch = [], [], []
        for off in (0.0, 0.5):
            u = (self.at + off) % 1
            if u < down:
                k = u / down
                ahead.append(reach * (1 - 2 * k))
                lifted.append(0.0)
                turned = -14 * max(0.0, 1 - k * 5) + 20 * max(0.0, (k - 0.78) / 0.22)
            else:
                k = (u - down) / (1 - down)
                eased = k * k * (3 - 2 * k)
                ahead.append(reach * (-1 + 2 * eased))
                lifted.append(high * math.sin(math.pi * k) ** 0.8 * self.walking)
                turned = 20 - 34 * min(1.0, eased * 1.1)
            pitch.append(self.way * turned * self.walking)
        flight = max(0.0, 0.5 - down) * 2
        return Step((ahead[0] * self.way, ahead[1] * self.way), (lifted[0], lifted[1]), (pitch[0], pitch[1]),
                    self.walking, math.sin(self.at * TAU + 0.9), math.cos(self.at * 2 * TAU + 0.5),
                    flight * 4.0 * max(0.0, math.sin((self.at * 2 - down * 2) * TAU)) * self.walking)


class Body:
    """Bit as it is seen, a frame at a time: step towards the pose wanted, show it."""

    def __init__(self) -> None:
        self.now: dict[str, list[float]] = {}
        self.speed: dict[str, list[float]] = {}
        self.wanted: dict[str, Numbers] = {}
        self.eased: dict[str, tuple[Numbers, int, float]] = {}  # a leap: how far off it was, when, for how long
        self.antenna = self.antenna_speed = 0.0
        self.legs = Step()
        self.gait = Gait()
        self.beat = 0
        self.blinked = -BLINK
        self.was: tuple[float, float] | None = None  # its head's own speed last frame, for the antenna
        self.held: str | None = None  # what it holds is seen, once its hands are there
        self.reached = 0
        self.settled = False
        self.staff = 1.0  # how much of its staff is there: it comes and goes by growing, never at once
        self.cape = [0.0, 0.0]  # blown across and down, on springs of their own: the cloth is behind the rest of it
        self.cape_speed = [0.0, 0.0]
        self.wave = self.ghost = 0.0

    # --- what is wanted ---

    @staticmethod
    def goals(pose: Fine) -> dict[str, Numbers]:
        dx, dy = LOOKS.get(pose.eyes, (0.0, 0.0))
        left, right = _eyes(pose)
        return {
            "turn": (pose.turn,), "body": (pose.turn if pose.body is None else pose.body,), "tilt": (pose.tilt,),
            "head_y": (pose.head_y,), "lean": (pose.lean,), "hip": pose.hip, "squash": (pose.squash,),
            "look": (pose.look[0] + dx, pose.look[1] + dy), "left": polar(-1, pose.left, pose),
            "right": polar(1, pose.right, pose), "lids": left + right, "sit": (1.0 if pose.sitting else 0.0,),
            "knees": (1.0 if pose.tucked else pose.knees,), "lamps": (pose.beacon, pose.chest), "lift": (pose.lift,),
            "feet": (pose.left_foot, pose.right_foot),
        }

    def snap(self, pose: Pose) -> None:
        """There at once: its first picture, and with motion off."""
        self.wanted = self.goals(fine(pose))
        self.now = {name: list(goal) for name, goal in self.wanted.items()}
        self.speed = {name: [0.0] * len(goal) for name, goal in self.wanted.items()}
        self.eased = {}
        self.antenna, self.antenna_speed, self.was = pose.antenna, 0.0, None
        self.legs, self.gait = Step(), Gait()
        self.blinked, self.held = self.beat - BLINK, pose.prop
        self.staff, self.cape, self.cape_speed, self.wave = bitfine.staff_of(pose), [0.0, 0.0], [0.0, 0.0], 0.0
        self.ghost = getattr(pose, "ghost", 0.0)
        self.settled = True

    # --- a frame ---

    def step(self, pose: Pose, gone: float = 0.0, quick: float = 1.0, hard: tuple[str, ...] = (), dt: float = DT,
             wind: tuple[float, float] = (0.0, 0.0)) -> None:
        """A frame on towards this pose. gone: design pixels it was seen to go along its floor; quick: how much
        quicker it answers (thrown, falling); hard: the parts that are there at once (its body as it lands); dt: how long the frame is; wind: what
        blows its cape besides its own walk, across and down, each -1 to 1."""
        wanted = fine(pose)
        if not self.now:
            self.snap(pose)
        self.beat += 1
        self.legs = self.gait.step(gone)
        goals = self.goals(wanted)
        there, turned = True, goals["turn"]
        for name, goal in goals.items():
            now, speed = self.now[name], self.speed[name]
            if name == "turn":  # the short way round
                goal = turned = (now[0] + (goal[0] - now[0] + 180) % 360 - 180,)
            if name in ("left", "right"):
                goal = self.round_by(name, goal)
            if name == "body":  # after the head, not with it
                twist = (goal[0] - goals["turn"][0] + 180) % 360 - 180
                goal, aim = (turned[0] + twist,), (self.now["turn"][0] + twist,)
            elif name in SOFT and name not in hard:
                aim = self.soften(name, goal)
            else:
                aim = goal
                self.eased.pop(name, None)
            if name == "turn" and abs(goal[0] - self.wanted.get(name, goal)[0]) % 360 > 22 and wanted.eyes in EYES and not any(_arched(goals["lids"])):
                self.blink()  # it blinks as it turns round
            if name == "lids" and _arched(self.now[name]) != _arched(goal):  # from a pane to an arc: behind a blink
                self.blink()
                if self.beat == self.blinked:
                    continue
                if self.beat - self.blinked > 2:  # one was just opening: shut again
                    self.blinked = self.beat - 1
                self.now[name], self.speed[name] = list(goal), [0.0] * len(goal)
            self.wanted[name] = goal
            if name not in SPRINGS or name in hard:
                self.now[name], self.speed[name] = list(aim), [0.0] * len(aim)
                there = there and name not in self.eased
                continue
            often, ease = SPRINGS[name]
            stiff, h = TAU * often * quick, dt / PARTS
            close = CLOSE.get(name, NEAR)
            for i, target in enumerate(aim):
                value, v = now[i], speed[i]
                for _ in range(PARTS):
                    v = (v + stiff * stiff * (target - value) * h) / (1 + 2 * ease * stiff * h)  # holds, however quick
                    value += v * h
                now[i], speed[i] = value, v
                there = there and abs(goal[i] - value) < close and abs(v) * dt < close
        behind = self.now["body"][0] - self.now["turn"][0]
        if abs(behind) > TWIST:
            self.now["body"][0] = self.now["turn"][0] + math.copysign(TWIST, behind)
        there = self.sway(wanted, gone) and there
        self.hold(wanted, goals)
        there = self.dress(wanted, gone, wind, dt) and there
        self.settled = there and self.legs.walking == 0 and self.beat - self.blinked >= BLINK
        if self.settled:
            blinked, beat = self.blinked, self.beat
            self.snap(pose)
            self.blinked, self.beat = blinked, beat

    def dress(self, wanted: Fine, gone: float, wind: tuple[float, float], dt: float) -> bool:
        """Its cape after it, its staff grown or gone, its ghost come or gone; whether all of that is over."""
        on, bob = self.legs.walking, self.legs.bob
        across = wind[0] - max(-0.6, min(0.6, gone * 0.1)) + wanted.blown[0]
        down = wind[1] + 0.05 * bob * on + wanted.blown[1]
        down -= 0.25 * max(-1.0, min(1.0, self.speed["lift"][0] * DT * 0.4))
        turning = self.speed["body"][0] * DT
        across -= max(-0.4, min(0.4, turning * 0.02))
        stiff, still = TAU * CAPE[0], True
        for i, target in enumerate((max(-1.0, min(1.0, across)), max(-1.0, min(1.0, down)))):
            h = dt / PARTS
            for _ in range(PARTS):
                self.cape_speed[i] = (self.cape_speed[i] + stiff * stiff * (target - self.cape[i]) * h) / (1 + 2 * CAPE[1] * stiff * h)
                self.cape[i] += self.cape_speed[i] * h
            still = still and abs(target) < 0.02 and abs(self.cape[i]) < 0.02 and abs(self.cape_speed[i]) * dt < 0.02
        self.wave = (self.wave + dt * (4.0 + 9.0 * min(1.0, math.hypot(*self.cape)))) % TAU
        goal = bitfine.staff_of(wanted)
        busy = goal > self.staff and self.held is not None  # not out while something is still in its hands
        self.staff += 0.0 if busy else max(-dt / STAFF, min(dt / STAFF, goal - self.staff))
        self.ghost += max(-dt / GHOSTLY, min(dt / GHOSTLY, wanted.ghost - self.ghost))
        return still and abs(goal - self.staff) < 1e-6 and abs(wanted.ghost - self.ghost) < 1e-6

    def round_by(self, name: str, goal: Numbers) -> Numbers:
        """An arm folded up to its face: up from its side it comes across the body, but down from over the head past the
        outside, and the same ways back. So its angles, or a whole turn more, whichever is nearer."""
        upper, lower = self.now[name][:2]
        far = abs(goal[0] - upper) + abs(goal[1] - lower)
        if goal[0] < -90 and abs(goal[0] + 360 - upper) + abs(goal[1] + 360 - lower) < far:
            return goal[0] + 360, goal[1] + 360, *goal[2:]
        if upper > 215 and abs(goal[0] - upper + 360) + abs(goal[1] - lower + 360) < far:
            self.now[name][:2] = [upper - 360, lower - 360]
            was = self.wanted[name]
            self.wanted[name] = (was[0] - 360, was[1] - 360, *was[2:])
        return goal

    def soften(self, name: str, goal: Numbers) -> Numbers:
        """Where a part is to go this frame: after a leap, from where it was wanted before to there, eased."""
        least, longer, most = SOFT[name]
        was = self.wanted.get(name, goal)
        left: Numbers = (0.0,) * len(goal)
        if name in self.eased:
            off, since, long = self.eased[name]
            share = 1 - smooth((self.beat - since) * DT / long)
            left = tuple(o * share for o in off)
            if share <= 0:
                del self.eased[name]
        leap = max(abs(a - b) for a, b in zip(goal, was, strict=True))
        if leap > least:
            left = tuple(w - g + o for w, g, o in zip(was, goal, left, strict=True))
            self.eased[name] = (left, self.beat, min(most, 0.12 + leap * longer))
        return tuple(g + o for g, o in zip(goal, left, strict=True))

    def sway(self, wanted: Fine, gone: float) -> bool:
        """The antenna: bent back by what its foot does, and swinging out. Whether it has come to rest."""
        speed = (gone + self.speed["hip"][0] * DT + self.speed["tilt"][0] * DT * 0.5,
                 self.speed["head_y"][0] * DT)
        pushed = (0.0, 0.0) if self.was is None else (speed[0] - self.was[0], speed[1] - self.was[1])
        self.was = speed
        often, ease = ANTENNA
        stiff, h = TAU * often, DT / PARTS
        self.antenna_speed -= max(-90.0, min(90.0, pushed[0] * 34))
        for _ in range(PARTS):
            self.antenna_speed += (stiff * stiff * (wanted.antenna - self.antenna)
                                   - 2 * ease * stiff * self.antenna_speed) * h
            self.antenna += self.antenna_speed * h
        self.antenna = max(-40.0, min(40.0, self.antenna))
        return abs(self.antenna - wanted.antenna) < 0.7 and abs(self.antenna_speed) * DT < 0.7

    def hold(self, wanted: Fine, goals: dict[str, Numbers]) -> None:
        """What it holds comes into sight with its hands there, not in the air before them."""
        if wanted.prop in (None, "bulb", "gear", "dots", "opened") or wanted.prop == self.held:  # those are in no hand
            self.held, self.reached = wanted.prop, 0
            return
        self.reached += 1
        off = max(math.dist(self.hand(side), bitfine.limb(side, arm, wanted)[1])
                  for side, arm in ((-1, wanted.left), (1, wanted.right)))
        if off < 7 or self.reached > 8:
            self.held, self.reached = wanted.prop, 0

    def hand(self, side: int) -> tuple[float, float]:
        return placed(side, tuple(self.now["left" if side < 0 else "right"]), False).to

    def blink(self) -> None:
        if self.beat - self.blinked >= BLINK:
            self.blinked, self.settled = self.beat, False

    # --- the picture ---

    def show(self, pose: Pose) -> Fine:
        """The pose as it is seen now; its signs, colours and what it holds as this pose has them."""
        wanted = fine(pose)
        if not self.now:
            self.snap(pose)
        if self.settled:
            return wanted
        now, legs = self.now, self.legs
        left, right = placed(-1, tuple(now["left"]), wanted.left.front), placed(1, tuple(now["right"]), wanted.right.front)
        half = len(now["lids"]) // 2
        lids = (bitfine.Eye(*now["lids"][:half]), bitfine.Eye(*now["lids"][half:]))
        since = self.beat - self.blinked
        if 0 <= since < BLINK:
            lids = (shut(lids[0], SHUT[since]), shut(lids[1], SHUT[since]))
        at = wanted.prop_at
        if wanted.prop not in ("laptop", "bulb", "gear", "dots", "opened") and at != (0.0, 0.0):  # it goes where its hands are
            moved = [(got.to[0] - to[0], got.to[1] - to[1]) for side, arm, got in ((-1, wanted.left, left),
                                                                                  (1, wanted.right, right))
                     if arm.kind != "hang" and arm.front for to in (bitfine.limb(side, arm, wanted)[1],)]
            if moved:
                at = (at[0] + sum(m[0] for m in moved) / len(moved), at[1] + sum(m[1] for m in moved) / len(moved))
        sat = SAT * (now["sit"][0] - (1.0 if wanted.sitting else 0.0))
        signs = wanted.lids is None and wanted.eyes in SIGNS
        return replace(
            wanted, lift=max(-1.8, now["lift"][0]) + legs.air, squash=now["squash"][0], turn=now["turn"][0] % 360,
            body=now["body"][0] % 360, lean=now["lean"][0], tilt=now["tilt"][0], head_y=now["head_y"][0],
            antenna=self.antenna, bend=(self.antenna - wanted.antenna) * 0.5,
            hip=(now["hip"][0], now["hip"][1] + sat), steps=(wanted.steps[0] + legs.ahead[0],
                                                             wanted.steps[1] + legs.ahead[1]),
            left_foot=max(0.0, now["feet"][0]) + legs.lifted[0], right_foot=max(0.0, now["feet"][1]) + legs.lifted[1],
            pitch=(wanted.pitch[0] + legs.pitch[0], wanted.pitch[1] + legs.pitch[1]), knees=max(0.0, now["knees"][0]),
            tucked=False, left=left, right=right, eyes=wanted.eyes if signs else "open", lids=None if signs else lids,
            look=(now["look"][0], now["look"][1]), beacon=now["lamps"][0], chest=now["lamps"][1],
            prop=wanted.prop if wanted.prop == self.held else None, prop_at=at, staff=smooth(self.staff),
            blown=(max(-1.0, min(1.0, self.cape[0])), max(-1.0, min(1.0, self.cape[1]))), wave=self.wave, ghost=smooth(self.ghost))
