"""Bit in its game (game.py), as a function of the clock alone: the same moment is the same picture, whatever was seen
before. Its poses are the window's own (bitacts, bitair); between two of them it goes from one to the other here, as
bitbody's springs do in the window."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import replace
from types import SimpleNamespace

from PySide6.QtGui import QPainter

from ... import bitart
from ...bitart import Arm, Frame
from .. import bitacts, bitair, bitbody, bitfine
from ..bitacts import Now, eyes, hang
from ..bitfine import EYES, LOOKS, SIGNS, Eye, Fine, fine

FPS = 30
Act = Callable[[float], Frame]
_PAIRS = ("look", "hip", "steps", "pitch")
_ONES = ("lift", "squash", "lean", "tilt", "head_y", "antenna", "left_foot", "right_foot", "beacon", "chest", "knees")


def smooth(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def back(u: float) -> float:
    """0 to 1 and a little past it."""
    u = max(0.0, min(1.0, u)) - 1
    return 1 + 2.7 * u ** 3 + 1.7 * u ** 2


def mix(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def _lids(pose: Fine) -> tuple[Eye, Eye]:
    if pose.lids is not None:
        return pose.lids
    one = EYES.get(pose.eyes, EYES["open"])
    return (EYES["happy"], EYES["open"]) if pose.eyes == "wink" else (one, one)


def _look(pose: Fine) -> tuple[float, float]:
    dx, dy = LOOKS.get(pose.eyes, (0.0, 0.0))
    return pose.look[0] + dx, pose.look[1] + dy


def between(a: Frame, b: Frame, u: float) -> Frame:
    """Bit on its way from one pose to another, u of it gone."""
    if u <= 0 or a is b:
        return a
    if u >= 1:
        return b
    one, two = fine(a.pose), fine(b.pose)
    near = two if u >= 0.5 else one
    one, two = replace(one, look=_look(one), knees=1.0 if one.tucked else one.knees), \
        replace(two, look=_look(two), knees=1.0 if two.tucked else two.knees)
    more: dict = {name: mix(getattr(one, name), getattr(two, name), u) for name in _ONES}
    more |= {name: tuple(mix(x, y, u) for x, y in zip(getattr(one, name), getattr(two, name), strict=True)) for name in _PAIRS}
    more["turn"] = one.turn + ((two.turn - one.turn + 180) % 360 - 180) * u
    bodies = [f.turn if f.body is None else f.body for f in (one, two)]
    more["body"] = bodies[0] + ((bodies[1] - bodies[0] + 180) % 360 - 180) * u
    more["hip"] = (more["hip"][0], more["hip"][1] + bitbody.SAT * (mix(one.sitting, two.sitting, u) - near.sitting))
    for name, side in (("left", -1), ("right", 1)):
        arms = [bitbody.polar(side, getattr(f, name), f) for f in (one, two)]
        more[name] = bitbody.placed(side, tuple(mix(x, y, u) for x, y in zip(*arms, strict=True)), getattr(near, name).front)
    signs = near.lids is None and near.eyes in SIGNS
    pairs = tuple(zip(_lids(one), _lids(two), strict=True))
    if any((x.thick > 1) != (y.thick > 1) for x, y in pairs):  # from open eyes to smiling ones: behind a blink
        lids = tuple(bitbody.shut(x if u < 0.5 else y, 1 - abs(2 * u - 1)) for x, y in pairs)
    else:
        lids = tuple(x.to(y, u) for x, y in pairs)
    clear = abs(2 * u - 1)
    marks = [replace(e, alpha=e.alpha * clear) for e in (b if u >= 0.5 else a).effects]
    return Frame(replace(near, eyes=near.eyes if signs else "open", lids=None if signs else lids, tucked=False, **more), marks)


def acted(t: float, parts: Sequence[tuple[float, Act]], soft: float = 0.2) -> Frame:
    """What it does at t: each act from its second on, one going over into the next."""
    i = max(0, sum(t >= start for start, _ in parts) - 1)
    start, act = parts[i]
    made = act(t)
    return between(parts[i - 1][1](t), made, smooth((t - start) / soft)) if i and t - start < soft else made


def moment(t: float, left: float = 9.0, side: int = 1) -> Now:
    return Now(t=t, left=left, lived=t, way=side, side=side)


LASTS = {"wave": 2.2, "look": 1.8, "whistle": 3.4, "stretch": 2.0, "coffee": 5.0, "sit": 4.6, "cheer": 2.4, "nod": 2.0,
         "tap": 2.6, "dance": 2.4, "yes": 1.2, "stand": 1.4, "think": 2.6}


def stand(t: float) -> Frame:
    return Frame(bitacts._stand(moment(t)))


def idle(now: float, acts: Sequence[str]) -> Frame:
    """While you have not clicked yet: these, one after the other, round and round."""
    whole = sum(LASTS[name] for name in acts)
    t, turn = now % whole, int(now // whole)
    for i, name in enumerate(acts):
        if t < LASTS[name]:
            break
        t -= LASTS[name]
    act = getattr(bitacts, name) if name != "stand" else None
    side = 1 if (i + turn) % 2 else -1
    made = act(moment(t, LASTS[name] - t, side)) if act else stand(now)
    edge = min(t, LASTS[name] - t) / 0.18  # each begins and ends standing
    return between(stand(now), made, smooth(edge)) if edge < 1 else made


def running(t: float, pace: float = 1.0, way: int = 1, glad: bool = True) -> Frame:
    """On its way over the ground: bitbody.Gait at its full pace, from the clock; pace 0 to 1."""
    turn = t * FPS / 9.5
    on, down, reach = min(1.0, pace * 1.3), mix(0.5, 0.36, pace), 11.0 * min(1.0, pace * 1.3)
    ahead, lifted, pitch = [], [], []
    for off in (0.0, 0.5):
        u = (turn + off) % 1
        if u < down:
            k = u / down
            ahead.append(reach * (1 - 2 * k))
            lifted.append(0.0)
            turned = -14 * max(0.0, 1 - k * 5) + 20 * max(0.0, (k - 0.78) / 0.22)
        else:
            k = (u - down) / (1 - down)
            eased = k * k * (3 - 2 * k)
            ahead.append(reach * (-1 + 2 * eased))
            lifted.append((4.6 + 2.4 * pace) * math.sin(math.pi * k) ** 0.8 * on)
            turned = 20 - 34 * min(1.0, eased * 1.1)
        pitch.append(way * turned * on)
    air = max(0.0, 0.5 - down) * 8 * max(0.0, math.sin((turn * 2 - down * 2) * math.tau)) * on
    swing, bob = math.sin(turn * math.tau + 0.9), math.cos(turn * 2 * math.tau + 0.5)
    return Frame(Fine(turn=way * 30.0, body=way * 26.0, lean=way * 10.0 * on, tilt=(1.6 * swing - way * 1.5) * on, lift=air,
                      head_y=-0.7 * bob * on, hip=(0.8 * swing * on, (0.9 * bob + 0.2) * on),
                      steps=(ahead[0] * way, ahead[1] * way), left_foot=lifted[0], right_foot=lifted[1], pitch=(pitch[0], pitch[1]),
                      left=hang(16 + 42 * swing * on * way), right=hang(16 - 42 * swing * on * way), look=(1.8 * way, 0.3),
                      antenna=-way * (9 + 5 * bob) * on, lids=eyes("happy" if glad else "focused")))


def leaping(up: float) -> Frame:
    """In the air after a jump; up: 1 going up, -1 coming down."""
    k = (1 - up) / 2
    return Frame(Fine(turn=26, body=22, lean=4, squash=mix(1.07, 1.0, k), knees=0.8, left=Arm("raise", mix(8, 30, k)),
                      right=Arm("raise", mix(-4, 34, k)), look=(0.6, mix(-3.0, 1.4, k)), antenna=mix(-14, 12, k), lids=eyes("happy")))


def flying(t: float, across: float, glad: bool = True) -> Frame:
    """On its jets, `across` design steps a second to the side (it leans into it)."""
    b = SimpleNamespace(waiting=False, direction=1 if across >= 0 else -1, beat=round(t * FPS), hover_spin=0)
    pose = bitair.cruise(b, 22 * math.tanh(across / 22), t)  # type: ignore[arg-type]
    return Frame(replace(pose, lift=0.0, lids=eyes("happy" if glad else "focused")))


def crouching(k: float, way: int = 1) -> Frame:
    b = SimpleNamespace(waiting=False, direction=way, beat=0, hover_spin=0)
    return bitair.crouch(b, max(0.0, min(1.0, k)))  # type: ignore[arg-type]


JUMP = 0.66  # seconds a jump of yours takes


def jumping(frame: Frame, u: float, in_air: bool) -> Frame:
    """Space: whatever it does, it jumps, u seconds into it; in the air it goes round once."""
    if not 0 <= u < JUMP:
        return frame
    if in_air:
        pose = fine(frame.pose)
        round_ = 360 * smooth(u / JUMP)
        return Frame(replace(pose, turn=pose.turn + round_, body=(pose.turn if pose.body is None else pose.body) + round_), frame.effects)
    made, marks = bitacts.hop(u, 17.0, JUMP)
    hop = Frame(replace(bitacts._stand(moment(u)), lids=eyes("happy"), **made), marks)
    return between(frame, hop, min(1.0, u / 0.08, (JUMP - u) / 0.1))


ACCENT = (217, 119, 87)


def draw(p: QPainter, x: float, y: float, frame: Frame, k: float, unit: float = 0.25, jet: float = 0.0, beat: float = 0.0,
         shadow: bool = True) -> None:
    """Its feet's middle at x, y; k: how many times the window's size, unit: a pixel of the picture in squares."""
    p.save()
    p.translate(x, y)
    p.scale(unit, unit)
    frame = Frame(bitart.themed(frame.pose, ACCENT), frame.effects)
    bitfine.paint(p, frame, k, jet=(jet, round(beat * FPS), 1) if jet else None, shadow=shadow, beat=round(beat * FPS))
    p.restore()
